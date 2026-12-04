#!/usr/bin/env python3
"""gen_ctach_dials.py - the drawn dials of the Centre Tach theme (tools/gen_ctach.py): the E92 M3's and the F80 M3 / M4's
rev counters and an old-school motorsport tach (a STACK-style one, without its name). Each is a "dialart" picture
(shared/art.js): the face with every lamp out, then the same face with its lamps lit amber (warm-up), yellow (shift)
and red (shift, the last), four rows in one PNG; the app picks each lamp's row. The needles are the E36 / E46
themes' e36needles shader (unchanged), so no shader change.

    python3 tools/gen_ctach_dials.py      # writes hud/art/ctd_<dial>.json; gen_ctach.py lays them out

Traced from Jose's photos (Dec 4 2026: his E92 M3's tach, an F80's, a STACK tach; kept out of the repo in the
project files). Every size is a fraction of the dial's radius R, angles in degrees clockwise from 12 o'clock.
E92: 0 .. 9 at 28.9 degrees a thousand round 0 at -130; the pre-warning and red zone printed in the lit band (amber
7950 .. 8350, red 8350 .. 9050); eight shift-light slots in the slotted arc over the top; the oil gauge (120 .. 300 F)
round its own pivot 0.42 R under the centre. F80: OFF -126, 0 at -112 (READY), 28 degrees a thousand to 8 at +112;
the scale a crown of straight chords; the TFT's trapezoid at its foot. Motorsport: 0 .. 4 squeezed into the first
38 degrees (0 at 134), then 36 degrees a thousand to 10.6.
"""
import base64
import io
import json
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'apps', 'cluster_themes', 'hud')
SS = 3
FONTS = {
    'helv': '/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf',
    'helvb': '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf',
    'next': '/usr/share/fonts/opentype/inter/Inter-Medium.otf',
    'nextsb': '/usr/share/fonts/opentype/inter/Inter-SemiBold.otf',
}


def rad(a):
    return math.radians(a)


def polar(c, r, a):
    return (c[0] + r * math.sin(rad(a)), c[1] - r * math.cos(rad(a)))


class Canvas:
    """An RGBA picture drawn at SS x, in widget px coordinates; over() paints a colour through a coverage mask."""

    def __init__(self, w, h, c):
        self.w, self.h, self.c = w, h, c
        ys, xs = np.mgrid[0:h * SS, 0:w * SS].astype(np.float32)
        self.X = (xs + 0.5) / SS
        self.Y = (ys + 0.5) / SS
        self.DX = self.X - c[0]
        self.DY = self.Y - c[1]
        self.R = np.hypot(self.DX, self.DY)
        self.A = np.degrees(np.arctan2(self.DX, -self.DY))
        self.rgb = np.zeros((h * SS, w * SS, 3), np.float32)
        self.al = np.zeros((h * SS, w * SS), np.float32)

    def cov(self, d):
        """Coverage from a signed distance in px (inside < 0)."""
        return np.clip(0.5 - d * SS, 0, 1)

    def over(self, m, col, op=1.0):
        m = np.clip(m * op, 0, 1)
        col = np.asarray(col, np.float32)
        if col.ndim == 1:
            col = col[None, None, :]
        o = m + self.al * (1 - m)
        self.rgb = (col * m[..., None] + self.rgb * (self.al * (1 - m))[..., None]) / np.maximum(o, 1e-6)[..., None]
        self.al = o

    def adiff(self, a0):
        """Angle minus a0, wrapped into -180 .. 180."""
        return (self.A - a0 + 180) % 360 - 180

    def ring(self, r0, r1):
        return np.maximum(r0 - self.R, self.R - r1)

    def arc_sector(self, a0, a1, r0, r1, c=None):
        """Signed distance to the ring piece between angles a0 .. a1 (round c, the dial's centre by default)."""
        if c is None:
            R, A = self.R, self.A
        else:
            dx, dy = self.X - c[0], self.Y - c[1]
            R, A = np.hypot(dx, dy), np.degrees(np.arctan2(dx, -dy))
        mid = (a0 + a1) / 2
        half = (a1 - a0) / 2
        d_ang = (np.abs((A - mid + 180) % 360 - 180) - half)
        d_ang_px = np.radians(d_ang) * np.maximum(R, 1)
        return np.maximum(d_ang_px, np.maximum(r0 - R, R - r1))

    def seg(self, p0, p1, w, round_ends=True):
        """Distance to a line segment of width w."""
        ax, ay = p0
        bx, by = p1
        px, py = self.X - ax, self.Y - ay
        vx, vy = bx - ax, by - ay
        L2 = vx * vx + vy * vy
        t = np.clip((px * vx + py * vy) / max(L2, 1e-9), 0, 1)
        if not round_ends:
            tt = (px * vx + py * vy) / max(L2, 1e-9)
            L = math.sqrt(L2)
            side = np.abs(px * vy - py * vx) / max(L, 1e-9)
            along = np.maximum(-tt * L, (tt - 1) * L)
            return np.maximum(side - w / 2, along)
        dx, dy = px - t * vx, py - t * vy
        return np.hypot(dx, dy) - w / 2

    def radial(self, a, r0, r1, w, round_ends=False, c=None):
        c = c or self.c
        return self.seg(polar(c, r0, a), polar(c, r1, a), w, round_ends)

    def disc(self, center, r):
        return np.hypot(self.X - center[0], self.Y - center[1]) - r

    def poly(self, pts):
        im = Image.new('L', (self.w * SS, self.h * SS), 0)
        ImageDraw.Draw(im).polygon([(x * SS, y * SS) for x, y in pts], fill=255)
        return np.asarray(im, np.float32) / 255

    def text(self, s, font, cap, center, col, op=1.0, anchor='mm', track=0.0):
        """Text s whose capital height is cap px, its box centred (anchor) at center."""
        f0 = ImageFont.truetype(FONTS[font], 200)
        bb = f0.getbbox('H')
        size = cap / (bb[3] - bb[1]) * 200
        f = ImageFont.truetype(FONTS[font], max(4, int(round(size * SS))))
        im = Image.new('L', (self.w * SS, self.h * SS), 0)
        d = ImageDraw.Draw(im)
        if track:
            # spaced letters: place them one by one, the whole run centred
            ws = [f.getlength(ch) for ch in s]
            tot = sum(ws) + track * SS * (len(s) - 1)
            x = center[0] * SS - tot / 2
            for ch, wch in zip(s, ws):
                d.text((x + wch / 2, center[1] * SS), ch, font=f, fill=255, anchor='mm')
                x += wch + track * SS
        else:
            # centre on the digits' own box (cap height), not the font's line box
            d.text((center[0] * SS, center[1] * SS), s, font=f, fill=255, anchor='mm')
        m = np.asarray(im, np.float32) / 255
        self.over(m, col, op)

    def noise(self, seed, scale=1.0):
        rng = np.random.default_rng(seed)
        return rng.random(self.R.shape).astype(np.float32) * scale

    def image(self):
        h, w = self.h, self.w
        rgb = self.rgb.reshape(h, SS, w, SS, 3)
        al = self.al.reshape(h, SS, w, SS)
        a = al.mean(axis=(1, 3))
        c = (rgb * al[..., None]).sum(axis=(1, 3)) / np.maximum(al.sum(axis=(1, 3)), 1e-6)[..., None]
        out = np.concatenate([c, (a * 255)[..., None]], -1).clip(0, 255).astype(np.uint8)
        return Image.fromarray(out, 'RGBA')


def chrome(cv, d, r0, r1, base=190, seed=1):
    """Brushed aluminium in the ring piece d (its radii r0 .. r1): lit from the upper left, a soft sheen down its
    middle, fine circular brushing, bevelled edges."""
    t = np.clip((cv.R - r0) / max(r1 - r0, 1), 0, 1)
    light = 0.78 + 0.16 * np.cos(np.radians(2 * (cv.A + 40))) + 0.06 * np.cos(np.radians(cv.A + 30))
    sheen = 1 + 0.10 * np.exp(-((t - 0.45) / 0.22) ** 2)
    bevel = 1 - 0.30 * np.exp(-t / 0.05) + 0.18 * np.exp(-(1 - t) / 0.06) - 0.35 * np.exp(-(1 - t) / 0.015)
    rng = np.random.default_rng(seed)
    brush = (rng.random(int(r1 * SS) + 8) * 0.05 - 0.025).astype(np.float32)
    bi = np.clip((cv.R * SS).astype(int), 0, len(brush) - 1)
    v = base * light * sheen * bevel * (1 + brush[bi])
    col = np.stack([v, v * 1.005, v * 1.02], -1)
    cv.over(cv.cov(d), col)


def to_json(rows):
    h = rows[0].height
    w = rows[0].width
    sheet = Image.new('RGBA', (w, h * len(rows)), (0, 0, 0, 0))
    for i, r in enumerate(rows):
        sheet.paste(r, (0, i * h))
    buf = io.BytesIO()
    sheet.save(buf, 'PNG', optimize=True)
    return {'w': w, 'h': h * len(rows), 'png': base64.b64encode(buf.getvalue()).decode('ascii')}


def lit_rows(base_fn, lamps, draw_lit):
    """The four rows: the face (lamps out) and the face with every lamp lit in amber, yellow, red, kept only inside
    the lamps' boxes (the rest transparent, so the app takes only lamp pixels from them)."""
    cv = base_fn()
    base = cv.image()
    rows = [base]
    for state in (1, 2, 3):
        cl = base_fn()
        for i, L in enumerate(lamps):
            draw_lit(cl, L, state)
        img = cl.image()
        # keep each lamp's box only
        arr = np.asarray(img).copy()
        h, w = arr.shape[:2]
        ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
        dx, dy = xs + 0.5 - cv.c[0], ys + 0.5 - cv.c[1]
        R = np.hypot(dx, dy)
        A = np.degrees(np.arctan2(dx, -dy))
        keep = np.zeros((h, w), bool)
        for L in lamps:
            d = (A - L['a0'] + 180) % 360 - 180 + L['a0']
            keep |= (R >= L['r0']) & (R <= L['r1']) & (d >= L['a0']) & (d <= L['a1'])
        arr[~keep] = 0
        rows.append(Image.fromarray(arr, 'RGBA'))
    return rows


LIT = {1: (255, 150, 30), 2: (255, 196, 40), 3: (240, 36, 28)}


# ======================================================================================================================
# E92 M3
# ======================================================================================================================
def e92(R=250):
    W, H = 680, 652
    c = (340.0, 332.0)
    rpm_a = lambda k: -130 + k * 260.0 / 9          # 0 .. 9
    band0, band1 = R * 1.0, R * 1.065
    ring0, ring1 = R * 1.065, R * 1.18
    arc0, arc1 = R * 1.205, R * 1.30
    slots = [(-36 + i * 72.0 / 7) for i in range(8)]    # the 8 shift-light slots' centres
    slot_half = 3.7                                    # degrees
    sr0, sr1 = R * 1.226, R * 1.279
    oilc = (c[0], c[1] + 0.42 * R)
    oil_a = lambda f: -131 - (f - 120) * 102.0 / 180   # 120 F at -131 (down left) .. 300 F at -233 (down right)
    warm_cells = [(5000 + 500 * i, 5500 + 500 * i) for i in range(6)]   # 5000 .. 8000, the last to 7950
    warm_cells[-1] = (7500, 7950)

    def base():
        cv = Canvas(W, H, c)
        # the black face, a touch lighter in its middle
        face = cv.cov(cv.R - band0 - 1)
        g = 14 + 6 * np.clip(1 - cv.R / R, 0, 1)
        cv.over(face, np.stack([g, g, g * 1.04], -1))
        # the light band: frosted grey, shaded under the chrome
        t = np.clip((cv.R - band0) / (band1 - band0), 0, 1)
        bv = 142 * (0.82 + 0.18 * np.cos(np.radians(cv.A + 20))) * (0.75 + 0.25 * np.sin(t * math.pi))
        cv.over(cv.cov(cv.ring(band0, band1)), np.stack([bv, bv * 0.99, bv * 0.96], -1))
        # the printed pre-warning and red zone in the band
        cv.over(cv.cov(cv.arc_sector(rpm_a(7.95), rpm_a(8.14), band0, band1)), (176, 132, 52))
        cv.over(cv.cov(cv.arc_sector(rpm_a(8.18), rpm_a(8.35), band0, band1)), (176, 132, 52))
        cv.over(cv.cov(cv.arc_sector(rpm_a(8.35), rpm_a(9.05), band0, band1)), (206, 46, 40))
        # the band's inner edge shadow
        cv.over(cv.cov(np.abs(cv.R - band0) - 1.2), (8, 8, 8), 0.8)
        # the chrome ring and the slotted arc
        chrome(cv, cv.ring(ring0, ring1), ring0, ring1, 196, 3)
        cv.over(cv.cov(np.abs(cv.R - ring0) - 0.8), (40, 40, 42), 0.9)
        cv.over(cv.cov(np.abs(cv.R - ring1) - 0.8), (30, 30, 32), 0.9)
        arcd = cv.arc_sector(-44, 44, arc0, arc1)
        # rounded ends: the arc piece with its corners eased
        chrome(cv, arcd, arc0, arc1, 176, 5)
        cv.over(cv.cov(np.abs(arcd + 0.6) - 0.7), (34, 34, 36), 0.8)
        for a in slots:
            sd = cv.arc_sector(a - slot_half, a + slot_half, sr0, sr1)
            # a capsule: the box with its ends rounded
            sd = rounded_slot(cv, a, slot_half, sr0, sr1)
            cv.over(cv.cov(sd + 1.0), (30, 31, 32))
            cv.over(cv.cov(sd + 2.2), (62, 64, 64))
            # the slot's top edge in shade
            cv.over(cv.cov(np.maximum(sd + 2.2, (sr1 - 3.5) - cv.R)), (40, 41, 42), 0.8)
        # end dot at the arc's left end, as on the car
        cv.over(cv.cov(cv.disc(polar(c, (arc0 + arc1) / 2, -41.5), 3.2)), (120, 120, 120), 0.6)

        # the scale: a bar every 1000, a dot every 500
        for k in range(10):
            a = rpm_a(k)
            cv.over(cv.cov(cv.radial(a, R * 0.865, R * 0.965, R * 0.03, round_ends=True)), (238, 238, 236))
        for k in range(9):
            a = rpm_a(k + 0.5)
            cv.over(cv.cov(cv.disc(polar(c, R * 0.925, a), R * 0.019)), (238, 238, 236))
        for k in range(10):
            p = polar(c, R * 0.735, rpm_a(k))
            cv.text(str(k), 'helv', R * 0.128, p, (240, 240, 238))
        cv.text('1/min x 1000', 'helv', R * 0.056, (c[0], c[1] - R * 0.505), (236, 236, 234))
        m_badge(cv, (c[0], c[1] - R * 0.29), R * 0.31)

        # the oil gauge round its pivot
        for f in (120, 210, 300):
            cv.over(cv.cov(cv.radial(oil_a(f), R * 0.47, R * 0.555, R * 0.03, round_ends=True, c=oilc)), (238, 238, 236))
        for f in (165, 255):
            cv.over(cv.cov(cv.disc(polar(oilc, R * 0.52, oil_a(f)), R * 0.019)), (238, 238, 236))
        for f, dr in ((120, 0.40), (210, 0.37), (300, 0.40)):
            cv.text(str(f), 'helv', R * 0.075, polar(oilc, R * dr, oil_a(f) + (6 if f == 120 else -6 if f == 300 else 0)),
                    (236, 236, 234))
        oilcan(cv, (oilc[0] - R * 0.075, oilc[1] + R * 0.205), R * 0.16)
        cv.text('°F', 'helv', R * 0.058, (oilc[0] + R * 0.115, oilc[1] + R * 0.205), (236, 236, 234))
        return cv

    lamps = []
    for i, (r0, r1) in enumerate(warm_cells):
        a0, a1 = rpm_a(r0 / 1000), rpm_a(r1 / 1000)
        lamps.append({'a0': round(a0 + 0.2, 2), 'a1': round(a1 - 0.2, 2), 'r0': round(band0 - 0.5, 1),
                      'r1': round(band1 + 0.5, 1), 'warm': True, 'cell': [a0 + 0.45, a1 - 0.45]})
    step = 72.0 / 7
    for i, a in enumerate(slots):
        lamps.append({'a0': round(a - step / 2 + 0.05, 2), 'a1': round(a + step / 2 - 0.05, 2), 'r0': round(arc0 - 2, 1),
                      'r1': round(arc1 + 2, 1), 'shift': i, 'red': i >= 6, 'slot': a})

    def draw_lit(cv, L, state):
        if 'cell' in L:
            if state != 1:
                return
            a0, a1 = L['cell']
            d = cv.arc_sector(a0, a1, band0 + 0.5, band1 - 0.5)
            col = np.array((255, 168, 44), np.float32)
            core = np.clip(1 - np.abs(cv.R - (band0 + band1) / 2) / ((band1 - band0) / 2), 0, 1)
            cv.over(cv.cov(d), col * (0.82 + 0.25 * core[..., None]))
        else:
            if state == 1:
                return
            if (state == 3) != L['red']:
                return
            col = LIT[state]
            sd = rounded_slot(cv, L['slot'], slot_half, sr0, sr1)
            cv.over(np.exp(-np.maximum(sd + 2.0, 0) / 3.0) * (sd < 6), col, 0.55)
            cv.over(cv.cov(sd + 2.2), col)
            cv.over(cv.cov(sd + 4.5), (255, 236, 170) if state == 2 else (255, 150, 130), 0.55)

    rows = lit_rows(base, lamps, draw_lit)
    lamp_out = [{k: v for k, v in L.items() if k in ('a0', 'a1', 'r0', 'r1', 'warm', 'shift', 'red')} for L in lamps]
    return {'w': W, 'h': H, 'c': list(c), 'R': R, 'rows': rows, 'lamps': lamp_out,
            'needle': {'pivot': list(c), 'len': R * 0.955, 'width': R * 0.032, 'hub': R * 0.155, 'tail': 0,
                       'map': [[k * 1000, round(rpm_a(k), 2)] for k in range(10)], 'rest': round(rpm_a(-0.05), 2),
                       'color': [214, 38, 34], 'hubColor': [44, 44, 45]},
            'oil': {'pivot': list(oilc), 'len': R * 0.53, 'width': R * 0.03, 'hub': R * 0.125,
                    'map': [[f, round(oil_a(f), 2)] for f in (104, 120, 165, 210, 255, 300, 316)], 'rest': round(oil_a(104), 2)}}


def rounded_slot(cv, a, half, r0, r1):
    """A capsule along the arc: angular half width `half` degrees, radii r0 .. r1, its ends round."""
    rm = (r0 + r1) / 2
    hw = (r1 - r0) / 2
    d_ang = np.radians(np.abs((cv.A - a + 180) % 360 - 180)) * rm
    L = math.radians(half) * rm - hw
    q = np.maximum(d_ang - L, 0)
    return np.hypot(q, cv.R - rm) - hw


def m_badge(cv, center, width):
    """The /M badge: three slanted stripes (light blue, dark blue, red) then a bold italic M."""
    x, y = center
    h = width * 0.30
    sl = h * 0.36
    sw = width * 0.085
    x0 = x - width * 0.5
    cols = [(92, 160, 222), (44, 54, 130), (214, 40, 46)]
    for i, col in enumerate(cols):
        xa = x0 + i * (sw + width * 0.012)
        cv.over(cv.poly([(xa + sl, y - h / 2), (xa + sl + sw, y - h / 2), (xa + sw, y + h / 2), (xa, y + h / 2)]), col)
    # the M: italic, bold
    mx = x0 + 3 * (sw + width * 0.012) + width * 0.02
    mw = width - (mx - x0)
    pts = m_shape(mx, y - h / 2, mw, h, sl)
    cv.over(cv.poly(pts), (244, 244, 244))


def m_shape(x, y, w, h, sl):
    """A bold slanted M: outline points (x, y top-left; slant sl px over the height)."""
    s = lambda px, py: (x + px * w + sl * (1 - py), y + py * h)
    st = 0.27
    pts = [(0, 1), (0.0, 0), (st, 0), (0.5, 0.55), (1 - st, 0), (1, 0), (1, 1), (1 - st, 1), (1 - st, 0.42),
           (0.56, 1), (0.44, 1), (st, 0.42), (st, 1)]
    return [s(px, py) for px, py in pts]


def oilcan(cv, center, w):
    """The oil-can symbol, drawn in outline as the E92 prints it."""
    x, y = center
    h = w * 0.42
    lw = max(1.4, w * 0.055)
    col = (236, 236, 234)
    body = [(x - w * 0.18, y - h * 0.15), (x + w * 0.22, y - h * 0.15), (x + w * 0.5, y - h * 0.42),
            (x + w * 0.22, y + h * 0.45), (x - w * 0.18, y + h * 0.45)]
    for p0, p1 in zip(body, body[1:] + body[:1]):
        cv.over(cv.cov(cv.seg(p0, p1, lw)), col)
    spout = [(x - w * 0.18, y - h * 0.02), (x - w * 0.45, y - h * 0.32), (x - w * 0.5, y - h * 0.2), (x - w * 0.18, y + h * 0.22)]
    for p0, p1 in zip(spout, spout[1:]):
        cv.over(cv.cov(cv.seg(p0, p1, lw)), col)
    cv.over(cv.cov(cv.seg((x + w * 0.0, y - h * 0.15), (x + w * 0.0, y - h * 0.42), lw)), col)
    cv.over(cv.cov(cv.seg((x - w * 0.1, y - h * 0.42), (x + w * 0.1, y - h * 0.42), lw)), col)
    cv.over(cv.cov(cv.disc((x + w * 0.56, y - h * 0.08), lw * 0.8)), col)


# ======================================================================================================================
# F80 M3 / M4
# ======================================================================================================================
def f80(R=282):
    W, H = 700, 652
    c = (350.0, 318.0)
    rpm_a = lambda k: -112 + k * 28.0
    a_off, a_end = -126.0, 126.0
    Ro = R * 1.0
    tick = R * 0.075
    lw = max(2.0, R * 0.0085)
    white = (236, 236, 236)
    fields = [(5500 + 250 * i, 5750 + 250 * i) for i in range(8)]     # shift fields, 5500 .. 7500
    warm_cells = [(5000 + 500 * i, 5500 + 500 * i) for i in range(5)]   # warm-up, 5000 .. 7500

    def chord_r(a, a0, a1):
        """The chord's radius at angle a between majors a0 .. a1 (a straight line between their outer points)."""
        mid = (a0 + a1) / 2
        half = (a1 - a0) / 2
        return Ro * math.cos(rad(half)) / np.cos(np.radians(a - mid))

    majors = [a_off] + [rpm_a(k) for k in range(9)] + [a_end]

    def base():
        cv = Canvas(W, H, c)
        # the face: dark charcoal, a soft vignette
        fr = R * 1.085
        g = 30 + 8 * np.clip(1 - cv.R / fr, 0, 1)
        cv.over(cv.cov(cv.R - fr), np.stack([g, g * 1.01, g * 1.04], -1))
        # its rim: a thin bright chrome line, open at the bottom
        chrome(cv, cv.arc_sector(-139, 139, R * 1.112, R * 1.128), R * 1.112, R * 1.128, 214, 7)
        # the band between the scale line and the face's edge a shade darker
        # the scale: straight chords between the majors, a tick in at each, a short one at each 500
        for a0, a1 in zip(majors, majors[1:]):
            p0, p1 = polar(c, Ro, a0), polar(c, Ro, a1)
            cv.over(cv.cov(cv.seg(p0, p1, lw)), white)
        for a in majors:
            cv.over(cv.cov(cv.radial(a, Ro - tick, Ro + lw * 0.4, lw * 1.05)), white)
            # the foot of each major: a short step along the chord inside, as the car's crown
            cv.over(cv.cov(cv.seg(polar(c, Ro - tick, a), polar(c, Ro - tick, a + (2.2 if a < 0 else -2.2)), lw * 0.9)), white)
        for k in range(8):
            a = rpm_a(k + 0.5)
            r_ch = float(chord_r(a, rpm_a(k), rpm_a(k + 1)))
            cv.over(cv.cov(cv.radial(a, r_ch - tick * 0.42, r_ch, lw)), white)
        # numerals 1 .. 8, READY at 0, OFF at the end
        for k in range(1, 9):
            cv.text(str(k), 'next', R * 0.118, polar(c, R * 0.80, rpm_a(k)), (240, 240, 240))
        cv.text('READY', 'nextsb', R * 0.05, polar(c, R * 0.73, rpm_a(0) + 3.5), (232, 232, 232))
        cv.text('OFF', 'nextsb', R * 0.05, polar(c, R * 0.83, a_off + 4.5), (232, 232, 232))
        # the inner lens: a lighter disc with a fine dark rim
        lr = R * 0.62
        gl = 36 + 5 * np.clip(1 - cv.R / lr, 0, 1) - 4 * np.clip((cv.DY) / lr, 0, 1)
        cv.over(cv.cov(cv.R - lr), np.stack([gl, gl * 1.01, gl * 1.04], -1))
        cv.over(cv.cov(np.abs(cv.R - lr) - 0.9), (20, 20, 22), 0.9)
        cv.text('1/min x 1000', 'next', R * 0.058, (c[0], c[1] - R * 0.29), (236, 236, 236))
        # the TFT's trapezoid at the foot: flat top, sides sloping out and down past the face
        ty = c[1] + R * 0.385
        tx = R * 0.27
        sx, sy = R * 1.25, c[1] + R * 0.86
        trap = cv.poly([(c[0] - tx, ty), (c[0] + tx, ty), (c[0] + sx, sy), (c[0] + sx, H + 10), (c[0] - sx, H + 10), (c[0] - sx, sy)])
        # kept inside the dial's face: the TFT sits in the pod, never out over the side screens
        inside = cv.cov(cv.R - R * 1.10)
        cv.over(trap * inside, (6, 6, 7))
        # its rim: a fine lighter line along the top and sides
        for p0, p1 in (((c[0] - tx, ty), (c[0] + tx, ty)), ((c[0] + tx, ty), (c[0] + sx, sy)), ((c[0] - tx, ty), (c[0] - sx, sy))):
            cv.over(cv.cov(cv.seg(p0, p1, 1.6)) * inside, (58, 58, 60), 0.9)
        return cv

    lamps = []
    for (r0, r1) in warm_cells:
        lamps.append({'kind': 'warm', 'k0': r0 / 1000, 'k1': r1 / 1000})
    # shift fields over the warm ones (separate boxes: the shift fields sit just inside the chord, the warm-up cells
    # along the band outside it)
    for i, (r0, r1) in enumerate(fields):
        lamps.append({'kind': 'shift', 'k0': r0 / 1000, 'k1': r1 / 1000, 'shift': i, 'red': i >= 6})
    out = []
    for L in lamps:
        a0, a1 = rpm_a(L['k0']), rpm_a(L['k1'])
        if L['kind'] == 'warm':
            box = {'a0': round(a0 + 0.1, 2), 'a1': round(a1 - 0.1, 2), 'r0': round(Ro + lw * 0.8, 1), 'r1': round(R * 1.10, 1),
                   'warm': True}
        else:
            box = {'a0': round(a0 + 0.1, 2), 'a1': round(a1 - 0.1, 2), 'r0': round(Ro - tick - 2, 1), 'r1': round(Ro - lw * 0.8, 1),
                   'shift': L['shift'], 'red': L['red']}
        L['box'] = box
        L['a'] = (a0, a1)
        out.append(box)

    def draw_lit(cv, L, state):
        a0, a1 = L['a']
        if L['kind'] == 'warm':
            if state != 1:
                return
            d = cv.arc_sector(a0 + 0.6, a1 - 0.6, Ro + lw * 1.4, R * 1.085 - 2)
            cv.over(cv.cov(d), (255, 128, 20), 0.92)
        else:
            if state == 1 or (state == 3) != L['red']:
                return
            col = LIT[state]
            # the field: the area between the chord and the ticks' inner ends, inset a little
            k = int(L['k0'])
            ach0, ach1 = rpm_a(k), rpm_a(k + 1)
            chord = Ro * math.cos(rad((ach1 - ach0) / 2)) / np.cos(np.radians(cv.A - (ach0 + ach1) / 2))
            d = np.maximum(cv.arc_sector(a0 + 0.55, a1 - 0.55, Ro - tick + 1.5, R * 2), cv.R - (chord - lw * 1.3))
            cv.over(cv.cov(d), col, 0.95)
            cv.over(cv.cov(d + 2.5), (255, 240, 190) if state == 2 else (255, 140, 120), 0.35)

    rows = lit_rows(base, out, lambda cv, B, s: draw_lit(cv, lamps[out.index(B)], s))
    return {'w': W, 'h': H, 'c': list(c), 'R': R, 'rows': rows, 'lamps': out,
            'needle': {'pivot': list(c), 'len': R * 0.98, 'width': R * 0.03, 'hub': R * 0.15, 'tail': 0,
                       'map': [[0, round(rpm_a(0), 2)]] + [[k * 1000, round(rpm_a(k), 2)] for k in range(1, 9)] + [[8500, round(rpm_a(8.5), 2)]],
                       'rest': a_off + 1, 'color': [236, 74, 52], 'hubColor': [22, 22, 24]}}


# ======================================================================================================================
# Old-school motorsport tach (STACK-style, no name)
# ======================================================================================================================
def stack(R=272):
    W, H = 660, 652
    c = (330.0, 328.0)

    def rpm_a(k):
        if k <= 4:
            return 134.4 + k * (171.6 - 134.4) / 4
        return 171.6 + (k - 4) * 36.0

    white = (236, 236, 236)
    led = polar(c, R * 0.74, 97)

    def base():
        cv = Canvas(W, H, c)
        # the bezel: black, a soft sheen on its rounded lip
        bz = R * 1.19
        t = np.clip((cv.R - R) / (bz - R), 0, 1)
        bv = 10 + 22 * np.exp(-((t - 0.55) / 0.2) ** 2) * (0.6 + 0.4 * np.cos(np.radians(cv.A + 35)))
        cv.over(cv.cov(cv.R - bz), np.stack([bv, bv, bv * 1.03], -1))
        cv.over(cv.cov(np.abs(cv.R - bz + 1.5) - 1.0), (58, 58, 60), 0.6)
        # the face: dark charcoal
        g = 40 + 6 * np.clip(1 - cv.R / R, 0, 1)
        cv.over(cv.cov(cv.R - R), np.stack([g, g, g * 1.03], -1))
        cv.over(cv.cov(np.abs(cv.R - R) - 1.0), (8, 8, 9), 0.9)
        # the black panel on the right, where the maker's name sits on the original (left blank)
        p = [polar(c, R * 1.02, 63.0), polar(c, R * 0.86, 64.0), polar(c, R * 0.62, 78.0), polar(c, R * 0.64, 118.0),
             polar(c, R * 1.02, 130.0), polar(c, R * 1.1, 97)]
        panel = cv.poly(p) * cv.cov(cv.R - R + 1)
        cv.over(panel, (13, 13, 14))
        # the shift lamp in the panel: a small lens in a chrome ring
        cv.over(cv.cov(cv.disc(led, R * 0.072)), (150, 150, 152))
        cv.over(cv.cov(cv.disc(led, R * 0.058)), (46, 14, 12))
        cv.over(cv.cov(cv.disc((led[0] - R * 0.018, led[1] - R * 0.02), R * 0.016)), (110, 70, 66), 0.6)
        # the scale
        ro = R * 0.975
        for k in range(0, 11):
            a = rpm_a(k)
            w = R * (0.022 if k >= 4 else 0.018)
            L = R * (0.14 if k >= 4 else 0.09)
            cv.over(cv.cov(cv.radial(a, ro - L, ro, w)), white)
        k = 4.0
        while k < 10.61:
            if abs(k - round(k)) > 0.01:
                cv.over(cv.cov(cv.radial(rpm_a(k), ro - R * 0.075, ro, R * 0.012)), white)
            k += 0.2
        for k in range(4, 11):
            cv.text(str(k), 'helv', R * 0.15, polar(c, R * 0.725, rpm_a(k)), (242, 242, 242))
        cv.text('0', 'helv', R * 0.15, polar(c, R * 0.735, rpm_a(0) - 1.5), (242, 242, 242))
        for k in (1, 2, 3):
            cv.text(str(k), 'helv', R * 0.072, polar(c, R * 0.80, rpm_a(k)), (236, 236, 236))
        cv.text('kRPM', 'helv', R * 0.062, (c[0], c[1] + R * 0.25), (236, 236, 236))
        return cv

    lamps = [{'a0': 80.0, 'a1': 114.0, 'r0': round(R * 0.6, 1), 'r1': round(R * 0.9, 1), 'shift': 0, 'red': True}]

    def draw_lit(cv, L, state):
        if state != 3:
            return
        d = cv.disc(led, R * 0.058)
        cv.over(np.exp(-np.maximum(d, 0) / (R * 0.05)) * (d < R * 0.12), (255, 60, 30), 0.6)
        cv.over(cv.cov(d), (255, 52, 26))
        cv.over(cv.cov(cv.disc((led[0] - R * 0.012, led[1] - R * 0.014), R * 0.026)), (255, 190, 160), 0.8)

    rows = lit_rows(base, lamps, draw_lit)
    return {'w': W, 'h': H, 'c': list(c), 'R': R, 'rows': rows, 'lamps': lamps,
            'needle': {'pivot': list(c), 'len': R * 0.97, 'width': R * 0.038, 'hub': R * 0.12, 'tail': R * 0.16,
                       'map': [[k * 1000, round(rpm_a(k), 2)] for k in range(11)] + [[10600, round(rpm_a(10.6), 2)]],
                       'rest': round(rpm_a(0) - 1, 2), 'color': [238, 238, 238], 'hubColor': [52, 52, 54]}}


DIALS = {'e92': e92, 'f80': f80, 'stack': stack}


def build(name):
    d = DIALS[name]()
    j = to_json(d.pop('rows'))
    j['meta'] = d          # gen_ctach.py lays the dial out from this (centre, lamps, needles)
    with open(os.path.join(ROOT, 'art', 'ctd_%s.json' % name), 'w') as f:
        json.dump(j, f)
    return d


if __name__ == '__main__':
    import sys
    for n in (sys.argv[1:] or DIALS):
        d = build(n)
        print(n, d['w'], d['h'], len(d['lamps']), 'lamps')
