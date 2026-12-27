# M0 Benchmark

Measures speed, RAM, JSON/schema reliability, and hostile-scenario behavior of Bonsai 4B (1-bit) and Ternary 1.7B using your local PrismML `llama-server.exe`.

## Commands (run from repo root in VS Code PowerShell with `.venv` active)

```powershell
# 1. Verify paths, --help flags, server startup, tiny request, clean shutdown
python bench/run_m0.py --check

# 2. Quick smoke test (2 scenarios, 2 reps)
python bench/run_m0.py --model 4b --label mc_closed --quick

# 3. Full runs
python bench/run_m0.py --model 4b --label mc_closed
python bench/run_m0.py --model 1.7b --label mc_closed
python bench/run_m0.py --model 4b --label mc_open

# 4. Build summary report
python bench/report.py