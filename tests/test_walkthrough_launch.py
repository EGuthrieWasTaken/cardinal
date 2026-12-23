"""Which Chromium the walk-through and the widget check start.

Playwright's default headless launch is the stripped-down headless shell, which runs a sandboxed
frame in the page's own process: a widget that loops freezes the whole page. The full Chromium
gives the frame a process of its own, as a learner's desktop browser does, so it is the one asked
for unless a Chromium is named.
"""

from __future__ import annotations

from cardinal.validation import walkthrough


class Playwright:
    """Stands in for Playwright: records what Chromium was asked to launch."""

    def __init__(self):
        self.launched = []
        self.chromium = self

    def launch(self, **kwargs):
        self.launched.append(kwargs)
        return "a browser"


def launched(monkeypatch, named):
    monkeypatch.setattr(walkthrough, "_chromium", lambda: named)
    p = Playwright()
    assert walkthrough._launch(p) == "a browser"
    [kwargs] = p.launched
    return kwargs


def test_with_no_chromium_named_the_full_one_is_launched_not_the_headless_shell(monkeypatch):
    kwargs = launched(monkeypatch, None)
    assert kwargs["channel"] == "chromium" and "executable_path" not in kwargs


def test_a_named_chromium_is_launched_as_it_is(monkeypatch):
    kwargs = launched(monkeypatch, "/some/chromium")
    assert kwargs["executable_path"] == "/some/chromium" and "channel" not in kwargs
