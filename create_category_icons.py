#!/usr/bin/env python3
"""Generate category icons for Marketplace — pure Python, no dependencies."""
import os, struct, zlib, math

ICONS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app", "static", "icons", "categories")
os.makedirs(ICONS_DIR, exist_ok=True)

# Brand colors
BG      = (251, 245, 237, 255)  # #FBF5ED beige
SILHOU  = (24, 41, 51, 255)     # #182933 dark blue
ACCENT  = (241, 134, 42, 255)   # #F1862A orange
WHITE   = (255, 255, 255, 255)

SIZE = 96
R = SIZE // 2

def create_png(width, height, pixels):
    sig = b'\x89PNG\r\n\x1a\n'
    ihdr_data = struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)
    ihdr_crc = zlib.crc32(b'IHDR' + ihdr_data)
    ihdr = struct.pack('>I', 13) + b'IHDR' + ihdr_data + struct.pack('>I', ihdr_crc)
    raw = b''
    for y in range(height):
        raw += b'\x00'
        for x in range(width):
            raw += struct.pack('BBBB', *pixels[y * width + x])
    compressed = zlib.compress(raw)
    idat_crc = zlib.crc32(b'IDAT' + compressed)
    idat = struct.pack('>I', len(compressed)) + b'IDAT' + compressed + struct.pack('>I', idat_crc)
    iend_crc = zlib.crc32(b'IEND')
    iend = struct.pack('>I', 0) + b'IEND' + struct.pack('>I', iend_crc)
    return sig + ihdr + idat + iend


def new_canvas(size):
    return [(0, 0, 0, 0)] * (size * size)


def fill_rounded_rect(px, w, x1, y1, x2, y2, radius, color):
    for y in range(max(0, y1), min(w, y2)):
        for x in range(max(0, x1), min(w, x2)):
            inside = True
            if x < x1 + radius:
                if y < y1 + radius:
                    dx, dy = x1 + radius - x - 0.5, y1 + radius - y - 0.5
                    inside = dx*dx + dy*dy <= radius*radius
                elif y >= y2 - radius:
                    dx, dy = x1 + radius - x - 0.5, y - (y2 - radius) + 0.5
                    inside = dx*dx + dy*dy <= radius*radius
            elif x >= x2 - radius:
                if y < y1 + radius:
                    dx, dy = x - (x2 - radius) + 0.5, y1 + radius - y - 0.5
                    inside = dx*dx + dy*dy <= radius*radius
                elif y >= y2 - radius:
                    dx, dy = x - (x2 - radius) + 0.5, y - (y2 - radius) + 0.5
                    inside = dx*dx + dy*dy <= radius*radius
            if inside:
                idx = y * w + x
                bg = px[idx]
                alpha = color[3] / 255.0
                px[idx] = (int(bg[0] + (color[0]-bg[0])*alpha),
                           int(bg[1] + (color[1]-bg[1])*alpha),
                           int(bg[2] + (color[2]-bg[2])*alpha), 255)


def circle_filled(px, w, cx, cy, r, color):
    for y in range(max(0, int(cy-r-1)), min(w, int(cy+r+2))):
        for x in range(max(0, int(cx-r-1)), min(w, int(cx+r+2))):
            dx, dy = x+0.5-cx, y+0.5-cy
            dist = math.sqrt(dx*dx+dy*dy)
            if dist <= r:
                alpha = min(1.0, r-dist+0.5) * (color[3]/255.0)
                idx = y*w+x
                bg = px[idx]
                px[idx] = (int(bg[0]+(color[0]-bg[0])*alpha),
                           int(bg[1]+(color[1]-bg[1])*alpha),
                           int(bg[2]+(color[2]-bg[2])*alpha), 255)


def line_thick(px, w, x1, y1, x2, y2, thickness, color):
    dx, dy = x2-x1, y2-y1
    length = math.sqrt(dx*dx+dy*dy)
    if length == 0: return
    nx, ny = dx/length, dy/length
    px_, py_ = -ny, nx
    alpha = color[3]/255.0
    for t in range(max(0, int(length))):
        cx, cy = x1+nx*t, y1+ny*t
        for s in range(-thickness, thickness+1):
            sx, sy = int(cx+px_*s), int(cy+py_*s)
            if 0 <= sx < w and 0 <= sy < w:
                idx = sy*w+sx
                bg = px[idx]
                px[idx] = (int(bg[0]+(color[0]-bg[0])*alpha),
                           int(bg[1]+(color[1]-bg[1])*alpha),
                           int(bg[2]+(color[2]-bg[2])*alpha), 255)


def draw_bicycle(px, w, cx, cy, scale):
    """Simplified bicycle silhouette."""
    wh_r = int(10*scale)
    wh_dist = int(13*scale)
    # Rear wheel
    circle_filled(px, w, cx-wh_dist, cy, wh_r, SILHOU)
    circle_filled(px, w, cx-wh_dist, cy, wh_r-2, BG)
    # Front wheel
    circle_filled(px, w, cx+wh_dist, cy, wh_r, SILHOU)
    circle_filled(px, w, cx+wh_dist, cy, wh_r-2, BG)
    # Frame - diamond shape
    bot_br = (cx, cy)
    seat = (cx-int(4*scale), cy-int(14*scale))
    head = (cx+int(8*scale), cy-int(14*scale))
    rear = (cx-wh_dist, cy)
    fwd = (cx+wh_dist, cy)
    line_thick(px, w, *bot_br, *seat, int(2*scale), SILHOU)     # seat tube
    line_thick(px, w, *seat, *head, int(2*scale), SILHOU)        # top tube
    line_thick(px, w, *head, *bot_br, int(2*scale), SILHOU)      # down tube
    line_thick(px, w, *rear, *bot_br, int(1.5*scale), SILHOU)    # chainstay
    line_thick(px, w, *fwd, *bot_br, int(1.5*scale), SILHOU)     # chainstay
    # Handlebar
    bar_y = int(head[1] - 3*scale)
    line_thick(px, w, int(head[0]-6*scale), bar_y, int(head[0]+2*scale), bar_y, int(2*scale), ACCENT)
    line_thick(px, w, *head, int(head[0]), bar_y, int(1.5*scale), SILHOU)
    # Seat
    line_thick(px, w, int(seat[0]-8*scale), int(seat[1]-3*scale), int(seat[0]+3*scale), int(seat[1]-3*scale), int(2.5*scale), ACCENT)
    line_thick(px, w, *seat, int(seat[0]), int(seat[1]-2*scale), int(1.2*scale), SILHOU)


def draw_gear(px, w, cx, cy, r):
    """Gear/cog icon for Sparepart."""
    teeth = 8
    inner_r = r * 0.65
    center_r = r * 0.22
    # Teeth
    for i in range(teeth):
        angle = 2*math.pi*i/teeth
        tx = cx + r*0.88*math.cos(angle)
        ty = cy + r*0.88*math.sin(angle)
        tw = r*0.22
        circle_filled(px, w, tx, ty, tw, SILHOU)
    # Outer ring
    circle_filled(px, w, cx, cy, r*0.82, SILHOU)
    circle_filled(px, w, cx, cy, r*0.7, BG)
    # Inner hub
    circle_filled(px, w, cx, cy, center_r, ACCENT)
    circle_filled(px, w, cx, cy, center_r*0.45, BG)
    # Spokes
    for i in range(4):
        angle = 2*math.pi*i/4
        x1 = cx + (center_r+1)*math.cos(angle)
        y1 = cy + (center_r+1)*math.sin(angle)
        x2 = cx + (inner_r-1)*math.cos(angle)
        y2 = cy + (inner_r-1)*math.sin(angle)
        line_thick(px, w, x1, y1, x2, y2, int(r*0.1), SILHOU)


def draw_helmet(px, w, cx, cy, r):
    """Helmet icon for Aksesoris."""
    # Helmet dome
    y_offset = int(r*0.12)
    for y in range(cy-r+y_offset, cy):
        for x in range(cx-r, cx+r):
            dx, dy = (x+0.5-cx)/(r*0.88), (y+0.5-cy+r*0.15)/(r*0.75)
            if dx*dx + dy*dy <= 1 and y >= cy-r+y_offset:
                idx = y*w+x
                if 0 <= idx < w*w:
                    px[idx] = SILHOU
    # Visor arc ACCENT
    for y in range(cy-2, cy+r//4):
        for x in range(cx, cx+r):
            dx, dy = (x+0.5-cx)/(r*0.9), (y+0.5-cy+r*0.05)/(r*0.4)
            if dx*dx + dy*dy <= 1 and y >= cy-3:
                idx = y*w+x
                if 0 <= idx < w*w:
                    px[idx] = ACCENT
    # Strap
    line_thick(px, w, cx-r, cy, cx+r, cy, int(r*0.08), ACCENT)
    # Vents
    for vx in [cx-int(r*0.3), cx+int(r*0.3)]:
        circle_filled(px, w, vx, cy-int(r*0.28), int(r*0.12), BG)


def draw_jersey(px, w, cx, cy, r):
    """T-shirt/jersey icon."""
    # Body
    pts = [
        (cx-int(r*0.3), cy-r+int(2*r*0.25)),  # left collar
        (cx+int(r*0.3), cy-r+int(2*r*0.25)),  # right collar
        (cx+int(r*0.45), cy-r),                # right shoulder top
        (cx+int(r*0.55), cy-r+int(2*r*0.25)),  # right shoulder
        (cx+int(r*0.7), cy),                    # right mid
        (cx+int(r*0.65), cy+r),                 # right bottom
        (cx-int(r*0.65), cy+r),                 # left bottom
        (cx-int(r*0.7), cy),                    # left mid
        (cx-int(r*0.55), cy-r+int(2*r*0.25)),  # left shoulder
        (cx-int(r*0.45), cy-r),                 # left shoulder top
    ]
    # Fill jersey body (approximate)
    for y in range(cy-r, cy+r+1):
        for x in range(cx-r, cx+r+1):
            idx = y*w+x
            if 0 <= idx < w*w:
                # Check if inside jersey shape
                l_shoulder_y = (cy-r + int(2*r*0.25))
                r_shoulder_y = l_shoulder_y
                if y < l_shoulder_y:
                    # Shoulder area: narrow at top
                    t = (y - (cy-r)) / (l_shoulder_y - (cy-r) + 1)
                    half_w = int(r*(0.3 + 0.25*t))
                    if abs(x-cx) <= half_w:
                        px[idx] = SILHOU
                elif y <= cy+r:
                    # Body: wider
                    t = (y - l_shoulder_y) / (cy+r - l_shoulder_y + 1)
                    half_w = int(r*(0.55 + 0.15*t))
                    if abs(x-cx) <= half_w:
                        px[idx] = SILHOU
    
    # Collar (V-neck accent)
    collar_top = cy-r+int(2*r*0.25)
    for y in range(collar_top, collar_top+int(r*0.2)):
        for x in range(cx-int(r*0.3), cx+int(r*0.3)+1):
            if y*w+x < w*w:
                # V-shape
                t_horiz = abs(x-cx)/(r*0.35)
                if y - collar_top > int(r*0.15)*t_horiz:
                    px[y*w+x] = ACCENT


def generate(name, draw_fn):
    px = new_canvas(SIZE)
    fill_rounded_rect(px, SIZE, 0, 0, SIZE, SIZE, 16, BG)
    draw_fn(px, SIZE, SIZE//2, SIZE//2, SIZE//2 - 8)
    path = os.path.join(ICONS_DIR, f"{name}.png")
    with open(path, "wb") as f:
        f.write(create_png(SIZE, SIZE, px))
    print(f"  ✓ {path}")


if __name__ == "__main__":
    print("Generating category icons...")
    generate("sepeda", draw_bicycle)
    generate("sparepart", draw_gear)
    generate("aksesoris", draw_helmet)
    generate("jersey", draw_jersey)
    print("Done!")
