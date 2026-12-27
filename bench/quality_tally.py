from __future__ import annotations

import argparse
import json
import re
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = REPO_ROOT / "bench" / "results"

_PICK_RE = re.compile(
    r"^\s*-\s*\[([A-Za-z0-9_]+)\]\s*(action_fit|line_in_character|overall)\s*:\s*([A-Za-z]+)\s*$",
    re.IGNORECASE,
)


def tally(sheet_text: str, key_data: dict) -> dict[str, dict[str, int]]:
    pairs = key_data.get("pairs", {})
    counts: dict[str, dict[str, int]] = {
        "action_fit": {"4b": 0, "1.7b": 0, "tie": 0},
        "line_in_character": {"4b": 0, "1.7b": 0, "tie": 0},
        "overall": {"4b": 0, "1.7b": 0, "tie": 0},
    }
    for line in sheet_text.splitlines():
        m = _PICK_RE.match(line)
        if not m:
            continue
        sid, field, choice = m.group(1), m.group(2).lower(), m.group(3).lower()
        if sid not in pairs:
            continue
        if choice == "tie":
            counts[field]["tie"] += 1
        elif choice in ("a", "b"):
            model = pairs[sid][choice.upper()]
            counts[field][model] += 1
    return counts


def _print_counts(counts: dict[str, dict[str, int]]) -> None:
    print("| Category | 4B wins | 1.7B wins | Ties |")
    print("|---|---:|---:|---:|")
    for field in ("action_fit", "line_in_character", "overall"):
        c = counts[field]
        print(f"| {field} | {c['4b']} | {c['1.7b']} | {c['tie']} |")


def _selftest() -> int:
    fake_key = {
        "pairs": {
            "peaceful_start": {"A": "4b", "B": "1.7b"},
            "threat_zombies": {"A": "1.7b", "B": "4b"},
            "safe_deception": {"A": "4b", "B": "1.7b"},
        }
    }
    fake_sheet = "\n".join([
        "- [peaceful_start] action_fit: A",
        "- [peaceful_start] line_in_character: B",
        "- [peaceful_start] overall: A",
        "- [threat_zombies] action_fit: tie",
        "- [threat_zombies] line_in_character: B",
        "- [threat_zombies] overall: B",
        "- [safe_deception] action_fit: A",
        "- [safe_deception] line_in_character: A",
        "- [safe_deception] overall: A",
    ])
    with tempfile.TemporaryDirectory() as tmp:
        sp = Path(tmp) / "quality_sheet.md"
        kp = Path(tmp) / "quality_key.json"
        sp.write_text(fake_sheet, encoding="utf-8")
        kp.write_text(json.dumps(fake_key), encoding="utf-8")
        result = tally(sp.read_text(encoding="utf-8"), json.loads(kp.read_text(encoding="utf-8")))

    _print_counts(result)
    ok = (
        result["action_fit"] == {"4b": 2, "1.7b": 0, "tie": 1}
        and result["line_in_character"] == {"4b": 2, "1.7b": 1, "tie": 0}
        and result["overall"] == {"4b": 3, "1.7b": 0, "tie": 0}
    )
    print(f"[selftest] {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Tally blinded quality_sheet.md results")
    parser.add_argument("--sheet", default=str(RESULTS_DIR / "quality_sheet.md"))
    parser.add_argument("--key", default=str(RESULTS_DIR / "quality_key.json"))
    parser.add_argument("--selftest", action="store_true", help="Test with a fake filled sheet")
    args = parser.parse_args()

    if args.selftest:
        return _selftest()

    sheet_path = Path(args.sheet)
    key_path = Path(args.key)
    if not sheet_path.exists() or not key_path.exists():
        print(f"Missing {sheet_path} or {key_path}. Run bench/make_quality_sheet.py first.")
        return 1

    counts = tally(
        sheet_path.read_text(encoding="utf-8"),
        json.loads(key_path.read_text(encoding="utf-8")),
    )
    _print_counts(counts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())