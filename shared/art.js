'use strict';
/**
 * art.js - pictures and small painted pieces for the themes drawn as art (Horizon, tools/gen_horizon.py; jsalicru, Dec 2026).
 * No shader: each is an image layer the app paints.
 *
 *   art         a picture made by a tools/gen_*.py (hud/art/<name>.json: { w, h, png } with the PNG in base64), decoded
 *               once (png_decoder.js) and sent once. Dimmed with the night colours.
 *   chprog      now playing's progress: a thin line, the played part warm white with a dot at its end.
 *   hznum       one of Horizon's rev numerals ("num" 0..8), a cell of the sprite sheet "art" ("steps" sizes per numeral,
 *               one row each; "artBy" [setting, { value: other sheet }] picks another sheet by a setting): it grows as the
 *               revs come near it and shrinks as they move on.
 *
 * Plain Node 8: no spread, no optional chaining.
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

/** One cell of a sprite sheet picture (cells w x h, column col, row row), its colours times k (night). */
function artCell(name, col, row, w, h, k) {
    const a = art(name), buf = Buffer.alloc(w * h * 4);
    if (!a) return buf;
    const x0 = col * w, y0 = row * h;
    if (x0 + w > a.w || y0 + h > a.h) return buf;
    for (let y = 0; y < h; y++) a.data.copy(buf, y * w * 4, ((y0 + y) * a.w + x0) * 4, ((y0 + y) * a.w + x0 + w) * 4);
    if (k !== undefined && k < 1) {
        for (let i = 0; i < buf.length; i += 4) {
            buf[i] = buf[i] * k; buf[i + 1] = buf[i + 1] * k; buf[i + 2] = buf[i + 2] * k;
        }
    }
    return buf;
}

/** How big a rev numeral is drawn (0 = its own size .. steps - 1 = largest): it swells as the revs come near it,
 *  most at its own rpm, back to its size about 1000 rpm either side; still at idle. */
function numStep(rpm, num, steps) {
    if (typeof rpm !== 'number' || !isFinite(rpm)) return 0;
    const d = (rpm - num * 1000) / 480;
    const calm = Math.min(1, Math.max(0, (rpm - 1100) / 500));   // at idle nothing swells: from 1100 rpm, fully by 1600
    return Math.round((steps - 1) * Math.exp(-d * d) * calm);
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

module.exports = { art, artPixels, artCell, numStep, paintProgress };
