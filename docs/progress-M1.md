# Progress — Milestone M1: Scaffold + Bridge

**Status:** Complete & verified end-to-end (9/9)

## Checklist
- [x] Project scaffold (`brain/`, `mod/`, `scripts/`, `shared/`, `tests/`, `docs/`)
- [x] `brain/config.yaml` with all tunable numbers (no hardcoded tunables)
- [x] WebSocket bridge server (`ws://127.0.0.1:8765/bridge`) with Pydantic validation + error replies
- [x] Constrained-only model gateway (`response_format: json_schema`, retry once, fallback chain, SQLite logging)
- [x] Speed governor skeleton + unit tests
- [x] SQLite storage + FastAPI dashboard API (`http://127.0.0.1:8000`)
- [x] `scripts/m1_smoke.py` passing against real `llama-server.exe` (1.7B + 4B swap)
- [x] Fabric 26.3 mod connects in-world (`throne_of_blocks`), displays `say`, moves `TestRuler` (`c_1`) on `ruler_action` `goto`, auto-reconnects on brain restart
- [x] Clean shutdown and mod jar removal verified (`Test-Path` = `False`)

## Files Added / Updated
- **Shared & config:** `shared/action_menu.json`, `brain/config.yaml`, `brain/db_schema.sql`, `docs/progress-M0.md`, `docs/progress-M1.md`
- **Python brain (`brain/`):** `__init__.py`, `config.py`, `logging_setup.py`, `storage.py`, `schemas.py`, `governor.py`, `runner.py`, `gateway.py`, `bridge.py`, `api.py`, `main.py`
- **Tests (stdlib `unittest`):** `tests/test_governor.py`, `tests/test_gateway.py`, `tests/test_bridge.py`
- **Scripts:** `scripts/fetch-models.ps1`, `scripts/m1_smoke.py`, `scripts/run-brain.ps1`, `scripts/run-project.ps1`, `scripts/test_bridge_live.ps1`
- **Fabric mod (`mod/`, MC 26.3, Java 25):** `gradle.properties`, `settings.gradle`, `build.gradle`, `src/main/resources/fabric.mod.json`, `src/main/java/com/throneofblocks/{BridgeClient,TestRulerController,ThroneOfBlocksMod}.java`
- **Untouched:** `README.md`, `docs/bridge.md`, `bench/`, `requirements.txt`

## Verified Test Results
- **`python -m unittest discover -s tests -v`:** `Ran 8 tests in 0.364s — OK`
  - `test_bridge.py`: 1/1 OK (`test_handshake_all_messages_and_error`)
  - `test_gateway.py`: 3/3 OK (`test_cap_trimming_and_cjk_removal`, `test_fallback_after_two_failures`, `test_retry_once_succeeds_and_uses_constrained_mode`)
  - `test_governor.py`: 4/4 OK (`test_allows_when_idle_and_healthy`, `test_blocks_at_busy_cap_and_recovers_after_window`, `test_blocks_low_tps_and_low_ram`, `test_cool_mode_uses_lower_cap`)
- **`.\scripts\fetch-models.ps1`:** `[fetch-models] All required local assets verified.`
- **`python scripts/m1_smoke.py` (`results/m1_smoke.md`):** **Overall: PASS**
  - Load `1.7b`: PASS (`10.08s`)
  - `1.7b` #1–#5: PASS (`outcome=ok`, `attempt=1`: `set_population_policy`, `fight`, `defend`, `recruit`, `capture`)
  - Swap to `4b`: PASS (`1.08s`)
  - `4b` #1–#2: PASS (`outcome=ok`, `attempt=1`: `declare_war`, `defend`; stripped 1 non-ASCII/CJK char from `line`)
  - Swap back to `1.7b`: PASS (`0.80s`)
- **`.\gradlew build --offline` (in `mod/`):** `BUILD SUCCESSFUL in 6s` (`Fabric Loom: 1.20.2`, MC `26.3`, Loader `0.20.1`, Fabric API `0.169.4+26.3`, Java `25`).
  - Output: `mod/build/libs/throne-of-blocks-0.1.0.jar` (`13,295` bytes), `throne-of-blocks-0.1.0-sources.jar` (`6,124` bytes).
- **Live MC 26.3 bridge (world `throne_of_blocks`):**
  - `GET /status`: `bridge_connected: true`, `busy_ratio: 0.0`, `may_call_model: false` during chunk-load dip (`last_tps: 11.2`); later `world_stats`: `tps: 20.0`, `entities: 1`, `players: 1`, `dynasties: 1`, `jvm_used_mb: 660` → `844` → `1870` (under `-Xmx2560M`).
  - `say` (`ord_say_1`, tick `9032`): displayed `[ThroneOfBlocks] Hello from the M1 bridge!` in MC chat; `order_result: completed` (tick `9045`).
  - `ruler_action` `goto` (`ord_goto_1`, target `(70, 77, -47)`, tick `9032`): `accepted` (tick `9045`) → `completed` (tick `9068`, ~1.12s).
  - `state_update` (`c_1`): `(64, 77, -47)` → `(70, 77, -46)`.
  - Brain restart auto-reconnect: restarted `.\scripts\run-brain.ps1` without closing MC; reconnected in ~5s (`23:50:22` → `23:50:27`).
  - `scripts/test_bridge_live.ps1`: displayed `[ThroneOfBlocks] Live bridge test OK!` in MC chat; `c_1` at `(70, 77, -46)`; clean shutdown (`Shutting down brain...`).
  - Jar cleanup after closing MC: `Test-Path "$env:APPDATA\.minecraft\mods\fabric\26.3\throne-of-blocks-0.1.0.jar"` → `False`.

## Local Fixes & Known Contract Differences
- Renamed `brain/governer.py` → `governor.py`, `scripts/sun-project.ps1` → `run-project.ps1`, moved `mod/src/main/java/throneofblocks` → `mod/src/main/java/com/throneofblocks/`, removed leftover Fabric starter template files (`com/example`, `modid.mixins.json`, `assets`, `src/client`).
- Updated `mod/build.gradle` for unobfuscated MC 26.3 (`net.fabricmc.fabric-loom` `1.20-SNAPSHOT` / `1.20.2`, no `mappings`, `implementation` instead of `modImplementation`) and `mod/gradle.properties` (`loader_version=0.20.1`, `fabric_version=0.169.4+26.3`).
- Patched `TestRulerController.java` for MC 26.3 API rename: `level.getSharedSpawnPos()` → `level.getLevelData().getRespawnData().pos()`.
- Updated `scripts/run-project.ps1` to target `%AppData%\.minecraft\mods\fabric\26.3\` (matches user's `version-mod-sorter 0.2.1` folder setup; cleans both root `mods\` and `mods\fabric\26.3\`).
- Fixed PowerShell 5.1 array unwrapping in `scripts/test_bridge_live.ps1` (`| ForEach-Object { $_ }`).
- **Minor follow-ups for M2:**
  - `sendFakeStateUpdate`: `(int) (-47 + 0.5)` truncates `-46.5` → `-46`; switch to `(int) Math.floor(p.getZ())`.
  - Extra mods present locally: `lambdynamiclights-4.13.1+26.3.jar` in `mods\fabric\26.3\`, plus `tl_skin_cape_fabric_26.3-1.38.jar` and `version-mod-sorter-0.2.1.jar` in root `mods\`.
  - Reconcile the 5 `docs/bridge.md` v1.0 differences in M2: decision caps (`600/80/200/300` vs `400/60/120/160`), API paths (`/api/...` vs `/health`, `/status`, etc.), `order_result.status` (`rejected`+`not_implemented` vs `not_implemented`), missing `spawn_character` message, and config path (`config/ports.yaml` vs `brain/config.yaml`).

## How to Run
```powershell
.venv\Scripts\Activate.ps1
.\scripts\run-project.ps1        # Launch terminal FIRST (waits for MOD ON), then open MC (Fabric 26.3, 2560 MB)
# In Terminal 2 (once in 'throne_of_blocks' world, press F3+P):
.\scripts\test_bridge_live.ps1
# For Python-only restarts without closing MC:
.\scripts\run-brain.ps1
# Stop cleanly: close MC FIRST, then Ctrl+C Terminal 1 (prints MOD OFF)