"""Replay real X40 state timelines through x40_ultra_wait_until_docked.

From 2026-11-23 to 2026-12-02 the X40 ran with auto-empty mode
`high_frequency`. Each sweep docked mid-run to empty the bin (vacuum `docked`
for ~15 s, task_status still `cleaning`) and then resumed. The old
wait_for_trigger returned at that first dock, so no vacuum pass was credited
and every main-level mop was skipped. These tests run the script's own
templates against those timelines with a simulated clock.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import jinja2
import yaml

ROOT = Path(__file__).resolve().parents[1]
VACUUM_PATH = ROOT / "packages" / "xiaomi_robot_vacuum.yaml"
T0 = dt.datetime(2026, 12, 1, 19, 0, 2, tzinfo=dt.timezone.utc)


def _script() -> dict:
    data = yaml.safe_load(VACUUM_PATH.read_text(encoding="utf-8"))
    for value in data.values():
        if isinstance(value, dict) and "x40_ultra_wait_until_docked" in value:
            return value["x40_ultra_wait_until_docked"]
    raise AssertionError("x40_ultra_wait_until_docked not found")


class _Sim:
    """Timeline of (seconds from T0, vacuum state, task_status)."""

    def __init__(self, timeline: list[tuple[int, str, str]]) -> None:
        self.timeline = timeline
        self.t = 0
        self.env = jinja2.Environment()
        self.env.globals.update(
            states=self._states,
            now=lambda: T0 + dt.timedelta(seconds=self.t),
            as_timestamp=lambda value, default=None: value.timestamp(),
        )
        self.env.filters["float"] = lambda value, default=0: float(value)
        self.env.filters["int"] = lambda value, default=0: int(float(value))
        self.env.filters["max"] = lambda values: max(values)
        self._compiled: dict[str, jinja2.Template] = {}

    def _states(self, entity_id: str) -> str:
        current = [row for row in self.timeline if row[0] <= self.t][-1]
        return {"vacuum.x40_ultra": current[1], "sensor.x40_ultra_task_status": current[2]}[entity_id]

    def render(self, template: str, variables: dict) -> str:
        if template not in self._compiled:
            self._compiled[template] = self.env.from_string(template)
        return self._compiled[template].render(**variables).strip()

    def wait(self, template: str, timeout_s: float, variables: dict) -> None:
        end = self.t + timeout_s
        while self.render(template, variables) != "True":
            if self.t >= end:
                return
            self.t += 1


def _run(timeline: list[tuple[int, str, str]]) -> int:
    """Run the script's sequence; return seconds elapsed when it finished."""
    sim = _Sim(timeline)
    seq = _script()["sequence"]
    assert list(seq[0]) == ["variables"] and list(seq[1]) == ["repeat"]
    variables = {k: float(sim.render(v, {})) for k, v in seq[0]["variables"].items()}
    repeat = seq[1]["repeat"]
    first, settle = repeat["sequence"]
    until = repeat["until"][0]["value_template"]
    for _ in range(1000):
        sim.wait(first["wait_template"], float(sim.render(str(first["timeout"]), variables)), variables)
        cond = settle["if"][0]
        if sim._states(cond["entity_id"]) in cond["state"]:
            inner = settle["then"][0]
            sim.wait(inner["wait_template"], inner["timeout"]["minutes"] * 60, variables)
        if sim.render(until, variables) == "True":
            return sim.t
    raise AssertionError("repeat did not terminate")


def test_mid_run_auto_empty_docks_do_not_end_the_wait() -> None:
    # Live 2026-11-30 run: two mid-run auto-empty docks, then the real finish.
    timeline = [
        (0, "cleaning", "cleaning"),
        (2105, "docked", "cleaning"),  # 16:10:24 auto-empty
        (2120, "cleaning", "cleaning"),
        (4328, "docked", "cleaning"),  # 16:47:26 auto-empty
        (4344, "cleaning", "cleaning"),
        (5738, "docked", "cleaning"),  # 17:10:56 real dock
        (5741, "docked", "completed"),  # task_status lags by ~3 s
    ]
    assert _run(timeline) == 5741


def test_arrival_dock_without_completed_returns_after_settle() -> None:
    # vacuum_return_home docks the robot; task_status may never leave `cleaning`.
    timeline = [(0, "cleaning", "cleaning"), (600, "docked", "cleaning")]
    assert _run(timeline) == 600 + 180


def test_error_ends_the_wait_immediately() -> None:
    timeline = [(0, "cleaning", "cleaning"), (300, "error", "cleaning")]
    assert _run(timeline) == 300


def test_whole_run_bounded_by_six_hours() -> None:
    timeline = [(0, "cleaning", "cleaning")]
    assert 6 * 3600 <= _run(timeline) <= 6 * 3600 + 2
