# Timers and Alarms — design documentation

Plasma 6 widget for multiple timers and alarms. This document is the
corrected, authoritative version of the original quick plan; where the two
disagree, this document wins (the differences are listed at the end).

Project rules (shared with the sibling project `plasma6-tuya-energy-monitor`):

- Conversation with the author in Polish; **everything in the repository in
  English** (code, comments, docs, commit messages).
- Conventional Commits, no pushing without an explicit request.
- `CHANGELOG.md` (Keep a Changelog) updated with every user-visible change.
- Reliability first: pure logic (scheduler, model, store) is unit-tested
  with a fake clock; every bug fix gets a regression test.

## Goals and non-goals

Goals:

- Many independent timers and alarms at the same time.
- Firing does not depend on the widget popup being open, on `plasmashell`
  running, or on the widget staying on the panel.
- One shared state for widget and CLI — never two independent lists.
- Exactly one system notification per firing (KDE notification with
  actions), sound played by the backend.

Non-goals (v1): KDE Store publication, Plasma 5, waking a powered-off
machine (RTC), sync between computers, calendar integration, phone
notifications via KDE Connect.

## Architecture

Three parts:

1. **Widget (QML)** — tray/panel icon, popup UI, settings dialog. Presents
   data and sends commands; it never decides whether an event should fire.
2. **Backend (Python)** — a `systemd --user` service. Owns the state,
   watches the clock, plays sounds, sends notifications.
3. **CLI** — the same Python program (`timers-and-alarms`); the daemon is
   its `serve` subcommand. CLI and widget talk to the same backend.

### Why Python, not Rust

The original plan suggested Rust. For this scope Python stdlib is the
better tool: the sibling project already proves the pattern (stdlib HTTP
server, subprocess notifications/sound, pytest), there are no dependencies
to compile or fetch, and the logic (scheduling, JSON state) is small. If
the backend ever outgrows this, the module boundaries below keep a rewrite
easy. Python ≥ 3.11, standard library only at runtime.

### Transport: local HTTP JSON API

QML has no practical D-Bus client API, and Plasma applets cannot spawn
processes. The proven sibling pattern is therefore reused: the backend
serves JSON over HTTP on `127.0.0.1:8788` (configurable; 8787 is taken by
the energy monitor). The widget polls with `XMLHttpRequest` every second
while the popup is open, and the root component polls a small summary
endpoint every few seconds for the tray icon/tooltip.

Security note (v1, same accepted risk as the sibling project): the API is
bound to loopback only and unauthenticated, so any local process of the
same user could manipulate timers. A per-install token is a documented
future hardening step (the installer would write it into both the backend
config and the widget configuration).

Endpoints (all JSON, errors as `{"error": "..."}` with HTTP 400/404/409):

- `GET /state` — full state (timers, alarms, presets, settings)
- `GET /summary` — next timer, next alarm, active counts (for tray/tooltip)
- `POST /timers`, `PATCH /timers/<id>`, `DELETE /timers/<id>`
- `POST /timers/<id>/pause|resume|reset|extend|toggle`
- `POST /timers/<id>/duplicate`
- `POST /alarms`, `PATCH /alarms/<id>`, `DELETE /alarms/<id>`
- `POST /alarms/<id>/toggle|extend|snooze|duplicate`
- `POST /presets`, `PATCH /presets/<id>`, `DELETE /presets/<id>`, `POST /presets/reorder`
- `GET|POST /settings` (sound defaults, volume, missed-event policy, language)
- `POST /sound/test` — play a sound once (widget settings "Test" button)
- `POST /stop-sound`
- `POST /import`, `GET /export` (see Import/export below)

### Scheduler and state model

The backend runs a tick loop (about once per second, plus immediately on
every state change and on wake-up). Each tick it recomputes the next event
from the current system time — it never trusts one long sleep:

- **Timers** store a wall-clock `ends_at` (epoch seconds). Wall clock is
  used on purpose: a timer that expires during suspend must be reported as
  missed on wake, not silently extended by the suspend duration.
- **Paused timers** store `remaining_seconds`; resume sets
  `ends_at = now + remaining`.
- **Alarms** store the schedule (local time + repeat rule + timezone name)
  and the computed next occurrence(s). Repeating alarms are recomputed
  from local time on every tick, which handles DST transitions and manual
  clock changes. Nonexistent spring-forward times fire at the first valid instant after
  the gap; ambiguous fall-back times use the first occurrence. A clock
  moved backwards never re-fires an older occurrence. `zoneinfo` is stdlib.
- **Idempotent firing**: before ringing, the backend atomically records
  the fired occurrence key (`<id>@<scheduled epoch>`) in the state. After
  a restart the same occurrence can never ring twice. (Recording before
  ringing is deliberate: a crash between the two may lose one ring, but
  can never double-ring.)
- **Store**: JSON written to a temporary file in the same directory and
  `rename()`d over the target (atomic on POSIX). Import-replace and
  schema-saving operations first copy the previous state into
  `backups/` (keep the last 10). Every state document carries
  `"schema": 1`; unknown future schemas are refused, not guessed.
- **Sound failures are isolated**: a missing/broken WAV or a failing
  player is logged, the notification still appears, and later events are
  unaffected.
- Several events firing in the same second are all processed; sounds are
  queued one at a time.

Timer statuses: `idle` (created, not started — only for presets before
start is not needed; timers start immediately on creation unless created
disabled), `running`, `paused`, `ringing`, `done`, `disabled`.
Editing a running timer's duration restarts its countdown from the new
value. Disabling a ringing timer stops its sound.

Alarm model: `enabled`, one-shot (`date` + `time`) or time-only (next
occurrence: today if still ahead, else tomorrow) with repeat `once`,
`daily`, `weekdays`, `weekends`, or `custom` (weekday list, Mon–Sun).
Extending a ringing one-shot alarm schedules its next (and last)
occurrence at `now + added`; extending a ringing repeating alarm sets a
separate `snooze_until` override and leaves the regular schedule intact.
After a snoozed alarm fires, the regular next occurrence takes over.

### Missed events (suspend, shutdown, clock jumps)

When the backend finds an occurrence whose time has passed without firing
(machine was asleep/off, or the clock jumped), it applies the
`missed_policy` setting:

- `immediate` (default): fire it right away, labelled as missed
  ("Missed alarm: …").
- `within_limit`: fire immediately only if the lateness is below
  `missed_limit_minutes`; otherwise mark it handled silently.
- `silent`: never ring; record the occurrence in `last_events`
  (bounded to the newest 50) and the journal.

For repeating alarms only the most recent missed occurrence is reported;
older ones are skipped and recorded. The backend cannot wake a powered-off
machine; RTC wake-up is out of scope for v1.

### Extend suggestions (single backend function)

When a timer/alarm rings, the notification offers *Stop* plus extend
actions. The choices come from one pure backend function
(`suggest_extensions(duration_seconds, kind)`) — never duplicated in QML
or CLI:

| Original timer | Suggested extensions |
| --- | --- |
| up to 2 min | +10 s, +30 s, +1 min |
| over 2 to 15 min | +1 min, +5 min, +10 min |
| over 15 to 60 min | +5 min, +10 min, +15 min |
| over 1 h | +10 min, +30 min, +1 h |
| alarm (default) | +1 min, +5 min, +10 min |

This is deliberately not called "snooze" for timers: it simply adds time.
For alarms the same actions are a snooze of the next occurrence (see the
alarm model above).

## Sound

- Sounds ship as `.wav` files in `package/contents/sounds/`; the backend
  resolves built-in names (`alarm`, `beep`, `bell`, …) against that
  directory and also accepts absolute paths. Author-approved so far:
  `add.wav`/`delete.wav` (add/delete feedback) and `alarm.wav` (default
  ring for timers and alarms); the rest of the set is still pending.
  The `ui_sounds_enabled` setting (on by default) suppresses only the
  add/delete feedback sounds; ringing always plays.
- Playback chain: `paplay` (PulseAudio/PipeWire compatibility) →
  `pw-play` → `aplay`. Volume is `paplay`'s 0–65536 scale mapped from the
  configured percent.
- Ringing repeats the sound up to the configured repeat count **and** a
  maximum ring duration (default 60 s), whichever comes first. *Stop*
  (notification, widget or CLI) kills playback immediately.
- Fade-in (off by default): the backend renders a gain-ramped copy of the
  WAV to a temporary file before playing — `paplay` cannot ramp volume
  mid-stream, and re-launching it at growing volumes would click. The
  ramp is a pure function over PCM samples and unit-tested.
- Changing the default sound in settings affects only newly created
  timers/alarms; existing items keep their own sound.

## Notifications

Exactly one notification per firing: the standard KDE system notification.
The backend talks D-Bus directly (`org.freedesktop.Notifications.Notify`
via Gio) in a worker thread per notification and subscribes to
`ActionInvoked`/`NotificationClosed` for its own notification id, so
clicking an action (`stop`, `ext0`, `ext1`, …), clicking the body
(`default`), or closing/dismissing the notification all acknowledge the
firing immediately. (`notify-send --wait` is only a fallback when Gio or
the session bus is unavailable; it sometimes never returns when KDE
closes the notification, which left firings unacknowledged until a
client-side timeout.) The notification contains the item name, its kind
(timer/alarm/missed), *Stop*, and the extend suggestions above.
Acknowledgement stops a ringing sound. Action buttons are always
right-aligned by the notification applet itself (a spacer precedes them
in its layout) — the sending app cannot request left alignment.

### Notification icon and KDE SVG colorization

Notifications (and the About page) use our own stopwatch glyph. Getting
KDE to tint an SVG to the theme text color took several attempts;
the mechanism (KF6 `KIconLoaderPrivate::createIconImage`/`processSvg`):

- Colorization happens **only** when the current icon theme has
  `FollowsColorScheme=true` (Breeze/Breeze-Dark do; hicolor does not).
- Even then, the loader only replaces the contents of a
  `<style id="current-color-scheme">` element with the scheme
  stylesheet (`.ColorScheme-Text`, `.ColorScheme-Highlight`,
  `.ColorScheme-NeutralText`, `.ColorScheme-PositiveText`,
  `.ColorScheme-NegativeText` set to the theme palette). It does
  **not** rewrite `fill="currentColor"` attributes.
- Therefore a symbolic SVG must contain that style block and reference
  it via `class="ColorScheme-Text" fill="currentColor"` on its paths.
  A plain `fill="currentColor"` file (e.g. straight from iconify /
  game-icons) has no style block for the loader to substitute into and
  renders **black** in every tinting context — this was the bug.
- Bake no fixed `fill` into the symbolic file: `processSvg` passes
  everything else through unchanged, so a fixed color stays fixed.
- Kirigami mask icons (`isMask: true` + `color`) are the alternative
  for in-widget icons (tray, popup placeholders, row buttons): they
  tint by alpha and need no stylesheet. Use masks in QML, the
  stylesheet approach for theme-resolved icon names (notifications,
  About, launcher). The full-color app icon for About/launcher is a
  separate file with a fixed fill; masks ignore fill color anyway.
- Our files: `package/contents/icons/io.github.avaray.timersandalarms.svg`
  (full-color app icon, fixed slate fill) and
  `...-symbolic.svg` (same glyph, `ColorScheme-Text` class +
  `current-color-scheme` style). `install.sh` installs both into
  hicolor (`scalable/apps` and `symbolic/apps`) plus light/dark
  Breeze text-color variants as fallback. Do not "simplify" the
  symbolic file back to a plain `currentColor` fill.

Notification texts follow the backend `language` setting (`en` default,
`pl` optional), mirroring the widget's own EN/PL string table.

## Data model

State lives in `~/.local/share/timers-and-alarms/state.json`; backend
settings (sound defaults, volume, missed policy, port, language) in
`~/.config/timers-and-alarms/config.json`. The widget's own KConfig
stores appearance only (e.g. list sort order); timers, alarms and presets
belong to the backend.

Every timer and alarm always has a non-empty `name`: when created
without one (or edited/imported with an empty one), the backend
generates a two-word name — a capitalized modifier word (colors,
traits, moods) and a capitalized noun word (food, objects, animals,
mythology), e.g. `Amber Fox` — from `backend/timers_and_alarms/words/`
(copied from syncore's `assets/words/`; `names.py` mirrors syncore's
grouping and retry/duplicate-avoidance).

Timer: `id`, `name`, `duration_seconds`, `status`, `ends_at`
(running/ringing), `remaining_seconds` (paused), `sound`, `icon`,
`created_at`, `last_fired_key`.

Alarm: `id`, `name`, `enabled`, `time` (`HH:MM`), `date` (one-shot only,
optional), `repeat` (`once|daily|weekdays|weekends|custom`),
`weekdays` (custom only, 0=Mon..6=Sun), `timezone`, `sound`, `icon`,
`snooze_until`, `created_at`, `last_fired_key`.

Preset (quick timer): `id`, `name`, `duration_seconds`, `unit` (display
only: `s|min|h`), `sound`, `icon`, `enabled`, `order`. Clicking a preset
creates and starts a timer immediately; editing happens in the preset
manager in settings.

## Widget UI

Status colors (the three basic colors, single source of truth in
`package/contents/code/timers.js` as `COLOR_SUCCESS` / `COLOR_WARNING` /
`COLOR_ERROR`; QML references the names, never the hex values):

- **success** — `#6EE06E` (green): running timer, enabled/set alarm,
  green tray icon.
- **warning** — `#E6C229` (yellow): paused timer.
- **error** — `#EE5B5B` (red): ringing timer/alarm.

- Tray icon: author SVG (placeholder theme icon until delivered). The icon
  reflects state (active timer/alarm present); an active-count badge is
  optional later work — a plain overlay label in the compact
  representation, only if it stays legible at tray size.
- The plasmoid declares tray support correctly for Plasma 6:
  `"X-Plasma-NotificationAreaCategory": "Hardware"` in `metadata.json`
  (the original plan's `X-Plasma-NotificationArea` key is Plasma 5 style
  and wrong for Plasma 6). A plain panel widget works identically.
- Tooltip: next timer with countdown, next alarm, active counts.
- Popup: quick-timer chips on top; tabs **Timers** / **Alarms**; sorted by
  next firing (active before disabled; name/created-at sorts optional);
  finished timers clearly marked with restart/remove actions.
- Edit forms send structured values to the backend; the backend validates
  and parses durations, so parsing rules live in exactly one place.
- Settings sections: General (appearance/language), Backend (address,
  restart), Sounds (defaults for new items, volume, repeats, max ring
  time, fade-in + ramp time, per-default *Test*), Quick timers (preset
  manager: add/edit/reorder/enable/delete), Data (export/import).
- Strings: English source strings with a Polish table in widget JS,
  exactly like the sibling project.

## CLI

```bash
timers-and-alarms list
timers-and-alarms timer add 10m --name "Pasta"
timers-and-alarms timer add 90s
timers-and-alarms timer add 2h --sound bell
timers-and-alarms alarm add "2026-12-25 07:30" --name "Wake up"
timers-and-alarms alarm add 07:30 --repeat mon,tue,wed,thu,fri
timers-and-alarms pause <id>
timers-and-alarms resume <id>
timers-and-alarms extend <id> 5m
timers-and-alarms disable <id>
timers-and-alarms enable <id>
timers-and-alarms remove <id>
timers-and-alarms stop-sound
timers-and-alarms export settings.json
timers-and-alarms import settings.json
```

Duration grammar: `<number><unit>` with unit `s`, `m`, `h` (also combined
like `1h30m`), or a bare number meaning seconds in `timer add`; alarm
values are `HH:MM`, a bare hour `HH` (`12` = `12:00`, `24` = `00:00`), or
`YYYY-MM-DD HH:MM`. Timer/alarm `--name` is optional: an empty name is
replaced with a generated two-word name (see Data model). IDs may be given as an
unambiguous prefix. The CLI talks to the same HTTP API as the widget; if
the backend is down it says so and exits non-zero — there is no second,
file-only mode that could diverge.

## Import/export

Export file: `{"format": "timers-and-alarms", "version": 1, "state": {…},
"settings": {…}}` containing timers, alarms, presets and sound settings.
Import validates the whole document against the state's schema rules
before touching anything: a malformed file changes nothing. Replace mode
backs up the current state to `backups/` first; merge mode appends items
with freshly generated IDs (names/icons/sounds preserved).

## Repository layout (target)

```text
plasma6-timers-and-alarms/
├── README.md
├── CHANGELOG.md
├── LICENSE
├── install.sh
├── uninstall.sh
├── docs/
│   └── PROJECT.md
├── scripts/
│   └── dev.sh            # setup/test/lint/widget-test/widget-install
├── backend/
│   ├── pyproject.toml
│   └── timers_and_alarms/
│       ├── __main__.py   # CLI + serve entry point
│       ├── server.py     # HTTP JSON API
│       ├── scheduler.py  # tick loop, firing, missed events
│       ├── model.py      # timers/alarms/presets, extend suggestions, time normalization
│       ├── names.py      # generated two-word names (words/ lists)
│       ├── store.py      # atomic JSON state, backups, schema
│       ├── sound.py      # playback chain, volume, fade-in ramp
│       └── notify.py     # notify-send wrapper
├── backend/tests/
├── systemd/
│   └── timers-and-alarms.service
└── package/
    ├── metadata.json
    └── contents/
        ├── icons/        # tray icon + preset icons (author SVGs)
        ├── sounds/       # bundled .wav files
        ├── config/       # config.qml + main.xml (appearance only)
        └── ui/           # main.qml, representations, popup, settings
```

## Install and uninstall

`./install.sh`: checks for `kpackagetool6` and Python ≥ 3.11, installs the
backend/CLI to `~/.local/bin`, the unit to
`~/.config/systemd/user/timers-and-alarms.service`, runs
`systemctl --user daemon-reload`, enables and starts the service, then
installs or upgrades the widget (`kpackagetool6 -t Plasma/Applet -i|-u
package`). The plasmoid id is fixed at first publication and never changes:
`io.github.avaray.timersandalarms` (matching the sibling project's
`io.github.avaray.*` namespace).

`./uninstall.sh`: stops/disables the service, removes unit, backend/CLI
and the widget, and keeps user data by default (it asks / says so
explicitly).

## Testing

Unit tests (pytest, fake clock, no Plasma needed) cover the scheduler
matrix:

- restart of backend/`plasmashell` mid-countdown; logout/login;
- suspend before an alarm, wake after it (missed-event policies);
- several timers expiring in the same second;
- repeating alarm after extend/snooze; disabled → enabled alarm;
- paused timer surviving a reboot;
- malformed import file; missing/corrupt WAV (sound error isolation);
- system clock change; timer added via CLI visible in the widget and
  vice versa; extend-suggestion table boundaries.

Widget-side pure logic (duration formatting, sorting) gets headless
QML/JS tests like the sibling project. `plasmoidviewer -a package` is the
manual UI smoke test. (`plasmawindowed` from the original plan is a
Plasma 5 tool and is dropped.)

Every reliability bug found later gets a regression test before the fix
is called done.

## Roadmap

1. **Skeleton** (this state): corrected plan, minimal plasmoid that loads
   in `plasmoidviewer`, repo hygiene (license, changelog, gitignore).
2. **Backend core**: model/store/scheduler + HTTP API + CLI, unit tests.
3. **Widget popup**: tray icon/tooltip, quick timers, timer/alarm lists
   with pause/resume/toggle/delete.
4. **Edit flows**: timer/alarm editors, duplicate, add-time; sounds with
   Test buttons; notifications with Stop/extend actions.
5. **Settings**: sound defaults, preset manager, import/export.
6. **Hardening**: missed-event policies, DST/clock-change pass, installer
   polish, final reliability test matrix.

Author-supplied assets still needed (placeholders until then): tray icon
SVG, preset icon set, the remaining WAV sounds (`add.wav`, `delete.wav`
and `alarm.wav` already shipped). The license mirrors the
sibling project (MIT, © Dawid Wasowski) unless the author decides
otherwise.

## Corrections to the original quick plan

- **Rust → Python (stdlib only)**: sibling-proven pattern, no build step,
  same test tooling. `Cargo.toml`/`*.rs` layout replaced accordingly.
- **D-Bus → loopback HTTP JSON** on `127.0.0.1:8788`: QML cannot call
  D-Bus or spawn the CLI; polling a local API is proven in the sibling.
- **Notifications**: `notify-send --wait` instead of raw D-Bus signals
  (same user-visible result, stdlib only); actions handled in threads.
- **Metadata**: Plasma 6 tray key is `X-Plasma-NotificationAreaCategory`,
  not `X-Plasma-NotificationArea`. Plasmoid id fixed as
  `io.github.avaray.timersandalarms`; `plasmawindowed` dropped.
- **Fade-in**: implemented as a rendered gain ramp, because `paplay`
  cannot change volume mid-playback.
- **Alarm extend** defined via a `snooze_until` override so the regular
  schedule is provably untouched.
- **Missed-event policy** moved from "maybe later" into v1 settings
  (`immediate` default), with a bounded `last_events` record.
- **State**: one schema-versioned state document + separate settings
  document, atomic writes, rotating backups (last 10) — the plan's paths
  were right and are kept.
- **Auth**: loopback-only without a token in v1 (documented risk, same
  as the sibling); token hardening is future work, not silent.

