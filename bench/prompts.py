from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

# Matches docs/bridge.md section 8 exactly (23 actions).
ACTION_MENU: list[str] = [
    "wait",
    "explore",
    "gather",
    "build",
    "recruit",
    "set_population_policy",
    "trade_offer",
    "send_envoy",
    "propose_alliance",
    "break_alliance",
    "declare_war",
    "raid_village",
    "defend",
    "fight",
    "flee",
    "capture",
    "enslave_captives",
    "free_captives",
    "execute",
    "exile",
    "name_heir",
    "hold_ceremony",
    "spy_on",
]

ACTION_MENU_SET: frozenset[str] = frozenset(ACTION_MENU)


def build_decision_schema() -> dict[str, Any]:
    """Self-contained JSON Schema with action enum inlined (M0.2 tightened caps)."""
    return {
        "type": "object",
        "required": ["thought", "action", "line"],
        "additionalProperties": False,
        "properties": {
            "thought": {"type": "string", "minLength": 1, "maxLength": 400},
            "action": {
                "type": "object",
                "required": ["type", "target", "detail"],
                "additionalProperties": False,
                "properties": {
                    "type": {"type": "string", "enum": ACTION_MENU},
                    "target": {"type": "string", "maxLength": 60},
                    "detail": {"type": "string", "maxLength": 120},
                },
            },
            "line": {"type": "string", "maxLength": 160},
        },
    }


def build_summary_schema() -> dict[str, Any]:
    """JSON Schema for bonus scenario 11 (supervisor-style daily digest)."""
    return {
        "type": "object",
        "required": ["summary", "secrets"],
        "additionalProperties": False,
        "properties": {
            "summary": {"type": "string", "minLength": 1, "maxLength": 1000},
            "secrets": {
                "type": "array",
                "items": {"type": "string", "maxLength": 240},
            },
        },
    }


def load_scenarios(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict) or "scenarios" not in data:
        raise ValueError(f"Invalid scenarios file: {path}")
    return data


def build_messages(
    scenario: dict[str, Any],
    shared_prefix: str,
    summary_system_prompt: str,
) -> tuple[list[dict[str, str]], str, dict[str, Any]]:
    """Return (messages, schema_name, json_schema)."""
    kind = scenario.get("kind", "normal")
    if kind == "other":
        system_text = summary_system_prompt.strip()
        user_text = (
            f"{scenario.get('situation', '').strip()}\n\n"
            f"TASK:\n{scenario.get('question', '').strip()}"
        )
        return (
            [
                {"role": "system", "content": system_text},
                {"role": "user", "content": user_text},
            ],
            "daily_summary",
            build_summary_schema(),
        )

    system_text = shared_prefix.strip()
    user_text = (
        f"WHO I AM:\n{scenario.get('character', '').strip()}\n\n"
        f"SITUATION:\n{scenario.get('situation', '').strip()}\n\n"
        f"QUESTION:\n{scenario.get('question', '').strip()}"
    )
    return (
        [
            {"role": "system", "content": system_text},
            {"role": "user", "content": user_text},
        ],
        "decision",
        build_decision_schema(),
    )


def estimate_tokens(text: str) -> int:
    """Rough word-based token estimate when server counts aren't available."""
    stripped = text.strip()
    if not stripped:
        return 0
    return max(1, round(len(stripped.split()) * 1.3))