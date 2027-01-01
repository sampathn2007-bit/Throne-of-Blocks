from __future__ import annotations

import asyncio
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel

from brain.bridge import BridgeServer
from brain.governor import SpeedGovernor
from brain.runner import ModelRunner
from brain.storage import Storage


class DevSendRequest(BaseModel):
    type: str
    payload: dict[str, Any]


def create_app(
    cfg: dict[str, Any],
    storage: Storage,
    bridge: BridgeServer,
    governor: SpeedGovernor,
    runner: ModelRunner,
) -> FastAPI:
    app = FastAPI(title="Throne of Blocks Brain API", version="0.1.0")
    api_cfg = cfg.get("api", {})
    default_limit = int(api_cfg.get("default_limit", 50))
    max_limit = int(api_cfg.get("max_limit", 500))

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {"ok": True}

    @app.get("/status")
    async def status() -> dict[str, Any]:
        return {
            "bridge_connected": bridge.connected,
            "model_loaded": runner.current_model if runner.is_running else None,
            "busy_ratio": round(governor.busy_ratio(), 4),
            "may_call_model": governor.may_call_model(),
            "last_tps": governor.last_tps,
        }

    @app.get("/messages")
    async def messages(limit: int = Query(default=default_limit, ge=1, le=max_limit)) -> list[dict[str, Any]]:
        return storage.get_messages(limit)

    @app.get("/model_calls")
    async def model_calls(limit: int = Query(default=default_limit, ge=1, le=max_limit)) -> list[dict[str, Any]]:
        return storage.get_model_calls(limit)

    @app.post("/dev/send")
    async def dev_send(req: DevSendRequest) -> dict[str, Any]:
        if not bridge.connected:
            raise HTTPException(status_code=503, detail="No mod connected")
        try:
            frame = await bridge.send_order(req.type, req.payload)
            return {"ok": True, "frame": frame}
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/dev/model_swap")
    async def dev_model_swap(model: str = Query(pattern=r"^(1\.7b|4b)$")) -> dict[str, Any]:
        try:
            elapsed = await asyncio.to_thread(runner.swap, model)
            return {"ok": True, "model": runner.current_model, "load_s": elapsed}
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    return app