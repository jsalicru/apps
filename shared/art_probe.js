'use strict';
/**
 * art_probe.js - looks for where the head unit keeps album art (jsalicru, Nov 28 2026: "import album art like OEM").
 *
 * Read-only discovery, nothing on the car is changed. Two looks, both written to <data>/art-probe.txt (and a short line
 * each in the app's log):
 *
 * 1. Once per app start, 90 s in: the unit's SOME/IP catalog (/etc/oap/someip/someip-interfaces.json, the file the installer
 *    generates our interfaces from). Every interface whose name or members mention cover / art / album / image /
 *    picture / thumbnail is listed, and all of HmiMediaState's members, so we know whether the cover can be asked for.
 * 2. On each of the first MAX_TRACKS new songs (title changes while playing), a few seconds later: a walk of the places a
 *    Linux head unit keeps temporary and cached files, listing image files written in the last WINDOW_S seconds and
 *    any file whose path mentions cover / art / album. The walk is bounded (depth, entries, time) and yields often, so it
 *    can't stall the cluster.
 *
 * Node 8 (the car's): callbacks wrapped with util.promisify, no newer syntax.
 */
const fs = require('fs');
const path = require('path');
const util = require('util');

const readdir = util.promisify(fs.readdir), lstat = util.promisify(fs.lstat), readFile = util.promisify(fs.readFile);
const CATALOG = '/etc/oap/someip/someip-interfaces.json';
const ROOTS = ['/tmp', '/var/tmp', '/run', '/var/run', '/var/cache', '/var/opt', '/var/lib', '/var/volatile', '/data',
    '/persistence', '/mnt', '/media', '/opt/bmw', '/opt/car', '/var/app', '/var/data', '/userdata'];
const SKIP = /^\/(proc|sys|dev)(\/|$)/;
const ARTWORD = /cover|artwork|albumart|album_art|album-art|thumbnail|thumb|picture|bitmap|\bart\b|_art|art_|image/i;
const IMG_EXT = /\.(jpe?g|png|bmp|webp|gif|jfif|tiff?|raw|rgba?|argb)$/i;
const WINDOW_S = 45;            // "just written": modified this many seconds before the walk
const MAX_TRACKS = 4;           // walks per app start
const MAX_ENTRIES = 25000, MAX_DEPTH = 7, MAX_MS = 10000, MAX_HITS = 60;
const CAT_MAX = 80, CAT_READ_MAX = 64 * 1024 * 1024;   // catalog snippets kept, bytes read at most
const START_WAIT = 90000;      // nothing until the app has run this long (the car's start-up is busy enough)

class ArtProbe {
    constructor(log, dataDir) {
        this.log = log;
        this.out = path.join(dataDir || process.cwd(), 'art-probe.txt');
        this.tracks = 0;
        this.busy = false;
        this.lastTitle = '';
        try { fs.writeFileSync(this.out, new Date().toISOString() + ' album art probe started (app start)\n'); } catch (e) { this.out = null; }
        this.t0 = Date.now();
        setTimeout(() => { try { this._catalog().catch((e) => this._note('catalog: ' + e)); } catch (e) { this._note('catalog: ' + e); } }, START_WAIT);
    }

    _write(s) { if (this.out) try { fs.appendFileSync(this.out, s + '\n'); } catch (e) { /* read-only */ } }
    _note(s) { this.log.info('art probe: ' + s); this._write(new Date().toISOString() + ' ' + s); }

    /** A new song (title / artist changed while playing): walk once, a few seconds on, for the first MAX_TRACKS. */
    track(title, artist) {
        if (!title || title === this.lastTitle) return;
        this.lastTitle = title;
        if (this.tracks >= MAX_TRACKS || this.busy || Date.now() - this.t0 < START_WAIT) return;
        this.tracks++;
        const n = this.tracks;
        setTimeout(() => this._walk(n, title, artist).catch((e) => this._note('walk: ' + e)), 6000);
    }

    /** Raw media values the head unit sends: their keys and anything art-like (first few of each kind). */
    raw(kind, v) {
        this.rawSeen = this.rawSeen || {};
        const k = this.rawSeen[kind] = (this.rawSeen[kind] || 0) + 1;
        if (k > 3) return;
        let s;
        try { s = JSON.stringify(v); } catch (e) { s = String(v); }
        this._write(new Date().toISOString() + ' media ' + kind + ' #' + k + ' keys ' + Object.keys(v || {}).join(',') + ': ' + s.slice(0, 2000));
    }

    /**
     * The catalog can be tens of MB: never read or parsed whole (0.27.0 did, and may have run the app out of memory on
     * the car). Streamed in 64 kB chunks; only short snippets round the words are kept, at most CAT_MAX of them.
     */
    _catalog() {
        return new Promise((resolve) => {
            let size = -1;
            try { size = fs.statSync(CATALOG).size; } catch (e) { this._note('catalog not readable (' + e.code + ')'); return resolve(); }
            const hits = [], media = [];
            // (Nov 28 2026) also: every catalog name about engine speed (a faster rpm than CDS statusEngineSpeed2?) and
            // about ethanol / flex fuel, each with the interface it sits in (the last interface name seen before it)
            const rpmNames = {}, ethNames = {}, btnNames = {};
            // (0.31.8) where the button signals are: every interface field / event / method that uses one of these types,
            // with the text round it, so the next build can subscribe to the right interface and field
            const btnUses = [];
            const BTN_T = /StatusPushButtonFBM|PushButtonsStateFront|PushButtonStateFond|IndicatorSteeringColumn|OperationKeyButtonSpecialFunction|PushButtonSpecialFunction|KeyInputData|OperationModeButtons|OperationMyCarButton|ControlElementsTypes|IcUiControlTypes|InputRelayTypes|ColumnStalks|SteeringWheelPushButton|OperationPushButtonSkip|favorites/g;   // btn: the BC button / stalk / steering wheel keys (0.30.1)
            // (0.29.5) where the art could be asked for: the catalog around these, read again at their offsets afterwards
            const spots = [];
            const SPOT = /"de\.bmw\.infotainment\.hmi\.hmimediastate\.HmiMediaState":\{|"albumArtPath"|"albumArt"|"currentCoverArt"|"setDownloadCover"|"COVER_FILE"|"albumCoverPicture"|"coverArtUrl"|"imageUrl"|"artworkUrl"|"coverUrl"|IcUiControlTypes\.Commands":\{|IcUiControlTypes\.Executions":\{/g;
            let iface = '';
            let tail = '', read = 0, done = false;
            const finish = (why) => {
                if (done) return; done = true;
                this._note('catalog: ' + size + ' bytes, ' + read + ' read, ' + hits.length + ' snippets about art / cover / image, ' + media.length + ' about HmiMediaState' + (why ? ' (' + why + ')' : ''));
                const list = (o) => Object.keys(o).map((k) => k + '   (in ' + (o[k] || '?') + ')').join('\n') || '(none)';
                this._note('catalog: ' + Object.keys(rpmNames).length + ' names about engine speed, ' + Object.keys(ethNames).length + ' about ethanol / flex fuel');
                this._write('--- catalog names about engine speed / rpm ---\n' + list(rpmNames));
                this._write('--- catalog names about ethanol / flex fuel / fuel quality ---\n' + list(ethNames));
                this._write('--- catalog names about the BC button, stalks, steering wheel keys, cluster menu control ---\n' + list(btnNames));
                this._note('catalog: ' + Object.keys(btnNames).length + ' names about buttons / stalks / BC');
                this._write('--- interfaces using the button types (0.31.8): the interface last seen, then the text round the use ---\n'
                    + (btnUses.map((u) => '[' + u.iface + '] ' + u.sn).join('\n') || '(none)'));
                this._note('catalog: ' + btnUses.length + ' uses of the button types in interfaces');
                this._spots(spots);
                this._write('--- catalog snippets mentioning HmiMediaState ---\n' + (media.join('\n') || '(none)'));
                this._write('--- catalog snippets mentioning art / cover / album / image ---\n' + (hits.join('\n') || '(none)'));
                resolve();
            };
            let st;
            try { st = fs.createReadStream(CATALOG, { encoding: 'latin1', highWaterMark: 65536 }); } catch (e) { return finish('open: ' + e.code); }
            st.on('data', (chunk) => {
                read += chunk.length;
                const txt = tail + chunk;
                const take = (re, out) => { re.lastIndex = 0; let m; while ((m = re.exec(txt)) && out.length < CAT_MAX) out.push(txt.slice(Math.max(0, m.index - 80), m.index + 120).replace(/\s+/g, ' ')); };
                take(/hmimediastate/gi, media);
                {
                    const base = read - txt.length;
                    SPOT.lastIndex = 0;
                    let q;
                    while ((q = SPOT.exec(txt)) && spots.length < 40) {
                        const at = base + q.index;
                        if (!spots.some((x) => Math.abs(x.at - at) < 3000)) spots.push({ at, what: q[0].replace(/[":{]/g, '') });
                    }
                }
                const ifaceAtStart = iface, starts = [];
                const nm = /"([A-Za-z][\w.]{2,120})":\{"(events|fields|methods|dataRef|members|eventId|getter|items)"|"name":"([A-Za-z]\w{2,80})"/g;
                let m;
                while ((m = nm.exec(txt))) {
                    const k = m[1] || m[3];
                    if (m[2] === 'events' || m[2] === 'fields' || m[2] === 'methods') { iface = k; starts.push([m.index, k]); continue; }
                    if (/enginespeed|\brpm|rpm\b|Rpm|RPM|drehzahl|crankshaft/i.test(k) && Object.keys(rpmNames).length < 120 && !(k in rpmNames)) rpmNames[k] = iface;
                    if (/bordcomputer|onboardcomputer|boardcomputer|tripcomputer|^bc[A-Z_]|[a-z]BC[A-Z]|BCButton|steeringcolumn|steeringwheel|lenkstock|lenkrad|szl|stalk|turnsignallever|indicatorlever|wiperlever|taster|thumbwheel|favorit|mfl|icuicontrol|buttonevent|keyinput|pushbutton|button(press|state|status|action)|operation.*button|button.*operation/i.test(k) && Object.keys(btnNames).length < 250 && !(k in btnNames)) btnNames[k] = iface;
                    if (/ethanol|flex.?fuel|alcohol|e85|fuelquality|fuelgrade|fueltype|fuelsort|kraftstoffsorte/i.test(k) && Object.keys(ethNames).length < 120 && !(k in ethNames)) ethNames[k] = iface;
                }
                if (iface) {
                    BTN_T.lastIndex = 0;
                    let b;
                    while ((b = BTN_T.exec(txt)) && btnUses.length < 120) {
                        let at = ifaceAtStart;
                        starts.forEach(([i, k]) => { if (i < b.index) at = k; });
                        if (!at) continue;
                        const iface = at;
                        const sn = txt.slice(Math.max(0, b.index - 260), b.index + 160).replace(/\s+/g, ' ');
                        if (!btnUses.some((u) => u.sn === sn)) btnUses.push({ iface, sn });
                    }
                }
                take(/cover|artwork|albumart|album_art|thumbnail|coverart/gi, hits);
                tail = chunk.slice(-200);
                if (read > CAT_READ_MAX) { st.destroy(); finish('stopped at ' + CAT_READ_MAX + ' bytes'); }
            });
            st.on('error', (e) => finish('read: ' + e.code));
            st.on('end', () => finish(''));
            st.on('close', () => finish(''));
        });
    }

    /** The catalog round each spot: 2 kB before it, 6 kB after (16 kB for HmiMediaState, its whole definition). */
    _spots(spots) {
        let fd;
        try { fd = fs.openSync(CATALOG, 'r'); } catch (e) { return; }
        try {
            this._write('--- catalog round the places album art could come from (' + spots.length + ') ---');
            for (const x of spots) {
                const before = 2000, after = /HmiMediaState/.test(x.what) ? 16000 : 6000;
                const b = Buffer.alloc(before + after), start = Math.max(0, x.at - before);
                const n = fs.readSync(fd, b, 0, b.length, start);
                this._write('== ' + x.what + ' at ' + x.at + ' ==\n' + b.slice(0, n).toString('latin1'));
            }
        } catch (e) { this._write('spots: ' + e.message); }
        finally { try { fs.closeSync(fd); } catch (e) { /* closed */ } }
    }

    async _walk(n, title, artist) {
        this.busy = true;
        const t0 = Date.now(), since = t0 - WINDOW_S * 1000;
        let entries = 0, denied = 0, stopped = '';
        const fresh = [], named = [];
        const visit = async (dir, depth) => {
            if (stopped || SKIP.test(dir)) return;
            await new Promise((r) => setImmediate(r));
            let list;
            try { list = await readdir(dir); } catch (e) { denied++; return; }
            for (const f of list) {
                if (stopped) return;
                if (++entries > MAX_ENTRIES) { stopped = 'entry limit'; return; }
                if (Date.now() - t0 > MAX_MS) { stopped = 'time limit'; return; }
                if (entries % 200 === 0) await new Promise((r) => setImmediate(r));
                const p = path.join(dir, f);
                let st;
                try { st = await lstat(p); } catch (e) { continue; }
                if (st.isSymbolicLink()) continue;
                if (st.isDirectory()) { if (depth < MAX_DEPTH) await visit(p, depth + 1); continue; }
                if (!st.isFile()) continue;
                const recent = st.mtime.getTime() >= since, img = IMG_EXT.test(f);
                const line = p + '  ' + st.size + ' B  ' + st.mtime.toISOString();
                if (recent && (img || ARTWORD.test(p)) && fresh.length < MAX_HITS) fresh.push(line);
                else if (img && ARTWORD.test(p) && named.length < MAX_HITS) named.push(line);
            }
        };
        for (const r of ROOTS) await visit(r, 0);
        this.busy = false;
        this._note('song ' + n + ' ("' + String(title).slice(0, 40) + '"): ' + fresh.length + ' image files written in the last ' + WINDOW_S
            + ' s, ' + named.length + ' older ones named like art; ' + entries + ' entries in ' + (Date.now() - t0) + ' ms'
            + (denied ? ', ' + denied + ' folders not readable' : '') + (stopped ? ', stopped at the ' + stopped : ''));
        this._write('--- song ' + n + ': ' + title + ' / ' + artist + ' ---\nwritten just now:\n' + (fresh.join('\n') || '(none)')
            + '\nnamed like art (older):\n' + (named.join('\n') || '(none)'));
    }
}

module.exports = ArtProbe;
