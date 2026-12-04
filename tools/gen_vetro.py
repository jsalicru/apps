"""gen_vetro.py - writes apps/cluster_themes/hud/layouts/vetro.json

Vetro: an Italian GT style cluster on the 1920x720 panel (Nov 24 2026, after photos of a Ferrari's dash), drawn by one
rdash effect layer (shaders.js) with text layers over it:
- the floor: a perforated metal plate seen low, lit in front, black toward the horizon, the dash's shadows and a soft
  reflection of the dial on it;
- the rev counter in the middle under glass: 0 at six o'clock, clockwise to 8 at half past one; a ladder of ticks with
  a dot at each thousand, red past the redline; silver Michroma numbers (a free face after Microgramma) with a soft
  shadow; a red needle with a glow and a centre cap; the face black, red or yellow (setting "vetroDial"); see-through
  navy boxes for the speed (mph / km/h) and the gear (AUTO / MANUAL under it) in its lower right;
- on the left a borderless blue panel fading into the dial: four recessed bars (boost, or intake with "Show boost" off;
  oil temperature; water temperature; oil pressure) with their readings, the fuel cells and the range under it;
- on the right a framed glass panel: the drive mode, "Tires", the car as an x-ray from above, each tyre's pressure and
  temperature in a box, its wheel green or red (under 33 psi).
With "Show Waze map inside the theme" on, Waze's map takes the right panel while it shows; the gauges stay on the left
always (jsalicru, Nov 28 2026).
Without the map the right panel shows the setting "vetroRight": now playing (the song, the artist, its progress; the
default) or the tyres. No HV battery gauge (the M3 has none).
Nothing in the strip (covered, BMW's gear letter left clear, as Circuit).

    python3 tools/gen_vetro.py .
"""
import json
import math
import sys

W, H = 1920, 660
# (jsalicru, Nov 28 2026: the tach bigger, down into BMW's strip: its foot runs on under y 660 left of the gear gap,
# drawn there by a small second dash layer, "dash_low"; was 960, 330, 300)
CX, CY, R = 960, 370, 340
NX = 628                                                # the needle layer's left end (its tip reaches x 632; BMW's belt light ends at 626)
STRIP_R = 1210                                          # the strip piece's right end: clear of BMW's gap (x 1214 to 1525)
START, SWEEP, THOUSANDS, RED = 180, 225, 8, 7200
FAST = 45
# (jsalicru, Nov 27 2026: the panels as big as the screen allows, near its top to just over BMW's strip)
# (jsalicru, Nov 28 2026: out to the screen's left edge, no bowed end, as the map runs out on the right; was 70 .. 26)
LEFT = [0, 36, 646, 0]                                 # the left panel: its end x, top, bottom, bow
RIGHT = [36, 646, 1890, 1862]                           # the right panel: top, bottom, right x at the top, at the bottom
CAR = [1560, 372, 175, 90]
LCURVE_R, LCURVE_GAP = R + 40, 24                      # the bars' right ends round the dial (Nov 28)
BAR_R, BAR_W = 640, 482                                # the left bars: one column, its right edge clear of the dial
# the Waze map (setting "Show Waze map inside the theme"; jsalicru, Nov 28 2026: in the right panel, the gauges on the left
# always; it was in the left panel to 0.25): the window from under the panel's header (the drive mode, the red line) to
# just over its foot, from under the dial's ring (where it fades out) to the panel's slanted right end
# (jsalicru, Nov 30 2026: as big as the map can be at the phone's own pixels) waze-on-cluster sends a 1088x480 picture, so
# a window at most 480 tall shows it 1:1 (a taller one enlarges it): each window keeps its width and is 480 tall, centred
# in the room it had. NATIVE_H is the picture's height; hud.js _mapHost then hosts a part of the window's own size.
NATIVE_H = 480
def native(box):
    return [box[0], box[1] + (box[3] - NATIVE_H) // 2, box[2], NATIVE_H]
MAP = native([1180, RIGHT[0] + 44, 1920 - 1180, RIGHT[1] - 10 - (RIGHT[0] + 44)])
MAP_AIM = round((1605 - MAP[0]) / float(MAP[2]), 3)
# "Map + Music" (setting "vetroMap" left; jsalicru, Nov 28 2026): the map in the left panel, now playing on the right as
# without the map, and while the map shows the oil temperature and the fuel on the tach's right edge between the 8 and the
# 0, the boost on its inner ring from the 0 round the left and over the top (his sketch); the bars give way to the map
# (jsalicru, Nov 28 2026, car photo: the map's right end was a straight line, leaving the panel bare where the dial's
# ring curves away at the top and bottom) the map runs on to x 840 under the dial; the dash fades it out round the ring
# (from R + 20 out), so it hugs the ring top to bottom
# (Dec 4 2026, back from 0.33.0) 840x608, a row in from the panel's top and foot: the size the phone draws the map at for
# this window (waze-on-cluster's map sizes, CarPlay's patch with res 840x608, the height a multiple of 4), so the map lands
# 1:1 in the full height of the panel. With a phone still drawing 1088x480 it shows an enlarged part, as before 0.33.2.
MAP_L = [0, LEFT[1] + 1, 840, LEFT[2] - LEFT[1] - 2]
MAP_L_AIM = [0.37, 0.55]                                 # the car's arrow at x ~310, the middle of the part in view
# (jsalicru, Nov 30 2026: both sides the same size as the map) while Map + Music's map shows, the left panel hugs the map
# window and the right panel takes the same top and foot ("mapLeft" / "mapRight", the right end's slant kept), now
# playing set smaller to fit: a COV_ML cover from ML_COV_Y, the rest under it as before
def right_x(y):
    return round(RIGHT[2] + (RIGHT[3] - RIGHT[2]) * (y - RIGHT[0]) / float(RIGHT[1] - RIGHT[0]), 1)
LEFT_ML = [LEFT[0], MAP_L[1], MAP_L[1] + MAP_L[3], LEFT[3]]
RIGHT_ML = [MAP_L[1], MAP_L[1] + MAP_L[3], right_x(MAP_L[1]), right_x(MAP_L[1] + MAP_L[3])]
COV_ML, ML_COV_Y = 200, RIGHT_ML[0] + 50
# (jsalicru, Dec 4 2026: "with the map up on the left, the tach offset to the right some to get more space for the map,
# then work on the layout of the music side"; "give me the option on the tach size": setting "Tach with the map",
# vetroMapDial big / small, hud.js "mapLs") while Map + Music's map shows with it on small, the dial is drawn smaller and further right
# (MLX, MLY, MLR; its text, needle and arcs moved and scaled round it, the same fonts), so ~200 px more of the map is in
# view; its bezel stays above BMW's gear gap (x 1214 on, from y 652) and above the strip, so no foot. Now playing then
# stands in one column right of the dial: the heading, the cover, the artist, the song, the progress.
MLX, MLY, MLR = 1120, 330, 300
# ("both should maximize map space, but with the tach size option") on Full size the dial keeps its size and moves BLX - CX
# right: as far as its foot in the strip allows (the band's edge reaches x ~1234 at y 660; the foot's layer ends at 1210, its
# last FOOT_FADE px faded to black in a picture, vt_foot_fade) and Map + Music's fuel arc stays above the gear gap
BLX = 1050
FOOT_FADE = [1146, 660, 64, 60]                          # x, y, w, h: the shifted foot's right end fading out
MS = MLR / float(R)                                      # 0.88
MLM_X = 1490                                             # the music column's left end (clear of the dial's bezel)
COV_MM, MM_COV_Y = 236, RIGHT_ML[0] + 116                # its cover and the cover's top
EDGE_R, EDGE_W = 322, 11                                 # the edge arcs: radius, width
RING_R, RING_W = 170, 9                                  # the boost ring
BOOST_A = (95, 315)                                      # screen deg (0 at three o'clock, clockwise)                                        # the car's arrow in the middle of the part in view (x ~1340 to ~1870)
ROW_Y, ROW_DY = 160, 104                                # the bars' rows (always in the left panel); the fuel a row under the last
FACES = {                                                # the numbers' colours per face: (0..7, 8)
    'black': (('num', 'numLow'), ('numRed', 'numRedLow')),
    'red': (('num', 'numLow'), ('numBlack', 'numBlackLow')),
    'yellow': (('numDark', 'numDarkLow'), ('numRed', 'numRedLow')),
}
# the left bars: icon, value, unit, signal, min, max (+ the boost row's stand-in while "Show boost" is off)
# Sweep's temperature bands (jsalicru, Nov 26 2026), deg C: the bar and its reading cold blue, warm orange, hot red
F2C = lambda f: round((f - 32) * 5 / 9.0, 2)
ZONES = {
    'oil': [{'above': F2C(260), 'color': 'hot'}, {'above': F2C(235), 'color': 'warn'}, {'below': F2C(160), 'color': 'cold'}],
    'coolant': [{'above': F2C(240), 'color': 'hot'}, {'below': F2C(160), 'color': 'cold'}],
    'intake': [{'above': F2C(180), 'color': 'hot'}],
}
FUEL_LOW = 80.47                                         # km: the fuel and range amber under 50 miles
# Sweep's rev scales ("revScale"): even, or race (5000 rpm half way round), race55 (5500): the angle goes as
# (rpm / 8000) ^ spread
REV_CURVES = {name: round(math.log(0.5) / math.log(rpm / 8000.0), 4) for name, rpm in (('race', 5000), ('race55', 5500))}
# and on them, as Sweep's, the top squeezed: from 7400 rpm to 8000 in 3/8 of its width, 7 and 8 closer (jsalicru)
TAIL = [7400, 0.375]
REV_TAILS = {name: TAIL for name in REV_CURVES}


def rev_pos(v, curve, tail):
    """Where rpm v (0..1 of the scale) sits round the dial (0..1), as the shaders have it (u_curve)."""
    if not tail:
        return v ** curve
    p0, p = (tail[0] / 8000.0) ** curve, v ** curve
    s0 = 1 - (1 - p0) * tail[1]
    return p * s0 / p0 if p <= p0 else s0 + (p - p0) * tail[1]

# (jsalicru, Nov 28 2026: the two oil gauges together, the water temperature a row down)
ROWS = [
    ('gauge', '{{boost}}', '{{u:boostLc}}', 'vt_small', 'boost', 0, 2.758),
    ('oilcan', '{{oil}}', '{{u:temp}}', 'vt_deg', 'oil', 50, 150),
    ('oilcan', '{{oilP}}', '{{u:boostLc}}', 'vt_small', 'oilP', 0, 5.516),
    ('therm', '{{coolant}}', '{{u:temp}}', 'vt_deg', 'coolant', 50, 130),
]


# ---------------------------------------------------------------- the outer corners
# What the driver sees of the G80's panel at its top corners (Jose's Calibration grid photo, Dec 3 2026): the bezel's edge as
# [x, first visible y], measured, then CORNER_IN px further in so the rim sits clear of it
G80_EDGE_L = [(0, 215), (41, 187), (110, 135), (197, 80), (297, 30), (360, 7), (420, 0)]
G80_EDGE_R = [(1400, 0), (1503, 7), (1603, 30), (1703, 72), (1800, 135), (1879, 208), (1920, 254)]
CORNER_IN = 7
CORNER_L = [0, 0, 440, 300]                              # the pictures: x, y, w, h
CORNER_R = [1470, 0, 450, 300]
FADE_BOX = [1760, 200, 160, 460]                           # the right panel's end fade: x, y, w, h (edge_r())
EDGE_FADE = 96                                           # px over which the glass fades to black before the panel's end
RIM = (112, 128, 154)                                    # a touch brighter than the panels' own 1 px frame (84, 95, 114)


def corners(root):
    """Two pictures (hud/art vt_corner_l / _r): black above the bezel's curve, a fine rim along it fading out where it
    meets the panels' straight edges."""
    import base64, io
    import numpy as np
    from PIL import Image
    SS = 3
    out = {}
    for side, box, edge in (('l', CORNER_L, G80_EDGE_L), ('r', CORNER_R, G80_EDGE_R)):
        x0, y0, w, h = box
        xs = np.arange(w * SS, dtype=np.float64) / SS + x0 + 0.5 / SS
        ys = np.arange(h * SS, dtype=np.float64) / SS + y0 + 0.5 / SS
        ex = np.array([p[0] for p in edge], np.float64)
        ey = np.array([p[1] for p in edge], np.float64) + CORNER_IN
        cy = np.interp(xs, ex, ey)                          # the curve's y at each x
        # a smooth curve: average the polyline over a short run
        k = 24 * SS
        cy = np.convolve(np.pad(cy, k, mode='edge'), np.ones(2 * k + 1) / (2 * k + 1), mode='same')[k:-k]
        Y, C = np.meshgrid(ys, cy, indexing='ij')
        slope = np.gradient(cy, 1.0 / SS)
        d = (Y - C) / np.sqrt(1 + slope ** 2)[None, :]      # px below the curve (+ inside the panel)
        black = np.clip(0.5 - d * SS, 0, 1)
        # the rim: 1.4 px just inside the curve, faded out over its last 70 px where the curve turns into the panel's
        # top (left: from x ~300 on; right: up to x ~1580) and into its side (y past ~200)
        rim = np.exp(-((d - 1.2) / 0.75) ** 2)
        X = np.broadcast_to(xs[None, :], Y.shape)
        along = np.clip((Y - 30) / 40.0, 0, 1) * np.clip((270 - Y) / 60.0, 0, 1)
        top_fade = np.clip((330 - X) / 70.0, 0, 1) if side == 'l' else np.clip((X - 1560) / 70.0, 0, 1)
        rim = rim * np.maximum(along, top_fade * np.clip((Y - 20) / 20.0, 0, 1)) * (d > -0.5)
        if side == 'r':
            # the right panel's slanted end: past it the floor, no rim, and black beyond as the panel itself is
            edge_x = RIGHT[2] + (RIGHT[3] - RIGHT[2]) * (Y - RIGHT[0]) / float(RIGHT[1] - RIGHT[0])
            rim = rim * np.clip(edge_x - 1.5 - X, 0, 1)
        a = np.maximum(black, rim)
        rgb = np.zeros(Y.shape + (3,))
        rgb += (rim / np.maximum(a, 1e-4))[..., None] * (np.array(RIM) / 255.0) * (1 - black)[..., None]
        rgba = np.concatenate([np.clip(rgb, 0, 1), np.clip(a, 0, 1)[..., None]], axis=2)
        im = Image.fromarray((rgba * 255 + 0.5).astype(np.uint8), 'RGBA').resize((w, h), Image.LANCZOS)
        b = io.BytesIO()
        im.save(b, 'PNG', optimize=True)
        name = 'vt_corner_' + side
        with open(root + '/apps/cluster_themes/hud/art/' + name + '.json', 'w') as f:
            json.dump({'w': w, 'h': h, 'png': base64.b64encode(b.getvalue()).decode('ascii')}, f)
        out[name] = im
    return out


def foot_fade(root):
    """hud/art vt_foot_fade: black fading in over FOOT_FADE's width, over the right end of the full-size dial's foot while
    Map + Music's map moves it right (Dec 4 2026), so the dial runs out into the strip before BMW's gear gap."""
    import base64, io
    import numpy as np
    from PIL import Image
    x0, y0, w, h = FOOT_FADE
    t = np.clip((np.arange(w) + 0.5) / float(w), 0, 1)
    a = t * t * t * (t * (6 * t - 15) + 10)
    rgba = np.zeros((h, w, 4), np.uint8)
    rgba[..., 3] = (np.broadcast_to(a[None, :], (h, w)) * 255 + 0.5).astype(np.uint8)
    b = io.BytesIO()
    Image.fromarray(rgba, 'RGBA').save(b, 'PNG', optimize=True)
    with open(root + '/apps/cluster_themes/hud/art/vt_foot_fade.json', 'w') as f:
        json.dump({'w': w, 'h': h, 'png': base64.b64encode(b.getvalue()).decode('ascii')}, f)


def edge_r(root):
    """hud/art vt_edge_r: the right panel's end without its light lines (Dec 4 2026): the glass and the red foot line
    fade to black over EDGE_FADE px before the slanted end, and black past it, so nothing bright runs down the edge
    (0.28.0's 'clean right edge', in a picture instead of the shader)."""
    import base64, io
    import numpy as np
    from PIL import Image
    SS = 3
    x0, y0, w, h = FADE_BOX
    xs = np.arange(w * SS, dtype=np.float64) / SS + x0 + 0.5 / SS
    ys = np.arange(h * SS, dtype=np.float64) / SS + y0 + 0.5 / SS
    Y, X = np.meshgrid(ys, xs, indexing='ij')
    edge_x = RIGHT[2] + (RIGHT[3] - RIGHT[2]) * (Y - RIGHT[0]) / float(RIGHT[1] - RIGHT[0])
    t = np.clip((X - (edge_x - EDGE_FADE)) / EDGE_FADE, 0, 1)
    a = (t * t * t * (t * (6 * t - 15) + 10)) ** 1.4     # smootherstep, eased in further: a long soft start
    # in from the top (under the corner picture's own fade) and out under the panel's foot
    a = a * np.clip((Y - y0) / 40.0, 0, 1)
    a = np.where(Y > RIGHT[1] + 4, a * np.clip((RIGHT[1] + 14 - Y) / 10.0, 0, 1), a)
    rgba = np.zeros(Y.shape + (4,))
    rgba[..., 3] = a
    im = Image.fromarray((rgba * 255 + 0.5).astype(np.uint8), 'RGBA').resize((w, h), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, 'PNG', optimize=True)
    with open(root + '/apps/cluster_themes/hud/art/vt_edge_r.json', 'w') as f:
        json.dump({'w': w, 'h': h, 'png': base64.b64encode(b.getvalue()).decode('ascii')}, f)
    return im


def build(fonts):
    cell = lambda f: fonts[f]['cellHeight']
    base = lambda f: fonts[f]['baseline']
    widgets = []
    band = R + 36
    tx = CX + math.sqrt((band + 6) ** 2 - (RIGHT[0] + 18 - CY) ** 2) + 10
    MX, MW = CX + R + 70, 480                           # now playing: its left end (clear of the dial at mid height), its width

    def text(id_, x, baseline, w, t, font, color='fg', align='left', **kw):
        """A text box w wide whose glyphs sit on baseline; x is its left (align left), right (right) or middle (center)."""
        x0 = x if align == 'left' else x - w if align == 'right' else x - w / 2.0
        d = {'id': id_, 'type': 'text', 'z': 5, 'x': int(round(x0)), 'y': int(round(baseline - base(font))), 'w': int(w),
             'h': cell(font), 'text': t, 'font': font, 'color': color, 'align': align}
        d.update({k: v for k, v in kw.items() if v is not None})
        widgets.append(d)

    # now playing's progress track (the shader's): x, y (its middle), width
    # (jsalicru, Nov 28 2026) the album art left, the song and artist beside it, the progress under both
    # (Nov 28, 2nd go) bigger, the heading and the artist beside it, the song on a line of its own under it; everything
    # ends by x 1820, clear of BMW's warning lights down the right edge (PARK sat on a long title)
    COV, COV_Y = 256, 144                                 # the cover's side and top
    TX = MX + COV + 26                                   # the column beside the cover
    NP_END = 1820
    MEDIA = [MX, COV_Y + COV + 150, NP_END - MX]
    # bars' boxes: right ends on a curve round the dial, so the stack leans with it
    bars, rows_y = [], [ROW_Y + i * ROW_DY for i in range(4)]
    # (jsalicru, Nov 28 2026) their right ends follow the curve of the panel's right edge round the dial: LCURVE_GAP px
    # left of a circle LCURVE_R round its centre at the track's height; the left ends stay put
    lend = lambda y: min(BAR_R, int(round(CX - math.sqrt(max(LCURVE_R ** 2 - (y + 15 - CY) ** 2, 0)) - LCURVE_GAP)))
    for (icon, tok, unit, ufont, sig, mn, mx), by in zip(ROWS, rows_y):
        b = {'x': BAR_R - BAR_W, 'y': by, 'w': lend(by) - (BAR_R - BAR_W), 'signal': sig, 'min': mn, 'max': mx}
        if sig in ZONES:
            b['zones'] = ZONES[sig]
        if sig == 'boost':
            b.update({'alt': 'intake', 'altMin': 0, 'altMax': 100, 'altWhen': 'showBoost', 'altZones': ZONES['intake']})
        bars.append(b)
    F = [BAR_R - BAR_W, ROW_Y + 4 * ROW_DY, lend(ROW_Y + 4 * ROW_DY) - (BAR_R - BAR_W)]                             # (Nov 28) a bar as the others, its reading over its right end
    widgets.append({'id': 'dash', 'type': 'rdash', 'class': 'content', 'z': 1, 'x': 0, 'y': 0, 'w': W, 'h': H,
                    'tach': [CX, CY, R, START, SWEEP, THOUSANDS], 'red': RED, 'left': [round(v, 1) for v in LEFT],
                    'right': [round(v, 1) for v in RIGHT], 'bars': bars, 'fuel': F, 'fuelLow': FUEL_LOW, 'car': CAR, 'tyresIf': 'vetroRight=tires',
                    'tbox': [68, 37, 69, 1], 'hole': MAP, 'holeWhen': 'mapUp', 'holeInset': 0, 'holeAim': [MAP_AIM, 0.5],
                    'media': MEDIA, 'mediaIf': 'vetroRight=music',
                    'coldLimit': [48.89, 71.11, 4000], 'yellowLines': 2, 'waveBelow': 1200, 'revCurves': REV_CURVES, 'revTails': REV_TAILS})
    d0 = widgets[-1]
    d0['toggle'] = 'vetroMap=right'
    dml = dict(d0, id='dash_ml', toggle='vetroMap=left&!mapL', hole=MAP_L, holeAim=MAP_L_AIM, mapNoBars=True,
               mapLeft=LEFT_ML, mapRight=RIGHT_ML, mapMedia=[MX, ML_COV_Y + COV_ML + 150, NP_END - MX])
    widgets.append(dml)
    # (Dec 4 2026) the same while the map shows, the dial smaller and right (MLX, MLY, MLR), now playing in its column
    mm_media = [MLM_X, MM_COV_Y + COV_MM + 150, NP_END - MLM_X]
    widgets.append(dict(dml, id='dash_mlm', toggle='vetroMap=left&mapLs', tach=[MLX, MLY, MLR, START, SWEEP, THOUSANDS], mapMedia=mm_media))
    widgets.append(dict(dml, id='dash_mlb', toggle='vetroMap=left&mapL&!mapLs', tach=[BLX, CY, R, START, SWEEP, THOUSANDS], mapMedia=mm_media))

    # --- the dial's foot in BMW's strip (y 660 on): the same dash shader on a small layer left of the gear gap, plain
    #     black round the dial as the strip covers (jsalicru, Nov 28 2026: the tach bigger and lower)
    lx = 740                                            # (the foot is x 771 to 1149 at y 660; BMW's belt light x 587 to 626 left clear)
    widgets.append({'id': 'dash_low', 'type': 'rdash', 'class': 'content', 'z': 1, 'x': lx, 'y': H, 'w': STRIP_R - lx, 'h': 720 - H,
                    'plain': True, 'tach': d0['tach'], 'red': RED, 'left': d0['left'], 'right': d0['right'], 'bars': d0['bars'],
                    'fuel': d0['fuel'], 'car': CAR, 'tyresIf': 'vetroRight=tires', 'tbox': d0['tbox'],
                    'coldLimit': d0['coldLimit'], 'yellowLines': 2, 'waveBelow': 1200, 'revCurves': REV_CURVES, 'revTails': REV_TAILS})

    # --- the needle and its cap on a layer of their own, over the numbers (z 6)
    widgets.append({'id': 'needle', 'type': 'rneedle', 'class': 'content', 'z': 6, 'x': NX, 'y': CY - R, 'w': STRIP_R - NX, 'h': 720 - (CY - R),
                    'tach': [CX, CY, R, START, SWEEP, THOUSANDS], 'conn': 1, 'toggle': 'vetroRev=needle|sweep',
                    'revCurves': REV_CURVES, 'revTails': REV_TAILS})
    # --- the rev counter's numbers: a soft shadow under each, the number per face (silver; the redline one red)
    nr = R - 77                                         # (the ladder 19 px wide)
    #     per rev scale ("revScale"), at their angle on it; the race scales leave out the 0 (no room for both; jsalicru: keep the 1)
    for scale, curve in [('even', 1)] + sorted(REV_CURVES.items()):
        sid = '' if scale == 'even' else '_' + scale
        for k in range(THOUSANDS + 1):
            if k == 0 and scale != 'even':
                continue
            a = math.radians(START + SWEEP * rev_pos(k / float(THOUSANDS), curve, REV_TAILS.get(scale)))
            x, y = CX + nr * math.sin(a), CY - nr * math.cos(a)
            top = y - cell('vt_num') / 2.0 + 2
            widgets.append({'id': 'n%d_sh%s' % (k, sid), 'type': 'text', 'z': 4, 'x': int(round(x - 50 + 1)), 'y': int(round(top + 4)),
                            'w': 100, 'h': cell('vt_num'), 'text': str(k), 'font': 'vt_num', 'color': 'shade', 'align': 'center',
                            'glow': True, 'rate': 60000, 'toggle': 'revScale=' + scale})
            for face, (lo, hi) in FACES.items():
                c1, c2 = hi if k * 1000 >= RED else lo
                widgets.append({'id': 'n%d_%s%s' % (k, face, sid), 'type': 'text', 'z': 5, 'x': int(round(x - 50)), 'y': int(round(top)),
                                'w': 100, 'h': cell('vt_num'), 'text': str(k), 'font': 'vt_num', 'color': c1, 'color2': c2,
                                'align': 'center', 'toggle': 'vetroDial=' + face + '&revScale=' + scale, 'rate': 60000})
    # --- the speed (right-aligned, its unit after it) and the gear (AUTO / MANUAL under it), in their glass boxes
    text('speed', CX + 0.66 * R, CY - 0.08 * R + 0.36 * cell('vt_speed'), 220, '{{speed}}', 'vt_speed', 'fg', 'right', rate=FAST, own=True)
    text('speed_u', CX + 0.687 * R, CY - 0.033 * R + 7, 80, '{{u:speedLc}}', 'vt_unit', 'dim', 'left')
    # (jsalicru, Nov 29 2026) in Map + Music with the map up the gear and AUTO / MANUAL sit GEAR_ML px further left, which
    # opens the box's right half for the oil and fuel readings
    GEAR_ML = 46
    for sfx, dx, tgl in (('', 0, '!mapL'), ('_m', -GEAR_ML, 'mapL')):
        text('gear' + sfx, CX + 0.30 * R + dx, CY + 0.327 * R + 0.36 * cell('vt_gear'), 120, '{{gearnum}}', 'vt_gear', 'fg', 'center', rate=FAST, own=True, toggle=tgl)
        text('prog' + sfx, CX + 0.30 * R - 32 + dx, CY + 0.513 * R, 140, '{{progWord}}', 'vt_word', 'dim', 'left', toggle=tgl)

    # --- the bars: the reading over the right end (the number, the unit small after it), the icon before the track; in
    #     the left panel, or the first two under the car while the map shows
    J = lambda *ts: '&'.join(t for t in ts if t) or None
    places = [(b['x'], b['y'], b['w'], i, '!mapL', '') for i, b in enumerate(bars)]  # on the left; gone under Map + Music's map
    for x0, by, bw, i, mt, sfx in places:
        icon, tok, unit, ufont, sig, mn, mx = ROWS[i]
        rx = x0 + bw
        if sig == 'boost':
            for tg, t2, ic in (('showBoost', tok, 'gauge'), ('!showBoost', '{{intake}}', 'therm')):
                k = '' if tg == 'showBoost' else 'i'
                text('b%d_v%s%s' % (i, k, sfx), rx - 44, by - 8, 160, t2, 'vt_val', 'fg', 'right', toggle=J(tg, mt),
                     rate=FAST if tg == 'showBoost' else None, own=True,
                     lowWhen=None if tg == 'showBoost' else [dict(z, signal='intake') for z in ZONES['intake']])
                text('b%d_u%s%s' % (i, k, sfx), rx - 38, by - 8, 44, unit if tg == 'showBoost' else '{{u:temp}}',
                     ufont if tg == 'showBoost' else 'vt_deg', 'dim', 'left', toggle=J(tg, mt))
                widgets.append({'id': 'b%d_icon%s%s' % (i, k, sfx), 'type': 'icon', 'icon': ic, 'z': 5,
                                'x': int(x0 - 45), 'y': int(by - 5), 'w': 35, 'h': 35, 'color': 'fg', 'toggle': J(tg, mt)})
            continue
        text('b%d_v%s' % (i, sfx), rx - 44, by - 8, 160, tok, 'vt_val', 'fg', 'right', own=True, toggle=mt,
             lowWhen=[dict(z, signal=sig) for z in ZONES[sig]] if sig in ZONES else None)
        text('b%d_u%s' % (i, sfx), rx - 38, by - 8, 44, unit, ufont, 'dim', 'left', toggle=mt)
        widgets.append({'id': 'b%d_icon%s' % (i, sfx), 'type': 'icon', 'icon': icon, 'z': 5, 'x': int(x0 - 45), 'y': int(by - 5),
                        'w': 35, 'h': 35, 'color': 'fg', 'toggle': mt})
        if sig == 'oilP':
            text('b%d_p%s' % (i, sfx), x0 - 14, by + 5, 14, 'P', 'vt_p', 'fg', 'center', toggle=mt)
    # --- the peak boost (setting "vetroPeak"): PEAK and its reading in amber over the boost bar's left end (the marker on
    #     the bar is the shader's); in the left panel, or under the car while the map shows
    for x0, by, mt, sfx in ((bars[0]['x'], bars[0]['y'], '!mapL', ''),):
        tg = J('vetroPeak&showBoost', mt)
        text('pk_l' + sfx, x0, by - 9, 44, '{{pullPeakLabel}}', 'vt_tiny', 'accent', 'left', toggle=tg)
        text('pk_v' + sfx, x0 + 48, by - 9, 80, '{{pullPeak}}', 'vt_pk', 'accent', 'left', toggle=tg)
    # --- the fuel with the gauges (left; right under them while the map shows): the pump icon before the cells, the
    #     range after them, white, amber under 50 miles as the cells (jsalicru)
    low = {'signal': 'range', 'below': FUEL_LOW, 'color': 'accent'}
    for (fx, fy, fw), mt, sfx in ((F, '!mapL', ''),):
        widgets.append({'id': 'fuel_icon' + sfx, 'type': 'icon', 'icon': 'fuel', 'z': 5, 'x': fx - 44, 'y': fy - 4, 'w': 32, 'h': 32,
                        'color': 'fg', 'toggle': mt})
        # the range over the bar's right end, as the gauges' readings (jsalicru, Nov 28 2026)
        text('range' + sfx, fx + fw - 44, fy - 8, 160, '{{range}}', 'vt_mid', 'fg', 'right', toggle=mt, lowWhen=low)
        text('range_u' + sfx, fx + fw - 38, fy - 8, 50, '{{u:distLc}}', 'vt_small', 'dim', 'left', toggle=mt, lowWhen=low)

    # --- the right panel: the drive mode by its stroke, the heading, the car, the tyres' readings in their boxes
    text('mode', tx + 30, RIGHT[0] + 24, 400, '{{mode}}', 'vt_mode', 'accent', 'left', toggle='!mapL')
    text('mode_mm', MLM_X, RIGHT_ML[0] + 24, 400, '{{mode}}', 'vt_mode', 'accent', 'left', toggle='mapL')
    # the heading: the tyres or now playing (none over the gauges while the map shows)
    hx = MX
    text('tyre_head', hx, RIGHT[0] + 86, 200, 'Tires', 'vt_head', 'head', 'left', toggle='vetroRight=tires&!mapR')
    text('music_head', MX + COV + 26, COV_Y + 40, 260, 'Now Playing', 'vt_head', 'head', 'left', toggle='vetroRight=music&!mapR&!mapL')
    text('music_head_mm', MLM_X, MM_COV_Y - 14, 260, 'Now Playing', 'vt_head', 'head', 'left', toggle='vetroRight=music&!mapR&mapL')
    # the car and the tyres' readings (setting "vetroRight" tires, the map down)
    cx_, cy_, dx_, dy_ = CAR
    cw, bh, pf, py, ty = 150, 37, 'vt_tp', 40, 64
    tg = 'vetroRight=tires&!mapR'
    widgets.append({'id': 'tyre_car', 'type': 'icon', 'icon': 'carXray', 'z': 5, 'x': cx_ - cw // 2, 'y': cy_ - cw,
                    'w': cw, 'h': 2 * cw, 'toggle': tg})
    for pos, sx, sy in (('FL', -1, -1), ('FR', 1, -1), ('RL', -1, 1), ('RR', 1, 1)):
        bx, y0 = cx_ + sx * dx_, cy_ + sy * dy_ - bh
        text('tp_' + pos, bx + 12, y0 + py, 100, '{{tyreP:%s}}' % pos, pf, 'fg', 'right', toggle=tg)
        text('tpu_' + pos, bx + 17, y0 + py, 40, '{{u:pressure}}', 'vt_small', 'dim', 'left', toggle=tg)
        text('tt_' + pos, bx, y0 + ty, 110, '{{tyreT:%s}}{{u:temp}}' % pos, 'vt_tt', 'cool', 'center', toggle=tg)
    # now playing (setting "vetroRight" music, the map down): the song, the artist under it, the progress track (the
    # shader's) with the time gone and the time left under its ends; a quiet line while nothing plays
    # (Nov 30) a smaller set while Map + Music's map shows (the right panel then as tall as the map window)
    for sfx, mx_, cov, cy, mtg in (('', MX, COV, COV_Y, '&!mapL'), ('_mm', MLM_X, COV_MM, MM_COV_Y, '&mapL')):
        tg = 'vetroRight=music&!mapR' + mtg
        my = cy + cov + 150                              # the progress track's middle ("media" / "mapMedia")
        widgets.append({'id': 'np_cover' + sfx, 'type': 'cover', 'class': 'content', 'z': 5, 'x': mx_, 'y': cy, 'w': cov, 'h': cov,
                        'radius': 12, 'own': True, 'toggle': tg})
        # under the cover, full width: the artist, then the song under it (jsalicru, Nov 28 2026)
        text('np_artist' + sfx, mx_, cy + cov + 50, NP_END - mx_, '{{mediaArtist}}', 'vt_artist', 'dim', 'left', toggle=tg, showWhen='media', ellipsis=True)
        text('np_title' + sfx, mx_, cy + cov + 98, NP_END - mx_, '{{mediaTitle}}', 'v_title', 'fg', 'left', toggle=tg, showWhen='media', ellipsis=True)
        text('np_at' + sfx, mx_, my + 42, 120, '{{mediaElapsed}}', 'vt_time', 'dim', 'left', toggle=tg, showWhen='media')
        text('np_left' + sfx, NP_END, my + 42, 120, '{{mediaLeft}}', 'vt_time', 'dim', 'right', toggle=tg, showWhen='media')
        text('np_none' + sfx, mx_, cy + cov + 50, NP_END - mx_, 'Nothing playing', 'vt_head', 'dim', 'left', toggle=tg, showWhen='!media')

    # --- Map + Music, while the map shows: oil and fuel on the tach's right edge, boost on the inner ring (ring_gauge.js)
    tg = 'vetroMap=left&mapL'
    # (each arc its own small layer: the cluster's pixel memory is nearly full with this theme)
    widgets.append({'id': 'ml_oilr', 'type': 'rings', 'class': 'content', 'z': 5, 'x': 1212, 'y': 158, 'w': 100, 'h': 340,
                    'own': True, 'toggle': tg, 'conn': 3, 'center': [CX, CY], 'arcs': [
                        {'signal': 'oil', 'min': 50, 'max': 150, 'r': EDGE_R, 'width': EDGE_W, 'a0': -36, 'a1': 20, 'from': 'a1',
                         'color': [255, 150, 60], 'ticks': 4, 'mark': [-36, -32], 'zones': ZONES['oil']}]})
    # the fuel and the boost each in two boxes that don't overlap (the same arc in both, each painting its own part):
    # far less empty layer than one box round the whole arc (pixel memory; jsalicru: save the memory)
    FUEL_ARC = {'signal': 'fuel', 'min': 0, 'max': 1, 'r': EDGE_R, 'width': EDGE_W, 'a0': 30, 'a1': 84, 'from': 'a1',
                'color': [150, 190, 255], 'ticks': 4, 'mark': [80, 84], 'lowRange': FUEL_LOW}
    BOOST_ARC = {'signal': 'boost', 'min': 0, 'max': 2.068, 'r': RING_R, 'width': RING_W, 'a0': BOOST_A[0], 'a1': BOOST_A[1],
                 'from': 'a0', 'color': [255, 180, 40], 'ticks': 6, 'peak': True}
    for id_, box, arc, t in (('ml_fuelr', (985, 614, 153, 97), FUEL_ARC, tg), ('ml_fuelr2', (1138, 512, 124, 146), FUEL_ARC, tg),
                             ('ml_boostr', (778, 188, 182, 365), BOOST_ARC, tg + '&showBoost'),
                             ('ml_boostr2', (960, 188, 134, 82), BOOST_ARC, tg + '&showBoost')):
        widgets.append({'id': id_, 'type': 'rings', 'class': 'content', 'z': 5, 'x': box[0], 'y': box[1], 'w': box[2], 'h': box[3],
                        'own': True, 'toggle': t, 'conn': 3, 'center': [CX, CY], 'arcs': [arc]})
    # (jsalicru, Nov 28 2026) the oil temperature's reading on one small line in the gear box's top right corner
    # (jsalicru, Nov 29 2026) right of the gear: OIL over its temperature, a fine line, the fuel's range over FUEL
    ONX, OLX = 1188, 1110                                  # the numbers' right edge, the labels' left edge
    text('ml_oil_l', OLX, 452, 60, 'OIL', 'vt_lbl', 'accent', 'left', toggle=tg)
    text('ml_oil', ONX, 483, 100, '{{oil}}', 'vt_mid', 'fg', 'right', toggle=tg, own=True,
         lowWhen=[dict(z, signal='oil') for z in ZONES['oil']])
    text('ml_oil_u', ONX + 4, 483, 40, '{{u:temp}}', 'vt_deg', 'dim', 'left', toggle=tg)
    widgets.append({'id': 'ml_rule', 'type': 'rule', 'class': 'content', 'z': 5, 'x': OLX - 6, 'y': 494, 'w': 132, 'h': 3,
                    'own': True, 'toggle': tg, 'conn': 3, 'color': [170, 190, 215], 'alpha': 0.5})
    lowF = {'signal': 'range', 'below': FUEL_LOW, 'color': 'accent'}
    text('ml_fuel', ONX, 528, 100, '{{range}}', 'vt_mid', 'fg', 'right', toggle=tg, lowWhen=lowF)
    text('ml_fuel_u', ONX + 4, 528, 40, '{{u:distLc}}', 'vt_small', 'dim', 'left', toggle=tg, lowWhen=lowF)
    text('ml_fuel_l', OLX, 547, 60, 'FUEL', 'vt_lbl', 'cool', 'left', toggle=tg)
    text('ml_boost_l', 858, 414, 80, 'BOOST', 'vt_lbl', 'accent', 'left', toggle=tg + '&showBoost')
    text('ml_boost_v', 912, 444, 90, '{{boost}}', 'vt_val', 'fg', 'right', toggle=tg + '&showBoost', rate=FAST, own=True)
    text('ml_boost_u', 916, 444, 44, '{{u:boostLc}}', 'vt_small', 'dim', 'left', toggle=tg + '&showBoost')
    # the ring's scale: 0 to 30 psi, a number every 10 (psi only)
    for k, v in ((0, 0), (2, 10), (4, 20), (6, 30)):
        a = math.radians(BOOST_A[0] + (BOOST_A[1] - BOOST_A[0]) * k / 6.0)
        x, y = CX + (RING_R - 32) * math.cos(a), CY + (RING_R - 32) * math.sin(a)
        text('ml_bs%d' % v, x, y + 5, 40, str(v), 'vt_lbl', 'dim', 'center', toggle=tg + '&showBoost&uPress=us')

    # Map + Music's readings on the rings' connection: the dial's own (1st) is full with the speed, gear and needle
    for w in widgets:
        if w['id'].startswith('ml_'):
            w['conn'] = 3
            if w['id'] == 'ml_oil':
                w.pop('own', None)

    # --- the strip: covered, nothing in it; BMW's gear and programme area (x 1214 to 1525 on the G80) left clear, as this
    #     repo's other themes (jsbaughman's 1380 / 1460 gave the M3 black boxes) ------------------------------------------------
    widgets += [
        {'id': 'strip_cover_l', 'type': 'fill', 'class': 'content', 'z': 0, 'x': 0, 'y': 660, 'w': 1214, 'h': 60,
         'color': 'bg', 'stripRow': 'l'},
        {'id': 'strip_cover_r', 'type': 'fill', 'class': 'content', 'z': 0, 'x': 1525, 'y': 660, 'w': 395, 'h': 60,
         'color': 'bg', 'stripRow': 'r'},
    ]
    # the outer top corners (Dec 4 2026, from the G80 grid photo; the bars start lower, rows 160 + 104, so the boost row clears it): the panels end on the bezel's own curve, with a fine
    # rim along it, so nothing sits half under the hood; a picture over everything, the map included (corners())
    for side, box in (('l', CORNER_L), ('r', CORNER_R)):
        widgets.append({'id': 'corner_' + side, 'type': 'art', 'art': 'vt_corner_' + side, 'class': 'content', 'z': 8,
                        'x': box[0], 'y': box[1], 'w': box[2], 'h': box[3], 'own': True, 'conn': 2 if side == 'l' else 1})
    widgets.append({'id': 'edge_r', 'type': 'art', 'art': 'vt_edge_r', 'class': 'content', 'z': 8, 'x': FADE_BOX[0],
                    'y': FADE_BOX[1], 'w': FADE_BOX[2], 'h': FADE_BOX[3], 'own': True, 'conn': 1})
    # connections (8 layers each): the right panel on 1, the left side on 2, the dial and the strip on 0
    for w in widgets:
        if w['id'] in ('dash', 'dash_ml', 'dash_low', 'needle') or w['id'].startswith('strip') or 'conn' in w:
            continue
        if w['x'] >= 1250:
            w['conn'] = 1
        elif w['x'] + w['w'] <= 800:
            w['conn'] = 2
    # slow texts checked less often (as Circuit)
    for w in widgets:
        if w['type'] == 'text' and 'rate' not in w and not w.get('own'):
            toks = [t.split('}}')[0] for t in w['text'].split('{{')[1:]]
            if w.get('lowWhen') or any(t in ('oil', 'intake', 'oilP', 'mode', 'coolant', 'progWord', 'pullPeak', 'pullPeakLabel') for t in toks):
                continue
            w['rate'] = 2000 if all(t.startswith('u:') for t in toks) else 1000
    # --- Map + Music with the map up (Dec 4 2026): the dial's own widgets moved and scaled round the smaller dial at MLX,
    #     MLY, MLR, with "Tach with the map" on small (mapLs). Text keeps its size (the same fonts), its anchor moves; layer
    #     pieces (the needle, the arcs, the rule) scale with it. Each a copy (_mm, mapLs), the original otherwise. The foot
    #     in the strip is not needed then.
    def place(w, scale_box, MLX=MLX, MLY=MLY, MLR=MLR, MS=MS):
        a = dict(w)
        # text: its anchor moves (the left end of left-aligned text, the right end of right-aligned), so a number and
        # its unit keep their gap; anything else: its box's centre
        f = {'left': 0.0, 'right': 1.0}.get(w.get('align'), 0.5) if w['type'] == 'text' else 0.5
        cx_, cy_ = w['x'] + w['w'] * f, w['y'] + w['h'] / 2.0
        nw, nh = (w['w'] * MS, w['h'] * MS) if scale_box else (w['w'], w['h'])
        a['x'] = int(round(MLX + (cx_ - CX) * MS - nw * f))
        a['y'] = int(round(MLY + (cy_ - CY) * MS - nh / 2.0))
        if scale_box:
            a['w'], a['h'] = int(round(nw)), int(round(nh))
        if 'tach' in a:
            a['tach'] = [MLX, MLY, MLR] + list(a['tach'][3:])
        if 'center' in a:
            a['center'] = [MLX, MLY]
            a['arcs'] = [dict(c, r=round(c['r'] * MS, 1)) for c in a['arcs']]
        return a
    both_ = lambda t, extra: extra if not t else t + '&' + extra
    out = []
    for w in widgets:
        i = w['id']
        dial = i in ('speed', 'speed_u', 'needle') or (i[0] == 'n' and i[1:2].isdigit())
        mine = i.startswith('ml_') or i in ('gear_m', 'prog_m')
        if i == 'dash_low':
            # the foot: as it is without the map, moved with the full-size dial (to x 1210, its end faded), none when small
            b = place(w, False, BLX, CY, R, 1.0)
            b['id'], b['x'], b['w'] = 'dash_low_b', BLX - (CX - w['x']), 1210 - (BLX - (CX - w['x']))
            b['toggle'] = both_(w.get('toggle'), 'mapL&!mapLs')
            w['toggle'] = both_(w.get('toggle'), '!mapL')
            out += [w, b, {'id': 'foot_fade', 'type': 'art', 'art': 'vt_foot_fade', 'class': 'content', 'z': 2, 'x': FOOT_FADE[0],
                           'y': FOOT_FADE[1], 'w': FOOT_FADE[2], 'h': FOOT_FADE[3], 'own': True, 'toggle': 'mapL&!mapLs'}]
            continue
        if dial or mine:
            c = place(w, w['type'] != 'text')
            c['id'] = i + '_mm'
            c['toggle'] = both_(w.get('toggle'), 'mapLs')
            b = place(w, False, BLX, CY, R, 1.0)
            if dial:
                b['id'] = i + '_mb'
                b['toggle'] = both_(w.get('toggle'), 'mapL&!mapLs')
                w['toggle'] = both_(w.get('toggle'), '!mapL')
                out += [w, b, c]
            else:
                b['toggle'] = both_(w.get('toggle'), '!mapLs')
                out += [b, c]
        else:
            out.append(w)
    widgets = out
    return {
        'schemaVersion': 2,
        'name': 'Vetro',
        'theme': 'vetro',
        '_about': 'An Italian GT style cluster, generated by tools/gen_vetro.py (edit that and regenerate): one rdash layer '
                  'draws a perforated floor, the rev counter under glass (its face black, red or yellow: "vetroDial"), a '
                  'blue panel with four bars and the fuel on the left and a glass tyre panel on the right; the numbers, '
                  'speed, gear and readings are text over it. Nothing in the strip.',
        'widgets': widgets,
    }


if __name__ == '__main__':
    root = sys.argv[1] if len(sys.argv) > 1 else '.'
    fdir = root + '/apps/cluster_themes/hud/fonts/'
    fonts = {}
    for f in ('vt_num', 'vt_speed', 'vt_gear', 'vt_word', 'vt_unit', 'vt_small', 'vt_val', 'vt_tp', 'vt_range', 'vt_mode',
              'vt_deg', 'vt_tt', 'vt_head', 'vt_p', 'vt_tiny', 'vt_lbl', 'vt_mid', 'vt_pk', 'vt_time', 'v_title', 'vt_artist'):
        j = json.load(open(fdir + f + '.json'))
        fonts[f] = {'cellHeight': j['cellHeight'], 'baseline': j['baseline']}
    made = corners(root)
    edge_r(root)
    foot_fade(root)
    import os
    if os.environ.get('VT_PNG'):
        for k, im in made.items():
            im.save(os.path.join(os.environ['VT_PNG'], k + '.png'))
    path = root + '/apps/cluster_themes/hud/layouts/vetro.json'
    with open(path, 'w') as f:
        json.dump(build(fonts), f, indent=2)
    print('wrote ' + path)
