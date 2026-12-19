"""The owner-suite chair reading lamp follows the bedtime lighting flows."""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
LIGHT_PATH = ROOT / "packages" / "light.yaml"
CHAIR_LAMP = "light.owner_suite_chair_lamp_bulb"


def _automation(automation_id: str) -> dict:
    config = yaml.safe_load(LIGHT_PATH.read_text(encoding="utf-8"))
    for automation in config["automation"]:
        if automation.get("id") == automation_id:
            return automation
    raise AssertionError(f"Could not find automation {automation_id!r}")


def _turn_off_targets(automation: dict) -> list[str]:
    targets: list[str] = []
    for step in automation["action"]:
        if step.get("action") != "light.turn_off":
            continue
        entity_ids = (step.get("data") or step.get("target") or {}).get("entity_id", [])
        targets.extend([entity_ids] if isinstance(entity_ids, str) else entity_ids)
    return targets


def test_cpap_bedtime_turns_off_chair_lamp() -> None:
    assert CHAIR_LAMP in _turn_off_targets(_automation("cpap_on_lights_off"))


def test_empty_bedroom_turns_off_chair_lamp() -> None:
    assert CHAIR_LAMP in _turn_off_targets(_automation("owner_suite_light_auto_off"))


def test_in_bed_cascade_does_not_protect_chair_lamp() -> None:
    automation = _automation("in_bed_turn_off_other_lights")
    lights_off = next(
        step for step in automation["action"] if step.get("action") == "script.lights_off_except"
    )
    assert CHAIR_LAMP not in lights_off["data"]["exclude_lights"]
