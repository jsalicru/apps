"""gen_chrono.py - writes apps/cluster_themes/hud/layouts/chrono.json and the dial art in apps/cluster_themes/hud/art/

Chrono (jsalicru, Dec 1 2026): a semi-analog cluster after a fine watch. Two big round dials, the speedometer left and the
rev counter right, each under a polished metal bezel with applied hour-marker style ticks, a slim orange needle and a
domed cap; a watch-style complication in the foot of each dial (fuel in the speedometer, oil temperature in the rev
counter); a digital centre with the gear, the speed, now playing (album art) and the water / boost / intake readouts.
With the Waze map up both dials shrink to the sides and the map shows between them at its own pixels (480 tall).

Nothing here is a new shader. The dials are pictures made here (numpy, drawn 3x and scaled down) and sent once as image
layers ("art"); the needles are Vetro's rneedle shader, already proven on the car, fed the speed or the revs; the
complications' needles, the red zone that follows the oil temperature and the shift ring are painted by the app
(shared/chrono.js) into small image layers. Text is the usual text widgets.

    python3 tools/gen_chrono.py .           (needs numpy and Pillow; the car needs neither)
"""
import base64
import io
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, 'fonts-src')
SS = 3                                                    # supersampling: art is drawn 3x and box-filtered down

# ---------------------------------------------------------------- geometry (target px, the 1920x720 panel)
W, H = 1920, 660                                          # the strip under y 660 is covered flat, BMW's gear gap left open
GEAR_GAP = (1214, 1525)
# full view: two dials of outer radius RO, the digital centre between them
FULL = dict(ro=285, cy=362, lx=440, rx=1480)
# map view: smaller dials at the sides, the Waze map 1:1 between them
MAPV = dict(ro=205, cy=372, lx=272, rx=1648)
MAP = [490, 132, 940, 480]                               # the map window: x, y, w, h (480 tall: the phone's own pixels)
F2C = lambda f: round((f - 32) * 5 / 9.0, 2)
MI2KM = 1.609344

# the dial's rings as fractions of the outer radius (the full dial: 285 px)
def rings(ro):
    k = ro / 285.0
    return dict(ro=ro, bez_in=263 * k, step=256 * k, groove_in=247 * k, chap_in=213 * k, band=(209 * k, 214 * k),
                num_r=184 * k, face=213 * k, needle=226 * k, cap=24 * k,
                comp=(0, 126 * k, 60 * k), k=k)

SPEEDO_US = dict(kind='speed', max=200, major=20, mid=10, minor=2, label='MPH', inner=dict(max=320, every=20, label=40))
SPEEDO_METRIC = dict(kind='speed', max=320, major=40, mid=20, minor=5, label='KM/H', inner=dict(max=200, every=10, label=20))
TACH = dict(kind='tach', max=8000, major=1000, mid=500, minor=100, label='1/min x 1000')
START, SWEEP = -135.0, 270.0                              # deg clockwise from 12 o'clock: 0 at 7:30, the top at 4:30
COMP_START, COMP_SWEEP = -120.0, 240.0                    # the complications

# ---------------------------------------------------------------- colours (linear-ish 0..1)
INK = np.array([0.955, 0.945, 0.915])                     # warm white print (no pure white)
INK_DIM = np.array([0.56, 0.57, 0.58])
FACE = np.array([0.034, 0.036, 0.040])
CHAPTER = np.array([0.064, 0.067, 0.073])
METAL = np.array([0.80, 0.82, 0.85])
ORANGE = np.array([1.0, 0.40, 0.10])
RED = np.array([0.93, 0.13, 0.10])
AMBER = np.array([1.0, 0.62, 0.12])
BLUE = np.array([0.25, 0.59, 1.0])


def font(name, px):
    return ImageFont.truetype(os.path.join(FONTS, name), int(round(px)))


class Canvas:
    """A premultiplied RGBA float canvas of n x n final px, drawn at SS x; coordinates relative to the centre."""

    def __init__(self, w, h, cx, cy):
        self.w, self.h, self.cx, self.cy = w, h, cx, cy
        ys, xs = np.mgrid[0:h * SS, 0:w * SS].astype(np.float32)
        self.x = (xs + 0.5) / SS - cx
        self.y = (ys + 0.5) / SS - cy
        self.r = np.hypot(self.x, self.y)
        self.a = np.degrees(np.arctan2(self.x, -self.y))          # 0 at 12 o'clock, clockwise
        self.rgb = np.zeros((h * SS, w * SS, 3), np.float32)
        self.al = np.zeros((h * SS, w * SS), np.float32)

    def over(self, col, cov):
        cov = np.clip(cov, 0, 1).astype(np.float32)
        col = np.asarray(col, np.float32)
        if col.ndim == 1:
            col = col[None, None, :]
        self.rgb = self.rgb * (1 - cov[..., None]) + col * cov[..., None]
        self.al = self.al * (1 - cov) + cov

    def image(self):
        a = self.al.reshape(self.h, SS, self.w, SS).mean(axis=(1, 3))
        c = self.rgb.reshape(self.h, SS, self.w, SS, 3).mean(axis=(1, 3))
        rgb = np.where(a[..., None] > 1e-4, c / np.maximum(a[..., None], 1e-4), 0)
        rgb = np.clip(rgb, 0, 1) ** (1 / 1.0)
        out = np.dstack([rgb * 255, a * 255]).round().clip(0, 255).astype(np.uint8)
        return Image.fromarray(out, 'RGBA')


def edge(d):
    """Coverage of a shape whose signed distance (final px, negative inside) is d, at the supersampled resolution."""
    return np.clip(0.5 - d * SS, 0, 1) if SS > 1 else np.clip(0.5 - d, 0, 1)


def soft(d, w):
    return np.clip(0.5 - d / max(w, 1e-3), 0, 1)


def ring(c, r0, r1):
    return np.minimum(edge(c.r - r1), edge(r0 - c.r))


def noise1d(n, seed, smooth):
    rng = np.random.RandomState(seed)
    v = rng.randn(n)
    if smooth > 1:
        k = np.exp(-np.linspace(-2, 2, smooth) ** 2)
        v = np.convolve(v, k / k.sum(), mode='same')
    return v / (np.abs(v).max() + 1e-6)


def text_mask(c, s, fnt, x, y, angle=0.0, spacing=0, anchor='mm'):
    """A text's coverage on the canvas, centred at (x, y) relative to the centre (final px)."""
    big = ImageFont.truetype(fnt.path, fnt.size * SS)
    w = int(sum(big.getlength(ch) for ch in s) + spacing * SS * max(0, len(s) - 1)) + 8 * SS
    hgt = int(fnt.size * SS * 1.6) + 8 * SS
    im = Image.new('L', (w, hgt), 0)
    d = ImageDraw.Draw(im)
    if spacing:
        tot = sum(big.getlength(ch) for ch in s) + spacing * SS * (len(s) - 1)
        px = (w - tot) / 2.0
        for ch in s:
            d.text((px, hgt / 2.0), ch, font=big, fill=255, anchor='lm')
            px += big.getlength(ch) + spacing * SS
    else:
        d.text((w / 2.0, hgt / 2.0), s, font=big, fill=255, anchor=anchor)
    if angle:
        im = im.rotate(-angle, resample=Image.BICUBIC, expand=True)
    m = np.zeros(c.al.shape, np.float32)
    X = int(round((c.cx + x) * SS - im.size[0] / 2.0))
    Y = int(round((c.cy + y) * SS - im.size[1] / 2.0))
    arr = np.asarray(im, np.float32) / 255.0
    x0, y0 = max(0, X), max(0, Y)
    x1, y1 = min(m.shape[1], X + arr.shape[1]), min(m.shape[0], Y + arr.shape[0])
    if x1 > x0 and y1 > y0:
        m[y0:y1, x0:x1] = arr[y0 - Y:y1 - Y, x0 - X:x1 - X]
    return m


def blur(m, px):
    im = Image.fromarray((np.clip(m, 0, 1) * 255).astype(np.uint8), 'L').filter(ImageFilter.GaussianBlur(px * SS))
    return np.asarray(im, np.float32) / 255.0


def shift(m, dx, dy):
    out = np.zeros_like(m)
    dx, dy = int(round(dx * SS)), int(round(dy * SS))
    h, w = m.shape
    out[max(0, dy):h + min(0, dy), max(0, dx):w + min(0, dx)] = m[max(0, -dy):h - max(0, dy), max(0, -dx):w - max(0, dx)]
    return out


def lit(base, c, k_top=0.6):
    """A lighting factor for a curved metal surface lit from above."""
    up = -c.y / np.maximum(c.r, 1e-3)
    return base * (1 + k_top * up)


# ---------------------------------------------------------------- the parts of a dial

def chrome(c, t, a, k_spec=1.0):
    """Brightness of polished metal on a rounded profile: t 0..1 across it (inner to outer), a the angle (radians).
    The surface tilts inward at the inner edge and outward at the outer; it reflects a studio: a broad soft light above
    the driver, a dimmer one low in front, a dark floor."""
    nr = np.sin(np.pi * (t - 0.5)) * 0.92
    nz = np.sqrt(np.clip(1 - nr ** 2, 0, 1))
    nx, ny = nr * np.sin(a), -nr * np.cos(a)
    l1 = np.clip(nx * -0.25 + ny * -0.72 + nz * 0.65, 0, 1)
    l2 = np.clip(nx * 0.15 + ny * 0.80 + nz * 0.58, 0, 1)
    return 0.07 + 0.30 * nz ** 2 + k_spec * (1.05 * l1 ** 10 + 0.30 * l1 ** 2 + 0.38 * l2 ** 8)


def bezel(c, R):
    """Polished metal: a rounded ring with fine circular brushing lit by a studio from above, a bright lip and a dark
    inner step."""
    ro, ri = R['ro'], R['bez_in']
    t = np.clip((c.r - ri) / (ro - ri), 0, 1)
    a = np.radians(c.a)
    L = chrome(c, t, a)
    brush_n = noise1d(int(ro * SS * 4) + 8, 7, 3)
    idx = np.clip((c.r * SS * 4).astype(np.int32), 0, len(brush_n) - 1)
    L = L * (1 + 0.10 * brush_n[idx])
    col = METAL[None, None, :] * np.clip(L, 0, 1.25)[..., None]
    c.over(np.clip(col, 0, 1), ring(c, ri, ro))
    # the lip: a fine bright line on the outer edge, a dark line where the bezel meets the step
    c.over(np.array([0.95, 0.96, 0.98]), ring(c, ro - 1.3, ro - 0.4) * (0.25 + 0.6 * np.clip(-np.cos(a) * -1, 0, 1)))
    c.over(np.array([0.0, 0.0, 0.0]), ring(c, ri, ri + 1.0) * 0.9)
    c.over(np.array([0.85, 0.86, 0.88]), ring(c, ri + 1.0, ri + 1.7) * (0.15 + 0.5 * np.clip(np.cos(a), 0, 1)))


def step_and_groove(c, R, accent):
    """The dark step under the bezel and the groove of the accent ring (lit by the app on the rev counter)."""
    ri, st, gi = R['bez_in'], R['step'], R['groove_in']
    t = np.clip((c.r - st) / (ri - st), 0, 1)
    c.over(np.array([0.012, 0.013, 0.015])[None, None, :] + (0.05 * t ** 3)[..., None], ring(c, st, ri))
    # the groove: recessed, a faint light catch on its lower inner wall
    g = np.clip((c.r - gi) / (st - gi), 0, 1)
    shade = 0.018 + 0.018 * np.exp(-((g - 0.15) / 0.12) ** 2) * np.clip(c.y / np.maximum(c.r, 1), 0, 1)
    c.over(np.ones(3) * shade[..., None], ring(c, gi, st))
    if accent:   # the unlit light pipe: a faint warm line in the groove
        mid = (gi + st) / 2.0
        span = (c.a >= START + SWEEP * 0.5 - 1) & (c.a <= START + SWEEP + 1)     # 4000 rpm round to the top
        c.over(np.array([0.11, 0.075, 0.05]), ring(c, mid - 1.6, mid + 1.6) * span * 0.55)
    c.over(np.array([0.30, 0.31, 0.33]), ring(c, gi - 0.7, gi + 0.5) * 0.5)


def chapter(c, R):
    """The flat chapter ring the ticks sit on, a touch lighter than the face, and the face with its circular grain."""
    gi, ci = R['groove_in'], R['chap_in']
    tc = np.clip((c.r - ci) / (gi - ci), 0, 1)
    col = CHAPTER[None, None, :] * (0.92 + 0.16 * tc)[..., None] * (1 + 0.18 * (-c.y / np.maximum(c.r, 1)))[..., None]
    c.over(col, edge(c.r - gi))
    # the face: black with a fine circular grain (azurage), a soft sheen at the top, darker toward the chapter
    grain = 0.010 * np.sin(2 * np.pi * c.r / 2.6) + 0.004 * np.sin(2 * np.pi * c.r / 7.1)
    sheen = 0.035 * np.exp(-((c.x / (ci * 0.9)) ** 2 + ((c.y + ci * 0.42) / (ci * 0.55)) ** 2))
    vign = 1 - 0.35 * np.clip((c.r / ci) ** 4, 0, 1)
    col = (FACE[None, None, :] + (grain + sheen)[..., None]) * vign[..., None]
    c.over(np.clip(col, 0, 1), edge(c.r - ci))
    # a thin bright line between the face and the chapter ring, as a step in the metal
    c.over(np.array([0.36, 0.37, 0.39]), ring(c, ci - 0.6, ci + 0.6) * (0.35 + 0.35 * np.clip(-c.y / np.maximum(c.r, 1), 0, 1)))


def ticks(c, R, scale):
    """Applied ticks on the chapter ring: major, mid and minor, each a bevelled bar with a soft shadow."""
    gi = R['groove_in'] - 2.0 * R['k']
    k = R['k']
    mx = float(scale['max'])
    step = scale['minor']
    n = int(round(mx / step))
    pos = (c.a - START) / SWEEP * mx                      # the scale value under each pixel
    i = np.clip(np.round(pos / step), 0, n)
    v = i * step
    ang = START + SWEEP * v / mx
    dang = np.radians(c.a - ang)
    across = np.abs(dang) * c.r                          # px from the tick's centre line
    is_major = np.isclose(np.mod(v, scale['major']), 0)
    is_mid = np.isclose(np.mod(v, scale['mid']), 0) & ~is_major
    length = np.where(is_major, 24 * k, np.where(is_mid, 16 * k, 9 * k))
    half = np.where(is_major, 2.4 * k, np.where(is_mid, 1.35 * k, 0.7 * k))
    r_in = gi - length
    inside = (c.a >= START - 3) & (c.a <= START + SWEEP + 3)
    d = np.maximum(np.maximum(across - half, r_in - c.r), c.r - gi)
    cov = edge(d) * inside
    # shadow under the applied ticks (down and right)
    shadow = blur(shift(cov * (is_major | is_mid), 1.2 * k, 2.0 * k), 1.6 * k)
    c.over(np.zeros(3), shadow * 0.75)
    side = np.sign(dang) * np.sign(np.cos(np.radians(c.a)) + 0.2)
    bevel = np.where(is_major, 0.86 + 0.16 * side * np.clip(across / np.maximum(half, 0.5), 0, 1), 1.0)
    col = np.where((is_major | is_mid)[..., None], INK[None, None, :] * bevel[..., None], (INK * 0.62)[None, None, :])
    c.over(col, cov)


def numerals(c, R, scale):
    k = R['k']
    if scale['kind'] == 'tach':
        f = font('BarlowSemiCondensed-Medium.ttf', 50 * k)
        vals = list(range(0, 9))
        lab = lambda v: str(v)
        at = lambda v: v * 1000
        rr = R['num_r']
    else:
        f = font('BarlowSemiCondensed-Medium.ttf', (34 if scale['max'] <= 200 else 30) * k)
        vals = list(range(0, scale['max'] + 1, scale['major']))
        lab = lambda v: str(v)
        at = lambda v: v
        rr = R['num_r'] - (2 if scale['max'] <= 200 else 4) * k
    m = np.zeros(c.al.shape, np.float32)
    for v in vals:
        a = math.radians(START + SWEEP * at(v) / float(scale['max']))
        # numbers wider than tall sit a little further in
        s = lab(v)
        rad = rr - (len(s) - 1) * 6 * k * abs(math.sin(a))
        m = np.maximum(m, text_mask(c, s, f, rad * math.sin(a), -rad * math.cos(a)))
    c.over(np.zeros(3), blur(shift(m, 1.0 * k, 2.2 * k), 2.0 * k) * 0.8)
    # applied: lighter at the top of each glyph, a hair darker at the foot
    grad = (1.0 + 0.06 * np.clip(-c.y / (R['face']), -1, 1))[..., None]
    c.over(INK[None, None, :] * grad, m)


def inner_scale(c, R, scale):
    """The speedometer's second scale inside the numbers (km/h on an mph dial, mph on a km/h one), small and grey."""
    inn = scale.get('inner')
    if not inn:
        return
    k = R['k']
    conv = (1 / MI2KM) if scale['max'] <= 200 else MI2KM      # inner unit -> outer unit
    r1, r0 = 146 * k, 139 * k
    mx = float(scale['max'])
    vals = list(range(0, inn['max'] + 1, inn['every']))
    m = np.zeros(c.al.shape, np.float32)
    for v in vals:
        o = v * conv
        if o > mx + 1e-6:
            continue
        a = START + SWEEP * o / mx
        da = np.radians(c.a - a)
        across = np.abs(da) * c.r
        lab = v % inn['label'] == 0
        d = np.maximum(np.maximum(across - (0.9 if lab else 0.55) * k, (r0 - (3 * k if lab else 0)) - c.r), c.r - r1)
        m = np.maximum(m, edge(d) * (np.abs(da) < 0.5))
    c.over(INK_DIM * 0.95, m)
    f = font('Barlow-Medium.ttf', 14 * k)
    t = np.zeros(c.al.shape, np.float32)
    for v in vals:
        o = v * conv
        if o > mx + 1e-6 or v % inn['label'] or v == 0:
            continue
        a = math.radians(START + SWEEP * o / mx)
        rr = 124 * k
        t = np.maximum(t, text_mask(c, str(v), f, rr * math.sin(a), -rr * math.cos(a)))
    c.over(INK_DIM, t)
    # the arc the small ticks hang from
    on = (c.a >= START) & (c.a <= START + SWEEP * min(1, inn['max'] * conv / mx))
    c.over(INK_DIM * 0.8, ring(c, r1 - 0.5, r1 + 0.5) * on * 0.7)


def labels(c, R, scale):
    k = R['k']
    f = font('Barlow-Medium.ttf', 15 * k)
    if scale['kind'] == 'tach':
        c.over(INK_DIM, text_mask(c, '1/min \u00d7 1000', f, 0, -78 * k, spacing=1.2 * k))
    else:
        c.over(INK_DIM, text_mask(c, scale['label'], f, 0, -60 * k, spacing=2.6 * k))
        un = 'km/h' if scale['max'] <= 200 else 'mph'
        c.over(INK_DIM * 0.85, text_mask(c, un, font('Barlow-Medium.ttf', 12.5 * k), 0, -40 * k, spacing=1.0 * k))


def m_stripe(c, R):
    """A short tricolour line under the rev counter's label."""
    k = R['k']
    y0 = -58 * k
    cols = [np.array([0.30, 0.65, 1.0]), np.array([0.10, 0.22, 0.62]), np.array([0.90, 0.12, 0.12])]
    wseg, gap = 11 * k, 1.6 * k
    x = -(3 * wseg + 2 * gap) / 2.0
    for col in cols:
        d = np.maximum(np.maximum(x - c.x, c.x - (x + wseg)), np.abs(c.y - y0) - 1.6 * k)
        c.over(col, edge(d) * 0.9)
        x += wseg + gap


def complication(c, R, kind):
    """A small sub-dial in the dial's foot: recessed, a fine polished ring, a scale with colour zones, its label.
    The needle and the reading are the app's (chrono.js subneedle, a text widget)."""
    k = R['k']
    ox, oy, rr = R['comp']
    x, y = c.x - ox, c.y - oy
    r = np.hypot(x, y)
    a = np.degrees(np.arctan2(x, -y))
    # its shadow on the face, then the polished ring
    c.over(np.zeros(3), soft(r - (rr + 3 * k), 4 * k) * 0.55)
    t = np.clip((r - (rr - 3.2 * k)) / (3.2 * k), 0, 1)
    L = (0.35 + 0.65 * np.exp(-((t - 0.55) / 0.3) ** 2)) * (0.55 + 0.45 * (-y / np.maximum(r, 1)))
    c.over(METAL[None, None, :] * np.clip(L, 0.1, 1.1)[..., None], np.minimum(edge(r - rr), edge((rr - 3.2 * k) - r)))
    # the recessed face: darker, an inner shadow from the top edge, the same circular grain
    inner = rr - 3.2 * k
    sh = np.clip(1 - (r / inner), 0, 1)
    top = np.clip(-y / np.maximum(r, 1), 0, 1) * np.clip((r - inner * 0.72) / (inner * 0.28), 0, 1)
    grain = 0.008 * np.sin(2 * np.pi * r / 1.9)
    col = (np.array([0.022, 0.023, 0.026])[None, None, :] + grain[..., None]) * (1 - 0.65 * top)[..., None]
    c.over(np.clip(col, 0, 1), edge(r - inner))
    # the scale: an arc of fine ticks, zones painted along its outside
    r1, r0 = inner - 3.5 * k, inner - 9.5 * k
    on = (a >= COMP_START - 2) & (a <= COMP_START + COMP_SWEEP + 2)
    if kind == 'fuel':
        n, majors = 16, 4                               # eighths... a tick every 1/16, major at quarters
        zones = [(0.0, 0.125, AMBER)]
        texts = [('E', 0.0), ('F', 1.0)]
        name = 'FUEL'
    else:
        # oil, 120..300 F (the needle's range in chrono.js): blue under 160, orange 235..260, red over 260
        n, majors = 18, 3
        lo, hi = 120.0, 300.0
        f = lambda v: (v - lo) / (hi - lo)
        zones = [(0.0, f(160), BLUE), (f(235), f(260), AMBER), (f(260), 1.0, RED)]
        texts = []
        name = 'OIL'
    pos = (a - COMP_START) / COMP_SWEEP
    for z0, z1, col in zones:
        inz = (pos >= z0) & (pos <= z1)
        c.over(col, np.minimum(edge(r - (r1 + 0.3 * k)), edge((r1 - 3.2 * k) - r)) * inz * on * 0.95)
    i = np.clip(np.round(pos * n), 0, n)
    tang = COMP_START + COMP_SWEEP * i / n
    across = np.abs(np.radians(a - tang)) * r
    maj = np.isclose(np.mod(i, n / majors), 0)
    half = np.where(maj, 1.25 * k, 0.6 * k)
    rin = np.where(maj, r0, r0 + 3 * k)
    d = np.maximum(np.maximum(across - half, rin - r), r - r1)
    c.over(INK * np.where(maj, 1.0, 0.7)[..., None], edge(d) * on)
    fs = font('Barlow-Medium.ttf', 12 * k)
    for s, p in texts:
        an = math.radians(COMP_START + COMP_SWEEP * p)
        rr2 = inner - 20 * k
        c.over(INK_DIM, text_mask(c, s, fs, ox + rr2 * math.sin(an), oy - rr2 * math.cos(an)))
    c.over(INK_DIM, text_mask(c, name, font('Barlow-Medium.ttf', 10.5 * k), ox, oy - 20 * k, spacing=1.6 * k))


def glass(c, R):
    """A faint reflection on the glass: a broad soft band across the upper left and a thin crescent under the bezel."""
    ri = R['step']
    g = (c.x * 0.55 + c.y) / ri
    band = np.exp(-((g + 0.55) / 0.22) ** 2) * np.clip(1 - (c.r / ri) ** 6, 0, 1)
    c.over(np.ones(3), band * 0.028)
    cres = np.clip(1 - np.abs(c.r - (ri - 6 * R['k'])) / (5 * R['k']), 0, 1) * np.clip(-c.y / np.maximum(c.r, 1) - 0.25, 0, 1)
    c.over(np.ones(3), cres * 0.045)


def dial(view, scale, comp):
    """One whole dial picture, (2 ro + 2 pad) square, the dial's centre in its middle."""
    R = rings(view['ro'])
    pad = 4
    n = int(2 * (R['ro'] + pad))
    c = Canvas(n, n, n / 2.0, n / 2.0)
    # a soft halo of dark round the bezel so the edge reads on the black screen
    c.over(np.zeros(3), soft(c.r - (R['ro'] + 2.5), 3.0) * 0.9)
    chapter(c, R)
    step_and_groove(c, R, scale['kind'] == 'tach')
    bezel(c, R)
    compact = view is MAPV                                # the map view's dials: the gear / speed go where the labels were
    if not compact:
        inner_scale(c, R, scale)
    ticks(c, R, scale)
    numerals(c, R, scale)
    if not compact:
        labels(c, R, scale)
    if scale['kind'] == 'tach' and not compact:
        m_stripe(c, R)
    complication(c, R, comp)
    glass(c, R)
    return c.image()


def cap(ro):
    """The domed centre cap over the needle (an image layer above the needle's)."""
    R = rings(ro)
    rc = R['cap']
    n = int(2 * (rc + 8))
    c = Canvas(n, n, n / 2.0, n / 2.0)
    c.over(np.zeros(3), soft(np.hypot(c.x - 1.0, c.y - 3.0) - rc, 3.5) * 0.7)
    t = np.clip(c.r / rc, 0, 1)
    a = np.radians(c.a)
    # polished outer ring, then a dark dished centre with a highlight
    L = 0.35 + 0.55 * np.exp(-((t - 0.86) / 0.10) ** 2) * (0.65 + 0.35 * np.cos(a)) + 0.25 * np.clip(-c.y / rc, 0, 1)
    c.over(METAL[None, None, :] * np.clip(L, 0, 1.15)[..., None], edge(c.r - rc))
    ci = rc * 0.66
    hl = np.exp(-(((c.x + ci * 0.3) / (ci * 0.5)) ** 2 + ((c.y + ci * 0.38) / (ci * 0.38)) ** 2))
    col = np.array([0.05, 0.05, 0.055])[None, None, :] + (0.30 * hl)[..., None]
    c.over(col, edge(c.r - ci))
    c.over(np.zeros(3), ring(c, ci - 0.4, ci + 0.8) * 0.8)
    c.over(ORANGE, edge(c.r - rc * 0.16) * 0.9)
    return c.image()


GW, GH, GRAD, GBEZ = 178, 214, 22, 7                       # the gear window: inner w, h, corner radius, frame width


def rbox(c, w, h, r):
    """Signed distance to a rounded rectangle w x h centred on the canvas centre."""
    qx = np.abs(c.x) - (w / 2.0 - r)
    qy = np.abs(c.y) - (h / 2.0 - r)
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r


def gear_window():
    """The gear's window in the centre, as a watch's date window: a recessed dark well under a polished bevelled frame."""
    pad = 10
    n_w, n_h = GW + 2 * GBEZ + 2 * pad, GH + 2 * GBEZ + 2 * pad
    c = Canvas(n_w, n_h, n_w / 2.0, n_h / 2.0)
    d_out = rbox(c, GW + 2 * GBEZ, GH + 2 * GBEZ, GRAD + GBEZ)
    d_in = rbox(c, GW, GH, GRAD)
    c.over(np.zeros(3), soft(d_out - 3, 5) * 0.9)
    # the frame: a rounded bevel, lit from above (its normal from the distance field's gradient)
    t = np.clip(-d_out / GBEZ, 0, 1)                    # 0 at the outer edge, 1 at the inner
    gy, gx = np.gradient(d_out)
    nlen = np.hypot(gx, gy) + 1e-6
    ux, uy = gx / nlen, gy / nlen                       # outward
    nr = np.sin(np.pi * (0.5 - t)) * 0.9                # outer half tilts out, inner half in
    nz = np.sqrt(np.clip(1 - nr ** 2, 0, 1))
    nx, ny = nr * ux, nr * uy
    l1 = np.clip(nx * -0.2 + ny * -0.75 + nz * 0.63, 0, 1)
    l2 = np.clip(ny * 0.8 + nz * 0.6, 0, 1)
    L = 0.07 + 0.3 * nz ** 2 + 1.0 * l1 ** 10 + 0.3 * l1 ** 2 + 0.35 * l2 ** 8
    c.over(METAL[None, None, :] * np.clip(L, 0, 1.2)[..., None], np.minimum(edge(d_out), edge(-d_in)))
    # the well: near black, a shadow from the frame's top edge, a fine grain
    top = np.clip(1 - (c.y + GH / 2.0) / 40.0, 0, 1) ** 2
    grain = 0.006 * np.sin(2 * np.pi * c.y / 2.2)
    col = np.array([0.028, 0.029, 0.032])[None, None, :] * (1 - 0.6 * top)[..., None] + grain[..., None]
    c.over(np.clip(col, 0, 1), edge(d_in))
    c.over(np.zeros(3), np.clip(1 - np.abs(d_in + 1.0) / 1.2, 0, 1) * 0.9 * edge(d_in))
    return c.image()


# ---------------------------------------------------------------- the app-side assets

def png_json(im):
    b = io.BytesIO()
    im.save(b, 'PNG', optimize=True)
    return {'w': im.size[0], 'h': im.size[1], 'png': base64.b64encode(b.getvalue()).decode('ascii')}


def write_art(app):
    out = os.path.join(app, 'art')
    os.makedirs(out, exist_ok=True)
    made = {}
    jobs = [
        ('ch_speed_us', FULL, SPEEDO_US, 'fuel'), ('ch_speed_metric', FULL, SPEEDO_METRIC, 'fuel'), ('ch_tach', FULL, TACH, 'oil'),
        ('ch_speed_us_s', MAPV, SPEEDO_US, 'fuel'), ('ch_speed_metric_s', MAPV, SPEEDO_METRIC, 'fuel'), ('ch_tach_s', MAPV, TACH, 'oil'),
    ]
    only = os.environ.get('CHRONO_ONLY')
    for name, view, scale, comp in jobs:
        if only and only not in name:
            continue
        im = dial(view, scale, comp)
        made[name] = im
    for name, ro in (('ch_cap', FULL['ro']), ('ch_cap_s', MAPV['ro'])):
        made[name] = cap(ro)
    made['ch_gearwin'] = gear_window()
    for name, im in made.items():
        with open(os.path.join(out, name + '.json'), 'w') as f:
            json.dump(png_json(im), f)
        if os.environ.get('CHRONO_PNG'):
            im.save(os.path.join(os.environ['CHRONO_PNG'], name + '.png'))
    return made


# ---------------------------------------------------------------- the layout

def build(fonts):
    cell = lambda f: fonts[f]['cellHeight']
    base = lambda f: fonts[f]['baseline']
    widgets = []

    def add(d, **kw):
        d.update({k: v for k, v in kw.items() if v is not None})
        widgets.append(d)
        return d

    def text(id_, x, baseline, w, t, font, color='fg', align='left', **kw):
        """A text box w wide whose glyphs sit on baseline; x is its left (align left), right (right) or middle (center)."""
        x0 = x if align == 'left' else x - w if align == 'right' else x - w / 2.0
        return add({'id': id_, 'type': 'text', 'z': 4, 'x': int(round(x0)), 'y': int(round(baseline - base(font))), 'w': int(w),
                    'h': cell(font), 'text': t, 'font': font, 'color': color, 'align': align, 'conn': 3}, **kw)

    def art(id_, name, cx, cy, size, z, toggle, conn=1, **kw):
        n = size
        return add({'id': id_, 'type': 'art', 'art': name, 'class': 'content', 'z': z, 'x': int(round(cx - n / 2.0)),
                    'y': int(round(cy - n / 2.0)), 'w': n, 'h': n, 'own': True, 'toggle': toggle, 'conn': conn}, **kw)

    temp_zones = lambda sig, hot, warn=None, cold=None: [z for z in (
        dict(signal=sig, above=F2C(hot), color='hot'), dict(signal=sig, above=F2C(warn), color='warn') if warn else None,
        dict(signal=sig, below=F2C(cold), color='cold') if cold else None) if z]
    OIL_Z = temp_zones('oil', 260, 235, 160)
    WATER_Z = temp_zones('coolant', 240, None, 160)
    IAT_Z = temp_zones('intake', 180)
    LOW_RANGE = dict(signal='range', below=round(50 * MI2KM, 2), color='low')

    # the backdrop: flat near-black over BMW's gauges, the map window cut while the map shows; the strip either side of
    # BMW's gear window
    add({'id': 'bg', 'type': 'fill', 'class': 'content', 'z': 0, 'x': 0, 'y': 0, 'w': W, 'h': H, 'color': 'bg',
         'hole': MAP, 'holeWhen': 'mapUp', 'holeInset': 0, 'holeRadius': 18, 'holeAim': [0.5, 0.5], 'conn': 1})
    add({'id': 'strip_cover_l', 'type': 'fill', 'class': 'content', 'z': 0, 'x': 0, 'y': H, 'w': GEAR_GAP[0], 'h': 720 - H,
         'color': 'bg', 'stripRow': 'l', 'conn': 1})
    add({'id': 'strip_cover_r', 'type': 'fill', 'class': 'content', 'z': 0, 'x': GEAR_GAP[1], 'y': H, 'w': W - GEAR_GAP[1],
         'h': 720 - H, 'color': 'bg', 'stripRow': 'r', 'conn': 1})

    for vname, V, when in (('', FULL, '!mapUp'), ('_s', MAPV, 'mapUp')):
        R = rings(V['ro'])
        k = R['k']
        n = int(2 * (R['ro'] + 4))
        lx, rx, cy = V['lx'], V['rx'], V['cy']
        # the dials (the speedometer's scale by the units)
        art('speedo_us' + vname, 'ch_speed_us' + vname, lx, cy, n, 1, when + '&units=us')
        art('speedo_km' + vname, 'ch_speed_metric' + vname, lx, cy, n, 1, when + '&!units=us')
        art('tach' + vname, 'ch_tach' + vname, rx, cy, n, 1, when)
        # the live red zone and shift ring, over the dial: from 3000 rpm (12 o'clock is 4000) round to the top
        ro_live = R['step'] + 1
        x0 = int(rx) - 6                                  # the live marks start at 4000 rpm, 12 o'clock
        add({'id': 'tachlive' + vname, 'type': 'tachlive', 'class': 'content', 'z': 2, 'x': x0, 'y': int(cy - ro_live) - 1,
             'w': int(rx + ro_live + 2 - x0), 'h': int(ro_live * math.cos(math.radians(45)) + ro_live) + 3,
             'center': [rx, cy], 'band': [round(R['band'][0], 2), round(R['band'][1], 2)],
             'ring': [round(R['groove_in'] + 1.6 * k, 2), round(R['step'] - 1.6 * k, 2)], 'scale': [START, SWEEP, 8000],
             'segment': 250, 'ringSpan': 1500, 'ringFrom': 4000, 'yellow': 200, 'coldLimit': [F2C(120), F2C(160), 4000],
             'own': True, 'toggle': when, 'conn': 1})
        # the needles: Vetro's rneedle (on the car since 0.26), orange, its tip into the major ticks
        nr = round(250 * k, 1)
        half = int(nr + 10)
        for id_, cx, extra in (('needle_s' + vname, lx, dict(signal='speed', max=200, metricMax=320)), ('needle_t' + vname, rx, {})):
            add(dict({'id': id_, 'type': 'rneedle', 'class': 'content', 'z': 6, 'x': cx - half, 'y': cy - half, 'w': 2 * half,
                      'h': 2 * half, 'tach': [cx, cy, nr, START, SWEEP, 8], 'col': [1.0, 0.36, 0.09], 'toggle': when,
                      'conn': 2}, **extra))
        # the caps over the needles' hubs
        capn = int(2 * (R['cap'] + 8))
        art('cap_s' + vname, 'ch_cap' + vname, lx, cy, capn, 7, when, conn=2)
        art('cap_t' + vname, 'ch_cap' + vname, rx, cy, capn, 7, when, conn=2)
        # the complications: fuel in the speedometer, oil in the rev counter
        ox, oy, cr = R['comp']
        sub = int(2 * (cr - 2))
        # the needle and its reading under the cap in one painted layer each (the range, amber under 50 miles; the oil in
        # Sweep's colours)
        for id_, cx, sig, lo, hi, txt, zones in (('fuelneedle' + vname, lx, 'fuel', 0, 1, '{{range}} {{u:dist}}', [LOW_RANGE]),
                                                 ('oilneedle' + vname, rx, 'oil', F2C(120), F2C(300), '{{oil}}{{u:temp}}', OIL_Z)):
            add({'id': id_, 'type': 'subneedle', 'class': 'content', 'z': 3, 'x': int(cx - sub / 2), 'y': int(cy + oy - sub / 2),
                 'w': sub, 'h': sub, 'center': [cx, cy + oy], 'len': round(44 * k, 1), 'cap': round(6 * k, 1),
                 'scale': [COMP_START, COMP_SWEEP], 'signal': sig, 'min': lo, 'max': hi, 'text': txt,
                 'font': 'ch_word', 'spacing': 1, 'dy': round(25 * k, 1), 'color': 'dim', 'lowWhen': zones,
                 'own': True, 'toggle': when, 'conn': 2})

    # ------------------------------------------------ full view: the digital centre
    F = '!mapUp'
    CX = 960
    GR = (CX, 222)
    gwn = (GW + 2 * GBEZ + 20, GH + 2 * GBEZ + 20)
    add({'id': 'gearwin', 'type': 'art', 'art': 'ch_gearwin', 'class': 'content', 'z': 1, 'x': GR[0] - gwn[0] // 2,
         'y': GR[1] - gwn[1] // 2, 'w': gwn[0], 'h': gwn[1], 'toggle': F, 'conn': 2})
    text('gear', CX, GR[1] + 68, 170, '{{gearnum}}', 'ch_gear', 'fg', 'center', toggle=F, hotWhen='now', color2='chrome')
    text('prog', CX, GR[1] + GH / 2 + GBEZ + 34, 200, '{{progWord}}', 'ch_word', 'dim', 'center', toggle=F, spacing=3)
    text('speed', CX, 468, 220, '{{speed}}', 'ch_speed', 'fg', 'center', toggle=F)
    text('speed_u', CX, 498, 120, '{{u:speedLc}}', 'ch_unit', 'dim', 'center', toggle=F)
    add({'id': 'rule_c', 'type': 'rule', 'class': 'content', 'z': 4, 'x': 760, 'y': 522, 'w': 400, 'h': 3, 'color': [150, 152, 158],
         'alpha': 0.45, 'toggle': F, 'conn': 3})
    # now playing: the album art, the song and artist beside it, the progress under them
    COV, CVX, CVY = 100, 742, 538
    add({'id': 'np_cover', 'type': 'cover', 'class': 'content', 'z': 4, 'x': CVX, 'y': CVY, 'w': COV, 'h': COV, 'radius': 10,
         'own': True, 'toggle': F, 'conn': 2})
    TX = CVX + COV + 18
    TW = 1192 - TX
    text('np_title', TX, CVY + 26, TW, '{{mediaTitle}}', 'ch_title', 'fg', toggle=F, showWhen='media', ellipsis=True)
    text('np_artist', TX, CVY + 54, TW, '{{mediaArtist}}', 'ch_artist', 'dim', toggle=F, showWhen='media', ellipsis=True)
    add({'id': 'np_prog', 'type': 'chprog', 'class': 'content', 'z': 4, 'x': TX, 'y': CVY + 70, 'w': TW, 'h': 7, 'toggle': F,
         'showWhen': 'media', 'conn': 3})
    text('np_el', TX, CVY + 98, 90, '{{mediaElapsed}}', 'ch_small', 'dim', toggle=F, showWhen='media')
    text('np_left', TX + TW, CVY + 98, 90, '{{mediaLeft}}', 'ch_small', 'dim', 'right', toggle=F, showWhen='media')
    text('np_none', TX, CVY + 56, TW, 'Nothing playing', 'ch_artist', 'dim', toggle=F, showWhen='!media')

    # ------------------------------------------------ map view: the gear and speed in the small dials, the song under the map
    M = 'mapUp'
    V = MAPV
    k = rings(V['ro'])['k']
    text('gear_s', V['rx'], V['cy'] - 28, 120, '{{gearnum}}', 'ch_gear_s', 'fg', 'center', toggle=M, hotWhen='now', color2='chrome')
    text('speed_s', V['lx'], V['cy'] - 34, 140, '{{speed}}', 'ch_speed_s', 'fg', 'center', toggle=M)
    text('speed_su', V['lx'], V['cy'] + 38, 80, '{{u:speedLc}}', 'ch_small', 'dim', 'center', toggle=M)
    text('prog_s', V['rx'], V['cy'] + 38, 120, '{{progWord}}', 'ch_word', 'dim', 'center', toggle=M, spacing=2)
    text('np_line', CX, MAP[1] + MAP[3] + 34, 880, '{{mediaTitle}}  ·  {{mediaArtist}}', 'ch_small', 'fg', 'center', toggle=M,
         showWhen='media', ellipsis=True)

    # ------------------------------------------------ the strip: water, intake and boost left of BMW's gear window, the outside
    # temperature right of it (both views)
    SY = 700
    def reading(id_, x, label, lw, val, unit, zones, row, rate=None):
        text(id_ + '_l', x, SY, lw, label, 'ch_word', 'dim', stripRow=row, spacing=2)
        text(id_ + '_v', x + lw + 66, SY + 2, 60, val, 'ch_val', 'fg', 'right', stripRow=row, lowWhen=zones, rate=rate)
        text(id_ + '_u', x + lw + 70, SY, 48, unit, 'ch_small', 'dim', stripRow=row)
    reading('water', 120, 'WATER', 70, '{{coolant}}', '{{u:temp}}', WATER_Z, 'l')
    reading('iat', 352, 'INTAKE', 76, '{{intake}}', '{{u:temp}}', IAT_Z, 'l')
    reading('boost', 668, 'BOOST', 68, '{{boost}}', '{{u:boostLc}}', None, 'l')
    text('clock_v', 1660, SY + 2, 100, '{{time}}', 'ch_val', 'fg', 'right', stripRow='r', rate=1000)
    text('clock_u', 1664, SY, 40, '{{ampm}}', 'ch_small', 'dim', stripRow='r', rate=1000)
    reading('amb', 1716, 'OUT', 36, '{{ambientN}}', '{{u:temp}}', None, 'r', rate=5000)

    return {
        'schemaVersion': 2,
        'name': 'Chrono',
        'theme': 'chrono',
        'redline': None,
        '_about': 'A semi-analog cluster after a fine watch, generated by tools/gen_chrono.py (edit that and regenerate): two '
                  'dials as pictures (hud/art, image layers) under Vetro\'s rneedle needles, a fuel and an oil complication, '
                  'the red zone and shift ring painted by the app (chrono.js), a digital centre with the gear, the speed and '
                  'now playing; with the Waze map up the dials shrink to the sides and the map shows 1:1 between them.',
        'widgets': widgets,
    }


if __name__ == '__main__':
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    app = os.path.join(root, 'apps', 'cluster_themes', 'hud')
    if not os.environ.get('CHRONO_NO_ART'):
        made = write_art(app)
        print('art:', ', '.join('%s %dx%d' % (k, v.size[0], v.size[1]) for k, v in sorted(made.items())))
    fonts = {}
    for f in ('ch_gear', 'ch_gear_s', 'ch_speed', 'ch_speed_s', 'ch_val', 'ch_comp', 'ch_word', 'ch_small', 'ch_unit', 'ch_title',
              'ch_artist'):
        j = json.load(open(os.path.join(app, 'fonts', f + '.json')))
        fonts[f] = {'cellHeight': j['cellHeight'], 'baseline': j['baseline']}
    lay = build(fonts)
    lay.pop('redline')
    path = os.path.join(app, 'layouts', 'chrono.json')
    with open(path, 'w') as f:
        json.dump(lay, f, indent=2)
        f.write('\n')
    print('wrote %s: %d widgets' % (path, len(lay['widgets'])))
