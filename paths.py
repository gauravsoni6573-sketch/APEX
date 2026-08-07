"""
paths.py — Centralised path resolver for A.P.E.X.
==================================================
When running as a PyInstaller exe, data files (Progress.db) should
live in %APPDATA%\\APEX so they survive app updates and are per-user.
When running in development, they stay in the project folder.
"""

import os
import sys

def _get_data_dir() -> str:
    """Return the directory where user data (Progress.db) lives."""
    if getattr(sys, "frozen", False):
        # Running as a compiled PyInstaller exe
        data_dir = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "APEX")
    else:
        # Running from source — use project root
        data_dir = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(data_dir, exist_ok=True)
    return data_dir


def _get_resource_dir() -> str:
    """Return the directory where bundled assets (icon.png, etc.) live."""
    if getattr(sys, "frozen", False):
        # PyInstaller extracts files to sys._MEIPASS
        return sys._MEIPASS  # type: ignore[attr-defined]
    return os.path.dirname(os.path.abspath(__file__))


DATA_DIR     = _get_data_dir()
RESOURCE_DIR = _get_resource_dir()

DB_PATH      = os.path.join(DATA_DIR,     "Progress.db")
ICON_PATH    = os.path.join(RESOURCE_DIR, "icon.png")
MODELS_DIR   = os.path.join(DATA_DIR,     "models")
os.makedirs(MODELS_DIR, exist_ok=True)
