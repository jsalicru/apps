#!/usr/bin/env python3
"""Horizon: the cluster is one slab of smoked glass whose top edge is a great arc, edge to edge across the panel. The revs
are light on that edge: lit from 0 to the revs, pouring down into the glass, warming from white through amber to red
(shaders.js hglass, the only live layer). The glass, its ticks and numerals are a picture (hud/art hz_glass, image layer);
the gear sits at the top of the arc under the light, the speed big in the middle, boost / oil / fuel / range in the left
wing, now playing in the right. With the Waze map up the map sits 1:1 in the glass (490,132 940x480), the scale moves
above the edge, the speed goes to the left wing and the gear to the right.

  python3 tools/gen_horizon.py [repo root]       writes hud/art/hz_*.json and hud/layouts/horizon.json
  HZ_PNG=dir                                     also saves the art as PNGs there
"""
import base64
import io
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, 'fonts-src')
W, H = 1920, 660                       # the theme's area; BMW's strip under it
GEAR_GAP = (1214, 1525)                # BMW's gear window in the strip: never covered
MAP = [490, 132, 940, 480]             # the Waze map, 1:1
MAP_ARC, MAP_FADE = 70.0, 56.0         # the map's top: an arc this far inside the rev arc, faded in over this many px
VEIL = [450, 60, 1020, 230]             # the veil over the map's top (x, y, w, h): above the light, so it darkens that too
MAP_SIDE, MAP_FOOT = 40.0, 28.0        # and its sides and foot, faded in over these
SS = 2

# the arc: the glass's top edge, a circle through (960, APEX) and the two side faces
ARC_HALF, APEX, SAG = 930.0, 66.0, 270.0   # the circle: through (960, APEX) and (960 +- ARC_HALF, APEX + SAG)
R = (ARC_HALF ** 2 + SAG ** 2) / (2 * SAG)
HALF = 860.0                           # the glass ends 100 px in from each side: clear of the hood's corners (Dec 3 2026)
CX, CY = 960.0, APEX + R
A_MAX = math.degrees(math.asin(HALF / R))
A0, A1 = -A_MAX * 0.95, A_MAX * 0.95   # 0 and 8000 rpm
RED_FROM = 7000
BOT = 626.0                            # the glass's base (the map's bottom is 612)
ART_X = int(CX - HALF)                 # the art's left edge (100)
ART_Y = {'full': 60, 'map': 16}
ART_B = 652                            # its bottom: the reflection under the base

F2C = lambda f: round((f - 32) * 5 / 9.0, 2)
MI2KM = 1.609344


def ang_of(r):
    return A0 + (A1 - A0) * r / 8000.0


def pt(a, r):
    return CX + math.sin(math.radians(a)) * r, CY - math.cos(math.radians(a)) * r


def font(name, s):
    return ImageFont.truetype(os.path.join(FONTS, 'InterDisplay-%s.otf' % name), int(round(s * SS)))


def arc_y(x):
    return CY - math.sqrt(R * R - (x - CX) ** 2)


# ---------------------------------------------------------------- the art

def glass(view):
    """The glass slab as straight RGBA, panel px from (ART_X, ART_Y[view]) to (1890, ART_B)."""
    x0, y0 = ART_X, ART_Y[view]
    w, h = int(2 * HALF), ART_B - y0
    ys, xs = np.mgrid[0:h * SS, 0:w * SS].astype(np.float32) / SS
    xs += x0
    ys += y0
    rho = np.hypot(xs - CX, ys - CY)
    ang = np.degrees(np.arctan2(xs - CX, -(ys - CY)))
    rng = np.random.default_rng(7)

    sd = np.maximum.reduce([rho - R, ys - BOT, np.abs(xs - CX) - HALF])
    inside = np.clip(0.5 - sd * SS, 0, 1)
    if view == 'map':
        mx0, my0, mw, mh = MAP
        rr = 16.0
        qx = np.abs(xs - (mx0 + mw / 2.0)) - (mw / 2.0 - rr)
        qy = np.abs(ys - (my0 + mh / 2.0)) - (mh / 2.0 - rr)
        dmap = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - rr
        hole = np.clip(0.5 - dmap * SS, 0, 1)
    else:
        dmap, hole = None, 0.0
    depth = np.clip(R - rho, 0, 700)
    # smoked glass: lifting toward the top edge, a faint band of sheen low down, a whisper of noise
    body = 0.045 + 0.05 * np.exp(-depth / 140.0) + 0.012 * np.exp(-((ys - 480) / 60.0) ** 2)
    body += rng.normal(0, 0.003, body.shape).astype(np.float32)
    col = body[..., None] * np.array([0.92, 0.96, 1.0], np.float32)
    # the chamfer under the edge, the thin rims of the side faces and the base
    col += (np.exp(-((depth - 7) / 4.0) ** 2) * 0.10)[..., None]
    side = np.exp(-(np.abs(np.abs(xs - CX) - HALF) / 1.2) ** 2) * (ys < BOT) * (rho < R)
    base = np.exp(-(np.abs(ys - BOT) / 1.2) ** 2) * (np.abs(xs - CX) < HALF) * (rho < R)
    col += ((side + base) * 0.18)[..., None]
    # the edge: a hairline, red past RED_FROM
    edge = np.exp(-((rho - R) / 1.1) ** 2) * (np.abs(xs - CX) <= HALF)
    red = (ang >= ang_of(RED_FROM)).astype(np.float32)[..., None]
    ecol = np.array([0.32, 0.33, 0.35], np.float32) * (1 - red) + np.array([0.62, 0.11, 0.08], np.float32) * red
    alpha = np.maximum(inside, edge)
    col = col * inside[..., None] + ecol * edge[..., None]
    if view == 'map':
        # the map's window: the map comes up out of black. Its top follows an arc round the same centre as the revs
        # (MAP_ARC px inside the edge), fading in over MAP_FADE px under it; its sides and foot fade in too. The glass
        # darkens toward the window so there is no seam where it meets the black.
        mx1, my1 = mx0 + mw, my0 + mh
        sm = lambda e, v: (lambda t: t * t * (3 - 2 * t))(np.clip(v / e, 0, 1))
        seen = sm(MAP_SIDE, np.minimum(xs - mx0, mx1 - xs)) * sm(MAP_FOOT, my1 - ys)   # the top's arc: veil() over it
        veil = (1 - seen) * hole
        col = col * (1 - hole)[..., None] * (0.35 + 0.65 * sm(24.0, dmap))[..., None]
        alpha = alpha * (1 - hole) + veil
    # the reflection under the base: a faint sheet of the glass's light, fading down
    below = ys - BOT
    refl = np.exp(-np.clip(below, 0, 99) / 12.0) * (below > 1) * (np.abs(xs - CX) < HALF - 2) * 0.05
    col += refl[..., None] * np.array([0.8, 0.84, 0.9], np.float32)
    alpha = np.maximum(alpha, refl * 3.0)
    rgb = np.clip(col / np.maximum(alpha, 1e-4)[..., None], 0, 1)
    rgba = np.concatenate([rgb, np.clip(alpha, 0, 1)[..., None]], axis=2)
    im = Image.fromarray((rgba * 255 + 0.5).astype(np.uint8), 'RGBA')

    # ticks and numerals, drawn at SS then scaled down with the rest
    d = ImageDraw.Draw(im)
    out = view == 'map'
    S = lambda x, y: ((x - x0) * SS, (y - y0) * SS)
    for r in range(0, 8001, 250):
        a = ang_of(r)
        major, half = r % 1000 == 0, r % 500 == 0
        L = 14 if major else 7 if half else 4
        r0, r1 = (R + 6, R + 6 + L) if out else (R - 14, R - 14 - L)
        c = (150, 44, 34, 255) if r >= RED_FROM else (120, 124, 130, 255) if major else (78, 81, 86, 255)
        d.line([S(*pt(a, r0)), S(*pt(a, r1))], fill=c, width=int((2 if major else 1) * SS))
        if major:
            x, y = pt(a, R + 34 if out else R - 50)
            nc = (220, 70, 52, 255) if r >= RED_FROM else (168, 172, 178, 255)
            d.text(S(x, y), str(r // 1000), font=font('Light', 26), fill=nc, anchor='mm')
    if not out:
        # hairlines under the left wing's readings
        for cx, cy in ((250, 360), (520, 360), (250, 490), (520, 490)):
            d.rectangle([S(cx, cy + 18), S(cx + 200, cy + 19)], fill=(56, 58, 62, 255))
    return im.resize((w, h), Image.LANCZOS)


def smooth(e, v):
    t = np.clip(v / e, 0, 1)
    return t * t * (3 - 2 * t)


def veil():
    """Black over the map's top, its lower edge an arc round the revs' centre (MAP_ARC inside the rev arc, fading
    out over MAP_FADE px under it). It sits above the light, so the glass between the map and the rev edge goes dark
    too; it spares the edge itself and fades out just past the map's sides."""
    x0, y0, w, h = VEIL
    ys, xs = np.mgrid[0:h * SS, 0:w * SS].astype(np.float32) / SS
    xs += x0
    ys += y0
    rho = np.hypot(xs - CX, ys - CY)
    mx0, mx1 = MAP[0], MAP[0] + MAP[2]
    a = (1 - smooth(MAP_FADE, (R - MAP_ARC) - rho)) * smooth(10.0, R - rho - 12) * smooth(36.0, np.minimum(xs - mx0, mx1 - xs) + 36)
    rgba = np.zeros((h * SS, w * SS, 4), np.float32)
    rgba[..., 3] = a
    return Image.fromarray((rgba * 255 + 0.5).astype(np.uint8), 'RGBA').resize((w, h), Image.LANCZOS)


def png_json(im):
    b = io.BytesIO()
    im.save(b, 'PNG', optimize=True)
    return {'w': im.size[0], 'h': im.size[1], 'png': base64.b64encode(b.getvalue()).decode('ascii')}


ART = {'hz_glass': lambda: glass('full'), 'hz_glass_m': lambda: glass('map'), 'hz_veil': veil}


def write_art(app):
    out = os.path.join(app, 'art')
    made = {}
    for name, fn in ART.items():
        im = fn()
        made[name] = im
        with open(os.path.join(out, name + '.json'), 'w') as f:
            json.dump(png_json(im), f)
        if os.environ.get('HZ_PNG'):
            im.save(os.path.join(os.environ['HZ_PNG'], name + '.png'))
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

    def text(id_, x, baseline, w, t, font_, color='fg', align='left', **kw):
        # a font with a classic twin (hzc_, the "horizonFont" setting): the box fits either, each drawn on the same baseline
        alt = 'hzc_' + font_[3:] if font_ in ALT_FONTS else None
        top = max(base(font_), base(alt)) if alt else base(font_)
        h = top + max(cell(f) - base(f) for f in ([font_, alt] if alt else [font_]))
        x0 = x if align == 'left' else x - w if align == 'right' else x - w / 2.0
        d = {'id': id_, 'type': 'text', 'z': 4, 'x': int(round(x0)), 'y': int(round(baseline - top)), 'w': int(w),
             'h': h, 'text': t, 'font': font_, 'color': color, 'align': align, 'conn': 3}
        if alt and top != base(font_):
            d['fontDy'] = top - base(font_)
        return add(d, **kw)

    def zones(sig, hot, warn=None, cold=None):
        return [z for z in (dict(signal=sig, above=F2C(hot), color='hot'), dict(signal=sig, above=F2C(warn), color='warn') if warn else None,
                            dict(signal=sig, below=F2C(cold), color='cold') if cold else None) if z]
    OIL_Z, WATER_Z, IAT_Z = zones('oil', 260, 235, 160), zones('coolant', 240, None, 160), zones('intake', 180)
    LOW_RANGE = [dict(signal='range', below=round(50 * MI2KM, 2), color='low')]

    add({'id': 'bg', 'type': 'fill', 'class': 'content', 'z': 0, 'x': 0, 'y': 0, 'w': W, 'h': H, 'color': 'bg',
         'hole': MAP, 'holeWhen': 'mapUp', 'holeInset': 0, 'holeRadius': 16, 'holeAim': [0.5, 0.5], 'conn': 1})
    add({'id': 'strip_cover_l', 'type': 'fill', 'class': 'content', 'z': 0, 'x': 0, 'y': H, 'w': GEAR_GAP[0], 'h': 720 - H,
         'color': 'bg', 'stripRow': 'l', 'conn': 1})
    add({'id': 'strip_cover_r', 'type': 'fill', 'class': 'content', 'z': 0, 'x': GEAR_GAP[1], 'y': H, 'w': W - GEAR_GAP[1],
         'h': 720 - H, 'color': 'bg', 'stripRow': 'r', 'conn': 1})
    for view, when in (('full', '!mapUp'), ('map', 'mapUp')):
        y0 = ART_Y[view]
        add({'id': 'glass' + ('' if view == 'full' else '_m'), 'type': 'art', 'art': 'hz_glass' + ('' if view == 'full' else '_m'),
             'class': 'content', 'z': 1, 'x': ART_X, 'y': y0, 'w': int(2 * HALF), 'h': ART_B - y0, 'own': True,
             'toggle': when, 'conn': 1})
        # the light: over the whole glass and a little above its edge (the spill), under the text
        add({'id': 'light' + ('' if view == 'full' else '_m'), 'type': 'hglass', 'class': 'content', 'z': 2,
             'x': ART_X, 'y': 20, 'w': int(2 * HALF), 'h': int(BOT + 2 - 20), 'arc': [CX, round(CY, 2), round(R, 2)],
             'ang': [round(A0, 4), round(A1, 4)], 'box': [HALF, BOT],
             'toggle': when, 'conn': 2}, mapHole=MAP if view == 'map' else None)
    # over the map's top and the light: the map fades up out of black under an arc that follows the revs
    add({'id': 'veil', 'type': 'art', 'art': 'hz_veil', 'class': 'content', 'z': 3, 'x': VEIL[0], 'y': VEIL[1],
         'w': VEIL[2], 'h': VEIL[3], 'own': True, 'toggle': 'mapUp', 'conn': 2})

    full = '!mapUp'
    # the gear at the top of the arc, under the light; the drive programme under it
    text('gear', 960, 262, 220, '{{gearnum}}', 'hz_gear', align='center', toggle=full, hotWhen='now')
    text('prog', 960, 292, 240, '{{progWord}}', 'hz_lab', 'dim', 'center', toggle=full, spacing=3)
    # the speed, big in the middle
    text('speed', 960, 480, 360, '{{speed}}', 'hz_speed', align='center', toggle=full)
    text('speed_u', 960, 524, 120, '{{u:speed}}', 'hz_lab', 'dim', 'center', toggle=full, spacing=4)
    # the left wing: four readings
    rows = (('BOOST', '{{boost}}', '{{u:boostLc}}', None, 250, 360),
            ('OIL', '{{oil}}', '{{u:temp}}', OIL_Z, 520, 360),
            ('FUEL', '{{fuelPct}}', '%', None, 250, 490),
            ('RANGE', '{{range}}', '{{u:distLc}}', LOW_RANGE, 520, 490))
    for lab, v, u, z, x, y in rows:
        k = lab.lower()
        text(k + '_l', x, y - 56, 120, lab, 'hz_lab', 'dim', toggle=full, spacing=3)
        text(k + '_v', x + 150, y, 150, v, 'hz_val', align='right', toggle=full, lowWhen=z)
        text(k + '_u', x + 156, y, 44, u, 'hz_unit', 'dim', toggle=full)
    # the right wing: now playing
    add({'id': 'np_cover', 'type': 'cover', 'class': 'content', 'z': 4, 'x': 1250, 'y': 330, 'w': 132, 'h': 132, 'radius': 10,
         'showWhen': 'media', 'own': True, 'toggle': full, 'conn': 3})
    text('np_title', 1408, 378, 300, '{{mediaTitle}}', 'hz_title', toggle=full, showWhen='media', ellipsis=True)
    text('np_artist', 1408, 412, 300, '{{mediaArtist}}', 'hz_artist', 'dim', toggle=full, showWhen='media', ellipsis=True)
    add({'id': 'np_prog', 'type': 'chprog', 'class': 'content', 'z': 4, 'x': 1408, 'y': 442, 'w': 272, 'h': 7,
         'toggle': full, 'showWhen': 'media', 'conn': 3})
    text('np_el', 1408, 476, 80, '{{mediaElapsed}}', 'hz_small', 'dim', toggle=full, showWhen='media')
    text('np_left', 1680, 476, 80, '{{mediaLeft}}', 'hz_small', 'dim', 'right', toggle=full, showWhen='media')

    mp = 'mapUp'
    # map view: the speed in the left wing, the gear in the right, small readings under them, the song under the gear
    text('speed_s', 295, 452, 300, '{{speed}}', 'hz_speed_s', align='center', toggle=mp)
    text('speed_us', 295, 490, 120, '{{u:speed}}', 'hz_lab', 'dim', 'center', toggle=mp, spacing=4)
    text('gear_s', 1625, 452, 200, '{{gearnum}}', 'hz_gear_s', align='center', toggle=mp, hotWhen='now')
    text('prog_s', 1625, 490, 240, '{{progWord}}', 'hz_lab', 'dim', 'center', toggle=mp, spacing=3)
    for lab, v, u, z, x in (('OIL', '{{oil}}', '{{u:temp}}', OIL_Z, 128), ('BOOST', '{{boost}}', '{{u:boostLc}}', None, 248),
                            ('RANGE', '{{range}}', '{{u:distLc}}', LOW_RANGE, 368)):
        k = lab.lower()
        text(k + '_ls', x, 566, 100, lab, 'hz_lab', 'dim', toggle=mp, spacing=3)
        text(k + '_vs', x + 72, 596, 90, v, 'hz_sval', align='right', toggle=mp, lowWhen=z)
        text(k + '_us', x + 77, 596, 40, u, 'hz_sunit', 'dim', toggle=mp)
    text('np_title_s', 1470, 566, 340, '{{mediaTitle}}', 'hz_small_t', toggle=mp, showWhen='media', ellipsis=True)
    text('np_artist_s', 1470, 594, 340, '{{mediaArtist}}', 'hz_small', 'dim', toggle=mp, showWhen='media', ellipsis=True)

    # the strip, either side of BMW's gear window
    for k, lab, v, z, x in (('water', 'WATER', '{{coolant}}', WATER_Z, 120), ('iat', 'INTAKE', '{{intake}}', IAT_Z, 360)):
        text(k + '_l', x, 701, 80, lab, 'hz_lab', 'dim', stripRow='l', spacing=3)
        text(k + '_v', x + 160, 704, 70, v, 'hz_sval', align='right', stripRow='l', lowWhen=z)
        text(k + '_u', x + 165, 704, 40, '{{u:temp}}', 'hz_sunit', 'dim', stripRow='l')
    text('clock_v', 1662, 704, 100, '{{time}}', 'hz_sval', align='right', stripRow='r', rate=1000)
    text('clock_u', 1667, 704, 40, '{{ampmLc}}', 'hz_sunit', 'dim', stripRow='r', rate=1000)
    text('amb_l', 1710, 701, 46, 'OUT', 'hz_lab', 'dim', stripRow='r', spacing=3)
    text('amb_v', 1812, 704, 64, '{{ambientN}}', 'hz_sval', align='right', stripRow='r', rate=5000)
    text('amb_u', 1817, 704, 48, '{{u:temp}}', 'hz_sunit', 'dim', stripRow='r')

    return {
        'schemaVersion': 2, 'name': 'Horizon', 'theme': 'horizon',
        # the "horizonFont" setting: wide (Michroma, these fonts) or classic (Inter Display, the hzc_ twins)
        'fontSets': {'setting': 'horizonFont', 'sets': {'classic': {f: ['hzc_' + f[3:], max(base(f), base('hzc_' + f[3:])) - base('hzc_' + f[3:])]
                                                                    for f in ALT_FONTS}}},
        '_about': "One slab of smoked glass whose top edge is the rev counter, generated by tools/gen_horizon.py (edit that and "
                  "regenerate): the glass, its ticks and numerals are a picture (hud/art hz_glass, image layer); the revs are light "
                  "on its edge that pours down into the glass, white to amber to red (shaders.js hglass). The gear under the top "
                  "of the arc, the speed big in the middle, boost / oil / fuel / range on the left, now playing on the right. With "
                  "the Waze map up the map sits 1:1 in the glass, the scale moves above the edge, the speed goes left and the gear right.",
        'widgets': widgets,
    }


ALT_FONTS = ('hz_gear', 'hz_gear_s', 'hz_speed', 'hz_speed_s', 'hz_val', 'hz_sval', 'hz_lab')
FONT_NAMES = tuple('hzc_' + f[3:] for f in ALT_FONTS) + ('hz_gear', 'hz_gear_s', 'hz_speed', 'hz_speed_s', 'hz_val', 'hz_sval', 'hz_lab', 'hz_unit', 'hz_sunit',
              'hz_small', 'hz_small_t', 'hz_title', 'hz_artist')

if __name__ == '__main__':
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    app = os.path.join(root, 'apps', 'cluster_themes', 'hud')
    if not os.environ.get('HZ_NO_ART'):
        made = write_art(app)
        print('art:', ', '.join('%s %dx%d' % (k, v.size[0], v.size[1]) for k, v in sorted(made.items())))
    fonts = {}
    for f in FONT_NAMES:
        j = json.load(open(os.path.join(app, 'fonts', f + '.json')))
        fonts[f] = {'cellHeight': j['cellHeight'], 'baseline': j['baseline']}
    lay = build(fonts)
    path = os.path.join(app, 'layouts', 'horizon.json')
    with open(path, 'w') as f:
        json.dump(lay, f, indent=2)
        f.write('\n')
    print('wrote %s: %d widgets' % (path, len(lay['widgets'])))
