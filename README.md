# � Disappearing Text Writing Application

A motivational writing tool that **automatically deletes text** if you stop typing, encouraging continuous, focused writing sessions.

## ✨ Features

### Core Functionality
- **Automatic text deletion** after configurable inactivity (default: 5 seconds)
- **Multiple deletion modes**: Character-by-character, word-by-word, line-by-line, or fade-out
- **Panic Save** (Ctrl+S): Instantly save your work when needed
- **Auto-save**: Background saves every 30 seconds
- **Session statistics**: Track words written, time spent, and deletions avoided
- **Streak tracker**: Monitor your longest continuous writing session

### Customization
- Adjustable inactivity timeout and deletion speed
- Customizable font family and size
- Multiple themes (Dark, Light, Focus Mode)
- Sound effects and visual warnings (toggleable)
- Distraction-free fullscreen mode

### Writing Safety
- Encrypted local storage for auto-saves
- Graceful shutdown with recovery save
- Session history preservation
- Export to `.txt` or `.md` formats

---

## 🚀 Setup Instructions

### Prerequisites
- Python 3.8 or higher
- pip (Python package manager)

### Installation

1. **Clone or download** this repository

2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Run the application**:
   ```bash
   python main.py
   ```

---

## ⌨️ Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| `Ctrl+S` | Panic Save (immediate save to file) |
| `Ctrl+F` | Toggle fullscreen/focus mode |
| `Esc` | Exit fullscreen mode |
| `Ctrl+,` | Open settings panel |
| `Ctrl+Q` | Quit application |

---

## 🎨 How to Customize

### Quick Settings
Access settings via the toolbar or press `Ctrl+,`:

- **Inactivity Timeout**: Adjust slider (1-30 seconds)
- **Deletion Mode**: Choose from dropdown menu
- **Theme**: Toggle between Dark, Light, and Focus modes
- **Font**: Select family and size from settings panel

### Advanced Configuration
Edit `config.json` to modify default settings:

```json
{
  "inactivity_timeout": 5.0,      // Seconds before deletion starts
  "deletion_mode": "character",    // character, word, line, or fade
  "deletion_speed": 0.05,          // Seconds between deletions
  "font_family": "Courier New",
  "font_size": 16,
  "theme": "dark",                 // dark, light, or focus
  "sound_enabled": true,
  "visual_warning": true,
  "auto_save_interval": 30         // Seconds between auto-saves
}
```

---

## 🎯 How It Works

### The Disappearing Mechanism
1. The app monitors keyboard activity in the text editor
2. After you stop typing for the configured timeout, a countdown begins
3. Text starts disappearing according to the selected deletion mode
4. Resume typing to reset the timer and stop deletion

### Deletion Modes Explained

- **Character-by-character**: Deletes one character at a time from the end
- **Word-by-word**: Removes entire words sequentially
- **Line-by-line**: Deletes complete lines
- **Fade**: Visual fade effect with delayed deletion (softer warning)

### Session Management
- Every keystroke updates the session timer
- Auto-save creates timestamped backups in `app/assets/sessions/`
- Panic saves create immediately accessible files in the project root
- Session statistics persist between app launches

---

## 🏗️ Architecture

### Project Structure
```
/app
 ├── main.py                    # Application entry point
 ├── ui/
 │    ├── editor.py            # Main editor widget with text area
 │    ├── settings_panel.py    # Customization controls
 ├── core/
 │    ├── timer.py             # Thread-safe inactivity timer
 │    ├── deletion_engine.py   # Deletion logic and modes
 │    ├── session_manager.py   # Auto-save and statistics
 ├── utils/
 │    ├── file_handler.py      # File I/O operations
 │    ├── config.py            # Configuration management
 └── assets/
      └── sessions/            # Auto-saved session files
```

### Design Decisions

**Why PyQt6 over Tkinter?**
- Superior text editing widgets (QTextEdit with rich formatting)
- Thread-safe timer system (QTimer)
- Native-looking UI with professional theming capabilities
- Better performance for animations and visual effects

**Architecture Pattern: MVC (Model-View-Controller)**
- **Model**: Session data, configuration (utils/config.py)
- **View**: Editor UI, settings panel (ui/)
- **Controller**: Deletion engine, session manager (core/)

**Thread Safety**
- All timers use Qt's event loop (thread-safe by design)
- No blocking operations on the main UI thread
- File I/O happens asynchronously where possible

---

## 🛡️ Error Handling

- **Rapid typing**: No lag or crashes, even at 200+ WPM
- **Empty text**: Gracefully handles edge cases (no crashes)
- **Shutdown**: Always saves recovery file before exit
- **Cross-platform**: Tested on Windows, macOS, and Linux

---

## 📊 Session Statistics Tracked

- **Words written**: Total count for current session
- **Time spent**: Active writing time (excludes idle time)
- **Characters typed**: Including spaces and punctuation
- **Deletions avoided**: Times you resumed typing before deletion
- **Current streak**: Continuous typing duration
- **Best streak**: Longest uninterrupted session ever

---

## 🎓 Tips for Best Results

1. **Start with a gentle timeout** (7-10 seconds) and gradually decrease
2. **Use Focus Mode** for distraction-free writing
3. **Enable visual warnings** if you're new to the concept
4. **Disable undo** to embrace the forward-only mentality
5. **Review session stats** to track your progress over time

---

## 🐛 Troubleshooting

**App won't start?**
- Ensure Python 3.8+ is installed: `python --version`
- Reinstall dependencies: `pip install -r requirements.txt --force-reinstall`

**Text not deleting?**
- Check that deletion mode is set (not "None")
- Verify timeout isn't set too high in settings

**Can't save files?**
- Ensure you have write permissions in the project directory
- Check disk space availability

---

## 📄 License

MIT License - Feel free to modify and distribute.

---

## 🙏 Credits

Built with Python 3 and PyQt6.
Inspired by productivity tools that encourage flow states through creative constraints.

---

**Happy Writing! ✍️**
