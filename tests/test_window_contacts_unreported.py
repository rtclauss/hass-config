"""Window sensors that cannot report must not read as closed windows (issue #1242).

binary_sensor.any_window_open only counts contacts that are reporting, so a dead
or unpaired contact silently looks closed. binary_sensor.window_contacts_unreported
names those windows, a local notice lists them, and the departure rain warning
fires for them too.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import json

import jinja2
import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
CLIMATE_PATH = ROOT / "packages" / "climate.yaml"
WEATHER_PATH = ROOT / "packages" / "weather.yaml"


class _Loader(yaml.SafeLoader):
    pass


_Loader.add_multi_constructor("!", lambda loader, suffix, node: None)


def _load(path: Path) -> dict:
    return yaml.load(path.read_text(encoding="utf-8"), Loader=_Loader)


def _template_entity(unique_id: str) -> dict:
    config = _load(CLIMATE_PATH)
    return next(
        entity
        for block in config["template"]
        for entities in block.values()
        if isinstance(entities, list)
        for entity in entities
        if entity.get("unique_id") == unique_id
    )


def _automation(path: Path, automation_id: str) -> dict:
    return next(item for item in _load(path)["automation"] if item.get("id") == automation_id)


@dataclass
class _State:
    entity_id: str
    state: str
    attributes: dict = field(default_factory=dict)


class _States:
    def __init__(self, rows: list[_State]) -> None:
        self._rows = {row.entity_id: row for row in rows}

    def __call__(self, entity_id: str) -> str:
        row = self._rows.get(entity_id)
        return row.state if row else "unknown"

    @property
    def binary_sensor(self) -> list[_State]:
        return [row for row in self._rows.values() if row.entity_id.startswith("binary_sensor.")]

    def get(self, entity_id: str) -> _State | None:
        return self._rows.get(entity_id)


def _env(rows: list[_State], *, models: dict[str, str], names: dict[str, str], excluded: str = "") -> jinja2.Environment:
    rows = rows + [_State("input_text.any_window_open_exclude_entities", excluded)]
    states = _States(rows)
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(ROOT / "custom_templates"),
        undefined=jinja2.ChainableUndefined,
        extensions=["jinja2.ext.do"],
    )
    env.filters["regex_replace"] = lambda value, find, replace: __import__("re").sub(find, replace, value)
    env.filters["to_json"] = json.dumps
    env.filters["from_json"] = json.loads
    env.tests["search"] = lambda value, pattern: __import__("re").search(pattern, value) is not None
    env.globals.update(
        states=states,
        is_state=lambda entity_id, value: states(entity_id) == value,
        state_attr=lambda entity_id, attr: (states.get(entity_id).attributes.get(attr) if states.get(entity_id) else None),
        device_id=lambda entity_id: entity_id if entity_id in models else None,
        device_attr=lambda did, attr: models.get(did, ""),
        entity_name=lambda entity_id: names.get(entity_id, ""),
        device_name=lambda entity_id: "",
        area_name=lambda entity_id: "",
    )
    return env


def _render_status(rows: list[_State], *, models: dict[str, str], names: dict[str, str], excluded: str = "") -> list[dict]:
    env = _env(rows, models=models, names=names, excluded=excluded)
    template = "{% from 'window_reporting.jinja' import window_report_rows_json %}{{ window_report_rows_json() }}"
    return json.loads(env.from_string(template).render())


def _render_entity(rows: list[_State], *, models: dict[str, str], names: dict[str, str]) -> dict[str, str]:
    env = _env(rows, models=models, names=names)
    entity = _template_entity("window_contacts_unreported")
    rendered = {"state": env.from_string(entity["state"]).render().strip()}
    for key, template in entity["attributes"].items():
        rendered[key] = env.from_string(template).render().strip()
    return rendered


def _availability(slug: str, state: str, name: str) -> _State:
    return _State(f"binary_sensor.z2m_{slug}_availability", state, {"friendly_name": f"Z2M {name} Availability"})


def _contact(slug: str, state: str, device_class: str = "window") -> _State:
    return _State(f"binary_sensor.{slug}_contact", state, {"device_class": device_class})


PARASOLL = "PARASOLL door/window sensor"


def test_dead_deleted_and_offline_windows_are_unreported_and_named() -> None:
    rows = [
        _availability("office_window", "on", "Office/Window"),
        _contact("office_window", "off"),
        # Battery died: contact unavailable, Z2M marks it offline.
        _availability("kitchen_north_window", "off", "Kitchen/North Window"),
        _contact("kitchen_north_window", "unavailable"),
        # Left the network: HA deleted the contact, only availability remains.
        _availability("kitchen_bay_middle_window", "unknown", "Kitchen/Bay Middle Window"),
        # Stale "open" from a contact whose device is offline is not trusted.
        _availability("guest_bathroom_window", "off", "Guest Bathroom/Window"),
        _contact("guest_bathroom_window", "on"),
    ]
    models = {row.entity_id: PARASOLL for row in rows if row.entity_id.endswith("_contact")}
    names = {
        "binary_sensor.office_window_contact": "Office Window",
        "binary_sensor.kitchen_north_window_contact": "Kitchen North Window",
        "binary_sensor.guest_bathroom_window_contact": "Guest Bathroom Window",
    }

    status = {row["entity_id"]: row for row in _render_status(rows, models=models, names=names)}

    assert status["binary_sensor.office_window_contact"]["reporting"] is True
    unreported = {row["name"] for row in status.values() if not row["reporting"]}
    assert unreported == {"Kitchen North Window", "Kitchen Bay Middle Window", "Guest Bathroom Window"}


def test_excluded_and_non_parasoll_openings_are_ignored() -> None:
    rows = [
        _availability("mailbox", "off", "Mailbox"),
        _contact("mailbox", "unavailable", device_class="opening"),
        _contact("garage_side_door", "unavailable", device_class="door"),
        _contact("fridge_door", "unavailable", device_class="opening"),
    ]
    models = {
        "binary_sensor.mailbox_contact": PARASOLL,
        "binary_sensor.fridge_door_contact": "Some other sensor",
    }

    status = _render_status(rows, models=models, names={}, excluded="binary_sensor.mailbox_contact")

    assert status == []


def test_sensor_state_and_attributes_come_from_unreported_rows() -> None:
    entity = _template_entity("window_contacts_unreported")

    assert entity["device_class"] == "problem"
    assert set(entity["attributes"]) == {"unreported_windows", "unreported_count", "window_count"}
    # State-based template entities resolve variables only at load, so the
    # roster must be computed in each reactive template, not in variables.
    assert "variables" not in entity
    for template in [entity["state"], *entity["attributes"].values()]:
        assert "window_report_rows_json()" in template


def test_sensor_follows_a_window_failing_and_recovering() -> None:
    models = {"binary_sensor.office_window_contact": PARASOLL}
    names = {"binary_sensor.office_window_contact": "Office Window"}
    healthy = [_availability("office_window", "on", "Office/Window"), _contact("office_window", "off")]
    failed = [_availability("office_window", "off", "Office/Window"), _contact("office_window", "unavailable")]

    assert _render_entity(healthy, models=models, names=names) == {
        "state": "False",
        "unreported_windows": "",
        "unreported_count": "0",
        "window_count": "1",
    }
    assert _render_entity(failed, models=models, names=names) == {
        "state": "True",
        "unreported_windows": "Office Window",
        "unreported_count": "1",
        "window_count": "1",
    }
    assert _render_entity(healthy, models=models, names=names)["state"] == "False"


def test_departure_rain_warning_fires_for_unreported_windows() -> None:
    automation = _automation(WEATHER_PATH, "window_open_departure_rain_warning")
    first = automation["condition"][0]

    assert first["condition"] == "or"
    assert {item["entity_id"] for item in first["conditions"]} == {
        "binary_sensor.any_window_open",
        "binary_sensor.window_contacts_unreported",
    }
    message = next(step for step in automation["action"] if "data" in step)["data"]["message"]
    rendered = " ".join(
        jinja2.Environment(undefined=jinja2.StrictUndefined)
        .from_string(message)
        .render(
            trigger={"id": "leave_home"},
            is_state=lambda entity_id, state: (entity_id, state)
            == ("binary_sensor.window_contacts_unreported", "on"),
            state_attr=lambda entity_id, attribute: (
                "Kitchen North Window, Office Window" if attribute == "unreported_windows" else ""
            ),
        )
        .split()
    )

    # No window is known to be open, so it must not claim one is; it names the
    # windows the house cannot see instead.
    assert "Close" not in rendered
    assert rendered == (
        "You're leaving home and rain is likely in the next 12 hours. These window sensors "
        "can't report, so check them by hand: Kitchen North Window, Office Window."
    )


@pytest.mark.parametrize("automation_id", ["window_open_home_rain_warning", "alert_house_windows_open_pressure_dropping"])
def test_open_window_pushes_mention_unreported_windows(automation_id: str) -> None:
    automation = _automation(WEATHER_PATH, automation_id)
    message = next(step for step in automation["action"] if "data" in step)["data"]["message"]

    assert "binary_sensor.window_contacts_unreported" in message
    # The push itself still needs a window that is known to be open.
    assert any(
        cond.get("entity_id") == "binary_sensor.any_window_open" and cond.get("state") == "on"
        for cond in automation["condition"]
    )


def test_unreported_notice_is_local_only_and_clears() -> None:
    automation = _automation(CLIMATE_PATH, "window_contacts_unreported_notice")
    text = yaml.safe_dump(automation)

    assert "persistent_notification.create" in text
    assert "persistent_notification.dismiss" in text
    assert "notify." not in text
    assert "mobile_app" not in text
