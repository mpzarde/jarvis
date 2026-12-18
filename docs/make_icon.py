"""Draw the Jarvis plugin icon (.claude-plugin/icon.png): rings around a geometric J.
Drawn at 4x and scaled down for smooth edges; no fonts, the J is drawn by hand.
Run: uv run --with pillow python docs/make_icon.py .claude-plugin/icon.png"""

import math
import sys

from PIL import Image, ImageDraw, ImageFilter

OUT = sys.argv[1]
SIZE = 1024
S = 4  # supersampling
W = SIZE * S
C = W / 2

TOP = (17, 28, 54)
BOTTOM = (8, 12, 26)
CYAN = (94, 214, 255)
SOFT = (94, 214, 255, 90)

# background: vertical gradient
bg = Image.new("RGB", (W, W))
px = ImageDraw.Draw(bg)
for y in range(W):
    t = y / (W - 1)
    shade = tuple(round(a + (b - a) * t) for a, b in zip(TOP, BOTTOM, strict=True))
    px.line([(0, y), (W, y)], fill=shade)
img = bg.convert("RGBA")

# glow layer behind the rings and letter
glow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
g = ImageDraw.Draw(glow)
r = 0.30 * W
g.ellipse([C - r, C - r, C + r, C + r], fill=(60, 170, 255, 70))
glow = glow.filter(ImageFilter.GaussianBlur(0.08 * W))
img = Image.alpha_composite(img, glow)

d = ImageDraw.Draw(img)


def arc(radius, start, end, width, fill):
    box = [C - radius, C - radius, C + radius, C + radius]
    d.arc(box, start, end, fill=fill, width=round(width))


# outer ring: segmented, like a dial
outer = 0.40 * W
for k in range(12):
    a = k * 30
    arc(outer, a + 4, a + 26, 0.018 * W, SOFT if k % 3 else CYAN)
# middle ring: two long arcs with gaps
mid = 0.33 * W
arc(mid, 200, 340, 0.022 * W, CYAN)
arc(mid, 20, 160, 0.022 * W, CYAN)
# tick marks on the gaps
for a in (180, 0):
    rad = math.radians(a)
    x1, y1 = C + (mid - 0.03 * W) * math.cos(rad), C + (mid - 0.03 * W) * math.sin(rad)
    x2, y2 = C + (mid + 0.03 * W) * math.cos(rad), C + (mid + 0.03 * W) * math.sin(rad)
    d.line([(x1, y1), (x2, y2)], fill=CYAN, width=round(0.012 * W))

# the J: a vertical stroke, a hook at the bottom, a cap at the top
stroke = 0.065 * W
white = (240, 248, 255)
x = C + 0.11 * W  # the stem
top = C - 0.17 * W
hook_r = 0.11 * W
hook_cy = C + 0.08 * W
d.rectangle([x - stroke / 2, top, x + stroke / 2, hook_cy], fill=white)
# hook: bottom half ring whose right end meets the stem
R = hook_r
cx, cy = x - R, hook_cy
o = R + stroke / 2
d.arc([cx - o, cy - o, cx + o, cy + o], 0, 180, fill=white, width=round(stroke))
# cap on top of the stem, reaching left
cap = 0.09 * W
d.rectangle([x - stroke / 2 - cap, top, x + stroke / 2, top + stroke * 0.85], fill=white)
# round end of the tail
tx = cx - R
d.ellipse([tx - stroke / 2, cy - stroke / 2, tx + stroke / 2, cy + stroke / 2], fill=white)

img = img.resize((SIZE, SIZE), Image.LANCZOS).convert("RGB")
img.save(OUT, optimize=True)
print(OUT, img.size)
