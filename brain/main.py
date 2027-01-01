from __future__ import annotations

import asyncio
import logging

import uvicorn

from brain.api import create_app
from brain.bridge import BridgeServer
from brain.config import load_config
from brain.governor import SpeedGovernor
from brain.logging_setup import setup_logging
from brain.runner import ModelRunner
from brain.storage import Storage


async def run() -> None:
    cfg = load_config()
    setup_logging(cfg)
    log = logging.getLogger("tob.main")

    storage = Storage(cfg["storage"]["db_path"])
    governor = SpeedGovernor.from_config(cfg)
    runner = ModelRunner(cfg)
    bridge = BridgeServer(cfg, storage, governor)
    app = create_app(cfg, storage, bridge, governor, runner)

    await bridge.start()
    uv_cfg = uvicorn.Config(
        app,
        host=str(cfg["api"]["host"]),
        port=int(cfg["api"]["port"]),
        log_level="info",
    )
    server = uvicorn.Server(uv_cfg)
    try:
        log.info("Brain API starting on http://%s:%d", cfg["api"]["host"], cfg["api"]["port"])
        await server.serve()
    finally:
        log.info("Shutting down brain...")
        await bridge.stop()
        runner.stop()
        storage.close()


def main() -> None:
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()