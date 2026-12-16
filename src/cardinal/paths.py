"""Locations of files shared with the player (schemas and widget modules).

In a checkout the files live in `web/` and `schema/` at the repository root. In an installed
package the same folders are bundled under `cardinal/_assets/` (copied there when the wheel
is built), so every function below works in both places.
"""

from __future__ import annotations

import os
from pathlib import Path


def repo_root() -> Path:
    """The folder that holds `schema/` and `web/`: the checkout, or the package's bundled copy."""
    env = os.environ.get("CARDINAL_ROOT")
    if env:
        return Path(env)
    checkout = Path(__file__).resolve().parents[2]
    if (checkout / "web" / "index.html").is_file():
        return checkout
    return Path(__file__).resolve().parent / "_assets"


def web_dir() -> Path:
    return repo_root() / "web"


def schema_path() -> Path:
    return repo_root() / "schema" / "lesson.schema.json"


def widgets_dir() -> Path:
    env = os.environ.get("CARDINAL_WIDGETS_DIR")
    return Path(env) if env else repo_root() / "web" / "widgets"


def bundled_lessons_dir() -> Path:
    """The lessons that ship with cardinal (imported on request with `cardinal import --bundled`)."""
    return web_dir() / "lessons"
