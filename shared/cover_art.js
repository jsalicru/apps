'use strict';
/**
 * cover_art.js - the album art of what's playing, from the head unit's own media state (jsalicru, Nov 28 2026).
 *
 * HmiMediaState's field "coverArt" (found by art_probe.js in the unit's SOME/IP catalog) carries the picture itself:
 * { sink, menuEntry, trackId, coverArt: bytes (at most 850000 a message), coverArtId, totalSize, offset }. A picture
 * bigger than one message comes in pieces at their offsets; it's whole once totalSize bytes are in. It is a JPEG (the
 * head unit's own copy for the phone was cover_MGU_MediaEngineWifi_8.jpg, 37 KB); decoded here with the vendored
 * jpeg-js, then cut square (the middle), scaled to the widget and given round corners. Node 8 (the car's).
 */
const fs = require('fs');
const path = require('path');
const decodeJpeg = require('./jpeg_decoder');

// The head unit's own copies of the art it shows (car logs Nov 28 2026: coverArt notifications came with 0 bytes, while
// cover_MGU_MediaEngineWifi_4.jpg was written here for the phone's song, -rwxr-xr-x). Read as a second source.
const COVER_DIRS = ['/var/cache/mediaramdisk/covers', '/tmp/mediaramdisk_hu/covers'];
const POLL_MS = 1500;

const MAX_BYTES = 2 * 1024 * 1024;
const LOG_FIRST = 6;

function bytesOf(a) {
    if (!a) return null;
    if (Buffer.isBuffer(a)) return a;
    if (a instanceof Uint8Array) return Buffer.from(a.buffer, a.byteOffset, a.byteLength);
    if (Array.isArray(a)) return Buffer.from(a);
    if (a.data && Array.isArray(a.data)) return Buffer.from(a.data);       // { type: 'Buffer', data: [...] }
    return null;
}

class CoverArt {
    constructor(log) {
        this.log = log;
        this.part = null;          // { id, total, buf, got }
        this.art = null;           // { id, w, h, rgba, at }
        this.seen = 0;
        this.version = 0;          // goes up whenever the picture (or its absence) changes
    }

    /** One coverArt value from the head unit. */
    feed(v) {
        if (!v || typeof v !== 'object') return;
        if (v.sink !== undefined && v.sink !== 0 && v.sink !== 'FRONT' && v.sink !== '0') return;
        const id = String(v.coverArtId), total = Number(v.totalSize) || 0, off = Number(v.offset) || 0;
        const b = bytesOf(v.coverArt);
        if (++this.seen <= LOG_FIRST) {
            this.log.info('cover art: id ' + id + ', ' + (b ? b.length : 'no') + ' bytes at ' + off + ' of ' + total
                + (b && b.length > 3 ? ', starts ' + b.slice(0, 4).toString('hex') : '') + ' (keys ' + Object.keys(v).join(',') + ')');
        }
        if (!total || !b || !b.length) {
            // no picture for this track
            if (this.art && !this.art.file) { this.art = null; this.version++; }
            this.part = null;
            return;
        }
        if (total > MAX_BYTES) { this.log.warn('cover art: ' + total + ' bytes, too big; skipped'); return; }
        if (this.art && this.art.id === id) return;                           // the one shown already
        if (!this.part || this.part.id !== id || this.part.total !== total) this.part = { id, total, buf: Buffer.alloc(total), got: 0 };
        const n = Math.min(b.length, total - off);
        if (n <= 0) return;
        b.copy(this.part.buf, off, 0, n);
        this.part.got += n;
        if (this.part.got < total) return;
        const whole = this.part.buf;
        this.part = null;
        this._decode(id, whole);
    }

    _decode(id, buf) {
        if (!(buf[0] === 0xff && buf[1] === 0xd8)) {
            this.log.warn('cover art: not a JPEG (starts ' + buf.slice(0, 8).toString('hex') + '), not shown');
            return;
        }
        const t0 = Date.now();
        let img;
        try {
            img = decodeJpeg(buf, { useTArray: true, formatAsRGBA: true, maxResolutionInMP: 6, maxMemoryUsageInMB: 96 });
        } catch (e) {
            this.log.warn('cover art: could not decode (' + e.message + ')');
            return;
        }
        this.art = { id, w: img.width, h: img.height, rgba: img.data, at: Date.now() };
        this.version++;
        this.log.info('cover art: ' + img.width + 'x' + img.height + ' JPEG, ' + buf.length + ' bytes, decoded in ' + (Date.now() - t0) + ' ms');
    }

    /**
     * Watch the head unit's covers folder: the newest picture there is the one it shows. Read when it changes (name,
     * size, time); while it stays, the shown picture counts as current (art.at). Logs once how the folder reads.
     */
    watchFiles(active) {
        if (this.fileTimer) return;
        this.fileTimer = setInterval(() => {
            if (this.fileBusy || (active && !active())) return;
            this.fileBusy = true;
            this._pollFiles().catch((e) => this._fileNote('error ' + e.message)).then(() => { this.fileBusy = false; });
        }, POLL_MS);
        if (this.fileTimer.unref) this.fileTimer.unref();
    }

    _fileNote(msg) {
        if (msg === this.lastNote) return;
        this.lastNote = msg;
        this.log.info('cover art (folder): ' + msg);
    }

    async _pollFiles() {
        let dir = null, list = null, err = '';
        for (const d of COVER_DIRS) {
            try { list = await new Promise((res, rej) => fs.readdir(d, (e, l) => e ? rej(e) : res(l))); dir = d; break; }
            catch (e) { err = err || (d + ': ' + e.code); }
        }
        if (!dir) { this._fileNote('not readable (' + err + ')'); return; }
        let best = null;
        for (const f of list) {
            if (!/\.(jpe?g)$/i.test(f)) continue;
            try {
                const st = await new Promise((res, rej) => fs.stat(path.join(dir, f), (e, s) => e ? rej(e) : res(s)));
                if (st.isFile() && st.size > 0 && (!best || st.mtime.getTime() > best.t)) best = { f, t: st.mtime.getTime(), size: st.size };
            } catch (e) { /* gone meanwhile */ }
        }
        if (!best) {
            this._fileNote('empty');
            if (this.art && this.art.file) { this.art = null; this.version++; }
            this.fileKey = null;
            return;
        }
        const key = best.f + ':' + best.size + ':' + best.t;
        if (key === this.fileKey) { if (this.art && this.art.file) this.art.at = Date.now(); return; }
        if (best.size > MAX_BYTES) { this._fileNote(best.f + ' too big'); return; }
        let buf;
        try { buf = await new Promise((res, rej) => fs.readFile(path.join(dir, best.f), (e, b) => e ? rej(e) : res(b))); }
        catch (e) { this._fileNote(best.f + ' not readable (' + e.code + ')'); return; }
        this.fileKey = key;
        this._fileNote('reading ' + dir + '/' + best.f);
        this._decode('file:' + key, buf);
        if (this.art && this.art.id === 'file:' + key) this.art.file = true;
    }

    /** Forget the picture (the track changed and no new one came). */
    clear() { if (this.art) { this.art = null; this.version++; } }

    /**
     * The picture as w x h RGBA (straight alpha): its middle square, scaled (box filter down, bilinear up), round
     * corners of radius r; null without a picture.
     */
    image(w, h, r) {
        const a = this.art;
        if (!a) return null;
        const out = Buffer.alloc(w * h * 4);
        const side = Math.min(a.w, a.h), sx0 = (a.w - side) / 2, sy0 = (a.h - side) / 2;
        const sc = side / Math.max(w, h);
        const k = Math.max(1, Math.floor(sc));                               // box size when scaling down
        for (let y = 0; y < h; y++) {
            for (let x = 0; x < w; x++) {
                let R = 0, G = 0, B = 0, n = 0;
                const bx = sx0 + x * sc, by = sy0 + y * sc;
                for (let j = 0; j < k; j++) {
                    const yy = Math.min(a.h - 1, Math.floor(by + j));
                    for (let i = 0; i < k; i++) {
                        const xx = Math.min(a.w - 1, Math.floor(bx + i)), p = (yy * a.w + xx) * 4;
                        R += a.rgba[p]; G += a.rgba[p + 1]; B += a.rgba[p + 2]; n++;
                    }
                }
                // round corners: coverage of the corner circle
                const cx = x < r ? r - x - 0.5 : x >= w - r ? x - (w - r) + 0.5 : 0;
                const cy = y < r ? r - y - 0.5 : y >= h - r ? y - (h - r) + 0.5 : 0;
                const al = cx && cy ? Math.max(0, Math.min(1, r + 0.5 - Math.sqrt(cx * cx + cy * cy))) : 1;
                const o = (y * w + x) * 4;
                out[o] = R / n; out[o + 1] = G / n; out[o + 2] = B / n; out[o + 3] = Math.round(al * 255);
            }
        }
        return out;
    }
}

/** The placeholder while there's no art: a dark glass square with round corners, a faint note in the middle. */
function placeholder(w, h, r) {
    const out = Buffer.alloc(w * h * 4);
    const nx = w * 0.46, ny = h * 0.62, nr = Math.min(w, h) * 0.09;
    for (let y = 0; y < h; y++) {
        for (let x = 0; x < w; x++) {
            const cx = x < r ? r - x - 0.5 : x >= w - r ? x - (w - r) + 0.5 : 0;
            const cy = y < r ? r - y - 0.5 : y >= h - r ? y - (h - r) + 0.5 : 0;
            const al = cx && cy ? Math.max(0, Math.min(1, r + 0.5 - Math.sqrt(cx * cx + cy * cy))) : 1;
            const t = y / h;
            let R = 14 + 10 * (1 - t), G = 22 + 14 * (1 - t), B = 36 + 20 * (1 - t);
            // a quarter note: a round head, a stem, a flag
            const head = Math.hypot((x - nx) / 1.25, y - ny) < nr;
            const stem = x > nx + nr * 0.95 && x < nx + nr * 1.35 && y > h * 0.28 && y < ny;
            const flag = y > h * 0.28 && y < h * 0.28 + nr * 0.9 && x > nx + nr * 0.95 && x < nx + nr * 2.6 - (y - h * 0.28) * 0.9;
            if (head || stem || flag) { R = 70; G = 86; B = 112; }
            // a fine light edge
            const edge = Math.min(x, y, w - 1 - x, h - 1 - y) < 1 && !(cx && cy);
            if (edge) { R += 30; G += 34; B += 40; }
            const o = (y * w + x) * 4;
            out[o] = R; out[o + 1] = G; out[o + 2] = B; out[o + 3] = Math.round(al * 235);
        }
    }
    return out;
}

module.exports = { CoverArt, placeholder };
