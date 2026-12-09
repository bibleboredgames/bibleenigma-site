#!/usr/bin/env python3
"""Site color check (issue #6, HQ D-181).

Fails if:
  1. any site image holds a banned old green (#2E7A57, #2F7A55), or
  2. any site text file (CSS, HTML, SVG, ...) names a banned color, or
  3. an assets/site.css theme color differs from tests/expected-colors.json,
     which copies BibleDecoder src/ui/theme.ts. Update both together.

Usage: python3 tests/check_colors.py [site_root]   (default: the repo root)
Needs Pillow to read images (WebP, PNG, JPEG, GIF).
"""
import json
import re
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
TEXT_EXT = {".css", ".html", ".htm", ".svg", ".js", ".json", ".md", ".txt", ".xml", ".webmanifest"}
SKIP_DIRS = {".git", "node_modules", "tests"}


def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def site_files(root):
    for p in sorted(root.rglob("*")):
        if p.is_file() and not SKIP_DIRS.intersection(p.relative_to(root).parts):
            yield p


def count_banned_pixels(path, targets, tol):
    """Pixels within `tol` per channel of any target (lossy WebP shifts colors a little)."""
    im = Image.open(path)
    if getattr(im, "n_frames", 1) > 1:
        frames = range(im.n_frames)
    else:
        frames = [0]
    total = 0
    for f in frames:
        im.seek(f)
        rgba = im.convert("RGBA")
        for n, (r, g, b, a) in (rgba.getcolors(maxcolors=1 << 25) or []):
            if a == 0:
                continue
            for tr, tg, tb in targets:
                if abs(r - tr) <= tol and abs(g - tg) <= tol and abs(b - tb) <= tol:
                    total += n
                    break
    return total


def css_vars(css_text):
    """Custom properties declared in the first :root block, upper-cased hex values."""
    m = re.search(r":root\s*\{(.*?)\}", css_text, re.S)
    if not m:
        return {}
    body = re.sub(r"/\*.*?\*/", "", m.group(1), flags=re.S)
    return {k: v.strip().upper() for k, v in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", body)}


def main():
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE.parent
    spec = json.loads((HERE / "expected-colors.json").read_text())
    banned = spec["banned"]
    targets = [hex_to_rgb(c) for c in banned["colors"]]
    tol, max_px = banned["image_tolerance"], banned["image_max_pixels"]
    banned_re = re.compile("|".join(c.lstrip("#") for c in banned["colors"]), re.I)
    errors = []

    # 1 and 2: every image and text file on the site.
    images = 0
    for p in site_files(root):
        rel = p.relative_to(root)
        ext = p.suffix.lower()
        if ext in IMAGE_EXT:
            images += 1
            n = count_banned_pixels(p, targets, tol)
            status = "FAIL" if n > max_px else "ok"
            print(f"  [{status}] {rel}: {n} pixels near {', '.join(banned['colors'])}")
            if n > max_px:
                errors.append(f"{rel}: {n} pixels of the old green (limit {max_px})")
        elif ext in TEXT_EXT:
            for i, line in enumerate(p.read_text(errors="replace").splitlines(), 1):
                if banned_re.search(line):
                    errors.append(f"{rel}:{i}: names an old green: {line.strip()}")
    if images == 0:
        errors.append("no images found; is the site root right?")

    # 3: site.css theme colors match the game.
    css_path = root / "assets" / "site.css"
    found = css_vars(css_path.read_text())
    for var, want in spec["theme"].items():
        got = found.get(var)
        expected = want["value"].upper()
        if got is None:
            errors.append(f"assets/site.css: {var} is missing (game color {want['theme']} {expected})")
        elif got != expected:
            errors.append(f"assets/site.css: {var} is {got}, game color {want['theme']} is {expected}")
        else:
            print(f"  [ok] site.css {var} = {got} (theme.ts {want['theme']})")

    if errors:
        print("\nColor check FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1
    print("\nColor check passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
