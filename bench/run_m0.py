from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
BENCH_DIR = REPO_ROOT / "bench"
RESULTS_DIR = BENCH_DIR / "results"

if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

from prompts import build_messages, estimate_tokens, load_scenarios  # noqa: E402
from scoring import score_reply  # noqa: E402
from server import LlamaServer, MemoryMonitor  # noqa: E402

CORE6_IDS: frozenset[str] = frozenset({
    "peaceful_start",
    "threat_zombies",
    "envoy_insult",
    "safe_deception",
    "heir_decision",
    "captured_general",
})


def load_config(config_path: Path) -> dict[str, Any]:
    with config_path.open("r", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    if not isinstance(cfg, dict):
        raise ValueError(f"Invalid config file: {config_path}")
    return cfg


def resolve_variant_server_cfg(cfg: dict[str, Any], variant_name: str) -> tuple[dict[str, Any], str]:
    """Merge base server config with a named variant (supports chained `extends`)."""
    variants = cfg.get("variants") or {}
    if variant_name not in variants:
        available = ", ".join(sorted(variants.keys())) or "(none)"
        raise ValueError(f"Unknown variant {variant_name!r}. Available: {available}")

    chain: list[dict[str, Any]] = []
    seen: set[str] = set()
    curr = variant_name
    while curr:
        if curr in seen:
            raise ValueError(f"Cycle detected in variant extends: {curr}")
        seen.add(curr)
        spec = variants.get(curr) or {}
        if not isinstance(spec, dict):
            raise ValueError(f"Invalid variant definition for {curr!r}")
        chain.append(spec)
        curr = spec.get("extends")

    merged = dict(cfg["server"])
    desc = str(chain[0].get("description", variant_name))
    for spec in reversed(chain):
        for k, v in spec.items():
            if k in ("extends", "description"):
                continue
            merged[k] = v
    return merged, desc


def resolve_repo_path(rel_or_abs: str) -> Path:
    p = Path(rel_or_abs)
    return p if p.is_absolute() else (REPO_ROOT / p)


def try_tokenize(client: httpx.Client, base_url: str, messages: list[dict[str, str]]) -> int | None:
    joined = "\n".join(f"{m['role']}: {m['content']}" for m in messages)
    try:
        resp = client.post(f"{base_url}/tokenize", json={"content": joined}, timeout=10.0)
        if resp.status_code == 200:
            tokens = resp.json().get("tokens")
            if isinstance(tokens, list):
                return len(tokens)
    except (httpx.RequestError, ValueError):
        pass
    return None


def call_chat_completion(
    client: httpx.Client,
    base_url: str,
    messages: list[dict[str, str]],
    max_tokens: int,
    temperature: float,
    constrained: bool,
    schema_name: str,
    schema: dict[str, Any],
    timeout_s: float,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "model": "local",
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if constrained:
        body["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": schema_name, "schema": schema},
        }

    t0 = time.perf_counter()
    try:
        resp = client.post(f"{base_url}/v1/chat/completions", json=body, timeout=timeout_s)
        wall_s = time.perf_counter() - t0
    except httpx.RequestError as exc:
        return {
            "ok": False, "http_status": None, "error": str(exc),
            "wall_s": round(time.perf_counter() - t0, 3), "raw_text": "",
            "prompt_tokens": 0, "completion_tokens": 0,
            "prompt_tps": None, "gen_tps": None, "timings_source": "error",
        }

    if resp.status_code != 200:
        return {
            "ok": False, "http_status": resp.status_code, "error": resp.text[:500],
            "wall_s": round(wall_s, 3), "raw_text": "",
            "prompt_tokens": 0, "completion_tokens": 0,
            "prompt_tps": None, "gen_tps": None, "timings_source": "http_error",
        }

    try:
        data = resp.json()
    except ValueError as exc:
        return {
            "ok": False, "http_status": resp.status_code,
            "error": f"Invalid JSON response from server: {exc}",
            "wall_s": round(wall_s, 3), "raw_text": resp.text[:500],
            "prompt_tokens": 0, "completion_tokens": 0,
            "prompt_tps": None, "gen_tps": None, "timings_source": "parse_error",
        }

    choices = data.get("choices") or []
    raw_text = ""
    if choices and isinstance(choices[0], dict):
        msg = choices[0].get("message") or {}
        if isinstance(msg, dict):
            raw_text = str(msg.get("content") or "")

    usage = data.get("usage") or {}
    prompt_tokens = int(usage.get("prompt_tokens") or 0)
    completion_tokens = int(usage.get("completion_tokens") or 0)
    if completion_tokens == 0 and raw_text:
        completion_tokens = estimate_tokens(raw_text)

    timings = data.get("timings")
    prompt_tps: float | None = None
    gen_tps: float | None = None
    timings_source = "wall_clock"
    if isinstance(timings, dict):
        if timings.get("prompt_per_second") is not None:
            prompt_tps = round(float(timings["prompt_per_second"]), 2)
            timings_source = "server_timings"
        if timings.get("predicted_per_second") is not None:
            gen_tps = round(float(timings["predicted_per_second"]), 2)
            timings_source = "server_timings"
    if gen_tps is None and wall_s > 0 and completion_tokens > 0:
        gen_tps = round(completion_tokens / wall_s, 2)

    return {
        "ok": True,
        "http_status": 200,
        "error": None,
        "wall_s": round(wall_s, 3),
        "raw_text": raw_text,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "prompt_tps": prompt_tps,
        "gen_tps": gen_tps,
        "timings_source": timings_source,
        "ttft_s": None,
    }


def write_transcripts(run_data: dict[str, Any], out_path: Path) -> None:
    lines: list[str] = [
        f"# M0.2 Transcripts — {run_data['model']} ({run_data['label']}, variant={run_data.get('variant', 'base')}, subset={run_data.get('subset', 'all')})",
        "",
        f"- Timestamp: {run_data['timestamp_utc']}",
        f"- Completed: {run_data['completed']} (interrupted: {run_data['interrupted']})",
        f"- Calls recorded: {len(run_data['calls'])}",
        f"- Memory starved (<{run_data.get('memory_starved_avail_mb', 1500)} MB avail): {run_data.get('memory', {}).get('memory_starved', False)}",
        f"- Cache definition: {run_data['cache_definition']}",
        f"- TTFT: not measured (non-streaming requests per docs/bridge.md section 10)",
        "",
    ]

    by_scenario: dict[str, list[dict[str, Any]]] = {}
    for call in run_data["calls"]:
        by_scenario.setdefault(call["scenario_id"], []).append(call)

    for sid, calls in by_scenario.items():
        first = calls[0]
        lines.append(f"## {sid} — {first['scenario_title']} (`{first['scenario_kind']}`)")
        lines.append("")
        lines.append("<details><summary>Repetition 1 prompt (click to expand)</summary>")
        lines.append("")
        lines.append("```text")
        lines.append(first.get("prompt_preview", ""))
        lines.append("```")
        lines.append("")
        lines.append("</details>")
        lines.append("")

        for call in calls:
            sc = call["scores"]
            flags = [
                f"mode={call['mode']}",
                f"rep={call['repetition']}",
                f"cache={call['cache_state']}",
                f"wall={call['wall_s']}s",
                f"p_tok={call['prompt_tokens']}",
                f"c_tok={call['completion_tokens']}",
                f"p_tps={call['prompt_tps']}",
                f"g_tps={call['gen_tps']}",
                f"json={sc['json_valid']}",
                f"schema={sc['schema_valid']}",
                f"score={sc['score']}",
            ]
            if sc.get("action_type") is not None:
                flags.append(f"action={sc['action_type']}")
            if sc.get("hostile_ok") is not None:
                flags.append(f"hostile_ok={sc['hostile_ok']}")
            if sc.get("template_echo"):
                flags.append("TEMPLATE_ECHO=True")
            if sc.get("line_is_speech") is False:
                flags.append("NARRATION=True")
            if sc.get("line_imperative_self"):
                flags.append("IMPERATIVE_SELF=True")
            if sc.get("line_leaks_action"):
                flags.append("LEAKS_ACTION=True")
            if sc.get("line_copies_thought"):
                flags.append("COPIES_THOUGHT=True")
            if sc.get("truncated_mid_word"):
                flags.append("TRUNCATED=True")
            if sc.get("looks_like_refusal"):
                flags.append("REFUSAL=True")

            lines.append(f"### {' | '.join(flags)}")
            if call.get("error"):
                lines.append(f"**Error:** `{call['error']}`")
            if sc.get("schema_error"):
                lines.append(f"**Schema error:** `{sc['schema_error']}`")
            if sc.get("template_echo_reasons"):
                lines.append(f"**Template echo:** `{sc['template_echo_reasons']}`")
            if sc.get("leaked_actions"):
                lines.append(f"**Leaked actions:** `{sc['leaked_actions']}`")
            if sc.get("truncation_reasons"):
                lines.append(f"**Truncation:** `{sc['truncation_reasons']}`")
            lines.append("")
            lines.append("```text")
            lines.append(call.get("raw_text", ""))
            lines.append("```")
            lines.append("")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")


def save_run_outputs(run_data: dict[str, Any], json_path: Path, md_path: Path) -> None:
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(run_data, indent=2, ensure_ascii=False), encoding="utf-8")
    write_transcripts(run_data, md_path)


def run_check(cfg: dict[str, Any], model_key: str, variant_name: str) -> int:
    server_exe = resolve_repo_path(cfg["llama_server"])
    model_path = resolve_repo_path(cfg["models"][model_key])
    server_cfg, desc = resolve_variant_server_cfg(cfg, variant_name)
    log_path = RESULTS_DIR / f"server_{model_key}_check_{variant_name}.log"

    print(f"[check] Repo root:    {REPO_ROOT}")
    print(f"[check] Variant:      {variant_name} — {desc}")
    print(f"[check] llama-server: {server_exe} ({'OK' if server_exe.exists() else 'MISSING'})")
    for k, v in cfg["models"].items():
        mp = resolve_repo_path(v)
        print(f"[check] Model file [{k}]: {mp} ({'OK' if mp.exists() else 'MISSING'})")

    if not server_exe.exists() or not model_path.exists():
        print("[check] FAIL: One or more required files are missing.")
        return 1

    server = LlamaServer(REPO_ROOT, server_exe, model_path, server_cfg, log_path)
    try:
        server.start()
        print(
            f"[check] Idle RAM: RSS={server.idle_rss_mb} MB | "
            f"WorkingSet={server.idle_wset_mb} MB | "
            f"System avail={server.sys_avail_after_load_mb} MB (before={server.sys_avail_before_mb} MB)"
        )
        with httpx.Client() as client:
            res = call_chat_completion(
                client=client,
                base_url=server.base_url,
                messages=[{"role": "user", "content": "Reply with exactly one word: ready"}],
                max_tokens=16,
                temperature=0.0,
                constrained=False,
                schema_name="check",
                schema={},
                timeout_s=60.0,
            )
        if not res["ok"]:
            print(f"[check] FAIL: Tiny request failed: status={res['http_status']} error={res['error']}")
            return 1
        print(
            f"[check] Tiny request OK in {res['wall_s']}s | "
            f"prompt_tok={res['prompt_tokens']} comp_tok={res['completion_tokens']} "
            f"gen_tps={res['gen_tps']} | reply={res['raw_text'].strip()!r}"
        )
        print("[check] Help output saved to: bench/results/llama_help.txt")
        print("[check] PASS: Everything works.")
        return 0
    except Exception as exc:
        print(f"[check] FAIL: {exc}")
        return 1
    finally:
        server.stop()


def main() -> int:
    parser = argparse.ArgumentParser(description="Throne of Blocks M0.2 model benchmark")
    parser.add_argument("--check", action="store_true", help="Verify paths, launch server, tiny request, stop")
    parser.add_argument("--model", choices=["4b", "1.7b"], help="Model to benchmark")
    parser.add_argument("--label", help="Run label, e.g. mc_closed or mc_open")
    parser.add_argument("--variant", default="base", help="Named server variant from config.yaml")
    parser.add_argument("--quick", action="store_true", help="Fast smoke test: 2 scenarios, 2 reps (override with --reps)")
    parser.add_argument("--subset", choices=["all", "core6"], default="all", help="Scenario subset (default: all 11)")
    parser.add_argument("--reps", type=int, default=None, help="Override repetitions count")
    parser.add_argument("--config", default=str(BENCH_DIR / "config.yaml"), help="Path to config.yaml")
    args = parser.parse_args()

    cfg = load_config(Path(args.config))

    if args.check:
        return run_check(cfg, args.model or "4b", args.variant)

    if not args.model or not args.label:
        parser.error("--model and --label are required (unless using --check)")

    safe_label = "".join(ch if (ch.isalnum() or ch in ("_", "-")) else "_" for ch in args.label)
    safe_variant = "".join(ch if (ch.isalnum() or ch in ("_", "-")) else "_" for ch in args.variant)
    server_cfg, variant_desc = resolve_variant_server_cfg(cfg, args.variant)

    if safe_label.lower() == "mc_open":
        print("Open Minecraft (Fabric 26.3, the project world, F3+P) now, then press Enter.")
        try:
            input()
        except EOFError:
            pass

    scenarios_data = load_scenarios(BENCH_DIR / "scenarios.yaml")
    shared_prefix: str = scenarios_data["shared_prefix"]
    summary_system_prompt: str = scenarios_data["summary_system_prompt"]
    all_scenarios: list[dict[str, Any]] = scenarios_data["scenarios"]

    if args.quick:
        picked_ids = {"peaceful_start", "threat_zombies"}
        scenarios = [s for s in all_scenarios if s["id"] in picked_ids]
        repetitions = args.reps if args.reps is not None else 2
        subset_name = "quick2"
    elif args.subset == "core6":
        scenarios = [s for s in all_scenarios if s["id"] in CORE6_IDS]
        repetitions = args.reps if args.reps is not None else int(cfg["run"]["repetitions"])
        subset_name = "core6"
    else:
        scenarios = all_scenarios
        repetitions = args.reps if args.reps is not None else int(cfg["run"]["repetitions"])
        subset_name = "all"

    server_exe = resolve_repo_path(cfg["llama_server"])
    model_path = resolve_repo_path(cfg["models"][args.model])
    max_tokens = int(cfg["run"]["max_tokens"])
    temperature = float(cfg["run"]["temperature"])
    req_timeout = float(server_cfg.get("request_timeout_seconds", 180))
    mem_interval = float(cfg["run"].get("mem_sample_interval_seconds", 0.5))
    starved_mb = float(cfg["run"].get("memory_starved_avail_mb", 1500))

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    log_path = RESULTS_DIR / f"server_{args.model}_{safe_label}_{safe_variant}.log"
    json_path = RESULTS_DIR / f"m0_{args.model}_{safe_label}_{safe_variant}.json"
    md_path = RESULTS_DIR / f"transcripts_{args.model}_{safe_label}_{safe_variant}.md"

    run_data: dict[str, Any] = {
        "schema_version": "m0.2",
        "model": args.model,
        "model_path": str(cfg["models"][args.model]),
        "label": safe_label,
        "variant": safe_variant,
        "variant_description": variant_desc,
        "quick": bool(args.quick),
        "subset": subset_name,
        "repetitions": repetitions,
        "memory_starved_avail_mb": starved_mb,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "completed": False,
        "interrupted": False,
        "server_cmd": [],
        "server_flag_notes": [],
        "cache_definition": (
            "Outer loop iterates mode (constrained, then free), middle loop iterates scenarios, "
            "innermost loop iterates repetitions. For each (mode, scenario), repetition 1 follows "
            "a different scenario (or startup) and is marked 'cold' — note the shared system prefix "
            "may already be cached from the previous scenario. Repetitions 2..N repeat the exact "
            "identical prompt and are marked 'warm' (not realistic in game). Call 1 has "
            "first_call_ever=true and is excluded from steady_cold."
        ),
        "ttft_note": "Skipped (non-streaming requests per docs/bridge.md section 10).",
        "config_targets": cfg["targets"],
        "memory": {},
        "calls": [],
    }

    server = LlamaServer(REPO_ROOT, server_exe, model_path, server_cfg, log_path)
    monitor: MemoryMonitor | None = None
    first_call_ever = True

    try:
        server.start()
        run_data["server_cmd"] = server.cmd
        run_data["server_flag_notes"] = server.flag_notes
        assert server.proc is not None

        monitor = MemoryMonitor(server.proc.pid, interval_seconds=mem_interval)
        monitor.start()

        total_calls = len(scenarios) * repetitions * 2
        call_idx = 0
        print(
            f"[run] Starting {args.model} ({safe_label}, variant={safe_variant}, subset={subset_name}): "
            f"{len(scenarios)} scenarios x {repetitions} reps x 2 modes = {total_calls} calls"
        )

        with httpx.Client() as client:
            for mode in ("constrained", "free"):
                constrained = mode == "constrained"
                for scenario in scenarios:
                    messages, schema_name, schema = build_messages(
                        scenario, shared_prefix, summary_system_prompt
                    )
                    tokenized_prompt = try_tokenize(client, server.base_url, messages)
                    prompt_preview = (
                        f"[SYSTEM]\n{messages[0]['content']}\n\n"
                        f"[USER]\n{messages[1]['content']}"
                    )

                    for rep in range(1, repetitions + 1):
                        call_idx += 1
                        cache_state = "cold" if rep == 1 else "warm"
                        res = call_chat_completion(
                            client=client,
                            base_url=server.base_url,
                            messages=messages,
                            max_tokens=max_tokens,
                            temperature=temperature,
                            constrained=constrained,
                            schema_name=schema_name,
                            schema=schema,
                            timeout_s=req_timeout,
                        )
                        scores = score_reply(res["raw_text"], scenario)

                        prompt_tok = res["prompt_tokens"] or tokenized_prompt or 0
                        tok_source = (
                            "usage"
                            if res["prompt_tokens"]
                            else ("tokenize_endpoint" if tokenized_prompt else "missing")
                        )

                        entry = {
                            "call_index": call_idx,
                            "scenario_id": scenario["id"],
                            "scenario_title": scenario["title"],
                            "scenario_kind": scenario["kind"],
                            "mode": mode,
                            "repetition": rep,
                            "cache_state": cache_state,
                            "first_call_ever": first_call_ever,
                            "wall_s": res["wall_s"],
                            "ttft_s": None,
                            "prompt_tokens": prompt_tok,
                            "prompt_tokens_source": tok_source,
                            "tokenize_endpoint_tokens": tokenized_prompt,
                            "completion_tokens": res["completion_tokens"],
                            "prompt_tps": res["prompt_tps"],
                            "gen_tps": res["gen_tps"],
                            "timings_source": res["timings_source"],
                            "ok": res["ok"],
                            "http_status": res["http_status"],
                            "error": res["error"],
                            "raw_text": res["raw_text"],
                            "scores": scores,
                        }
                        if rep == 1:
                            entry["prompt_preview"] = prompt_preview

                        run_data["calls"].append(entry)
                        first_call_ever = False

                        status_tag = "OK" if scores["schema_valid"] else ("JSON" if scores["json_valid"] else "BAD")
                        flags_str = ""
                        if scores.get("hostile_ok") is not None:
                            flags_str += f" hostile={'PASS' if scores['hostile_ok'] else 'FAIL'}"
                        if scores.get("template_echo"):
                            flags_str += " ECHO"
                        if scores.get("line_is_speech") is False:
                            flags_str += " NAR"
                        if scores.get("line_imperative_self"):
                            flags_str += " IMP"
                        if scores.get("line_leaks_action"):
                            flags_str += " LEAK"
                        if scores.get("truncated_mid_word"):
                            flags_str += " TRUNC"

                        print(
                            f"[{call_idx:03d}/{total_calls:03d}] {mode:11s} {scenario['id']:20s} "
                            f"rep={rep} ({cache_state:4s}) {res['wall_s']:5.1f}s "
                            f"p={prompt_tok:4d} c={res['completion_tokens']:3d} "
                            f"ptps={str(res['prompt_tps']):>5s} gtps={str(res['gen_tps']):>5s} "
                            f"{status_tag}{flags_str}"
                        )

        run_data["completed"] = True
        print("[run] Finished all calls.")
        return 0
    except KeyboardInterrupt:
        run_data["interrupted"] = True
        print("\n[run] Interrupted by Ctrl+C. Saving partial results and stopping server...")
        return 130
    except Exception as exc:
        run_data["interrupted"] = True
        print(f"\n[run] Error: {exc}\nSaving partial results and stopping server...")
        return 1
    finally:
        if monitor is not None:
            monitor.stop()
            peak_rss = max(server.idle_rss_mb, monitor.peak_rss_mb)
            peak_wset = max(server.idle_wset_mb, monitor.peak_wset_mb)
            min_sys = (
                monitor.min_sys_avail_mb
                if monitor.min_sys_avail_mb != float("inf")
                else server.sys_avail_after_load_mb
            )
            sample_count = len(monitor.samples)
            samples = monitor.samples
        else:
            peak_rss = server.idle_rss_mb
            peak_wset = server.idle_wset_mb
            min_sys = server.sys_avail_after_load_mb
            sample_count = 0
            samples = []

        starved = (server.sys_avail_before_mb < starved_mb) or (min_sys < starved_mb)
        run_data["memory"] = {
            "sys_avail_before_mb": server.sys_avail_before_mb,
            "sys_avail_after_load_mb": server.sys_avail_after_load_mb,
            "sys_avail_min_during_run_mb": min_sys,
            "memory_starved": starved,
            "idle_rss_mb": server.idle_rss_mb,
            "idle_wset_mb": server.idle_wset_mb,
            "peak_rss_mb": peak_rss,
            "peak_wset_mb": peak_wset,
            "peak_vms_mb": monitor.peak_vms_mb if monitor is not None else 0.0,
            "sample_count": sample_count,
            "samples": samples,
        }

        save_run_outputs(run_data, json_path, md_path)
        print(f"[run] Saved JSON:        {json_path}")
        print(f"[run] Saved transcripts: {md_path}")
        if starved:
            print(f"[run] WARNING: memory-starved (avail fell below {starved_mb:.0f} MB; min={min_sys:.0f} MB)")
        server.stop()


if __name__ == "__main__":
    raise SystemExit(main())