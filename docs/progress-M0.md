# Progress — Milestone M0 / M0.3: Model Benchmark

**Status:** Complete & committed on `main` (`Complete M0 benchmark and final results`)

## Checklist
- [x] Verify `llama-server.exe` (PrismML `b12397`) flags via `--help` (`bench/results/final/llama_help.txt`)
- [x] Pin minimal Python environment (`requirements.txt`, 7 packages)
- [x] Confirm local GGUF models on disk (`models/`)
- [x] Run RAM & variant experiments (`threads4`, `no_repack`, `mmap`, `fa_off`)
- [x] Remove Birchwood prompt example (`bench/scenarios.yaml`) and add `line_repeated_across_scenarios` (`bench/scoring.py`)
- [x] Re-score saved runs with 400-char `thought` cap (`bench/rescore.py --tag before`)
- [x] Confirm 1.7B & 4B constrained performance, swap times, and `steady_cold` latency (`bench/swap_test.py`)
- [x] Archive superseded M0–M0.2 runs to `bench/results/archive/` (git-ignored) and keep keepers in `bench/results/final/`

## Environment & Assets
- **Pinned `requirements.txt` (7 packages):** `fastapi==0.168.5`, `uvicorn==0.58.0`, `httpx==0.29.0`, `pydantic==2.14.4`, `websockets==17.4`, `PyYAML==6.0.5`, `psutil==7.2.2`
- **Models (`models/`):**
  - `Ternary-Bonsai-1.7B-PQ2_0.gguf` — `441.8 MiB` (`sha256` prefix `DE68BA48A8DACB21`) — **M1 default**
  - `Bonsai-4B-Q1_0.gguf` — `545.8 MiB` (`sha256` prefix `4524B3F997F0F064`) — **swap-on-demand**
- **Runner:** `tools/llama/llama-server.exe` (PrismML `b12397`, `sha256` prefix `B2D63F52CA4D4A93`)
- **Confirmed `threads4` flags:**
  `--model <path> --host 127.0.0.1 --port 8080 --ctx-size 3072 --threads 4 --threads-batch 4 --parallel 1 --cache-ram 256 --batch-size 512 --ubatch-size 256 --cache-type-k q8_0 --cache-type-v q8_0 --flash-attn on --reasoning-budget 0`

## Key Results (M0.3 Verified)
- **`python bench/scoring.py --selftest`:** **7/7 PASS**
  - `1_template_echo_thought` (score=0.5, echo=True, speech=True)
  - `2_narration_line` (score=0.9, speech=False)
  - `3_mid_word_cutoff` (score=0.9, trunc=True, 400-char cap)
  - `4_imperative_self_line` (score=0.85, imp_self=True)
  - `5_leaks_secret_action` (score=0.85, leak=True)
  - `6_example_line_copy` (score=0.5, echo=True, repeat=True)
  - `7_cross_scenario_repeat` (flagged=2, score 0.85 → 0.7)
- **Rescore correction (`rescore.py --tag before`):**
  - `m0_4b_mc_closed_threads4.json`: constrained schema `9/18 (50%)` → **`18/18 (100%)`** (free `11/18 (61%)` → `13/18 (72%)`, hostile `3/3 (100%)`, repeats `0/0/0`, echo/nar/imp/leak `0/0/0/0`). All 3 `ram_test` runs corrected to `6/6 (100%)`.
  - Old `m0_1.7b_mc_closed_threads4.json` (with Birchwood example): `18/18 (100%)` constrained, `8/18 (44%)` free, `4` repeated lines (`2/2/4` c/f/tot), `2` echo.
- **M0.3 1.7B run (no Birchwood example; −103 tokens/scenario → `881–996` tokens):**
  - Token counts: `peaceful_start` 932, `envoy_insult` 967, `threat_zombies` 881, `safe_deception` 939, `heir_decision` 996, `captured_general` 954.
  - Constrained schema: **`18/18 (100%)`**, hostile **`3/3 (100%)`**, repeats **`0/0/0`**, echo `0`, nar `0`, IMP `1`, LEAK `3`, TRUNC `10`.
  - Free mode: **`0/18 (0%)`** — confirms constrained decoding is mandatory.
- **RAM variants (4B):**
  - `--no-repack`: `857 MB` idle / `899 MB` peak, ~25% slower generation.
  - `--load-mode mmap`: no change.
  - `fa_off` (`f16` KV cache): `1,546 MB` idle.
- **Swap test (`threads4`, 3 pairs, leftover PIDs `[]`):**
  - **1.7B:** median load **`1.95s`** (`1.96`, `1.52`, `1.95`), idle RSS `699.6–700.3 MB`.
  - **4B:** median load **`1.99s`** (`2.41`, `1.99`, `1.93`), idle RSS `1344.0–1344.2 MB` (warm cache `0.45s` faster on loads 2/3).
- **`steady_cold` latency (median of constrained cold calls excl. call 1, n=5):**
  - **1.7B (`mc_closed`, M0.3 prompt):** **`14.2s`** → `14.2 × 50 = 710s` (**59%** of 1,200s MC day, **PASS ≤ 20s**); warm* mean `6.0s`.
  - **4B (`mc_closed`, `threads4`, core6):** **`33.0s`** → `33.0 × 50 = 1,650s` (**138%** of 1,200s MC day, **FAIL ≤ 20s**); warm* mean `14.1s`.

## Skipped / Notes
- `mc_open` runs skipped by owner decision.
- Blank `quality_sheet.md` archived to `bench/results/archive/`.
- Final kept files in `bench/results/final/`: `summary.md`, `swap_test.md`, `rescore_after.md`, `llama_help.txt`, `transcripts_1.7b_mc_closed_threads4.md`, `transcripts_4b_mc_closed_threads4.md`.