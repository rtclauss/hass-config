# Dashboard review

After deploying the tracked module and YAML resource together, reload Lovelace
resources and refresh the client. Sign in as the HA owner on a private device.
Append `#ui-insights` to a dashboard URL (bookmark it) or press Alt/Option +
Shift + U. Choose Start and close the dialog. Repeat on each browser or app.
Open the same review to pause, erase or see updated guidance. Erase before
removing the resource and module. Reload resources and refresh to roll back.

During an active input_boolean.trip choose Work, Curling or Personal and Save.
Labels apply going forward and reset when trip state changes, potentially on
restart. Check them after reconnecting. Guests uses input_boolean.guest_mode.
Media means any player reports playing, possibly in another room. Seasons use
Northern Hemisphere meteorological months. These overlapping groups describe
conditions, not intentions. A single month cannot establish yearly patterns.

Write requests in the feedback box and Save, e.g. “During curling trips keep
water visible and add a shortcut to pet care.” Requests stay above the report
until edited or erased. Review after 30 days. Share selected findings and
requests privately for design work. No automatic upload or dashboard edits.

## Evidence and verification

- Counts cover today and 29 prior UTC dates. Expired rows drop on read and
  are flushed on the next active collection or save. Paused or offline storage
  can retain expired records until then. Notes persist independently.
- Data lives in origin-local browser storage, accessible to scripts on that
  origin and anyone with access to the browser profile. No cross-device sync.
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
