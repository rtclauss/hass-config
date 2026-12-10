"""The Thursday curling league calendar is a Tesla planner trip source.

League games are published without a location, and an event with no location
is never a trip. Every league game is at one club, so a league event with no
location defaults to that club's private location, whose first comma part
names the club's zone.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import jinja2


ROOT = Path(__file__).resolve().parents[1]
CAR_PATH = ROOT / "packages" / "car.yaml"
TEMPLATE_PATH = ROOT / "private_templates" / "car.yaml.tmpl"
LEAGUE_CALENDAR = "calendar.curling_thursday_league"
DEFAULT_LOCATION = json.loads(
    (ROOT / "examples" / "private_values.example.json").read_text(encoding="utf-8")
)["tesla_league_default_location"]


def _text() -> str:
    return CAR_PATH.read_text(encoding="utf-8")


def _trip_sensor_block() -> str:
    match = re.search(
        r"  - trigger:\n(.*?)\n    binary_sensor:\n      - name: upcoming_trip_charging",
        _text(),
        re.DOTALL,
    )
    assert match is not None
    return match.group(1)


def _league_loop() -> str:
    match = re.search(
        r"(\{% for event in league_events_list %\}.*?\{% endfor %\})",
        _trip_sensor_block(),
        re.DOTALL,
    )
    assert match is not None
    return match.group(1)


def test_league_calendar_triggers_a_recompute() -> None:
    triggers = _trip_sensor_block().split("    action:", 1)[0]
    assert f"- {LEAGUE_CALENDAR}" in triggers


def test_league_calendar_events_are_fetched_and_parsed() -> None:
    block = _trip_sensor_block()
    assert f"entity_id: {LEAGUE_CALENDAR}" in block
    assert "response_variable: league_event_window" in block
    assert "league_event_window: null" in block
    assert f"league_event_window['{LEAGUE_CALENDAR}'].events" in block
    assert "league_events_list:" in block


def test_league_default_location_is_a_private_value() -> None:
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    assert (
        "league_default_location: @@PRIVATE:tesla_league_default_location|json@@"
        in template
    )
    assert f"league_default_location: {json.dumps(DEFAULT_LOCATION)}" in _trip_sensor_block()


def _location_for(event: dict) -> str:
    loop = _league_loop()
    line = next(
        candidate.strip()
        for candidate in loop.splitlines()
        if "{% set location =" in candidate
    )
    template = line + "{{ location }}"
    return jinja2.Environment().from_string(template).render(
        event=event, league_default_location=DEFAULT_LOCATION
    )


def test_league_event_without_location_uses_the_league_club() -> None:
    assert _location_for({"summary": "Thu League G5"}) == DEFAULT_LOCATION
    assert _location_for({"summary": "Thu League G5", "location": ""}) == DEFAULT_LOCATION
    assert _location_for({"summary": "Thu League G5", "location": "   "}) == DEFAULT_LOCATION


def test_league_event_with_location_keeps_it() -> None:
    assert _location_for({"location": "Elsewhere Club, Town, MN"}) == "Elsewhere Club, Town, MN"


def test_league_events_become_timed_non_flight_candidates() -> None:
    loop = _league_loop()
    assert "not all_day and not should_skip_charging_event(summary, description, location)" in loop
    assert "'source': 'Curling League'" in loop
    assert "'location': location" in loop
