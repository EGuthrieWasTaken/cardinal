"""Render the app icons (web/icons/*.png) from the one design below, using headless Chromium.

Run after changing the design:  python3 tools/make_icons.py
The PNGs are committed, so installing cardinal needs no build step and no browser.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "web" / "icons"

BLUE = "#0a5cff"
PALE = "#c9dbff"
RED = "#e6261f"


def svg(*, rounded: bool, glyph_scale: float, size: int = 512) -> str:
    """The icon on a `size` canvas. `rounded` draws the app tile; otherwise it is full-bleed
    (maskable icons and the iOS touch icon are cropped to a shape by the system)."""
    radius = 112 if rounded else 0
    s = glyph_scale
    # Two cards, the front one with a slider and a red handle: "something to poke".
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 512 512">
  <rect width="512" height="512" rx="{radius}" fill="{BLUE}"/>
  <g transform="translate(256 256) scale({s}) translate(-256 -256)">
    <g transform="rotate(-9 256 262)">
      <rect x="132" y="104" width="248" height="320" rx="30" fill="{PALE}"/>
    </g>
    <g transform="rotate(5 256 262)">
      <rect x="132" y="92" width="248" height="320" rx="30" fill="#ffffff"/>
      <rect x="176" y="150" width="160" height="22" rx="11" fill="{PALE}"/>
      <rect x="176" y="196" width="112" height="22" rx="11" fill="{PALE}"/>
      <rect x="176" y="316" width="160" height="14" rx="7" fill="{PALE}"/>
      <circle cx="258" cy="323" r="30" fill="{RED}" stroke="#ffffff" stroke-width="8"/>
    </g>
  </g>
</svg>
"""


FILES = {
    # name: (pixel size, rounded tile, glyph scale)
    "icon-192.png": (192, True, 1.0),
    "icon-512.png": (512, True, 1.0),
    # Maskable icons keep the glyph inside the central 80% safe circle.
    "icon-maskable-192.png": (192, False, 0.85),
    "icon-maskable-512.png": (512, False, 0.85),
    "apple-touch-icon.png": (180, False, 0.95),
}


def main() -> int:
    from playwright.sync_api import sync_playwright

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "icon.svg").write_text(svg(rounded=True, glyph_scale=1.0), encoding="utf-8")
    exe = Path("/opt/pw-browsers/chromium")
    with sync_playwright() as p:
        kwargs = {"args": ["--no-sandbox"]}
        if exe.exists():
            kwargs["executable_path"] = str(exe)
        browser = p.chromium.launch(**kwargs)
        for name, (px, rounded, scale) in FILES.items():
            page = browser.new_page(viewport={"width": px, "height": px})
            page.set_content(
                f"<style>html,body{{margin:0;background:transparent}}svg{{display:block}}</style>"
                + svg(rounded=rounded, glyph_scale=scale, size=px)
            )
            page.screenshot(path=str(OUT / name), omit_background=True, clip={"x": 0, "y": 0, "width": px, "height": px})
            page.close()
            print(f"wrote {OUT / name}")
        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
