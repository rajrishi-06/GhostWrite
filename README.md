# GhostWrite

**A writing app that deletes your words if you stop typing.**

Stop for more than a few seconds and the page starts eating itself, one word
at a time, from the end backwards. Start typing again and it stops. That is
the whole idea.

![The GhostWrite editor](docs/images/editor-midnight.png)

---

## Why this exists

Most first drafts die the same way: you write a sentence, read it back, decide
it is not good enough, and rewrite it. Then you do it again. An hour later you
have one excellent paragraph and no draft.

The problem is not that you cannot write. It is that editing and drafting are
different jobs, and doing them at the same time means doing neither well.

GhostWrite makes the two incompatible. You cannot stop and reconsider, because
stopping costs you words. The internal critic goes quiet — not because you
talked it round, but because it does not have time. What is left is the part
of you that just writes.

It is a deliberately hostile tool for exactly one job: getting a bad first
draft out of your head and onto a page. Edit somewhere else.

---

## What it does

### The decay

A hairline bar under the header drains as your idle time runs out, shifting
green → amber → red. In the final seconds the words that are about to go
**glow red**, so you can see exactly what you are about to lose.

![Words glowing as the countdown runs out](docs/images/editor-warning.png)

Four decay modes:

| Mode | What vanishes |
|------|---------------|
| **Character** | One letter at a time. A slow, tense unravelling. |
| **Word** | Whole words. Fast enough to hurt, slow enough to chase. *(default)* |
| **Line** | Entire lines at once. Brutal. |
| **Fade** | Text dims to nothing before it is removed. The gentlest mode. |

Decay accelerates the longer you stall, so a long pause is unrecoverable in a
way a short one is not.

### Session goals

A timeout on its own is just a threat. A goal is a reason to keep going.

![Choosing a session goal](docs/images/session.png)

Set a word target or a time target. A ring in the header fills as you close
in. In **hardcore mode** you cannot save until you reach it — the constraint
that made this genre of app famous. There is always an escape hatch: abandon
the goal and your work unlocks immediately.

### Your work is not actually at risk

The app destroys text on purpose, so it is careful about everything else:

- **Rolling autosave** to a recovery snapshot every 30 seconds.
- **Crash recovery** — unsaved work from a previous run is offered back to you
  on the next launch.
- **Atomic writes** everywhere, so a crash mid-save cannot corrupt a file.
- **Panic save** (`Ctrl+S`) writes instantly and confirms with a toast that
  does not steal focus. Saving mid-sentence never costs you a word.

### Statistics that do not flatter you

![Statistics dashboard](docs/images/stats.png)

Every session is recorded: words written, words *lost* to decay, characters
typed, active writing time, real WPM, longest unbroken typing run, day streak.
The numbers separate what you actually typed from what survived — so the word
count never quietly drops when decay eats a paragraph.

### Five themes

![Paper theme](docs/images/editor-paper.png)

Midnight, Paper, Focus, Sepia, and a High Contrast option for low vision or
bright rooms. Themes apply to the whole app, dialogs included.

Also: a capped, centred text measure (~72 characters, the single biggest
legibility win available), adjustable line height, optional paragraph focus
that dims everything but the paragraph you are writing, and optional
typewriter scrolling that keeps the current line centred.

---

## Install and run

Requires Python 3.9 or newer.

```bash
git clone https://github.com/rajrishi-06/ghostwrite.git
cd ghostwrite
pip install -e .
ghostwrite
```

Or, without installing:

```bash
pip install -r requirements.txt
python main.py
```

If you would rather not touch a terminal at all, `python start.py` checks your
Python version, installs the dependency, and launches the app.

### Command line

```bash
ghostwrite                          # start empty
ghostwrite draft.md                 # open an existing file
ghostwrite --theme paper            # start with a theme
ghostwrite --timeout 3 --fullscreen # three seconds of mercy, no chrome
ghostwrite --verbose                # log to stderr
```

---

## Keyboard shortcuts

| Shortcut | Action |
|----------|--------|
| `Ctrl+S` | Save now |
| `Ctrl+Shift+S` | Save as… |
| `Ctrl+O` | Open a file |
| `Ctrl+E` | Export |
| `Ctrl+N` | New session |
| `Ctrl+G` | Set a session goal |
| `Ctrl+H` | Statistics |
| `Ctrl+,` | Preferences |
| `Ctrl+F` / `F11` | Distraction-free mode |
| `Ctrl+Shift+T` | Next theme |
| `Esc` | Leave distraction-free mode |
| `Ctrl+Q` | Quit |

---

## Settings

![Preferences](docs/images/settings.png)

Everything is adjustable from the preferences dialog (`Ctrl+,`) and applies
immediately — no restart. Settings are stored per user, outside the source
tree, so updating the app never touches them:

| Platform | Location |
|----------|----------|
| Linux | `~/.local/share/ghostwrite/` |
| macOS | `~/Library/Application Support/GhostWrite/` |
| Windows | `%APPDATA%\GhostWrite\` |

Saved writing goes to `~/Documents/GhostWrite/` with filenames derived from
your opening words, so `2026-08-17-1432-the-night-was-warm.md` is findable
later. Set `GHOSTWRITE_DATA_DIR` to relocate app data (portable installs, or
running two configurations side by side).

---

## How it works

```
app/
├── core/
│   ├── timer.py             DecayController — the countdown state machine
│   ├── deletion_engine.py   Cursor-based removal, four modes, fade + ember
│   ├── session_manager.py   Statistics and autosave scheduling
│   ├── goals.py             Session goals and hardcore mode
│   └── sound.py             Audio cues, synthesised at runtime
├── ui/
│   ├── main_window.py       Shortcuts, saving, recovery, lifecycle
│   ├── editor.py            Writing surface and chrome
│   ├── theme.py             Design tokens → application-wide stylesheet
│   ├── widgets.py           Decay bar, goal ring, sparkline, toasts
│   ├── settings_panel.py    Preferences
│   ├── session_dialog.py    Goal picker
│   └── stats_dialog.py      Statistics dashboard
└── utils/
    ├── paths.py             Per-platform data locations, legacy migration
    ├── config.py            Schema-validated settings
    ├── file_handler.py      Documents, snapshots, recovery
    ├── history.py           Session history store
    ├── coerce.py            Shared value parsing for hand-edited JSON
    └── atomic.py            Crash-safe writes
```

**The countdown** (`DecayController`) is a state machine driven by a monotonic
clock: `IDLE → SAFE → WARNING → DECAYING`. It measures real elapsed time
rather than accumulating per-tick increments, so a busy event loop — which is
exactly what fast typing produces — cannot make it run slow.

**The deletion engine** edits through a `QTextCursor`, touching only the span
being removed, and raises an `is_applying` flag around its own edits. That
flag is what lets the editor tell decay apart from typing; without it, the
engine's own writes look identical to a keystroke and decay cancels itself.

**Statistics** are split into monotonic counters (characters typed, runs
survived) and live readings (words on the page). Loss is the difference.

---

## Development

```bash
pip install -e ".[dev]"

QT_QPA_PLATFORM=offscreen pytest    # full suite, no display needed
ruff check . && ruff format --check .

QT_QPA_PLATFORM=offscreen python tools/screenshot.py docs/images
```

The screenshots in this README are generated from the real widget tree by
`tools/screenshot.py`, so they cannot drift away from what the app looks like.

CI runs the suite on Linux, macOS and Windows against Python 3.9 and 3.12.

---

## Known limits

- **Audio cues are off by default** and require a working audio backend.
  Where `QtMultimedia` or an output device is missing (servers, CI, minimal
  containers), the app stays silent rather than failing.
- **Undo is disabled by default.** That is the point, but you can turn it on
  in Preferences → Behaviour if you want a softer version of the tool.
- **Local storage is not encrypted.** Recovery snapshots are plain text in
  your user data directory.
- The distributed session history is capped at the most recent 500 sessions.

---

## Credits

Built with Python and PyQt6. Inspired by [The Most Dangerous Writing
App](https://www.squibler.io/dangerous-writing-prompt-app) and Flowstate, and
by the observation that constraints are more effective than willpower.

MIT licensed — see [LICENSE](LICENSE).

---

**Now go and write something bad.**
