"""calibre_render.py - a small 2.5D renderer for the Calibre dials (tools/gen_calibre.py).

Every part of a dial is a signed distance field (target px, negative inside) lifted to a height, with an edge profile
(a polished chamfer, a rounded edge, a cone). The renderer takes the height's gradient for the surface normal and lights
it as a studio would light a watch: a soft box above and in front, a dark room around it. Polished metal shows only what
it reflects (dark when it faces the camera, bright where an edge turns up to the soft box), blasted titanium is matte,
circular brushing gives the bow-tie highlight. A part higher than what is under it casts a soft shadow down onto it, so
the layers read as layers. Drawn SS x larger and box-filtered down.

numpy and Pillow only.
"""
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFont

SS = 3
DEG = math.pi / 180.0

# the studio: a soft box above the dial, tilted towards the viewer; a faint strip light low right
KEY = np.array([0.0, -0.60, 0.80])
KEY = KEY / np.linalg.norm(KEY)
RIM = np.array([0.55, 0.45, 0.70])
RIM = RIM / np.linalg.norm(RIM)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def smin(a, b, k):
    """A smooth union: the fillet a machinist leaves where two parts meet (k px)."""
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return b * (1 - h) + a * h - k * h * (1 - h)


def box_blur1(a, r, axis):
    """A box blur of radius r along one axis (sum over 2r+1, zero outside)."""
    if r < 1:
        return a
    b = np.moveaxis(a, axis, 0)
    pad = [(r + 1, r)] + [(0, 0)] * (b.ndim - 1)
    c = np.cumsum(np.pad(b, pad).astype(np.float64), axis=0)
    out = (c[2 * r + 1:] - c[:-2 * r - 1]) / (2 * r + 1)
    return np.moveaxis(out.astype(np.float32), 0, axis)


def blur(a, sigma):
    """About a gaussian of sigma (SS px): three box passes each way."""
    if sigma <= 0.3:
        return a
    r = max(1, int(round(math.sqrt(12 * sigma * sigma / 3 + 1) / 2)))
    pad = 3 * r + 2
    b = np.pad(a, pad, mode='constant')
    for _ in range(3):
        b = box_blur1(b, r, 0)
        b = box_blur1(b, r, 1)
    return b[pad:-pad, pad:-pad]


def shift(a, dx, dy):
    """a moved dx, dy SS px (whole px), zero filled."""
    dx, dy = int(round(dx)), int(round(dy))
    out = np.zeros_like(a)
    h, w = a.shape[:2]
    ys0, ys1 = max(0, -dy), min(h, h - dy)
    xs0, xs1 = max(0, -dx), min(w, w - dx)
    out[ys0 + dy:ys1 + dy, xs0 + dx:xs1 + dx] = a[ys0:ys1, xs0:xs1]
    return out


class Scene:
    """A square (or w x h) picture in target px, the origin at (cx, cy)."""

    def __init__(self, w, h=None, cx=None, cy=None, seed=7):
        h = h or w
        self.w, self.h = w, h
        self.cx = w / 2.0 if cx is None else cx
        self.cy = h / 2.0 if cy is None else cy
        xs = (np.arange(w * SS, dtype=np.float32) + 0.5) / SS - self.cx
        ys = (np.arange(h * SS, dtype=np.float32) + 0.5) / SS - self.cy
        self.x, self.y = np.meshgrid(xs, ys)
        self.rho = np.hypot(self.x, self.y)
        self.ang = np.degrees(np.arctan2(self.x, -self.y))          # clockwise from 12 o'clock, -180..180
        self.col = np.zeros((h * SS, w * SS, 3), np.float32)        # premultiplied
        self.a = np.zeros((h * SS, w * SS), np.float32)
        self.rng = np.random.RandomState(seed)

    # ------------------------------------------------------------ shapes (signed distance, target px)
    def circle(self, r, x=0.0, y=0.0):
        return np.hypot(self.x - x, self.y - y) - r

    def ring(self, r0, r1):
        return np.maximum(r0 - self.rho, self.rho - r1)

    def arc_clip(self, d, a0, a1, r=None):
        """d kept between the angles a0..a1 (deg clockwise from 12): the cut ends square, as px along the arc."""
        mid = (a0 + a1) / 2.0
        half = (a1 - a0) / 2.0
        da = np.abs(((self.ang - mid) + 180.0) % 360.0 - 180.0) - half
        rr = self.rho if r is None else r
        return np.maximum(d, da * DEG * rr)

    def segment(self, ax, ay, bx, by, w0, w1=None):
        """A tapered bar from a to b, half-widths w0 at a and w1 at b, round ends."""
        w1 = w0 if w1 is None else w1
        px, py = self.x - ax, self.y - ay
        vx, vy = bx - ax, by - ay
        L2 = vx * vx + vy * vy
        t = np.clip((px * vx + py * vy) / L2, 0, 1)
        return np.hypot(px - vx * t, py - vy * t) - (w0 + (w1 - w0) * t)

    def radial(self, ang, r0, r1, w0, w1=None):
        s, c = math.sin(ang * DEG), -math.cos(ang * DEG)
        return self.segment(s * r0, c * r0, s * r1, c * r1, w0, w1)

    def sector(self, r0, r1, a0, a1, rad=0.0):
        """An annular sector r0..r1 between the angles a0..a1 (deg clockwise from 12), its corners rounded by rad px."""
        mid = (a0 + a1) / 2.0
        rel = ((self.ang - mid) + 180.0) % 360.0 - 180.0
        half = (a1 - a0) / 2.0
        ds = [r0 - self.rho, self.rho - r1, (-half - rel) * DEG * self.rho, (rel - half) * DEG * self.rho]
        es = [d + rad for d in ds]
        pos = np.sqrt(sum(np.maximum(e, 0) ** 2 for e in es))
        neg = np.minimum(np.maximum(np.maximum(es[0], es[1]), np.maximum(es[2], es[3])), 0)
        return pos + neg - rad

    def rbox(self, cx, cy, w, h, r):
        qx = np.abs(self.x - cx) - (w / 2.0 - r)
        qy = np.abs(self.y - cy) - (h / 2.0 - r)
        return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r

    def text(self, s, font, size, x, y, anchor='mm', tracking=0.0):
        """A coverage mask of the text, its anchor at (x, y) target px (relative to the origin)."""
        f = ImageFont.truetype(font, int(round(size * SS)))
        im = Image.new('L', (self.w * SS, self.h * SS), 0)
        dr = ImageDraw.Draw(im)
        X, Y = (self.cx + x) * SS, (self.cy + y) * SS
        if not tracking:
            dr.text((X, Y), s, font=f, fill=255, anchor=anchor)
        else:
            widths = [f.getlength(ch) for ch in s]
            tot = sum(widths) + tracking * SS * (len(s) - 1)
            x0 = X - tot / 2.0 if anchor[0] == 'm' else X if anchor[0] == 'l' else X - tot
            for ch, cw in zip(s, widths):
                dr.text((x0, Y), ch, font=f, fill=255, anchor='l' + anchor[1])
                x0 += cw + tracking * SS
        return np.asarray(im, np.float32) / 255.0

    # ------------------------------------------------------------ coverage and height
    @staticmethod
    def cov(d):
        return np.clip(0.5 - d * SS, 0.0, 1.0)

    def normals(self, hgt):
        gy, gx = np.gradient(hgt, 1.0 / SS)
        n = np.stack([-gx, -gy, np.ones_like(hgt)], -1)
        return n / np.linalg.norm(n, axis=-1, keepdims=True)

    @staticmethod
    def chamfer(d, width, slope=1.0):
        """Height of a part's edge: rises over "width" px in from the edge (a straight chamfer), flat after."""
        return np.clip(-d, 0, width) * slope

    @staticmethod
    def rounded(d, width):
        t = np.clip(-d / width, 0, 1)
        return width * np.sqrt(1 - (1 - t) ** 2)

    # ------------------------------------------------------------ light
    @staticmethod
    def env(R):
        """What a mirror sees in direction R: the soft box above, a faint strip light low right, a dark room."""
        sk = np.tensordot(R, KEY, axes=([-1], [0]))
        box = smoothstep(0.72, 0.93, sk)                           # the soft box: about 25 deg across, soft edged
        glow = np.clip(sk, 0, 1) ** 6 * 0.25
        sr = np.tensordot(R, RIM, axes=([-1], [0]))
        rim = smoothstep(0.93, 0.985, sr) * 0.22
        room = 0.03 + 0.04 * np.clip(-R[..., 1], 0, 1)
        return box * 0.95 + glow + rim + room

    def shade(self, n, mat):
        """Colour (linear 0..1) of a surface with normals n in material mat (a dict)."""
        kind = mat.get('kind', 'matte')
        base = np.array(mat.get('color', (0.5, 0.5, 0.5)), np.float32)
        nz = n[..., 2:3]
        R = 2 * nz * n - np.array([0, 0, 1], np.float32)
        diff = np.clip(np.tensordot(n, KEY, axes=([-1], [0])), 0, 1)[..., None]
        if kind == 'polished':
            e = self.env(R)[..., None]
            return base * e
        if kind == 'glass':
            e = self.env(R)[..., None]
            return base + mat.get('gloss', 0.06) * e
        if kind == 'brushed':
            # circular brushing round the origin: the highlight where the grooves run across the light (top and bottom)
            ux = self.x / np.maximum(self.rho, 1e-3)
            lines = mat['_lines']
            aniso = np.exp(-(ux ** 2) / mat.get('spread', 0.05))[..., None]
            e = self.env(R)[..., None]
            tilt = np.clip(1 - nz, 0, 1)
            amb = mat.get('ambient', 0.35)
            la = mat.get('lineAmp', 1.0)
            flat = base * (amb + 0.45 * diff) * (1 + 0.10 * la * lines[..., None])
            hi = base * aniso * mat.get('sheen', 0.55) * (1 + 0.45 * la * lines[..., None]) * np.clip(diff * 1.2, 0, 1)
            return flat * (1 - tilt) + hi * (1 - tilt) + base * e * np.clip(tilt * 4, 0, 1)
        # matte (blasted): diffuse with a little gloss, a fine grain
        amb = mat.get('ambient', 0.30)
        col = base * (amb + (1 - amb) * diff)
        col = col + mat.get('gloss', 0.04) * self.env(R)[..., None]
        if mat.get('grain'):
            g = mat['_grain'][..., None]
            col = col * (1 + mat['grain'] * g)
        return col

    def brush_lines(self, scale=2.2):
        """Concentric fine lines (circular brushing): a random value per ring of 1/scale px, lightly smoothed."""
        nb = int(self.rho.max() * scale * SS) + 4
        v = self.rng.normal(size=nb).astype(np.float32)
        v = np.convolve(v, np.ones(3) / 3.0, mode='same')
        v = v / (np.abs(v).max() + 1e-6)
        return v[(self.rho * scale * SS).astype(np.int32)]

    def grain(self, amount=1.0, sigma=0.6):
        g = self.rng.normal(size=self.a.shape).astype(np.float32)
        g = blur(g, sigma * SS) if sigma > 0 else g
        return g / (np.abs(g).max() + 1e-6) * amount

    # ------------------------------------------------------------ painting
    def shadow(self, cov, lift, strength=0.75, spread=0.55, drop=0.55):
        """Darken what is already drawn under a part "lift" px above it: its shape moved down (away from the light),
        softened by the height."""
        if lift <= 0 or strength <= 0:
            return
        s = shift(cov, 0.12 * lift * SS, drop * lift * SS)
        s = blur(s, (0.45 + spread * lift) * SS)
        k = 1 - np.clip(s * strength, 0, 1)
        self.col *= k[..., None]

    def paint(self, cov, rgb, alpha=1.0):
        a = np.clip(cov * alpha, 0, 1)
        if np.ndim(rgb) == 1:
            rgb = np.asarray(rgb, np.float32)[None, None, :]
        self.col = self.col * (1 - a[..., None]) + rgb * a[..., None]
        self.a = self.a * (1 - a) + a

    def add(self, d, mat, height=None, lift=0.0, shadow=0.75, cov=None, alpha=1.0, spread=0.55, drop=0.55):
        """A part: its distance field d, its height profile (target px; default flat), lifted "lift" px over what is under
        it (its shadow)."""
        c = self.cov(d) if cov is None else cov
        if lift > 0:
            self.shadow(c, lift, shadow, spread, drop)
        if height is None:
            n = np.zeros(c.shape + (3,), np.float32)
            n[..., 2] = 1
        else:
            n = self.normals(height)
        # the material's textures, made once per picture (the material dicts are shared between pictures)
        cache = self.__dict__.setdefault('_tex', {})
        if id(mat) not in cache:
            ext = {}
            if mat.get('kind') == 'brushed':
                ext['_lines'] = self.brush_lines(mat.get('fine', 2.2))
            if mat.get('grain'):
                ext['_grain'] = self.grain(1.0, mat.get('grainSize', 0.5))
            cache[id(mat)] = dict(mat, **ext)
        mat = cache[id(mat)]
        col = self.shade(n, mat)
        self.paint(c, col, alpha)
        return c

    def ink(self, mask, rgb, alpha=1.0, lift=0.0, shadow=0.6, spread=0.55, drop=0.55):
        if lift > 0:
            self.shadow(mask, lift, shadow, spread, drop)
        self.paint(mask, rgb, alpha)

    def image(self, gamma=True):
        """The picture at target size, straight RGBA (sRGB-ish)."""
        h, w = self.h, self.w
        col = self.col.reshape(h, SS, w, SS, 3).mean((1, 3))
        a = self.a.reshape(h, SS, w, SS).mean((1, 3))
        rgb = col / np.maximum(a, 1e-4)[..., None]
        rgb = np.clip(rgb, 0, 1)
        if gamma:
            rgb = rgb ** (1 / 1.25)                                 # a gentle lift of the darks (the panel's own gamma)
        out = np.dstack([rgb * 255, a * 255]).round().astype(np.uint8)
        out[a <= 0.002] = 0
        return Image.fromarray(out, 'RGBA')
