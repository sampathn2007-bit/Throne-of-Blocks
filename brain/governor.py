from __future__ import annotations

import threading
import time
from typing import Callable

import psutil


class SpeedGovernor:
    """Sliding-window governor tracking model busy ratio, TPS, and free RAM."""

    def __init__(
        self,
        *,
        window_seconds: float = 600.0,
        busy_cap: float = 0.50,
        cool_mode_cap: float = 0.30,
        cool_mode: bool = False,
        min_tps: float = 18.0,
        min_free_ram_mb: float = 1500.0,
        clock: Callable[[], float] = time.monotonic,
        ram_reader: Callable[[], float] | None = None,
    ) -> None:
        self.window_seconds = float(window_seconds)
        self.busy_cap = float(busy_cap)
        self.cool_mode_cap = float(cool_mode_cap)
        self.cool_mode = bool(cool_mode)
        self.min_tps = float(min_tps)
        self.min_free_ram_mb = float(min_free_ram_mb)
        self._clock = clock
        self._ram_reader = ram_reader or (lambda: psutil.virtual_memory().available / (1024 * 1024))
        self._lock = threading.Lock()
        self._intervals: list[tuple[float, float]] = []
        self._last_tps: float | None = None

    @classmethod
    def from_config(cls, cfg: dict) -> SpeedGovernor:
        g = cfg.get("governor", {})
        return cls(
            window_seconds=float(g.get("window_seconds", 600.0)),
            busy_cap=float(g.get("busy_cap", 0.50)),
            cool_mode_cap=float(g.get("cool_mode_cap", 0.30)),
            cool_mode=bool(g.get("cool_mode", False)),
            min_tps=float(g.get("min_tps", 18.0)),
            min_free_ram_mb=float(g.get("min_free_ram_mb", 1500.0)),
        )

    def record_call(self, start_t: float, end_t: float) -> None:
        if end_t <= start_t:
            return
        with self._lock:
            self._intervals.append((start_t, end_t))
            self._prune(self._clock())

    def record_tps(self, tps: float) -> None:
        with self._lock:
            self._last_tps = float(tps)

    def _prune(self, now: float) -> None:
        cutoff = now - self.window_seconds
        self._intervals = [(s, e) for s, e in self._intervals if e > cutoff]

    def busy_ratio(self) -> float:
        now = self._clock()
        with self._lock:
            self._prune(now)
            cutoff = now - self.window_seconds
            clipped = sorted((max(s, cutoff), min(e, now)) for s, e in self._intervals if e > cutoff and s < now)
        if not clipped or self.window_seconds <= 0:
            return 0.0
        total = 0.0
        cur_s, cur_e = clipped[0]
        for s, e in clipped[1:]:
            if s <= cur_e:
                cur_e = max(cur_e, e)
            else:
                total += cur_e - cur_s
                cur_s, cur_e = s, e
        total += cur_e - cur_s
        return min(1.0, total / self.window_seconds)

    @property
    def last_tps(self) -> float | None:
        with self._lock:
            return self._last_tps

    @property
    def active_cap(self) -> float:
        return self.cool_mode_cap if self.cool_mode else self.busy_cap

    def may_call_model(self) -> bool:
        if self._last_tps is not None and self._last_tps < self.min_tps:
            return False
        if self._ram_reader() < self.min_free_ram_mb:
            return False
        if self.busy_ratio() >= self.active_cap:
            return False
        return True