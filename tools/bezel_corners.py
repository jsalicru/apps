#!/usr/bin/env python3
"""bezel_corners.py - the outer top corners on the G80's bezel curve, as pictures (hud/art <prefix>_corner_l / _r).

Black above the curve the cluster's hood leaves visible (measured off Jose's G80 grid photo, Dec 3 2026, then CORNER_IN
px further in), with an optional fine rim just inside it that fades out where the curve meets the screen's top and its
sides, so a theme's backdrop ends on the bezel's own line instead of running half under the hood. Vetro has its own
copy of this (tools/gen_vetro.py corners(), clipped to its right panel); the other themes use this one.

    import bezel_corners
    widgets += bezel_corners.make(root, 'e4', rim=(120, 120, 126), conn=1)
"""
import base64
import io
import json

# [x, first visible y] (panel px) of the G80's hood, left and right
G80_EDGE_L = [(0, 215), (41, 187), (110, 135), (197, 80), (297, 30), (360, 7), (420, 0)]
G80_EDGE_R = [(1400, 0), (1503, 7), (1603, 30), (1703, 72), (1800, 135), (1879, 208), (1920, 254)]
CORNER_IN = 7
CORNER_L = [0, 0, 440, 300]                              # the pictures: x, y, w, h
CORNER_R = [1470, 0, 450, 300]


def _picture(box, edge, rim, side):
    import numpy as np
    from PIL import Image
    SS = 3
    x0, y0, w, h = box
    xs = np.arange(w * SS, dtype=np.float64) / SS + x0 + 0.5 / SS
    ys = np.arange(h * SS, dtype=np.float64) / SS + y0 + 0.5 / SS
    ex = np.array([p[0] for p in edge], np.float64)
    ey = np.array([p[1] for p in edge], np.float64) + CORNER_IN
    cy = np.interp(xs, ex, ey)
    k = 24 * SS                                          # a smooth curve: the polyline averaged over a short run
    cy = np.convolve(np.pad(cy, k, mode='edge'), np.ones(2 * k + 1) / (2 * k + 1), mode='same')[k:-k]
    Y, C = np.meshgrid(ys, cy, indexing='ij')
    slope = np.gradient(cy, 1.0 / SS)
    d = (Y - C) / np.sqrt(1 + slope ** 2)[None, :]       # px below the curve (+ inside the screen)
    black = np.clip(0.5 - d * SS, 0, 1)
    a = black
    rgb = np.zeros(Y.shape + (3,))
    if rim:
        X = np.broadcast_to(xs[None, :], Y.shape)
        r = np.exp(-((d - 1.2) / 0.75) ** 2)
        along = np.clip((Y - 30) / 40.0, 0, 1) * np.clip((270 - Y) / 60.0, 0, 1)
        top_fade = np.clip((330 - X) / 70.0, 0, 1) if side == 'l' else np.clip((X - 1560) / 70.0, 0, 1)
        r = r * np.maximum(along, top_fade * np.clip((Y - 20) / 20.0, 0, 1)) * (d > -0.5)
        a = np.maximum(black, r)
        rgb += (r / np.maximum(a, 1e-4))[..., None] * (np.array(rim) / 255.0) * (1 - black)[..., None]
    rgba = np.concatenate([np.clip(rgb, 0, 1), np.clip(a, 0, 1)[..., None]], axis=2)
    return Image.fromarray((rgba * 255 + 0.5).astype(np.uint8), 'RGBA').resize((w, h), Image.LANCZOS)


def make(root, prefix, rim=None, conn=None, z=8):
    """Write hud/art/<prefix>_corner_l and _r and return their two widgets (own layers, over the theme)."""
    widgets = []
    for side, box, edge in (('l', CORNER_L, G80_EDGE_L), ('r', CORNER_R, G80_EDGE_R)):
        im = _picture(box, edge, rim, side)
        b = io.BytesIO()
        im.save(b, 'PNG', optimize=True)
        name = '%s_corner_%s' % (prefix, side)
        with open(root + '/apps/cluster_themes/hud/art/' + name + '.json', 'w') as f:
            json.dump({'w': box[2], 'h': box[3], 'png': base64.b64encode(b.getvalue()).decode('ascii')}, f)
        w = {'id': 'corner_' + side, 'type': 'art', 'art': name, 'class': 'content', 'z': z,
             'x': box[0], 'y': box[1], 'w': box[2], 'h': box[3], 'own': True}
        if conn is not None:
            w['conn'] = conn
        widgets.append(w)
    return widgets
