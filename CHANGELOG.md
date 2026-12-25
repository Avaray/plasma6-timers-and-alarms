# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

- List columns (timer remaining/status, alarm time/"in …") are now
  sized from the widest texts at the General font size instead of
  fixed gridUnit widths, so entries always show full text (no more
  elided "Run…" at large font sizes).

- The whole widget now uses only the main system font size
  ("General"): removed small-font overrides (including the
  running/done status labels on list rows) and heading-font usage, so
  all texts follow system font size changes automatically.

- Refresh button now uses the Tabler refresh glyph as a scalable mask
  icon, and theme-icon buttons across the popup, edit dialogs and
  settings pin their icon size to `Kirigami.Units.iconSizes` so they
  scale with the system font size like the other icons.

- Row delete icons and the clear-all icon turn error-colored on hover.

- Applet metadata icon now points at the symbolic variant, so the
  About page (and launcher/picker) icon is tinted with the theme text
  color instead of the fixed slate fill.

- Alarm on/off button now uses the Meteor Icons power glyph (success
  color when enabled, disabled gray otherwise) instead of the toggle
  glyph.

- Fixed list lag/scroll jumps with many timers: the timer row model no
  longer rebuilds every second (delegates compute the countdown live
  from the clock), and identical state payloads are no longer
  reassigned, so delegate items are not recreated on every poll.

- Timers/Alarms tab buttons now show the number of active items on
  their list when there is at least one (e.g. "Timers (2)"); a zero
  count is not shown.

- Tray icon now turns green also when an alarm is set (previously only
  active timers and ringing alarms counted).

- Settings section headings are now left-aligned instead of centered.
- New "Application sounds" switch in widget settings (on by default):
  off suppresses the add/delete feedback sounds only; timer/alarm
  ringing sounds always play.
- Official sounds shipped: `add.wav` (add), `delete.wav` (delete) and
  `alarm.wav` (new default timer/alarm ring, replacing the test
  `chrono-fretless-t2.wav`).

- Fixed countdown freezing while the popup is open: the 1-second
  state refresh referenced `fullRep`, which is undefined for tray
  applets, so it threw every second and only the 5-second summary
  poll moved the clock. It now goes through
  `PlasmoidItem.fullRepresentation`.

- New play-list-remove button next to "Refresh data" deletes every item
  on the current tab (all timers or all alarms), after a confirmation
  dialog.

- Buttons and inputs in the popup and edit dialogs share one chunkier
  padding/height (`Kirigami.Units.gridUnit`-based), so the whole widget
  window looks consistent.

- Alarm rows now have the same status dot at the left edge as timer
  rows: green when enabled, red while ringing.

- Backend tests no longer play the UI add/delete sound: the test
  settings fixture silences `ui_add_sound`/`ui_delete_sound` (the
  product defaults now ship `chrono-fretless-t2.wav`, which made every
  timer/alarm created in a test audible).

- Timers and alarms can no longer be added without a name: an empty
  name is replaced with a generated two-word name (`Amber Fox` style,
  one capitalized word from the modifier lists and one from the noun
  lists in `backend/timers_and_alarms/words/`, copied from syncore).
  Clearing the name while editing, and importing items with empty
  names, generate a name the same way.
- Alarm times accept a bare hour: `12` means `12:00`, `24` means
  midnight (`00:00`); `7:30` and `24:00` work too. Times are stored
  normalized as `HH:MM`.

- Empty-list placeholders now fill the available height (with a
  minimum), like the lists themselves, so the popup keeps its height
  and the tab/chip areas stay at their natural height.
- Alarm toggle glyph mirror-flips when disabled (knob left), with a
  short animation.

- Alarm enable/disable uses the Ionicons toggle glyph: success green
  when enabled, dimmed theme gray when disabled.
- Ship the test UI sound `chrono-fretless-t2.wav` (user-provided) as
  the default `ui_add_sound`/`ui_delete_sound`, so adding/removing
  timers and alarms plays it until replaced in settings.

- Documented KDE SVG icon colorization (`current-color-scheme`
  stylesheet requirement) in `docs/PROJECT.md` after repeated
  notification-icon regressions; refreshed the Notifications section
  for the D-Bus implementation.

- Notifications use our own stopwatch glyph again, now with the
  `current-color-scheme` stylesheet Breeze symbolic icons carry:
  KDE's icon loader only recolors SVGs containing that style block
  (it substitutes the scheme colors into it), which is why the plain
  `fill="currentColor"` game-icons file always rendered black.

- Timers/Alarms tabs are an exclusive button group (segmented look);
  the separate switch widget is gone. Quick-timer chips moved below
  the tab buttons. Favorite buttons no longer draw a checked
  background.
- Notifications use Breeze's `alarm-symbolic` status icon, which the
  notification applet tints to the theme text color like other status
  icons.

- The active/finished separator line only shows when an active entry
  sits above it; favorite hearts move after play/pause (timers) and
  after the power toggle (alarms) and turn a brighter pastel pink
  `#FF8FAB` when favorited.
- Animated switch between the Timers/Alarms tab buttons that toggles
  the tab with a sliding knob.
- Add-form rows capped at their natural height like the tabs row, so
  empty lists cannot stretch the popup layout.

- Separator between active and finished entries at 25% opacity.
- Favorite buttons use Material Design Icons heart/heart-plus-outline
  glyphs; favorited entries show a pastel pink heart. Delete uses the
  Maki cross glyph. Icon credits updated in `README.md`.
- "Add timer"/"Add alarm" buttons are text-only again.

- Notifications go over D-Bus directly (Gio) with our own subscription
  to `ActionInvoked`/`NotificationClosed`: closing or dismissing a
  notification now acknowledges the firing immediately (previously
  `notify-send --wait` sometimes never returned and acknowledgement
  waited for the client-side timeout). The `notify-send` subprocess
  remains as a fallback.
- Notification/About icon follows the theme text color: the symbolic
  stopwatch variant is used for notifications, and light/dark Breeze
  text-color variants are installed alongside the hicolor fallback.
- Timer/alarm lists separate active entries from finished ones with a
  horizontal separator line.

- Row action icons now tint follows the theme: the custom glyphs are
  shipped in the package and rendered as Kirigami masked icons in the
  theme text color (highlight color when favorited) instead of relying
  on icon-theme name lookup, which rendered them uncolored.

- Custom row action icons (add/remove time, pause/play, edit, clone,
  delete, favorite heart), installed into the icon theme as symbolic
  icons so KDE tints them to the theme; credits in `README.md`.
- Status dots reuse the energy-monitor palette (green/yellow/red);
  finished timers use the default text color instead of the
  orange-tinted neutral color. More air between the countdown and
  status columns.
- App icon in notifications/About is now a deeper solid slate with
  explicit full opacity (the mid-gray tone looked washed out).

- Full-color app icon (fixed slate fill, readable on light and dark
  backgrounds) for notifications and the About page; the notification
  applet does not tint symbolic icons, so the theme-symbolic glyph
  rendered in the wrong color there. Tray/popup mask tinting is
  unaffected (alpha only).
- Table-like list alignment: fixed-width right-aligned countdown/time
  and remaining columns and a fixed-width status column, reserved even
  when hidden, plus more air between the status dot and the timer name.

- Notifications now use our own stopwatch glyph installed into the icon
  theme as a symbolic icon (`io.github.avaray.timersandalarms-symbolic`),
  so KDE tints it to the theme like the popup/tray icon. The client wait
  is capped slightly past the ring duration: KDE sometimes closes a
  notification without unblocking `notify-send --wait` (orphaned clients
  left timers ringing forever), so a timed-out wait now counts as
  acknowledgement. Ringing alarm rows also gain an Acknowledge button.
- Details section in the timer/alarm dialogs (status, remaining time,
  end/next firing, duration, timezone, favorite) next to the editable
  fields.
- Optional UI sounds on add/delete of timers and alarms via the
  `ui_add_sound`/`ui_delete_sound` settings (empty = silent; sound files
  to be supplied by the user).

- Popup layout fixes: the Timers/Alarms/Refresh row and the empty-state
  placeholders no longer stretch vertically over the surplus popup
  height when a list is empty.
- Status labels reuse the status-dot palette (energy monitor bars):
  running green `#6EE06E`, paused warning `#E6C229`, ringing `#EE5B5B`.
- Timer rows no longer show the remaining time twice (unnamed timers
  showed the countdown in both the name and time columns); alarm rows
  now show the clock time plus the remaining time ("in 2:15:30").
- Notifications use the theme's symbolic stopwatch icon (tinted to the
  theme; the shipped currentColor SVG rendered black as an app icon),
  and clicking the notification body now acknowledges the firing via
  the `default` action.
- Finished entries (done timers, disabled alarms) render in the default
  text color at 50% opacity.

- Ringing alarms stay highlighted until acknowledged: a fired alarm is
  `ringing` (green tray icon, red time in the popup) until the user acts
  on its notification (click/dismiss counts as acknowledgement), snoozes,
  stops or disables it. The tray icon is green for active timers and
  unacknowledged alarms only. Clicking a timer notification likewise
  stops the ringing timer.
- Popup header cleanup: the duplicated "Timers and Alarms" heading is
  gone and Refresh moved into the Timers/Alarms tab row; empty-state
  icons are centered and larger.

### Added

- Subtract time: timer/alarm rows gain a remove-time menu (1/5/10 min) next
  to the add-time menu; the backend accepts negative extends (subtracting
  past a timer deadline fires it on the next tick, paused timers clamp at
  zero, a negative alarm snooze rings immediately).
- Favorites: heart button on timer/alarm rows. A favorite timer mirrors a
  quick-timer preset (created on favorite, removed on unfavorite); favorite
  alarms are marked in state.
- Green tray icon while any timer or alarm is active (theme text color
  otherwise), and theme-tinted empty-state icons in the popup.
- Row action buttons no longer flicker: tooltips replaced with accessible
  names and state refreshes pause while a row menu is open.

- Initial project plan and corrected design documentation (`README.md`, `docs/PROJECT.md`).
- Minimal Plasma 6 plasmoid skeleton (placeholder UI, no backend yet).
- Backend core: scheduler with exactly-once firing and missed-event policies
  (`immediate`/`within_limit`/`silent`), atomic JSON state with backups,
  sound playback (`paplay`/`pw-play`/`aplay`, volume, fade-in rendering),
  KDE notifications via `notify-send --wait` with Stop/extend actions.
- Local HTTP JSON API (`127.0.0.1:8788`) shared by the widget and the
  `timers-and-alarms` CLI (`timer add`, `alarm add`, `pause`, `extend`,
  `list`, `export`/`import`, …), plus a `systemd --user` unit.
- `install.sh`/`uninstall.sh` and `scripts/dev.sh` (`setup`/`test`/`lint`/`fmt`).
- Backend test suite (77 tests: model, store, scheduler, HTTP API, CLI,
  sound/notify) with a fake clock.
- Widget popup: tray icon with active state and tooltip (next timer/alarm,
  active counts), quick-timer preset chips, Timers/Alarms tabs with
  pause/resume and enable/disable actions, add-timer/add-alarm forms.
- Widget settings page: language (EN/PL), backend address, refresh interval.
- `GET /state` enriches alarms with backend-computed `next_at`.
- Headless widget JS tests (`scripts/dev.sh widget-test`, 13 tests).
- Edit dialogs for timers and alarms (name, duration/time, repeat rule with
  custom weekdays, sound picker with Test button), duplicate actions and
  add-time/snooze menus (+1/+5/+10 min) on list rows.
- `GET /sounds` lists the built-in sounds available to pick from.
- Settings sections: sound defaults with volume/repeats/fade-in and
  missed-event policy (saved to the backend), a quick-timer preset
  manager (add/edit/reorder/enable/delete), and export/import to files
  under the home directory.
- Reliability hardening: DST spring-forward/fall-back semantics pinned by
  tests, clock-jump handling (forward fires once as missed, backward never
  re-fires), restart-mid-countdown and paused-timer reload tests, and
  missing-sound isolation tests.
- Tray icon: shipped stopwatch SVG (game-icons by Delapouite, CC BY 3.0)
  tinted by the theme; notifications carry the app name and icon.
- Installer now warns about missing notification/sound tools and verifies
  the backend health endpoint before reporting success.
