from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from websockets.asyncio.client import connect

from brain.bridge import BridgeServer
from brain.governor import SpeedGovernor
from brain.schemas import new_msg_id
from brain.storage import Storage


class TestBridge(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        db_path = Path(self._tmp.name) / "bridge.db"
        self.cfg = {
            "storage": {"db_path": str(db_path), "dedup_event_cache_size": 100},
            "bridge": {
                "host": "127.0.0.1",
                "port": 18765,
                "path": "/bridge",
                "protocol_version": 1,
                "heartbeat_interval_s": 60.0,
                "state_update_min_interval_ms": 1000,
                "world_stats_interval_ms": 5000,
                "max_message_bytes": 262144,
            },
        }
        self.storage = Storage(db_path)
        self.governor = SpeedGovernor(ram_reader=lambda: 4000.0)
        self.bridge = BridgeServer(self.cfg, self.storage, self.governor)
        await self.bridge.start()

    async def asyncTearDown(self) -> None:
        await self.bridge.stop()
        self.storage.close()
        self._tmp.cleanup()

    async def _send(self, ws, msg_type: str, payload: dict, tick: int = 100) -> str:
        mid = new_msg_id()
        await ws.send(json.dumps({"v": 1, "type": msg_type, "id": mid, "tick": tick, "reply_to": None, "payload": payload}))
        return mid

    async def test_handshake_all_messages_and_error(self) -> None:
        async with connect("ws://127.0.0.1:18765/bridge") as ws:
            # Handshake
            await self._send(ws, "hello", {
                "protocol": 1, "mod_version": "0.1.0", "mc_version": "26.3",
                "world_id": "w_test", "tick": 10, "project_world": True,
            })
            ack = json.loads(await asyncio.wait_for(ws.recv(), timeout=2.0))
            self.assertEqual(ack["type"], "hello_ack")

            # Send all mod->brain messages
            await self._send(ws, "event", {"id": "e_1", "type": "gift_given", "actors": ["c_1"], "target": "v_1", "pos": {"x": 0, "y": 64, "z": 0, "dim": "overworld"}, "data": {}, "witnesses": []})
            await self._send(ws, "interrupt", {"character": "c_1", "reason": "idle", "snapshot": {}})
            await self._send(ws, "state_update", {"character": "c_1", "hp": 20.0, "food": 20, "pos": {"x": 0, "y": 64, "z": 0, "dim": "overworld"}, "inventory": [], "body": "player"})
            await self._send(ws, "world_stats", {"tps": 19.9, "entities": 10, "loaded_chunks": 200, "players": 1, "dynasties": 1, "jvm_used_mb": 1200})
            await self._send(ws, "death", {"character": "c_2", "cause": "zombie", "killer": None, "pos": {"x": 1, "y": 64, "z": 1, "dim": "overworld"}})

            # Bad message -> error reply
            await ws.send('{"v": 1, "type": "nope_type", "id": "m_bad", "tick": 11, "payload": {}}')
            err = json.loads(await asyncio.wait_for(ws.recv(), timeout=2.0))
            self.assertEqual(err["type"], "error")
            self.assertEqual(err["payload"]["code"], "unknown_type")

            # All 5 brain->mod orders
            orders = [
                ("set_aim", {"characters": ["c_2"], "aim": {"kind": "idle"}, "priority": 5}),
                ("ruler_action", {"character": "c_1", "plan_id": "p_1", "steps": [{"op": "goto", "pos": {"x": 10, "y": 64, "z": 0, "dim": "overworld"}}]}),
                ("say", {"character": "c_1", "text": "Hello bridge", "radius": 24}),
                ("body_swap", {"character": "c_2", "to": "player"}),
                ("world_action", {"type": "tick_freeze", "data": {}}),
            ]
            for otype, opayload in orders:
                await self.bridge.send_order(otype, opayload)
                rec = json.loads(await asyncio.wait_for(ws.recv(), timeout=2.0))
                self.assertEqual(rec["type"], otype)


if __name__ == "__main__":
    unittest.main()