from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import httpx

from brain.gateway import ModelGateway, sanitize_decision_dict
from brain.governor import SpeedGovernor
from brain.storage import Storage


def _base_cfg(db_path: Path) -> dict:
    return {
        "storage": {"db_path": str(db_path)},
        "gateway": {
            "temperature": 0.7,
            "max_tokens": 300,
            "request_timeout_s": 10,
            "max_retries": 1,
            "caps": {"thought": 400, "target": 60, "detail": 120, "line": 160},
        },
    }


class TestGateway(unittest.TestCase):
    def test_cap_trimming_and_cjk_removal(self) -> None:
        long_thought = ("word " * 100).strip() + " 你好世界"
        raw = {
            "thought": long_thought,
            "action": {"type": "wait", "target": "border", "detail": "hold line"},
            "line": "Hold your shields, men! 漢字 café",
        }
        # 'café' is in prompt, so é should stay; CJK chars are not in prompt, so dropped.
        cleaned, trimmed, stripped = sanitize_decision_dict(
            raw, {"thought": 400, "target": 60, "detail": 120, "line": 160}, "Meet at the café."
        )
        self.assertIn("thought", trimmed)
        self.assertLessEqual(len(cleaned["thought"]), 400)
        self.assertNotIn("你", cleaned["thought"])
        self.assertNotIn("漢", cleaned["line"])
        self.assertIn("café", cleaned["line"])
        self.assertGreater(stripped, 0)

    def test_retry_once_succeeds_and_uses_constrained_mode(self) -> None:
        calls: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            self.assertIn("response_format", body)
            calls.append(body)
            if len(calls) == 1:
                content = "not json at all"
            else:
                content = json.dumps({
                    "thought": "Stay alert near the village border.",
                    "action": {"type": "defend", "target": "village", "detail": "guard south gate"},
                    "line": "Keep your spears raised, men!",
                })
            return httpx.Response(200, json={"choices": [{"message": {"content": content}}], "usage": {"prompt_tokens": 50, "completion_tokens": 30}})

        with tempfile.TemporaryDirectory() as tmp:
            storage = Storage(Path(tmp) / "test.db")
            gov = SpeedGovernor(ram_reader=lambda: 4000.0)
            client = httpx.Client(transport=httpx.MockTransport(handler))
            gw = ModelGateway(_base_cfg(Path(tmp) / "test.db"), storage, gov, "http://mock", lambda: "1.7b", http_client=client)
            res = gw.decide([{"role": "user", "content": "Guards spot riders."}])
            self.assertTrue(res["ok"])
            self.assertEqual(res["attempt"], 2)
            self.assertEqual(res["decision"]["action"]["type"], "defend")
            self.assertEqual(len(storage.get_model_calls(10)), 2)
            client.close()
            storage.close()

    def test_fallback_after_two_failures(self) -> None:
        def handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"choices": [{"message": {"content": '{"bad": true}'}}]})

        with tempfile.TemporaryDirectory() as tmp:
            storage = Storage(Path(tmp) / "test.db")
            gov = SpeedGovernor(ram_reader=lambda: 4000.0)
            client = httpx.Client(transport=httpx.MockTransport(handler))
            gw = ModelGateway(_base_cfg(Path(tmp) / "test.db"), storage, gov, "http://mock", lambda: "1.7b", http_client=client)
            res = gw.decide([{"role": "user", "content": "Bad output test."}])
            self.assertFalse(res["ok"])
            self.assertEqual(res["outcome"], "fallback")
            self.assertEqual(res["decision"]["action"]["type"], "wait")
            client.close()
            storage.close()


if __name__ == "__main__":
    unittest.main()