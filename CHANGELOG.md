# Changelog

## 1.0.0

The first release where the headline feature actually works.

### Fixed

- **Decay no longer cancels itself.** The engine called `setPlainText()` on
  every deletion step, which re-emitted `textChanged`; the editor read that as
  the user typing, so each run stopped after a single step and credited a
  "deletion avoided" the user had not earned. Four seconds of idling with a
  one-second timeout removed three words instead of emptying the page.
- **Word deletion no longer leaves a dangling space** behind every step.
- **Fade mode no longer destroys the theme.** It replaced the widget's entire
  stylesheet, permanently wiping padding, font size and selection colours; it
  now uses character formats and is fully reversible.
- **The countdown no longer drifts.** It accumulated `elapsed += 0.1` per
  tick, which ran slow exactly when the event loop was busy — that is, while
  typing fast. It now measures a monotonic clock.
- **The timeout signal fires once** instead of ten times a second, forever.
- **A custom inactivity timeout is no longer overwritten at startup.**
  Inserting the custom entry shifted the combo box's index, which emitted
  `currentIndexChanged` and wrote the neighbouring preset back to disk.
- **Re-theming no longer shrinks your prose.** A blanket `font-size` rule in
  the stylesheet also matched the writing surface and beat the font set in
  code.
- **The header no longer overflows** into an unreachable `»` chevron at the
  default window size, hiding the save button.
- **Settings no longer require a restart.** The "Warning Time" control was
  hard-coded to 2 and never persisted anywhere.
- Statistics no longer fall when decay eats a paragraph: what you typed is now
  tracked separately from what survives.
- Opening a dialog no longer costs you a paragraph — decay pauses while a
  modal is open.
- **Boolean settings edited by hand are read correctly.** Coercion used
  `bool(value)`, so `"false"`, `"no"`, `"off"` and `"0"` all evaluated to
  `True` — turning a setting off by hand turned it on. The same bug read
  `goal_met` back out of session history inverted.
- The save toast no longer reconnects its animation signal on every
  dismissal, which could fire the hide handler more than once when one
  toast interrupted another mid-fade.

### Added

- **Session goals**: word or time targets with a progress ring, plus an
  optional hardcore mode that withholds saving until the goal is met.
- **Ember preview**: the words about to be eaten glow red first.
- **Decay bar**: a draining hairline indicator replacing a countdown number
  that changed ten times a second.
- **Crash recovery**: unsaved work is offered back on the next launch.
- **Statistics dashboard** (`Ctrl+H`) with lifetime totals, a 14-day chart and
  recent sessions — the session log used to be discarded at exit.
- **Audio cues**, synthesised at runtime from the standard library. The 0.x
  `sound_enabled` setting was wired to `pass`.
- **Two new themes** (Sepia, High Contrast) and a token-based theme system
  applied application-wide, so dialogs are themed too.
- **Reading aids**: capped and centred text measure, adjustable line height,
  paragraph focus, typewriter scrolling.
- Open, Save As and Export; a command-line interface; content-derived
  filenames.
- Decay acceleration, a configurable grace period, and non-blocking toasts in
  place of modal save confirmations.
- A headless test suite, `ruff` linting, and CI across Linux, macOS and
  Windows on Python 3.9 and 3.12.

### Changed

- Settings, history and snapshots move from the working directory to a
  per-platform user data directory. Existing data is migrated once on first
  launch.
- All persistent writes are atomic; settings are schema-validated and clamped
  rather than trusted.
- Saved writing defaults to `~/Documents/GhostWrite/` in Markdown.
- Diagnostics go to a size-capped log file instead of `print()`.
- Packaged with `pyproject.toml` and a `ghostwrite` console entry point.

### Removed

- Claims in the README for features that did not exist: encrypted local
  storage, working sound effects, cross-platform test coverage, and persisted
  session statistics.
