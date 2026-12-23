"""Which Chromium the walk-through and the widget check start.

Playwright's default headless launch is the stripped-down headless shell, which runs a sandboxed
frame in the page's own process: a widget that loops freezes the whole page. The full Chromium
gives the frame a process of its own, as a learner's desktop browser does, so it is the one asked
for unless a Chromium is named.
"""

from __future__ import annotations

import os
from pathlib import Path

from cardinal.validation import walkthrough


class Playwright:
    """Stands in for Playwright: records what Chromium was asked to launch."""

    def __init__(self):
        self.launched = []
        self.chromium = self

        self.closed = False
        self.home_existed = None

    def launch(self, **kwargs):
        self.launched.append(kwargs)
        home = kwargs.get("env", {}).get("HOME")
        self.home_existed = home is not None and os.path.isdir(home)
        return self

    def close(self):
        self.closed = True


def launched(monkeypatch, named):
    monkeypatch.setattr(walkthrough, "_chromium", lambda: named)
    p = Playwright()
    assert walkthrough._launch(p, "/a/home") is p
    [kwargs] = p.launched
    return kwargs


def test_with_no_chromium_named_the_full_one_is_launched_not_the_headless_shell(monkeypatch):
    kwargs = launched(monkeypatch, None)
    assert kwargs["channel"] == "chromium" and "executable_path" not in kwargs


def test_a_named_chromium_is_launched_as_it_is(monkeypatch):
    kwargs = launched(monkeypatch, "/some/chromium")
    assert kwargs["executable_path"] == "/some/chromium" and "channel" not in kwargs


def test_the_browser_keeps_its_files_under_the_home_it_is_given(monkeypatch):
    # The full Chromium dies at start when it cannot make a folder for crash reports, as for a service user
    # with no home (`chrome_crashpad_handler: --database is required`).
    monkeypatch.setenv("HOME", "/does/not/exist")
    env = launched(monkeypatch, None)["env"]
    assert env["HOME"] == "/a/home"
    assert env["XDG_CONFIG_HOME"] == "/a/home/.config" and env["XDG_CACHE_HOME"] == "/a/home/.cache"
    assert env["PATH"] == os.environ["PATH"]  # everything else is as it was


def test_each_browser_gets_a_home_of_its_own_that_is_removed_after_it():
    p = Playwright()
    with walkthrough._browser(p) as browser:
        home = Path(p.launched[0]["env"]["HOME"])
        assert browser is p and p.home_existed and home.is_dir() and not p.closed
        (home / "a file").write_text("x")
    assert p.closed and not home.exists()
    with walkthrough._browser(p):
        assert p.launched[1]["env"]["HOME"] != str(home)
