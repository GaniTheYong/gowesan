#!/usr/bin/env python3
"""Generate Gowesan PWA icons from scratch (pure Python, no Pillow needed).
Creates green-background icons with bicycle symbol for all required sizes.
"""

import os, struct, zlib, math

BASE = os.path.dirname(os.path.abspath(__file__))
ICONS_DIR = os.path.join(BASE, "app", "static", "icons")

# Tokopedia green
GREEN = (3, 172, 14, 255)
WHITE = (255, 255, 255, 255)
DARK_GREEN = (1, 120, 10, 255)

SIZES = {
    "icon-48": 48, "icon-72": 72, "icon-96": 96,
    "icon-144": 144, "icon-192": 192, "icon-512": 512,
    "icon-192-maskable": 192, "icon-512-maskable": 512,
    "shortcut-sell": 96, "shortcut-event": 96,
}

MASKABLE_SAFE_RATIO = 0.8

def create_png(width, height, pixels):
    """Create PNG bytes from RGBA pixel array (row-major)."""
    # PNG signature
    sig = b'\x89PNG\r\n\x1a\n'

    # IHDR chunk
    ihdr_data = struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)
    ihdr_crc = zlib.crc32(b'IHDR' + ihdr_data)
    ihdr = struct.pack('>I', 13) + b'IHDR' + ihdr_data + struct.pack('>I', ihdr_crc)

    # IDAT chunk — raw pixel data with filter byte 0 per row
    raw = b''
    for y in range(height):
        raw += b'\x00'  # filter: none
        for x in range(width):
            r, g, b, a = pixels[y * width + x]
            raw += struct.pack('BBBB', r, g, b, a)
    compressed = zlib.compress(raw)
    idat_crc = zlib.crc32(b'IDAT' + compressed)
    idat = struct.pack('>I', len(compressed)) + b'IDAT' + compressed + struct.pack('>I', idat_crc)

    # IEND chunk
    iend_crc = zlib.crc32(b'IEND')
    iend = struct.pack('>I', 0) + b'IEND' + struct.pack('>I', iend_crc)

    return sig + ihdr + idat + iend


def circle_filled(pixels, w, cx, cy, r, color):
    """Draw filled circle (anti-aliased)."""
    for y in range(max(0, int(cy - r - 1)), min(w, int(cy + r + 2))):
        for x in range(max(0, int(cx - r - 1)), min(w, int(cx + r + 2))):
            dx, dy = x + 0.5 - cx, y + 0.5 - cy
            dist = math.sqrt(dx*dx + dy*dy)
            if dist <= r:
                alpha = min(1.0, r - dist + 0.5)
                idx = y * w + x
                bg = pixels[idx]
                blend = (
                    int(bg[0] + (color[0] - bg[0]) * alpha),
                    int(bg[1] + (color[1] - bg[1]) * alpha),
                    int(bg[2] + (color[2] - bg[2]) * alpha),
                    255
                )
                pixels[idx] = blend


def circle_outline(pixels, w, cx, cy, r, thickness, color):
    """Draw outlined circle (like a wheel)."""
    for y in range(max(0, int(cy - r - thickness)), min(w, int(cy + r + thickness + 1))):
        for x in range(max(0, int(cx - r - thickness)), min(w, int(cx + r + thickness + 1))):
            dx, dy = x + 0.5 - cx, y + 0.5 - cy
            dist = math.sqrt(dx*dx + dy*dy)
            if abs(dist - r) < thickness:
                idx = y * w + x
                pixels[idx] = color


def fill_rect(pixels, w, x1, y1, x2, y2, color):
    """Fill rectangle [x1,x2) x [y1,y2)."""
    for y in range(max(0, y1), min(w, y2)):
        for x in range(max(0, x1), min(w, x2)):
            pixels[y * w + x] = color


def line(pixels, w, x1, y1, x2, y2, thickness, color):
    """Draw anti-aliased line."""
    dx, dy = x2 - x1, y2 - y1
    length = math.sqrt(dx*dx + dy*dy)
    if length == 0:
        return
    nx, ny = dx/length, dy/length
    # perpendicular
    px, py = -ny, nx
    for t in range(int(length)):
        cx, cy = x1 + nx * t, y1 + ny * t
        for s in range(-thickness, thickness + 1):
            sx, sy = int(cx + px * s), int(cy + py * s)
            if 0 <= sx < w and 0 <= sy < w:
                pixels[sy * w + sx] = color


def draw_bicycle(pixels, w, cx, cy, scale):
    """Draw a simplified bicycle — two wheels with frame lines."""
    wheel_r = int(9 * scale)
    wheel_dist = int(14 * scale)
    # Rear wheel
    circle_outline(pixels, w, cx - wheel_dist, cy, wheel_r, max(1, int(1.5 * scale)), WHITE)
    # Front wheel
    circle_outline(pixels, w, cx + wheel_dist, cy, wheel_r, max(1, int(1.5 * scale)), WHITE)
    # Hub dots
    circle_filled(pixels, w, cx - wheel_dist, cy, int(2 * scale), WHITE)
    circle_filled(pixels, w, cx + wheel_dist, cy, int(2 * scale), WHITE)
    # Chain
    line(pixels, w, cx - wheel_dist, cy, cx + wheel_dist, cy, max(1, int(1.2 * scale)), WHITE)
    # Bottom bracket
    circle_filled(pixels, w, cx, cy, int(2.5 * scale), WHITE)
    # Seat tube (diagonal up from BB)
    line(pixels, w, cx, cy, cx - int(3 * scale), cy - int(12 * scale), max(1, int(1.3 * scale)), WHITE)
    # Top tube (horizontal)
    line(pixels, w, cx - int(3 * scale), cy - int(12 * scale), cx + int(5 * scale), cy - int(12 * scale), max(1, int(1.3 * scale)), WHITE)
    # Seat post
    line(pixels, w, cx - int(3 * scale), cy - int(12 * scale), cx - int(3 * scale), cy - int(16 * scale), max(1, int(1 * scale)), WHITE)
    # Seat
    fill_rect(pixels, w, cx - int(8 * scale), cy - int(17 * scale), cx + int(2 * scale), cy - int(15 * scale), WHITE)
    # Handlebar stem
    line(pixels, w, cx + int(5 * scale), cy - int(12 * scale), cx + int(5 * scale), cy - int(17 * scale), max(1, int(1 * scale)), WHITE)
    # Handlebar
    fill_rect(pixels, w, cx + int(1 * scale), cy - int(18 * scale), cx + int(9 * scale), cy - int(16 * scale), WHITE)


def draw_cart(pixels, w, cx, cy, size):
    """Simple cart icon for shortcut-sell."""
    r = size // 2
    # Cart body
    fill_rect(pixels, w, cx - r, cy - r//2, cx + r, cy + r, WHITE)
    # Wheels
    circle_filled(pixels, w, cx - r//2, cy + r, r//3, GREEN)
    circle_filled(pixels, w, cx + r//2, cy + r, r//3, GREEN)
    # Handle
    line(pixels, w, cx - r, cy - r//2, cx - r, cy - r, 2, WHITE)
    line(pixels, w, cx - r - 2, cy - r, cx + r//3, cy - r, 2, WHITE)


def draw_star(pixels, w, cx, cy, r, color):
    """5-point star."""
    points = []
    for i in range(5):
        angle = -math.pi/2 + 2*math.pi*i/5
        points.append((cx + r*math.cos(angle), cy + r*math.sin(angle)))
        angle += math.pi/5
        points.append((cx + r*0.4*math.cos(angle), cy + r*0.4*math.sin(angle)))
    for i in range(0, len(points), 2):
        p1 = points[i]
        p2 = points[(i+1) % len(points)]
        line(pixels, w, int(p1[0]), int(p1[1]), int(p2[0]), int(p2[1]), 2, color)


def generate_icon(name, size):
    """Generate one icon PNG."""
    w = size
    pixels = [(0,0,0,0)] * (w * w)

    if "maskable" in name:
        padding = int(w * (1 - MASKABLE_SAFE_RATIO) / 2)
        # Green rounded rectangle in safe zone
        fill_rect(pixels, w, padding, padding, w - padding, w - padding, GREEN)
        # Rounded corners approximation
        corner = int(w * 0.08)
        for y in range(padding, padding + corner):
            for x in range(padding, padding + corner):
                if (x - padding - corner)**2 + (y - padding - corner)**2 > corner**2:
                    pixels[y * w + x] = (0,0,0,0)
            for x in range(w - padding - corner, w - padding):
                if (x - (w - padding - corner))**2 + (y - padding - corner)**2 > corner**2:
                    pixels[y * w + x] = (0,0,0,0)
        for y in range(w - padding - corner, w - padding):
            for x in range(padding, padding + corner):
                if (x - padding - corner)**2 + (y - (w - padding - corner))**2 > corner**2:
                    pixels[y * w + x] = (0,0,0,0)
            for x in range(w - padding - corner, w - padding):
                if (x - (w - padding - corner))**2 + (y - (w - padding - corner))**2 > corner**2:
                    pixels[y * w + x] = (0,0,0,0)
        icon_w = w - padding * 2
    else:
        fill_rect(pixels, w, 0, 0, w, w, GREEN)
        icon_w = w

    if "shortcut-sell" in name:
        draw_cart(pixels, w, w//2, w//2, int(icon_w * 0.22))
    elif "shortcut-event" in name:
        draw_star(pixels, w, w//2, w//2, int(icon_w * 0.22), WHITE)
    else:
        scale = icon_w / 110.0
        draw_bicycle(pixels, w, w//2, w//2 - int(1 * scale), scale)

    return create_png(w, w, pixels)


def main():
    os.makedirs(ICONS_DIR, exist_ok=True)
    for name, size in SIZES.items():
        png_data = generate_icon(name, size)
        path = os.path.join(ICONS_DIR, f"{name}.png")
        with open(path, "wb") as f:
            f.write(png_data)
        print(f"  ✓ {path} ({size}x{size})")
    print(f"\nDone! {len(SIZES)} icons generated in {ICONS_DIR}")


if __name__ == "__main__":
    main()
