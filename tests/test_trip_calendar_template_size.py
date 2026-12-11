"""Trip calendar events must stay under Home Assistant's template output cap (issue #1285).

The trip coordinator used to serialize the whole 180-day calendar.get_events
responses with to_json. Long descriptions pushed that past the 262144-byte
template output limit, the run aborted, and every trip sensor went stale.
custom_templates/trip_events.jinja now keeps only the fields the sensors read,
caps the event count, and trims long descriptions without losing the keywords
the trip and flight rules match on.
"""

from __future__ import annotations

import json
from pathlib import Path

import jinja2
import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
TRIPS_PATH = ROOT / "packages" / "trips.yaml"
TEMPLATE_OUTPUT_LIMIT = 262144
EVENT_VARIABLES = ("curling_events", "personal_events", "work_trip_events")
KEYWORDS_AT_END = (
    "#vacation",
    "stay at",
    "friend",
    "created from an email you received in gmail",
    "booking code:",
)


class _Loader(yaml.SafeLoader):
    pass


_Loader.add_multi_constructor("!", lambda loader, suffix, node: None)


def _env() -> jinja2.Environment:
    env = jinja2.Environment(loader=jinja2.FileSystemLoader(ROOT / "custom_templates"))
    env.filters["to_json"] = lambda value: json.dumps(value, ensure_ascii=False)
    return env


def _event_variables() -> dict[str, str]:
    config = yaml.load(TRIPS_PATH.read_text(encoding="utf-8"), Loader=_Loader)
    for block in config["template"]:
        for step in block.get("action", []) or []:
            variables = step.get("variables") or {}
            if all(name in variables for name in EVENT_VARIABLES):
                return {name: variables[name] for name in EVENT_VARIABLES}
    raise AssertionError("trip coordinator event variables not found")


def _oversized_events(count: int = 150, description_chars: int = 4000) -> list[dict]:
    filler = "Seat 12A. Terminal 2, gate B7. Carry-on only. " * (description_chars // 46)
    events = []
    for index in range(count):
        day = 1 + index % 28
        events.append(
            {
                "summary": f"Event {index}",
                "description": filler + " Booking code: ABC123. stay at the lake. #vacation with a friend. "
                "Created from an email you received in Gmail.",
                "location": "Somewhere",
                "start": f"2027-01-{day:02d}T08:00:00-06:00",
                "end": f"2027-01-{day:02d}T10:00:00-06:00",
                "uid": f"uid-{index}",
                "rrule": None,
                "recurrence_id": None,
            }
        )
    return events


def _compact(events, **kwargs) -> str:
    template = _env().from_string(
        "{% from 'trip_events.jinja' import compact_events_json %}{{ compact_events_json(events, **kwargs) }}"
    )
    return template.render(events=events, kwargs=kwargs)


def _appointment(index: int) -> dict:
    return {
        "summary": f"Dentist {index}",
        "description": "Bring insurance card. " * 40,
        "location": "Clinic",
        "start": "2027-01-05T09:00:00-06:00",
        "end": "2027-01-05T10:00:00-06:00",
    }


def test_raw_fixture_exceeds_the_template_cap() -> None:
    raw = json.dumps(_oversized_events(), ensure_ascii=False)
    assert len(raw.encode("utf-8")) > TEMPLATE_OUTPUT_LIMIT


@pytest.mark.parametrize("name", EVENT_VARIABLES)
def test_coordinator_variables_stay_under_the_cap(name: str) -> None:
    window_name = {
        "curling_events": "curling_event_window",
        "personal_events": "personal_event_window",
        "work_trip_events": "work_trip_event_window",
    }[name]
    source = _event_variables()[name]
    rendered = _env().from_string(source).render(**{window_name: {"events": _oversized_events()}}).strip()

    assert len(rendered.encode("utf-8")) < TEMPLATE_OUTPUT_LIMIT
    rows = json.loads(rendered)
    assert len(rows) == 150
    assert rows[0]["start"] == "2027-01-01T08:00:00-06:00"
    assert set(rows[0]) == {"summary", "description", "location", "start", "end"}


def test_coordinator_no_longer_serializes_raw_responses() -> None:
    for name, source in _event_variables().items():
        assert "| to_json" not in source, name
        assert "compact_events_json(" in source, name


def test_trimmed_description_keeps_every_matching_keyword() -> None:
    [row] = json.loads(_compact(_oversized_events(count=1)))
    text = " ".join([row["summary"], row["description"], row["location"]]).lower()

    assert len(row["description"]) < 1000
    for keyword in KEYWORDS_AT_END:
        assert keyword in text, keyword
    # Keywords that never appeared must not be invented by the trim.
    for absent in ("hotel", "airbnb", "synced by flighty", "nocharge", "out of town"):
        assert absent not in text, absent


def test_short_events_pass_through_unchanged() -> None:
    events = [
        {
            "summary": "SEA → MSP • DL 1234",
            "description": "Booking code: XYZ",
            "location": "Airport",
            "start": "2027-02-01T08:00:00-06:00",
            "end": "2027-02-01T12:00:00-06:00",
        },
        {"summary": "Cabin", "start": {"date": "2027-03-01"}, "end": {"date": "2027-03-05"}},
    ]
    rows = json.loads(_compact(events))

    assert rows[0] == events[0]
    assert rows[1] == {
        "summary": "Cabin",
        "description": "",
        "location": "",
        "start": "2027-03-01",
        "end": "2027-03-05",
    }


@pytest.mark.parametrize("events", [None, "nope", {"events": []}, []])
def test_unexpected_responses_compact_to_an_empty_list(events) -> None:
    assert json.loads(_compact(events)) == []


def test_markers_in_long_summaries_and_locations_survive_the_trim() -> None:
    events = [
        {
            "summary": "MSP → SEA • DL 1234 " + "x" * 250 + " (friend's itinerary)",
            "description": "short",
            "location": "Lake " + "y" * 400 + " #vacation",
            "start": "2027-02-01T08:00:00-06:00",
            "end": "2027-02-01T12:00:00-06:00",
        }
    ]
    [row] = json.loads(_compact(events))
    text = " ".join([row["summary"], row["description"], row["location"]]).lower()

    assert len(row["summary"]) == 200
    assert len(row["location"]) == 300
    assert row["summary"].startswith("MSP → SEA • DL 1234")
    for keyword in ("friend", "#vacation", "vacation"):
        assert keyword in text, keyword


def test_ordinary_appointments_never_crowd_out_a_trip() -> None:
    outbound = {
        "summary": "MSP → LIS • TP 1234",
        "description": "Booking code: OUT123",
        "start": "2027-04-01T17:00:00-05:00",
        "end": "2027-04-02T08:00:00+01:00",
    }
    return_home = {
        "summary": "LIS → MSP • TP 4321",
        "description": "Booking code: RET123",
        "start": "2027-04-10T11:00:00+01:00",
        "end": "2027-04-10T16:00:00-05:00",
    }
    block = {"summary": "Lisbon", "start": "2027-04-01", "end": "2027-04-10"}
    events = [_appointment(index) for index in range(500)] + [outbound, block, return_home]

    rows = json.loads(_compact(events))

    assert [row["summary"] for row in rows] == ["MSP → LIS • TP 1234", "Lisbon", "LIS → MSP • TP 4321"]


def test_every_kind_of_trip_signal_is_kept() -> None:
    events = [
        {"summary": "Flight to Denver", "start": "2027-01-01T08:00:00-06:00", "end": "2027-01-01T10:00:00-06:00"},
        {"summary": "Flight: Boston to Chicago", "start": "2027-01-02T08:00:00-06:00", "end": "2027-01-02T10:00:00-06:00"},
        {"summary": "Trip planning", "start": "2027-01-03T08:00:00-06:00", "end": "2027-01-03T10:00:00-06:00"},
        {"summary": "Dinner", "location": "Hotel Ivy", "start": "2027-01-04T18:00:00-06:00", "end": "2027-01-04T20:00:00-06:00"},
        {"summary": "Bonspiel", "start": "2027-01-05", "end": "2027-01-08"},
        _appointment(1),
    ]

    rows = json.loads(_compact(events))

    assert [row["summary"] for row in rows] == [
        "Flight to Denver",
        "Flight: Boston to Chicago",
        "Trip planning",
        "Dinner",
        "Bonspiel",
    ]


def test_budget_keeps_the_soonest_events() -> None:
    events = [
        {"summary": f"Trip {index}", "start": f"2027-01-{1 + index:02d}", "end": f"2027-01-{2 + index:02d}"}
        for index in range(20)
    ]

    rows = json.loads(_compact(events, budget_bytes=600))

    assert 0 < len(rows) < 20
    assert [row["summary"] for row in rows] == [f"Trip {index}" for index in range(len(rows))]
    assert len(json.dumps(rows, ensure_ascii=False)) <= 600
