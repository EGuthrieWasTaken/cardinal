"""The cardinal study server: player, lessons, progress and (from M2) MCP on one port."""

from __future__ import annotations

from importlib import metadata


def version() -> str:
    try:
        return metadata.version("cardinal")
    except metadata.PackageNotFoundError:  # running from a plain checkout
        return "0.0.0+checkout"
