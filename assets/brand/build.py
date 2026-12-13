"""Builds every ORBIT brand file from two sources of truth:
the eccentric-O geometry below and source/wordmark-master.svg (Archivo wght 620 wdth 118, outlined, OFL).

Run: python3 assets/brand/build.py   (PNGs need google-chrome; ICO needs ImageMagick)
"""

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).parent
PNG = HERE / "png"

VOID = "#0B0C0E"  # ground, ink
BONE = "#F1F1EC"  # text on dark
LIME = "#C6F432"  # Periélio: the one signal colour

# Eccentric O on a 100-unit grid: outer R 50; counter r 28, centre pushed 12 units at 45° up-right.
# The favicon cut uses r 24 so the thin wall stays >= 1.5 px at 16 px.
def ring(cx, cy, R, r_ratio=0.56, d_ratio=0.24):
    r, off = R * r_ratio, R * d_ratio / 2**0.5
    ix, iy = cx + off, cy - off
    return (
        f"M{cx - R:.3f} {cy:.3f}a{R:.3f} {R:.3f} 0 1 0 {2 * R:.3f} 0a{R:.3f} {R:.3f} 0 1 0 {-2 * R:.3f} 0Z"
        f"M{ix - r:.3f} {iy:.3f}a{r:.3f} {r:.3f} 0 1 0 {2 * r:.3f} 0a{r:.3f} {r:.3f} 0 1 0 {-2 * r:.3f} 0Z"
    )


# Wordmark: split the outlined master into the O (two subpaths left of x=140) and RBIT.
_master = (HERE / "source/wordmark-master.svg").read_text()
_subpaths = re.findall(r"M[^M]+", re.search(r' d="([^"]+)"', _master).group(1))
O_D = "".join(s for s in _subpaths if float(s[1:].split()[0]) < 140)
RBIT_D = "".join(s for s in _subpaths if float(s[1:].split()[0]) >= 140)
WM_BOX = (23.0, -2.0, 543.084, 104.0)  # x, y, w, h of the wordmark ink


def svg(view, body, title="ORBIT"):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}" role="img" aria-label="{title}">'
        f"<title>{title}</title>{body}</svg>\n"
    )


def wordmark(letters, o, pad=0):
    x, y, w, h = WM_BOX
    return svg(
        f"{x - pad} {y - pad} {w + 2 * pad} {h + 2 * pad}",
        f'<path fill="{o}" d="{O_D}"/><path fill="{letters}" d="{RBIT_D}"/>',
    )


def vertical(letters, o_sym, o_word):
    # Symbol diameter = 1.6 cap heights, gap = 0.6 cap height, centred over the wordmark.
    x, y, w, h = WM_BOX
    D, gap = 160, 60
    cx = x + w / 2
    sym = f'<path fill="{o_sym}" fill-rule="evenodd" d="{ring(cx, -gap - D / 2, D / 2)}"/>'
    word = f'<path fill="{o_word}" d="{O_D}"/><path fill="{letters}" d="{RBIT_D}"/>'
    top = -gap - D
    return svg(f"{x} {top} {w} {102 - top}", sym + word)


def symbol(fill, small=False):
    r_ratio = 0.48 if small else 0.56
    return svg("0 0 100 100", f'<path fill="{fill}" fill-rule="evenodd" d="{ring(50, 50, 50, r_ratio)}"/>')


def tile(size, rx, diameter, small=False):
    r_ratio = 0.48 if small else 0.56
    c = size / 2
    # Optical correction: the heavy wall sits lower-left, so the ring is nudged up-right.
    cx, cy = c + size * 0.012, c - size * 0.016
    return svg(
        f"0 0 {size} {size}",
        f'<rect width="{size}" height="{size}" rx="{rx}" fill="{VOID}"/>'
        f'<path fill="{LIME}" fill-rule="evenodd" d="{ring(cx, cy, diameter / 2, r_ratio)}"/>',
    )


FILES = {
    # Logo (wordmark with the eccentric O = primary logo, horizontal)
    "orbit-logo.svg": wordmark(VOID, VOID),
    "orbit-logo-light.svg": wordmark(VOID, VOID),
    "orbit-logo-dark.svg": wordmark(BONE, LIME),
    "orbit-logo-mono.svg": wordmark("currentColor", "currentColor"),
    "orbit-wordmark.svg": wordmark(VOID, VOID),
    "orbit-logo-vertical-light.svg": vertical(VOID, VOID, VOID),
    "orbit-logo-vertical-dark.svg": vertical(BONE, LIME, BONE),
    # Symbol
    "orbit-symbol.svg": symbol(VOID),
    "orbit-symbol-dark.svg": symbol(LIME),
    "orbit-symbol-mono.svg": symbol("currentColor"),
    "orbit-symbol-small.svg": symbol(VOID, small=True),
    # Icons
    "orbit-icon.svg": tile(512, 116, 284),
    "favicon.svg": tile(32, 8, 24, small=True),
}

# name, source svg, width, height, background
RASTERS = [
    ("orbit-logo-dark-2400.png", "orbit-logo-dark.svg", 2400, 460, None),
    ("orbit-logo-light-2400.png", "orbit-logo-light.svg", 2400, 460, None),
    ("orbit-logo-vertical-dark-1600.png", "orbit-logo-vertical-dark.svg", 1600, 950, None),
    ("orbit-logo-vertical-light-1600.png", "orbit-logo-vertical-light.svg", 1600, 950, None),
    ("orbit-symbol-1024.png", "orbit-symbol.svg", 1024, 1024, None),
    ("orbit-symbol-dark-1024.png", "orbit-symbol-dark.svg", 1024, 1024, None),
    ("orbit-icon-1024.png", "orbit-icon.svg", 1024, 1024, None),
    ("orbit-icon-512.png", "orbit-icon.svg", 512, 512, None),
    ("orbit-icon-192.png", "orbit-icon.svg", 192, 192, None),
    ("apple-touch-icon.png", "orbit-icon.svg", 180, 180, None),
    ("favicon-48.png", "favicon.svg", 48, 48, None),
    ("favicon-32.png", "favicon.svg", 32, 32, None),
    ("favicon-16.png", "favicon.svg", 16, 16, None),
]


def rasterize():
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    if not chrome:
        print("skip PNG: no chrome")
        return
    PNG.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for name, src, w, h, _ in RASTERS:
            page = Path(tmp) / "p.html"
            page.write_text(
                f'<html><body style="margin:0;background:transparent">'
                f'<img src="{(HERE / src).as_uri()}" style="width:{w}px;height:{h}px;object-fit:contain;display:block">'
                f"</body></html>"
            )
            subprocess.run(
                [chrome, "--headless", "--disable-gpu", "--hide-scrollbars",
                 "--default-background-color=00000000", f"--window-size={w},{h}",
                 f"--screenshot={PNG / name}", page.as_uri()],
                check=True, capture_output=True,
            )
    if shutil.which("magick"):
        subprocess.run(["magick", *(str(PNG / f"favicon-{s}.png") for s in (16, 32, 48)),
                        str(HERE / "favicon.ico")], check=True)


if __name__ == "__main__":
    assert O_D and RBIT_D, "wordmark master split failed"
    for name, body in FILES.items():
        (HERE / name).write_text(body)
    rasterize()
    print(f"{len(FILES)} SVG, {len(RASTERS)} PNG -> {HERE}")
