from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LIGHT_PATH = ROOT / "packages" / "light.yaml"


def _automation_block(automation_id: str) -> str:
    text = LIGHT_PATH.read_text(encoding="utf-8")
    pattern = re.compile(
        rf"^  - (?:id|alias): {re.escape(automation_id)}\n(.*?)(?=^  - (?:id|alias): |\Z)",
        re.MULTILINE | re.DOTALL,
    )
    match = pattern.search(text)
    if match is None:
        raise AssertionError(f"Could not find automation block {automation_id!r}")
    return match.group(0)


def test_front_door_entry_path_uses_contact_and_mmwave_vacancy() -> None:
    block = _automation_block("front_door_light_auto_toggle")

    assert "id: front-door-opened" in block
    assert "id: front-path-vacant" in block
    assert "binary_sensor.main_foyer_front_door_contact" in block
    for entity_id in (
        "binary_sensor.hall_transition_switch_occupancy",
        "binary_sensor.hall_transition_switch_area1occupancy",
        "binary_sensor.hall_transition_switch_area2occupancy",
    ):
        assert entity_id in block
    assert "minutes: 2" in block


def test_front_door_entry_path_is_targeted_and_preserves_manual_offs() -> None:
    block = _automation_block("front_door_light_auto_toggle")

    assert "light.hall_main_foyer" in block
    assert "light.hall_foyer_switch" not in block
    assert (
        "              - action: light.turn_off\n"
        "                target:\n"
        "                  entity_id: light.hall_main_foyer\n"
        "              - action: input_boolean.turn_off"
    ) in block
    assert "light.hall_transition_switch" in block
    assert "light.hall_all" not in block
    assert "brightness_pct: 20" in block
    assert 'after: "23:00:00"' in block
    assert 'before: "06:00:00"' in block
    assert "input_boolean.front_door_auto_on" in block
    assert "action: input_boolean.turn_off" in block


def test_front_door_dim_entry_pauses_adaptation_on_the_foyer_bulbs() -> None:
    block = _automation_block("front_door_light_auto_toggle")
    manual_control = block.index("action: adaptive_lighting.set_manual_control")
    turn_on = block.index("action: light.turn_on", manual_control)
    manual_action = block[manual_control:turn_on]
    assert "entity_id: switch.adaptive_lighting_hallway" in manual_action
    assert "- light.hall_main_foyer_1" in manual_action
    assert "- light.hall_main_foyer_2" in manual_action
    assert "manual_control: true" in manual_action
    assert "brightness_pct: 20" in block[turn_on:block.index("default:", turn_on)]


def test_front_door_entry_path_only_marks_auto_on_after_off_state_guard() -> None:
    block = _automation_block("front_door_light_auto_toggle")

    auto_on_marker = block.index("action: input_boolean.turn_on")
    off_state_guard = block.index(
        "entity_id:\n"
        "                  - light.hall_main_foyer\n"
        "                  - light.hall_transition_switch\n"
        '                state: "off"'
    )
    assert off_state_guard < auto_on_marker


def test_garage_entry_path_uses_contact_mmwave_and_auto_on_guard() -> None:
    block = _automation_block("garage_entry_door_light_auto_toggle")

    assert "id: garage-door-opened" in block
    assert "id: garage-path-vacant" in block
    assert "binary_sensor.hall_garage_entry_contact" in block
    for entity_id in (
        "binary_sensor.hall_transition_switch_occupancy",
        "binary_sensor.hall_transition_switch_area1occupancy",
        "binary_sensor.hall_transition_switch_area2occupancy",
    ):
        assert entity_id in block
    assert "input_boolean.garage_entry_auto_on" in block
    assert "brightness_pct: 15" in block
    assert "brightness_pct: 75" in block


def test_garage_entry_path_preserves_adaptive_sleep_mode_after_6am() -> None:
    block = _automation_block("garage_entry_door_light_auto_toggle")

    sleep_branch = block.index("entity_id: switch.sleep_mode")
    overnight_fallback = block.index('after: "23:00:00"')
    daytime_default = block.index("brightness_pct: 75")
    hallway_sleep_enable = block.index(
        "entity_id: switch.adaptive_lighting_sleep_mode_hallway"
    )
    adaptive_apply = block.index("action: script.adaptive_light_turn_on")

    assert sleep_branch < overnight_fallback < daytime_default
    assert sleep_branch < hallway_sleep_enable < adaptive_apply
    assert (
        'alias: "Ensure the hallway controller is using its sleep profile"' in block
    )
    assert (
        "action: switch.turn_on"
        in block[hallway_sleep_enable - 180 : hallway_sleep_enable]
    )
    assert block.count("entity_id: switch.adaptive_lighting_sleep_mode_hallway") == 2
    assert "entity_id: switch.adaptive_lighting_hallway" in block
    assert "action: script.adaptive_light_turn_on" in block
    assert "adaptive_switch: switch.adaptive_lighting_hallway" in block
    assert "brightness_pct: 1" in block


def test_garage_entry_path_keeps_house_sleep_modes_in_dim_fallback() -> None:
    block = _automation_block("garage_entry_door_light_auto_toggle")

    assert "entity_id: input_select.house_mode" in block
    for mode in ("night", "in_bed", "asleep"):
        assert f"- {mode}" in block


def test_garage_entry_path_targets_garage_side_lights_only() -> None:
    block = _automation_block("garage_entry_door_light_auto_toggle")

    assert "light.hall_transition_switch" in block
    assert "light.hall_garage_laundry_switch" in block
    assert "light.garage_overhead_switch" in block
    assert "light.hall_main_foyer" not in block
    assert "light.hall_all" not in block


def test_hallway_pass_through_uses_transition_mmwave_occupancy() -> None:
    for automation_id in ("hallway_light_toggle_at_night", "toggle_hallway_day"):
        block = _automation_block(automation_id)
        assert block.count("binary_sensor.hall_transition_switch_occupancy") >= 4
        assert "id: main-motion-sensed" in block
        assert "id: main-motion-not-detected" in block
