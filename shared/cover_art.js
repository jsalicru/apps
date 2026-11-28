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
const decodePng = require('./png_decoder');

// The head unit's own copies of the art it shows (car logs Nov 28 2026: coverArt notifications came with 0 bytes, while
// cover_MGU_MediaEngineWifi_4.jpg was written here for the phone's song, -rwxr-xr-x). Read as a second source.
const COVER_DIRS = ['/var/cache/mediaramdisk/covers', '/tmp/mediaramdisk_hu/covers'];
const POLL_MS = 1500;
const MEDIA_ROOT = '/var/cache/mediaramdisk';
const MEDIA_DEPTH = 5, MEDIA_ENTRIES = 1500, MIN_BYTES = 1500;
const SKIP_NAME = /\.(db|db-journal|db-wal|db-shm|json|txt|log|xml|ini|conf|dummy|lock|pid|sock)$|^shutdown/i;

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
        if (buf[0] === 0x89 && buf[1] === 0x50) {
            const t1 = Date.now();
            let png;
            try { png = decodePng(buf); } catch (e) { this.log.warn('cover art: could not decode PNG (' + e.message + ')'); return; }
            this.art = { id, w: png.width, h: png.height, rgba: png.data, at: Date.now() };
            this.version++;
            this.log.info('cover art: ' + png.width + 'x' + png.height + ' PNG, ' + buf.length + ' bytes, decoded in ' + (Date.now() - t1) + ' ms');
            return;
        }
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

    /**
     * The newest picture in the head unit's media RAM disk (jsalicru, Nov 28 2026: the art showed for Spotify on the
     * phone, kept in covers/, but not for the head unit's own Spotify app, which keeps its files in spotify/). The covers
     * folder is looked at every time; the whole disk (every source's folder: spotify, sxmapp, online, external, cdda)
     * every other time, at most MEDIA_ENTRIES files MEDIA_DEPTH deep. A picture is told by its first bytes (JPEG or
     * PNG), whatever its name. It counts as the playing track's when it was written after the track changed (its time
     * is the file's), so an old one left from another source shows the placeholder instead of the wrong cover.
     */
    async _pollFiles() {
        this.polls = (this.polls || 0) + 1;
        const files = [];
        const st = (f) => new Promise((res) => fs.stat(f, (e, s) => res(e ? null : s)));
        const ls = (d) => new Promise((res) => fs.readdir(d, (e, l) => res(e ? { err: e.code } : { list: l })));
        let coversErr = '';
        for (const d of COVER_DIRS) {
            const r = await ls(d);
            if (r.err) { coversErr = coversErr || (d + ': ' + r.err); continue; }
            for (const f of r.list) { const s2 = await st(path.join(d, f)); if (s2 && s2.isFile()) files.push({ p: path.join(d, f), t: s2.mtime.getTime(), size: s2.size }); }
            coversErr = '';
            break;
        }
        if (this.polls % 2 === 0) {
            let n = 0;
            const unread = [];
            const walk = async (d, depth) => {
                if (depth > MEDIA_DEPTH || n >= MEDIA_ENTRIES) return;
                const r = await ls(d);
                if (r.err) { if (unread.length < 6) unread.push(d.replace(MEDIA_ROOT, '') + ' ' + r.err); return; }
                for (const f of r.list) {
                    if (++n > MEDIA_ENTRIES) return;
                    const p = path.join(d, f);
                    if (COVER_DIRS.indexOf(p) >= 0 || SKIP_NAME.test(f)) continue;
                    const s2 = await st(p);
                    if (!s2) continue;
                    if (s2.isDirectory()) await walk(p, depth + 1);
                    else if (s2.isFile() && s2.size >= MIN_BYTES && s2.size <= MAX_BYTES) files.push({ p, t: s2.mtime.getTime(), size: s2.size });
                }
            };
            await walk(MEDIA_ROOT, 1);
            this.walked = { at: Date.now(), n, unread };
            this.walkFiles = files.filter((f) => COVER_DIRS.every((c) => f.p.indexOf(c + '/') !== 0));
        } else if (this.walkFiles) {
            for (const f of this.walkFiles) files.push(f);      // the last walk's, re-checked below when picked
        }
        files.sort((x, y) => y.t - x.t);
        // the newest few that are pictures (first bytes)
        let best = null;
        for (const f of files.slice(0, 6)) {
            const kind = await this._kind(f.p);
            f.kind = kind;
            if (kind) { best = f; break; }
        }
        this._listOnTrack(files);
        if (!best) {
            this._fileNote(coversErr ? 'covers not readable (' + coversErr + '), no picture elsewhere' : 'no picture in the media folders');
            if (this.art && this.art.file) { this.art = null; this.version++; }
            this.fileKey = null;
            return;
        }
        const key = best.p + ':' + best.size + ':' + best.t;
        if (key === this.fileKey) return;
        let buf;
        try { buf = await new Promise((res, rej) => fs.readFile(best.p, (e, b) => e ? rej(e) : res(b))); }
        catch (e) { this._fileNote(best.p + ' not readable (' + e.code + ')'); return; }
        this.fileKey = key;
        this._fileNote('reading ' + best.p + ' (' + best.kind + ', ' + best.size + ' bytes)');
        this._decode('file:' + key, buf);
        if (this.art && this.art.id === 'file:' + key) { this.art.file = true; this.art.at = best.t; this.art.path = best.p; }
    }

    /** 'jpeg' / 'png' by a file's first bytes, else null (cached per name, size and time). */
    async _kind(p) {
        this.kinds = this.kinds || {};
        const fd = await new Promise((res) => fs.open(p, 'r', (e, d) => res(e ? null : d)));
        if (fd === null) return null;
        const b = Buffer.alloc(8);
        await new Promise((res) => fs.read(fd, b, 0, 8, 0, () => res()));
        fs.close(fd, () => {});
        if (b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff) return 'jpeg';
        if (b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4e && b[3] === 0x47) return 'png';
        return null;
    }

    /** Once a track (and up to 12 times an app start): the newest files in the media folders, for the log. */
    track(title) {
        if (!title || title === this.trackTitle) return;
        this.trackTitle = title; this.trackAt = Date.now(); this.trackListed = false;
    }

    _listOnTrack(files) {
        if (this.trackListed || !this.trackAt || Date.now() - this.trackAt < 4000 || !this.walked || this.walked.at < this.trackAt) return;
        this.trackListed = true;
        if ((this.listed = (this.listed || 0) + 1) > 12) return;
        const now = Date.now();
        this.log.info('cover art (folder): new track; ' + this.walked.n + ' entries looked at' + (this.walked.unread.length ? ', not readable: ' + this.walked.unread.join(', ') : '') +
            '; newest: ' + files.slice(0, 8).map((f) => f.p.replace(MEDIA_ROOT + '/', '') + ' ' + f.size + ' B ' + Math.round((now - f.t) / 1000) + ' s ago' + (f.kind ? ' ' + f.kind : '')).join(' | '));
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
