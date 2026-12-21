"""Smart Cat notifications: push only for a new kind of change, clear silently."""

from pathlib import Path

import jinja2
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "packages" / "smartcat.yaml"
DASHBOARD = ROOT / "lovelace" / "dashboards" / "cats.yaml"


def _config():
    return yaml.safe_load(PACKAGE.read_text())


def _automation(automation_id):
    return next(a for a in _config()["automation"] if a["id"] == automation_id)


def _render(template, **context):
    env = jinja2.Environment(undefined=jinja2.StrictUndefined)
    return env.from_string(template).render(**context).strip()


def _state(state, kinds=None, messages=None):
    return {
        "state": state,
        "attributes": {"kinds": kinds or [], "messages": messages or []},
    }


def _attention_branches():
    automation = _automation("smartcat_cat_needs_attention")
    choose = automation["action"][1]["choose"]
    clear, push = choose
    return automation, clear, push


@pytest.mark.parametrize(
    "previous,current,expected",
    [
        # A new problem appears.
        (_state("off"), _state("on", ["frequency_high"]), True),
        # A second, different kind joins an existing one.
        (_state("on", ["weight_loss"]), _state("on", ["weight_loss", "long_visit"]), True),
        # Kind replaced by another kind.
        (_state("on", ["frequency_high"]), _state("on", ["no_recent_visits"]), True),
        # Same kinds, numbers/messages drifted: no re-alert.
        (_state("on", ["weight_loss"], ["down 5%"]), _state("on", ["weight_loss"], ["down 6%"]), False),
        # Reordering is not new.
        (_state("on", ["a", "b"]), _state("on", ["b", "a"]), False),
        # One of two kinds resolved.
        (_state("on", ["a", "b"]), _state("on", ["a"]), False),
        # Back to normal.
        (_state("on", ["a"]), _state("off"), False),
    ],
)
def test_push_only_for_new_kinds(previous, current, expected):
    _, _, push = _attention_branches()
    template = push["conditions"][0]["value_template"]
    result = _render(template, trigger={"from_state": previous, "to_state": current})
    assert result == str(expected)


@pytest.mark.parametrize(
    "previous,current,expected",
    [
        (None, _state("on", ["frequency_high"]), False),
        (_state("unavailable"), _state("on", ["frequency_high"]), False),
        (_state("unknown"), _state("on", ["frequency_high"]), False),
        (_state("on", ["frequency_high"]), _state("unavailable"), False),
        (_state("off"), _state("on", ["frequency_high"]), True),
    ],
)
def test_startup_and_reload_do_not_replay(previous, current, expected):
    automation, _, _ = _attention_branches()
    template = automation["condition"][0]["value_template"]
    assert _render(template, trigger={"from_state": previous, "to_state": current}) == str(expected)


def test_recovery_clears_the_same_tag_silently():
    automation, clear, push = _attention_branches()
    assert automation["trigger"] == [
        {
            "trigger": "state",
            "entity_id": [
                "binary_sensor.splashy_needs_attention",
                "binary_sensor.orren_needs_attention",
            ],
            "attribute": "kinds",
        }
    ]
    recover = _render(
        clear["conditions"][0]["value_template"],
        trigger={"from_state": _state("on", ["a"]), "to_state": _state("off")},
    )
    assert recover == "True"
    (dismiss,) = clear["sequence"]
    assert dismiss["data"]["message"] == "clear_notification"
    (notify,) = push["sequence"]
    assert dismiss["data"]["data"]["tag"] == notify["data"]["data"]["tag"] == "{{ tag }}"

    variables = automation["action"][0]["variables"]
    object_id = _render(
        variables["object_id"],
        trigger={"entity_id": "binary_sensor.splashy_needs_attention"},
    )
    assert object_id == "splashy"
    assert _render(variables["tag"], object_id=object_id) == "smartcat_attention_splashy"
    (button, weight) = notify["data"]["data"]["actions"]
    trigger = {"from_state": {"entity_id": "binary_sensor.splashy_needs_attention"}}
    assert _render(button["uri"], trigger=trigger) == "/?more-info-entity-id=sensor.splashy_insight"
    assert _render(weight["uri"], trigger=trigger) == "/?more-info-entity-id=sensor.splashy_typical_weight"


def test_new_cat_push_and_silent_clear():
    automation = _automation("smartcat_new_cat_suspected")
    triggers = {t["id"]: t for t in automation["trigger"]}
    assert (triggers["suspected"]["from"], triggers["suspected"]["to"]) == ("off", "on")
    assert (triggers["resolved"]["from"], triggers["resolved"]["to"]) == ("on", "off")
    clear, push = automation["action"][0]["choose"]
    assert clear["conditions"] == [{"condition": "trigger", "id": "resolved"}]
    assert clear["sequence"][0]["data"] == {
        "message": "clear_notification",
        "data": {"tag": "smartcat_new_cat"},
    }
    assert push["conditions"] == [{"condition": "trigger", "id": "suspected"}]
    assert push["sequence"][0]["data"]["data"]["tag"] == "smartcat_new_cat"


def test_dashboard_is_registered_and_uses_smartcat_entities():
    configuration = (ROOT / "configuration.yaml").read_text()
    assert "filename: lovelace/dashboards/cats.yaml" in configuration
    dashboard = yaml.safe_load(DASHBOARD.read_text())
    text = DASHBOARD.read_text()
    assert dashboard["views"][0]["path"] == "cats"
    for entity in (
        "sensor.splashy_insight",
        "binary_sensor.splashy_needs_attention",
        "sensor.laundry_room_main_level_waste_drawer_full_forecast",
        "sensor.laundry_room_main_level_litter_refill_forecast",
        "sensor.basement_great_room_basement_waste_drawer_full_forecast",
        "binary_sensor.smart_cat_new_cat_suspected",
        "smartcat:splashy_visits",
        "sensor.orren_insight",
        "binary_sensor.orren_needs_attention",
        "sensor.orren_typical_weight",
        "smartcat:orren_visits",
        "smartcat:orren_weight",
    ):
        assert entity in text


def test_dashboard_avoids_whisker_pet_sensor_ids():
    # The core Whisker integration owns sensor.<pet>_weight and
    # sensor.<pet>_visits_today; Smart Cat's own sensors are named so they
    # never collide (and get a _2 suffix) with those.
    text = DASHBOARD.read_text() + PACKAGE.read_text()
    assert "sensor.splashy_weight\n" not in text
    assert "sensor.splashy_visits_today" not in text
    assert "sensor.orren_weight\n" not in text
    assert "sensor.orren_visits_today" not in text
    assert "sensor.splashy_typical_weight" in text
    assert "sensor.splashy_daily_visits" in text


def _time_of_visits_card():
    dashboard = yaml.safe_load(DASHBOARD.read_text())
    cards = [c for v in dashboard["views"] for sec in v.get("sections", []) for c in sec["cards"]]
    return next(c for c in cards if c.get("title") == "Time of visits (last 30 days)")


@pytest.mark.parametrize(
    "hist,expected",
    [
        (None, ["No visits recorded yet."]),
        ([0] * 24, ["No visits recorded yet."]),
        (
            [0, 0, 0, 0, 0, 3, 2, 1, 0, 1, 3, 0, 2, 1, 0, 0, 2, 0, 1, 0, 1, 2, 0, 0],
            ["12–3a  · 0", "9a–12p " + "█" * 14 + " 4", "3–6p   " + "█" * 7 + " 2"],
        ),
    ],
)
def test_time_of_visits_is_a_native_text_histogram(hist, expected):
    # Native cards only on this dashboard: apexcharts-card overflowed the
    # section on phones (#1254).
    card = _time_of_visits_card()
    assert card["type"] == "markdown"
    env = jinja2.Environment()
    rendered = env.from_string(card["content"]).render(state_attr=lambda *_: hist)
    for line in expected:
        assert line in rendered
    assert "apexcharts" not in yaml.safe_load(DASHBOARD.read_text()).__repr__()


def test_visits_per_day_is_a_daily_statistics_graph():
    dashboard = yaml.safe_load(DASHBOARD.read_text())
    cards = [c for v in dashboard["views"] for sec in v.get("sections", []) for c in sec["cards"]]
    daily = next(c for c in cards if c.get("title") == "Visits per day (14 days)")
    assert daily["type"] == "statistics-graph"
    assert (daily["period"], daily["days_to_show"], daily["stat_types"]) == ("day", 14, ["change"])
    assert daily["entities"] == ["smartcat:splashy_visits", "smartcat:orren_visits"]


def test_new_cat_push_reads_the_trigger_snapshot():
    """#1261: the attributes exist only while the sensor is on, so read them
    from the trigger instead of state_attr() (a Spook false positive)."""
    text = (Path(__file__).resolve().parents[1] / "packages" / "smartcat.yaml").read_text(encoding="utf-8")
    assert "state_attr('binary_sensor.smart_cat_new_cat_suspected'" not in text
    for attr in ("weigh_ins", "days", "median_lbs"):
        assert f"trigger.to_state.attributes.{attr}" in text
