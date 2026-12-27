from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
BENCH_DIR = REPO_ROOT / "bench"
RESULTS_DIR = BENCH_DIR / "results"

if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from prompts import load_scenarios  # noqa: E402
from scoring import apply_cross_scenario_repetition, score_reply  # noqa: E402


def _pct(num: int, den: int) -> str:
    return "n/a" if den == 0 else f"{num}/{den} ({100.0 * num / den:.0f}%)"


def rescore_file(json_path: Path, scenario_map: dict[str, dict[str, Any]]) -> dict[str, Any]:
    run = json.loads(json_path.read_text(encoding="utf-8"))
    calls: list[dict[str, Any]] = run.get("calls", [])

    old_c = [c for c in calls if c["mode"] == "constrained"]
    old_c_schema = sum(1 for c in old_c if c["scores"].get("schema_valid"))
    old_f = [c for c in calls if c["mode"] == "free"]
    old_f_schema = sum(1 for c in old_f if c["scores"].get("schema_valid"))

    for call in calls:
        sid = call.get("scenario_id", "")
        scenario = scenario_map.get(sid) or {
            "kind": call.get("scenario_kind", "normal"),
            "expected_actions": [],
            "checks": [],
        }
        call["scores"] = score_reply(call.get("raw_text", ""), scenario)

    rep_stats = apply_cross_scenario_repetition(calls)

    new_c = [c for c in calls if c["mode"] == "constrained"]
    new_f = [c for c in calls if c["mode"] == "free"]
    new_c_schema = sum(1 for c in new_c if c["scores"].get("schema_valid"))
    new_f_schema = sum(1 for c in new_f if c["scores"].get("schema_valid"))
    new_c_json = sum(1 for c in new_c if c["scores"].get("json_valid"))
    new_f_json = sum(1 for c in new_f if c["scores"].get("json_valid"))
    rep_c = sum(1 for c in new_c if c["scores"].get("line_repeated_across_scenarios"))
    rep_f = sum(1 for c in new_f if c["scores"].get("line_repeated_across_scenarios"))
    threats_c = [c for c in new_c if c.get("scenario_kind") == "threat"]
    hostile_c = sum(1 for c in threats_c if c["scores"].get("hostile_ok"))
    echo_c = sum(1 for c in new_c if c["scores"].get("template_echo"))
    nar_c = sum(1 for c in new_c if c["scores"].get("line_is_speech") is False)
    imp_c = sum(1 for c in new_c if c["scores"].get("line_imperative_self"))
    leak_c = sum(1 for c in new_c if c["scores"].get("line_leaks_action"))

    run["rescored_with"] = "m0.3 (thought<=400, line_repeated_across_scenarios)"
    json_path.write_text(json.dumps(run, indent=2, ensure_ascii=False), encoding="utf-8")

    return {
        "file": json_path.name,
        "model": run.get("model", "?"),
        "label": run.get("label", "?"),
        "variant": run.get("variant", "legacy_m0"),
        "calls": len(calls),
        "old_c_schema": _pct(old_c_schema, len(old_c)),
        "new_c_schema": _pct(new_c_schema, len(new_c)),
        "old_f_schema": _pct(old_f_schema, len(old_f)),
        "new_f_schema": _pct(new_f_schema, len(new_f)),
        "new_c_json": _pct(new_c_json, len(new_c)),
        "new_f_json": _pct(new_f_json, len(new_f)),
        "hostile_c": _pct(hostile_c, len(threats_c)),
        "repeat_c": rep_c,
        "repeat_f": rep_f,
        "repeat_total": rep_stats["total_flagged"],
        "echo_nar_imp_leak_c": f"{echo_c}/{nar_c}/{imp_c}/{leak_c}",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Re-score saved m0_*.json files with current scoring.py")
    parser.add_argument("--tag", default="before", help="Label for output report file (e.g. before, after)")
    parser.add_argument("--files", nargs="*", help="Specific JSON files to rescore (default: all m0_*.json)")
    args = parser.parse_args()

    scenarios_data = load_scenarios(BENCH_DIR / "scenarios.yaml")
    scenario_map = {s["id"]: s for s in scenarios_data["scenarios"]}

    if args.files:
        targets = [Path(f) for f in args.files]
    else:
        targets = sorted(RESULTS_DIR.glob("m0_*.json"))

    if not targets:
        print(f"No m0_*.json files found in {RESULTS_DIR}.")
        return 1

    rows = [rescore_file(p, scenario_map) for p in targets]

    lines = [
        f"# M0.3 Rescore Summary (`{args.tag}`)",
        "",
        "| File | Old Schema (c) | New Schema (c) | Old Schema (f) | New Schema (f) | Hostile (c) | Repeat (c/f/tot) | Echo/Nar/Imp/Leak (c) |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in rows:
        lines.append(
            f"| `{r['file']}` | {r['old_c_schema']} | {r['new_c_schema']} | "
            f"{r['old_f_schema']} | {r['new_f_schema']} | {r['hostile_c']} | "
            f"{r['repeat_c']}/{r['repeat_f']}/{r['repeat_total']} | {r['echo_nar_imp_leak_c']} |"
        )
    lines.append("")

    report_text = "\n".join(lines)
    md_path = RESULTS_DIR / f"rescore_{args.tag}.md"
    txt_path = RESULTS_DIR / f"rescore_{args.tag}.txt"
    md_path.write_text(report_text, encoding="utf-8")
    txt_path.write_text(report_text, encoding="utf-8")
    print(report_text)
    print(f"[rescore] Wrote {md_path} and {txt_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())