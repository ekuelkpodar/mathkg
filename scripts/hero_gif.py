"""Record the README hero GIF: the migration map stepping through time."""

import io
import sys

from PIL import Image
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:4173/"
YEARS = list(range(1700, 1995, 15))

with sync_playwright() as p:
    browser = p.chromium.launch(
        channel="chrome", args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
    )
    page = browser.new_page(viewport={"width": 1200, "height": 720}, device_scale_factor=1)
    page.goto(BASE + "#/map?year=1700&span=40")
    page.wait_for_timeout(5000)
    frames = []
    for y in YEARS:
        page.evaluate(f"location.hash = '#/map?year={y}&span=40'")
        page.wait_for_timeout(700)
        frames.append(Image.open(io.BytesIO(page.screenshot())).convert("RGB"))
    browser.close()

pal = [
    f.resize((960, 576), Image.LANCZOS).quantize(colors=128, method=Image.Quantize.MEDIANCUT)
    for f in frames
]
durations = [450] * (len(pal) - 1) + [1800]
pal[0].save(
    "assets/hero-map.gif",
    save_all=True,
    append_images=pal[1:],
    duration=durations,
    loop=0,
    optimize=True,
)
print("frames", len(pal))
