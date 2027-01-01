from __future__ import annotations

import unittest

from brain.governor import SpeedGovernor


class FakeClock:
    def __init__(self, t: float = 0.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


class TestSpeedGovernor(unittest.TestCase):
    def test_allows_when_idle_and_healthy(self) -> None:
        clk = FakeClock(100.0)
        gov = SpeedGovernor(window_seconds=100.0, busy_cap=0.5, clock=clk, ram_reader=lambda: 3000.0)
        gov.record_tps(20.0)
        self.assertTrue(gov.may_call_model())
        self.assertEqual(gov.busy_ratio(), 0.0)

    def test_blocks_at_busy_cap_and_recovers_after_window(self) -> None:
        clk = FakeClock(0.0)
        gov = SpeedGovernor(window_seconds=100.0, busy_cap=0.5, clock=clk, ram_reader=lambda: 3000.0)
        gov.record_call(0.0, 50.0)
        clk.advance(50.0)
        self.assertAlmostEqual(gov.busy_ratio(), 0.5, places=3)
        self.assertFalse(gov.may_call_model())

        clk.advance(60.0)  # now=110, cutoff=10 -> 40s left inside window
        self.assertAlmostEqual(gov.busy_ratio(), 0.4, places=3)
        self.assertTrue(gov.may_call_model())

    def test_cool_mode_uses_lower_cap(self) -> None:
        clk = FakeClock(0.0)
        gov = SpeedGovernor(window_seconds=100.0, busy_cap=0.5, cool_mode_cap=0.3, cool_mode=True, clock=clk, ram_reader=lambda: 3000.0)
        gov.record_call(0.0, 31.0)
        clk.advance(31.0)
        self.assertFalse(gov.may_call_model())

    def test_blocks_low_tps_and_low_ram(self) -> None:
        clk = FakeClock(0.0)
        gov = SpeedGovernor(min_tps=18.0, min_free_ram_mb=1500.0, clock=clk, ram_reader=lambda: 2000.0)
        gov.record_tps(17.5)
        self.assertFalse(gov.may_call_model())

        gov2 = SpeedGovernor(min_tps=18.0, min_free_ram_mb=1500.0, clock=clk, ram_reader=lambda: 1200.0)
        gov2.record_tps(20.0)
        self.assertFalse(gov2.may_call_model())


if __name__ == "__main__":
    unittest.main()