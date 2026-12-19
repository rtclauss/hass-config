from __future__ import annotations

import ast
import json
from pathlib import Path

import jinja2
import yaml

from tests.privacy_ids import HOME_CODE_LIST


ROOT = Path(__file__).resolve().parents[1]
CAR_PATH = ROOT / "packages" / "car.yaml"
TRIPS_PATH = ROOT / "packages" / "trips.yaml"
ZIGBEE_ZWAVE_PATH = ROOT / "packages" / "zigbee_zwave.yaml"
BIRDS_PATH = ROOT / "packages" / "birds.yaml"
UTILITIES_PATH = ROOT / "packages" / "utilities.yaml"
HOLIDAYS_PATH = ROOT / "packages" / "holidays.yaml"
WORKDAY_PATH = ROOT / "packages" / "workday.yaml"
CONFIGURATION_PATH = ROOT / "configuration.yaml"
OCTOPRINT_PATH = ROOT / "packages" / "octoprint.yaml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _automation_block(path: Path, automation_id: str) -> str:
    lines = path.read_text(encoding="utf-8").splitlines()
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
        raise AssertionError(f"Could not find automation block {automation_id!r} in {path.name}")

    end = len(lines)
    for index in range(start + 1, len(lines)):
        if lines[index].startswith("  - "):
            end = index
            break

    return "\n".join(lines[start:end])


def _top_level_mapping_block(path: Path, section_name: str, key_name: str) -> str:
    lines = path.read_text(encoding="utf-8").splitlines()
    section_header = f"{section_name}:"
    section_start = None

    for index, line in enumerate(lines):
        if line == section_header:
            section_start = index
            break

    if section_start is None:
        raise AssertionError(f"Could not find section {section_name!r} in {path.name}")

    key_line = f"  {key_name}:"
    start = None
    for index in range(section_start + 1, len(lines)):
        line = lines[index]
        if line and not line.startswith(" "):
            break
        if line == key_line:
            start = index
            break

    if start is None:
        raise AssertionError(f"Could not find {section_name}.{key_name} in {path.name}")

    end = len(lines)
    for index in range(start + 1, len(lines)):
        line = lines[index]
        if line.startswith("  ") and not line.startswith("    ") and line.strip():
            end = index
            break
        if line and not line.startswith(" "):
            end = index
            break

    return "\n".join(lines[start:end])


def _template_sensor_block(path: Path, unique_id: str) -> str:
    lines = path.read_text(encoding="utf-8").splitlines()
    marker = f"        unique_id: {unique_id}"
    start = None

    for index, line in enumerate(lines):
        if line != marker:
            continue
        for candidate in range(index, -1, -1):
            if lines[candidate].startswith("      - name: "):
                start = candidate
                break
        if start is not None:
            break

    if start is None:
        raise AssertionError(f"Could not find template sensor {unique_id!r} in {path.name}")

    end = len(lines)
    for index in range(start + 1, len(lines)):
        if lines[index].startswith("      - name: "):
            end = index
            break

    return "\n".join(lines[start:end])


def _template_state_body(sensor_block: str) -> str:
    lines = sensor_block.splitlines()
    start = None

    for index, line in enumerate(lines):
        if line == "        state: >":
            start = index + 1
            break

    if start is None:
        raise AssertionError("Template sensor block has no state template")

    end = len(lines)
    for index in range(start, len(lines)):
        line = lines[index]
        if line.startswith("        ") and not line.startswith("          ") and line.strip():
            end = index
            break

    return "\n".join(lines[start:end])


def test_tesla_departure_planner_waits_for_helpers_on_startup() -> None:
    text = _read(CAR_PATH)

    assert "id: tesla_departure_planner_apply" in text
    assert "condition: trigger\n                id: startup" in text
    assert 'delay: "00:00:30"' in text


def test_tesla_departure_planner_notification_uses_notify_all_with_error_tolerance() -> None:
    text = _read(CAR_PATH)

    assert "id: tesla_departure_planner_apply" in text
    assert "continue_on_error: true" in text
    assert "action: notify.notify_all" in text


def test_time_to_home_template_handles_unavailable_source_state() -> None:
    text = _read(TRIPS_PATH)

    assert "name: time_to_home" in text
    assert "states('sensor.me_to_home') | int(default=0)" in text
    assert "availability:" in text
    assert "'%02d:%02d:00' | format(hours, minutes)" in text


def test_trip_templates_treat_private_region_as_home_destination() -> None:
    text = _read(TRIPS_PATH)

    double_quoted = ", ".join(f'"{code}"' for code in HOME_CODE_LIST)
    single_quoted = ", ".join(f"'{code}'" for code in HOME_CODE_LIST)
    assert f'"{HOME_CODE_LIST[5]}"' in text
    assert f'destination_code not in ["", {double_quoted}]' in text
    assert f"{{% set home_codes = [{single_quoted}] %}}" in text

def test_trip_mode_manager_can_enable_trip_mode_when_departing_for_scheduled_travel() -> None:
    block = _automation_block(TRIPS_PATH, "trip_mode_manager")

    assert "id: depart_for_scheduled_trip" in block
    assert "trigger.id != 'depart_for_scheduled_trip'" in block
    assert "entity_id: binary_sensor.planned_work_trip_calendar" in block
    assert "sensor.ecobee_calendar_vacation_schedule" in block
    assert "scheduled_departure_lead_seconds = 6 * 3600" in block
    assert "start_ts - scheduled_departure_lead_seconds" in block


def test_bedroom_hour_of_day_remains_numeric() -> None:
    text = _read(ZIGBEE_ZWAVE_PATH)

    assert 'name: Bedroom hour of day' in text
    assert 'state: "{{ now().hour }}"' in text
    assert 'state: \'"{{ now().hour }}"\'' not in text


def test_bird_templates_guard_missing_json_fields() -> None:
    text = _read(BIRDS_PATH)

    assert "{% set raw_value = value | default('', true) | trim %}" in text
    assert "{% set raw_json = raw_value | replace('&#34;', '\"') | replace('&quot;', '\"') %}" in text
    assert "{% set payload = raw_json | from_json(default={}) %}" in text
    assert "payload is mapping and payload.common_name is defined" in text
    assert "value_json is defined and value_json is mapping and value_json.species is defined and value_json.species | count > 0" in text
    assert "value_json is defined and value_json is mapping and value_json.detections is defined and value_json.detections | length > 0" in text


def test_garden_birds_sensor_is_excluded_from_influxdb() -> None:
    text = _read(CONFIGURATION_PATH)

    influx_block = text.split("influxdb:\n", 1)[1].split("\ncloud:", 1)[0]

    assert "sensor.garden_birds" in influx_block


def test_large_z2m_lifecycle_helper_is_excluded_from_recorder() -> None:
    text = _read(CONFIGURATION_PATH)

    recorder_block = text.split("recorder:\n", 1)[1].split("\ninfluxdb:", 1)[0]

    assert "sensor.z2m_lifecycle_issues" in recorder_block
    assert "large selection maps as attributes" in recorder_block


def test_raw_fr24_large_payload_feeds_are_excluded_from_recorder() -> None:
    text = _read(CONFIGURATION_PATH)

    recorder_block = text.split("recorder:\n", 1)[1].split("\ninfluxdb:", 1)[0]

    assert "sensor.flightradar24_additional_tracked" in recorder_block
    assert "sensor.flightradar24_airport_arrivals" in recorder_block
    assert "sensor.flightradar24_airport_departures" in recorder_block
    assert "full flight lists in attributes" in recorder_block


def test_raw_weatheralerts_feed_is_excluded_from_recorder() -> None:
    text = _read(CONFIGURATION_PATH)

    recorder_block = text.split("recorder:\n", 1)[1].split("\ninfluxdb:", 1)[0]

    assert "sensor.weatheralerts_dakota_mnz070_mnc037" in recorder_block
    assert "sensor.nws_alerts" not in recorder_block
    assert "sensor.nws_dakota_county_alerts" not in recorder_block
    assert "full alert descriptions and instructions" in recorder_block


def test_raw_birdweather_top_50_feed_is_excluded_from_recorder() -> None:
    text = _read(CONFIGURATION_PATH)

    recorder_block = text.split("recorder:\n", 1)[1].split("\ninfluxdb:", 1)[0]
    recorder_entities = {
        line.strip().removeprefix("- ").strip()
        for line in recorder_block.splitlines()
        if line.strip().startswith("- ")
    }

    assert "sensor.top_50_bird_species" in recorder_entities
    assert "sensor.top_50_bird_species_2" in recorder_entities
    assert "full species list in attributes" in recorder_block


def test_octoprint_duration_templates_tolerate_unknown_timestamps() -> None:
    text = _read(OCTOPRINT_PATH)
    elapsed_block = _template_sensor_block(OCTOPRINT_PATH, "octoprint_time_elapsed")
    remaining_block = _template_sensor_block(OCTOPRINT_PATH, "octoprint_time_remaining")
    elapsed_state = _template_state_body(elapsed_block).lower()
    remaining_state = _template_state_body(remaining_block).lower()

    assert "start_raw = states('sensor.octoprint_start_time')" in text
    assert "finish_entity = 'sensor.octoprint_estimated_finish_time'" in text
    assert "finish_raw = states(finish_entity)" in text
    assert "as_timestamp(start_raw, default=none)" in text
    assert "as_timestamp(finish_raw, default=none)" in text
    assert "{{ has_value('sensor.octoprint_start_time') }}" in elapsed_block
    assert "{{ has_value('sensor.octoprint_estimated_finish_time') }}" in remaining_block
    assert "start is number" in text
    assert "finish is number" in text
    assert "unknown" not in elapsed_state
    assert "unknown" not in remaining_state
    assert "start_time: \"{{ states('sensor.octoprint_start_time') }}\"" in text
    assert "start_time: \"{{ states('sensor.octoprint_estimated_finish_time') }}\"" in text


def test_raw_f1_season_results_feed_is_excluded_from_recorder() -> None:
    text = _read(CONFIGURATION_PATH)

    recorder_block = text.split("recorder:\n", 1)[1].split("\ninfluxdb:", 1)[0]
    recorder_entities = {
        line.strip().removeprefix("- ").strip()
        for line in recorder_block.splitlines()
        if line.strip().startswith("- ")
    }

    assert "sensor.f1_season_results" in recorder_entities
    assert "full race result payloads in attributes" in recorder_block


def test_garbage_notifications_use_computed_pickup_date_sensor() -> None:
    text = _read(UTILITIES_PATH)

    assert "id: notify_garbage_day" in text
    assert "entity_id: calendar.garbage_collection" not in text
    assert "states('sensor.garbage_pickup_date')" in text
    assert 'message: DO NOT put out bins tonight. Garbage day has changed!' in text
    assert "Put out bins tonight. Garbage tomorrow." in text


def test_stale_entity_notification_only_exists_when_entities_are_present() -> None:
    block = _automation_block(UTILITIES_PATH, "check_non_responding_entities")

    assert "stale_threshold_hours: 12" in block
    assert "stale_entities:" in block
    assert "last_reported" in block
    assert "item.attributes.device_class != 'connectivity'" in block
    assert "persistent_notification.create" in block
    assert "persistent_notification.dismiss" in block
    assert "notification_id: stale-entities" in block
    assert "stale_entities | trim != ''" in block
    assert "have not reported in {{ stale_threshold_hours }} hours" in block
    assert "have not updated in 24 hours" not in block


def test_house_electrical_meter_never_emits_literal_unavailable() -> None:
    text = _read(UTILITIES_PATH)

    assert "name: house_electrical_meter" in text
    assert "{{ none }}" in text
    assert "unavailable\n" not in text.split("name: house_electrical_meter", 1)[1].split("name: house_electrical_meter_non_ev", 1)[0]


def test_garbage_pickup_template_keeps_dates_serializable() -> None:
    text = _read(HOLIDAYS_PATH)

    assert "garbage_pickup_window_json" not in text
    assert "garbage_pickup_window.range_start" not in text
    assert 'start_date_time: "{{ range_start }}"' in text
    assert 'end_date_time: "{{ range_end }}"' in text
    assert 'today: "{{ now().date().isoformat() }}"' in text
    assert 'today_weekday: "{{ now().weekday() }}"' in text
    assert "today.weekday()" not in text
    assert "week_mon.isoformat()" not in text
    assert "base_wed.isoformat()" not in text
    assert "strptime(base_wed, '%Y-%m-%d').date()" in text
    assert "ns = namespace(hit=false)" in text
    assert "holiday_mon_to_wed in [true, 'true', 'True', 'on']" in text
    assert 'base_wednesday: "{{ base_wed }}"' in text


def test_front_door_lock_template_has_backing_helper() -> None:
    text = _read(ZIGBEE_ZWAVE_PATH)

    input_boolean_block = text.split("input_boolean:\n", 1)[1].split(
        "\n########################\n# Input Numbers", 1
    )[0]

    assert "front_door_lock:" in input_boolean_block
    assert "unique_id: front_door_lock_template" in text
    assert "entity_id:\n                - input_boolean.front_door_lock" in text


def test_owner_suite_led_shutdown_waits_for_inovelli_state_settle() -> None:
    text = _read(ZIGBEE_ZWAVE_PATH)

    block = text.split("turn_off_owner_suite_inovelli_switch_leds:\n", 1)[1].split(
        "\n########################\n# REST Command",
        1,
    )[0]

    assert "state_grace: 30" in block
    assert "initial_grace_period" not in block
    assert "expected_state: 0" in block
    assert block.count("action: number.set_value") == 3
    assert "count: 2" in block
    assert block.count("seconds: 30") == 1


def test_retry_actions_use_current_state_grace_schema() -> None:
    text = _read(ZIGBEE_ZWAVE_PATH) + _read(WORKDAY_PATH)
    office_block = _automation_block(
        WORKDAY_PATH,
        "turn_off_office_lamp_when_work_tp_camera_active",
    )

    assert "initial_grace_period" not in text
    assert "state_grace: 5" in office_block
    assert 'expected_state:\n            - "off"' in office_block


def test_lights_off_except_only_targets_currently_on_lights() -> None:
    text = _read(ROOT / "packages" / "light.yaml")

    block = text.split("lights_off_except:\n", 1)[1].split(
        "\n########################\n# Sensor",
        1,
    )[0]

    assert "selectattr('state', 'eq', 'on')" in block
    assert "rejectattr('state','in','off')" not in block


def test_lights_off_except_skips_light_groups_that_contain_protected_members() -> None:
    text = _read(ROOT / "packages" / "light.yaml")

    block = text.split("lights_off_except:\n", 1)[1].split(
        "\n########################\n# Sensor",
        1,
    )[0]

    assert "protected_lights:" in block
    assert "state_attr(light.entity_id, 'entity_id')" in block
    assert "opaque_group_members" in block
    assert "'light.outside_front_lights': [" in block
    assert "'light.outside_front_door'" in block
    assert "'light.deck_all': [" in block
    assert "'light.deck_string'" in block
    assert "light.entity_id in excluded or (members | select('in', excluded)" in block
    assert "members | select('in', excluded)" in block
    assert "rejectattr('entity_id', 'in', protected_lights)" in block


def test_circadian_template_sensors_have_adaptive_lighting_fallbacks() -> None:
    text = _read(ROOT / "packages" / "light.yaml")

    block = text.split("name: circadian_brightness", 1)[1].split(
        "\n########################\n# Zone",
        1,
    )[0]

    assert "brightness_pct') | int(1)" in block
    assert "color_temp_kelvin') | int(1000)" in block
    assert "brightness_pct') |int" not in block
    assert "color_temp_kelvin') }}\n" not in block


def test_light_package_uses_kelvin_color_temperature_keys() -> None:
    text = _read(ROOT / "packages" / "light.yaml")

    assert "\n        color_temp:" not in text
    assert "color_temp_kelvin: 2000" in text
    assert "color_temp_kelvin: 2591" in text


def test_valetudo_startup_reconfigure_skips_unavailable_vacuums() -> None:
    block = _automation_block(ZIGBEE_ZWAVE_PATH, "reconfigure_valetudo_vacuums_on_startup")

    assert "entity_id: vacuum.valetudo_den" in block
    assert "entity_id: vacuum.valetudo_upstairs_vacuum" not in block
    assert "entity_id: vacuum.valetudo_mainlevel" not in block
    assert block.count("condition: not") == 1
    assert block.count("state: unavailable") == 1
    assert "reload_main_level_vacuum" not in block
    assert "reload_command: reload_den_vacuum" in block
    assert "reload_command: reload_upstairs_vacuum" in block
    assert block.count("continue_on_error: true") == 2


class _SecretLoader(yaml.SafeLoader):
    pass


_SecretLoader.add_constructor(
    "!secret", lambda loader, node: f"!secret {loader.construct_scalar(node)}"
)


def _zigbee_zwave_package() -> dict:
    return yaml.load(_read(ZIGBEE_ZWAVE_PATH), Loader=_SecretLoader)


def _valetudo_retry_script() -> dict:
    return _zigbee_zwave_package()["script"]["reload_valetudo_mqtt_with_retry"]


def _valetudo_retry_loop() -> dict:
    sequence = _valetudo_retry_script()["sequence"]
    return next(step["repeat"] for step in sequence if "repeat" in step)


def _render(template: str, variables: dict) -> str:
    return jinja2.Environment().from_string(template).render(**variables).strip()


def _render_native(template: str, variables: dict) -> object:
    """Render like HA script variables: literal results become native types."""
    rendered = _render(template, variables)
    try:
        return ast.literal_eval(rendered)
    except (ValueError, SyntaxError):
        return rendered


def _simulate_valetudo_retry(statuses: list[int]) -> dict:
    """Walk the script's repeat loop with HA-like semantics.

    Each status is the HTTP status the rest_command returns on that attempt;
    0 means the call raised (API not ready), so response_variable is unset.
    """
    script = _valetudo_retry_script()
    loop = _valetudo_retry_loop()
    variables = {
        "reload_command": "reload_upstairs_vacuum",
        "robot_name": "upstairs vacuum",
    }
    for key, value in script["variables"].items():
        variables[key] = _render_native(value, variables) if isinstance(value, str) else value
    max_attempts = int(variables["max_attempts"])

    calls = 0
    delays = 0
    index = 0
    while True:
        index += 1
        variables["repeat"] = {"index": index}
        for step in loop["sequence"]:
            if "variables" in step and "reload_response" in step["variables"]:
                variables["reload_response"] = dict(step["variables"]["reload_response"])
            elif "action" in step:
                status = statuses[calls] if calls < len(statuses) else 0
                calls += 1
                if status:
                    variables["reload_response"] = {"status": status, "content": "OK"}
            elif "variables" in step:
                for key, value in step["variables"].items():
                    variables[key] = _render_native(value, variables)
            elif "if" in step:
                condition = step["if"][0]["value_template"]
                if _render(condition, variables) == "True":
                    delays += 1
        until = loop["until"][0]["value_template"]
        if _render(until, variables) == "True":
            break
        assert index <= max_attempts, "retry loop is unbounded"

    return {
        "calls": calls,
        "delays": delays,
        "succeeded": variables["reload_ok"] is True,
        "max_attempts": max_attempts,
    }


def test_valetudo_startup_hands_reloads_to_non_blocking_retry_script() -> None:
    automation = next(
        item
        for item in _zigbee_zwave_package()["automation"]
        if item["id"] == "reconfigure_valetudo_vacuums_on_startup"
    )
    block = _automation_block(ZIGBEE_ZWAVE_PATH, "reconfigure_valetudo_vacuums_on_startup")

    # script.turn_on starts each robot's retry without waiting for it, so a
    # slow robot API never delays the den reload or later startup steps.
    assert "action: rest_command." not in block
    assert "action: script.reload_valetudo_mqtt_with_retry" not in block
    assert block.count("action: script.turn_on") == 2
    assert block.count("entity_id: script.reload_valetudo_mqtt_with_retry") == 2
    # Credentials are resolved inside the script so they never become
    # script variables that land in traces.
    assert "!secret" not in block
    assert automation["action"][0] == {"delay": "00:01:00"}

    script = _valetudo_retry_script()
    assert script["mode"] == "parallel"
    assert set(script["fields"]["reload_command"]["selector"]["select"]["options"]) == {
        "reload_den_vacuum",
        "reload_upstairs_vacuum",
    }


def test_valetudo_retry_loop_is_bounded_and_checks_api_response() -> None:
    script = _valetudo_retry_script()
    loop = _valetudo_retry_loop()
    call = next(step for step in loop["sequence"] if "action" in step)

    assert 1 < script["variables"]["max_attempts"] <= 60
    assert 0 < script["variables"]["retry_delay_seconds"] <= 300
    assert call["action"] == "rest_command.{{ reload_command }}"
    assert call["response_variable"] == "reload_response"
    assert call["continue_on_error"] is True
    assert call["data"] == {
        "mqtt_username": "!secret mqtt_user",
        "mqtt_password": "!secret mqtt_password",
    }
    assert "repeat.index >= max_attempts" in loop["until"][0]["value_template"]
    assert "reload_ok" in loop["until"][0]["value_template"]


def test_valetudo_retry_stops_on_first_accepted_response() -> None:
    result = _simulate_valetudo_retry([0, 0, 503, 200])

    assert result["succeeded"]
    assert result["calls"] == 4
    assert result["delays"] == 3


def test_valetudo_retry_succeeds_immediately_without_delay() -> None:
    result = _simulate_valetudo_retry([200])

    assert result == {**result, "succeeded": True, "calls": 1, "delays": 0}


def test_valetudo_retry_gives_up_after_max_attempts_and_reports() -> None:
    result = _simulate_valetudo_retry([])

    assert not result["succeeded"]
    assert result["calls"] == result["max_attempts"]
    # No pointless wait after the final attempt.
    assert result["delays"] == result["max_attempts"] - 1

    outcome = _valetudo_retry_script()["sequence"][-1]
    assert outcome["if"][0]["value_template"] == "{{ reload_ok }}"
    assert outcome["then"][0]["action"] == "persistent_notification.dismiss"
    failure = outcome["else"][0]
    assert failure["action"] == "persistent_notification.create"
    assert failure["data"]["notification_id"] == "{{ notification_id }}"
    assert _render(
        _valetudo_retry_script()["variables"]["notification_id"],
        {"reload_command": "reload_upstairs_vacuum"},
    ) == "valetudo-mqtt-reload-reload_upstairs_vacuum"


def test_valetudo_reload_commands_use_private_runtime_endpoints() -> None:
    den = _top_level_mapping_block(ZIGBEE_ZWAVE_PATH, "rest_command", "reload_den_vacuum")
    upstairs = _top_level_mapping_block(
        ZIGBEE_ZWAVE_PATH,
        "rest_command",
        "reload_upstairs_vacuum",
    )

    assert "url: !secret private_den_vacuum_mqtt_url" in den
    assert "payload: !secret private_den_vacuum_mqtt_payload" in den
    assert "url: !secret private_upstairs_vacuum_mqtt_url" in upstairs
    assert "payload: !secret private_upstairs_vacuum_mqtt_payload" in upstairs


def test_valetudo_reload_payloads_match_current_mqtt_schema() -> None:
    text = _read(ZIGBEE_ZWAVE_PATH)
    examples = _read(ROOT / "travis_secrets.example.yaml")

    assert "addICBINVMapProperty" not in text
    assert "ConsumableMonitoringCapability" not in text
    for name in ("den", "upstairs", "main_level"):
        key = f"private_{name}_vacuum_mqtt_payload"
        assert f"payload: !secret {key}" in text
        example = next(
            line.split(": ", 1)[1]
            for line in examples.splitlines()
            if line.startswith(f"{key}: ")
        )
        payload = json.loads(example.strip("'"))
        credentials = payload["connection"]["authentication"]["credentials"]
        assert credentials["username"] == "{{ mqtt_username }}"
        assert credentials["password"] == "{{ mqtt_password }}"
        assert "CarpetModeControlCapability" in payload["optionalExposedCapabilities"]
