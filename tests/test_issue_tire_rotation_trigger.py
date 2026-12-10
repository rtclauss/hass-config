"""Tire rotation reminder: counted from the last recorded service, one push per cycle.

The old trigger fired at every multiple of 6,250 odometer miles, so new tires
(or a rotation off-schedule) never restarted the count. The reminder now counts
from input_number.tesla_tire_service_odometer, which the owner records with
input_button.tesla_tires_serviced or the "Rotated" button on the push.
"""

from __future__ import annotations

from pathlib import Path

import jinja2
import pytest
import yaml
from privacy_ids import VEHICLE_ENTITY_SLUG


CAR_PATH = Path(__file__).resolve().parents[1] / "packages" / "car.yaml"
ODOMETER = f"sensor.{VEHICLE_ENTITY_SLUG}_odometer"
REMAINING = "sensor.tesla_tire_rotation_miles_remaining"
ANCHOR = "input_number.tesla_tire_service_odometer"
INTERVAL = "input_number.tesla_tire_rotation_interval_mi"
LATCH = "input_boolean.tesla_tire_rotation_reminder_sent"
BUTTON = "input_button.tesla_tires_serviced"
TAG = "tesla_tire_rotation"


class _Loader(yaml.SafeLoader):
    pass


_Loader.add_multi_constructor("!", lambda loader, suffix, node: None)


def _config() -> dict:
    return yaml.load(CAR_PATH.read_text(encoding="utf-8"), Loader=_Loader)


def _automation() -> dict:
    return next(a for a in _config()["automation"] if a.get("id") == "tire_rotation")


def _branches() -> tuple[dict, dict, dict]:
    (choose_step,) = _automation()["action"]
    serviced, clear, push = choose_step["choose"]
    return serviced, clear, push


def _remaining_sensor() -> dict:
    for block in _config()["template"]:
        for sensor in block.get("sensor", []):
            if sensor.get("default_entity_id") == REMAINING:
                return sensor
    raise AssertionError(f"Could not find {REMAINING}")


def _render(template: str, states: dict[str, str]) -> str:
    env = jinja2.Environment()
    env.globals["states"] = lambda entity_id: states.get(entity_id, "unknown")
    env.globals["has_value"] = lambda entity_id: states.get(entity_id, "unknown") not in (
        "unknown",
        "unavailable",
    )
    return env.from_string(template).render().strip()


def _states(odometer: str, anchor: str = "103538", interval: str = "6250") -> dict[str, str]:
    return {ODOMETER: odometer, ANCHOR: anchor, INTERVAL: interval}


def test_old_modulo_schedule_is_gone() -> None:
    text = CAR_PATH.read_text(encoding="utf-8")
    assert "% 6250" not in text
    assert "alias: Tire Rotations" in text


@pytest.mark.parametrize(
    "odometer,expected",
    [
        ("103538", 6250.0),  # just serviced
        ("106250", 3538.0),  # an old 6,250-mile multiple no longer matters
        ("109788", 0.0),  # due
        ("110000", -212.0),  # overdue
    ],
)
def test_miles_remaining_counts_from_the_last_service(odometer: str, expected: float) -> None:
    sensor = _remaining_sensor()
    assert sensor["unit_of_measurement"] == "mi"
    assert float(_render(sensor["state"], _states(odometer))) == expected


@pytest.mark.parametrize(
    "states",
    [
        _states("103538", anchor="0"),  # never recorded
        _states("unavailable"),
        _states("unknown"),
    ],
)
def test_miles_remaining_is_unavailable_without_a_recorded_service(states: dict[str, str]) -> None:
    assert _render(_remaining_sensor()["availability"], states) == "False"


def test_service_record_and_latch_restore_across_restarts() -> None:
    config = _config()
    assert "initial" not in config["input_number"]["tesla_tire_service_odometer"]
    assert config["input_number"]["tesla_tire_rotation_interval_mi"]["initial"] == 6250
    assert "initial" not in config["input_boolean"]["tesla_tire_rotation_reminder_sent"]
    assert "tesla_tires_serviced" in config["input_button"]


def test_triggers_cover_due_recheck_clear_and_service() -> None:
    automation = _automation()
    assert automation["mode"] == "queued"
    triggers = {(t["id"], t["trigger"]): t for t in automation["trigger"]}

    due = triggers[("due", "numeric_state")]
    assert due["entity_id"] == REMAINING and due["below"] == 1
    assert triggers[("daily_recheck", "time")]["at"] == "09:00:00"
    cleared = triggers[("cleared", "numeric_state")]
    assert cleared["entity_id"] == REMAINING and cleared["above"] == 0

    button = triggers[("serviced", "state")]
    assert button["entity_id"] == BUTTON
    # The first-ever press leaves `unknown`, so it must not be excluded.
    assert button["not_from"] == "unavailable"
    # Going unavailable/unknown is an entity lifecycle change, not a press.
    assert set(button["not_to"]) == {"unavailable", "unknown"}
    event = triggers[("serviced", "event")]
    assert event["event_type"] == "mobile_app_notification_action"
    assert event["event_data"] == {"action": "TESLA_TIRES_SERVICED"}


def test_push_once_per_cycle_with_status_and_rotated_buttons() -> None:
    _, _, push = _branches()
    assert {"condition": "trigger", "id": ["due", "daily_recheck"]} in push["conditions"]
    assert {"condition": "state", "entity_id": LATCH, "state": "off"} in push["conditions"]
    assert {"condition": "numeric_state", "entity_id": REMAINING, "below": 1} in push["conditions"]

    notify, set_latch = push["sequence"]
    assert notify["action"] == "notify.all"
    data = notify["data"]["data"]
    assert data["tag"] == TAG
    status = f"/?more-info-entity-id={REMAINING}"
    assert data["url"] == status and data["clickAction"] == status
    actions = {a["action"]: a for a in data["actions"]}
    assert actions["TESLA_TIRES_SERVICED"]["title"] == "Rotated"
    assert actions["URI"]["uri"] == status
    assert set_latch == {"action": "input_boolean.turn_on", "target": {"entity_id": LATCH}}


def test_push_message_names_miles_since_the_last_service() -> None:
    _, _, push = _branches()
    template = push["sequence"][0]["data"]["message"].replace(
        f"state_attr('{REMAINING}', 'last_service_odometer')", "'103538'"
    )
    message = _render(template, _states("109800"))
    assert "6,262 mi since its tires were last rotated or replaced (at 103,538 mi)" in message


def test_recording_a_service_restarts_the_count_from_the_odometer() -> None:
    serviced, _, _ = _branches()
    assert serviced["conditions"][0] == {"condition": "trigger", "id": "serviced"}
    (step,) = serviced["sequence"]
    assert step["if"] == [
        {
            "condition": "not",
            "conditions": [
                {"condition": "state", "entity_id": ODOMETER, "state": ["unavailable", "unknown"]}
            ],
        }
    ]
    (set_value,) = step["then"]
    assert set_value["action"] == "input_number.set_value"
    assert set_value["target"] == {"entity_id": ANCHOR}
    assert _render(set_value["data"]["value"], _states("103538.27")) == "103538.0"
    # A failed record is local only; it never pushes.
    (fallback,) = step["else"]
    assert fallback["action"] == "persistent_notification.create"


class _State:
    def __init__(self, state: str) -> None:
        self.state = state


@pytest.mark.parametrize(
    "trigger,records",
    [
        ({"platform": "state", "to_state": _State("2026-11-29T01:07:59+00:00")}, True),
        ({"platform": "event"}, True),
        # Entity removal: Home Assistant passes new_state=None to the trigger.
        ({"platform": "state", "to_state": None}, False),
    ],
)
def test_button_removal_never_resets_the_recorded_service(trigger: dict, records: bool) -> None:
    serviced, _, _ = _branches()
    (guard,) = [c for c in serviced["conditions"] if c.get("condition") == "template"]
    env = jinja2.Environment()
    rendered = env.from_string(guard["value_template"]).render(trigger=trigger).strip()
    assert rendered == str(records)


def test_recorded_service_clears_the_push_silently() -> None:
    _, clear, _ = _branches()
    assert {"condition": "trigger", "id": "cleared"} in clear["conditions"]
    assert {"condition": "state", "entity_id": LATCH, "state": "on"} in clear["conditions"]
    unlatch, remove = clear["sequence"]
    assert unlatch == {"action": "input_boolean.turn_off", "target": {"entity_id": LATCH}}
    assert remove == {
        "action": "notify.all",
        "data": {"message": "clear_notification", "data": {"tag": TAG}},
    }
