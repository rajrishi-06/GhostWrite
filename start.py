#!/usr/bin/env python3
"""Double-click launcher for GhostWrite.

Checks the Python version, installs PyQt6 if it is missing, then starts the
app. Developers should prefer ``pip install -e .`` followed by the
``ghostwrite`` command; this exists for writers who just want to run the
thing without first learning what a virtualenv is.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

MINIMUM_PYTHON = (3, 9)


def check_python_version() -> bool:
    """Report whether this interpreter is new enough."""
    if sys.version_info < MINIMUM_PYTHON:
        required = ".".join(str(part) for part in MINIMUM_PYTHON)
        print(f"[x] Python {required} or newer is required.")
        print(f"    This is Python {sys.version.split()[0]}.")
        return False

    print(f"[ok] Python {sys.version.split()[0]}")
    return True


def check_dependencies() -> bool:
    """Ensure PyQt6 is importable, installing it if necessary."""
    if importlib.util.find_spec("PyQt6") is not None:
        print("[ok] PyQt6 is installed")
        return True

    print("[..] PyQt6 is missing; installing it now")
    requirements = Path(__file__).parent / "requirements.txt"
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", str(requirements)])
    except (subprocess.CalledProcessError, OSError) as error:
        print(f"[x] Automatic install failed: {error}")
        print("    Run this yourself:  pip install -r requirements.txt")
        return False

    print("[ok] Dependencies installed")
    return True


def main() -> int:
    """Check the environment, then hand off to the app."""
    print("GhostWrite - write or vanish")
    print("-" * 32)

    if not check_python_version() or not check_dependencies():
        return 1

    print("[..] Starting\n")
    try:
        from main import main as run_app
    except ImportError as error:
        print(f"[x] Could not import the application: {error}")
        return 1

    return run_app()


if __name__ == "__main__":
    sys.exit(main())
