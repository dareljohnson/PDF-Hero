"""Generate the PDFHero application icon set.

Draws the brand mark (a white document with a folded corner and an electric
bolt on an indigo-to-violet squircle) at high resolution and exports every
format the desktop builds need:

* ``pdfhero/assets/icon.png``       512 px master (Linux / docs)
* ``pdfhero/assets/icon_64.png``    64 px toolbar mark
* ``pdfhero/assets/icon_256.png``   256 px window / dialog icon
* ``pdfhero/assets/icon.ico``       Windows multi-size icon
* ``pdfhero/assets/icon.icns``      macOS icon (PNG-based ICNS container)

Usage::

    python scripts/make_icon.py
"""

from __future__ import annotations

import io
import struct
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "pdfhero" / "assets"

S = 2048  # working canvas (2x supersampling of the 1024 grid)
GRID = 1024


def _sc(*values: float) -> list[float]:
    """Scale 1024-grid coordinates to the working canvas."""
    return [v * S / GRID for v in values]


def _gradient(size: int, c0: tuple[int, int, int], c1: tuple[int, int, int]) -> Image.Image:
    """Diagonal (top-left -> bottom-right) linear gradient."""
    small = 256
    grad = Image.new("RGB", (small, small))
    px = grad.load()
    for y in range(small):
        for x in range(small):
            t = (x + y) / (2 * (small - 1))
            px[x, y] = tuple(round(a + (b - a) * t) for a, b in zip(c0, c1))
    return grad.resize((size, size), Image.Resampling.BICUBIC)


def _squircle_mask(size: int, inset: float, radius: float) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle([inset, inset, size - inset, size - inset], radius=radius, fill=255)
    return mask


def render_master() -> Image.Image:
    # --- Background: indigo -> violet squircle with a soft top-left glow ---
    bg = _gradient(S, (79, 70, 229), (124, 58, 237))  # #4F46E5 -> #7C3AED
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gx, gy = _sc(230, 150)
    gr = 520 * S / GRID
    gd.ellipse([gx - gr, gy - gr, gx + gr, gy + gr], fill=(165, 180, 252, 130))
    glow = glow.filter(ImageFilter.GaussianBlur(130 * S / GRID))
    bg = Image.alpha_composite(bg.convert("RGBA"), glow)

    # Soft shadow pool beneath the page for depth
    shade = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    sd.rounded_rectangle(_sc(286, 232, 730, 872), radius=44 * S / GRID, fill=(30, 27, 75, 120))
    shade = shade.filter(ImageFilter.GaussianBlur(30 * S / GRID))
    bg = Image.alpha_composite(bg, shade)

    # --- Page geometry (1024 grid) ---
    px0, py0, px1, py1 = 276, 170, 716, 838
    fold = 128  # size of the dog-ear cut
    radius = 40

    # Page mask: rounded rectangle minus the folded corner triangle.
    pmask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(pmask).rounded_rectangle(_sc(px0, py0, px1, py1), radius=radius * S / GRID, fill=255)
    cut = Image.new("L", (S, S), 0)
    ImageDraw.Draw(cut).polygon(
        _sc(px1 - fold - 2, py0 - 4, px1 + 4, py0 - 4, px1 + 4, py0 + fold + 2), fill=255
    )
    # Subtract cut from pmask
    pmask = Image.composite(Image.new("L", (S, S), 0), pmask, cut)

    # Subtle vertical paper tint (white -> #EEF0FF at the foot of the page)
    paper = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    pd = ImageDraw.Draw(paper)
    pd.rounded_rectangle(_sc(px0, py0, px1, py1), radius=radius * S / GRID, fill=(255, 255, 255, 255))
    bg.paste(paper, (0, 0), pmask)

    # Folded flap
    d = ImageDraw.Draw(bg)
    flap = [
        (px1 - fold, py0),
        (px1 - fold + 4, py0 + fold - 8),
        (px1 - 14, py0 + fold),
        (px1, py0 + fold),
        (px1, py0 + fold),
    ]
    d.polygon(_sc(px1 - fold, py0, px1 - 8, py0 + fold, px1 - fold, py0 + fold), fill=(196, 181, 253, 255))
    # Soft diagonal crease highlight on the flap
    d.line(_sc(px1 - fold + 8, py0 + fold - 6, px1 - 8, py0 + fold - 6), fill=(221, 214, 254, 255), width=int(6 * S / GRID))
    del flap

    # --- Electric bolt in brand gradient ---
    bolt_pts = [
        (556, 282),
        (392, 548),
        (486, 548),
        (438, 734),
        (648, 452),
        (544, 452),
        (622, 282),
    ]
    bolt_layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    bmask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(bmask).polygon(_sc(*[c for p in bolt_pts for c in p]), fill=255)
    # Rounded joins: dilate/erode trick with blur+threshold for a friendly finish
    bmask_soft = bmask.filter(ImageFilter.GaussianBlur(7 * S / GRID))
    bmask = bmask_soft.point(lambda v: 255 if v > 110 else 0)
    bolt_grad = _gradient(S, (67, 56, 202), (124, 58, 237)).convert("RGBA")
    bolt_layer.paste(bolt_grad, (0, 0), bmask)
    # Drop shadow under the bolt for lift
    bolt_shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    bolt_shadow.paste(Image.new("RGBA", (S, S), (49, 46, 129, 110)), (0, 0), bmask)
    bolt_shadow = bolt_shadow.filter(ImageFilter.GaussianBlur(9 * S / GRID))
    bg = Image.alpha_composite(bg, Image.composite(bolt_shadow, Image.new("RGBA", (S, S), (0, 0, 0, 0)), pmask))
    bg = Image.alpha_composite(bg, Image.composite(bolt_layer, Image.new("RGBA", (S, S), (0, 0, 0, 0)), pmask))

    # --- Text lines under the bolt: suggests a readable document ---
    line_layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ld = ImageDraw.Draw(line_layer)
    for (lx0, ly, lx1) in [(352, 760, 560), (352, 796, 500)]:
        ld.rounded_rectangle(_sc(lx0, ly, lx1, ly + 16), radius=8 * S / GRID, fill=(199, 210, 254, 235))
    bg = Image.alpha_composite(bg, line_layer)

    # --- Apply squircle mask ---
    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    smask = _squircle_mask(S, 0, 232 * S / GRID)
    out.paste(bg, (0, 0), smask)
    return out.resize((1024, 1024), Image.Resampling.LANCZOS)


def save_pngs(master: Image.Image) -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    master.resize((512, 512), Image.Resampling.LANCZOS).save(ASSETS / "icon.png")
    master.resize((256, 256), Image.Resampling.LANCZOS).save(ASSETS / "icon_256.png")
    master.resize((64, 64), Image.Resampling.LANCZOS).save(ASSETS / "icon_64.png")
    master.resize((1024, 1024), Image.Resampling.LANCZOS).save(ASSETS / "icon_1024.png")


def save_ico(master: Image.Image) -> None:
    sizes = [16, 24, 32, 48, 64, 128, 256]
    frames = [master.resize((s, s), Image.Resampling.LANCZOS) for s in sizes]
    frames[-1].save(ASSETS / "icon.ico", format="ICO", sizes=[(s, s) for s in sizes], append_images=frames[:-1])


def save_icns(master: Image.Image) -> None:
    """Write a PNG-based ICNS container (supported since macOS 10.7)."""
    entries = [
        (b"icp4", 16),
        (b"icp5", 32),
        (b"icp6", 64),
        (b"ic07", 128),
        (b"ic08", 256),
        (b"ic09", 512),
        (b"ic10", 1024),
        (b"ic11", 32),   # 16@2x
        (b"ic12", 64),   # 32@2x
        (b"ic13", 256),  # 128@2x
        (b"ic14", 512),  # 256@2x
    ]
    chunks: list[bytes] = []
    for kind, size in entries:
        buf = io.BytesIO()
        master.resize((size, size), Image.Resampling.LANCZOS).save(buf, format="PNG")
        data = buf.getvalue()
        chunks.append(kind + struct.pack(">I", len(data) + 8) + data)
    payload = b"".join(chunks)
    with open(ASSETS / "icon.icns", "wb") as fh:
        fh.write(b"icns" + struct.pack(">I", len(payload) + 8) + payload)


def main() -> None:
    master = render_master()
    save_pngs(master)
    save_ico(master)
    save_icns(master)
    print("Icons written to", ASSETS)


if __name__ == "__main__":
    main()
