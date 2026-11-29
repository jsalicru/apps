'use strict';
/**
 * ring_gauge.js - arc gauges painted in the app (no shader): Vetro's "Map + Music" (jsalicru, Nov 28 2026), the oil
 * temperature and the fuel along the tach's right edge between the 8 and the 0, the boost on the dial's inner ring.
 *
 * A "rings" widget: "center" [x, y] (screen px), "arcs" [{ signal, min, max, r, width, a0, a1, from ("a0" / "a1": the end
 * the fill starts from), color [r, g, b], ticks (count of spaces), mark [a, b] (a red end mark, deg), peak (the boost
 * peak marker) }]. Angles in degrees, screen style: 0 at three o'clock, clockwise (y down), a1 > a0.
 * The pixels each arc can touch are found once (with their angle and edge coverage), so a repaint only walks those:
 * a few thousand pixels, cheap enough at 20 Hz for the boost on the car's Node 8.
 */

function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }

class RingGauge {
    constructor(w) {
        this.w = w;
        this.buf = Buffer.alloc(w.w * w.h * 4);
        this.px = (w.arcs || []).map((a) => this._pixels(a));
    }

    /** Every pixel of an arc's track, ticks and marks: index, angle 0..1 along it, kind, coverage. */
    _pixels(a) {
        const w = this.w, cx = w.center[0] - w.x, cy = w.center[1] - w.y, half = a.width / 2;
        const outer = a.r + half + 22, inner = a.r - half - 22;
        const list = [];
        const span = a.a1 - a.a0;
        const tickAt = [];
        for (let k = 0; a.ticks && k <= a.ticks; k++) tickAt.push(a.a0 + span * k / a.ticks);
        for (let y = Math.max(0, Math.floor(cy - outer)); y < Math.min(w.h, Math.ceil(cy + outer)); y++) {
            for (let x = Math.max(0, Math.floor(cx - outer)); x < Math.min(w.w, Math.ceil(cx + outer)); x++) {
                const dx = x + 0.5 - cx, dy = y + 0.5 - cy, d = Math.sqrt(dx * dx + dy * dy);
                if (d > outer || d < inner) continue;
                let ang = Math.atan2(dy, dx) * 180 / Math.PI;
                while (ang < a.a0 - 30) ang += 360;
                while (ang > a.a0 + 330) ang -= 360;
                const arcLen = (deg) => deg * Math.PI / 180 * a.r;        // degrees to px along the arc
                // the track: an annulus, its square ends inside the span
                const endCov = clamp(0.5 + arcLen(Math.min(ang - a.a0, a.a1 - ang)), 0, 1);
                const ringCov = clamp(half + 0.5 - Math.abs(d - a.r), 0, 1);
                const t = clamp((ang - a.a0) / span, 0, 1);
                const i = (y * w.w + x) * 4;
                if (ringCov > 0 && endCov > 0) list.push(i, t, 0, ringCov * endCov);
                // ticks: short lines just inside the track
                for (const ta of tickAt) {
                    const off = Math.abs(arcLen(ang - ta)), rr = d - (a.r - half - 4);
                    const c = clamp(1.2 - off, 0, 1) * clamp(0.5 - rr, 0, 1) * clamp(rr + 8.5, 0, 1);
                    if (c > 0) list.push(i, t, 1, c);
                }
                // the red end mark: a thin arc just outside the track
                if (a.mark) {
                    const mc = clamp(2 + 0.5 - Math.abs(d - (a.r + half + 5)), 0, 1)
                        * clamp(0.5 + arcLen(Math.min(ang - a.mark[0], a.mark[1] - ang)), 0, 1);
                    if (mc > 0) list.push(i, t, 2, mc);
                }
                // the peak marker: a short bright bar across the track
                if (a.peak) {
                    const pc = clamp(half + 4.5 - Math.abs(d - a.r), 0, 1);
                    if (pc > 0) list.push(i, t, 3, pc);
                }
            }
        }
        return { list: Float32Array.from(list), step: Math.abs(1 / (span * Math.PI / 180 * a.r)) };
    }

    /**
     * The picture for these values: vals[i] 0..1 per arc (null: no reading), cols[i] its fill [r, g, b] (or the arc's),
     * peaks[i] 0..1 (< 0: none). Returns the RGBA buffer (straight alpha), a new one each time.
     */
    paint(vals, cols, peaks) {
        const buf = Buffer.alloc(this.buf.length);
        (this.w.arcs || []).forEach((a, k) => {
            const p = this.px[k], L = p.list, v = vals[k], col = cols[k] || a.color, pk = peaks ? peaks[k] : -1;
            for (let j = 0; j < L.length; j += 4) {
                const i = L[j], t = a.from === 'a1' ? 1 - L[j + 1] : L[j + 1], kind = L[j + 2], cov = L[j + 3];
                let r, g, b, al;
                if (kind === 0) {
                    // the track dark glass; the fill to the value, soft at its leading edge
                    const f = v === null || v === undefined ? 0 : clamp((v - t) / p.step + 0.5, 0, 1);
                    r = 255 * (1 - f) + col[0] * f; g = 255 * (1 - f) + col[1] * f; b = 255 * (1 - f) + col[2] * f;
                    al = cov * (0.22 + 0.74 * f);
                } else if (kind === 1) { r = 200; g = 210; b = 225; al = cov * 0.55; }
                else if (kind === 2) { r = 235; g = 40; b = 40; al = cov; }
                else {
                    if (!(pk >= 0) || Math.abs(t - pk) / p.step > 1.4) continue;
                    const c = clamp(1.4 - Math.abs(t - pk) / p.step, 0, 1);
                    r = 255; g = 215; b = 130; al = cov * c;
                }
                // over what's already there (straight alpha)
                const a0 = buf[i + 3] / 255, ao = al + a0 * (1 - al);
                if (ao <= 0) continue;
                buf[i] = (r * al + buf[i] * a0 * (1 - al)) / ao;
                buf[i + 1] = (g * al + buf[i + 1] * a0 * (1 - al)) / ao;
                buf[i + 2] = (b * al + buf[i + 2] * a0 * (1 - al)) / ao;
                buf[i + 3] = Math.round(ao * 255);
            }
        });
        return buf;
    }
}

module.exports = { RingGauge };
