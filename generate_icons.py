#!/usr/bin/env python3
"""Generate crisp, vibrant neon-cyberpunk dual-surface icons (.ico + .png)
for both the Windows Tray/Window app and the Chrome/Edge MV3 Extension.
"""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw


def draw_bridge_icon(size: int) -> Image.Image:
    """Render a crisp, high-contrast Control Division Hybrid Bridge emblem."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    pad = max(1, int(size * 0.06))
    radius = max(3, int(size * 0.22))

    # Deep navy rounded background with electric cyan rim
    d.rounded_rectangle(
        [pad, pad, size - pad - 1, size - pad - 1],
        radius=radius,
        fill=(11, 16, 32, 255),
        outline=(0, 229, 255, 255),
        width=max(1, int(size * 0.055)),
    )

    # Inner glowing indigo accent ring
    in_pad = max(2, int(size * 0.16))
    d.rounded_rectangle(
        [in_pad, in_pad, size - in_pad - 1, size - in_pad - 1],
        radius=max(2, int(radius * 0.65)),
        fill=(19, 27, 46, 255),
        outline=(99, 102, 241, 220),
        width=max(1, int(size * 0.025)),
    )

    # Stylized envelope silhouette (cyan)
    ex0, ey0 = int(size * 0.24), int(size * 0.32)
    ex1, ey1 = int(size * 0.76), int(size * 0.68)
    lw = max(1, int(size * 0.05))
    d.rounded_rectangle(
        [ex0, ey0, ex1, ey1],
        radius=max(1, int(size * 0.06)),
        fill=(15, 23, 42, 255),
        outline=(0, 229, 255, 255),
        width=lw,
    )
    # Envelope flap V
    mx, my = size // 2, int(size * 0.52)
    d.line([(ex0 + lw, ey0 + lw), (mx, my), (ex1 - lw, ey0 + lw)], fill=(0, 229, 255, 255), width=lw)

    # Live emerald bolt/signal dot in top-right corner
    dot_r = max(2, int(size * 0.11))
    cx, cy = int(size * 0.77), int(size * 0.25)
    d.ellipse(
        [cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r],
        fill=(16, 185, 129, 255),
        outline=(11, 16, 32, 255),
        width=max(1, int(size * 0.03)),
    )
    return img


def generate_all_icons(base_dir: Path) -> None:
    assets_dir = base_dir / "assets"
    ext_icons_dir = base_dir / "extension" / "icons"
    assets_dir.mkdir(parents=True, exist_ok=True)
    ext_icons_dir.mkdir(parents=True, exist_ok=True)

    img256 = draw_bridge_icon(256)
    img256.save(assets_dir / "bridge_icon.png")
    img256.save(
        assets_dir / "bridge_icon.ico",
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )

    for sz in (16, 48, 128):
        draw_bridge_icon(sz).save(ext_icons_dir / f"icon{sz}.png")


if __name__ == "__main__":
    generate_all_icons(Path(__file__).resolve().parent)
    print("Generated all Hybrid CI Mail Bridge icons successfully.")
