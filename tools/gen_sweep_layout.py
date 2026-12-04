#!/usr/bin/env python3
"""Writes apps/cluster_themes/hud/layouts/sweep.json. Run it after changing anything below, then check the theme
on the bench. Fitted to a 2022 M3 from car photos (Nov 2026): BMW draws two black boxes over this theme, at about
x 811-1053, y 297-390 and x 1232-1320, y 330-400. The map window follows the black six-sided area in the middle of
BMW's own M layout, inset a little so its grey side panels and red marks stay covered."""
import json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from warn_colors import for_text as warn_for, RANGE_LOW  # noqa: E402  (one set of warning colours, Dec 4 2026)

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, '..', 'apps', 'cluster_themes', 'hud')
# BMW's turn signal arrows, measured from a 2022 M3 photo (Nov 15 2026, about +-10 px): [x0, y0, x1, y1] each. The rev sweep
# starts below them, and with the map window on it ends above the window, so it is thinner there.
ARROWS = [[730, 17, 793, 72], [1085, 17, 1148, 72]]
ARC = [82, 960, 2985, 52]      # y of the top at the middle, centre x, curve radius, band height: under the arrows, over the map window
SPAN = [125, 1795]             # x at 0 rpm, x at 8000
# (jsalicru, Dec 4 2026: "it looks weird once you get into 3 digit speeds... the map can be bigger") the window widest at
# y 360, out to x 353 / 1573: BMW's speed (right-aligned at about x 630, never more than 1xx) now sits wholly inside it,
# not half in the dimmed tab, and the map shows wider; the slanted sides still clear the rev numbers and the corner bars
# (Dec 4 2026, 3rd go, Jose: "no reason to sit right, just make it centered and big": x 420-1500 round x 960; BMW's
# own speed is no longer covered: fine, Jose uses CarPlay maps. Top: HEX opened under the whole band so the curve runs
# unbroken, CURVE_GAP 66, parallel to the sweep)
# (Dec 4 2026, 2nd go: "move the speed to the left, and make the map match the curve just like Horizon") the window
# keeps clear of BMW's speed (it ends at about x 630; our own speed is drawn at the left edge instead, as the gear at the
# right): from x WIN_X0 to WIN_X1 (it can't reach further left than BMW's speed, so it runs on further right, to short of
# the gear), down to WIN_YB; its top follows the rev sweep's curve just under the numbers; every edge fades out softly, as
# Horizon's map. The shader's window (HEX) is opened wider than that and a picture (sw_mapwin, MAP_WIN) blacks out the
# rest round it, so no shader change
HEX = [963, 200, 598, 618, 560, 560, 548]
# was [963, 172, 341, 580, 323, 438, 357] (with BMW's speed in a dimmed tab, TAB)
MAP_WIN = [400, 150, 1126, 472]    # x, y, w, h of the picture
WIN_X0, WIN_X1, WIN_YB, WIN_FADE = 420, 1500, 612, 26    # the map's sides and foot (px), and how far its edges fade in
CURVE_GAP, CURVE_FADE = 66, 30     # the top: CURVE_GAP px under the band's foot (clear of the rev numbers), faded over CURVE_FADE px   # top lowered from 141 (Nov 15 2026) to leave the rev numbers room under the sweep   # centre x, y top, widest, bottom; half widths at top, widest, bottom
TAB = [565, 312, 470, 385, 270, 94]   # right x, y, left x for one digit, for two, for three, height: BMW's speed, right-aligned at about x 630, stops above its line
# the race scales: the band's middle is at this rpm, and each thousand gets wider towards the top
TAIL_FROM, TAIL_SCALE = 7400, 0.375   # 7400 to 8000 rpm: one solid block, 3/8 of its width


def rev_pos(v, curve):
    """Where rpm v (0..1 of the scale) sits along the sweep (0..1), as the shader has it (u_tail, u_curve)."""
    p0, p = (TAIL_FROM / 8000) ** curve, v ** curve
    s0 = 1 - (1 - p0) * TAIL_SCALE
    return p * s0 / p0 if v <= TAIL_FROM / 8000 else s0 + (p - p0) * TAIL_SCALE


REV_CURVES = {name: math.log(0.5) / math.log(rpm / 8000) for name, rpm in (('race', 5000), ('race55', 5500))}
BAR_C = [60, 553, 320, 13]     # boost, left
BAR_B = [60, 633, 320, 13]     # fuel, left
# BMW's gear letter in its bottom strip, measured from 2022 M3 photos (Nov 2026, about +-15 px): left open, since BMW draws a
# black box of its own while a theme covers that letter (bimmer-lab/apps issue #5, found on an X3)
GEAR_GAP = [1214, 652, 311, 68]                # as the layout has it (the G80's whole gear and programme area)
BAR_A = [1540, 553, 320, 13]   # oil, right
BAR_D = [1540, 633, 320, 13]   # water, right
# with the map off the gauges take the room: a thicker sweep (shorter, so its slanted end clears BMW's PARK light) and wide bars
ARC_OFF = [82, 960, 2985, 120]
SPAN_OFF = [125, 1760]
BIG_C = [60, 488, 560, 25]
BIG_B = [60, 603, 560, 25]
BIG_A = [1300, 488, 560, 25]
BIG_D = [1300, 603, 560, 25]
# the "Bigger revs" choice of sweepCenter: a thicker sweep, with the speed and gear smaller under it
ARC_TACH = [82, 960, 2985, 175]


def f_to_c(f):
    return round((f - 32) * 5 / 9, 2)


def cell(font):
    return json.load(open(os.path.join(APP, 'fonts', font + '.json')))['cellHeight']


# Sweep's wide bold fonts (Michroma, bake_fonts.py e_*) in place of the shared Barlow ones (Nov 16 2026)
WIDE = dict(u_hero='e_hero', u_speed='e_speed', u_gear='e_gear', u_gearbig='e_gearbig', u_gearsm='e_gearsm', u_val='e_val',
            t_num='e_num', t_label='e_label', t_mini='e_mini', u_bold='e_bold')


def text(id, x, y, w, s, font, color='fg', align='left', **kw):
    """x is the left, middle or right edge by align, y the middle of the text."""
    font = WIDE.get(font, font)
    if 'lowWhen' in kw and isinstance(kw['lowWhen'], dict) and kw['lowWhen'].get('font'): kw['lowWhen'] = dict(kw['lowWhen'], font=WIDE.get(kw['lowWhen']['font'], kw['lowWhen']['font']))
    h = cell(font)
    left = x if align == 'left' else x - w // 2 if align == 'center' else x - w
    return dict(id=id, type='text', z=5, x=round(left), y=round(y - h / 2), w=w, h=h, text=s, font=font, color=color, align=align, **kw)


def bottom(x, arc=ARC):
    dx = x - arc[1]
    return arc[0] + dx * dx / (2 * arc[2]) + arc[3]


widgets = [dict(id='dash', type='sweepdash', **{'class': 'ambient'}, z=-10, x=0, y=0, w=1920, h=720, arc=ARC, span=SPAN, max=8000, tailFrom=TAIL_FROM, tailScale=TAIL_SCALE, revCurves={k: round(v, 4) for k, v in REV_CURVES.items()},
                # oil: 24 segments of 6.25F, so the 4th ends at 150 and the 4th from last starts at 250 (the zone lines)
                barA=BAR_A, signalA='oil', rangeA=[[f_to_c(80), 0], [f_to_c(160), 4 / 24], [f_to_c(260), 21 / 24], [f_to_c(280), 1]], barB=BAR_B, signalB='fuel', rangeB=[0, 1],
                zonesA=[dict(signal='oil', above=f_to_c(260), color='hot'), dict(signal='oil', above=f_to_c(235), color='warn'),
                        dict(signal='oil', below=f_to_c(160), color='cold')],
                zoneMarks=True,
                # the lower-left bar can show the intake air instead (intakeBar setting): 40 to 208 F in 24 segments of 7 F,
                # so the last 4 start at 180, red above 180 with the hot bracket, and no cold zone
                altB=dict(key='intakeBar', true=dict(signal='intake', range=[f_to_c(40), f_to_c(208)], hotMarks=True,
                                                     zones=[dict(signal='intake', above=f_to_c(180), color='hot')])),
                zonesB=[dict(signal='range', below=round(50 * 1.609344, 2), color='low')],
                barC=BAR_C, signalC='boost', rangeC=[0, 2.0684], toggleC='showBoost',
                # water: the 4th segment ends at 140, the 4th from last starts at 240
                barD=BAR_D, signalD='coolant', rangeD=[[f_to_c(80), 0], [f_to_c(160), 4 / 24], [f_to_c(240), 21 / 24], [f_to_c(260), 1]],
                zonesD=[dict(signal='coolant', above=f_to_c(240), color='hot'), dict(signal='coolant', below=f_to_c(160), color='cold')],
                coldLimit=[f_to_c(120), f_to_c(160), 4000], yellowLines=2, waveFrom=6000,
                hex=HEX, holeWhen='mapWindow', gearGap=GEAR_GAP,
                noMap=dict(arc=ARC_OFF, span=SPAN_OFF, barA=BIG_A, barB=BIG_B, barC=BIG_C, barD=BIG_D,
                           altKey='sweepCenter', alt=dict(tach=dict(arc=ARC_TACH))))]
for i in range(1, 9):   # no 0 at the start of the sweep (Nov 16 2026)
    for name, curve in [('even', 1)] + list(REV_CURVES.items()):
        x = SPAN[0] + (SPAN[1] - SPAN[0]) * rev_pos(i / 8, curve)
        widgets.append(text('n%s_%d' % (name, i), x + 24, bottom(x + 24) + 23, 50, str(i), 't_mini', 'hot' if i == 8 else 'fg', 'center',
                            toggle='revScale=' + name, toggle2='mapWindow'))
        x = SPAN_OFF[0] + (SPAN_OFF[1] - SPAN_OFF[0]) * rev_pos(i / 8, curve) + ARC_OFF[3] * 0.45
        widgets.append(text('b%s_%d' % (name, i), x, bottom(x, ARC_OFF) + 31, 60, str(i), 't_num', 'hot' if i == 8 else 'fg', 'center',
                            toggle='revScale=' + name, toggle2='!mapWindow&!sweepCenter=tach'))
        x = SPAN_OFF[0] + (SPAN_OFF[1] - SPAN_OFF[0]) * rev_pos(i / 8, curve) + ARC_TACH[3] * 0.45
        widgets.append(text('t%s_%d' % (name, i), x, bottom(x, ARC_TACH) + 31, 60, str(i), 't_num', 'hot' if i == 8 else 'fg', 'center',
                            toggle='revScale=' + name, toggle2='!mapWindow&sweepCenter=tach'))
widgets += [
    # no speed of ours with the map on: in Map view BMW's own speed shows in the map window
    # the middle with the map off, by the sweepCenter setting: big speed (speed), big gear (gear), or a bigger sweep (tach)
    text('speed_hero', 960, 505, 430, '{{speed}}', 'u_hero', align='center', toggle='!mapWindow&sweepCenter=speed', color2='chrome'),
    text('hero_unit', 960, 625, 140, '{{u:speedLc}}', 't_label', 'dim', 'center', toggle='!mapWindow&sweepCenter=speed'),
    text('gear_top', 960, 305, 240, '{{gear}}', 'u_gear', align='center', hotWhen='now', color2='chrome', toggle='!mapWindow&sweepCenter=speed'),
    text('gear_hero', 960, 505, 300, '{{gear}}', 'u_gearbig', align='center', hotWhen='now', color2='chrome', toggle='!mapWindow&sweepCenter=gear'),
    text('speed_top', 960, 305, 260, '{{speed}}', 'u_gear', align='center', color2='chrome', toggle='!mapWindow&sweepCenter=gear'),
    text('top_unit', 960, 374, 140, '{{u:speedLc}}', 't_label', 'dim', 'center', toggle='!mapWindow&sweepCenter=gear'),
    text('gear_mid', 960, 382, 160, '{{gear}}', 'u_gearsm', align='center', hotWhen='now', color2='chrome', toggle='!mapWindow&sweepCenter=tach'),
    text('speed_mid', 960, 505, 300, '{{speed}}', 'u_speed', align='center', color2='chrome', toggle='!mapWindow&sweepCenter=tach'),
    text('mid_unit', 960, 590, 140, '{{u:speedLc}}', 't_label', 'dim', 'center', toggle='!mapWindow&sweepCenter=tach'),
    # ethanol content from a flex fuel kit (OBD PID 0x52), as the blend's name (E42); after the range when that shows
    text('eth', 60, 682, 160, 'E{{ethanol}}', 't_label', toggle='showEthanol&!intakeBar'),
    text('eth_r', 300, 682, 160, 'E{{ethanol}}', 't_label', toggle='showEthanol&intakeBar'),
    # miles to empty, bold and yellow under 60 miles (the car sends km)
    text('rng', 60, 682, 200, '{{range}} {{u:distLc}}', 't_label', align='left', toggle='intakeBar',
         lowWhen=dict(signal='range', below=RANGE_LOW, color='low', font='u_bold')),
    text('ambient', 1820, 682, 100, '{{ambient}}', 't_label', align='right'),
    text('ambient_unit', 1825, 682, 40, '{{u:temp}}', 't_label', 'dim'),
    # the song (Dec 4 2026): along the strip from just past BMW's seat-belt light (x 587 .. 626) to the gear area
    text('np_line', 642, 682, 556, '{{mediaLine}}', 'e_np', 'dim', 'left', ellipsis=True),
    text('gear', 1880, 420, 270, '{{gear}}', 'u_gear', align='right', hotWhen='now', color2='chrome', toggle='mapWindow'),
    # with the map window: our speed at the left edge, as the gear at the right (BMW's own is covered now), its unit under it
    text('speed_map', 44, 420, 320, '{{speed}}', 'u_gear', align='left', color2='chrome', toggle='mapWindow'),
    text('speed_map_u', 48, 488, 120, '{{u:speedLc}}', 't_label', 'dim', 'left', toggle='mapWindow'),
    dict(id='map_win', type='art', art='sw_mapwin', **{'class': 'content'}, z=0, x=MAP_WIN[0], y=MAP_WIN[1],
         w=MAP_WIN[2], h=MAP_WIN[3], own=True, toggle='mapWindow'),
]
for id, label, val, unit, small, big, cond in (
        ('boost', 'BOOST', '{{boost}}', '{{u:boost}}', (60, 530), (60, 460), 'showBoost'),
        ('fuel', 'FUEL', '{{range}}', '{{u:distLc}}', (60, 610), (60, 575), '!intakeBar'),
        ('intake', 'INTAKE', '{{intake}}', '{{u:temp}}', (60, 610), (60, 575), 'intakeBar'),
        ('oil', 'OIL', '{{oil}}', '{{u:temp}}', (1540, 530), (1300, 460), None),
        ('water', 'WATER', '{{coolant}}', '{{u:temp}}', (1540, 610), (1300, 575), None)):
    on = lambda m: dict(toggle=cond, toggle2=m) if cond else dict(toggle=m)
    warn = dict(lowWhen=warn_for(val)) if warn_for(val) else {}
    x, y = small
    widgets += [text(id + '_label', x, y, 140, label, 't_label', 'dim', **on('mapWindow')),
                text(id + '_val', x + 272 + (8 if cond is None and x > 60 else 0), y, 100, val, 't_label', align='right', **on('mapWindow'), **warn),
                text(id + '_unit', x + 277 + (8 if cond is None and x > 60 else 0), y, 48, unit, 't_label', 'dim', **on('mapWindow'))]
    x, y = big
    widgets += [text(id + '_big_label', x, y, 220, label, 't_label', 'dim', **on('!mapWindow')),
                text(id + '_big_val', x + 500, y - 3, 150, val, 'u_val', align='right', **on('!mapWindow'), **warn),
                text(id + '_big_unit', x + 506, y, 58, unit, 't_label', 'dim', **on('!mapWindow'))]


def map_win():
    """hud/art sw_mapwin: black over the shader's window except the map's own shape (see HEX), its top on the curve."""
    import base64, io
    import numpy as np
    from PIL import Image, ImageDraw
    SS = 3
    x0, y0, w, h = MAP_WIN
    xs = np.arange(w * SS) / SS + x0 + 0.5 / SS
    ys = np.arange(h * SS) / SS + y0 + 0.5 / SS
    Y, X = np.meshgrid(ys, xs, indexing='ij')
    ss = lambda v: np.clip(v, 0, 1) ** 3 * (np.clip(v, 0, 1) * (np.clip(v, 0, 1) * 6 - 15) + 10)
    inside = ss((X - WIN_X0) / WIN_FADE) * ss((WIN_X1 - X) / WIN_FADE) * ss((WIN_YB - Y) / WIN_FADE)
    # the shader's own window (HEX), as it draws it: the picture is black only inside it (the rev numbers stay)
    cx, (ty, my, by), (tw, mw, bw) = HEX[0], HEX[1:4], HEX[4:7]
    half = np.where(Y < my, tw + (mw - tw) * (Y - ty) / float(my - ty), mw + (bw - mw) * (Y - my) / float(by - my))
    hexin = (Y >= ty - 2) & (Y <= by + 2) & (np.abs(X - cx) <= half + 2)
    t = np.clip((Y - (bottom(X) + CURVE_GAP)) / CURVE_FADE, 0, 1)
    open_ = inside * t * t * t * (t * (6 * t - 15) + 10)
    open_ = open_ * ss((half - np.abs(X - cx)) / WIN_FADE) * ss((Y - ty) / WIN_FADE)   # soft where HEX cuts the corners
    a = (1 - open_) * hexin
    rgba = np.zeros(Y.shape + (4,))
    rgba[..., 3] = a
    im = Image.fromarray((rgba * 255 + 0.5).astype(np.uint8), 'RGBA').resize((w, h), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, 'PNG', optimize=True)
    with open(os.path.join(APP, 'art', 'sw_mapwin.json'), 'w') as f:
        json.dump({'w': w, 'h': h, 'png': base64.b64encode(b.getvalue()).decode('ascii')}, f)


map_win()
layout = dict(schemaVersion=2, name='Sweep', theme='sweep',
              _about='A digital dash with a rev sweep along the hood line and a map window. Written by tools/gen_sweep_layout.py.',
              widgets=widgets)
with open(os.path.join(APP, 'layouts', 'sweep.json'), 'w', encoding='utf8') as f:
    json.dump(layout, f, indent=2, ensure_ascii=False)
    f.write('\n')
print(len(widgets), 'widgets')
