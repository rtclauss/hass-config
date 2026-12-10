from __future__ import annotations

import os

import re
from pathlib import Path


MEDIA_PLAYER_PATH = Path(__file__).resolve().parents[1] / "packages" / "media_player.yaml"
DASHBOARD_PATH = Path(os.environ.get("HA_DASHBOARD_PATH", Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "dashboard.example.json"))
PERSONALIZED_SPOTIFY_PLAYLIST_MARKERS = (
    "37i9dQZF1E",
    "37i9dQZF1CA",  # Summer Rewind family (Codex P2 follow-up on #679)
    "37i9dQZEVXc",  # Discover Weekly family
    "37i9dQZEVXb",  # Release Radar family (Codex P2 follow-up on #679)
)


def _script_block(script_id: str) -> str:
    lines = MEDIA_PLAYER_PATH.read_text(encoding="utf-8").splitlines()
    start = None
    needle = f"  {script_id}:"

    for index, line in enumerate(lines):
        if line == needle:
            start = index
            break

    if start is None:
        raise AssertionError(f"Could not find script id {script_id!r}")

    end = len(lines)
    next_script = re.compile(r"^  [A-Za-z0-9_]+:$")
    for index in range(start + 1, len(lines)):
        if next_script.match(lines[index]):
            end = index
            break

    return "\n".join(lines[start:end])


def _automation_block(automation_id: str) -> str:
    lines = MEDIA_PLAYER_PATH.read_text(encoding="utf-8").splitlines()
    start = None
    needle = f"  - id: {automation_id}"

    for index, line in enumerate(lines):
        if line == needle:
            start = index
            break

    if start is None:
        raise AssertionError(f"Could not find automation id {automation_id!r}")

    end = len(lines)
    next_automation = re.compile(r"^  - id: ")
    for index in range(start + 1, len(lines)):
        if next_automation.match(lines[index]):
            end = index
            break

    return "\n".join(lines[start:end])


def _active_playlist_items(script_id: str) -> list[str]:
    block = _script_block(script_id)
    match = re.search(r"\{%- set plists = \[(?P<items>.*?)\]\s*-%\}", block, re.DOTALL)
    if match is None:
        raise AssertionError(f"Could not find active plists block for {script_id!r}")
    return re.findall(r'"([^"\n]+)"', match.group("items"))


def test_music_assistant_item_helper_normalizes_spotify_uris() -> None:
    block = _script_block("music_assistant_play_item")

    assert "Music Assistant URI, open.spotify.com URL, or plain item name" in block
    assert "raw_media_type" in block
    assert "music_assistant.play_media" in block
    # Must NOT pin a Spotify provider-instance id: it changes on every MA
    # re-onboard and goes stale (see docs/music_assistant.md). Use bare spotify: URIs.
    assert "spotify--" not in block
    # Still normalizes spotify:user:<u>:playlist:<id> -> bare spotify:playlist:<id>
    assert "raw_item.startswith('spotify:user:')" in block
    assert "raw_item.startswith('https://open.spotify.com/')" not in block


def test_music_assistant_search_helpers_populate_dashboard_results() -> None:
    block = _script_block("music_assistant_search_music")

    for token in (
        "input_text.music_assistant_search_query",
        "input_select.music_assistant_provider_filter",
        "input_select.music_assistant_search_media_type",
        "input_select.music_assistant_search_results",
        "config_entry_id('media_player.ma_bedroom')",
        "music_assistant.search",
        "Direct URI ||",
        "provider_tokens",
        "All providers",
        "No results found",
    ):
        assert token in block


def test_music_assistant_selected_result_can_be_added_to_playlist_targets() -> None:
    block = _script_block("music_assistant_add_selected_search_result_to_playlist")

    for token in (
        "input_select.music_assistant_search_results",
        "input_select.music_assistant_playlist_target",
        "selected_option.split(' || ', 1)[1]",
        "target_option.split(' || ', 1)[1]",
        "shell_command.music_assistant_append_playlist_item",
        "script.reload",
    ):
        assert token in block


def test_music_assistant_selected_result_can_be_queued_or_played() -> None:
    block = _script_block("music_assistant_play_selected_search_result")

    for token in (
        "input_select.music_assistant_search_results",
        "selected_option.split(' || ', 1)[1]",
        "script.music_assistant_play_item",
        "media_player.ma_bedroom",
    ):
        assert token in block

    assert "enqueue: \"{{ enqueue | default('add') }}\"" in block


def test_spotify_wrapper_delegates_to_generic_music_assistant_helper() -> None:
    block = _script_block("music_assistant_play_spotify_uri")

    assert "action: script.music_assistant_play_item" in block
    assert "normalized_uri" in block
    assert "open.spotify.com" in block
    assert 'media_item: "{{ normalized_uri }}"' in block


def test_bedroom_playlist_helper_logs_and_plays_selected_playlist() -> None:
    block = _script_block("music_assistant_play_bedroom_playlist_choice")

    for token in (
        "playlist:",
        "playlist_name:",
        "Cube Playlist is",
        "media_player.ma_bedroom",
        "script.music_assistant_play_spotify_uri",
        'spotify_uri: "{{ playlist }}"',
    ):
        assert token in block


def test_random_lofi_helper_centralizes_sleep_safe_playlist_pool() -> None:
    block = _script_block("music_assistant_play_random_lofi_playlist")

    for token in (
        "media_player.ma_bedroom",
        "range(0, (plists | length))",
        "action: script.music_assistant_play_spotify_uri",
        'entity_id: "{{ playback_entity }}"',
        'spotify_uri: "{{ playlist }}"',
    ):
        assert token in block
    pool = re.search(r"set plists = \[(.*?)\]", block, re.DOTALL)
    assert pool is not None
    assert len(re.findall(r"spotify:playlist:[A-Za-z0-9]+", pool.group(1))) == 4


def test_house_party_helper_is_stubbed_after_sync_group_migration() -> None:
    block = _script_block("music_assistant_prepare_house_party_group")
    common_block = _script_block("music_assistant_sync_group_migration_stub")

    assert "script.music_assistant_sync_group_migration_stub" in block
    assert "caller_entity_id: script.music_assistant_prepare_house_party_group" in block
    assert "Sync Group Migration" in common_block
    assert "targeting sync groups directly now" in common_block
    assert "action: media_player.join" not in block


def test_bedroom_group_helper_is_restartable_migration_stub() -> None:
    block = _script_block("music_assistant_prepare_bedroom_group")
    common_block = _script_block("music_assistant_sync_group_migration_stub")

    assert 'mode: restart' in block
    assert "script.music_assistant_sync_group_migration_stub" in block
    assert "caller_entity_id: script.music_assistant_prepare_bedroom_group" in block
    assert "Sync Group Migration" in common_block
    assert "targeting sync groups directly now" in common_block
    assert "action: media_player.unjoin" not in block


def test_arrival_group_helper_is_stubbed_after_sync_group_migration() -> None:
    block = _script_block("music_assistant_prepare_arrival_group")
    common_block = _script_block("music_assistant_sync_group_migration_stub")

    assert "script.music_assistant_sync_group_migration_stub" in block
    assert "caller_entity_id: script.music_assistant_prepare_arrival_group" in block
    assert "Sync Group Migration" in common_block
    assert "targeting sync groups directly now" in common_block
    assert "action: media_player.unjoin" not in block


def test_arrival_music_targets_guest_aware_sync_group_without_regroup_retry() -> None:
    arrival_block = _script_block("spotify_arrival")

    assert "media_player.ma_group_guest" in arrival_block
    assert "media_player.ma_group_everywhere" in arrival_block
    assert "input_boolean.guest_mode" in arrival_block
    assert 'action: script.music_assistant_play_spotify_uri' in arrival_block
    assert 'action: script.music_assistant_prepare_arrival_group' not in arrival_block
    assert 'entity_id: script.music_assistant_try_join_arrival_group_after_play' not in arrival_block


def test_arrival_music_sets_volume_on_selected_music_assistant_group_members() -> None:
    arrival_block = _script_block("spotify_arrival")

    assert "arrival_volume_entities" in arrival_block
    assert "'media_player.ma_group_guest' if is_state('input_boolean.guest_mode', 'on')" in arrival_block
    assert "if is_state('input_boolean.guest_mode', 'on')" in arrival_block
    assert "entity_id: \"{{ arrival_volume_entities }}\"" in arrival_block

    guest_volume_start = arrival_block.index("arrival_volume_entities")
    everywhere_volume_start = arrival_block.index("else [", guest_volume_start)

    guest_volume_block = arrival_block[guest_volume_start:everywhere_volume_start]
    everywhere_volume_block = arrival_block[everywhere_volume_start:arrival_block.index("sequence:")]

    for entity_id in (
        "media_player.ma_bedroom",
        "media_player.ma_bathroom",
    ):
        assert entity_id in guest_volume_block
        assert entity_id in everywhere_volume_block

    for guest_private_entity_id in (
        "media_player.ma_den",
        "media_player.ma_office",
        "media_player.ma_tiki_room",
    ):
        assert guest_private_entity_id not in guest_volume_block
        assert guest_private_entity_id in everywhere_volume_block

    for entity_id in (
        "media_player.ma_bedroom",
        "media_player.ma_bathroom",
        "media_player.ma_den",
        "media_player.ma_office",
        "media_player.ma_tiki_room",
    ):
        assert entity_id in arrival_block

    for stale_entity_id in (
        "media_player.bedroom_sonos",
        "media_player.den_sonos",
        "media_player.office_sonos",
        "media_player.tiki_room_3",
    ):
        assert (
            re.search(rf"^\s*-\s+{re.escape(stale_entity_id)}\s*$", arrival_block, re.MULTILINE)
            is None
        )


def test_bedtime_targets_owner_suite_sync_group_before_playing() -> None:
    block = _script_block("spotify_bedtime")

    assert "bedtime_playback_entity" in block
    assert "media_player.ma_group_guest" in block
    assert "bedtime_playback_entity: media_player.ma_group_guest" in block
    assert "media_player.ma_group_everywhere" not in block
    assert 'action: script.music_assistant_prepare_bedroom_group' not in block
    assert 'action: script.music_assistant_play_item' in block
    assert block.index("media_player.ma_group_guest") < block.index(
        'action: script.music_assistant_play_item'
    )


def test_bedtime_join_retry_helper_is_stubbed_after_sync_group_migration() -> None:
    helper_block = _script_block("music_assistant_try_join_bedroom_group_after_play")
    common_block = _script_block("music_assistant_sync_group_migration_stub")
    bedtime_block = _script_block("spotify_bedtime")

    assert 'mode: restart' in helper_block
    assert "script.music_assistant_sync_group_migration_stub" in helper_block
    assert "caller_entity_id: script.music_assistant_try_join_bedroom_group_after_play" in helper_block
    assert "Sync Group Migration" in common_block
    assert "targeting sync groups directly now" in common_block
    assert 'entity_id: script.music_assistant_try_join_bedroom_group_after_play' not in bedtime_block


def test_radio_wakeup_prepares_exact_guest_aware_wake_group() -> None:
    block = _script_block("music_assistant_radio_wake_up")

    assert 'playback_entity_id:' in block
    assert 'regroup_after_play:' in block
    assert 'playback_player: media_player.ma_bedroom' in block
    assert 'input_boolean.guest_mode' in block
    assert 'prepare_group_before_play:' not in block
    assert 'should_prepare_group_before_play' not in block
    assert 'should_regroup_after_play' not in block
    assert 'action: media_player.unjoin' not in block
    assert 'action: script.music_assistant_prepare_bedroom_group' not in block
    assert 'action: media_player.join' not in block
    assert 'action: script.music_assistant_prime_wake_group' in block
    assert 'starting_volume: 0.01' in block
    # Playback is routed through the source helper after preparing the exact group.
    assert 'target_entity: "{{ playback_player }}"' in block
    assert 'entity_id: script.music_assistant_try_join_bedroom_group_after_play' not in block
    assert 'media_player.ma_tiki_room' not in block


def test_radio_wakeup_ramps_policy_wake_group_members_not_whole_house_group() -> None:
    block = _script_block("music_assistant_radio_wake_up")

    # Volume operations target exact MA Sonos members, not the mutable
    # whole-house MA sync group whose membership can include unrelated rooms.
    assert len(re.findall(r"^\s+- media_player\.bedroom_sonos$", block, re.MULTILINE)) == 0
    assert len(re.findall(r"^\s+- media_player\.bathroom_sonos$", block, re.MULTILINE)) == 0
    for entity_id in (
        "media_player.ma_bedroom",
        "media_player.ma_bathroom",
        "media_player.ma_office",
        "media_player.ma_den",
    ):
        assert entity_id in block
    assert "media_player.ma_group_everywhere" not in block
    assert "media_player.ma_group_guest" not in block
    assert "media_player.ma_tiki_room" not in block
    assert block.count('target_entity: "{{ playback_player }}"') >= 1
    assert 'group_members: "{{ group_members }}"' in block
    assert "starting_volume: 0.01" in block
    # Perceptually-paced ramp: commands an ABSOLUTE, index-driven curve
    # (step × outer iteration, capped at each member's peak) rather than a
    # readback-derived (live + step) target. MA proportional scaling "rounds
    # to 0 below ~8%" (docs/music_assistant.md), so a readback-derived target
    # gets trapped in the sub-8% dead zone and stalls (the 2026-08-12 MPR
    # alarm topped out at ~6%); an absolute curve climbs through it.
    assert "effective_step_volume" in block
    assert "effective_interval_seconds" in block
    assert "default(0.01)" in block  # step default
    assert "default(15)" in block  # interval default
    assert "default(0.25)" in block  # non-office, non-bedroom peak default
    assert "default(0.30)" in block  # bedroom peak default (louder, to wake the sleeper)
    assert "default(0.07)" in block  # office peak default
    # Each member still gets its own peak via a per-member dict lookup, so the
    # bedroom and office reach distinct ceilings. The commanded value is the
    # absolute curve, NOT live volume + a step.
    assert "for_each: \"{{ group_members }}\"" in block
    assert "member_peak = {'media_player.ma_office': effective_office_peak_volume, 'media_player.ma_bedroom': effective_bedroom_peak_volume}.get(repeat.item, effective_peak_volume)" in block
    assert "[effective_step_volume * ramp_index, member_peak] | min" in block
    # The outer iteration count is captured before the per-member for_each,
    # whose own repeat.index would otherwise shadow it.
    assert 'ramp_index: "{{ repeat.index }}"' in block
    # No readback-derived stepping — that is exactly the pattern that stalled.
    assert "state_attr(repeat.item, 'volume_level') | float(member_peak)) + effective_step_volume" not in block


def test_radio_wakeup_ramp_is_bounded_when_a_member_is_unavailable_or_excluded() -> None:
    block = _script_block("music_assistant_radio_wake_up")

    # Completion is index-driven, not readback-driven: the loop runs until the
    # curve reaches the loudest member's peak (steps_to_peak), so a member
    # reporting a stale/pinned volume_level can neither stall the loop nor keep
    # it open. An unavailable player is simply skipped by continue_on_error.
    assert (
        "steps_to_peak = (max_member_peak / effective_step_volume) | round(0, 'ceil')"
        in block
    )
    assert "repeat.index <= steps_to_peak" in block
    # The while no longer reads back per-member volume to decide completion —
    # that readback dependency is exactly what let the ramp stall at ~6%.
    assert "float(member_peak)) < member_peak" not in block
    assert "for member in group_members" not in block
    # Guest mode excludes the office from group_members entirely; since the
    # for_each iterates group_members directly, an absent office is simply
    # never stepped — no special-casing needed.
    assert "for_each: \"{{ group_members }}\"" in block
    # Hard iteration cap remains as a belt-and-suspenders backstop.
    assert "effective_max_ramp_iterations" in block
    assert "repeat.index <= effective_max_ramp_iterations" in block


def test_radio_wakeup_ramp_commands_absolute_index_curve_not_readback() -> None:
    block = _script_block("music_assistant_radio_wake_up")

    # Regression guard for the 2026-08-12 MPR alarm that topped out at ~6%:
    # MA/Sonos "proportional scaling rounds to 0 below ~8%", so a target of
    # min(live_volume + step, peak) stalls in the sub-8% dead zone (the
    # readback never rises, so the target never advances). The ramp must
    # instead command an absolute index-driven curve capped at each member's
    # peak, which keeps climbing regardless of a pinned readback.
    assert "[effective_step_volume * ramp_index, member_peak] | min" in block
    assert (
        "state_attr(repeat.item, 'volume_level') | float(member_peak)) + effective_step_volume"
        not in block
    )
    # Completion is index-driven, so a stale readback can't stall or extend it.
    assert (
        "steps_to_peak = (max_member_peak / effective_step_volume) | round(0, 'ceil')"
        in block
    )
    assert "repeat.index <= steps_to_peak" in block


def test_radio_wakeup_office_peak_is_clamped_to_spec_ceiling() -> None:
    block = _script_block("music_assistant_radio_wake_up")

    # office_wakeup_peak_volume_percent (7%) is the alarm spec's policy
    # ceiling for the office ("the office is capped at
    # config.office_wakeup_peak_volume_percent"), not just a default a
    # caller can override upward. A caller may still ask for something
    # quieter than 7%, never louder (Codex review, PR #934).
    assert (
        "effective_office_peak_volume: >-\n"
        "        {{ [(ramp_office_peak_volume_level | default(0.07) | float(0.07)), 0.07] | min }}"
        in block
    )


def test_radio_wakeup_step_volume_is_clamped_above_zero() -> None:
    block = _script_block("music_assistant_radio_wake_up")

    # Jinja's default() filter only substitutes for an *undefined* input,
    # not an explicitly-passed 0 or negative ramp_step_volume — and
    # effective_max_ramp_iterations divides by effective_step_volume, so an
    # unclamped 0 would raise (aborting the whole wake-up before any audio
    # plays) and a negative value would silently skip the ramp. Non-positive
    # values snap back to the documented 0.01 default rather than a tiny
    # epsilon floor — an epsilon would avoid the crash but take ~60 minutes
    # to reach peak, well past the 12-minute stuck-script watchdog (Codex
    # review, PR #934).
    assert "raw_step_volume = ramp_step_volume | default(0.01) | float(0.01)" in block
    assert "raw_step_volume if raw_step_volume > 0 else 0.01" in block
    assert "], 0.001] | max" not in block


def test_radio_wakeup_step_volume_floors_to_a_watchdog_safe_minimum() -> None:
    block = _script_block("music_assistant_radio_wake_up")

    # A positive-but-tiny explicit ramp_step_volume (e.g. 0.001) passes the
    # "> 0" check above but would still take far longer than the 12-minute
    # recover_stuck_morning_audio_scripts watchdog to reach peak. The
    # minimum step is derived from the *configured* peak/interval (not a
    # fixed constant) so it stays correct if a caller changes those too,
    # targeting completion inside a 10-minute budget (Codex review, PR #934).
    assert "watchdog_timeout_seconds = 720" in block
    assert "watchdog_safety_margin_seconds = 120" in block
    assert (
        "max_ramp_distance = [effective_peak_volume, effective_bedroom_peak_volume, effective_office_peak_volume] | max"
        in block
    )
    assert (
        "min_step_volume_for_watchdog = (max_ramp_distance * effective_interval_seconds)"
        " / (watchdog_timeout_seconds - watchdog_safety_margin_seconds)"
        in block
    )
    assert "[positive_step_volume, min_step_volume_for_watchdog] | max" in block
    # effective_step_volume must be defined after the peak/office-peak/
    # interval variables it now depends on (HA's variables action renders
    # sequentially — a variable can only reference earlier siblings).
    definition_order = block.split("variables:", 1)[1].split("sequence:", 1)[0]
    assert definition_order.index("effective_interval_seconds:") < definition_order.index(
        "effective_step_volume:"
    )
    assert definition_order.index("effective_peak_volume:") < definition_order.index(
        "effective_step_volume:"
    )
    assert definition_order.index(
        "effective_bedroom_peak_volume:"
    ) < definition_order.index("effective_step_volume:")
    assert definition_order.index(
        "effective_office_peak_volume:"
    ) < definition_order.index("effective_step_volume:")


def test_radio_wakeup_verifies_retries_and_falls_back_before_ramp() -> None:
    block = _script_block("music_assistant_radio_wake_up")

    # Verification + recovery must precede the volume ramp so a silent group is
    # never reported as a successful wake-up (issue #772).
    for token in (
        "pre_playback_fingerprint",
        "effective_fallback_uri",
        "fallback_media_type",
        "effective_retry_backoff",
        "persistent_notification.create",
        "wakeup_radio_failed",
        "logbook.log",
        "error: true",
        "skipped volume ramp",
    ):
        assert token in block, token

    # Primary, retry, and fallback all play via the source helper (which itself
    # picks media_player.play_media for raw URLs vs music_assistant.play_media
    # for MA URIs — see test_play_wakeup_source_branches_url_vs_ma_uri).
    assert block.count("action: script.music_assistant_play_wakeup_source") == 3

    # Confirmation uses wait_template (re-evaluates live state and handles the
    # already-playing case), not wait_for_trigger (which only fires on a
    # transition and misses a group that never left "playing").
    assert "wait_for_trigger" not in block
    assert block.count("wait_template") == 3

    # Scope-safe: the decision is read from wait.completed at the top sequence
    # level, never from a variable reassigned inside a nested then-block.
    assert "not wait.completed" in block
    assert "wakeup_playback_confirmed" not in block

    # Everything — including the hard error stop — happens before the ramp.
    assert block.index("wait_template") < block.index("- repeat:")
    assert block.index("error: true") < block.index("- repeat:")


def test_play_wakeup_source_branches_url_vs_ma_uri() -> None:
    block = _script_block("music_assistant_play_wakeup_source")

    # Raw http(s) stream URL -> generic media_player stream (reliable on Sonos).
    assert "startswith('http')" in block
    assert "action: media_player.play_media" in block
    assert "media_content_type: music" in block
    # Music Assistant URI (spotify:/library:/tunein--) -> MA provider.
    assert "action: music_assistant.play_media" in block
    assert "enqueue: replace" in block


def test_prime_wake_group_sets_exact_member_volume_and_joins_to_bedroom() -> None:
    block = _script_block("music_assistant_prime_wake_group")

    assert 'action: media_player.volume_set' in block
    assert 'entity_id: "{{ group_members }}"' in block
    assert 'volume_level: "{{ starting_volume | float(0.01) }}"' in block
    assert 'action: media_player.join' in block
    assert 'entity_id: media_player.ma_bedroom' in block
    assert "group_members | reject('eq', 'media_player.ma_bedroom') | list" in block
    assert 'media_player.ma_tiki_room' not in block
    # Strays left in the live bedroom sync group from a prior grouping (e.g.
    # Tiki Room after whole-home audio) are unjoined before priming, so the
    # wake-up group is exactly group_members — media_player.join only adds
    # followers, it never removes extras.
    assert 'action: media_player.unjoin' in block
    assert "state_attr('media_player.ma_bedroom', 'group_members')" in block
    assert "reject('in', group_members) | list" in block
    assert 'entity_id: "{{ stray_members }}"' in block


def test_spotify_wakeup_prepares_exact_guest_aware_wake_group() -> None:
    block = _script_block("spotify_wake_up")

    assert 'playback_entity_id:' in block
    assert 'regroup_after_play:' in block
    assert 'playback_player: media_player.ma_bedroom' in block
    assert 'input_boolean.guest_mode' in block
    assert 'prepare_group_before_play:' not in block
    assert 'should_prepare_group_before_play' not in block
    assert 'should_regroup_after_play' not in block
    assert 'action: media_player.unjoin' not in block
    assert 'action: script.music_assistant_prepare_bedroom_group' not in block
    assert 'action: media_player.join' not in block
    assert 'action: script.music_assistant_prime_wake_group' in block
    assert 'starting_volume: 0.05' in block
    assert 'entity_id: "{{ playback_player }}"' in block
    assert 'entity_id: script.music_assistant_try_join_bedroom_group_after_play' not in block
    assert 'media_player.ma_tiki_room' not in block


def test_bathroom_wakeup_automation_uses_policy_wake_group_members() -> None:
    block = _automation_block("play_music_in_bathroom_when_up")

    assert 'action: script.spotify_wake_up' in block
    assert block.count('playback_entity_id: media_player.ma_group_everywhere') == 2
    assert block.count('playback_entity_id: media_player.ma_bedroom') == 0
    assert block.count('playback_entity_id: media_player.ma_bathroom') == 0
    for entity_id in (
        "media_player.ma_bedroom",
        "media_player.ma_bathroom",
        "media_player.ma_office",
        "media_player.ma_den",
    ):
        assert entity_id in block
    assert "media_player.ma_tiki_room" not in block
    assert 'regroup_after_play: true' not in block
    assert 'number.guest_room_fan_switch_ledintensitywhenoff' not in block
    assert 'media_player.media_stop' not in block
    assert block.count("0.25] | min") == 2
    assert 'until: "{{ repeat.index == 20 }}"' in block
    assert 'until: "{{ repeat.index == 25 }}"' in block
    assert "0.30" not in block


def test_stuck_morning_audio_scripts_are_recovered() -> None:
    block = _automation_block("recover_stuck_morning_audio_scripts")

    assert 'entity_id: script.music_assistant_prepare_bedroom_group' in block
    assert 'entity_id:\n          - script.spotify_wake_up\n          - script.music_assistant_radio_wake_up' in block
    assert 'minutes: 1' in block
    assert 'minutes: 12' in block
    assert 'action: script.turn_off' in block
    assert 'script.music_assistant_prepare_bedroom_group' in block
    assert 'script.music_assistant_radio_wake_up' in block
    assert 'script.spotify_wake_up' in block
    assert 'entity_id: input_boolean.morning_routine' in block


def test_bedtime_playlist_includes_five_explicit_somafm_station_urls() -> None:
    block = _script_block("spotify_bedtime")
    station_urls = re.findall(r'"(https://ice1\.somafm\.com/[^"]+)"', block)
    assert len(station_urls) == len(set(station_urls)) == 5

    assert "range(0, (plists | length))" in block
    assert "action: script.music_assistant_play_item" in block
    assert 'media_item: "{{ playlist }}"' in block
    assert 'media_type: "{{ bedtime_media_type }}"' in block
    assert "'somafm.com' in playlist" in block


def test_active_music_assistant_playlist_pools_exclude_personalized_spotify_ids() -> None:
    # bedroom_playlist_0 and _5 are delegating aliases (0 -> this LoFi helper,
    # 5 -> 0), so the pool they share is guarded once at its real home here
    # rather than inline in either script.
    for script_id in (
        "music_assistant_play_random_lofi_playlist",
        "bedroom_playlist_1",
        "bedroom_playlist_2",
        "bedroom_playlist_3",
        "bedroom_playlist_4",
        "spotify_arrival",
        "spotify_bedtime",
        "spotify_wake_up",
    ):
        active_items = _active_playlist_items(script_id)
        blocked_items = [
            item
            for item in active_items
            if any(marker in item for marker in PERSONALIZED_SPOTIFY_PLAYLIST_MARKERS)
        ]
        assert blocked_items == [], f"{script_id} has unresolvable Spotify items: {blocked_items}"


def test_bedtime_verifies_primary_playback_and_falls_back_through_non_spotify_sources() -> None:
    block = _script_block("spotify_bedtime")

    for token in (
        "Play bedtime music on sync group",
        "bedtime_pre_playback_fingerprint",
        "Confirm primary bedtime playback changed the group media",
        "Confirm LoFi fallback changed the group media",
        "Apple Music bedtime fallback is",
        "Confirm Apple Music fallback changed the group media",
        "Local bedtime fallback is",
        "Confirm local library fallback changed the group media",
        "Bedtime audio failed",
        "state_attr(bedtime_playback_entity, 'media_content_id')",
        "state_attr(bedtime_playback_entity, 'media_title')",
        "!= bedtime_pre_playback_fingerprint",
        "seconds: 15",
        'value_template: "{{ not wait.completed }}"',
        "primary bedtime playback failed to start; playing LoFi fallback",
        "action: script.music_assistant_play_random_lofi_playlist",
        'entity_id: "{{ bedtime_playback_entity }}"',
        "playlist_name: Bedtime LoFi fallback",
        "log_name: Spotify Bedtime fallback is",
    ):
        assert token in block
    assert re.search(r'bedtime_apple_music_fallback_uri: "apple_music://track/\d+"', block)
    assert re.search(r'bedtime_local_library_fallback_uri: "library://radio/\d+"', block)

    assert block.index("Play bedtime music on sync group") < block.index(
        "action: script.music_assistant_play_random_lofi_playlist"
    )
    assert block.index("action: script.music_assistant_play_random_lofi_playlist") < block.index(
        "entity_id: binary_sensor.owner_suite_bathroom_room_occupancy"
    )
    assert block.index("Confirm LoFi fallback changed the group media") < block.index(
        "Apple Music bedtime fallback is"
    )
    assert block.index("Confirm Apple Music fallback changed the group media") < block.index(
        "Local bedtime fallback is"
    )
    assert block.index("Confirm local library fallback changed the group media") < block.index(
        "entity_id: binary_sensor.owner_suite_bathroom_room_occupancy"
    )
    assert block.index("action: script.music_assistant_play_random_lofi_playlist") < block.index(
        "entity_id: script.spotify_bedtime_volume"
    )
    assert 'wait_template: "{{ is_state(bedtime_playback_entity, \'playing\') }}"' not in block


def test_music_assistant_dashboard_exposes_player_card() -> None:
    # The dashboard uses a dedicated Music Assistant tab with mass-player-card
    # instead of the old inline search panel.
    dashboard = DASHBOARD_PATH.read_text(encoding="utf-8")

    for token in (
        "Music Assistant",
        '"path": "music-assistant"',
        "custom:mass-player-card",
        "media_player.ma_bedroom",
    ):
        assert token in dashboard


def test_music_assistant_search_helpers_are_restart_safe() -> None:
    package = MEDIA_PLAYER_PATH.read_text(encoding="utf-8")

    for token in (
        'music_assistant_search_query:',
        'initial: ""',
        'music_assistant_provider_filter:',
        '- All providers',
        'initial: All providers',
        'music_assistant_playlist_target:',
        'Bedtime || spotify_bedtime',
        'shell_command:',
        'music_assistant_append_playlist_item:',
    ):
        assert token in package


def test_bedroom_playlist_scripts_use_sequence_level_random_selection() -> None:
    # Playlist selection must be a sequence-level `variables:` action so that
    # `random` is evaluated fresh on every run rather than being cached when
    # the script definition is loaded.
    for script_id in (
        "bedroom_playlist_1",
        "bedroom_playlist_2",
        "bedroom_playlist_3",
        "bedroom_playlist_4",
    ):
        block = _script_block(script_id)
        # Script-level `variables:` must not contain playlist
        lines = block.splitlines()
        in_script_vars = False
        for line in lines:
            if line == "    variables:":
                in_script_vars = True
            elif in_script_vars and line.startswith("    ") and not line.startswith("      "):
                in_script_vars = False
            if in_script_vars and "playlist:" in line:
                raise AssertionError(
                    f"{script_id}: playlist found in script-level variables (must be sequence-level)"
                )
        # Sequence must begin with a variables action containing playlist
        assert "      - variables:" in block, f"{script_id}: missing sequence-level variables action"
        assert "          playlist: >-" in block, f"{script_id}: missing sequence-level playlist"
        assert (
            "action: script.music_assistant_play_bedroom_playlist_choice" in block
        ), f"{script_id}: missing shared bedroom playlist playback helper"
        assert "action: logbook.log" not in block, f"{script_id}: should delegate logging"
        assert (
            "action: script.music_assistant_play_spotify_uri" not in block
        ), f"{script_id}: should delegate Music Assistant playback"


def test_lofi_bedroom_playlist_scripts_delegate_to_shared_pool() -> None:
    primary_block = _script_block("bedroom_playlist_0")
    legacy_block = _script_block("bedroom_playlist_5")

    assert 'alias: "Play LoFi"' in primary_block
    assert "action: script.music_assistant_play_random_lofi_playlist" in primary_block
    assert "entity_id: media_player.ma_bedroom" in primary_block
    assert "playlist_name: Lowfi" in primary_block
    assert "log_name: Cube Playlist is" in primary_block
    assert "playlist: >-" not in primary_block

    assert 'alias: "Play LoFi Legacy Delegate"' in legacy_block
    assert "action: script.bedroom_playlist_0" in legacy_block
    assert "playlist: >-" not in legacy_block


def test_bedtime_volume_rampdown_is_data_driven_without_repeating_delay_actions() -> None:
    block = _script_block("spotify_bedtime_volume")

    for token in (
        "bedtime_rampdown_targets:",
        "entity_id: media_player.ma_bedroom",
        "entity_id: media_player.ma_bathroom",
        "floor_volume: 0.06",
        "floor_volume: 0.01",
        # Perceptual step/interval: ~0.5 dB per update (half the ~1 dB JND),
        # 12s apart (3x the ~4s echoic-memory window).
        "bedtime_rampdown_step_volume: 0.01",
        "bedtime_rampdown_interval_seconds: 12",
        "repeat:",
        "while:",
        'for_each: "{{ bedtime_rampdown_targets }}"',
        'entity_id: "{{ repeat.item.entity_id }}"',
        # Steps DOWN one step from each target's OWN live volume every
        # iteration: max(live - step, floor). Unlike the wake-up ramp this is
        # NOT an absolute index curve — a live-relative step is the only
        # pause-safe option, since guest mode skips office/den mid-rampdown and
        # HA templates can't carry a per-target active-iteration counter across
        # outer iterations (Codex review, PR #957).
        "bedtime_rampdown_step_volume, repeat.item.floor_volume] | max",
    ):
        assert token in block
    # No absolute index curve here — that shape can't be made pause-aware for
    # a rampdown whose targets are live-skipped in guest mode.
    assert "rampdown_index" not in block
    assert "bedtime_rampdown_start_volumes" not in block

    # Bedroom keeps a distinct, higher floor than the other three rooms.
    assert block.count("floor_volume: 0.06") == 1
    assert block.count("floor_volume: 0.01") == 1
    assert block.count("- delay:") == 1
    assert 'seconds: "{{ bedtime_rampdown_interval_seconds }}"' in block
    # Single data-driven volume_set that every target reuses.
    assert block.count("action: media_player.volume_set") == 1
    # Volume is still read live in the loop-continuation condition and the
    # per-target skip guard (and as the min(live, curve) term), so a manual
    # lowering is honored; the descending target itself follows the absolute
    # start−step×iteration curve rather than readback−step.
    assert block.count("state_attr(target.entity_id, 'volume_level')") == 1
    assert block.count("state_attr(repeat.item.entity_id, 'volume_level')") == 2
    # Graceful degradation (#839): an unavailable member must never abort the
    # rampdown, so the volume_set tolerates errors and no step opts out.
    assert "continue_on_error: true" in block
    assert "continue_on_error: false" not in block
    # Hard iteration cap: a member that keeps failing volume_set under
    # continue_on_error (stale above-floor state, condition never clears)
    # still can't hold the rampdown open indefinitely.
    assert "bedtime_rampdown_max_iterations" in block
    assert "repeat.index <= bedtime_rampdown_max_iterations" in block


def test_bedtime_rampdown_never_raises_a_below_floor_target_back_up() -> None:
    block = _script_block("spotify_bedtime_volume")

    # max(current - step, floor) always returns at least floor — so without
    # a guard, a target already below its floor (e.g. someone manually mutes
    # a room mid-rampdown) would get raised back UP to floor on the next
    # iteration, which is backwards for a rampdown. The volume_set must only
    # fire while the target's live volume is still above its own floor
    # (Codex review, PR #934).
    assert (
        "(state_attr(repeat.item.entity_id, 'volume_level') | float(repeat.item.floor_volume))"
        " > repeat.item.floor_volume }}"
        in block
    )
    # The guard must gate the volume_set action itself (inside the `then:`),
    # not just exist somewhere in the block.
    guard_to_action = block.split(
        "(state_attr(repeat.item.entity_id, 'volume_level') | float(repeat.item.floor_volume))"
        " > repeat.item.floor_volume }}",
        1,
    )[1]
    assert "then:" in guard_to_action.split("action: media_player.volume_set", 1)[0]


def test_bedtime_controls_only_owner_suite_rooms() -> None:
    import yaml

    scripts = yaml.safe_load(MEDIA_PLAYER_PATH.read_text())["script"]
    bedtime = scripts["spotify_bedtime"]["sequence"]
    volume = next(step for step in bedtime if step.get("action") == "media_player.volume_set")
    assert volume["target"]["entity_id"] == ["media_player.ma_bedroom", "media_player.ma_bathroom"]
    targets = scripts["spotify_bedtime_volume"]["sequence"][0]["variables"]["bedtime_rampdown_targets"]
    assert {t["entity_id"]: t["floor_volume"] for t in targets} == {
        "media_player.ma_bedroom": 0.06,
        "media_player.ma_bathroom": 0.01,
    }
    for name in ("spotify_bedtime", "spotify_bedtime_volume"):
        for room in ("office", "den", "tiki_room"):
            assert f"media_player.ma_{room}" not in _script_block(name)


def test_spotify_bedtime_reapplies_repeat_to_started_queue_before_rampdown() -> None:
    block = _script_block("spotify_bedtime")

    tokens_in_order = (
        "action: script.music_assistant_play_item",
        "action: script.music_assistant_play_random_lofi_playlist",
        "Ensure bedtime queue repeats after playback starts",
        "action: media_player.repeat_set",
        "entity_id: binary_sensor.owner_suite_bathroom_room_occupancy",
        "entity_id: script.spotify_bedtime_volume",
    )

    cursor = -1
    for token in tokens_in_order:
        next_cursor = block.index(token, cursor + 1)
        assert next_cursor > cursor, token
        cursor = next_cursor

    assert block.count("action: media_player.repeat_set") == 2
    assert block.count("repeat: all") == 2

    repeat_after_start = block.split("Ensure bedtime queue repeats after playback starts", 1)[1]
    for token in (
        "continue_on_error: true",
        "repeat: all",
        'entity_id: "{{ bedtime_playback_entity }}"',
    ):
        assert token in repeat_after_start


def test_arrival_and_wakeup_scripts_use_sequence_level_playlist_selection() -> None:
    # Same caching concern as bedroom_playlist scripts.
    for script_id in ("spotify_arrival", "spotify_wake_up"):
        block = _script_block(script_id)
        assert "      - variables:" in block, f"{script_id}: missing sequence-level variables action"
        assert "          playlist: >-" in block, f"{script_id}: missing sequence-level playlist"
        # The top-level variables block (for state-dependent fields) must NOT contain playlist
        lines = block.splitlines()
        in_script_vars = False
        for line in lines:
            if line == "    variables:":
                in_script_vars = True
            elif in_script_vars and line.startswith("    ") and not line.startswith("      "):
                in_script_vars = False
            if in_script_vars and line.strip().startswith("playlist:"):
                raise AssertionError(
                    f"{script_id}: playlist found in script-level variables (must be sequence-level)"
                )


def test_arrival_verifies_retries_and_only_logs_success_after_playback() -> None:
    block = _script_block("spotify_arrival")

    for token in (
        "arrival_pre_playback_fingerprint",
        "Confirm arrival playback changed the group media",
        "Confirm arrival playback after the retry",
        "state_attr(playback_entity, 'media_content_id')",
        "!= arrival_pre_playback_fingerprint",
        "seconds: 15",
        'value_template: "{{ not wait.completed }}"',
        'value_template: "{{ wait.completed }}"',
        "Arrival music retry",
        "arrival_audio_failed",
        "Arrival audio failed",
    ):
        assert token in block, token

    assert block.count("action: script.music_assistant_play_spotify_uri") == 2
    assert block.index("Confirm arrival playback changed the group media") < block.index(
        "Arrival music retry"
    )
    assert block.index("Confirm arrival playback after the retry") < block.index(
        "name: Arrival music is"
    )


def test_arrival_wait_steps_stay_at_top_sequence_level() -> None:
    # HA copies variables into nested then/choose sub-scripts, so a `wait` set
    # inside `then:` is not visible to a later top-level step. If the retry
    # confirmation were nested, the final `{{ wait.completed }}` check would read
    # the first (timed-out) wait and report failure even when the retry worked.
    block = _script_block("spotify_arrival")
    top_level_step = "      - "

    for line in block.splitlines():
        if "wait_template:" in line:
            assert line.startswith("        wait_template:"), (
                f"arrival wait_template is nested below the top sequence level: {line!r}"
            )

    retry_confirm = "      - alias: \"Confirm arrival playback after the retry\""
    assert retry_confirm in block.splitlines(), (
        "retry confirmation must be a top-level sequence step"
    )

    # The retry `then:` block may only issue actions, never confirm.
    retry_start = block.index('alias: "Retry arrival music once when the primary request did not start"')
    retry_end = block.index(retry_confirm.strip(), retry_start)
    assert "wait_template" not in block[retry_start:retry_end], (
        "retry then: block must not contain the confirmation wait"
    )
    assert top_level_step in block


def test_arrival_fingerprint_is_captured_after_the_arrival_delay() -> None:
    # An already-playing group advances tracks on its own during the 90s arrival
    # delay, so a fingerprint taken before it would differ by playback time alone
    # and let a failed play request read as success.
    block = _script_block("spotify_arrival")

    delay_index = block.index("seconds: 90")
    fingerprint_index = block.index("arrival_pre_playback_fingerprint: >-")
    play_index = block.index('alias: "Play arrival music via Music Assistant"')
    volume_index = block.index("volume_level: 0.30")

    assert delay_index < fingerprint_index, (
        "fingerprint must be captured after the 90s arrival delay"
    )
    assert volume_index < fingerprint_index, (
        "fingerprint must be captured after shuffle/volume setup"
    )
    assert fingerprint_index < play_index, (
        "fingerprint must be captured before the play request"
    )


def test_prime_wake_group_releases_active_sync_groups_before_joining() -> None:
    block = _script_block("music_assistant_prime_wake_group")

    # 2026-12-10: arrival audio left ma_group_everywhere playing all night, so
    # the wake-up join was silently ignored for its members. Active MA sync
    # groups holding a wake member are found by prefix and released first.
    assert "player.entity_id.startswith('media_player.ma_group_')" in block
    assert "select('in', group_members)" in block
    assert 'entity_id: "{{ conflicting_sync_groups }}"' in block
    assert "action: media_player.turn_off" in block
    assert block.index("conflicting_sync_groups | count > 0") < block.index(
        "action: media_player.join"
    )
    assert 'entity_id: "{{ wanted_followers }}"' in block
    # No group entity is hardcoded.
    assert "media_player.ma_group_everywhere" not in block
    assert "media_player.ma_group_guest" not in block


def test_prime_wake_group_verifies_join_and_retries_then_notifies() -> None:
    block = _script_block("music_assistant_prime_wake_group")

    assert block.count("reject('in', state_attr('media_player.ma_bedroom', 'group_members') or [])") >= 3
    assert "continue_on_timeout: true" in block
    assert 'group_members: "{{ missing_followers }}"' in block
    assert "notification_id: wake_group_incomplete" in block


def test_prime_wake_group_clears_the_incomplete_notice_after_recovery() -> None:
    block = _script_block("music_assistant_prime_wake_group")

    create = block.index("action: persistent_notification.create")
    dismiss = block.index("action: persistent_notification.dismiss")
    # The dismiss runs after the create path, gated on the group being whole.
    assert create < dismiss
    tail = block[dismiss - 600 : dismiss + 200]
    assert "| list | count == 0 }}" in tail
    assert "notification_id: wake_group_incomplete" in block[dismiss:]


def test_join_morning_room_adds_one_room_at_capped_volume() -> None:
    block = _script_block("music_assistant_join_morning_room")

    assert "mode: queued" in block
    assert "room_player not in (state_attr('media_player.ma_bedroom', 'group_members') or [])" in block
    assert "0.07 if room_player == 'media_player.ma_office' else 0.25" in block
    assert block.index("action: media_player.unjoin") < block.index("action: media_player.join")
    assert "entity_id: media_player.ma_bedroom" in block
    assert "media_player.ma_tiki_room" not in block


def test_morning_audio_follows_resident_between_wake_group_rooms() -> None:
    block = _automation_block("morning_audio_follows_resident")

    for token in (
        "entity_id: binary_sensor.owner_suite_bathroom_room_occupancy",
        "room_player: media_player.ma_bathroom",
        "entity_id: binary_sensor.office_confident_occupancy",
        "room_player: media_player.ma_office",
        "entity_id: binary_sensor.den_confident_occupancy",
        "room_player: media_player.ma_den",
        'before: "12:00:00"',
        "entity_id: input_boolean.wakeup_alarm_firing",
        "entity_id: input_boolean.morning_routine",
        "entity_id: media_player.ma_bedroom\n        state: \"playing\"",
        "entity_id: input_boolean.guest_mode",
        "action: script.music_assistant_join_morning_room",
        "mode: queued",
    ):
        assert token in block
    # The first bathroom visit is left to play_music_in_bathroom_when_up.
    assert "states.input_boolean.morning_routine.last_changed" in block
    assert "media_player.ma_tiki_room" not in block
