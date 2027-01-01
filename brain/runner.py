from __future__ import annotations

import atexit
import logging
import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import httpx
import psutil

from brain.config import REPO_ROOT, resolve_path

log = logging.getLogger("tob.runner")


def _help_has_flag(help_text: str, flag: str) -> bool:
    return bool(re.search(rf"(?<!\S){re.escape(flag)}(?=\s|,|$)", help_text, re.MULTILINE))


def _help_line_for_flag(help_text: str, flag: str) -> str:
    for line in help_text.splitlines():
        if re.search(rf"(?<!\S){re.escape(flag)}(?=\s|,|$)", line):
            return line.strip()
    return ""


def _port_in_use(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


class ModelRunner:
    """Starts, stops, and swaps a single local llama-server using M0.3 threads4 flags."""

    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg["runner"]
        self.host = str(self.cfg["host"])
        self.port = int(self.cfg["port"])
        self.base_url = f"http://{self.host}:{self.port}"
        self.server_exe = resolve_path(self.cfg["llama_server"])
        self.log_path = resolve_path(self.cfg.get("log_file", "brain/llama_server.log"))
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None
        self._log_file: Any = None
        self._current_model: str | None = None
        self._help_text: str | None = None
        atexit.register(self.stop)

    @property
    def current_model(self) -> str | None:
        return self._current_model

    @property
    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _get_help_text(self) -> str:
        if self._help_text is None:
            proc = subprocess.run(
                [str(self.server_exe), "--help"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=float(self.cfg.get("help_timeout_s", 60)),
                check=False,
            )
            self._help_text = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
        return self._help_text

    def _build_command(self, model_path: Path) -> list[str]:
        help_text = self._get_help_text()
        cmd = [str(self.server_exe)]

        def add_pair(candidates: list[str], value: Any) -> None:
            if value is None:
                return
            for flag in candidates:
                if _help_has_flag(help_text, flag):
                    cmd.extend([flag, str(value)])
                    return
            log.warning("Flag skipped (not in --help): %s", candidates)

        add_pair(["--model", "-m"], str(model_path))
        add_pair(["--host"], self.host)
        add_pair(["--port"], self.port)
        add_pair(["--ctx-size", "-c"], self.cfg["context_tokens"])
        add_pair(["--threads", "-t"], self.cfg["threads"])
        add_pair(["--threads-batch", "-tb"], self.cfg.get("threads_batch"))
        add_pair(["--parallel", "-np"], self.cfg.get("parallel"))
        add_pair(["--cache-ram"], self.cfg.get("cache_ram_mib"))
        add_pair(["--batch-size", "-b"], self.cfg.get("batch_size"))
        add_pair(["--ubatch-size", "-ub"], self.cfg.get("ubatch_size"))
        add_pair(["--cache-type-k", "-ctk"], self.cfg["kv_cache_type"])
        add_pair(["--cache-type-v", "-ctv"], self.cfg["kv_cache_type"])

        if str(self.cfg.get("flash_attn", "on")).lower() == "on":
            for fa in ("--flash-attn", "-fa"):
                if _help_has_flag(help_text, fa):
                    line = _help_line_for_flag(help_text, fa).lower()
                    cmd.extend([fa, "on"] if ("on" in line and "off" in line) else [fa])
                    break

        rb = self.cfg.get("reasoning_budget")
        if rb is not None and _help_has_flag(help_text, "--reasoning-budget"):
            cmd.extend(["--reasoning-budget", str(rb)])
        return cmd

    def start(self, model_key: str | None = None) -> float:
        key = model_key or str(self.cfg.get("default_model", "1.7b"))
        models = self.cfg["models"]
        if key not in models:
            raise ValueError(f"Unknown model {key!r}. Expected one of {list(models.keys())}")
        model_path = resolve_path(models[key])
        if not self.server_exe.exists():
            raise FileNotFoundError(f"llama-server not found: {self.server_exe}")
        if not model_path.exists():
            raise FileNotFoundError(f"Model file not found: {model_path}")

        with self._lock:
            self._stop_unlocked()
            if _port_in_use(self.host, self.port):
                raise RuntimeError(f"Port {self.host}:{self.port} is already in use")

            cmd = self._build_command(model_path)
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            self._log_file = self.log_path.open("w", encoding="utf-8", errors="replace", buffering=1)
            kwargs: dict[str, Any] = {
                "cwd": str(REPO_ROOT),
                "stdout": self._log_file,
                "stderr": subprocess.STDOUT,
                "text": True,
            }
            if sys.platform == "win32":
                kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP

            log.info("Starting llama-server (%s): %s", key, " ".join(cmd))
            t0 = time.perf_counter()
            self._proc = subprocess.Popen(cmd, **kwargs)
            self._current_model = key
            try:
                self._wait_health()
            except Exception:
                self._stop_unlocked()
                raise
            elapsed = round(time.perf_counter() - t0, 2)
            log.info("llama-server (%s) ready in %.2fs", key, elapsed)
            return elapsed

    def _wait_health(self) -> None:
        deadline = time.monotonic() + float(self.cfg.get("health_timeout_s", 120))
        with httpx.Client(timeout=5.0) as client:
            while time.monotonic() < deadline:
                if self._proc is None or self._proc.poll() is not None:
                    code = self._proc.returncode if self._proc else None
                    raise RuntimeError(f"llama-server exited early (code={code}); check {self.log_path}")
                try:
                    resp = client.get(f"{self.base_url}/health")
                    if resp.status_code == 200:
                        return
                except httpx.RequestError:
                    pass
                time.sleep(0.25)
        raise TimeoutError(f"llama-server did not become healthy; check {self.log_path}")

    def swap(self, model_key: str) -> float:
        log.info("Swapping model: %s -> %s", self._current_model, model_key)
        return self.start(model_key)

    def _stop_unlocked(self) -> None:
        proc = self._proc
        self._proc = None
        self._current_model = None
        if proc is not None:
            try:
                children = psutil.Process(proc.pid).children(recursive=True)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                children = []
            if proc.poll() is None:
                for ch in children:
                    try:
                        ch.terminate()
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
                try:
                    proc.terminate()
                    proc.wait(timeout=5.0)
                except (subprocess.TimeoutExpired, OSError):
                    for ch in children:
                        try:
                            ch.kill()
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            pass
                    try:
                        proc.kill()
                        proc.wait(timeout=5.0)
                    except (subprocess.TimeoutExpired, OSError):
                        pass
            log.info("Stopped llama-server (PID %s)", proc.pid)
        if self._log_file is not None:
            try:
                self._log_file.close()
            except OSError:
                pass
            self._log_file = None

    def stop(self) -> None:
        with self._lock:
            self._stop_unlocked()