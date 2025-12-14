#!/usr/bin/env python3
"""
Quick start script for Disappearing Text Writing Application.
This script checks dependencies and launches the app.
"""
import sys
import subprocess


def check_python_version():
    """Check if Python version is compatible."""
    if sys.version_info < (3, 8):
        print("❌ Python 3.8 or higher is required.")
        print(f"   Current version: {sys.version}")
        return False
    print(f"✅ Python version: {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")
    return True


def check_dependencies():
    """Check if required packages are installed."""
    try:
        import PyQt6
        print("✅ PyQt6 is installed")
        return True
    except ImportError:
        print("❌ PyQt6 is not installed")
        print("\nInstalling dependencies...")
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"])
            print("✅ Dependencies installed successfully")
            return True
        except subprocess.CalledProcessError:
            print("❌ Failed to install dependencies")
            print("   Please run: pip install -r requirements.txt")
            return False


def main():
    """Main function."""
    print("=" * 50)
    print("🔥 Disappearing Text Writing Application")
    print("=" * 50)
    print()
    
    # Check Python version
    if not check_python_version():
        sys.exit(1)
    
    # Check dependencies
    if not check_dependencies():
        sys.exit(1)
    
    print()
    print("🚀 Starting application...")
    print()
    
    # Import and run
    try:
        from main import main as app_main
        app_main()
    except Exception as e:
        print(f"❌ Error starting application: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
