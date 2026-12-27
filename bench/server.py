from __future__ import annotations

import atexit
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


def is_port_in_use(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


def _help_has_flag(help_text: str, flag: str) -> bool:
    pattern = re.compile(rf"(?<!\S){re.escape(flag)}(?=\s|,|$)", re.MULTILINE)
    return bool(pattern.search(help_text))


def _help_line_for_flag(help_text: str, flag: str) -> str:
    for line in help_text.splitlines():
        if re.search(rf"(?<!\S){re.escape(flag)}(?=\s|,|$)", line):
            return line.strip()
    return ""


def inspect_llama_help(server_exe: Path, results_dir: Path) -> str:
    """Run llama-server --help, save to results/llama_help.txt, and return stdout+stderr."""
    proc = subprocess.run(
        [str(server_exe), "--help"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    help_text = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
    results_dir.mkdir(parents=True, exist_ok=True)
    help_path = results_dir / "llama_help.txt"
    help_path.write_text(help_text, encoding="utf-8")
    return help_text


def build_server_command(
    server_exe: Path,
    model_path: Path,
    server_cfg: dict[str, Any],
    help_text: str,
) -> tuple[list[str], list[str]]:
    """Build llama-server command line strictly from flags confirmed in --help."""
    cmd: list[str] = [str(server_exe)]
    notes: list[str] = []

    def add_pair(candidates: list[str], value: Any, label: str) -> bool:
        if value is None or value == "":
            return False
        for flag in candidates:
            if _help_has_flag(help_text, flag):
                cmd.extend([flag, str(value)])
                notes.append(f"{flag} {value} ({label}; confirmed in --help)")
                return True
        notes.append(f"SKIPPED {label} ({value}): none of {candidates} found in --help")
        return False

    add_pair(["--model", "-m"], str(model_path), "model path")
    add_pair(["--host"], str(server_cfg["host"]), "bind localhost")
    add_pair(["--port"], str(server_cfg["port"]), "port")
    add_pair(["--ctx-size", "-c"], str(server_cfg["context_tokens"]), "context tokens")
    add_pair(["--threads", "-t"], str(server_cfg["threads"]), "CPU threads")
    add_pair(["--threads-batch", "-tb"], server_cfg.get("threads_batch"), "batch CPU threads")
    add_pair(["--parallel", "-np"], server_cfg.get("parallel"), "parallel slots")
    add_pair(["--cache-ram"], server_cfg.get("cache_ram"), "prompt RAM cache MiB")
    add_pair(["--batch-size", "-b"], server_cfg.get("batch_size"), "logical batch size")
    add_pair(["--ubatch-size", "-ub"], server_cfg.get("ubatch_size"), "physical ubatch size")
    add_pair(["--load-mode"], server_cfg.get("load_mode"), "model load mode")
    if server_cfg.get("no_repack"):
        if _help_has_flag(help_text, "--no-repack"):
            cmd.append("--no-repack")
            notes.append("--no-repack (disable weight repacking; confirmed in --help)")
        else:
            notes.append("SKIPPED --no-repack: flag not found in --help")

    kv_type = str(server_cfg.get("kv_cache_type", "q8_0"))
    add_pair(["--cache-type-k", "-ctk"], kv_type, "K cache type")
    add_pair(["--cache-type-v", "-ctv"], kv_type, "V cache type")

    # Flash attention control: explicit on/off override, else auto-enable for quantized V cache.
    fa_setting = server_cfg.get("flash_attn")
    if fa_setting is None:
        want_fa = kv_type.lower() not in ("f16", "fp16", "none", "")
    else:
        want_fa = str(fa_setting).lower() in ("on", "true", "1", "yes")

    fa_flag = None
    for candidate in ("--flash-attn", "-fa"):
        if _help_has_flag(help_text, candidate):
            fa_flag = candidate
            break

    if fa_flag:
        fa_line = _help_line_for_flag(help_text, fa_flag).lower()
        parameterized = ("on" in fa_line and "off" in fa_line)
        if want_fa:
            if parameterized:
                cmd.extend([fa_flag, "on"])
                notes.append(f"{fa_flag} on (flash attention on; confirmed parameterized in --help)")
            else:
                cmd.append(fa_flag)
                notes.append(f"{fa_flag} (flash attention on; confirmed boolean in --help)")
        else:
            if parameterized:
                cmd.extend([fa_flag, "off"])
                notes.append(f"{fa_flag} off (flash attention off; confirmed parameterized in --help)")
            else:
                notes.append("flash attention off (omitted boolean flag)")
    elif want_fa:
        notes.append("WARNING: --flash-attn/-fa not found in --help; quantized V cache may fail")

    if str(server_cfg.get("thinking", "off")).lower() in ("off", "false", "0", "no"):
        if _help_has_flag(help_text, "--reasoning-budget"):
            cmd.extend(["--reasoning-budget", "0"])
            notes.append("--reasoning-budget 0 (thinking off; confirmed in --help)")
        elif _help_has_flag(help_text, "--reasoning"):
            r_line = _help_line_for_flag(help_text, "--reasoning").lower()
            if "off" in r_line:
                cmd.extend(["--reasoning", "off"])
                notes.append("--reasoning off (thinking off; confirmed in --help)")
        elif _help_has_flag(help_text, "--chat-template-kwargs"):
            cmd.extend(["--chat-template-kwargs", '{"enable_thinking":false}'])
            notes.append('--chat-template-kwargs {"enable_thinking":false} (thinking off fallback; confirmed in --help)')
        else:
            notes.append("WARNING: no thinking-off flag found in --help; model default will be used")

    for item in (server_cfg.get("extra_flags") or []):
        cmd.append(str(item))
        notes.append(f"extra_flag: {item}")

    return cmd, notes


def tail_file(path: Path, lines: int = 40) -> str:
    if not path.exists():
        return "(no log file written)"
    text = path.read_text(encoding="utf-8", errors="replace")
    all_lines = text.splitlines()
    return "\n".join(all_lines[-lines:])


class MemoryMonitor:
    """Samples llama-server RSS/working set and system available RAM in a background thread."""

    def __init__(self, pid: int, interval_seconds: float = 0.5) -> None:
        self.pid = pid
        self.interval = max(0.1, float(interval_seconds))
        self.samples: list[dict[str, float]] = []
        self.peak_rss_mb: float = 0.0
        self.peak_wset_mb: float = 0.0
        self.peak_vms_mb: float = 0.0
        self.min_sys_avail_mb: float = float("inf")
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._start_time = time.monotonic()

    def snapshot_once(self) -> dict[str, float] | None:
        try:
            proc = psutil.Process(self.pid)
            procs = [proc] + proc.children(recursive=True)
            rss_bytes = 0
            wset_bytes = 0
            vms_bytes = 0
            for p in procs:
                try:
                    mi = p.memory_info()
                    rss_bytes += int(mi.rss)
                    wset_bytes += int(getattr(mi, "wset", mi.rss))
                    vms_bytes += int(mi.vms)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return None

        vm = psutil.virtual_memory()
        rss_mb = round(rss_bytes / (1024 * 1024), 1)
        wset_mb = round(wset_bytes / (1024 * 1024), 1)
        vms_mb = round(vms_bytes / (1024 * 1024), 1)
        sys_avail_mb = round(vm.available / (1024 * 1024), 1)
        sample = {
            "t_s": round(time.monotonic() - self._start_time, 2),
            "rss_mb": rss_mb,
            "wset_mb": wset_mb,
            "vms_mb": vms_mb,
            "sys_avail_mb": sys_avail_mb,
        }
        self.peak_rss_mb = max(self.peak_rss_mb, rss_mb)
        self.peak_wset_mb = max(self.peak_wset_mb, wset_mb)
        self.peak_vms_mb = max(self.peak_vms_mb, vms_mb)
        self.min_sys_avail_mb = min(self.min_sys_avail_mb, sys_avail_mb)
        return sample

    def _run(self) -> None:
        while not self._stop.is_set():
            snap = self.snapshot_once()
            if snap is not None:
                self.samples.append(snap)
            self._stop.wait(self.interval)

    def start(self) -> None:
        self._start_time = time.monotonic()
        self._thread = threading.Thread(target=self._run, name="mem-monitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)


class LlamaServer:
    """Manages starting, readiness checking, and guaranteed cleanup of llama-server."""

    def __init__(
        self,
        repo_root: Path,
        server_exe: Path,
        model_path: Path,
        server_cfg: dict[str, Any],
        log_path: Path,
    ) -> None:
        self.repo_root = repo_root
        self.server_exe = server_exe
        self.model_path = model_path
        self.server_cfg = server_cfg
        self.log_path = log_path
        self.host = str(server_cfg["host"])
        self.port = int(server_cfg["port"])
        self.base_url = f"http://{self.host}:{self.port}"
        self.proc: subprocess.Popen[str] | None = None
        self._log_file: Any = None
        self.cmd: list[str] = []
        self.flag_notes: list[str] = []
        self.sys_avail_before_mb: float = 0.0
        self.sys_avail_after_load_mb: float = 0.0
        self.idle_rss_mb: float = 0.0
        self.idle_wset_mb: float = 0.0
        self._atexit_registered = False

    def start(self) -> None:
        if not self.server_exe.exists():
            raise FileNotFoundError(
                f"llama-server not found at: {self.server_exe}\n"
                "Check that PrismML llama.cpp (b12397) is extracted to tools/llama/ "
                "and llama-server.exe exists there."
            )
        if not self.model_path.exists():
            raise FileNotFoundError(
                f"Model file not found at: {self.model_path}\n"
                "Check the path in bench/config.yaml."
            )
        if is_port_in_use(self.host, self.port):
            raise RuntimeError(
                f"Port {self.host}:{self.port} is already busy.\n"
                "Close any running llama-server process (check Task Manager) "
                "or change server.port in bench/config.yaml."
            )

        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        help_text = inspect_llama_help(self.server_exe, self.log_path.parent)
        self.cmd, self.flag_notes = build_server_command(
            self.server_exe,
            self.model_path,
            self.server_cfg,
            help_text,
        )

        print("[server] Confirmed flag decisions (from --help):")
        for note in self.flag_notes:
            print(f"  - {note}")
        print("[server] Command line:")
        print("  " + " ".join(f'"{c}"' if " " in c else c for c in self.cmd))
        print(f"[server] Log file: {self.log_path}")

        vm_before = psutil.virtual_memory()
        self.sys_avail_before_mb = round(vm_before.available / (1024 * 1024), 1)

        self._log_file = self.log_path.open("w", encoding="utf-8", errors="replace", buffering=1)
        popen_kwargs: dict[str, Any] = {
            "cwd": str(self.repo_root),
            "stdout": self._log_file,
            "stderr": subprocess.STDOUT,
            "text": True,
        }
        if sys.platform == "win32":
            popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP

        self.proc = subprocess.Popen(self.cmd, **popen_kwargs)
        if not self._atexit_registered:
            atexit.register(self.stop)
            self._atexit_registered = True

        self._wait_for_health()

        temp_mon = MemoryMonitor(self.proc.pid)
        snap = temp_mon.snapshot_once()
        if snap is not None:
            self.idle_rss_mb = snap["rss_mb"]
            self.idle_wset_mb = snap["wset_mb"]
            self.sys_avail_after_load_mb = snap["sys_avail_mb"]

    def _wait_for_health(self) -> None:
        timeout_s = float(self.server_cfg.get("health_timeout_seconds", 120))
        deadline = time.monotonic() + timeout_s
        health_url = f"{self.base_url}/health"
        print(f"[server] Waiting for {health_url} (timeout {int(timeout_s)}s)...")

        with httpx.Client(timeout=5.0) as client:
            while time.monotonic() < deadline:
                if self.proc is None or self.proc.poll() is not None:
                    code = self.proc.returncode if self.proc else None
                    log_tail = tail_file(self.log_path, lines=40)
                    raise RuntimeError(
                        f"llama-server exited early with code {code}.\n"
                        f"Last lines of {self.log_path}:\n{log_tail}"
                    )
                try:
                    resp = client.get(health_url)
                    if resp.status_code == 200:
                        data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
                        status = data.get("status", "ok") if isinstance(data, dict) else "ok"
                        if status == "ok":
                            print("[server] Ready.")
                            return
                except (httpx.RequestError, ValueError):
                    pass
                time.sleep(0.5)

        log_tail = tail_file(self.log_path, lines=40)
        raise TimeoutError(
            f"llama-server did not become healthy within {int(timeout_s)}s.\n"
            f"Last lines of {self.log_path}:\n{log_tail}"
        )

    def stop(self) -> None:
        proc = self.proc
        self.proc = None
        if proc is not None:
            pid = proc.pid
            try:
                parent = psutil.Process(pid)
                children = parent.children(recursive=True)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                children = []

            if proc.poll() is None:
                for child in children:
                    try:
                        child.terminate()
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
                try:
                    proc.terminate()
                    proc.wait(timeout=5.0)
                except (subprocess.TimeoutExpired, OSError):
                    for child in children:
                        try:
                            child.kill()
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            pass
                    try:
                        proc.kill()
                        proc.wait(timeout=5.0)
                    except (subprocess.TimeoutExpired, OSError):
                        pass
            print(f"[server] Stopped llama-server (PID {pid}).")

        if self._log_file is not None:
            try:
                self._log_file.close()
            except OSError:
                pass
            self._log_file = None