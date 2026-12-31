# Dashboard review

Deploy the ui_insights custom integration, frontend module and configuration together. Validate and
restart Core, then refresh the client. Collection starts automatically for
the HA owner on each fresh browser profile, including shared devices signed
in as owner. Use separate non-owner accounts on shared displays.
Append `#ui-insights` to a dashboard URL (bookmark it) or press Alt/Option +
Shift + U. No per-device setup is required.
Open the same review to pause, erase or see updated guidance. Erase before
removing the module and frontend entry. Erase also pauses that browser.
Validate, restart Core and refresh to roll back.

Settings → Devices and Entities list visits and individual device pages
are sampled. Opening more-info for a state-backed entity counts as Detail.
Device registry IDs are resolved to names for display when available.
Search strings, rows merely displayed, disabled entities without states,
and registry edits are outside coverage.

During an active input_boolean.trip choose Work, Curling or Personal and Save.
Labels apply going forward and reset when trip state changes, potentially on
restart. Check them after reconnecting. Guests uses input_boolean.guest_mode.
Media means any player reports playing, possibly in another room. Seasons use
Northern Hemisphere meteorological months. These overlapping groups describe
conditions, not intentions. A single month cannot establish yearly patterns.

Write requests in the feedback box and Save, e.g. “During curling trips keep
water visible and add a shortcut to pet care.” Requests stay above the report
until edited or erased. Review after 30 days. Share selected findings and
requests privately for design work. No automatic dashboard edits.

## Evidence and verification

- Counts cover today and 29 prior UTC dates. Expired rows drop on read and
  are flushed on the next active collection or save. Paused or offline storage
  can retain expired records until then. Notes persist independently.
- The owner-only ui_insights/sync WebSocket command replaces a client snapshot.
  ui_insights/report returns the signed-in owner's snapshots. HA Store persists
  them privately with hourly expiry. Include HA backups in your privacy plan.
  Each browser profile/app and server origin has its own random ID. Name it
  once with Save. All devices combines counts, with a per-client selector.
  Feedback, pause, trip selection and erase apply to this client. Refresh
  each client to migrate its previous history. Erase while online before
  clearing site data or retiring a client. A new profile starts a new ID.
  Local copies remain accessible to scripts on that origin and profile users.
  Concurrent tabs may overwrite samples. Avoid shared devices.
- View counts sample foreground dashboard paths every two seconds. Detail
  counts more-info requests. Control counts recognizable control clicks,
  including explicit toggle actions. Other entity clicks are taps. One tap can
  open a detail. Gestures, custom cards and dialogs may be missed. No command
  success, recorded values, typed input outside feedback or playback titles.
- Visibility samples single-entity cards on navigation and roughly once per
  foreground minute. Overlays and scrolling can skew counts. Never rank favorites
  by visibility. Each group shows up to three items per category by distinct
  days then count. Prompts are hypotheses even after three days.
- Run `node tests/ui-insights.mjs` with Node 22.18+ and the repository pytest
  suite. Before rollout verify owner and non-owner sessions, keyboard and touch,
  phone/tablet/desktop layouts, light/dark appearance, foreground/background,
  a detail open, a control tap, trip reset, feedback persistence and erase.
  Check storage growth and responsiveness on a dense view. HA frontend internals
  can change. Repeat after upgrades.
