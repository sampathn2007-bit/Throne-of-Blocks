from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from statistics import median
from typing import Any

import psutil

REPO_ROOT = Path(__file__).resolve().parent.parent
BENCH_DIR = REPO_ROOT / "bench"
RESULTS_DIR = BENCH_DIR / "results"

if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from run_m0 import load_config, resolve_repo_path, resolve_variant_server_cfg  # noqa: E402
from server import LlamaServer  # noqa: E402


def _running_llama_pids() -> list[int]:
    pids: list[int] = []
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            name = (proc.info.get("name") or "").lower()
            if "llama-server" in name:
                pids.append(int(proc.info["pid"]))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return pids


def main() -> int:
    cfg = load_config(BENCH_DIR / "config.yaml")
    server_exe = resolve_repo_path(cfg["llama_server"])
    server_cfg, desc = resolve_variant_server_cfg(cfg, "threads4")
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    print(f"[swap_test] Variant: threads4 — {desc}")
    print("[swap_test] Running 3 pairs: (1.7b -> stop -> 4b -> stop) x 3")

    results: list[dict[str, Any]] = []
    try:
        for rnd in range(1, 4):
            for model_key in ("1.7b", "4b"):
                model_path = resolve_repo_path(cfg["models"][model_key])
                log_path = RESULTS_DIR / f"swap_{model_key}_r{rnd}.log"
                server = LlamaServer(REPO_ROOT, server_exe, model_path, server_cfg, log_path)
                t0 = time.perf_counter()
                try:
                    server.start()
                    load_s = round(time.perf_counter() - t0, 2)
                    idle_rss = server.idle_rss_mb
                    sys_avail = server.sys_avail_after_load_mb
                finally:
                    server.stop()

                leftover = _running_llama_pids()
                row = {
                    "round": rnd,
                    "model": model_key,
                    "load_s": load_s,
                    "idle_rss_mb": idle_rss,
                    "sys_avail_after_load_mb": sys_avail,
                    "leftover_pids": leftover,
                }
                results.append(row)
                print(
                    f"[swap_test] Round {rnd} | {model_key:4s} | load={load_s:5.2f}s | "
                    f"idle_RSS={idle_rss:6.1f} MB | sys_avail={sys_avail:6.1f} MB | "
                    f"leftover={leftover}"
                )
    except KeyboardInterrupt:
        print("\n[swap_test] Interrupted by Ctrl+C.")

    times_17b = [r["load_s"] for r in results if r["model"] == "1.7b"]
    times_4b = [r["load_s"] for r in results if r["model"] == "4b"]
    med_17b = median(times_17b) if times_17b else None
    med_4b = median(times_4b) if times_4b else None

    def _cache_note(times: list[float]) -> str:
        if len(times) < 2:
            return "insufficient samples"
        later_med = median(times[1:])
        diff = times[0] - later_med
        if diff > 0.3:
            return f"yes (load 1={times[0]:.2f}s -> loads 2/3 median={later_med:.2f}s, faster by {diff:.2f}s)"
        return f"no / negligible (load 1={times[0]:.2f}s -> loads 2/3 median={later_med:.2f}s)"

    leftover_now = _running_llama_pids()
    lines = [
        "# M0.3 Swap Test (threads4)",
        "",
        "| Round | Model | Load to /health (s) | Idle RSS (MB) | Sys Avail After (MB) | Leftover PIDs |",
        "|---:|---|---:|---:|---:|---|",
    ]
    for r in results:
        lines.append(
            f"| {r['round']} | {r['model']} | {r['load_s']:.2f} | {r['idle_rss_mb']:.1f} | "
            f"{r['sys_avail_after_load_mb']:.1f} | {r['leftover_pids']} |"
        )
    lines.extend([
        "",
        f"- **1.7B median load time:** `{med_17b:.2f}s`" if med_17b is not None else "- **1.7B median load time:** n/a",
        f"- **4B median load time:** `{med_4b:.2f}s`" if med_4b is not None else "- **4B median load time:** n/a",
        f"- **1.7B warm file cache faster?:** {_cache_note(times_17b)}",
        f"- **4B warm file cache faster?:** {_cache_note(times_4b)}",
        f"- **Leftover `llama-server` PIDs at exit:** `{leftover_now}`",
        "",
    ])

    report = "\n".join(lines)
    (RESULTS_DIR / "swap_test.md").write_text(report, encoding="utf-8")
    (RESULTS_DIR / "swap_test.txt").write_text(report, encoding="utf-8")
    (RESULTS_DIR / "swap_test.json").write_text(
        json.dumps({"results": results, "median_17b_s": med_17b, "median_4b_s": med_4b, "leftover_pids": leftover_now}, indent=2),
        encoding="utf-8",
    )
    print("\n" + report)
    print(f"[swap_test] Wrote {RESULTS_DIR / 'swap_test.md'} and swap_test.txt")
    return 0 if not leftover_now else 1


if __name__ == "__main__":
    raise SystemExit(main())