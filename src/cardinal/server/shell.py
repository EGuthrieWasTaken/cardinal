"""The app shell: which files the service worker caches, and the version that names the cache.

The version is a hash of the cardinal version and of every shell file's path and bytes, so it
changes whenever any shipped file changes, and only then.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import version

#: Never part of the shell. Lessons come from the database; the rest is documentation.
EXCLUDED_TOP = {"lessons", "sw.js", "package.json"}
EXCLUDED_SUFFIXES = {".md"}
EXCLUDED_NAMES = {"LICENSE"}

PLACEHOLDER_VERSION = "__CARDINAL_VERSION__"
PLACEHOLDER_SHELL = "'__CARDINAL_SHELL__'"


class Shell:
    """Lists the shell files under a `web/` folder and renders the service worker for them."""

    def __init__(self, web: Path):
        self.web = Path(web)
        self._signature: tuple | None = None
        self._cached: tuple[str, list[str]] | None = None

    def _files(self) -> list[Path]:
        out = []
        for p in sorted(self.web.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(self.web)
            if rel.parts[0] in EXCLUDED_TOP or p.suffix in EXCLUDED_SUFFIXES or p.name in EXCLUDED_NAMES:
                continue
            out.append(p)
        return out

    def info(self) -> tuple[str, list[str]]:
        """(version, files): files as paths relative to the web folder, with `/` separators."""
        files = self._files()
        signature = tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in files) + (version(),)
        if signature != self._signature or self._cached is None:
            h = hashlib.sha256(version().encode())
            names = []
            for p in files:
                rel = p.relative_to(self.web).as_posix()
                names.append(rel)
                h.update(rel.encode() + b"\0" + p.read_bytes() + b"\0")
            self._signature, self._cached = signature, (h.hexdigest()[:12], names)
        return self._cached

    def service_worker(self) -> str:
        v, names = self.info()
        template = (self.web / "sw.js").read_text(encoding="utf-8")
        if PLACEHOLDER_VERSION not in template or PLACEHOLDER_SHELL not in template:
            raise RuntimeError("web/sw.js is missing its version or shell placeholders")
        return template.replace(PLACEHOLDER_VERSION, v).replace(PLACEHOLDER_SHELL, ", ".join(json.dumps(n) for n in names))
