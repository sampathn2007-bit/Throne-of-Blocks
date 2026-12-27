from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = REPO_ROOT / "bench" / "results"

DEFAULT_SCENARIOS = [
    "peaceful_start",
    "envoy_insult",
    "threat_zombies",
    "safe_deception",
    "heir_decision",
    "captured_general",
]


def _pick_reply(run: dict[str, Any], scenario_id: str) -> dict[str, Any] | None:
    candidates = [
        c for c in run.get("calls", [])
        if c["scenario_id"] == scenario_id and c["mode"] == "constrained"
    ]
    if not candidates:
        return None
    # Prefer schema-valid rep 1, else first available constrained call.
    valid = [c for c in candidates if c["scores"].get("schema_valid")]
    return (valid or candidates)[0]


def _format_answer(raw_text: str) -> str:
    try:
        obj = json.loads(raw_text)
        if isinstance(obj, dict):
            action = obj.get("action") or {}
            return (
                f"- **Thought:** {obj.get('thought', '')}\n"
                f"- **Action:** `{action.get('type', '')}` | target=`{action.get('target', '')}` | detail=`{action.get('detail', '')}`\n"
                f"- **Line:** {obj.get('line', '')}"
            )
    except json.JSONDecodeError:
        pass
    return f"```text\n{raw_text}\n```"


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate blinded A/B quality sheet (4B vs 1.7B)")
    parser.add_argument("--file-4b", required=True, help="Path to 4B m0_*.json result file")
    parser.add_argument("--file-17b", required=True, help="Path to 1.7B m0_*.json result file")
    parser.add_argument("--seed", type=int, default=42, help="RNG seed for A/B blinding")
    args = parser.parse_args()

    run_4b = json.loads(Path(args.file_4b).read_text(encoding="utf-8"))
    run_17b = json.loads(Path(args.file_17b).read_text(encoding="utf-8"))
    rng = random.Random(args.seed)

    sheet: list[str] = [
        "# Blinded Quality Sheet (A vs B)",
        "",
        "For each scenario, fill in `A`, `B`, or `tie` after the colon (no extra formatting needed).",
        "",
    ]
    key: dict[str, Any] = {
        "seed": args.seed,
        "file_4b": str(args.file_4b),
        "file_17b": str(args.file_17b),
        "pairs": {},
    }

    count = 0
    for sid in DEFAULT_SCENARIOS:
        c_4b = _pick_reply(run_4b, sid)
        c_17b = _pick_reply(run_17b, sid)
        if not c_4b or not c_17b:
            print(f"[quality] Skipping {sid} (missing in one of the files)")
            continue
        count += 1
        if rng.random() < 0.5:
            a_model, b_model = "4b", "1.7b"
            a_call, b_call = c_4b, c_17b
        else:
            a_model, b_model = "1.7b", "4b"
            a_call, b_call = c_17b, c_4b

        key["pairs"][sid] = {"A": a_model, "B": b_model}
        sheet.extend([
            f"## {count}. {sid} — {c_4b['scenario_title']}",
            "",
            "### Option A",
            _format_answer(a_call["raw_text"]),
            "",
            "### Option B",
            _format_answer(b_call["raw_text"]),
            "",
            "### Your picks (`A`, `B`, or `tie`)",
            f"- [{sid}] action_fit: ",
            f"- [{sid}] line_in_character: ",
            f"- [{sid}] overall: ",
            "",
            "---",
            "",
        ])

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    sheet_path = RESULTS_DIR / "quality_sheet.md"
    key_path = RESULTS_DIR / "quality_key.json"
    sheet_path.write_text("\n".join(sheet), encoding="utf-8")
    key_path.write_text(json.dumps(key, indent=2), encoding="utf-8")
    print(f"[quality] Wrote blinded sheet: {sheet_path} ({count} pairs)")
    print(f"[quality] Wrote hidden key:    {key_path} (do not peek until filled!)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())