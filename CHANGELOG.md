# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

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
