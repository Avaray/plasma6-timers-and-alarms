# ⏰ Timers and Alarms (KDE Plasma 6)

Multiple independent **timers** and **alarms** for KDE Plasma 6, built as a
panel/tray widget backed by a small local Python service running under
**systemd** (`systemd --user`, auto-started at login and restarted on
failure). The widget is only
an interface: timers and alarms live in the backend, so they keep working
when the popup is closed, `plasmashell` restarts, or the widget is removed
from the panel.

- **Timers**: many at once, named timers, pause/resume, reset, edit,
  duplicate, add time, per-timer sound.
- **Alarms**: one-shot (date + time) and repeating (daily, weekdays,
  weekends, custom weekdays), per-alarm sound, extend without touching the
  regular schedule.
- **Quick timers**: preset chips on top of the popup (1 min, 5 min, …),
  fully configurable in settings.
- **Terminal control**: the same backend serves a CLI, so widget and
  terminal always see one shared state.
- **One system notification** per firing, with *Stop* and extend actions
  scaled to the timer size — no second, widget-made notification.

Reliability is the main design goal: the backend is a `systemd --user`
service, persists state atomically, recomputes the next event from the
system clock on every tick, and reports events missed while the machine was
asleep. Full design: [docs/PROJECT.md](docs/PROJECT.md).

- Author: **Dawid Wasowski**
- Target: **KDE Plasma 6 or newer** (no Plasma 5 support)
- Status: backend, CLI and widget popup (lists, quick timers, editors,
  sound/preset/data settings) are working and reliability-hardened
  (DST/clock-change/restart test matrix); author-supplied icons and the
  remaining sounds are still pending (add/delete/alarm sounds shipped)
  (see the roadmap in `docs/PROJECT.md`)

## Install

Requirements: KDE Plasma 6, Python ≥ 3.11, `git`, `systemd` (user services).

```bash
curl -fsSL https://raw.githubusercontent.com/Avaray/plasma6-timers-and-alarms/main/scripts/bootstrap.sh | bash
```

This clones the repo to `~/PROJECTS/plasma6-timers-and-alarms` (an existing
clone is updated with `git pull --ff-only`), then runs `./install.sh` from
that tree. Prefer doing it manually?

```bash
git clone https://github.com/Avaray/plasma6-timers-and-alarms.git
cd plasma6-timers-and-alarms
./install.sh
```

`install.sh` installs the backend/CLI to `~/.local/bin`, the
`systemd --user` service, and the widget via `kpackagetool6`. Afterwards add
**Timers and Alarms** to a panel or enable it in the system tray entries.

For UI-only testing during development:

```bash
plasmoidviewer -a package
```

## Development

```bash
scripts/dev.sh test         # backend tests
scripts/dev.sh widget-test  # headless QML/JS tests
scripts/dev.sh lint         # static analysis
```

## Uninstall

```bash
./uninstall.sh
```

User data in `~/.config/timers-and-alarms` and
`~/.local/share/timers-and-alarms` is kept by default.

## Credits

- Tray icon: Stopwatch from [game-icons](https://game-icons.net/) by
  Delapouite, licensed under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/).
- Row action icons (shipped in the package, tinted with the theme text
  color): add/remove circle, pause and copy-all from Material
  Symbols/Icons by Google (Apache 2.0); heart and heart-plus-outline
  from Material Design Icons by Pictogrammers (Apache 2.0); cross
  (delete) from Maki by Mapbox (CC0); play from Ionicons (MIT); edit
  from Icon Park Solid by ByteDance (Apache 2.0); play-list-remove from
  Hugeicons (MIT); power from Meteor Icons by zkreations (MIT).

## License

MIT — see [LICENSE](LICENSE).
