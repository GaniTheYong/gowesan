#!/usr/bin/env python3
"""Generate PWA icons from logo.png for Gowesan TWA.
Run inside the Gowesan app venv (where Pillow is installed).
Usage: python generate_icons.py
"""

import os
import sys

try:
    from PIL import Image
except ImportError:
    print("ERROR: Pillow not installed. Run: pip install Pillow")
    sys.exit(1)

BASE = os.path.dirname(os.path.abspath(__file__))
LOGO_PATH = os.path.join(BASE, "static", "img", "logo.png")
ICONS_DIR = os.path.join(BASE, "static", "icons")

# Icon sizes needed
SIZES = {
    "icon-48": 48,
    "icon-72": 72,
    "icon-96": 96,
    "icon-144": 144,
    "icon-192": 192,
    "icon-192-maskable": 192,
    "icon-512": 512,
    "icon-512-maskable": 512,
    "shortcut-sell": 96,
    "shortcut-event": 96,
}

# Maskable needs safe zone padding (80% of total)
MASKABLE_SAFE_ZONE = 0.8


def generate_icons():
    if not os.path.exists(LOGO_PATH):
        print(f"ERROR: logo not found at {LOGO_PATH}")
        sys.exit(1)

    os.makedirs(ICONS_DIR, exist_ok=True)

    logo = Image.open(LOGO_PATH).convert("RGBA")

    for name, size in SIZES.items():
        is_maskable = "maskable" in name
        is_shortcut = "shortcut" in name

        # Create square canvas
        canvas = Image.new("RGBA", (size, size), (3, 172, 14, 255))  # Tokopedia green

        # Calculate logo size on canvas
        if is_maskable:
            padding = int(size * (1 - MASKABLE_SAFE_ZONE))
            logo_size = size - padding * 2
        elif is_shortcut:
            logo_size = int(size * 0.7)
        else:
            logo_size = int(size * 0.6)

        # Resize logo maintaining aspect ratio
        logo_aspect = logo.width / logo.height
        if logo_aspect > 1:
            logo_w = logo_size
            logo_h = int(logo_size / logo_aspect)
        else:
            logo_h = logo_size
            logo_w = int(logo_size * logo_aspect)

        resized = logo.resize((logo_w, logo_h), Image.LANCZOS)

        # Center on canvas
        x = (size - logo_w) // 2
        y = (size - logo_h) // 2

        canvas.paste(resized, (x, y), resized if resized.mode == "RGBA" else None)

        # For shortcuts, add a simple overlay hint
        if is_shortcut:
            from PIL import ImageDraw
            draw = ImageDraw.Draw(canvas)
            # Small "GW" text circle in bottom-right
            draw.ellipse([size - 28, size - 28, size - 4, size - 4], fill=(255, 255, 255, 200))

        out_path = os.path.join(ICONS_DIR, f"{name}.png")
        canvas.save(out_path, "PNG")
        print(f"  ✓ {out_path} ({size}x{size})")

    print(f"\nDone! {len(SIZES)} icons generated in {ICONS_DIR}")


if __name__ == "__main__":
    generate_icons()
