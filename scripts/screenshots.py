"""Smoke-test every view of the built site and save screenshots (README + launch posts).

    python scripts/screenshots.py [base_url]   # default http://localhost:4173/

Uses the locally installed Chrome through Playwright (no browser download). Exits non-zero if
any view logs a page error or a console error.
"""

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:4173/"
OUT = Path("assets/screenshots")
VIEWS = [
    ("story", "#/", 2500),
    ("tree", "#/tree?focus=Q41585", 3500),
    ("connect", "#/connect?a=Q17714&b=Q83163", 3000),
    ("tree-radial", "#/tree?focus=Q6722&layout=radial", 3500),
    ("network", "#/network", 6000),
    ("network-focus", "#/network?focus=Q41585&color=century", 6000),
    ("map", "#/map?year=1900&span=40", 6000),
    ("person", "#/person/Q7099", 3000),
    ("fame", "#/fame", 3000),
    ("ask", "#/ask", 2500),
    ("about", "#/about", 1500),
    ("disciplines", "#/disciplines", 2000),
]


def scroll_through(page) -> None:
    """Scroll to the bottom in steps so reveal-on-scroll sections render, then back to top."""
    height = page.evaluate("document.body.scrollHeight")
    for y in range(0, height, 600):
        page.evaluate(f"window.scrollTo(0, {y})")
        page.wait_for_timeout(250)
    page.wait_for_timeout(1200)
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(300)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    problems: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel="chrome", args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
        )
        for theme in ("light", "dark"):
            ctx = browser.new_context(
                viewport={"width": 1440, "height": 900}, device_scale_factor=2, color_scheme=theme
            )
            for name, frag, wait in VIEWS:
                if theme == "dark" and name not in ("story", "network", "person", "map"):
                    continue
                page = ctx.new_page()
                page.on("pageerror", lambda e, n=name: problems.append(f"{n}: pageerror {e}"))
                page.on(
                    "console",
                    lambda m, n=name: (
                        m.type == "error" and problems.append(f"{n}: console {m.text}")
                    ),
                )
                page.goto(BASE + frag)
                page.wait_for_timeout(wait)
                scroll_through(page)
                suffix = "" if theme == "light" else "-dark"
                page.screenshot(
                    path=OUT / f"{name}{suffix}.png",
                    full_page=name in ("story", "person", "about", "ask", "fame", "disciplines"),
                )
                print("shot", name + suffix)
                page.close()
            ctx.close()
        mob = browser.new_context(
            viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True
        )
        page = mob.new_page()
        page.goto(BASE + "#/")
        page.wait_for_timeout(2500)
        page.screenshot(path=OUT / "story-mobile.png")
        page.goto(BASE + "#/person/Q6722")
        page.wait_for_timeout(2500)
        page.screenshot(path=OUT / "person-mobile.png", full_page=True)
        browser.close()
    for pr in problems:
        print("PROBLEM", pr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
