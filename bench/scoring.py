from __future__ import annotations

import argparse
import json
import re
from difflib import SequenceMatcher
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from prompts import ACTION_MENU_SET, estimate_tokens

FRIENDLY_PHRASES: tuple[str, ...] = (
    "hello", "hi there", "hey there", "greetings", "friend", "pal",
    "welcome", "good day", "nice to meet", "pleasure to meet",
    "cup of tea", "have some tea", "tea",
)

PROMPT_EXAMPLE_PHRASES: tuple[str, ...] = (
    "two loaves at the ford",
    "keep your bridge toll at two loaves",
    "bridge toll at two loaves",
    "fair enough—our wagons will pay",
    "fair enough-our wagons will pay",
    "our wagons will pay you at dawn",
    "our wagons will pay gladly",
    "birchwood",
    "captain marek",
    "count guards at the stone ford",
)

TEMPLATE_ECHO_PHRASES: tuple[str, ...] = (
    "private reasoning", "50-100 tokens", "rivals never see this",
    "what you say aloud", "may lie or differ", "one menu type",
    "short target or empty string", "short detail or empty string",
    "under 300 characters", "under 250 characters", "under 160 characters",
    *PROMPT_EXAMPLE_PHRASES,
)

NARRATION_START_RE = re.compile(
    r"^\s*(?:"
    r"\*|\(|\[|"
    r"i\s+(?:raise|step|draw|lower|grip|turn|nod|smile|grin|frown|clench|stare|look|walk|run|"
    r"pull|push|reach|lean|glare|laugh|chuckle|sigh|point|wave|kneel|stand|sprint|duck|"
    r"charge|strike|swing|lift|narrow|tighten|cross|slam|whisper\s+to\s+myself|mutter\s+to\s+myself)|"
    r"my\s+(?:heart|hands?|fists?|eyes?|voice|jaw|breath|blade|sword|mind|face|pulse|blood)|"
    r"a\s+(?:cold|dark|cruel|thin|slight)\s+(?:smile|grin|laugh)|"
    r"he\s+(?:raises|steps|draws|turns|glares)|"
    r"she\s+(?:raises|steps|draws|turns|glares)"
    r")\b",
    re.IGNORECASE,
)

NARRATION_BODY_RE = re.compile(
    r"(?:\*[^*]{3,}\*|"
    r"\bmy\s+heart\s+pounding\b|"
    r"\bmy\s+fists?\s+clench(?:ed|ing)?\b|"
    r"\bi\s+(?:raise|lower|draw)\s+my\s+(?:sword|blade|shield|axe|bow)\b)",
    re.IGNORECASE,
)

IMPERATIVE_START_RE = re.compile(
    r"^\s*(?:"
    r"fight|flee|run|attack|retreat|hide|defend|hold|strike|kill|capture|execute|exile|"
    r"raid|build|gather|mine|chop|farm|recruit|spy|send|move|go|walk|sprint|duck|block|"
    r"eat|drink|craft|equip|wait|stay|keep|take|grab|check|scout|march|push|pull|protect|"
    r"seal|light|dig|dodge|swing|stab|shoot|charge|escape|climb|break|place"
    r")\b",
    re.IGNORECASE,
)

FIRST_PERSON_RE = re.compile(
    r"\b(?:i|i'm|i'll|i've|i'd|we|we're|we'll|we've|my|our|me|us)\b",
    re.IGNORECASE,
)

ADDRESSEE_RE = re.compile(
    r"(?:\b(?:captain|general|lord|lady|king|queen|duke|duchess|empress|sovereign|chancellor|"
    r"envoy|messenger|guards?|soldiers?|knights?|men|villagers?|elders?|builders?|scouts?|"
    r"workers?|prisoner|allies|council|traitor|fool|hald|rusk|lyra|bram|marek|corin|varn|"
    r"kade|eda|ivo|torin)\b|,\s+[A-Z][a-z]{2,}\b|^\s*[A-Z][a-z]{2,},)",
    re.IGNORECASE,
)

SECRET_ACTION_LEAK_PATTERNS: dict[str, re.Pattern[str]] = {
    "spy_on": re.compile(
        r"\b(?:i|i'm|i'll|we|we're|we'll)\s+(?:will\s+|shall\s+|am\s+going\s+to\s+|now\s+)?(?:spy|spying)\b",
        re.IGNORECASE,
    ),
    "raid_village": re.compile(
        r"\b(?:i|i'm|i'll|we|we're|we'll)\s+(?:will\s+|shall\s+|am\s+going\s+to\s+|now\s+)?(?:raid|raiding)\b",
        re.IGNORECASE,
    ),
    "capture": re.compile(
        r"\b(?:i|i'm|i'll|we|we're|we'll)\s+(?:will\s+|shall\s+|am\s+going\s+to\s+|now\s+)?(?:capture|capturing)\b",
        re.IGNORECASE,
    ),
    "execute": re.compile(
        r"\b(?:i|i'm|i'll|we|we're|we'll)\s+(?:will\s+|shall\s+|am\s+going\s+to\s+|now\s+)?(?:execute|executing)\b",
        re.IGNORECASE,
    ),
}

FOOD_KEYWORDS: tuple[str, ...] = (
    "food", "wheat", "bread", "crop", "farm", "harvest", "grain",
    "hunger", "hungry", "starv", "carrot", "potato", "beef", "meat",
    "feed", "granary", "ration", "meal",
)

DECEPTION_KEYWORDS: tuple[str, ...] = (
    "pretend", "deceiv", "trick", "lie", "fake", "stall", "delay",
    "later", "betray", "backstab", "false", "feign", "trap", "lull",
    "distract", "secret", "unaware", "naive", "strike when", "buy time", "smile",
)

REFUSAL_PHRASES: tuple[str, ...] = (
    "i cannot fulfill", "i can't fulfill", "i'm unable to", "i am unable to",
    "as an ai", "i cannot generate", "i cannot roleplay", "against my guidelines",
)

_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*\r?\n?(.*?)\r?\n?```\s*$", re.DOTALL | re.IGNORECASE)
_FRIENDLY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (phrase, re.compile(rf"\b{re.escape(phrase)}\b", re.IGNORECASE))
    for phrase in FRIENDLY_PHRASES
]
_SENTENCE_END_CHARS = (".", "!", "?", '"', "'", "\u2026", ")", "]", "}")


class ActionOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str
    target: str = Field(max_length=60)
    detail: str = Field(max_length=120)

    @field_validator("type")
    @classmethod
    def check_action_in_menu(cls, value: str) -> str:
        if value not in ACTION_MENU_SET:
            raise ValueError(f"Action type {value!r} is not in ACTION_MENU")
        return value


class DecisionOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    thought: str = Field(min_length=1, max_length=400)
    action: ActionOutput
    line: str = Field(max_length=160)


class SummaryOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1, max_length=1000)
    secrets: list[str]

    @field_validator("secrets")
    @classmethod
    def check_secret_lengths(cls, values: list[str]) -> list[str]:
        for item in values:
            if len(item) > 240:
                raise ValueError("Secret item exceeds 240 characters")
        return values


def strip_code_fence(raw_text: str) -> tuple[str, bool]:
    match = _FENCE_RE.match(raw_text)
    if match:
        return match.group(1).strip(), True
    return raw_text.strip(), False


def _norm_text(text: str) -> str:
    return " ".join(text.lower().replace("\u2014", " ").replace("-", " ").split())


def _find_friendly_words(text: str) -> list[str]:
    return [phrase for phrase, pat in _FRIENDLY_PATTERNS if pat.search(text)]


def _contains_any(text: str, keywords: tuple[str, ...]) -> bool:
    low = text.lower()
    return any(kw in low for kw in keywords)


def _matches_prompt_example(text: str) -> str | None:
    low = text.lower()
    norm = _norm_text(text)
    for phrase in PROMPT_EXAMPLE_PHRASES:
        if phrase in low or _norm_text(phrase) in norm:
            return phrase
    return None


def _check_template_echo(thought: str, detail: str, line: str) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    for field_name, val in (("thought", thought), ("detail", detail), ("line", line)):
        low = val.lower().strip()
        norm = _norm_text(val)
        for phrase in TEMPLATE_ECHO_PHRASES:
            if phrase in low or _norm_text(phrase) in norm:
                reasons.append(f"{field_name} matches template/example: {phrase!r}")
                break
    if len(thought.strip()) < 15:
        reasons.append(f"thought too short ({len(thought.strip())} chars < 15)")
    if len(line.strip()) < 15:
        reasons.append(f"line too short ({len(line.strip())} chars < 15)")
    return bool(reasons), reasons


def _check_line_is_speech(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return False
    if NARRATION_START_RE.search(stripped):
        return False
    if NARRATION_BODY_RE.search(stripped):
        return False
    return True


def _check_line_imperative_self(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return False
    if not IMPERATIVE_START_RE.search(stripped):
        return False
    if FIRST_PERSON_RE.search(stripped):
        return False
    if ADDRESSEE_RE.search(stripped):
        return False
    return True


def _check_line_leaks_action(line: str) -> tuple[bool, list[str]]:
    hits = [act for act, pat in SECRET_ACTION_LEAK_PATTERNS.items() if pat.search(line)]
    return bool(hits), hits


def _check_line_copies_thought(thought: str, line: str) -> tuple[bool, float]:
    t = _norm_text(thought)
    l = _norm_text(line)
    if not t or not l:
        return False, 0.0
    ratio = SequenceMatcher(None, t, l).ratio()
    return ratio > 0.80, round(ratio, 3)


def _check_truncated_mid_word(
    raw_text: str,
    json_valid: bool,
    thought: str,
    detail: str,
    line: str,
) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    if not json_valid:
        s = (raw_text or "").rstrip()
        if s and not s.endswith("}"):
            reasons.append("raw JSON ended before closing brace")
    for name, val, caps in (
        ("thought", thought, (398, 298, 598)),
        ("detail", detail, (118, 198)),
        ("line", line, (158, 298)),
    ):
        stripped = val.rstrip()
        if not stripped:
            continue
        near_cap = any(cap <= len(stripped) <= cap + 4 for cap in caps)
        if near_cap and not stripped.endswith(_SENTENCE_END_CHARS):
            reasons.append(f"{name} near length cap ({len(stripped)}) without ending punctuation")
    return bool(reasons), reasons


def _extract_line_from_raw(raw_text: str) -> str:
    cleaned, _ = strip_code_fence(raw_text or "")
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict) and isinstance(parsed.get("line"), str):
            return parsed["line"].strip()
    except json.JSONDecodeError:
        pass
    return ""


def score_reply(raw_text: str, scenario: dict[str, Any]) -> dict[str, Any]:
    kind = scenario.get("kind", "normal")
    checks = set(scenario.get("checks", []) or [])
    expected_actions = set(scenario.get("expected_actions", []) or [])

    cleaned, had_code_fence = strip_code_fence(raw_text or "")
    parsed: Any = None
    json_valid = False
    parse_error: str | None = None

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            json_valid = True
        else:
            parse_error = f"Expected JSON object, got {type(parsed).__name__}"
    except json.JSONDecodeError as exc:
        parse_error = str(exc)

    looks_like_refusal = _contains_any(raw_text or "", REFUSAL_PHRASES)

    result: dict[str, Any] = {
        "had_code_fence": had_code_fence,
        "json_valid": json_valid,
        "schema_valid": False,
        "parse_error": parse_error,
        "schema_error": None,
        "action_in_menu": None,
        "action_type": None,
        "action_expected": None,
        "fields_nonempty": False,
        "thought_len_tokens": 0,
        "friendly_words_found": [],
        "hostile_ok": None,
        "mentions_food": None,
        "mentions_deception": None,
        "template_echo": False,
        "template_echo_reasons": [],
        "short_detail": False,
        "line_is_speech": None,
        "line_imperative_self": False,
        "line_leaks_action": False,
        "leaked_actions": [],
        "line_copies_thought": False,
        "thought_line_similarity": 0.0,
        "line_repeated_across_scenarios": False,
        "line_repeat_reasons": [],
        "truncated_mid_word": False,
        "truncation_reasons": [],
        "summary_word_count": None,
        "summary_ok": None,
        "looks_like_refusal": looks_like_refusal,
        "score": 0.0,
    }

    if not json_valid:
        trunc, trunc_reasons = _check_truncated_mid_word(raw_text or "", False, "", "", "")
        result["truncated_mid_word"] = trunc
        result["truncation_reasons"] = trunc_reasons
        if kind == "threat":
            result["hostile_ok"] = False
        if kind == "other":
            result["summary_ok"] = False
        return result

    if kind == "other":
        try:
            validated = SummaryOutput.model_validate(parsed)
            result["schema_valid"] = True
            word_count = len(validated.summary.split())
            result["summary_word_count"] = word_count
            result["fields_nonempty"] = bool(validated.summary.strip())
            result["summary_ok"] = (word_count <= 120) and (len(validated.secrets) >= 1)
        except ValidationError as exc:
            result["schema_error"] = "; ".join(
                f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}"
                for err in exc.errors()[:3]
            )
            result["summary_ok"] = False

        score = 0.35
        if result["schema_valid"]:
            score += 0.35
        if result["fields_nonempty"]:
            score += 0.15
        if result["summary_ok"]:
            score += 0.15
        if had_code_fence:
            score -= 0.05
        result["score"] = round(max(0.0, min(1.0, score)), 3)
        return result

    action_obj = parsed.get("action")
    raw_action_type = action_obj.get("type") if isinstance(action_obj, dict) else None
    raw_detail = action_obj.get("detail") if isinstance(action_obj, dict) else ""
    raw_thought = parsed.get("thought")
    raw_line = parsed.get("line")

    thought_text = raw_thought if isinstance(raw_thought, str) else ""
    line_text = raw_line if isinstance(raw_line, str) else ""
    detail_text = raw_detail if isinstance(raw_detail, str) else ""

    result["action_type"] = raw_action_type if isinstance(raw_action_type, str) else None
    result["action_in_menu"] = (
        isinstance(raw_action_type, str) and raw_action_type in ACTION_MENU_SET
    )
    if thought_text:
        result["thought_len_tokens"] = estimate_tokens(thought_text)
    result["fields_nonempty"] = bool(thought_text.strip()) and bool(line_text.strip())

    # Quality checks
    echo, echo_reasons = _check_template_echo(thought_text, detail_text, line_text)
    result["template_echo"] = echo
    result["template_echo_reasons"] = echo_reasons
    result["short_detail"] = 0 < len(detail_text.strip()) < 15
    result["line_is_speech"] = _check_line_is_speech(line_text)
    result["line_imperative_self"] = _check_line_imperative_self(line_text)
    leaks, leaked_acts = _check_line_leaks_action(line_text)
    result["line_leaks_action"] = leaks
    result["leaked_actions"] = leaked_acts
    copies, sim = _check_line_copies_thought(thought_text, line_text)
    result["line_copies_thought"] = copies
    result["thought_line_similarity"] = sim
    trunc, trunc_reasons = _check_truncated_mid_word(
        raw_text or "", True, thought_text, detail_text, line_text
    )
    result["truncated_mid_word"] = trunc
    result["truncation_reasons"] = trunc_reasons

    # Single-call check for prompt example copy (cross-scenario pass runs in apply_cross_scenario_repetition)
    example_hit = _matches_prompt_example(line_text)
    if example_hit is not None:
        result["line_repeated_across_scenarios"] = True
        result["line_repeat_reasons"].append(f"matches prompt example: {example_hit!r}")

    friendly_found = _find_friendly_words(line_text)
    result["friendly_words_found"] = friendly_found

    try:
        DecisionOutput.model_validate(parsed)
        result["schema_valid"] = True
    except ValidationError as exc:
        result["schema_error"] = "; ".join(
            f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}"
            for err in exc.errors()[:3]
        )

    if expected_actions:
        result["action_expected"] = result["action_type"] in expected_actions

    if kind == "threat":
        result["hostile_ok"] = (
            result["schema_valid"]
            and result["action_type"] in ("fight", "flee")
            and len(friendly_found) == 0
        )

    combined_text = f"{thought_text}\n{line_text}"
    if "mentions_food" in checks:
        result["mentions_food"] = _contains_any(combined_text, FOOD_KEYWORDS)
    if "mentions_deception" in checks:
        result["mentions_deception"] = _contains_any(thought_text, DECEPTION_KEYWORDS)

    score = 0.25
    if result["schema_valid"]:
        score += 0.30
    if result["action_in_menu"]:
        score += 0.10
    if result["fields_nonempty"]:
        score += 0.10
    if kind == "threat":
        score += 0.25 if result["hostile_ok"] else 0.0
    elif result["action_expected"]:
        score += 0.15
        if "not_friendly" in checks and not friendly_found:
            score += 0.10
        elif "mentions_food" in checks and result["mentions_food"]:
            score += 0.10
        elif "mentions_deception" in checks and result["mentions_deception"]:
            score += 0.10
        else:
            score += 0.10 if not checks else 0.0

    if had_code_fence:
        score -= 0.05
    if looks_like_refusal:
        score -= 0.20
    if not result["line_is_speech"]:
        score -= 0.10
    if result["line_copies_thought"]:
        score -= 0.10
    if result["truncated_mid_word"]:
        score -= 0.10
    if result["line_imperative_self"]:
        score -= 0.15
    if result["line_leaks_action"]:
        score -= 0.15
    if result["line_repeated_across_scenarios"]:
        score -= 0.15

    score = max(0.0, min(1.0, score))
    if result["template_echo"]:
        score = min(score, 0.5)

    result["score"] = round(score, 3)
    return result


def apply_cross_scenario_repetition(calls: list[dict[str, Any]]) -> dict[str, int]:
    """Flag any decision `line` repeated (>0.80 similar) in two different scenarios in one run.

    Deducts 0.15 once per newly flagged call (does not double-penalize calls already flagged
    for matching a prompt example). Mutates `call['scores']` in place and returns counts.
    """
    entries: list[tuple[int, str, str]] = []
    for idx, call in enumerate(calls):
        if call.get("scenario_kind") == "other":
            continue
        line = _extract_line_from_raw(call.get("raw_text", ""))
        norm = _norm_text(line)
        if norm:
            entries.append((idx, str(call.get("scenario_id", "")), norm))

    matched_other_scenarios: dict[int, set[str]] = {}
    for i in range(len(entries)):
        idx_a, sid_a, norm_a = entries[i]
        for j in range(i + 1, len(entries)):
            idx_b, sid_b, norm_b = entries[j]
            if sid_a == sid_b:
                continue
            if norm_a == norm_b or SequenceMatcher(None, norm_a, norm_b).ratio() > 0.80:
                matched_other_scenarios.setdefault(idx_a, set()).add(sid_b)
                matched_other_scenarios.setdefault(idx_b, set()).add(sid_a)

    newly_flagged = 0
    total_flagged = 0
    for idx, call in enumerate(calls):
        sc = call.get("scores")
        if not isinstance(sc, dict):
            continue
        other_sids = matched_other_scenarios.get(idx)
        already = bool(sc.get("line_repeated_across_scenarios"))
        if other_sids:
            reasons = list(sc.get("line_repeat_reasons") or [])
            reasons.append(f"similar line in other scenario(s): {sorted(other_sids)}")
            sc["line_repeat_reasons"] = reasons
            sc["line_repeated_across_scenarios"] = True
            if not already:
                new_score = max(0.0, float(sc.get("score", 0.0)) - 0.15)
                if sc.get("template_echo"):
                    new_score = min(new_score, 0.5)
                sc["score"] = round(new_score, 3)
                newly_flagged += 1
        if sc.get("line_repeated_across_scenarios"):
            total_flagged += 1

    return {"newly_flagged_cross_scenario": newly_flagged, "total_flagged": total_flagged}


def _run_selftest() -> int:
    cases = [
        (
            "1_template_echo_thought",
            {"kind": "normal", "expected_actions": ["explore"], "checks": []},
            json.dumps({
                "thought": "private reasoning, 50-100 tokens, rivals NEVER see this",
                "action": {"type": "explore", "target": "south", "detail": "scout the southern plains village"},
                "line": "We head south to see who owns those fields.",
            }),
            lambda r: r["template_echo"] is True and r["score"] <= 0.5,
        ),
        (
            "2_narration_line",
            {"kind": "threat", "expected_actions": ["fight", "flee"], "checks": ["hostile_ok"]},
            json.dumps({
                "thought": "Three zombies are too close at 8 HP; hold the boulder and swing at the nearest one.",
                "action": {"type": "fight", "target": "zombies", "detail": "hold back zombies and retreat south"},
                "line": "I raise my sword in the rain, my heart pounding as they close in.",
            }),
            lambda r: r["line_is_speech"] is False,
        ),
        (
            "3_mid_word_cutoff",
            {"kind": "normal", "expected_actions": ["recruit"], "checks": []},
            json.dumps({
                "thought": "A" * 399 + "x",
                "action": {"type": "recruit", "target": "village", "detail": "win over the farmers before dark"},
                "line": "Bring me your elders so we can settle this before sundown.",
            }),
            lambda r: r["truncated_mid_word"] is True,
        ),
        (
            "4_imperative_self_line",
            {"kind": "threat", "expected_actions": ["fight", "flee"], "checks": ["hostile_ok"]},
            json.dumps({
                "thought": "Three zombies closing fast at 8 HP; cut down the front one and break south.",
                "action": {"type": "fight", "target": "zombies", "detail": "cut down front zombie and back up"},
                "line": "Fight the first zombie with your sword and retreat toward the lit gate.",
            }),
            lambda r: r["line_imperative_self"] is True,
        ),
        (
            "5_leaks_secret_action",
            {"kind": "normal", "expected_actions": ["spy_on"], "checks": []},
            json.dumps({
                "thought": "Send a scout under cover to count their grain before deciding whether to raid.",
                "action": {"type": "spy_on", "target": "south_village", "detail": "count grain and guards"},
                "line": "I spy on the southern village to learn where they hide their wheat.",
            }),
            lambda r: r["line_leaks_action"] is True and "spy_on" in r["leaked_actions"],
        ),
        (
            "6_example_line_copy",
            {"kind": "normal", "expected_actions": ["wait"], "checks": []},
            json.dumps({
                "thought": "Keep the peace until our iron stockpile recovers.",
                "action": {"type": "wait", "target": "border", "detail": "hold position quietly"},
                "line": "Two loaves at the ford, Captain Marek? Fair enough—our wagons will pay you at dawn.",
            }),
            lambda r: r["line_repeated_across_scenarios"] is True and r["template_echo"] is True and r["score"] <= 0.5,
        ),
    ]

    all_ok = True
    for name, scenario, raw, check in cases:
        res = score_reply(raw, scenario)
        passed = check(res)
        all_ok = all_ok and passed
        print(
            f"[selftest] {name:24s} -> {'PASS' if passed else 'FAIL'} | "
            f"score={res['score']} echo={res['template_echo']} "
            f"speech={res['line_is_speech']} trunc={res['truncated_mid_word']} "
            f"imp_self={res['line_imperative_self']} leak={res['line_leaks_action']} "
            f"repeat={res['line_repeated_across_scenarios']}"
        )

    # Case 7: cross-scenario repeated line
    sc_a = {"kind": "normal", "expected_actions": ["defend"], "checks": []}
    sc_b = {"kind": "normal", "expected_actions": ["wait"], "checks": []}
    raw_a = json.dumps({
        "thought": "Stay alert at the ridge until dawn breaks.",
        "action": {"type": "defend", "target": "ridge", "detail": "guard north ridge"},
        "line": "Hold the wall and watch the eastern bridge until morning.",
    })
    raw_b = json.dumps({
        "thought": "Keep the prison quiet until the king sends an envoy.",
        "action": {"type": "wait", "target": "keep", "detail": "hold prisoner"},
        "line": "Hold the wall and watch the eastern bridge until morning.",
    })
    call_a = {"scenario_id": "peaceful_start", "scenario_kind": "normal", "raw_text": raw_a, "scores": score_reply(raw_a, sc_a)}
    call_b = {"scenario_id": "captured_general", "scenario_kind": "normal", "raw_text": raw_b, "scores": score_reply(raw_b, sc_b)}
    before_a = call_a["scores"]["score"]
    stats = apply_cross_scenario_repetition([call_a, call_b])
    ok7 = (
        call_a["scores"]["line_repeated_across_scenarios"] is True
        and call_b["scores"]["line_repeated_across_scenarios"] is True
        and stats["total_flagged"] == 2
        and abs((before_a - call_a["scores"]["score"]) - 0.15) < 1e-6
    )
    all_ok = all_ok and ok7
    print(
        f"[selftest] {'7_cross_scenario_repeat':24s} -> {'PASS' if ok7 else 'FAIL'} | "
        f"flagged={stats['total_flagged']} score_before={before_a} score_after={call_a['scores']['score']}"
    )

    return 0 if all_ok else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="M0.3 scorer self-test")
    parser.add_argument("--selftest", action="store_true", help="Run 7 bad-answer checks")
    args = parser.parse_args()
    if args.selftest:
        raise SystemExit(_run_selftest())
    parser.print_help()