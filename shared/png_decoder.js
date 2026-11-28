'use strict';
/**
 * png_decoder.js - a small PNG reader for album art from the head unit's media folders (some sources keep PNGs).
 * 8-bit greyscale, grey + alpha, RGB, RGBA and palette images, not interlaced (an interlaced one throws). Node 8.
 * Returns { width, height, data: RGBA Buffer }.
 */
const zlib = require('zlib');

function decodePng(buf) {
    if (buf.readUInt32BE(0) !== 0x89504e47 || buf.readUInt32BE(4) !== 0x0d0a1a0a) throw new Error('not a PNG');
    let pos = 8, w = 0, h = 0, depth = 0, type = 0, interlace = 0, pal = null, trns = null;
    const idat = [];
    while (pos + 8 <= buf.length) {
        const len = buf.readUInt32BE(pos), name = buf.toString('latin1', pos + 4, pos + 8), d = buf.slice(pos + 8, pos + 8 + len);
        if (name === 'IHDR') { w = d.readUInt32BE(0); h = d.readUInt32BE(4); depth = d[8]; type = d[9]; interlace = d[12]; }
        else if (name === 'PLTE') pal = d;
        else if (name === 'tRNS') trns = d;
        else if (name === 'IDAT') idat.push(d);
        else if (name === 'IEND') break;
        pos += 12 + len;
    }
    if (depth !== 8 || interlace) throw new Error('PNG depth ' + depth + (interlace ? ', interlaced' : '') + ' not supported');
    if (w * h > 6e6) throw new Error('PNG too big');
    const ch = { 0: 1, 2: 3, 3: 1, 4: 2, 6: 4 }[type];
    if (!ch) throw new Error('PNG colour type ' + type);
    const raw = zlib.inflateSync(Buffer.concat(idat)), stride = w * ch;
    const px = Buffer.alloc(stride * h), out = Buffer.alloc(w * h * 4);
    for (let y = 0; y < h; y++) {
        const f = raw[y * (stride + 1)], src = y * (stride + 1) + 1, row = y * stride, up = row - stride;
        for (let i = 0; i < stride; i++) {
            const a = i >= ch ? px[row + i - ch] : 0, b = y ? px[up + i] : 0, c = (y && i >= ch) ? px[up + i - ch] : 0;
            let v = raw[src + i];
            if (f === 1) v += a; else if (f === 2) v += b; else if (f === 3) v += (a + b) >> 1;
            else if (f === 4) { const p = a + b - c, pa = Math.abs(p - a), pb = Math.abs(p - b), pc = Math.abs(p - c); v += pa <= pb && pa <= pc ? a : pb <= pc ? b : c; }
            px[row + i] = v & 255;
        }
    }
    for (let i = 0, o = 0; i < w * h; i++, o += 4) {
        const s = i * ch;
        if (type === 0) { out[o] = out[o + 1] = out[o + 2] = px[s]; out[o + 3] = 255; }
        else if (type === 4) { out[o] = out[o + 1] = out[o + 2] = px[s]; out[o + 3] = px[s + 1]; }
        else if (type === 2) { out[o] = px[s]; out[o + 1] = px[s + 1]; out[o + 2] = px[s + 2]; out[o + 3] = 255; }
        else if (type === 6) { out[o] = px[s]; out[o + 1] = px[s + 1]; out[o + 2] = px[s + 2]; out[o + 3] = px[s + 3]; }
        else { const k = px[s] * 3; out[o] = pal[k]; out[o + 1] = pal[k + 1]; out[o + 2] = pal[k + 2]; out[o + 3] = trns && px[s] < trns.length ? trns[px[s]] : 255; }
    }
    return { width: w, height: h, data: out };
}

module.exports = decodePng;
