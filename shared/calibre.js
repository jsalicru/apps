'use strict';
/**
 * calibre.js - the Calibre theme's app-painted layers (tools/gen_calibre.py; jsalicru, Dec 1 2026). No shader: every
 * piece here is an image layer the app paints.
 *
 *   art         a picture made by gen_calibre.py (hud/art/<name>.json: { w, h, png } with the PNG in base64), decoded once
 *               (png_decoder.js) and sent once: the dials, the needle caps. Dimmed with the night colours.
 *   tachlive    the rev counter's live marks: the red zone, which starts low on a cold engine and rises to the Redline
 *               setting as the oil warms (as Vetro's and Sweep's), with a yellow zone under it, and the shift light, a light
 *               pipe in the groove under the bezel from "ringFrom" rpm round to the top of the scale, its segments lit up
 *               to the revs over the last "ringSpan" rpm before the shift point (amber, all red over the last 400 rpm),
 *               the whole ring flashing red from the shift point. "center" [x, y] (target px), "band" [r0, r1], "ring" [r0,
 *               r1], "scale" [start deg (clockwise from 12 o'clock), sweep deg, max rpm], "segment" rpm.
 *   subneedle   a register's hand: "center" [x, y], "len" (its tip, px from the centre), "r0" (where it starts: a hand
 *               mounted on a ring, the middle left free; 0: from the centre with a tail and a cap), "scale" [start, sweep]
 *               (the sweep may be negative: anticlockwise), "signal", "min", "max" (signal units: deg C for oil, 0..1 for
 *               fuel), "col" [r, g, b]; with "text" (a template) its reading under the centre in "font", "dy" px down.
 *   chprog      now playing's progress: a thin line, the played part warm white with a dot at its end.
 *
 * Each painter keeps the list of pixels it can touch (found once), so a repaint walks only those; the app sends only the
 * rectangle that changed (hud.js _blitDiff). Plain Node 8: no spread, no optional chaining.
 */
const data = require('./hud_data');
const decodePng = require('./png_decoder');

function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }

const artCache = {};
/** The picture "name" as { w, h, data: RGBA Buffer }, or null when it isn't there. */
function art(name) {
    if (artCache[name] !== undefined) return artCache[name];
    let out = null;
    try {
        const j = data.json('art/' + name + '.json');
        if (j && j.png) out = decodePng(Buffer.from(j.png, 'base64'));
        if (out) out = { w: out.width, h: out.height, data: out.data };
    } catch (e) { out = null; }
    artCache[name] = out;
    return out;
}

/** The picture fitted into a w x h buffer (top-left aligned, cut or padded), its colours times k (night). */
function artPixels(name, w, h, k) {
    const a = art(name), buf = Buffer.alloc(w * h * 4);
    if (!a) return buf;
    const cw = Math.min(w, a.w), ch = Math.min(h, a.h);
    for (let y = 0; y < ch; y++) a.data.copy(buf, y * w * 4, y * a.w * 4, y * a.w * 4 + cw * 4);
    if (k !== undefined && k < 1) {
        for (let i = 0; i < buf.length; i += 4) {
            buf[i] = buf[i] * k; buf[i + 1] = buf[i + 1] * k; buf[i + 2] = buf[i + 2] * k;
        }
    }
    return buf;
}

const C_RED = [236, 36, 28], C_YELLOW = [255, 184, 30], C_AMBER = [255, 150, 30], C_SHIFT = [255, 54, 36];

class TachLive {
    constructor(w) {
        this.w = w;
        this.buf = Buffer.alloc(w.w * w.h * 4);
        const cx = w.center[0] - w.x, cy = w.center[1] - w.y, S = w.scale;
        const band = w.band, ring = w.ring, seg = w.segment || 250;
        const list = [];
        const rOut = Math.max(band[1], ring[1]) + 2, rIn = Math.min(band[0], ring[0]) - 2;
        for (let y = 0; y < w.h; y++) {
            for (let x = 0; x < w.w; x++) {
                const dx = x + 0.5 - cx, dy = y + 0.5 - cy, d = Math.sqrt(dx * dx + dy * dy);
                if (d > rOut || d < rIn) continue;
                const ang = Math.atan2(dx, -dy) * 180 / Math.PI;          // clockwise from 12 o'clock
                const rpm = (ang - S[0]) / S[1] * S[2];
                if (rpm < -60 || rpm > S[2] + 60) continue;
                const px = (deg) => deg * Math.PI / 180 * d;             // degrees to px along the arc
                const endCov = clamp(0.5 + Math.min(px(ang - S[0]), px(S[0] + S[1] - ang)), 0, 1);
                const i = (y * w.w + x) * 4;
                // the red zone band: an annulus with soft edges
                const bc = clamp(0.5 - Math.abs(d - (band[0] + band[1]) / 2) + (band[1] - band[0]) / 2, 0, 1) * endCov;
                if (bc > 0) list.push(i, rpm, 0, bc, 0);
                // the shift ring: segments with a 2 px gap, brighter in the middle of the pipe
                const half = (ring[1] - ring[0]) / 2, mid = (ring[0] + ring[1]) / 2;
                const rc = clamp(0.5 + half - Math.abs(d - mid), 0, 1) * clamp(0.5 + px(ang - (S[0] + S[1] * (w.ringFrom || 0) / S[2])), 0, 1);
                if (rc > 0) {
                    const k = rpm / seg, f = k - Math.floor(k);
                    const gapPx = px(S[1] * seg / S[2]) * Math.min(f, 1 - f);   // px to the nearest segment edge
                    const gc = clamp(gapPx - 0.8, 0, 1);
                    const core = 0.75 + 0.25 * (1 - Math.abs(d - mid) / Math.max(half, 0.5));
                    // the segment's own value: its upper end (a segment lights once the revs reach its start)
                    if (gc > 0) list.push(i, Math.floor(k) * seg, 1, rc * gc * endCov, core);
                }
            }
        }
        this.px = Float32Array.from(list);
    }

    /** limit: red zone from (rpm); yellow: rpm the yellow zone starts; ring [from, redFrom, shiftAt, rpm, flashOn]. */
    paint(limit, yellow, ring) {
        const b = this.buf, p = this.px;
        b.fill(0);
        const from = ring[0], redFrom = ring[1], shiftAt = ring[2], rpm = ring[3], flash = ring[4];
        const at = rpm >= shiftAt;
        for (let j = 0; j < p.length; j += 5) {
            const i = p[j], v = p[j + 1], kind = p[j + 2], cov = p[j + 3];
            let col = null, a = 0;
            if (kind === 0) {
                if (v >= limit) { col = C_RED; a = cov; } else if (v >= yellow) { col = C_YELLOW; a = cov; }
            } else if (at) {
                if (flash) { col = C_SHIFT; a = cov; }            // the whole ring flashes from the shift point
            } else if (v >= from && v < shiftAt && v <= rpm) {
                col = rpm >= redFrom ? C_SHIFT : C_AMBER; a = cov * p[j + 4];
            }
            if (!col || a <= 0) continue;
            // two arcs never share a pixel, so a plain write (premultiplied by nothing: straight alpha)
            b[i] = col[0]; b[i + 1] = col[1]; b[i + 2] = col[2]; b[i + 3] = Math.round(a * 255);
        }
        return b;
    }
}

const NEEDLE = [255, 92, 26];
/**
 * A register's hand: a slim tapered blade with a soft shadow. From the centre (a short dark tail, a small cap) or, with
 * "r0", only from r0 out (mounted on a ring: the middle stays free for the digital readings).
 */
class SubNeedle {
    constructor(w) {
        this.w = w;
        this.buf = Buffer.alloc(w.w * w.h * 4);
    }

    /** frac 0..1 of the scale; k the night brightness; reading (optional): an RGBA picture { w, h, buf } to put under the cap. */
    paint(frac, k, reading) {
        const w = this.w, b = this.buf, cx = w.center[0] - w.x, cy = w.center[1] - w.y, L = w.len;
        const r0 = w.r0 || 0, tail = r0 > 0 ? -r0 : L * 0.22, span = L - Math.max(r0, 0);
        const wBase = w.width || 1.9, wTip = w.tipWidth || 0.6;
        b.fill(0);
        const ang = (w.scale[0] + w.scale[1] * clamp(frac, 0, 1)) * Math.PI / 180;
        const ux = Math.sin(ang), uy = -Math.cos(ang);
        const night = k === undefined ? 1 : k;
        const col = Array.isArray(w.col) ? w.col : NEEDLE;
        const put = (i, c, a) => {
            if (a <= 0) return;
            const ba = b[i + 3] / 255, oa = a + ba * (1 - a);
            for (let q = 0; q < 3; q++) b[i + q] = Math.round((c[q] * a + b[i + q] * ba * (1 - a)) / Math.max(oa, 1e-3));
            b[i + 3] = Math.round(oa * 255);
        };
        // the hand's half width "along" px from the centre (tapered from its base to the tip); 0 off the hand
        const half = (along) => {
            if (along < (r0 > 0 ? r0 : -tail) || along > L) return 0;
            if (r0 <= 0 && along < 0) return wBase;
            return wBase - (wBase - wTip) * clamp((along - Math.max(r0, 0)) / span, 0, 1);
        };
        for (let y = 0; y < w.h; y++) {
            for (let x = 0; x < w.w; x++) {
                const px = x + 0.5 - cx, py = y + 0.5 - cy, i = (y * w.w + x) * 4;
                // shadow: the blade's shape, a little down and right, soft
                const sx = px - 1.2, sy = py - 2.4;
                const sa = sx * ux + sy * uy, sc = Math.abs(-sx * uy + sy * ux);
                const sw = half(clamp(sa, r0 > 0 ? r0 : -tail, L));
                const sh = clamp((sw + 1.4 - sc) / 2.8, 0, 1) * clamp((L - sa) / 2, 0, 1) * clamp((sa - (r0 > 0 ? r0 : -tail)) / 2, 0, 1);
                put(i, [0, 0, 0], sh * 0.6);
                const along = px * ux + py * uy, across = Math.abs(-px * uy + py * ux);
                const hw = half(clamp(along, r0 > 0 ? r0 : -tail, L));
                const cov = clamp(0.5 + hw - across, 0, 1) * clamp(0.5 + L - along, 0, 1) * clamp(0.5 + along - (r0 > 0 ? r0 : -tail), 0, 1);
                if (cov > 0) {
                    const lit = clamp(1 - across / Math.max(hw, 0.6), 0, 1);
                    const c = along >= 0 ? [col[0], Math.min(255, col[1] + 40 * lit), Math.min(255, col[2] + 30 * lit)] : [40, 40, 44];
                    put(i, [c[0] * night, c[1] * night, c[2] * night], cov);
                }
                if (r0 > 0) continue;
                // the cap: dark with a fine metal edge
                const d = Math.sqrt(px * px + py * py), rc = w.cap || 6;
                const capCov = clamp(0.5 + rc - d, 0, 1);
                if (capCov > 0) {
                    const edge = clamp(1 - Math.abs(d - (rc - 0.8)) / 0.9, 0, 1);
                    const g = (18 + 150 * edge * (0.6 - 0.4 * py / rc)) * night;
                    put(i, [g, g, g + 4], capCov);
                }
            }
        }
        if (reading) {
            const ox = Math.round(cx - reading.w / 2), oy = Math.round(cy + (w.dy || 0));
            for (let y = 0; y < reading.h; y++) {
                for (let x = 0; x < reading.w; x++) {
                    const tx = ox + x, ty = oy + y;
                    if (tx < 0 || ty < 0 || tx >= w.w || ty >= w.h) continue;
                    const si = (y * reading.w + x) * 4, a = reading.buf[si + 3] / 255;
                    if (a > 0) put((ty * w.w + tx) * 4, [reading.buf[si], reading.buf[si + 1], reading.buf[si + 2]], a);
                }
            }
        }
        return b;
    }
}

/** A thin progress line (now playing): a faint track, the part played in warm white ending in a small dot. */
function paintProgress(w, frac, k) {
    const b = Buffer.alloc(w.w * w.h * 4), cy = w.h / 2, r = Math.min(3, w.h / 2), x0 = r + 0.5, x1 = w.w - r - 0.5;
    const end = x0 + (x1 - x0) * clamp(frac, 0, 1), night = k === undefined ? 1 : k;
    for (let y = 0; y < w.h; y++) {
        for (let x = 0; x < w.w; x++) {
            const px = x + 0.5, py = y + 0.5, i = (y * w.w + x) * 4;
            const line = clamp(1.5 - Math.abs(py - cy), 0, 1) * clamp(px - 0.5, 0, 1) * clamp(w.w - 0.5 - px, 0, 1);
            const dot = clamp(0.5 + r - Math.sqrt((px - end) * (px - end) + (py - cy) * (py - cy)), 0, 1);
            const played = px <= end ? 1 : 0;
            const v = (played ? 236 : 70) * night, a = Math.max(line * (played ? 1 : 0.8), frac >= 0 ? dot : 0);
            const c = dot > 0 ? 244 * night : v;
            b[i] = c; b[i + 1] = c * 0.985; b[i + 2] = c * 0.955; b[i + 3] = Math.round(a * 255);
        }
    }
    return b;
}

module.exports = { art, artPixels, TachLive, SubNeedle, paintProgress };
