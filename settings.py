"""Reads secret settings, such as the database address."""

import os
import sys
from pathlib import Path

from dotenv import dotenv_values

ENV_FILE = Path(__file__).resolve().with_name(".env")


def read_settings(*names):
    """Read values from .env, or from the environment when there is no .env (GitHub)."""
    saved = dotenv_values(ENV_FILE)
    settings = {name: (saved.get(name) or os.getenv(name) or "").strip() for name in names}
    missing = [name for name in names if not settings[name]]
    if missing:
        sys.exit(f"No value found for {' or '.join(missing)}. Looked in {ENV_FILE}")
    return [settings[name] for name in names]
