from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import OrderedDict
from typing import Any

from pydantic import ValidationError
from websockets.asyncio.server import ServerConnection, serve
from websockets.exceptions import ConnectionClosed

from brain.governor import SpeedGovernor
from brain.schemas import (
    Envelope,
    INBOUND_PAYLOAD_MODELS,
    OUTBOUND_PAYLOAD_MODELS,
    new_msg_id,
)
from brain.storage import Storage

log = logging.getLogger("tob.bridge")


class BridgeServer:
    """WebSocket bridge server on localhost. Validates every frame with Pydantic."""

    def __init__(
        self,
        cfg: dict[str, Any],
        storage: Storage,
        governor: SpeedGovernor,
    ) -> None:
        self.cfg = cfg["bridge"]
        self.host = str(self.cfg["host"])
        self.port = int(self.cfg["port"])
        self.path = str(self.cfg.get("path", "/bridge"))
        self.protocol_v = int(self.cfg.get("protocol_version", 1))
        self.storage = storage
        self.governor = governor
        self._dedup_cap = int(cfg.get("storage", {}).get("dedup_event_cache_size", 2000))
        self._seen_events: OrderedDict[str, None] = OrderedDict()
        self._conn: ServerConnection | None = None
        self._server: Any = None
        self._last_tick: int | None = None

    @property
    def connected(self) -> bool:
        return self._conn is not None

    @property
    def last_tick(self) -> int | None:
        return self._last_tick

    def _record_event_id(self, event_id: str) -> bool:
        """Returns True if event_id is new, False if duplicate."""
        if event_id in self._seen_events:
            return False
        self._seen_events[event_id] = None
        while len(self._seen_events) > self._dedup_cap:
            self._seen_events.popitem(last=False)
        return True

    async def start(self) -> None:
        self._server = await serve(
            self._handle_client,
            self.host,
            self.port,
            max_size=int(self.cfg.get("max_message_bytes", 262144)),
        )
        log.info("Bridge listening on ws://%s:%d%s", self.host, self.port, self.path)

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
        self._conn = None

    async def _send_frame(
        self,
        ws: ServerConnection,
        msg_type: str,
        payload: dict[str, Any],
        reply_to: str | None = None,
    ) -> dict[str, Any]:
        frame = {
            "v": self.protocol_v,
            "type": msg_type,
            "id": new_msg_id(),
            "tick": self._last_tick,
            "reply_to": reply_to,
            "payload": payload,
        }
        await ws.send(json.dumps(frame, ensure_ascii=False))
        self.storage.log_message("out", frame["id"], msg_type, frame["tick"], reply_to, payload)
        return frame

    async def _send_error(
        self,
        ws: ServerConnection,
        code: str,
        message: str,
        about: str | None = None,
    ) -> None:
        log.warning("Bridge error (%s) about=%s: %s", code, about, message)
        await self._send_frame(
            ws,
            "error",
            {"code": code, "message": message, "about": about},
            reply_to=about,
        )

    async def send_order(self, msg_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        if msg_type not in OUTBOUND_PAYLOAD_MODELS:
            raise ValueError(f"Unknown outbound message type: {msg_type!r}")
        if self._conn is None:
            raise RuntimeError("No mod connected to bridge")
        validated = OUTBOUND_PAYLOAD_MODELS[msg_type].model_validate(payload)
        return await self._send_frame(self._conn, msg_type, validated.model_dump())

    async def _heartbeat_loop(self, ws: ServerConnection) -> None:
        interval = float(self.cfg.get("heartbeat_interval_s", 10.0))
        while True:
            await asyncio.sleep(interval)
            await self._send_frame(ws, "ping", {})

    async def _handle_client(self, ws: ServerConnection) -> None:
        req = getattr(ws, "request", None)
        req_path = getattr(req, "path", self.path) if req is not None else self.path
        if req_path != self.path:
            log.warning("Rejected bridge connection on wrong path: %s", req_path)
            await ws.close(code=1008, reason="Invalid bridge path")
            return

        log.info("Bridge client connected from %s", ws.remote_address)
        self._conn = ws
        handshake_done = False
        hb_task = asyncio.create_task(self._heartbeat_loop(ws))

        try:
            async for raw in ws:
                if not isinstance(raw, str):
                    await self._send_error(ws, "invalid_payload", "Expected UTF-8 text JSON frame")
                    continue
                try:
                    obj = json.loads(raw)
                except json.JSONDecodeError as exc:
                    await self._send_error(ws, "invalid_payload", f"Malformed JSON: {exc}")
                    continue

                if not isinstance(obj, dict):
                    await self._send_error(ws, "invalid_payload", "Frame must be a JSON object")
                    continue

                raw_v = obj.get("v")
                if isinstance(raw_v, int) and raw_v > self.protocol_v:
                    await self._send_error(ws, "unsupported_version", f"Unsupported version: {raw_v}", obj.get("id"))
                    continue

                try:
                    env = Envelope.model_validate(obj)
                except ValidationError as exc:
                    await self._send_error(ws, "invalid_payload", str(exc)[:240], obj.get("id"))
                    continue

                if env.v != self.protocol_v:
                    await self._send_error(ws, "unsupported_version", f"Unsupported version: {env.v}", env.id)
                    continue

                if env.tick is not None:
                    self._last_tick = env.tick

                self.storage.log_message("in", env.id, env.type, env.tick, env.reply_to, env.payload)

                if env.type == "ping":
                    await self._send_frame(ws, "pong", {}, reply_to=env.id)
                    continue
                if env.type == "pong":
                    continue

                if not handshake_done and env.type != "hello":
                    await self._send_error(ws, "invalid_payload", "Handshake required before messages", env.id)
                    continue

                model_cls = INBOUND_PAYLOAD_MODELS.get(env.type)
                if model_cls is None:
                    await self._send_error(ws, "unknown_type", f"Unknown message type: {env.type}", env.id)
                    continue

                try:
                    parsed = model_cls.model_validate(env.payload)
                except ValidationError as exc:
                    await self._send_error(ws, "invalid_payload", str(exc)[:240], env.id)
                    continue

                if env.type == "hello":
                    handshake_done = True
                    log.info("Handshake complete: mc=%s world=%s", parsed.mc_version, parsed.world_id)
                    await self._send_frame(
                        ws,
                        "hello_ack",
                        {
                            "protocol": self.protocol_v,
                            "brain_version": "0.1.0",
                            "server_time_ms": int(time.time() * 1000),
                            "config": {
                                "state_update_min_interval_ms": int(self.cfg["state_update_min_interval_ms"]),
                                "world_stats_interval_ms": int(self.cfg["world_stats_interval_ms"]),
                            },
                        },
                        reply_to=env.id,
                    )
                elif env.type == "event":
                    if not self._record_event_id(parsed.id):
                        log.debug("Duplicate event ignored: %s", parsed.id)
                elif env.type == "world_stats":
                    self.governor.record_tps(parsed.tps)
                    self.storage.log_world_stats(env.tick, parsed.model_dump())
                else:
                    log.info("Received %s: %s", env.type, env.payload)
        except ConnectionClosed:
            log.info("Bridge client disconnected")
        finally:
            hb_task.cancel()
            try:
                await hb_task
            except asyncio.CancelledError:
                pass
            if self._conn is ws:
                self._conn = None