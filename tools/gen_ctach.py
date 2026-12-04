#!/usr/bin/env python3
"""gen_ctach.py - writes the Centre Tach theme (Cluster Themes "ctach"): an analog rev counter in the middle of the
cluster, flanked by two digital screens, laid out the way a modern sports car's cluster with one real dial in the
centre is. No maker's names, badges or art: the dial is one of OUR OWN classic BMW dials.

    python3 tools/gen_ctach.py      # writes hud/layouts/ctach_e46.json, ctach_e36.json and hud/art/ct_*.json

The centre dial is the E46 M3's or the E36's rev counter EXACTLY as those themes draw it, oil temperature gauge at its
foot included: this script reads their generated layouts (e46test2.json, e36.json; made by gen_e46.py / gen_e36.py),
keeps the rev counter's dial, ticks, zones, needle, printed figures and oil gauge, and moves them sideways so the dial
sits at x 960. Same widget types (e36dash, e36econ, e36needles), same shaders, same colours: no shader change. The
E36's faces keep their toggles (EU / US, the M3 faces with the redline setting), so it is the dial the E36 theme
would show. The setting "ctachDial" (e46 / e36) picks the layout (hud.js _chosenName: "ctach" -> "ctach_<dial>").

Around the dial: a round pod of the source theme's face colour; either side a dark glass screen (app-painted art,
hud/art/ct_scr_l / ct_scr_r) whose inner edge follows the pod. Left screen: digital speed, range, fuel, coolant. Right
screen: clock, outside temperature, now playing. BMW's bottom row keeps its gear / drive-mode gap (x 1214 .. 1525).
"""
import copy
import json
import math
import os
import sys
import base64
import io

from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'apps', 'cluster_themes', 'hud')
W, H = 1920, 720
CX = 960                          # the dial's new centre x
GAP = (1214, 1525)                # BMW's gear / drive-mode gap in the bottom row (y 652 .. 720)
TOP = 652                         # the bottom row starts here
LABEL = [128, 130, 136, 255]      # screen labels, a cool grey either face
RULE = [60, 62, 66, 255]


def load(name):
    with open(os.path.join(ROOT, 'layouts', name + '.json')) as f:
        return json.load(f)


def sx(v, dx):
    return round(v + dx, 2)


def scaled_font(name, k):
    """A copy of the baked font `name` drawn k times bigger, from its own TTF (sharp, not a stretched bitmap), each
    glyph's ink and advance where the original's would be scaled by k: the printed figures keep their exact spacing."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import bake_fonts as bf
    from bake_e46_fonts import ink_cols_rows
    out = '%s_x%d' % (name, round(k * 100))
    fdir = os.path.join(ROOT, 'fonts')
    with open(os.path.join(fdir, name + '.json')) as f:
        orig = json.load(f)
    bf.bake(fdir, out, orig['source'], round(orig['size'] * k), ''.join(orig['glyphs']))
    with open(os.path.join(fdir, out + '.json')) as f:
        fnt = json.load(f)
    for ch, g in fnt['glyphs'].items():
        o = orig['glyphs'][ch]
        g['advance'] = round(o['advance'] * k)
        bo, bn = ink_cols_rows(orig, ch), ink_cols_rows(fnt, ch)
        if bo and bn:
            g['ox'] = round((o['ox'] + bo[0]) * k) - bn[0]
    fnt['scaledFrom'] = [name, k]
    with open(os.path.join(fdir, out + '.json'), 'w') as f:
        json.dump(fnt, f, separators=(',', ':'))
    return out


def centre_parts(src, tach_c, tach_r, k=1.0, cy=None):
    """The source layout's rev counter, scaled k times round its centre and moved so the dial sits at (CX, cy):
    (dash faces, econ widgets, needle widgets, print widgets). Every position and length scales; angles, the value
    maps and the ink colours stay as they are, so it is the same dial, only bigger."""
    tx, ty = tach_c
    cy = ty if cy is None else cy
    X = lambda x: round(CX + (x - tx) * k, 2)
    Y = lambda y: round(cy + (y - ty) * k, 2)
    L = lambda v: round(v * k, 2)
    fonts = {}

    def font(n):
        if k == 1.0:
            return n
        if n not in fonts:
            fonts[n] = scaled_font(n, k)
        return fonts[n]

    def ticks(gs):
        return [[g[0], g[1], g[2], g[3], L(g[4]), L(g[5]), L(g[6])] + list(g[7:]) for g in gs]

    def zones(zs):
        return [[z[0], z[1], z[2], L(z[3]), L(z[4])] + list(z[5:]) for z in zs]

    def cham(E):
        if E.get('cham') and abs(E['cham'][0]) < 1e4:
            E['cham'] = [X(E['cham'][0]), E['cham'][1], X(E['cham'][2]), E['cham'][3]]

    def box(d):
        # a widget's box scaled round its centre
        cx, cyy = d['x'] + d['w'] / 2, d['y'] + d['h'] / 2
        w, h = round(d['w'] * k), round(d['h'] * k)
        d['x'], d['y'], d['w'], d['h'] = round(X(cx) - w / 2), round(Y(cyy) - h / 2), w, h

    dashes, econs, needles, prints = [], [], [], []
    for w in src['widgets']:
        t = w['type']
        if t == 'e36dash':
            if w['y'] >= TOP:
                continue                  # the strip pieces: ours are drawn below
            d = copy.deepcopy(w)
            tach = d['dials'][2]
            d['dials'] = [None, None, tach, None]
            tach['c'] = [X(tach['c'][0]), Y(tach['c'][1])]
            tach['r'] = L(tach['r'])
            if tach.get('cut'):
                tach['cut'] = Y(tach['cut'])
            tach['pivot'] = [X(tach['pivot'][0]), Y(tach['pivot'][1])]
            if tach.get('foot'):
                tach['foot'] = [L(tach['foot'][0])] + list(tach['foot'][1:])
            d['ticks'] = ticks([g for g in d.get('ticks', []) if g[0] == 2])
            d['zones'] = zones([z for z in d.get('zones', []) if z[0] == 2])
            for r in (d.get('revs') or {}).values():
                r['ticks'], r['zones'] = ticks(r.get('ticks', [])), zones(r.get('zones', []))
            for key in ('chrome',):
                if d.get(key):
                    d[key] = L(d[key])
            if d['face'].get('bezel'):
                d['face']['bezel'] = L(d['face']['bezel'])
            d['windows'] = []
            d['strips'] = []
            dashes.append((d, tach))
        elif t == 'e36econ':
            d = copy.deepcopy(w)
            box(d)
            T = d['tach']
            d['tach'] = [X(T[0]), Y(T[1]), L(T[2])] + ([Y(T[3])] if len(T) > 3 and T[3] and T[3] < 1e4 else list(T[3:]))
            E = d['econ']
            E['top'] = Y(E['top']) if E.get('top', 0) > 100 else E.get('top')
            E['ticks'] = [[X(q[0]), Y(q[1]), X(q[2]), Y(q[3]), L(q[4])] for q in E['ticks']]
            cham(E)
            econs.append(d)
        elif t == 'e36needles':
            d = copy.deepcopy(w)
            n = d['dials'][2]
            n['pivot'] = [X(n['pivot'][0]), Y(n['pivot'][1])]
            n['hub'], n['tail'] = L(n['hub']), L(n.get('tail', 0))
            n['needle'] = [L(n['needle'][0]), L(n['needle'][1])]
            d['dials'] = [None, None, n, None]
            E = d.get('econ')
            if E:
                E['pivot'] = [X(E['pivot'][0]), Y(E['pivot'][1])]
                E['top'] = Y(E['top']) if E.get('top', 0) > 100 else E.get('top')
                E['len'], E['width'] = L(E['len']), L(E['width'])
                if E.get('hub'):
                    E['hub'] = L(E['hub'])
                T = E['tach']
                E['tach'] = [X(T[0]), Y(T[1]), L(T[2])] + ([Y(T[3])] if len(T) > 3 and T[3] and T[3] < 1e4 else list(T[3:]))
                cham(E)
            d['_y0'] = Y(d['y'])
            needles.append(d)
        elif t in ('text', 'icon'):
            cx, cyy = w['x'] + w['w'] / 2, w['y'] + w['h'] / 2
            if abs(cx - tx) < tach_r + 30 and cyy < 600 and '{{' not in w.get('text', ''):
                d = copy.deepcopy(w)
                box(d)
                if t == 'text':
                    d['font'] = font(d['font'])
                    for key in ('fontDy', 'spacing'):
                        if d.get(key):
                            d[key] = round(d[key] * k)
                prints.append(d)
    return dashes, econs, needles, prints


def pod_face(face, tach, pad):
    """The source face's look, as a round pod round the dial: the box tall, the arch a circle pad px outside the dial."""
    f = copy.deepcopy(face)
    R = tach['r'] + pad
    f['box'] = [CX - R - 40, -60, CX + R + 40, TOP - 2]
    f['radius'] = 40
    f['arch'] = [CX, tach['c'][1], R]
    return f, R


HOOD = [
    [0, 273], [100, 141], [200, 85], [300, 57], [400, 36], [500, 21], [600, 18], [700, 12], [800, 3], [900, 2],
    [1000, 1], [1100, 2], [1200, 5], [1300, 10], [1400, 19], [1500, 37], [1600, 67], [1700, 84], [1800, 142], [1900, 225],
    [1920, 240],
]
HOOD_PAD = 22


def hood_y(x):
    """The first y the driver sees at x (shared/visible.js hoodY)."""
    if x <= HOOD[0][0]:
        return HOOD[0][1]
    for (ax, ay), (bx, by) in zip(HOOD, HOOD[1:]):
        if x <= bx:
            return ay + (by - ay) * (x - ax) / (bx - ax)
    return HOOD[-1][1]


# --- the screens' art ---------------------------------------------------------------------------------------------
SS = 3     # supersampling


def screen_art(x0, y0, x1, y1, pod, side):
    """A dark glass screen: a rounded box (the outer top corner a big round that keeps it under the hood's line) whose
    inner edge follows a circle round the pod, every corner rounded; a fine rim lit from above, a faint gradient, a
    little darker toward the pod. Returns (PIL RGBA image cropped to the drawn part, its x, y)."""
    import numpy as np
    S = SS
    w, h = x1 - x0, y1 - y0
    ys, xs = np.mgrid[0:h * S, 0:w * S].astype(np.float64)
    gx = x0 + (xs + 0.5) / S
    gy = y0 + (ys + 0.5) / S
    # the box: per-corner radii (outer top big)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    hx, hy = (x1 - x0) / 2, (y1 - y0) / 2
    px, py = gx - cx, gy - cy
    big = 190 if side == 'l' else 220
    r_tl, r_tr = (big, 28) if side == 'l' else (28, big)
    r = np.where(py < 0, np.where(px < 0, r_tl, r_tr), 28.0)
    qx, qy = np.abs(px) - hx + r, np.abs(py) - hy + r
    d_box = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r
    pcx, pcy, pr = pod
    d_cut = pr - np.hypot(gx - pcx, gy - pcy)
    k = 18.0      # smooth max: rounds the corners where the circle meets the box
    hh = np.clip(0.5 - 0.5 * (d_cut - d_box) / k, 0, 1)
    d = d_cut * (1 - hh) + d_box * hh + k * hh * (1 - hh)
    a = np.clip(0.5 - d, 0, 1)
    t = (gy - y0) / max(1, h)
    dp = np.maximum(-d_cut, 0)
    base = (12.0 + 7.0 * (1 - t)) * (1 - 0.35 * np.exp(-dp / 60.0))
    col = np.stack([base, base * 1.04, base * 1.12], -1)
    lit = 0.22 + 0.78 * np.clip(1 - t / 0.55, 0, 1)
    rim = np.clip(1.2 - np.abs(d + 1.4), 0, 1) * lit
    col = col + (np.array([126.0, 130.0, 138.0]) - col) * rim[..., None]
    rgba = np.concatenate([col, (a * 255)[..., None]], -1)
    # down to 1x: average the supersamples (colour weighted by coverage)
    rgba = rgba.reshape(h, S, w, S, 4)
    al = rgba[..., 3].mean(axis=(1, 3))
    cs = (rgba[..., :3] * rgba[..., 3:4]).sum(axis=(1, 3)) / np.maximum(rgba[..., 3:4].sum(axis=(1, 3)), 1e-6)
    out = np.concatenate([cs, al[..., None]], -1).clip(0, 255).astype(np.uint8)
    img = Image.fromarray(out, 'RGBA')
    bb = img.getbbox()       # cropped to what is drawn: every pixel of an image layer costs 8 bytes
    return img.crop(bb), x0 + bb[0], y0 + bb[1]


def art_json(img):
    buf = io.BytesIO()
    img.save(buf, 'PNG', optimize=True)
    return {'w': img.width, 'h': img.height, 'png': base64.b64encode(buf.getvalue()).decode('ascii')}


# --- the screens' readouts -------------------------------------------------------------------------------------
def txt(id_, x, y, w, h, text, font, color, align='left', conn=2, **kw):
    d = {'id': id_, 'type': 'text', 'z': 5, 'x': x, 'y': y, 'w': w, 'h': h, 'text': text, 'font': font,
         'color': color, 'align': align, 'conn': conn}
    d.update(kw)
    return d


WATER_HOT = [{'signal': 'coolant', 'above': 115.56, 'color': 'hot'}]
OIL_HOT = [{'signal': 'oil', 'above': 126.67, 'color': 'hot'}]
RANGE_LOW = [{'signal': 'range', 'below': 80.47, 'color': 'low'}]


def readouts(prefix, x, y, cols, step, conn):
    """A row of small readouts: a spaced label over a value, its unit after it."""
    out = []
    for i, (lab, val, unit, low) in enumerate(cols):
        cx = x + i * step
        out.append(txt('%s%d_l' % (prefix, i), cx, y, 140, 16, lab, 'hz_lab', LABEL, 'left', conn, fontDy=1, spacing=3))
        v = txt('%s%d_v' % (prefix, i), cx - 30, y + 24, 150, 44, val, 'hz_val', 'fg', 'right', conn, fontDy=7)
        if low:
            v['lowWhen'] = low
        out.append(v)
        out.append(txt('%s%d_u' % (prefix, i), cx + 124, y + 50, 44, 20, unit, 'hz_unit', LABEL, 'left', conn))
    return out


def left_screen(lx0, lx1):
    """Speed, its unit, then range / fuel / water in a row."""
    mid = 340                     # left of the bigger dial's pod (Dec 4 2026: dial x1.13 .. 1.15)
    out = [
        txt('spd', mid - 230, 196, 460, 148, '{{speed}}', 'hz_speed', 'fg', 'center', fontDy=33),
        txt('spd_u', mid - 60, 366, 120, 16, '{{u:speed}}', 'hz_lab', LABEL, 'center', fontDy=1, spacing=4),
        {'id': 'rule_l', 'type': 'rule', 'z': 5, 'x': mid - 250, 'y': 416, 'w': 500, 'h': 2, 'color': RULE[:3], 'conn': 2},
    ]
    out += readouts('l', mid - 260, 446, [('RANGE', '{{range}}', '{{u:distLc}}', RANGE_LOW),
                                          ('FUEL', '{{fuelPct}}', '%', None),
                                          ('WATER', '{{coolant}}', '{{u:temp}}', WATER_HOT)], 165, 2)
    return out


def right_screen(rx0, rx1):
    """Clock and outside temperature on top, now playing under them (cover, title, artist, progress), then trip, oil,
    intake."""
    x = 1340                      # right of the bigger dial's pod
    c = 3
    out = [
        txt('clock', x, 140, 200, 44, '{{time}}', 'hz_val', 'fg', 'left', c, fontDy=7),
        txt('ampm', x + 186, 166, 40, 20, '{{ampmLc}}', 'hz_unit', LABEL, 'left', c),
        txt('amb', 1580, 140, 170, 44, '{{ambient}}', 'hz_val', 'fg', 'right', c, fontDy=7),
        txt('amb_u', 1756, 166, 40, 20, '{{u:temp}}', 'hz_unit', LABEL, 'left', c),
        {'id': 'rule_r', 'type': 'rule', 'z': 5, 'x': x, 'y': 210, 'w': 470, 'h': 2, 'color': RULE[:3], 'conn': c},
        {'id': 'np_cover', 'type': 'cover', 'class': 'content', 'z': 5, 'x': x, 'y': 238, 'w': 164, 'h': 164,
         'radius': 10, 'own': True, 'conn': c},
        txt('np_title', x + 182, 262, 288, 38, '{{mediaTitle}}', 'hz_title', 'fg', 'left', c, showWhen='media', ellipsis=True),
        txt('np_artist', x + 182, 302, 288, 28, '{{mediaArtist}}', 'hz_artist', LABEL, 'left', c, showWhen='media', ellipsis=True),
        {'id': 'np_prog', 'type': 'chprog', 'class': 'content', 'z': 5, 'x': x + 182, 'y': 360, 'w': 288, 'h': 7,
         'showWhen': 'media', 'conn': c},
        txt('np_el', x + 182, 374, 80, 24, '{{mediaElapsed}}', 'hz_small', LABEL, 'left', c, showWhen='media'),
        txt('np_left', x + 390, 374, 80, 24, '{{mediaLeft}}', 'hz_small', LABEL, 'right', c, showWhen='media'),
        txt('np_none', x + 182, 300, 288, 38, 'Nothing playing', 'hz_title', LABEL, 'left', c, showWhen='!media'),
        {'id': 'rule_r2', 'type': 'rule', 'z': 5, 'x': x, 'y': 428, 'w': 470, 'h': 2, 'color': RULE[:3], 'conn': c},
    ]
    out += readouts('r', x + 30, 446, [('OIL', '{{oil}}', '{{u:temp}}', OIL_HOT),
                                       ('BOOST', '{{boost}}', '{{u:boostLc}}', None),
                                       ('INTAKE', '{{intake}}', '{{u:temp}}', None)], 160, c)
    return out


# How much bigger than in its own theme the dial is drawn (Jose, Dec 4 2026: "exactly as they are, just bigger"): as
# big as the cluster's height allows, the pod's top just under the hood line and the dial's flat foot above BMW's
# bottom row. SCALE_MAX keeps a little air round it.
SCALE_MAX = 1.15
POD_TOP = 4                       # the pod's top (y)
FOOT_MAX = 646                    # the lowest the dial's flat foot may sit (y)


def fit_scale(tach, pad):
    """(k, centre y): the biggest scale (up to SCALE_MAX) at which the pod's top and the dial's foot both fit."""
    below = (tach.get('cut') or tach['c'][1] + tach['r']) - tach['c'][1]
    k = min(SCALE_MAX, (FOOT_MAX - POD_TOP) / (tach['r'] + pad + below))
    return round(k, 3), round(POD_TOP + (tach['r'] + pad) * k, 1)


def build(key, src_name, pad, label):
    src = load(src_name)
    dash0 = next(w for w in src['widgets'] if w['type'] == 'e36dash' and w['y'] < TOP)
    tach = dash0['dials'][2]
    k, cy = fit_scale(tach, pad)
    pad = pad * k
    dashes, econs, needles, prints = centre_parts(src, tach['c'], tach['r'], k, cy)
    widgets = []
    pod = None
    for d, t in dashes:
        face, R = pod_face(d['face'], t, pad)
        pod = (CX, t['c'][1], R)
        d['face'] = face
        d['x'], d['y'], d['w'], d['h'] = 0, 0, W, TOP
        d['id'] = 'ct_' + d['id']
        widgets.append(d)
        # the bottom row either side of BMW's gap: the same shader, nothing but its black background there
        for suf, (x, w) in (('_a', (0, GAP[0])), ('_b', (GAP[1], W - GAP[1]))):
            p = copy.deepcopy(d)
            p['id'] = d['id'] + suf
            p['x'], p['y'], p['w'], p['h'] = x, TOP, w, H - TOP
            p['face'] = dict(face, box=[-500, -500, -400, -400])     # no pod down here: black, as BMW's own row
            p['dials'] = [None, None, None, None]
            p['ticks'], p['zones'] = [], []
            p.pop('revs', None)
            widgets.append(p)
    for e in econs:
        e['id'] = 'ct_' + e['id']
        widgets.append(e)
    for p in prints:
        p['id'] = 'ct_' + p['id']
        widgets.append(p)
    for n in needles:
        n['id'] = 'ct_' + n['id']
        half = round(pod[2])
        y0 = max(0, int(n.pop('_y0')))
        n['x'], n['w'], n['y'], n['h'] = CX - half, 2 * half, y0, TOP - y0
        widgets.append(n)

    # the screens
    pcx, pcy, R = pod
    gap = 18
    ly0, ly1 = 92, 610
    limg, lx, ly = screen_art(48, ly0, int(pcx - R + 70), ly1, (pcx, pcy, R + gap), 'l')
    rimg, rx, ry = screen_art(int(pcx + R - 70), ly0, W - 48, ly1, (pcx, pcy, R + gap), 'r')
    arts = {}
    arts['ct_scr_l_' + key] = (limg, lx, ly)
    arts['ct_scr_r_' + key] = (rimg, rx, ry)
    widgets.append({'id': 'scr_l', 'type': 'art', 'art': 'ct_scr_l_' + key, 'class': 'content', 'z': 2, 'x': lx,
                    'y': ly, 'w': limg.width, 'h': limg.height, 'own': True, 'conn': 1})
    widgets.append({'id': 'scr_r', 'type': 'art', 'art': 'ct_scr_r_' + key, 'class': 'content', 'z': 2, 'x': rx,
                    'y': ry, 'w': rimg.width, 'h': rimg.height, 'own': True, 'conn': 1})
    widgets += left_screen(lx, lx + limg.width)
    widgets += right_screen(rx, rx + rimg.width)
    print('  %s: dial x%.3f, centre y %.1f, pod r %.1f' % (key, k, cy, R))
    # no bezel-curve corner art: the screens' tops already follow the hood, the rest is black

    out = {'schemaVersion': 2, 'name': 'Centre Tach (%s)' % label, 'packWaste': 3, 'theme': src['theme'],
           '_about': 'Centre Tach, generated by tools/gen_ctach.py (edit that and regenerate): the %s theme\'s rev '
                     'counter and oil gauge exactly as that theme draws them, moved to the middle, with a digital '
                     'screen either side.' % label,
           'widgets': widgets}
    if 'redline' in src:
        out['redline'] = src['redline']
    return out, arts


# the drawn dials (tools/gen_ctach_dials.py): how far out each reaches (x R) for the screens' cut, warm-up and shift
# settings. Shift: the G80's own revs (redline 7200): lamps from 5800 rpm, all by 6900, blinking from 7000. Warm-up:
# the oil from 110 F (all lit) to 176 F (all out), when the S58 frees its full revs.
DRAWN = {
    'e92': {'label': 'E92 M3', 'reach': 1.19, 'warm': [110, 176], 'shift': [5800, 6900, 7000]},
    'f80': {'label': 'F80 M3', 'reach': 1.13, 'warm': [110, 176], 'shift': [5800, 6900, 7000]},
    'stack': {'label': 'Motorsport', 'reach': 1.19, 'warm': None, 'shift': [6900, 6900, 7000]},
}


def build_drawn(key):
    """A Centre Tach layout round one of gen_ctach_dials.py's dials: black behind everything, the dial (its own image
    layer, lamps and all), the needles (e36needles), the two screens."""
    cfg = DRAWN[key]
    with open(os.path.join(ROOT, 'art', 'ctd_%s.json' % key)) as f:
        meta = json.load(f)['meta']
    dx = CX - meta['c'][0]
    cy = meta['c'][1]
    widgets = [
        {'id': 'bg', 'type': 'fill', 'class': 'content', 'z': 0, 'x': 0, 'y': 0, 'w': W, 'h': TOP, 'color': 'bg'},
        {'id': 'bg_a', 'type': 'fill', 'class': 'content', 'z': 0, 'x': 0, 'y': TOP, 'w': GAP[0], 'h': H - TOP, 'color': 'bg'},
        {'id': 'bg_b', 'type': 'fill', 'class': 'content', 'z': 0, 'x': GAP[1], 'y': TOP, 'w': W - GAP[1], 'h': H - TOP, 'color': 'bg'},
    ]
    lamps = meta['lamps']
    dial = {'id': 'dial', 'type': 'dialart', 'art': 'ctd_' + key, 'class': 'content', 'z': 3, 'x': round(dx), 'y': 0,
            'w': meta['w'], 'h': meta['h'], 'c': meta['c'], 'lamps': lamps, 'own': True, 'conn': 1}
    if cfg['warm'] and any(l.get('warm') for l in lamps):
        dial['warm'] = cfg['warm']
    if cfg['shift'] and any('shift' in l for l in lamps):
        dial['shift'] = cfg['shift']
    widgets.append(dial)
    n = meta['needle']
    nd = {'signal': 'rpm', 'pivot': [CX, cy], 'hub': round(n['hub'], 2), 'tail': round(n['tail'], 2),
          'needle': [round(n['len'], 2), round(n['width'], 2)], 'map': n['map'], 'rest': n['rest'], 'resp': 28}
    nw = {'id': 'needles', 'type': 'e36needles', 'class': 'content', 'z': 6, 'x': round(dx), 'y': 0, 'w': meta['w'],
          'h': meta['h'], 'mph': True, 'dials': [None, None, nd, None], 'needleColor': n['color'],
          'hubColor': n['hubColor'], 'look46': 0}
    oil = meta.get('oil')
    if oil:
        nw['econ'] = {'signal': 'oil', 'pivot': [CX, round(oil['pivot'][1], 2)], 'top': round(oil['pivot'][1] - 2, 2),
                      'len': round(oil['len'], 2), 'width': round(oil['width'], 2), 'cham': [-100000.0, 0, 100000.0, 0],
                      'tach': [CX, cy, round(meta['R'] * 1.0, 2), 100000.0], 'map': oil['map'], 'rest': oil['rest'],
                      'hub': round(oil['hub'], 2)}
    widgets.append(nw)

    # the screens, cut round the dial
    Rp = meta['R'] * cfg['reach']
    gap = 18
    ly0, ly1 = 92, 610
    limg, lx, ly = screen_art(48, ly0, int(CX - Rp + 70), ly1, (CX, cy, Rp + gap), 'l')
    rimg, rx, ry = screen_art(int(CX + Rp - 70), ly0, W - 48, ly1, (CX, cy, Rp + gap), 'r')
    arts = {'ct_scr_l_' + key: (limg, lx, ly), 'ct_scr_r_' + key: (rimg, rx, ry)}
    widgets.append({'id': 'scr_l', 'type': 'art', 'art': 'ct_scr_l_' + key, 'class': 'content', 'z': 2, 'x': lx,
                    'y': ly, 'w': limg.width, 'h': limg.height, 'own': True, 'conn': 1})
    widgets.append({'id': 'scr_r', 'type': 'art', 'art': 'ct_scr_r_' + key, 'class': 'content', 'z': 2, 'x': rx,
                    'y': ry, 'w': rimg.width, 'h': rimg.height, 'own': True, 'conn': 1})
    widgets += left_screen(lx, lx + limg.width)
    widgets += right_screen(rx, rx + rimg.width)
    out = {'schemaVersion': 2, 'name': 'Centre Tach (%s)' % cfg['label'], 'packWaste': 3, 'theme': 'e36',
           '_about': 'Centre Tach, generated by tools/gen_ctach.py (edit that and regenerate): the %s rev counter drawn by '
                     'tools/gen_ctach_dials.py (its warm-up and shift lamps lit by the app), a digital screen either '
                     'side.' % cfg['label'],
           'widgets': widgets}
    return out, arts


def main():
    for key in DRAWN:
        if not os.path.exists(os.path.join(ROOT, 'art', 'ctd_%s.json' % key)):
            continue
        lay, arts = build_drawn(key)
        with open(os.path.join(ROOT, 'layouts', 'ctach_%s.json' % key), 'w') as f:
            json.dump(lay, f)
        for name, (img, _x, _y) in arts.items():
            with open(os.path.join(ROOT, 'art', name + '.json'), 'w') as f:
                json.dump(art_json(img), f)
        print('ctach_%s: %d widgets' % (key, len(lay['widgets'])))
    for key, src, pad, label in (('e46', 'e46test2', 30, 'E46 M3'), ('e36', 'e36', 30, 'E36')):
        lay, arts = build(key, src, pad, label)
        with open(os.path.join(ROOT, 'layouts', 'ctach_%s.json' % key), 'w') as f:
            json.dump(lay, f)
        for name, (img, _x, _y) in arts.items():
            with open(os.path.join(ROOT, 'art', name + '.json'), 'w') as f:
                json.dump(art_json(img), f)
        print('ctach_%s: %d widgets' % (key, len(lay['widgets'])))


if __name__ == '__main__':
    main()
