from __future__ import annotations

from pathlib import Path
import re

import jinja2
import yaml

from privacy_ids import SECONDARY_NOTIFY_SERVICE, VEHICLE_ENTITY_SLUG


WEATHER_PATH = Path(__file__).resolve().parents[1] / "packages" / "weather.yaml"


def test_car_window_alert_closes_windows_even_when_notification_is_throttled() -> None:
    text = WEATHER_PATH.read_text(encoding="utf-8")

    assert "alert_car_windows_open_pressure_dropping" in text
    assert "choose:" in text
    assert "action: cover.close_cover" in text
    assert "resource_template: >-" in text
    assert "timeout: 20" in text
    assert "state_attr('zone.home', 'latitude')" in text
    assert "state_attr('zone.home', 'longitude')" in text
    assert "latitude=0&longitude=0" not in text
    assert "Check if we already notified within the last hour" in text
    assert f"action: {SECONDARY_NOTIFY_SERVICE}" in text


def test_open_meteo_precipitation_template_handles_non_json_response() -> None:
    text = WEATHER_PATH.read_text(encoding="utf-8")

    assert f"name: {VEHICLE_ENTITY_SLUG}_precip_next_2hr" in text
    assert "{% set payload = value_json if value_json is mapping else {} %}" in text
    assert "{% set hourly = payload.get('hourly', {}) %}" in text
    assert "value_json.hourly" not in text


def test_notify_weather_alert_uses_current_nws_alert_payload_shape() -> None:
    text = WEATHER_PATH.read_text(encoding="utf-8")

    assert "id: notify_weather_alert" in text
    assert "state_attr('sensor.nws_alerts', 'Alerts')" in text
    assert "repeat.item.Event" in text
    assert "repeat.item.Description" in text
    assert "repeat.item.Headline" in text
    assert "action: notify.all" in text
    assert "notify.notify_all" not in text
    assert "message: >-\n            {{ state_attr('sensor.nws_alerts', 'Description') }}" not in text


def test_pressure_drop_window_alert_names_open_windows() -> None:
    text = WEATHER_PATH.read_text(encoding="utf-8")

    assert "state_attr('binary_sensor.any_window_open', 'open_windows')" in text
    assert "these windows are open: {{ open_windows }}" in text


def _precip_rest_sensor() -> dict:
    class _Loader(yaml.SafeLoader):
        pass

    _Loader.add_multi_constructor("!", lambda loader, suffix, node: None)
    data = yaml.load(WEATHER_PATH.read_text(encoding="utf-8"), Loader=_Loader)
    (sensor,) = [
        s
        for s in data["sensor"]
        if isinstance(s, dict)
        and s.get("platform") == "rest"
        and s.get("unique_id") == f"{VEHICLE_ENTITY_SLUG}_precip_next_2hr"
    ]
    return sensor


def _render_precip_resource(attributes: dict[str, dict[str, float]]) -> str:
    def state_attr(entity_id: str, attribute: str):
        return attributes.get(entity_id, {}).get(attribute)

    template = jinja2.Environment().from_string(_precip_rest_sensor()["resource_template"])
    return template.render(state_attr=state_attr).strip()


def _vehicle_tracker() -> str:
    template = _precip_rest_sensor()["resource_template"]
    match = re.search(r"state_attr\('(device_tracker\.[a-z0-9_]+)', 'latitude'\)", template)
    assert match is not None
    return match.group(1)


def test_precip_resource_template_never_renders_empty_at_startup() -> None:
    # Regression for #1282: before the vehicle tracker and zone.home have
    # coordinates, the REST platform aborted setup with "The resource is not
    # set". The template must still render a URL, without fake coordinates.
    url = _render_precip_resource({})

    assert url == (
        "https://api.open-meteo.com/v1/forecast"
        "?hourly=precipitation_probability&forecast_hours=2&timezone=auto"
    )
    assert "latitude" not in url
    assert "longitude" not in url


def test_precip_resource_template_prefers_vehicle_then_home_coordinates() -> None:
    vehicle = {"latitude": 10.12345, "longitude": -20.54321}
    home = {"latitude": 11.5, "longitude": -21.25}

    both = _render_precip_resource({_vehicle_tracker(): vehicle, "zone.home": home})
    assert "latitude=10.1235&longitude=-20.5432" in both

    home_only = _render_precip_resource({"zone.home": home})
    assert "latitude=11.5000&longitude=-21.2500" in home_only

    for url in (both, home_only):
        assert url.startswith("https://api.open-meteo.com/v1/forecast?latitude=")
        assert url.endswith("&hourly=precipitation_probability&forecast_hours=2&timezone=auto")


def test_precip_value_template_reports_no_data_for_open_meteo_error_payload() -> None:
    template = jinja2.Environment().from_string(_precip_rest_sensor()["value_template"])

    error_payload = {"error": True, "reason": "Provide latitude and longitude, or a bounding_box."}
    assert template.render(value_json=error_payload).strip() == "-1"
    good_payload = {"hourly": {"precipitation_probability": [20, 65]}}
    assert template.render(value_json=good_payload).strip() == "65"
