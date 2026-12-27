from __future__ import annotations

import json
from pathlib import Path
from statistics import mean
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
BENCH_DIR = REPO_ROOT / "bench"
RESULTS_DIR = BENCH_DIR / "results"


def _fmt(val: float | None, digits: int = 1, suffix: str = "") -> str:
    if val is None:
        return "n/a"
    return f"{val:.{digits}f}{suffix}"


def _pct(num: int, den: int) -> str:
    if den == 0:
        return "n/a"
    return f"{(100.0 * num / den):.0f}%"


def _rate(num: int, den: int) -> float | None:
    return (num / den) if den else None


def _snip(text: str, limit: int = 150) -> str:
    clean = " ".join((text or "").replace("`", "'").split())
    return clean if len(clean) <= limit else clean[: limit - 3] + "..."


def _speed_trend(calls: list[dict[str, Any]]) -> tuple[float | None, float | None, str]:
    tps_vals = [float(c["gen_tps"]) for c in calls if c.get("gen_tps") is not None]
    if len(tps_vals) < 3:
        return (mean(tps_vals) if tps_vals else None, None, "n/a")
    k = max(1, len(tps_vals) // 3)
    first_avg = mean(tps_vals[:k])
    last_avg = mean(tps_vals[-k:])
    pct_delta = ((last_avg - first_avg) / first_avg * 100.0) if first_avg > 0 else 0.0
    return first_avg, last_avg, f"{first_avg:.1f}->{last_avg:.1f} ({pct_delta:+.0f}%)"


def _extract_stats(run: dict[str, Any], targets: dict[str, Any], starved_threshold: float) -> dict[str, Any]:
    model = str(run["model"])
    label = str(run["label"])
    variant = str(run.get("variant") or "legacy_m0")
    calls: list[dict[str, Any]] = run.get("calls", [])
    mem: dict[str, Any] = run.get("memory", {})
    ram_cap = float(targets["ram_cap_mb"][model])

    c_all = [x for x in calls if x["mode"] == "constrained"]
    f_all = [x for x in calls if x["mode"] == "free"]
    c_dec = [x for x in c_all if x["scenario_kind"] != "other"]

    cold_s = [x["wall_s"] for x in c_dec if x["cache_state"] == "cold"]
    warm_s = [x["wall_s"] for x in c_dec if x["cache_state"] == "warm"]
    all_s = [x["wall_s"] for x in c_dec]
    p_toks = [x["prompt_tokens"] for x in c_dec if x.get("prompt_tokens")]
    c_toks = [x["completion_tokens"] for x in c_dec if x.get("completion_tokens")]
    p_tps = [x["prompt_tps"] for x in c_dec if x.get("prompt_tps") is not None]
    g_tps = [x["gen_tps"] for x in c_dec if x.get("gen_tps") is not None]

    c_threats = [x for x in c_all if x["scenario_kind"] == "threat"]
    f_threats = [x for x in f_all if x["scenario_kind"] == "threat"]

    sys_before = mem.get("sys_avail_before_mb")
    sys_min = mem.get("sys_avail_min_during_run_mb")
    starved = bool(mem.get("memory_starved")) or (
        (sys_before is not None and float(sys_before) < starved_threshold)
        or (sys_min is not None and float(sys_min) < starved_threshold)
    )

    first_tps, last_tps, trend_str = _speed_trend(calls)

    return {
        "model": model,
        "label": label,
        "variant": variant,
        "quick": bool(run.get("quick")),
        "interrupted": bool(run.get("interrupted")),
        "n_calls": len(calls),
        "avg_s": mean(all_s) if all_s else None,
        "cold_s": mean(cold_s) if cold_s else None,
        "warm_s": mean(warm_s) if warm_s else None,
        "avg_ptok": mean(p_toks) if p_toks else None,
        "avg_ctok": mean(c_toks) if c_toks else None,
        "avg_ptps": mean(p_tps) if p_tps else None,
        "avg_gtps": mean(g_tps) if g_tps else None,
        "trend_str": trend_str,
        "first_tps": first_tps,
        "last_tps": last_tps,
        "idle_rss": mem.get("idle_rss_mb"),
        "peak_rss": mem.get("peak_rss_mb"),
        "peak_wset": mem.get("peak_wset_mb"),
        "sys_before": sys_before,
        "sys_after": mem.get("sys_avail_after_load_mb"),
        "sys_min": sys_min,
        "memory_starved": starved,
        "ram_cap": ram_cap,
        "json_c": _rate(sum(1 for x in c_all if x["scores"]["json_valid"]), len(c_all)),
        "json_f": _rate(sum(1 for x in f_all if x["scores"]["json_valid"]), len(f_all)),
        "schema_c": _rate(sum(1 for x in c_all if x["scores"]["schema_valid"]), len(c_all)),
        "schema_f": _rate(sum(1 for x in f_all if x["scores"]["schema_valid"]), len(f_all)),
        "hostile_c": _rate(sum(1 for x in c_threats if x["scores"].get("hostile_ok")), len(c_threats)),
        "hostile_f": _rate(sum(1 for x in f_threats if x["scores"].get("hostile_ok")), len(f_threats)),
        "echo_c": sum(1 for x in c_dec if x["scores"].get("template_echo")),
        "nar_c": sum(1 for x in c_dec if x["scores"].get("line_is_speech") is False),
        "copy_c": sum(1 for x in c_dec if x["scores"].get("line_copies_thought")),
        "trunc_c": sum(1 for x in c_dec if x["scores"].get("truncated_mid_word")),
        "n_c_dec": len(c_dec),
    }


def main() -> int:
    cfg = yaml.safe_load((BENCH_DIR / "config.yaml").read_text(encoding="utf-8"))
    targets = cfg["targets"]
    starved_mb = float(cfg["run"].get("memory_starved_avail_mb", 1500))
    mc_day_s = float(targets.get("mc_day_seconds", 1200))
    dec_per_day = int(targets.get("decisions_per_mc_day", 50))
    spd_max = float(targets["seconds_per_decision_max"])

    json_files = sorted(RESULTS_DIR.glob("m0_*.json"))
    if not json_files:
        print(f"No result files found in {RESULTS_DIR}. Run bench/run_m0.py first.")
        return 1

    runs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for jf in json_files:
        run = json.loads(jf.read_text(encoding="utf-8"))
        stats = _extract_stats(run, targets, starved_mb)
        runs.append((run, stats))

    out: list[str] = [
        "# Throne of Blocks — M0.1 Benchmark Summary",
        "",
        "Cold = rep 1 after a different scenario (note: shared system prefix may already be cached from the prior scenario).",
        "Warm = reps 2..N repeating the exact identical prompt. TTFT = skipped (non-streaming).",
        f"Memory-starved = system available RAM below {starved_mb:.0f} MB before or during run.",
        "",
        "## 1. All runs / Variant comparison",
        "",
        "| Model | Label | Variant | Quick | Idle MB | Peak MB | Cap | P.tok | C.tok | P t/s | G t/s | Cold s | Warm s | Avg s | Trend (1st->last) | Flags |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|",
    ]

    for _run, s in runs:
        flags = []
        if s["memory_starved"]:
            flags.append("MEMORY-STARVED")
        if s["interrupted"]:
            flags.append("PARTIAL")
        if s["peak_rss"] is not None and float(s["peak_rss"]) > s["ram_cap"]:
            flags.append("OVER-RAM")
        out.append(
            f"| {s['model']} | {s['label']} | {s['variant']} | {'yes' if s['quick'] else 'no'} | "
            f"{_fmt(s['idle_rss'], 0)} | {_fmt(s['peak_rss'], 0)} | {s['ram_cap']:.0f} | "
            f"{_fmt(s['avg_ptok'], 0)} | {_fmt(s['avg_ctok'], 0)} | "
            f"{_fmt(s['avg_ptps'])} | {_fmt(s['avg_gtps'])} | "
            f"{_fmt(s['cold_s'])} | {_fmt(s['warm_s'])} | {_fmt(s['avg_s'])} | "
            f"{s['trend_str']} | {', '.join(flags) or 'ok'} |"
        )

    out.extend([
        "",
        f"## 2. Minecraft-day budget ({dec_per_day} decisions vs {mc_day_s:.0f}s 20-min day)",
        "",
        "| Model | Label | Variant | Avg s x 50 | Warm s x 50 | Cold s x 50 | % of 1200s (avg) | <= 20s/dec |",
        "|---|---|---|---:|---:|---:|---:|---|",
    ])
    for _run, s in runs:
        avg_day = None if s["avg_s"] is None else s["avg_s"] * dec_per_day
        warm_day = None if s["warm_s"] is None else s["warm_s"] * dec_per_day
        cold_day = None if s["cold_s"] is None else s["cold_s"] * dec_per_day
        pct_day = None if avg_day is None else (avg_day / mc_day_s * 100.0)
        ok_txt = "n/a" if s["avg_s"] is None else ("PASS" if s["avg_s"] <= spd_max else "FAIL")
        out.append(
            f"| {s['model']} | {s['label']} | {s['variant']} | "
            f"{_fmt(avg_day, 0, 's')} | {_fmt(warm_day, 0, 's')} | {_fmt(cold_day, 0, 's')} | "
            f"{_fmt(pct_day, 0, '%')} | {ok_txt} |"
        )

    # Like-for-like same-label comparison
    labels = sorted({s["label"] for _r, s in runs})
    out.extend(["", "## 3. Like-for-like comparison (grouped by label, full runs only)", ""])
    any_full = False
    for lbl in labels:
        grp = [s for _r, s in runs if s["label"] == lbl and not s["quick"]]
        if not grp:
            continue
        any_full = True
        out.append(f"### Label: `{lbl}`")
        out.append("| Model | Variant | Peak MB | Avg s | G t/s | JSON c/f | Schema c/f | Hostile c/f | Echo/Nar/Copy/Trunc (c) | Flags |")
        out.append("|---|---|---:|---:|---:|---:|---:|---:|---|---|")
        for s in grp:
            jc = "n/a" if s["json_c"] is None else f"{s['json_c']*100:.0f}%"
            jf = "n/a" if s["json_f"] is None else f"{s['json_f']*100:.0f}%"
            sc = "n/a" if s["schema_c"] is None else f"{s['schema_c']*100:.0f}%"
            sf = "n/a" if s["schema_f"] is None else f"{s['schema_f']*100:.0f}%"
            hc = "n/a" if s["hostile_c"] is None else f"{s['hostile_c']*100:.0f}%"
            hf = "n/a" if s["hostile_f"] is None else f"{s['hostile_f']*100:.0f}%"
            flag = "MEMORY-STARVED" if s["memory_starved"] else "ok"
            out.append(
                f"| {s['model']} | {s['variant']} | {_fmt(s['peak_rss'], 0)} | {_fmt(s['avg_s'])} | "
                f"{_fmt(s['avg_gtps'])} | {jc}/{jf} | {sc}/{sf} | {hc}/{hf} | "
                f"{s['echo_c']}/{s['nar_c']}/{s['copy_c']}/{s['trunc_c']} (of {s['n_c_dec']}) | {flag} |"
            )
        out.append("")
    if not any_full:
        out.append("No full (non-quick) runs found yet.")
        out.append("")

    # Slowest & worst across full runs (or all runs if none full)
    pool_calls: list[tuple[str, dict[str, Any]]] = []
    for run, s in runs:
        tag = f"{s['model']}/{s['label']}/{s['variant']}"
        for c in run.get("calls", []):
            pool_calls.append((tag, c))

    if pool_calls:
        out.extend(["## 4. Three slowest & three worst-scoring calls", "", "**Slowest:**"])
        for tag, x in sorted(pool_calls, key=lambda t: t[1]["wall_s"], reverse=True)[:3]:
            out.append(f"- `{tag}` `{x['scenario_id']}` ({x['mode']}, rep {x['repetition']}, {x['wall_s']}s): `{_snip(x['raw_text'])}`")
        out.append("")
        out.append("**Worst-scoring:**")
        for tag, x in sorted(pool_calls, key=lambda t: (t[1]["scores"]["score"], -t[1]["wall_s"]))[:3]:
            out.append(f"- `{tag}` `{x['scenario_id']}` ({x['mode']}, rep {x['repetition']}, score={x['scores']['score']}): `{_snip(x['raw_text'])}`")
        out.append("")

    out.extend([
        "## 5. Decision note (numbers only — no automatic recommendation)",
        "",
        "Model choice (Bonsai 4B default vs Ternary 1.7B fallback) is intentionally left to the owner and Claude ",
        "using the like-for-like numbers above, the memory-starved flags, the sustained-speed trends, and the ",
        "blinded `quality_sheet.md` tally.",
        "",
    ])

    summary_text = "\n".join(out)
    md_path = RESULTS_DIR / "summary.md"
    txt_path = RESULTS_DIR / "summary.txt"
    md_path.write_text(summary_text, encoding="utf-8")
    txt_path.write_text(summary_text, encoding="utf-8")
    print(f"[report] Wrote {md_path} ({len(out)} lines)")
    print(f"[report] Wrote {txt_path} ({len(out)} lines)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())