"""Locations of files shared with the player (schemas and widget modules)."""

from __future__ import annotations

import os
from pathlib import Path


def repo_root() -> Path:
    """The checkout root (the folder that holds `schema/` and `web/`)."""
    env = os.environ.get("CARDINAL_ROOT")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2]


def schema_path() -> Path:
    return repo_root() / "schema" / "lesson.schema.json"


def widgets_dir() -> Path:
    env = os.environ.get("CARDINAL_WIDGETS_DIR")
    return Path(env) if env else repo_root() / "web" / "widgets"
