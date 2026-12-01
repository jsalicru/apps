"""gen_calibre.py - writes apps/cluster_themes/hud/layouts/calibre.json and the dial art in apps/cluster_themes/hud/art/

Calibre (jsalicru, Dec 1 2026): an instrument cluster built like a fine mechanical movement, with the digital read-outs
set into it. A large rev counter in the middle, open-worked: a blasted titanium bridge (a ring, its spokes, the gear's
window) over a dark Clou de Paris base plate, the numerals printed on a sapphire ring floating over it, applied polished
batons on a black chapter ring, a brushed bezel with a light pipe under it for the shift light. A smaller speedometer at
the left (its window shows the speed) and a register at the right: the oil temperature over the top, the fuel under,
the oil reading and range in its centre. With the Waze map up the map takes the middle at its own pixels (940 x 480)
and the rev counter and speedometer move to the sides, smaller.

Nothing here is a new shader. The dials are pictures made here (tools/calibre_render.py) and sent once as image layers
("art"); the two main needles are Vetro's rneedle shader, already proven on the car; the register's hands, the red zone
that follows the oil temperature and the shift light are painted by the app (shared/chrono.js) into small image layers.

    python3 tools/gen_calibre.py .          (needs numpy and Pillow; the car needs neither)
"""
import base64
import io
import json
import math
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import calibre_render as cr  # noqa: E402

FONTS = os.path.join(HERE, 'fonts-src')
F_NUM = os.path.join(FONTS, 'InterDisplay-Light.otf')
F_REG = os.path.join(FONTS, 'InterDisplay-Regular.otf')
F_MED = os.path.join(FONTS, 'InterDisplay-Medium.otf')

# ---------------------------------------------------------------- geometry (target px, the 1920x720 panel)
W, H = 1920, 660                                          # the strip under y 660 is covered flat, BMW's gear gap left open
GEAR_GAP = (1214, 1525)
MAP = [490, 132, 940, 480]                                # the map window: x, y, w, h (480 tall: the phone's own pixels)
FULL = dict(tach=(960, 330, 300), speedo=(410, 342, 196), reg=(1510, 342, 196))
MAPV = dict(tach=(245, 342, 196), speedo=(1675, 342, 196))
START, SWEEP = -125.0, 250.0                              # deg clockwise from 12 o'clock: 0 at about 7:50
F2C = lambda f: round((f - 32) * 5 / 9.0, 2)
MI2KM = 1.609344

# ---------------------------------------------------------------- materials and colours (linear 0..1)
INK = (0.93, 0.92, 0.89)                                  # warm white print
INK_DIM = (0.50, 0.51, 0.52)
RED = (0.86, 0.13, 0.08)
TI_POLISH = dict(kind='polished', color=(0.92, 0.93, 0.95))
BEZEL_EDGE = dict(kind='polished', color=(0.66, 0.67, 0.69))
TI_BRUSH = dict(kind='brushed', color=(0.27, 0.275, 0.285), ambient=0.30, sheen=0.75, spread=0.06, fine=1.6)
STEEL_DARK = dict(kind='polished', color=(0.34, 0.35, 0.37))
LACQUER = dict(kind='glass', color=(0.030, 0.031, 0.034), gloss=0.05)
REHAUT = dict(kind='matte', color=(0.075, 0.077, 0.082), ambient=0.55, gloss=0.05)
GLASS_BLACK = dict(kind='glass', color=(0.008, 0.009, 0.011), gloss=0.04)
TIER = dict(kind='brushed', color=(0.085, 0.087, 0.093), ambient=0.6, sheen=0.40, spread=0.12, fine=1.1, lineAmp=0.25)
WELL = dict(kind='matte', color=(0.06, 0.062, 0.067), ambient=0.6, gloss=0.05)


def pol(a, r):
    return math.sin(a * math.pi / 180) * r, -math.cos(a * math.pi / 180) * r


TACH = dict(max=8000, steps=80, mid=5, major=10, numerals=[str(i) for i in range(9)], label='1/min \u00d7 1000', num=40)
SPEEDO_US = dict(max=200, steps=100, mid=5, major=10, numerals=[str(i) for i in range(0, 201, 20)], label='mph', num=30)
SPEEDO_KM = dict(max=320, steps=80, mid=5, major=10, numerals=[str(i) for i in range(0, 321, 40)], label='km/h', num=30)


def bezel_and_rehaut(sc, R, k, groove):
    """The rehaut (a dark cone up to the bezel, with the light pipe's groove when "groove") and the brushed bezel."""
    r0, r1 = (266 * k, 286 * k)
    rh = sc.ring(r0, r1)
    sc.add(rh, REHAUT, height=(sc.rho - r0) * 0.5, lift=3 * k, shadow=0.7)
    if groove:
        gr = sc.ring(270 * k, 280 * k)
        sc.add(gr, dict(kind='glass', color=(0.010, 0.010, 0.012), gloss=0.03))
        sc.ink(sc.cov(np.abs(sc.rho - 280.4 * k) - 0.4 * k), (0.34, 0.35, 0.37), 0.55)
        sc.ink(sc.cov(np.abs(sc.rho - 269.6 * k) - 0.4 * k), (0.0, 0.0, 0.0), 0.6)
    bz = sc.ring(r1, R)
    hbz = sc.rounded(bz, 3.2 * k)
    sc.add(bz, TI_BRUSH, height=hbz, lift=4 * k, shadow=0.85)
    sc.add(bz, BEZEL_EDGE, height=hbz, cov=sc.cov(bz) * sc.cov(-bz - 3.2 * k + 0.4))


def chapter(sc, k, r0=226, r1=266):
    ch = sc.ring(r0 * k, r1 * k)
    sc.add(ch, LACQUER, height=sc.rounded(ch, 1.6 * k), lift=5 * k, shadow=0.85, spread=0.35)
    sc.add(ch, TI_POLISH, height=sc.rounded(ch, 1.6 * k), cov=sc.cov(ch) * sc.cov(-ch - 1.6 * k) * sc.cov((r0 + 1.6) * k - sc.rho + 0.5))


def baton(sc, k, a, r0, r1, w=3.4):
    bd = sc.radial(a, r0 * k, r1 * k, w * k)
    sc.add(bd, TI_POLISH, height=sc.rounded(bd, w * k) * 1.2, lift=1.6 * k, shadow=0.8, spread=0.3)
    sc.ink(sc.cov(sc.radial(a, (r0 + 2.5) * k, (r1 - 2.5) * k, w * 0.56 * k)), INK, 1.0)


WIN = (130, 216, 33.0, 9)                                 # the digital window: r0, r1, half angle (deg), corner radius


def window(sc, k):
    """The digital window: a sector of the dial's own rings at 6 o'clock, a dark polished frame round black glass, the
    frame's shadow inside its top."""
    r0, r1, ha, rad = WIN
    wo = sc.sector((r0 - 4) * k, (r1 + 4) * k, 180 - ha - 1.6, 180 + ha + 1.6, (rad + 3) * k)
    wi = sc.sector(r0 * k, r1 * k, 180 - ha, 180 + ha, rad * k)
    fr = np.maximum(wo, -wi)
    sc.add(fr, STEEL_DARK, height=sc.rounded(fr, 1.8 * k), lift=1.5 * k, shadow=0.6)
    sc.add(wi, GLASS_BLACK)
    top = np.clip(1 - (sc.rho - r0 * k) / (10 * k), 0, 1) ** 2
    sc.col *= (1 - 0.8 * top * sc.cov(wi))[..., None]


def window_hole(sc, k):
    r0, r1, ha, rad = WIN
    return sc.sector((r0 - 6) * k, (r1 + 6) * k, 180 - ha - 2.4, 180 + ha + 2.4, (rad + 5) * k)


def main_dial(R, S, groove):
    """The rev counter or the speedometer (scale S), outer radius R; all sizes in the rev counter's 300 px units."""
    k = R / 300.0
    n = int(2 * (R + 10))
    sc = cr.Scene(n, n)
    # the well: the deepest tier, a dark sunray finish, the scale's unit printed on it
    aventurine(sc, sc.circle(124 * k))
    sc.ink(sc.text(S['label'], F_REG, 12 * k if len(S['label']) > 5 else 15 * k, 0, 64 * k, tracking=0.8 * k), INK_DIM, alpha=0.85)
    # the middle tier: charcoal, fine concentric turning, a rounded polished step down to the well
    t2 = np.maximum(sc.ring(121 * k, 226 * k), -window_hole(sc, k))
    sc.add(t2, TIER, height=sc.rounded(t2, 2.6 * k), lift=6 * k, shadow=0.9, spread=0.35)
    sc.add(t2, TI_POLISH, height=sc.rounded(t2, 2.6 * k), cov=sc.cov(t2) * sc.cov(-t2 - 2.6 * k))
    window(sc, k)
    chapter(sc, k)
    steps = S['steps']
    for i in range(0, steps + 1):
        a = START + SWEEP * i / float(steps)
        if i % S['major'] == 0:
            continue
        if i % S['mid'] == 0:
            sc.ink(sc.cov(sc.radial(a, 249 * k, 262 * k, 1.0 * k)), INK, 0.95)
        else:
            sc.ink(sc.cov(sc.radial(a, 255 * k, 262 * k, 0.62 * k)), INK, 0.6)
    for i in range(0, steps + 1, S['major']):
        baton(sc, k, START + SWEEP * i / float(steps), 234, 262)
    bezel_and_rehaut(sc, R, k, groove)
    # the numerals on a sapphire ring, floating over the middle tier; the sapphire's edges catch the light
    up = np.clip(-sc.y / np.maximum(sc.rho, 1), 0, 1)
    dn = np.clip(sc.y / np.maximum(sc.rho, 1), 0, 1)
    off_win = 1 - sc.cov(window_hole(sc, k))
    sc.ink(sc.cov(np.abs(sc.rho - 214 * k) - 0.35 * k) * off_win, (0.8, 0.82, 0.85), 0.10 + 0.25 * up ** 2)
    sc.ink(sc.cov(np.abs(sc.rho - 162 * k) - 0.35 * k) * off_win, (0.8, 0.82, 0.85), 0.06 + 0.20 * dn ** 2)
    nums = S['numerals']
    for i, t in enumerate(nums):
        a = START + SWEEP * i / float(len(nums) - 1)
        x, y = pol(a, 188 * k)
        m = sc.text(t, F_NUM, S['num'] * k, x, y + 1 * k)
        sc.ink(m, INK, 1.0, lift=12 * k, shadow=0.7, spread=0.16, drop=0.42)
    light_falloff(sc, R)
    return sc.image()


OIL_SCALE = (-60.0, 120.0, F2C(120), F2C(300))           # the register's top: 120..300 F over -60..60 deg
FUEL_SCALE = (240.0, -120.0)                              # its bottom: empty at 8 o'clock round to full at 4 o'clock


def register(R):
    """The right-hand register: oil temperature over the top, fuel under, a digital window in the middle."""
    k = R / 300.0
    n = int(2 * (R + 10))
    sc = cr.Scene(n, n)
    # one tier: charcoal turning, the digital window in the middle
    t2 = sc.circle(226 * k)
    sc.add(t2, TIER, height=sc.rounded(t2, 2.6 * k))
    wd_o, wd_i = sc.circle(134 * k), sc.circle(128 * k)
    fr = np.maximum(wd_o, -wd_i)
    sc.add(fr, STEEL_DARK, height=sc.rounded(fr, 3 * k), lift=1.5 * k, shadow=0.6)
    sc.add(wd_i, GLASS_BLACK)
    sc.col *= (1 - 0.75 * np.clip(1 - (sc.y + 128 * k) / (14 * k), 0, 1) ** 2 * sc.cov(wd_i))[..., None]
    # a hairline across the window between the two readings
    sc.ink(sc.cov(np.maximum(np.abs(sc.y - 4 * k) - 0.5 * k, np.abs(sc.x) - 70 * k)), (0.30, 0.31, 0.33), 0.8)
    chapter(sc, k)
    o0, osw = OIL_SCALE[0], OIL_SCALE[1]
    oil_ang = lambda f: o0 + osw * (f - 120.0) / 180.0
    # printed zones just inside the chapter ring: blue under 160 F, orange from 235, red from 260
    for t0, t1, c in ((120, 160, (0.20, 0.52, 1.0)), (235, 260, (1.0, 0.55, 0.12)), (260, 300, RED)):
        z = sc.arc_clip(sc.ring(229 * k, 234 * k), oil_ang(t0), oil_ang(t1), 231 * k)
        sc.ink(sc.cov(z), c, 0.9)
    for i in range(0, 37):
        a = oil_ang(120 + 5 * i)
        if i % 6 == 0:
            continue
        sc.ink(sc.cov(sc.radial(a, (249 if i % 3 == 0 else 255) * k, 262 * k, (1.0 if i % 3 == 0 else 0.62) * k)), INK,
               0.95 if i % 3 == 0 else 0.6)
    for i in range(0, 37, 6):
        if i in (0, 18, 36):
            baton(sc, k, oil_ang(120 + 5 * i), 236, 262)
        else:
            sc.ink(sc.cov(sc.radial(oil_ang(120 + 5 * i), 245 * k, 262 * k, 1.1 * k)), INK, 0.95)
    f0, fsw = FUEL_SCALE
    fuel_ang = lambda f: f0 + fsw * f
    z = sc.arc_clip(sc.ring(229 * k, 234 * k), fuel_ang(0.12), fuel_ang(0.0), 231 * k)
    sc.ink(sc.cov(z), (1.0, 0.62, 0.15), 0.9)
    for i in range(0, 17):
        a = fuel_ang(i / 16.0)
        if i % 8 == 0:
            baton(sc, k, a, 236, 262)
        elif i % 4 == 0:
            sc.ink(sc.cov(sc.radial(a, 245 * k, 262 * k, 1.1 * k)), INK, 0.95)
        else:
            sc.ink(sc.cov(sc.radial(a, 255 * k, 262 * k, 0.62 * k)), INK, 0.6)
    bezel_and_rehaut(sc, R, k, False)
    # the scale words, floating as the main dials' numerals: OIL over the top, E and F at the fuel's ends
    for t, a, r in (('E', fuel_ang(0.0) - 9, 206), ('F', fuel_ang(1.0) + 9, 206)):
        x, y = pol(a, r * k)
        m = sc.text(t, F_REG, (30 if len(t) == 1 else 24) * k, x, y + 1 * k, tracking=(3 * k if len(t) > 1 else 0))
        sc.ink(m, INK if len(t) == 1 else INK_DIM, 1.0, lift=12 * k, shadow=0.7, spread=0.16, drop=0.42)
    light_falloff(sc, R)
    return sc.image()


def needle_cap(r=33):
    """The cap over a main needle's hub (it hides the shader's own cap): a polished bevel round a brushed dome, a dark
    centre."""
    n = int(2 * (r + 8))
    sc = cr.Scene(n, n)
    d = sc.circle(r)
    sc.shadow(sc.cov(d), 5, 0.0)
    sh = cr.blur(cr.shift(sc.cov(sc.circle(r - 1)), 0, 2.5 * cr.SS), 3.0 * cr.SS)
    sc.paint(sh, (0, 0, 0), 0.75)
    hgt = sc.rounded(d, 4.0) + np.clip(r - 4 - sc.rho, 0, None) * 0.18
    sc.add(d, TI_BRUSH, height=hgt)
    sc.add(d, TI_POLISH, height=hgt, cov=sc.cov(d) * sc.cov(-d - 4.0 + 0.4))
    c = sc.circle(7)
    sc.add(c, dict(kind='glass', color=(0.02, 0.02, 0.022), gloss=0.08), height=sc.rounded(c, 2.0))
    sc.ink(sc.cov(np.abs(sc.circle(7.2)) - 0.5), (0.86, 0.22, 0.07), 0.9)
    return sc.image()


def aventurine(sc, d):
    """Aventurine glass: a deep midnight blue, darker at its rim, with fine metallic flecks in it."""
    c = sc.cov(d)
    r = np.clip(-d / 120.0, 0, 1)
    base = np.array([0.012, 0.022, 0.060], np.float32)[None, None, :] * (0.55 + 0.6 * r[..., None])
    sc.add(d, dict(kind='glass', color=(0, 0, 0), gloss=0.05), height=sunray(sc, 0.2))
    sc.paint(c, base, 0.92)
    # the flecks: a sparse random scatter, most faint, a few bright, warm and cool
    rng = np.random.RandomState(11)
    h, w = c.shape
    n = int(h * w / (cr.SS * cr.SS) * 0.026)
    ys, xs = rng.randint(0, h, n), rng.randint(0, w, n)
    v = rng.exponential(0.22, n).clip(0, 1.4)
    fl = np.zeros((h, w), np.float32)
    fl[ys, xs] = v
    fl = cr.blur(fl, 0.5) * 6.0
    tint = np.where(rng.rand(h, w) > 0.5, 1.0, 0.0).astype(np.float32)[..., None]
    col = tint * np.array([0.95, 0.85, 0.65], np.float32) + (1 - tint) * np.array([0.70, 0.80, 1.0], np.float32)
    sc.paint(np.clip(fl, 0, 1) * c, col, 0.9)


def light_falloff(sc, R):
    """The studio light: brighter at the top of the dial, falling away to the bottom."""
    f = 0.84 + 0.24 * np.clip((R - sc.y) / (2.0 * R), 0, 1)
    sc.col *= f[..., None]


MAP_RAD = 16
MAP_FRAME = 7


def map_frame():
    """The frame round the Waze map's window: a thin ring of dark polished steel just outside the window's own rounded
    edge (nothing over the map itself), lit as the dials are."""
    pad = MAP_FRAME + 4
    w, h = MAP[2] + 2 * pad, MAP[3] + 2 * pad
    sc = cr.Scene(w, h)
    inner = sc.rbox(0, 0, MAP[2], MAP[3], MAP_RAD)
    outer = sc.rbox(0, 0, MAP[2] + 2 * MAP_FRAME, MAP[3] + 2 * MAP_FRAME, MAP_RAD + MAP_FRAME)
    fr = np.maximum(outer, -inner)
    sc.add(fr, TI_BRUSH, height=sc.rounded(fr, 3.0))
    sc.add(fr, BEZEL_EDGE, height=sc.rounded(fr, 3.0), cov=sc.cov(fr) * sc.cov(-fr - 3.0 + 0.4))
    sc.ink(sc.cov(np.abs(inner) - 0.6), (0, 0, 0), 0.9)
    light_falloff(sc, h / 2.0)
    return sc.image()


def sunray(sc, amp):
    """A sunray finish: fine radial lines (a height that changes across them only)."""
    nb = 1440
    v = sc.rng.normal(size=nb).astype(np.float32)
    v = np.convolve(np.tile(v, 3), np.ones(3) / 3.0, mode='same')[nb:2 * nb]
    idx = ((sc.ang + 180.0) / 360.0 * nb).astype(np.int32) % nb
    return v[idx] * amp * np.clip(sc.rho / 40.0, 0, 1)


if __name__ == '__main__' and os.environ.get('CAL_TEST'):
    out = os.environ['CAL_TEST']
    jobs = dict(tach=lambda: main_dial(300, TACH, True), speedo=lambda: main_dial(196, SPEEDO_US, False),
                reg=lambda: register(196), cap=needle_cap)
    for name in (sys.argv[1:] or jobs.keys()):
        im = jobs[name]()
        im.save(os.path.join(out, 'cal_' + name + '.png'))
        print(name, im.size)
    sys.exit(0)


# ---------------------------------------------------------------- the app-side assets

def png_json(im):
    b = io.BytesIO()
    im.save(b, 'PNG', optimize=True)
    return {'w': im.size[0], 'h': im.size[1], 'png': base64.b64encode(b.getvalue()).decode('ascii')}


ART = {
    'cal_tach': lambda: main_dial(FULL['tach'][2], TACH, True),
    'cal_tach_s': lambda: main_dial(MAPV['tach'][2], TACH, True),
    'cal_speed_us': lambda: main_dial(FULL['speedo'][2], SPEEDO_US, False),
    'cal_speed_metric': lambda: main_dial(FULL['speedo'][2], SPEEDO_KM, False),
    'cal_reg': lambda: register(FULL['reg'][2]),
    'cal_cap': needle_cap,
    'cal_mapframe': map_frame,
}


def write_art(app):
    out = os.path.join(app, 'art')
    os.makedirs(out, exist_ok=True)
    only = os.environ.get('CAL_ONLY')
    made = {}
    for name, fn in ART.items():
        if only and only not in name:
            continue
        im = fn()
        made[name] = im
        with open(os.path.join(out, name + '.json'), 'w') as f:
            json.dump(png_json(im), f)
        if os.environ.get('CAL_PNG'):
            im.save(os.path.join(os.environ['CAL_PNG'], name + '.png'))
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

    def art(id_, name, cx, cy, n, z, toggle, conn=1, **kw):
        return add({'id': id_, 'type': 'art', 'art': name, 'class': 'content', 'z': z, 'x': int(round(cx - n / 2.0)),
                    'y': int(round(cy - n / 2.0)), 'w': n, 'h': n, 'own': True, 'toggle': toggle, 'conn': conn}, **kw)

    temp_zones = lambda sig, hot, warn=None, cold=None: [z for z in (
        dict(signal=sig, above=F2C(hot), color='hot'), dict(signal=sig, above=F2C(warn), color='warn') if warn else None,
        dict(signal=sig, below=F2C(cold), color='cold') if cold else None) if z]
    OIL_Z = temp_zones('oil', 260, 235, 160)
    WATER_Z = temp_zones('coolant', 240, None, 160)
    IAT_Z = temp_zones('intake', 180)
    LOW_RANGE = [dict(signal='range', below=round(50 * MI2KM, 2), color='low')]
    NEEDLE_COL = [1.0, 0.36, 0.10]

    # the backdrop: flat near-black over BMW's gauges, the map window cut while the map shows; the strip either side of
    # BMW's gear window
    add({'id': 'bg', 'type': 'fill', 'class': 'content', 'z': 0, 'x': 0, 'y': 0, 'w': W, 'h': H, 'color': 'bg',
         'hole': MAP, 'holeWhen': 'mapUp', 'holeInset': 0, 'holeRadius': 16, 'holeAim': [0.5, 0.5], 'conn': 1})
    add({'id': 'strip_cover_l', 'type': 'fill', 'class': 'content', 'z': 0, 'x': 0, 'y': H, 'w': GEAR_GAP[0], 'h': 720 - H,
         'color': 'bg', 'stripRow': 'l', 'conn': 1})
    add({'id': 'strip_cover_r', 'type': 'fill', 'class': 'content', 'z': 0, 'x': GEAR_GAP[1], 'y': H, 'w': W - GEAR_GAP[1],
         'h': 720 - H, 'color': 'bg', 'stripRow': 'r', 'conn': 1})

    def main_pair(V, when, sfx):
        """The rev counter and the speedometer of a view: art, needles, caps, the live red zone and shift light, the
        gear and the speed in their windows."""
        tx, ty, tr = V['tach']
        sx, sy, sr = V['speedo']
        kt, ks = tr / 300.0, sr / 300.0
        tart = 'cal_tach' + ('_s' if sfx else '')
        art('tach' + sfx, tart, tx, ty, int(2 * (tr + 10)), 1, when)
        art('speedo_us' + sfx, 'cal_speed_us', sx, sy, int(2 * (sr + 10)), 1, when + '&units=us')
        art('speedo_km' + sfx, 'cal_speed_metric', sx, sy, int(2 * (sr + 10)), 1, when + '&!units=us')
        # the red zone on the chapter ring's inner edge and the shift light in the bezel's groove, from 4000 rpm (12
        # o'clock) round to the top of the scale; the red zone can start lower (3800: its yellow) on a cold engine
        ro = 281 * kt
        x0 = int(tx - 40 * kt)
        add({'id': 'tachlive' + sfx, 'type': 'tachlive', 'class': 'content', 'z': 2, 'x': x0, 'y': int(ty - ro) - 1,
             'w': int(tx + ro + 2 - x0), 'h': int(ro * math.cos(math.radians(180 - (START + SWEEP))) + ro) + 3,
             'center': [tx, ty], 'band': [round(227.5 * kt, 2), round(232 * kt, 2)],
             'ring': [round(271.2 * kt, 2), round(278.8 * kt, 2)], 'scale': [START, SWEEP, 8000],
             'segment': 250, 'ringSpan': 1500, 'ringFrom': 4000, 'yellow': 200, 'coldLimit': [F2C(120), F2C(160), 4000],
             'own': True, 'toggle': when, 'conn': 2})
        # the needles: Vetro's rneedle (on the car since 0.26), orange-red, the tip into the minute track
        for id_, cx, cy, k, extra in (('needle_t' + sfx, tx, ty, kt, {}),
                                      ('needle_s' + sfx, sx, sy, ks, dict(signal='speed', max=200, metricMax=320))):
            nr = round(270 * k, 1)
            half = int(nr + 10)
            add(dict({'id': id_, 'type': 'rneedle', 'class': 'content', 'z': 6, 'x': int(cx - half), 'y': int(cy - half),
                      'w': 2 * half, 'h': 2 * half, 'tach': [cx, cy, nr, START, SWEEP, 8], 'col': NEEDLE_COL,
                      'toggle': when, 'conn': 2}, **extra))
            art('cap' + id_[6:], 'cal_cap', cx, cy, 82, 7, when, conn=2)
        # the gear in the rev counter's window, the speed in the speedometer's; the drive program on the chapter ring
        # under the window
        wr = (WIN[0] + WIN[1]) / 2.0
        gf = 'cal_gear' + ('_s' if sfx else '')
        text('gear' + sfx, tx, ty + wr * kt + (36 if not sfx else 24), 200 * kt + 60, '{{gearnum}}', gf, 'fg', 'center',
             toggle=when, hotWhen='now')
        text('prog' + sfx, tx, ty + 250 * kt, 200, '{{progWord}}', 'cal_lab', 'dim', 'center', toggle=when, spacing=3)
        text('speed' + sfx, sx, sy + wr * ks + 22, 140, '{{speed}}', 'cal_speed', 'fg', 'center', toggle=when)

    main_pair(FULL, '!mapUp', '')
    main_pair(MAPV, 'mapUp', '_s')

    # ------------------------------------------------ full view: the register (oil over the top, fuel under, the readings
    # in its window) and now playing under it
    F = '!mapUp'
    rx, ry, rr = FULL['reg']
    kr = rr / 300.0
    art('reg', 'cal_reg', rx, ry, int(2 * (rr + 10)), 1, F)
    r0, L = round(140 * kr, 1), round(258 * kr, 1)
    for id_, sig, lo, hi, sc_, top in (('oilhand', 'oil', OIL_SCALE[2], OIL_SCALE[3], [OIL_SCALE[0], OIL_SCALE[1]], True),
                                       ('fuelhand', 'fuel', 0, 1, [FUEL_SCALE[0], FUEL_SCALE[1]], False)):
        bw, bh = int(2 * (L + 6) * math.sin(math.radians(60))) + 8, int(L + 6 - r0 * math.cos(math.radians(60))) + 6
        y0 = int(ry - L - 6) if top else int(ry + r0 * math.cos(math.radians(60))) - 2
        add({'id': id_, 'type': 'subneedle', 'class': 'content', 'z': 3, 'x': int(rx - bw / 2), 'y': y0, 'w': bw, 'h': bh,
             'center': [rx, ry], 'len': L, 'r0': r0, 'width': 2.3, 'tipWidth': 0.8, 'scale': sc_, 'signal': sig,
             'min': lo, 'max': hi, 'col': [255, 92, 26], 'own': True, 'toggle': F, 'conn': 2})
    text('oil_l', rx, ry - 40, 120, 'OIL', 'cal_lab', 'dim', 'center', toggle=F, spacing=3)
    text('oil_v', rx + 18, ry - 9, 90, '{{oil}}', 'cal_val', 'fg', 'right', toggle=F, lowWhen=OIL_Z)
    text('oil_u', rx + 22, ry - 9, 40, '{{u:temp}}', 'cal_unit', 'dim', toggle=F)
    text('rng_l', rx, ry + 30, 120, 'RANGE', 'cal_lab', 'dim', 'center', toggle=F, spacing=3)
    text('rng_v', rx + 18, ry + 61, 90, '{{range}}', 'cal_val', 'fg', 'right', toggle=F, lowWhen=LOW_RANGE)
    text('rng_u', rx + 22, ry + 61, 40, '{{u:distLc}}', 'cal_unit', 'dim', toggle=F)
    # now playing: the album art, the song and artist beside it, a fine progress line; nothing at all when nothing plays
    COV, CVX, CVY = 58, 1352, 568
    add({'id': 'np_cover', 'type': 'cover', 'class': 'content', 'z': 4, 'x': CVX, 'y': CVY, 'w': COV, 'h': COV, 'radius': 6,
         'showWhen': 'media', 'own': True, 'toggle': F, 'conn': 3})
    TX = CVX + COV + 16
    TW = 1700 - TX
    text('np_title', TX, CVY + 21, TW, '{{mediaTitle}}', 'cal_title', 'fg', toggle=F, showWhen='media', ellipsis=True)
    text('np_artist', TX, CVY + 44, TW, '{{mediaArtist}}', 'cal_artist', 'dim', toggle=F, showWhen='media', ellipsis=True)
    add({'id': 'np_prog', 'type': 'chprog', 'class': 'content', 'z': 4, 'x': TX, 'y': CVY + 52, 'w': TW, 'h': 7, 'toggle': F,
         'showWhen': 'media', 'conn': 3})

    # ------------------------------------------------ map view: a frame round the map, the oil and range under the dials, the
    # song under the map
    M = 'mapUp'
    pad = MAP_FRAME + 4
    add({'id': 'mapframe', 'type': 'art', 'art': 'cal_mapframe', 'class': 'content', 'z': 1, 'x': MAP[0] - pad,
         'y': MAP[1] - pad, 'w': MAP[2] + 2 * pad, 'h': MAP[3] + 2 * pad, 'own': True, 'toggle': M, 'conn': 1})
    tx, ty, tr = MAPV['tach']
    sx, sy, sr = MAPV['speedo']
    YR = 590
    text('oil_ls', tx - 18, YR, 80, 'OIL', 'cal_lab', 'dim', 'right', toggle=M, spacing=3)
    text('oil_vs', tx + 46, YR + 2, 90, '{{oil}}', 'cal_val', 'fg', 'right', toggle=M, lowWhen=OIL_Z)
    text('oil_us', tx + 50, YR + 2, 40, '{{u:temp}}', 'cal_unit', 'dim', toggle=M)
    text('rng_ls', sx - 18, YR, 80, 'RANGE', 'cal_lab', 'dim', 'right', toggle=M, spacing=3)
    text('rng_vs', sx + 46, YR + 2, 90, '{{range}}', 'cal_val', 'fg', 'right', toggle=M, lowWhen=LOW_RANGE)
    text('rng_us', sx + 50, YR + 2, 40, '{{u:distLc}}', 'cal_unit', 'dim', toggle=M)
    text('np_line', 960, MAP[1] + MAP[3] + 33, 880, '{{mediaTitle}}  \u00b7  {{mediaArtist}}', 'cal_small', 'fg', 'center',
         toggle=M, showWhen='media', ellipsis=True)

    # ------------------------------------------------ the strip: water, intake and boost left of BMW's gear window, the
    # clock and the outside temperature right of it (both views)
    SY = 700
    def reading(id_, x, label, lw, val, unit, zones, row, rate=None):
        text(id_ + '_l', x, SY, lw, label, 'cal_lab', 'dim', stripRow=row, spacing=3)
        text(id_ + '_v', x + lw + 66, SY + 2, 64, val, 'cal_val', 'fg', 'right', stripRow=row, lowWhen=zones, rate=rate)
        text(id_ + '_u', x + lw + 70, SY, 48, unit, 'cal_unit', 'dim', stripRow=row)
    reading('water', 120, 'WATER', 64, '{{coolant}}', '{{u:temp}}', WATER_Z, 'l')
    reading('iat', 360, 'INTAKE', 70, '{{intake}}', '{{u:temp}}', IAT_Z, 'l')
    reading('boost', 676, 'BOOST', 64, '{{boost}}', '{{u:boostLc}}', None, 'l')
    text('clock_v', 1662, SY + 2, 100, '{{time}}', 'cal_val', 'fg', 'right', stripRow='r', rate=1000)
    text('clock_u', 1667, SY, 40, '{{ampmLc}}', 'cal_unit', 'dim', stripRow='r', rate=1000)
    reading('amb', 1716, 'OUT', 34, '{{ambientN}}', '{{u:temp}}', None, 'r', rate=5000)

    return {
        'schemaVersion': 2,
        'name': 'Calibre',
        'theme': 'calibre',
        '_about': 'An instrument cluster built like a fine movement, generated by tools/gen_calibre.py (edit that and '
                  'regenerate): a large open rev counter, a speedometer and an oil and fuel register as pictures '
                  '(hud/art, image layers) under Vetro\'s rneedle needles, the red zone, shift light and the register\'s '
                  'hands painted by the app (calibre.js), the gear and speed in windows set into the dials; with the Waze '
                  'map up the map takes the middle 1:1 and the two main dials move to the sides.',
        'widgets': widgets,
    }


if __name__ == '__main__':
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    app = os.path.join(root, 'apps', 'cluster_themes', 'hud')
    if not os.environ.get('CAL_NO_ART'):
        made = write_art(app)
        print('art:', ', '.join('%s %dx%d' % (k, v.size[0], v.size[1]) for k, v in sorted(made.items())))
    fonts = {}
    for f in ('cal_gear', 'cal_gear_s', 'cal_speed', 'cal_val', 'cal_lab', 'cal_unit', 'cal_small', 'cal_title', 'cal_artist'):
        j = json.load(open(os.path.join(app, 'fonts', f + '.json')))
        fonts[f] = {'cellHeight': j['cellHeight'], 'baseline': j['baseline']}
    lay = build(fonts)
    path = os.path.join(app, 'layouts', 'calibre.json')
    with open(path, 'w') as f:
        json.dump(lay, f, indent=2)
        f.write('\n')
    print('wrote %s: %d widgets' % (path, len(lay['widgets'])))
