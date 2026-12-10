# Notification policy

The owner requested: **Only notify me when I need to act**, with useful buttons
and links. This applies to both
homes. The parents' installation needs a separate audit when access is available;
the first implementation covers this repository's installation only.

Push notifications should describe an actionable exception. Routine reports,
successful automatic actions, and changing measurements belong in Home Assistant.
An existing problem should not create another interruption merely because its
percentage, wording, ordering, or affected-device count changed. A new affected
device can require a new action even when the total count stays the same.

## First implementation

- Battery levels below 20% update the existing Home Assistant notice only.
- Levels below 10% push when another device enters the affected set.
- Offline battery sensors push for newly affected devices, not recoveries.
  This remains an availability warning, not proof that a battery is dead.
- Percentage changes and reordering update local notices without another push.
- Startup synchronization and unavailable monitor recovery do not replay pushes.
- An empty affected set clears the local notice and the existing mobile tag.
- Routine sump runtime and weekly energy reports update one local notice each.
- Sump high-water, leak, alarm, and severe-weather alerts still push. A leak
  sensor that dries silently replaces its own wet alert (same per-sensor tag,
  iOS `passive`, Android `alert_once`), so the record stays without a new
  interruption.
- Sump high-water alerts link to the level only. They do not link to the pump
  switch, whose dialog would put an off toggle one tap away during a flood.
- Open-window rain warnings name the open windows when the
  `binary_sensor.any_window_open` `open_windows` attribute lists them.
- A window contact that cannot report reads as closed in `any_window_open`
  (issue #1242). `binary_sensor.window_contacts_unreported` lists those
  windows in one local notice (`window-contacts-unreported`, no push) that
  clears when every window reports again. The departure rain warning also fires
  for them, because leaving with rain coming is when an unseen open window
  matters. The home rain and pressure-drop warnings still need a known open
  window to push, and name the unreported windows when they do.
- The laundry reminder opens the machine its message is about (the washer
  when both loads wait).
- Litter-Robot bag and litter reminders (`litter_robot`) push once per task.
  A latch stops cloud blips, restarts, and the 10:00 recheck from re-alerting.
  Emptying the drawer or topping up the litter clears the latch and removes the
  phone notification by tag, without a new push.
- The Tesla tire rotation reminder (`car`, `tire_rotation`) counts from the
  odometer reading at the last recorded rotation or replacement
  (`input_number.tesla_tire_service_odometer`), not from multiples of the
  interval, so new tires restart the count. It pushes once per cycle with a
  latch and a 09:00 recheck. Pressing `input_button.tesla_tires_serviced`, or
  Rotated on the push, records the current odometer. That removes the phone
  notification by tag without a new push.
- Smart Cat (`smartcat`) pushes when a cat shows a new kind of pattern change
  (visits, a long visit, weight) and when it suspects a cat it does not know.
  A changed number on an existing change does not re-alert; startup and reloads
  do not replay pushes; returning to normal or adding the cat removes the phone
  notification by tag without a new push. Litter forecasts are not pushed: the
  `litter_robot` reminders already cover the actual task.
- Task notifications for leaks, alarms, sump high water, garage, batteries,
  offline devices, laundry, open-window rain risks, and salt have useful buttons
  and tap destinations. Both `url` (Apple) and `clickAction` (Android) are
  supplied; the routing contract below extends this to every push.
- Buttons open the relevant controls/status rather than firing an unhandled
  event or pretending physical work has been completed. Existing task handlers
  such as delivery retrieval, salt purchase, and diffuser replacement stay intact.
- Playlist selection goes to the logbook instead of a phone push. Blind
  forensics log every move with its context. Only an open with neither a parent
  nor a user context (the issue #781 signature) keeps one overwriting Home
  Assistant notice, `blind_forensics_unattributed_open`, and never a phone push.
  A physical remote press can match that signature too, so check the logbook
  context before treating a notice as the culprit.

## Routing contract (every push)

The owner asked that every notification open either the relevant page or the
relevant device/entity, and that many be actionable (2026-11-29).

- Every phone push sets `url` (Apple) and `clickAction` (Android) to the same
  Home Assistant path: an entity's more-info (`/?more-info-entity-id=...`), a
  device page (`/config/devices/device/{{ device_id(...) }}`), a dashboard view,
  or an app page (`/hassio/ingress/...`, `/hassio/addon/<slug>/info`). This includes
  routine reports and Live Activities. Conditional destinations open the first
  control still in the wrong state (goodnight and departure integrity).
- Buttons either open status (`action: URI`, a Home Assistant path) or run an
  action that a `mobile_app_notification_action` handler exists for. At most three.
- `packages/notification_actions.yaml` owns the shared device commands:
  `NOTIFY_CLOSE_GARAGE`, `NOTIFY_LOCK_FRONT_DOOR`, and `NOTIFY_SHUT_OFF_WATER`.
  They only move a device toward its safe state. Opening, unlocking, disarming,
  and restoring water are never lock-screen buttons; the notification links to
  that dialog instead. Leak alerts offer Shut off water; the garage reminder
  offers Close garage; goodnight and departure integrity offer Lock front door
  and Close garage; an unsecured guest-visit end offers Shut off water.
- Decline buttons whose effect is "do nothing" (`IGNORE_GARAGE`, `DISABLE_GUEST`)
  need no handler; the test lists them explicitly.
- Recoveries for the water-meter reader and presence tracker now replace their
  problem alert silently (same tag, iOS `passive`, Android `alert_once`), like leaks.
- The TV mirror (`notify.lg_webos_tv_*`) has no tap target and is exempt.

`tests/test_actionable_notifications.py` enforces this over every package,
including synthetic renders of the private templates. It renders conditional
destinations with all states unknown so every branch must still be a Home
Assistant path. AppDaemon pushes (coffee station, vacuum stall monitor, RTL-SDR
watchdog, host reboot) set the same fields in code.

The [audit](notification_audit.md) classifies the remaining sources and records
runtime gaps, current task relevance, and follow-up work. Navigation uses the
[Companion app URL contract](https://companion.home-assistant.io/docs/notifications/notifications-basic/#opening-a-url)
and [URI action buttons](https://companion.home-assistant.io/docs/notifications/actionable-notifications/#building-actionable-notifications).

Battery identity comparison uses the existing machine-readable summary lines
(`- sensor.example_battery: 9%`), shared through one YAML-anchored condition.
If that format changes, update the comparison and regression cases together.

This is the first reduction, not a complete routing overhaul. Brief offline flaps
can still notify when a device rejoins the affected set; retired devices still
need inventory cleanup. The audit identifies remaining changes to chore reminders, maintenance reminders,
travel status, and other notification producers. No daily
digest or new notifications are added.

## Validation and rollback

Run `uv run --with pytest pytest`. The decision matrix exercises percentage drift,
new devices, same-count replacement, recovery, ordering, and unavailable/startup
states for both remaining battery push paths. Routing assertions cover early
warnings, routine reports, and preserved sump high-water alerts. This is YAML
decision coverage; it is not a claimed percentage of live delivery coverage.

For deployment, preserve every touched source and its private rendered output.
The first pass changed the battery package and utilities template/output; the
second adds controls and diagnostic routing across the files in the PR.
Compare the live sources with the patch base;
apply only these edits and render with the installation's private mapping.
Validate Home Assistant configuration, then reload automations. Do not replace
live configuration with synthetic test output. Test the condition with synthetic
trigger data through the template API without sending notifications.

Rollback restores the corresponding saved sources and private outputs, then
reloads automations after checking the configuration. No entity IDs, helpers,
or other device behavior are migrated.

Live validation: Home Assistant `check_config` passed before both reloads.
The battery condition was evaluated through the live API using synthetic drift,
new-device, and recovery cases. All notification destinations were checked for
entity existence; the sump-level entity remains unavailable. No test pushes or
physical device operations were sent. Phone-side button taps still need a real
notification to verify the client experience. Four old blind diagnostic notices
were dismissed after the log-only watcher was loaded.
