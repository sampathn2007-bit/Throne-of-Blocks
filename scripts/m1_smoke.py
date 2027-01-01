from __future__ import annotations

import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from brain.config import load_config  # noqa: E402
from brain.gateway import ModelGateway  # noqa: E402
from brain.governor import SpeedGovernor  # noqa: E402
from brain.runner import ModelRunner  # noqa: E402
from brain.storage import Storage  # noqa: E402

SYS_PROMPT = (
    "Return ONLY valid JSON with thought (under 250 chars), "
    "action ({type, target, detail}), and line (under 160 chars spoken aloud). "
    "Pick action.type from the allowed schema enum."
)

PROMPTS_17B = [
    "You stand alone with no food and see a neutral village south.",
    "Three zombies sprint at you from 12 blocks north. You have 8 hp.",
    "A rival envoy insulted your court. Your knights are watching.",
    "Your granary is nearly empty before winter.",
    "A captured enemy general awaits sentencing in your dungeon.",
]

PROMPTS_4B = [
    "A weak rival offers peace and open gates while a bigger enemy marches north.",
    "A skeleton archer just shot you in the dark at 11 hp.",
]


def main() -> int:
    cfg = load_config()
    results_dir = REPO_ROOT / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    lines = ["# M1 Smoke Test", ""]
    all_ok = True

    with tempfile.TemporaryDirectory() as tmp:
        storage = Storage(Path(tmp) / "smoke.db")
        gov = SpeedGovernor.from_config(cfg)
        runner = ModelRunner(cfg)
        gw = ModelGateway(cfg, storage, gov, runner.base_url, lambda: runner.current_model)

        try:
            t1 = runner.start("1.7b")
            lines.append(f"- Load `1.7b`: PASS ({t1:.2f}s)")
            print(f"[PASS] load 1.7b ({t1:.2f}s)")

            for i, p in enumerate(PROMPTS_17B, 1):
                res = gw.decide([{"role": "system", "content": SYS_PROMPT}, {"role": "user", "content": p}])
                ok = bool(res["ok"])
                all_ok = all_ok and ok
                tag = "PASS" if ok else "FAIL"
                print(f"[{tag}] 1.7b #{i} outcome={res['outcome']} attempt={res['attempt']} action={res['decision']['action']['type']}")
                lines.append(f"- `1.7b` #{i}: {tag} (outcome={res['outcome']}, attempt={res['attempt']}, action={res['decision']['action']['type']})")

            t4 = runner.swap("4b")
            lines.append(f"- Swap to `4b`: PASS ({t4:.2f}s)")
            print(f"[PASS] swap -> 4b ({t4:.2f}s)")

            for i, p in enumerate(PROMPTS_4B, 1):
                res = gw.decide([{"role": "system", "content": SYS_PROMPT}, {"role": "user", "content": p}])
                ok = bool(res["ok"])
                all_ok = all_ok and ok
                tag = "PASS" if ok else "FAIL"
                print(f"[{tag}] 4b #{i} outcome={res['outcome']} attempt={res['attempt']} action={res['decision']['action']['type']}")
                lines.append(f"- `4b` #{i}: {tag} (outcome={res['outcome']}, attempt={res['attempt']}, action={res['decision']['action']['type']})")

            tb = runner.swap("1.7b")
            lines.append(f"- Swap back to `1.7b`: PASS ({tb:.2f}s)")
            print(f"[PASS] swap -> 1.7b ({tb:.2f}s)")
        except Exception as exc:
            all_ok = False
            print(f"[FAIL] {exc}")
            lines.append(f"- ERROR: `{exc}`")
        finally:
            runner.stop()
            storage.close()

    lines.append("")
    lines.append(f"**Overall:** {'PASS' if all_ok else 'FAIL'}")
    out_path = results_dir / "m1_smoke.md"
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[smoke] Wrote {out_path}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())