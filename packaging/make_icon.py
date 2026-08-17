"""Regenerate assets/icons/stc.ico from the supplied logo PNG.

    python packaging/make_icon.py

The `.ico` is committed, so this only needs running when the logo changes. It
exists so that icon is reproducible rather than a binary someone once made in a
tool nobody remembers.

Windows picks a different size from the file depending on where the icon is
shown — 16px in the title bar, 32px in the taskbar, 256px in a large-icon
folder view. A single-size icon gets scaled by the shell and looks it, which is
why every common size is written.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets" / "icons" / "stc.png"
TARGET = ROOT / "assets" / "icons" / "stc.ico"

SIZES = (16, 24, 32, 48, 64, 128, 256)


def main() -> int:
    try:
        from PIL import Image
    except ImportError:
        print("Pillow is required: pip install pillow", file=sys.stderr)
        return 1

    if not SOURCE.exists():
        print(f"Missing source image: {SOURCE}", file=sys.stderr)
        return 1

    image = Image.open(SOURCE).convert("RGBA")

    # An ICO frame must be square. Padding on a transparent canvas preserves the
    # logo's proportions; stretching it to fit would not.
    if image.width != image.height:
        side = max(image.size)
        canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        canvas.paste(image, ((side - image.width) // 2, (side - image.height) // 2))
        image = canvas

    image.save(TARGET, format="ICO", sizes=[(s, s) for s in SIZES])
    print(f"Wrote {TARGET} ({', '.join(f'{s}px' for s in SIZES)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
