"""#1315: the precipitation sensors read hourly rows from a cache filled by the
native weather.get_forecasts action, not the removed `forecast` attribute."""

from __future__ import annotations

import datetime
from pathlib import Path

import jinja2
import yaml

ROOT = Path(__file__).resolve().parents[1]
CACHE_PATH = ROOT / "packages" / "weather_forecast_cache.yaml"
WEATHER_PATH = ROOT / "packages" / "weather.yaml"
NOW = datetime.datetime(2026, 12, 19, 18, 0, tzinfo=datetime.timezone.utc)


class _Loader(yaml.SafeLoader):
    pass


_Loader.add_constructor("!secret", lambda loader, node: loader.construct_scalar(node))
_Loader.add_constructor("!include", lambda loader, node: loader.construct_scalar(node))


def _load(path: Path) -> dict:
    return yaml.load(path.read_text(encoding="utf-8"), Loader=_Loader)


def _cache_block() -> dict:
    return _load(CACHE_PATH)["template"][0]


def _render(template: str, **variables) -> str:
    env = jinja2.Environment(undefined=jinja2.StrictUndefined, extensions=["jinja2.ext.loopcontrols"])
    return env.from_string(template).render(**variables).strip()


def _rows(*probabilities: int) -> list[dict]:
    return [
        {
            "datetime": (NOW + datetime.timedelta(hours=i)).isoformat(),
            "condition": "rainy" if p else "sunny",
            "temperature": 40,
            "precipitation": 0,
            "precipitation_probability": p,
            "wind_speed": 5,
        }
        for i, p in enumerate(probabilities)
    ]


def test_cache_calls_the_native_hourly_forecast_action():
    block = _cache_block()
    calls = [
        step
        for node in block["action"]
        for step in node.get("then", [])
        if step.get("action") == "weather.get_forecasts"
    ]
    assert len(calls) == 2, "active provider first, then the fallbacks"
    for call in calls:
        assert call["data"] == {"type": "hourly"}
        assert call["continue_on_error"] is True
    assert calls[0]["target"]["entity_id"] == "{{ candidates[0] }}"
    assert calls[1]["target"]["entity_id"] == "{{ candidates[1:] }}"
    triggers = {t["trigger"] for t in block["trigger"]}
    assert {"homeassistant", "time_pattern", "event", "state"} <= triggers


def _sensor_fields(candidates, response):
    sensor = _cache_block()["sensor"][0]
    values = {"candidates": candidates, "hourly_response": response}
    return {
        "available": _render(sensor["availability"], **values),
        "state": _render(sensor["state"], **values),
        "source": _render(sensor["attributes"]["source"], **values),
        "forecast": _render(sensor["attributes"]["forecast"], **values),
    }


def test_cache_uses_the_first_provider_with_rows():
    response = {
        "weather.a": {"forecast": []},
        "weather.b": {"forecast": _rows(0, 70, 20)},
    }
    fields = _sensor_fields(["weather.a", "weather.b"], response)
    assert fields["available"] == "True"
    assert fields["state"] == "3"
    assert fields["source"] == "weather.b"
    assert "'precipitation_probability': 70" in fields["forecast"]
    assert "wind_speed" not in fields["forecast"], "only the fields consumers read"


def test_cache_is_unavailable_when_no_provider_answers():
    for response in ({}, {"weather.a": {"forecast": []}}):
        assert _sensor_fields(["weather.a"], response)["available"] == "False"
    assert _sensor_fields([], {})["available"] == "False"


def _precip_12h_template() -> str:
    sensors = _load(WEATHER_PATH)["template"]["sensor"]
    return next(s for s in sensors if s["name"] == "precip_next_12h")["state"]


def _precip_12h(rows) -> int:
    state_attr = lambda entity, attr: rows if (entity, attr) == ("sensor.weather_hourly_forecast", "forecast") else None
    return int(
        _render(
            _precip_12h_template(),
            state_attr=state_attr,
            utcnow=lambda: NOW,
            timedelta=datetime.timedelta,
            as_datetime=datetime.datetime.fromisoformat,
        )
    )


def test_precip_12h_reads_the_cache_and_keeps_the_missing_sentinel():
    template = _precip_12h_template()
    assert "sensor.weather_hourly_forecast" in template
    assert "forecast_json" not in template
    assert _precip_12h(None) == -1, "missing data stays distinguishable"
    assert _precip_12h([]) == -1
    assert _precip_12h(_rows(0, 0, 0)) == 0, "a dry forecast is 0, not missing"
    # Rows start 1 h out because the 12 h window starts 5 min from now.
    assert _precip_12h(_rows(0, 40, 10)) == 40
    assert _precip_12h(_rows(0, 41, 10)) == 41


def test_departure_rain_warning_threshold_matches_the_cache_values():
    autos = _load(WEATHER_PATH)["automation"]
    warning = next(a for a in autos if a["id"] == "window_open_departure_rain_warning")
    condition = next(
        c for c in warning["condition"]
        if c.get("condition") == "numeric_state" and c.get("entity_id") == "sensor.precip_next_12h"
    )
    above = condition["above"]
    assert above == 40
    assert not _precip_12h(_rows(0, above, 10)) > above
    assert _precip_12h(_rows(0, above + 1, 10)) > above


def test_active_weather_no_longer_selects_on_the_removed_attribute():
    sensors = _load(WEATHER_PATH)["template"]["sensor"]
    active = next(s for s in sensors if s["name"] == "active_weather_entity_id")
    text = yaml.safe_dump(active)
    assert "'forecast')" not in text.replace("'weather_hourly_forecast', 'forecast')", "")
    assert "sensor.weather_hourly_forecast" in active["attributes"]["forecast_json"]
