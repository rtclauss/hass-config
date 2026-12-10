"""Every CPAP running/stopped power threshold must sit between the CPAP's
measured idle and therapy draw (replacement CPAP, 2026-12-07).

The old 1.3 W threshold sat below the new machine's 1.8-3.7 W idle, so the
rising-edge numeric_state triggers never re-armed and the goodnight
lights-off, sleep tracking, and office morning lights all broke.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CPAP_FILES = (
    ROOT / "packages" / "sleep_quality.yaml",
    ROOT / "packages" / "zigbee_zwave.yaml",
    ROOT / "private_templates" / "light.yaml.tmpl",
)
MAX_OBSERVED_IDLE_WATTS = 8.8  # idle 1.8-3.7 W, start/stop transients to 8.8 W
MIN_OBSERVED_RUNNING_WATTS = 17.0
SPEC_PATH = ROOT / "specs" / "night_routines.allium"


def _cpap_thresholds(text: str) -> list[float]:
    values = []
    pattern = re.compile(
        r"entity_id: sensor\.owner_suite_cpap_plug_power\n(?:\s+[a-z_]+:.*\n)*?\s+(?:above|below): ([0-9.]+)"
    )
    values += [float(v) for v in pattern.findall(text)]
    values += [
        float(v)
        for v in re.findall(
            r"states\('sensor\.owner_suite_cpap_plug_power'\) \| float\(0\) > ([0-9.]+)", text
        )
    ]
    return values


def test_cpap_thresholds_sit_between_idle_and_running_draw() -> None:
    thresholds = [t for path in CPAP_FILES for t in _cpap_thresholds(path.read_text(encoding="utf-8"))]

    assert len(thresholds) >= 14
    for threshold in thresholds:
        assert MAX_OBSERVED_IDLE_WATTS < threshold < MIN_OBSERVED_RUNNING_WATTS
    assert len(set(thresholds)) == 1, "CPAP thresholds must agree everywhere"


def test_spec_records_the_cpap_threshold_used_in_config() -> None:
    spec = SPEC_PATH.read_text(encoding="utf-8")
    match = re.search(r"cpap_running_threshold_watts: Integer = (\d+)", spec)
    assert match
    yaml_threshold = _cpap_thresholds((CPAP_FILES[0]).read_text(encoding="utf-8"))[0]
    assert float(match.group(1)) == yaml_threshold
