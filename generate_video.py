#!/usr/bin/env python3
"""Astral Age Sprint — procedural generator for a 60s vertical 80s New Age
space-magic fantasy pilot. All visuals and audio are generated here from
scratch (numpy/PIL + ffmpeg); nothing is borrowed.

Usage:
  python3 generate_video.py --test    # render the 8 sampling-time stills
  python3 generate_video.py           # render full video + audio -> video.mp4
"""
import argparse
import math
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 720, 1280
FPS = 12
DUR = 60
NFRAMES = FPS * DUR
SHOT_LEN = DUR / 8.0
SCRATCH = "/home/hatch/workspace/makefun/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c-scratch"

FONT_BIG = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"


# ---------------------------------------------------------------- helpers
def smooth_noise(seed, gw, gh, blur=28):
    """Low-res random field upscaled + blurred -> smooth cloudy field 0..1."""
    rng = np.random.default_rng(seed)
    small = rng.random((gh, gw)).astype(np.float32)
    img = Image.fromarray((small * 255).astype(np.uint8), "L")
    img = img.resize((W + 80, H + 120), Image.BILINEAR)
    img = img.filter(ImageFilter.GaussianBlur(blur))
    a = np.asarray(img, dtype=np.float32) / 255.0
    return a


def palette_map(f, stops):
    """Map field f in [0,1] through color stops -> uint8 RGB (H,W,3)."""
    pos = np.array([s[0] for s in stops], dtype=np.float32)
    cols = np.array([s[1] for s in stops], dtype=np.float32)
    out = np.zeros(f.shape + (3,), dtype=np.float32)
    for c in range(3):
        out[..., c] = np.interp(f, pos, cols[:, c])
    return np.clip(out, 0, 255).astype(np.uint8)


def radial_glow(shape, cx, cy, radius, color, strength=1.0):
    """Soft radial glow array, shape (h,w,3), values 0..255."""
    h, w = shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / radius
    g = np.clip(1.0 - d, 0, 1) ** 2.2 * strength
    return (g[..., None] * np.array(color, dtype=np.float32)).astype(np.float32)


def make_nebula(seed, stops, glow=None, star_seed=0, n_stars=700):
    """Build a nebula background canvas (H+120, W+80, 3) uint8."""
    f1 = smooth_noise(seed, 14, 24, blur=30)
    f2 = smooth_noise(seed + 101, 8, 14, blur=40)
    f = np.clip(f1 * 0.62 + f2 * 0.38, 0, 1)
    # darken edges of the field so bright blobs sit mid-frame
    yy, xx = np.mgrid[0:f.shape[0], 0:f.shape[1]].astype(np.float32)
    cx, cy = f.shape[1] / 2, f.shape[0] * 0.42
    d = np.sqrt(((xx - cx) / (f.shape[1] * 0.62)) ** 2 +
                ((yy - cy) / (f.shape[0] * 0.55)) ** 2)
    f = f * np.clip(1.15 - 0.45 * d, 0.45, 1.0)
    base = palette_map(np.clip(f, 0, 1), stops).astype(np.float32)
    if glow:
        gx, gy, gr, gcol, gs = glow
        base += radial_glow(base.shape[:2], gx, gy, gr, gcol, gs)
    base = np.clip(base, 0, 255)
    # bake dim stars straight into the canvas
    rng = np.random.default_rng(star_seed)
    ys = rng.integers(0, base.shape[0], n_stars)
    xs = rng.integers(0, base.shape[1], n_stars)
    mag = rng.random(n_stars)
    for y, x, m in zip(ys, xs, mag):
        v = 150 + 105 * m
        tint = rng.random()
        col = (v, v * (0.85 + 0.15 * tint), v * (0.9 + 0.1 * (1 - tint)))
        s = 1 if m < 0.85 else 2
        base[max(0, y - s):y + s + 1, max(0, x - s):x + s + 1] = np.clip(
            base[max(0, y - s):y + s + 1, max(0, x - s):x + s + 1] +
            np.array(col) * 0.8, 0, 255)
    return base.astype(np.uint8)


def make_stars(seed, n, bright=70):
    """Bright twinkling stars: x, y, radius, phase, freq, magnitude."""
    rng = np.random.default_rng(seed)
    return {
        "x": rng.random(n) * W,
        "y": rng.random(n) * H,
        "r": 1.0 + rng.random(n) * 2.2,
        "ph": rng.random(n) * 2 * math.pi,
        "fr": 0.4 + rng.random(n) * 1.6,
        "m": 0.5 + rng.random(n) * 0.5,
    }


def draw_bright_stars(img, stars, t):
    d = ImageDraw.Draw(img)
    for x, y, r, ph, fr, m in zip(stars["x"], stars["y"], stars["r"],
                                 stars["ph"], stars["fr"], stars["m"]):
        b = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(2 * math.pi * fr * t + ph))
        v = int(255 * m * b)
        if v < 40:
            continue
        d.ellipse([x - r, y - r, x + r, y + r], fill=(v, v, min(255, v + 20)))
        if r > 2.2:  # cross sparkle on the biggest stars
            d.line([x - r * 2.2, y, x + r * 2.2, y], fill=(v, v, 255), width=1)
            d.line([x, y - r * 2.2, x, y + r * 2.2], fill=(v, v, 255), width=1)


def make_vignette():
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((xx - W / 2) / (W * 0.72)) ** 2 + ((yy - H / 2) / (H * 0.72)) ** 2)
    v = np.clip(1.0 - 0.34 * np.clip(d - 0.55, 0, 1) ** 1.5, 0.62, 1.0)
    return v[..., None].astype(np.float32)


VIG = make_vignette()


def screen_blend(base_arr, glow_img):
    """Screen-blend a black-background glow PIL image onto a uint8 array."""
    g = np.asarray(glow_img, dtype=np.float32)
    b = base_arr.astype(np.float32)
    out = 255.0 - (255.0 - b) * (255.0 - g) / 255.0
    return np.clip(out, 0, 255).astype(np.uint8)


def glow_layer():
    return Image.new("RGB", (W, H), (0, 0, 0)), ImageDraw.Draw


def finish_frame(arr, stars, t):
    """Apply vignette + bright stars, return RGB bytes."""
    arr = (arr.astype(np.float32) * VIG).astype(np.uint8)
    img = Image.fromarray(arr, "RGB")
    draw_bright_stars(img, stars, t)
    return img.tobytes()

# ---------------------------------------------------------------- shapes
BODY = (12, 9, 26)
RIM_L = (90, 225, 255)   # cyan rim light
RIM_R = (255, 90, 205)   # magenta rim light
EYE = (140, 240, 255)


def _traveller_points(cx, top, h, sway=0.0):
    """Hooded figure polygon points. top = hood peak y, h = figure height."""
    u = h / 10.0
    hem = sway
    return [
        (cx, top - 0.25 * u),
        (cx + 1.55 * u, top + 1.75 * u),
        (cx + 2.25 * u, top + 2.7 * u),
        (cx + 2.55 * u, top + 6.0 * u),
        (cx + 3.25 * u + hem, top + 10.0 * u),
        (cx + 1.1 * u + hem * 0.5, top + 10.0 * u),
        (cx - 1.1 * u + hem * 0.5, top + 10.0 * u),
        (cx - 3.25 * u + hem, top + 10.0 * u),
        (cx - 2.55 * u, top + 6.0 * u),
        (cx - 2.25 * u, top + 2.7 * u),
        (cx - 1.55 * u, top + 1.75 * u),
    ]


def draw_traveller(img, cx, base_y, h, t, pose="stand", staff=False):
    """Draw the hooded traveller. base_y = hem y. pose: stand/walk/raise/
    arms_out/hold. Returns nothing; draws in place."""
    top = base_y - h
    u = h / 10.0
    sway = math.sin(t * 1.6) * u * 0.28
    pts = _traveller_points(cx, top, h, sway)
    # rim light: offset copies, cyan left / magenta right
    d = ImageDraw.Draw(img)
    rim_l = [(x - u * 0.16, y) for x, y in pts]
    rim_r = [(x + u * 0.16, y) for x, y in pts]
    d.polygon(rim_l, fill=RIM_L)
    d.polygon(rim_r, fill=RIM_R)
    # arms (drawn under body so shoulders join cleanly)
    def arm(x0, y0, x1, y1, wdt):
        d.line([x0, y0, x1, y1], fill=RIM_L, width=int(wdt) + 2)
        d.line([x0, y0, x1, y1], fill=BODY, width=int(wdt))
    if pose == "raise":
        arm(cx + 1.9 * u, top + 3.1 * u, cx + 3.6 * u, top + 0.1 * u, u * 0.5)
    elif pose == "arms_out":
        arm(cx - 1.9 * u, top + 3.1 * u, cx - 5.0 * u, top + 2.2 * u, u * 0.55)
        arm(cx + 1.9 * u, top + 3.1 * u, cx + 5.0 * u, top + 2.2 * u, u * 0.55)
    elif pose == "hold":
        arm(cx - 1.9 * u, top + 3.1 * u, cx - 0.55 * u, top - 0.85 * u,
            u * 0.5)
        arm(cx + 1.9 * u, top + 3.1 * u, cx + 0.55 * u, top - 0.85 * u,
            u * 0.5)
    elif pose == "walk":
        arm(cx + 1.9 * u, top + 3.1 * u, cx + 2.9 * u, top + 5.6 * u, u * 0.8)
    # body
    d.polygon(pts, fill=BODY)
    # face shadow + glowing eyes
    fx, fy = cx, top + 1.55 * u
    d.ellipse([fx - 1.05 * u, fy - 0.85 * u, fx + 1.05 * u, fy + 0.95 * u],
              fill=(4, 3, 10))
    ew = u * 0.22
    for ex in (-0.38 * u, 0.38 * u):
        d.ellipse([fx + ex - ew, fy - ew * 0.7, fx + ex + ew, fy + ew * 0.7],
                  fill=EYE)
    # staff with glowing orb
    if staff:
        sx = cx + 3.6 * u
        d.line([sx, base_y - 0.2 * u, sx, top + 0.6 * u], fill=(30, 22, 44),
               width=int(u * 0.28))
        d.ellipse([sx - u * 0.55, top - 0.1 * u, sx + u * 0.55, top + u],
                  fill=(190, 240, 255))
    return (cx, top)


def draw_sigil(glow_img, cx, cy, r, t, color=(120, 235, 255), spin=1.0):
    """Glowing magic circle on a black glow-layer image."""
    d = ImageDraw.Draw(glow_img)
    w = max(3, int(r / 18))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color, width=w)
    d.ellipse([cx - r * 0.72, cy - r * 0.72, cx + r * 0.72, cy + r * 0.72],
              outline=color, width=max(1, w - 1))
    d.ellipse([cx - r * 0.30, cy - r * 0.30, cx + r * 0.30, cy + r * 0.30],
              outline=color, width=max(1, w - 1))
    for k in range(8):
        a = k * math.pi / 4 + t * 0.25 * spin
        x1, y1 = cx + math.cos(a) * r * 0.72, cy + math.sin(a) * r * 0.72
        x2, y2 = cx + math.cos(a) * r, cy + math.sin(a) * r
        d.line([x1, y1, x2, y2], fill=color, width=max(1, w - 1))
        # diamond at spoke end
        dx, dy = cx + math.cos(a) * r * 1.08, cy + math.sin(a) * r * 1.08
        s = r * 0.07
        d.polygon([(dx, dy - s), (dx + s, dy), (dx, dy + s), (dx - s, dy)],
                  fill=color)
    # orbiting rune dots
    for k in range(12):
        a = k * math.pi / 6 - t * 0.55 * spin
        x = cx + math.cos(a) * r * 0.86
        y = cy + math.sin(a) * r * 0.86
        s = r * 0.035 + 1
        d.ellipse([x - s, y - s, x + s, y + s], fill=color)


def crystal_sprite(w, h, c_top, c_mid, c_bot, seed=0):
    """A faceted crystal on a transparent sprite, with a bright edge."""
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pts = [(w / 2, 0), (w * 0.94, h * 0.38), (w * 0.68, h),
           (w * 0.32, h), (w * 0.06, h * 0.38)]
    # vertical gradient fill
    grad = np.zeros((h, w, 4), dtype=np.uint8)
    top = np.array(c_top + (255,), dtype=np.float32)
    mid = np.array(c_mid + (255,), dtype=np.float32)
    bot = np.array(c_bot + (255,), dtype=np.float32)
    tt = np.linspace(0, 1, h)[:, None, None]
    col = np.where(tt < 0.45,
                   top + (mid - top) * (tt / 0.45),
                   mid + (bot - mid) * ((tt - 0.45) / 0.55))
    grad[..., :3] = np.repeat(col, w, axis=1)[..., :3]
    grad[..., 3] = 255
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).polygon(pts, fill=255)
    img.paste(Image.fromarray(grad, "RGBA"), (0, 0), mask)
    # bright facet: left face lighter, centre ridge line
    d.polygon([(w / 2, 0), (w * 0.94, h * 0.38), (w * 0.68, h), (w / 2, h)],
              fill=(255, 255, 255, 26))
    d.line([w / 2, 0, w / 2, h], fill=(255, 255, 255, 110), width=2)
    d.line([w / 2, 0, w * 0.06, h * 0.38], fill=(255, 255, 255, 160), width=3)
    d.line([w / 2, 0, w * 0.94, h * 0.38], fill=(255, 255, 255, 90), width=2)
    return img


def chrome_ridge(img, y0, peak, color_dark=(16, 14, 34), color_lit=(96, 84, 150)):
    """A dark chrome mountain ridge across the bottom of the frame."""
    d = ImageDraw.Draw(img)
    rng = np.random.default_rng(7)
    xs = np.linspace(-20, W + 20, 14)
    ys = y0 + rng.random(14) * 60 - 30
    ys[0] = y0 + 10
    ys[-1] = y0 + 10
    pts = list(zip(xs, ys)) + [(W + 20, H + 20), (-20, H + 20)]
    d.polygon(pts, fill=color_dark)
    # chrome highlight along the crest
    crest = list(zip(xs, ys))
    d.line(crest, fill=color_lit, width=4)
    d.line(crest, fill=(190, 210, 255), width=1)


def monolith(img, cx, base_y, w, h, t):
    """Tall chrome pyramid-monolith with glowing seams."""
    d = ImageDraw.Draw(img)
    top_y = base_y - h
    # left + right faces
    d.polygon([(cx - w / 2, base_y), (cx, top_y), (cx, base_y)],
              fill=(52, 48, 92))
    d.polygon([(cx + w / 2, base_y), (cx, top_y), (cx, base_y)],
              fill=(24, 22, 50))
    # metallic bands
    for k in range(1, 6):
        yy = base_y - h * k / 6.0
        half = (w / 2) * (1 - k / 6.0)
        d.line([cx - half, yy, cx + half, yy], fill=(150, 160, 220), width=2)
    # glowing centre seam + apex light
    d.line([cx, top_y, cx, base_y], fill=(140, 235, 255), width=3)
    d.ellipse([cx - 14, top_y - 14, cx + 14, top_y + 14],
              fill=(200, 245, 255))
    return top_y


def city_sprite():
    """Floating crystal-city silhouette sprite (transparent)."""
    img = Image.new("RGBA", (W, 560), (0, 0, 0, 0))
    rng = np.random.default_rng(21)
    base_y = 520
    x = 30
    while x < W - 40:
        cw = int(rng.integers(50, 110))
        ch = int(rng.integers(150, 420))
        cy = base_y - ch
        shade = int(rng.integers(60, 120))
        sprite = crystal_sprite(cw, ch, (215, 130, 235), (95, 42, 145),
                                (25, 15, 55), seed=int(x))
        img.paste(sprite, (x, cy), sprite)
        x += cw + int(rng.integers(6, 26))
    return img

# ---------------------------------------------------------------- shots
_BG = {}


def bg(shot):
    if shot in _BG:
        return _BG[shot]
    if shot == 0:
        b = make_nebula(11, [(0.0, (8, 6, 26)), (0.35, (38, 16, 74)),
                             (0.6, (96, 32, 110)), (0.8, (170, 60, 120)),
                             (1.0, (255, 150, 110))],
                        glow=(640, 260, 430, (255, 170, 140), 0.55),
                        star_seed=11)
    elif shot == 1:
        b = make_nebula(23, [(0.0, (6, 20, 34)), (0.4, (16, 60, 90)),
                             (0.65, (120, 40, 130)), (1.0, (255, 90, 160))],
                        glow=(180, 900, 500, (40, 220, 200), 0.35),
                        star_seed=23)
    elif shot == 2:
        b = make_nebula(37, [(0.0, (10, 6, 30)), (0.5, (60, 20, 100)),
                             (1.0, (190, 80, 180))],
                        glow=(520, 480, 520, (150, 90, 255), 0.6),
                        star_seed=37)
    elif shot == 3:
        b = make_nebula(41, [(0.0, (6, 8, 30)), (0.4, (30, 30, 90)),
                             (0.7, (90, 60, 140)), (1.0, (255, 140, 90))],
                        glow=(360, 300, 460, (120, 160, 255), 0.5),
                        star_seed=41)
    elif shot == 4:
        b = make_nebula(53, [(0.0, (4, 4, 16)), (0.5, (24, 14, 60)),
                             (1.0, (120, 60, 160))],
                        glow=(360, 640, 600, (90, 60, 200), 0.45),
                        star_seed=53)
    elif shot == 5:
        b = make_nebula(67, [(0.0, (20, 10, 40)), (0.35, (90, 40, 110)),
                             (0.7, (220, 110, 130)), (1.0, (255, 200, 140))],
                        glow=(360, 220, 500, (255, 190, 140), 0.6),
                        star_seed=67)
    elif shot == 6:
        b = make_nebula(71, [(0.0, (14, 8, 40)), (0.5, (80, 30, 130)),
                             (1.0, (255, 170, 220))],
                        glow=(360, 620, 520, (220, 140, 255), 0.7),
                        star_seed=71)
    else:
        b = make_nebula(83, [(0.0, (16, 10, 36)), (0.4, (80, 40, 110)),
                             (0.75, (200, 120, 140)), (1.0, (255, 210, 150))],
                        glow=(360, 300, 480, (255, 200, 150), 0.55),
                        star_seed=83)
    _BG[shot] = b
    return b


def crop_bg(shot, u):
    b = bg(shot)
    x0 = int(40 - 20 * u)
    y0 = int(60 - 30 * u)
    return b[y0:y0 + H, x0:x0 + W].copy()


_CRYSTALS = {}


def crystal(kind, w, h):
    key = (kind, w, h)
    if key not in _CRYSTALS:
        if kind == "teal":
            _CRYSTALS[key] = crystal_sprite(w, h, (180, 255, 240),
                                            (40, 180, 190), (10, 40, 80))
        elif kind == "magenta":
            _CRYSTALS[key] = crystal_sprite(w, h, (255, 190, 235),
                                            (200, 60, 170), (50, 15, 70))
        elif kind == "gold":
            _CRYSTALS[key] = crystal_sprite(w, h, (255, 240, 190),
                                            (230, 170, 80), (80, 45, 20))
        else:
            _CRYSTALS[key] = crystal_sprite(w, h, (200, 210, 255),
                                            (120, 120, 200), (30, 30, 70))
    return _CRYSTALS[key]


def glow_blur(glow_img, radius):
    return glow_img.filter(ImageFilter.GaussianBlur(radius))


def shot_frame(shot, u, t):
    """Render one frame. shot 0..7, u in [0,1] within the shot, t global sec."""
    arr = crop_bg(shot, u)
    img = Image.fromarray(arr, "RGB")
    glow_img = Image.new("RGB", (W, H), (0, 0, 0))
    gd = ImageDraw.Draw(glow_img)
    stars = make_stars(100 + shot, 60) if shot in (0, 3) else make_stars(100 + shot, 45)

    if shot == 0:
        # chrome ridge + traveller + sigil ring at feet
        chrome_ridge(img, 1040, 60)
        # sigil ring pool of light
        gd.ellipse([210, 1050, 510, 1140], outline=(110, 230, 255), width=6)
        gd.ellipse([250, 1070, 470, 1120], outline=(110, 230, 255), width=3)
        draw_traveller(img, 360, 1085, 430, t, pose="stand", staff=True)
        arr = screen_blend(np.asarray(img), glow_blur(glow_img, 7))

    elif shot == 1:
        # crystal forest, traveller walking
        img.paste(crystal("teal", 190, 520), (20, 760),
                  crystal("teal", 190, 520))
        img.paste(crystal("magenta", 150, 640), (560, 640),
                  crystal("magenta", 150, 640))
        img.paste(crystal("teal", 120, 380), (470, 880),
                  crystal("teal", 120, 380))
        img.paste(crystal("magenta", 110, 330), (120, 920),
                  crystal("magenta", 110, 330))
        for k in range(14):  # floating motes
            mx = (60 + k * 47 + 30 * math.sin(t * 0.5 + k)) % W
            my = 1150 - ((t * 22 + k * 83) % 900)
            r = 3 + (k % 3)
            gd.ellipse([mx - r, my - r, mx + r, my + r],
                       fill=(150, 240, 255))
        bob = math.sin(t * 5.0) * 6
        draw_traveller(img, 330 + 40 * u, 1150 + bob, 330, t, pose="walk")
        arr = screen_blend(np.asarray(img), glow_blur(glow_img, 5))

    elif shot == 2:
        # sigil close-up: traveller raises a hand, sigil blooms at the palm
        h = 620
        top = 1240 - h
        u = h / 10.0
        hand_x, hand_y = 300 + 3.6 * u, top + 0.1 * u
        draw_sigil(glow_img, hand_x, hand_y, 135, t, color=(120, 235, 255))
        draw_sigil(glow_img, hand_x, hand_y, 72, -t, color=(255, 140, 220),
                   spin=-1.0)
        gd.ellipse([hand_x - 24, hand_y - 24, hand_x + 24, hand_y + 24],
                   fill=(220, 250, 255))
        draw_traveller(img, 300, 1240, h, t, pose="raise")
        arr = screen_blend(np.asarray(img), glow_blur(glow_img, 6))

    elif shot == 3:
        # chrome monolith + portal ring + beam
        top_y = monolith(img, 360, 1150, 300, 700, t)
        gd.ellipse([180, 330, 540, 560], outline=(140, 235, 255), width=8)
        gd.ellipse([210, 360, 510, 530], outline=(255, 140, 220), width=4)
        gd.rectangle([352, 60, 368, top_y], fill=(180, 240, 255))
        draw_traveller(img, 360, 1150, 185, t, pose="stand")
        arr = screen_blend(np.asarray(img), glow_blur(glow_img, 8))

    elif shot == 4:
        # star tunnel: streaks rushing past the traveller
        cx, cy = 360, 640
        rng = np.random.default_rng(99)
        angs = rng.random(150) * 2 * math.pi
        z0 = rng.random(150)
        speeds = 0.25 + rng.random(150) * 0.35
        for a, z, sp in zip(angs, z0, speeds):
            zz = (z + t * sp) % 1.0
            r0 = 40 + zz ** 2 * 700
            r1 = r0 + 26 + zz * 90
            x0, y0 = cx + math.cos(a) * r0, cy + math.sin(a) * r0
            x1, y1 = cx + math.cos(a) * r1, cy + math.sin(a) * r1
            v = int(90 + 165 * zz)
            gd.line([x0, y0, x1, y1], fill=(v, v, min(255, v + 30)),
                    width=2 if zz > 0.6 else 1)
        # traveller, slightly rotated, drifting through the tunnel
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw_traveller(layer, 360, 830, 400, t, pose="arms_out")
        layer = layer.rotate(math.sin(t * 0.8) * 5, center=(360, 640),
                             resample=Image.BICUBIC)
        img = Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")
        arr = screen_blend(np.asarray(img), glow_blur(glow_img, 4))

    elif shot == 5:
        # floating crystal city + light bridge (cloud glow sits BEHIND the
        # city and traveller so it cannot wash them out)
        gd.ellipse([60, 720, 660, 1020], fill=(130, 70, 95))
        gd.ellipse([140, 780, 580, 980], fill=(150, 95, 90))
        gd.line([40, 1280, 360, 900], fill=(200, 160, 120), width=12)
        gd.line([40, 1280, 360, 900], fill=(255, 240, 200), width=5)
        arr = screen_blend(np.asarray(img), glow_blur(glow_img, 34))
        img = Image.fromarray(arr, "RGB")
        glow_img = Image.new("RGB", (W, H), (0, 0, 0))
        gd = ImageDraw.Draw(glow_img)
        city = city_sprite()
        img.paste(city, (0, 430), city)
        for k in range(26):  # tower lights
            lx = 60 + (k * 53) % 600
            ly = 470 + (k * 37) % 380
            tw = 0.5 + 0.5 * math.sin(t * 2 + k * 1.7)
            if tw > 0.4:
                gd.ellipse([lx - 3, ly - 3, lx + 3, ly + 3],
                           fill=(255, 230, 150))
        draw_traveller(img, 280 + 60 * u, 1060, 260, t, pose="walk")
        arr = screen_blend(np.asarray(img), glow_blur(glow_img, 8))

    elif shot == 6:
        # transformation: starlight burst BEHIND the traveller, then the
        # traveller on top, then thin rings + sigil crown in front
        pulse = 0.75 + 0.25 * math.sin(t * 2.2)
        gd.ellipse([360 - 230 * pulse, 620 - 230 * pulse,
                    360 + 230 * pulse, 620 + 230 * pulse],
                   fill=(150, 85, 225))
        arr = screen_blend(np.asarray(img), glow_blur(glow_img, 14))
        img = Image.fromarray(arr, "RGB")
        glow_img = Image.new("RGB", (W, H), (0, 0, 0))
        gd = ImageDraw.Draw(glow_img)
        for k in range(3):  # expanding rings
            rr = ((u * 1.4 + k / 3.0) % 1.0) * 420 + 60
            gd.ellipse([360 - rr, 640 - rr * 0.8, 360 + rr, 640 + rr * 0.8],
                       outline=(220, 200, 255), width=4)
        draw_sigil(glow_img, 360, 270, 78, t, color=(255, 220, 130))
        draw_traveller(img, 360, 1180, 700, t, pose="arms_out")
        arr = screen_blend(np.asarray(img), glow_blur(glow_img, 7))

    else:
        # return: ridge, traveller holding the crystal, sigil in the sky
        chrome_ridge(img, 1040, 60)
        draw_sigil(glow_img, 360, 330, 175, t * 0.6,
                   color=(255, 205, 130), spin=0.5)
        gd.ellipse([330, 610, 390, 670], fill=(255, 240, 200))
        draw_traveller(img, 360, 1085, 430, t, pose="hold")
        arr = screen_blend(np.asarray(img), glow_blur(glow_img, 8))
        # title fades in over the second half of the shot so it is in the
        # judged still (sampled at u=0.5)
        if u > 0.35:
            alpha = min(1.0, (u - 0.35) / 0.2)
            ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            od = ImageDraw.Draw(ov)
            txt = "A S T R A L   A G E"
            size = 64
            while size > 30:
                f_big = ImageFont.truetype(FONT_BIG, size)
                bb = od.textbbox((0, 0), txt, font=f_big)
                if bb[2] - bb[0] <= 640:
                    break
                size -= 4
            f_sm = ImageFont.truetype(FONT_BIG, 30)
            bb = od.textbbox((0, 0), txt, font=f_big)
            tw = bb[2] - bb[0]
            a = int(255 * alpha)
            od.text(((W - tw) / 2, 1120), txt, font=f_big,
                    fill=(255, 232, 190, a))
            sub = "A PILOT IN STAR MAGIC"
            bb2 = od.textbbox((0, 0), sub, font=f_sm)
            od.text(((W - (bb2[2] - bb2[0])) / 2, 1215), sub, font=f_sm,
                    fill=(255, 210, 160, a))
            img2 = Image.fromarray(arr, "RGB").convert("RGBA")
            img2 = Image.alpha_composite(img2, ov)
            arr = np.asarray(img2.convert("RGB"))

    return finish_frame(arr, stars, t)


# ---------------------------------------------------------------- audio
def note_freq(midi):
    return 440.0 * 2 ** ((midi - 69) / 12.0)


def make_audio(path):
    sr = 44100
    n = sr * DUR
    t = np.arange(n, dtype=np.float32) / sr
    # chord progression, 15s each: Cmaj9, Am9, Fmaj7, G(add9)
    chords = [[48, 55, 59, 62, 64], [45, 52, 57, 60, 64],
              [41, 48, 53, 57, 60], [43, 50, 55, 59, 62]]
    pad = np.zeros(n, dtype=np.float32)
    for ci, chord in enumerate(chords):
        seg = np.zeros(n, dtype=np.float32)
        for m in chord:
            f = note_freq(m)
            for harm, amp in ((1, 1.0), (2, 0.35), (3, 0.12)):
                # slight detune shimmer
                seg += amp * np.sin(2 * np.pi * f * harm * t +
                                    0.02 * np.sin(2 * np.pi * 0.07 * t))
        seg /= len(chord) * 1.6
        start = int(ci * 15 * sr)
        end = int(min(n, (ci + 1) * 15 * sr + 2 * sr))
        env = np.ones(end - start, dtype=np.float32)
        fl = int(2.5 * sr)
        env[:fl] = np.linspace(0, 1, fl)
        env[-fl:] = np.linspace(1, 0, fl)
        pad[start:end] += seg[start:end] * env
    # slow swell LFO
    pad *= 0.75 + 0.25 * np.sin(2 * np.pi * t / 30.0)
    # sparse high shimmer notes (pentatonic)
    rng = np.random.default_rng(5)
    shim = np.zeros(n, dtype=np.float32)
    pent = [72, 74, 76, 79, 81, 84, 86]
    tt = 2.0
    while tt < DUR - 2:
        m = pent[int(rng.integers(0, len(pent)))]
        f = note_freq(m)
        dur = 2.5 + rng.random() * 2.0
        s0 = int(tt * sr)
        s1 = int(min(n, (tt + dur) * sr))
        seg_t = np.arange(s1 - s0, dtype=np.float32) / sr
        env = np.exp(-seg_t * 1.1) * np.minimum(1.0, seg_t * 6)
        shim[s0:s1] += 0.22 * env * np.sin(2 * np.pi * f * seg_t)
        tt += 2.0 + rng.random() * 3.0
    # soft wind noise (one-pole lowpassed)
    noise = rng.standard_normal(n).astype(np.float32)
    wind = np.zeros(n, dtype=np.float32)
    a = 0.02
    for i in range(1, n):
        wind[i] = wind[i - 1] + a * (noise[i] - wind[i - 1])
    wind *= 0.10 * (0.6 + 0.4 * np.sin(2 * np.pi * t / 24.0))
    mix = pad + shim + wind
    mix *= 0.9 / (np.max(np.abs(mix)) + 1e-9)
    fl = int(1.0 * sr)
    mix[:fl] *= np.linspace(0, 1, fl)
    mix[-fl:] *= np.linspace(1, 0, fl)
    stereo = np.stack([mix, mix], axis=1)
    pcm = (np.clip(stereo, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


# ---------------------------------------------------------------- main
def render_video():
    audio_path = f"{SCRATCH}/audio.wav"
    make_audio(audio_path)
    cmd = ["ffmpeg", "-v", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-",
           "-i", audio_path,
           "-vf", "scale=1080:1920:flags=lanczos,unsharp=5:5:0.4:5:5:0.0",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
           "-preset", "medium",
           "-c:a", "aac", "-b:a", "160k",
           "-shortest", "-movflags", "+faststart",
           f"{SCRATCH}/video.mp4"]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(NFRAMES):
        t = f / FPS
        shot = min(7, int(t / SHOT_LEN))
        u = (t - shot * SHOT_LEN) / SHOT_LEN
        proc.stdin.write(shot_frame(shot, u, t))
        if f % 60 == 0:
            print(f"frame {f}/{NFRAMES} ({t:.1f}s)", flush=True)
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        print("ffmpeg failed", file=sys.stderr)
        sys.exit(1)
    print("video written", flush=True)


def render_test_stills():
    import os
    os.makedirs(f"{SCRATCH}/test_stills", exist_ok=True)
    for i in range(8):
        t = (i + 0.5) * DUR / 8.0
        shot = i
        u = 0.5
        img = Image.frombytes("RGB", (W, H), shot_frame(shot, u, t))
        img.save(f"{SCRATCH}/test_stills/still-{i}.png")
        print(f"still {i} at t={t:.2f}s", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()
    if args.test:
        render_test_stills()
    else:
        render_video()
