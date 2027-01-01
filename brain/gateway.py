from __future__ import annotations

import json
import logging
import time
import uuid
from typing import Any

import httpx
from pydantic import ValidationError

from brain.governor import SpeedGovernor
from brain.schemas import build_decision_schema, make_decision_model
from brain.storage import Storage

log = logging.getLogger("tob.gateway")

FALLBACK_DECISION: dict[str, Any] = {
    "thought": "Model output failed validation; holding steady safely.",
    "action": {"type": "wait", "target": "", "detail": "gateway fallback"},
    "line": "",
}


def sanitize_text_field(
    value: str,
    cap: int,
    allowed_non_ascii: frozenset[str],
    field_name: str,
) -> tuple[str, bool, int]:
    """Deterministically drop non-ASCII chars not in prompt and word-trim if over cap."""
    kept: list[str] = []
    stripped_count = 0
    for ch in value:
        if ch.isascii() or ch in allowed_non_ascii:
            kept.append(ch)
        else:
            stripped_count += 1
    cleaned = "".join(kept)
    if stripped_count:
        log.warning("Gateway stripped %d non-ASCII/CJK char(s) from field %s", stripped_count, field_name)

    trimmed = False
    if len(cleaned) > cap:
        cut = cleaned[:cap]
        last_space = cut.rfind(" ")
        if last_space > max(0, cap // 2):
            cut = cut[:last_space]
        cleaned = cut.rstrip(" ,;:-")
        trimmed = True
        log.warning("Gateway trimmed field %s to cap=%d (len=%d)", field_name, cap, len(cleaned))
    return cleaned, trimmed, stripped_count


def sanitize_decision_dict(
    data: dict[str, Any],
    caps: dict[str, int],
    prompt_text: str,
) -> tuple[dict[str, Any], list[str], int]:
    allowed = frozenset(ch for ch in prompt_text if not ch.isascii())
    trimmed_fields: list[str] = []
    total_stripped = 0

    out = dict(data)
    for field_name in ("thought", "line"):
        if isinstance(out.get(field_name), str):
            val, was_trim, n_strip = sanitize_text_field(
                out[field_name], int(caps[field_name]), allowed, field_name
            )
            out[field_name] = val
            if was_trim:
                trimmed_fields.append(field_name)
            total_stripped += n_strip

    if isinstance(out.get("action"), dict):
        action = dict(out["action"])
        for field_name in ("target", "detail"):
            if isinstance(action.get(field_name), str):
                val, was_trim, n_strip = sanitize_text_field(
                    action[field_name], int(caps[field_name]), allowed, field_name
                )
                action[field_name] = val
                if was_trim:
                    trimmed_fields.append(f"action.{field_name}")
                total_stripped += n_strip
        out["action"] = action

    return out, trimmed_fields, total_stripped


class ModelGateway:
    """Single choke point for all LLM calls. Always uses constrained json_schema decoding."""

    def __init__(
        self,
        cfg: dict[str, Any],
        storage: Storage,
        governor: SpeedGovernor,
        base_url: str,
        model_key_getter: Any,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.gw_cfg = cfg["gateway"]
        self.caps: dict[str, int] = {k: int(v) for k, v in self.gw_cfg["caps"].items()}
        self.schema = build_decision_schema(self.caps)
        self.validator = make_decision_model(self.caps)
        self.storage = storage
        self.governor = governor
        self.base_url = base_url.rstrip("/")
        self._get_model_key = model_key_getter
        self._client = http_client

    def decide(self, messages: list[dict[str, str]]) -> dict[str, Any]:
        """Run a constrained decision call with retry-once and safe fallback."""
        call_group_id = f"cg_{uuid.uuid4()}"
        max_retries = int(self.gw_cfg.get("max_retries", 1))
        prompt_text = "\n".join(m.get("content", "") for m in messages)
        current_messages = list(messages)
        last_error: str | None = None

        for attempt in range(1, max_retries + 2):
            result = self._single_call(current_messages, prompt_text)
            self.governor.record_call(result["start_t"], result["end_t"])

            schema_ok = result["parsed"] is not None
            outcome = "ok" if schema_ok else ("retry" if attempt <= max_retries else "fallback")
            self.storage.log_model_call(
                call_group_id=call_group_id,
                attempt=attempt,
                model_key=str(self._get_model_key() or "unknown"),
                prompt_tokens=result["prompt_tokens"],
                completion_tokens=result["completion_tokens"],
                wall_s=result["wall_s"],
                schema_ok=schema_ok,
                outcome=outcome,
                trimmed_fields=result["trimmed_fields"],
                stripped_chars=result["stripped_chars"],
                prompt_messages=current_messages,
                raw_response=result["raw_text"],
                parsed_json=result["parsed"],
                error_text=result["error"],
            )

            if schema_ok:
                return {
                    "ok": True,
                    "outcome": "ok",
                    "attempt": attempt,
                    "decision": result["parsed"],
                    "call_group_id": call_group_id,
                    "trimmed_fields": result["trimmed_fields"],
                    "stripped_chars": result["stripped_chars"],
                    "wall_s": result["wall_s"],
                }

            last_error = result["error"]
            log.warning("Gateway attempt %d failed (%s)", attempt, last_error)
            current_messages = list(messages) + [
                {
                    "role": "user",
                    "content": (
                        f"Your previous reply was invalid ({last_error}). "
                        "Return ONLY valid JSON matching the schema and character caps."
                    ),
                }
            ]

        return {
            "ok": False,
            "outcome": "fallback",
            "attempt": max_retries + 1,
            "decision": dict(FALLBACK_DECISION),
            "call_group_id": call_group_id,
            "error": last_error,
        }

    def _single_call(self, messages: list[dict[str, str]], prompt_text: str) -> dict[str, Any]:
        # Constrained decoding ONLY — no free mode exists in production paths.
        body = {
            "model": "local",
            "messages": messages,
            "temperature": float(self.gw_cfg.get("temperature", 0.7)),
            "max_tokens": int(self.gw_cfg.get("max_tokens", 300)),
            "stream": False,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "decision", "schema": self.schema},
            },
        }
        timeout_s = float(self.gw_cfg.get("request_timeout_s", 120))
        start_t = time.monotonic()
        raw_text = ""
        prompt_tokens = 0
        completion_tokens = 0
        trimmed_fields: list[str] = []
        stripped_chars = 0

        try:
            if self._client is not None:
                resp = self._client.post(f"{self.base_url}/v1/chat/completions", json=body, timeout=timeout_s)
            else:
                with httpx.Client(timeout=timeout_s) as client:
                    resp = client.post(f"{self.base_url}/v1/chat/completions", json=body)
            end_t = time.monotonic()
            if resp.status_code != 200:
                return {
                    "start_t": start_t, "end_t": end_t, "wall_s": end_t - start_t,
                    "prompt_tokens": 0, "completion_tokens": 0,
                    "raw_text": resp.text[:500], "parsed": None,
                    "trimmed_fields": [], "stripped_chars": 0,
                    "error": f"HTTP {resp.status_code}",
                }
            data = resp.json()
            usage = data.get("usage") or {}
            prompt_tokens = int(usage.get("prompt_tokens") or 0)
            completion_tokens = int(usage.get("completion_tokens") or 0)
            choices = data.get("choices") or []
            if choices and isinstance(choices[0], dict):
                raw_text = str((choices[0].get("message") or {}).get("content") or "")

            parsed_raw = json.loads(raw_text)
            if not isinstance(parsed_raw, dict):
                raise ValueError("JSON root must be an object")

            sanitized, trimmed_fields, stripped_chars = sanitize_decision_dict(
                parsed_raw, self.caps, prompt_text
            )
            validated = self.validator.model_validate(sanitized)
            return {
                "start_t": start_t, "end_t": end_t, "wall_s": end_t - start_t,
                "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
                "raw_text": raw_text, "parsed": validated.model_dump(),
                "trimmed_fields": trimmed_fields, "stripped_chars": stripped_chars,
                "error": None,
            }
        except (httpx.RequestError, ValueError, json.JSONDecodeError, ValidationError) as exc:
            end_t = time.monotonic()
            return {
                "start_t": start_t, "end_t": end_t, "wall_s": end_t - start_t,
                "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
                "raw_text": raw_text, "parsed": None,
                "trimmed_fields": trimmed_fields, "stripped_chars": stripped_chars,
                "error": str(exc)[:300],
            }