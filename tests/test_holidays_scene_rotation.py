from __future__ import annotations

from pathlib import Path


HOLIDAYS_PATH = Path(__file__).resolve().parents[1] / "packages" / "holidays.yaml"


def _automation_block(automation_id: str) -> str:
    lines = HOLIDAYS_PATH.read_text(encoding="utf-8").splitlines()
    start = None

    for index, line in enumerate(lines):
        if line not in (f"    id: {automation_id}", f"  - id: {automation_id}"):
            continue

        for candidate in range(index, -1, -1):
            if lines[candidate].startswith("  - "):
                start = candidate
                break
        if start is not None:
            break

    if start is None:
        raise AssertionError(f"Could not find automation block {automation_id!r}")

    end = len(lines)
    for index in range(start + 1, len(lines)):
        if lines[index].startswith("  - "):
            end = index
            break

    return "\n".join(lines[start:end])


def test_single_outdoor_holiday_loop_replaces_legacy_holiday_loop_automations() -> None:
    text = HOLIDAYS_PATH.read_text(encoding="utf-8")

    assert "- id: outdoor_holiday_light_loop" in text
    assert "- id: christmas_outside_light_loop_1" not in text
    assert "- id: st_andrews_day_light_loop" not in text
    assert "- id: halloween_light_loop" not in text


def test_outdoor_holiday_loop_uses_active_outdoor_holiday_selector_and_script() -> None:
    block = _automation_block("outdoor_holiday_light_loop")

    assert "trigger: time_pattern" in block
    assert 'minutes: "/1"' in block
    assert "event: start" in block
    assert "states('sensor.active_outdoor_holiday') | trim" in block
    assert "action: script.apply_outdoor_holiday_scene" in block
    assert 'holiday_key: "{{ states(\'sensor.active_outdoor_holiday\') | trim }}"' in block


def test_christmas_tree_behavior_uses_explicit_conditions_not_automation_toggles() -> None:
    text = HOLIDAYS_PATH.read_text(encoding="utf-8")
    block = _automation_block("christmas_lights_off")

    assert "initial_state: false" not in text
    assert "automation.turn_on" not in text
    assert "automation.turn_off" not in text
    assert "toggle_christmas_automation_during_christmas_season" not in text
    assert "entity_id: binary_sensor.christmas_season" in block
    assert "id: midnight" in block
    assert "now().month == 1 and now().day == 1" in block
    assert "action: script.turn_off_christmas_lights" in block


def test_christmas_tree_power_skips_unregistered_seasonal_targets() -> None:
    text = HOLIDAYS_PATH.read_text(encoding="utf-8")
    start = text.index("  set_christmas_tree_power:")
    end = text.index("  turn_off_christmas_lights:")
    script = text[start:end]

    assert "value_template: \"{{ has_value(repeat.item.entity_id) }}\"" in script
    assert "continue_on_error: true" in script
    assert "switch.christmas_tree" in script
    assert "light.christmas_lights" in script

    # Callers go through the guarded script instead of addressing the seasonal
    # entities directly, which logs service errors while they are unregistered.
    callers = text[:start] + text[end:]
    assert "action: switch.turn_on" not in callers
    assert "action: script.set_christmas_tree_power" in callers


def test_rotation_ticks_only_send_on_scene_change_and_hold_overnight() -> None:
    block = _automation_block("outdoor_holiday_light_loop")
    assert "rotate: \"{{ trigger.id == 'rotate' }}\"" in block

    text = HOLIDAYS_PATH.read_text(encoding="utf-8")
    assert "is_rotation_tick: \"{{ rotate in [true, 'true', 'True', 'on'] }}\"" in text
    assert "is_state('input_select.house_mode', 'in_bed')" in text
    assert "is_state('sun.sun', 'below_horizon') and now().hour < 12" in text
    assert "(now().minute % (cadence_minutes | int)) == 0 and not overnight_hold" in text
    # The Hogmanay countdown keeps rotating even inside the overnight hold.
    assert "or (fast_window_active in [true, 'true', 'True', 'on'])" in text
