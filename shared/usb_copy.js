'use strict';
/**
 * usb_copy.js - copies the app's log files to a USB stick in the car (jsalicru, Nov 28 2026: to get art-probe.txt
 * without SSH). The setting "Copy logs to USB stick" runs it once and switches itself off again.
 *
 * Which stick: every mount in /proc/mounts with a USB stick's file system (FAT, exFAT, NTFS; ext as a fallback) under
 * the usual mount roots, skipping the system's own; the first one we can write to gets a folder "P3 Clusters logs" with
 * the files in it, each name stamped with the date and time so nothing is overwritten. Node 8 (the car's).
 */
const fs = require('fs');
const path = require('path');

const STICK_FS = /^(vfat|msdos|exfat|ntfs|ntfs3|fuseblk|texfat|fat|umsdos)$/;
const ROOTS = /^\/(media|mnt|run\/media|fs|storage|usb|tmp\/media|var\/run\/media|run\/mount)(\/|$)/;
const FILES = ['art-probe.txt', 'cluster_themes.log', 'cluster_themes.log.1', 'settings.json'];

function mounts() {
    let txt = '';
    try { txt = fs.readFileSync('/proc/mounts', 'utf8'); } catch (e) { return []; }
    return txt.split('\n').map((l) => l.split(' ')).filter((p) => p.length > 3)
        .map((p) => ({ dev: p[0], dir: p[1].replace(/\\040/g, ' '), type: p[2], ro: /(^|,)ro(,|$)/.test(p[3]) }));
}

/** The stick's mount points, best first: a stick file system under a mount root, then ext ones under a mount root. */
function sticks() {
    const all = mounts().filter((m) => !m.ro && ROOTS.test(m.dir));
    const a = all.filter((m) => STICK_FS.test(m.type)), b = all.filter((m) => !STICK_FS.test(m.type) && /^ext[234]$/.test(m.type) && /^\/dev\/sd/.test(m.dev));
    return a.concat(b);
}

/** Copy the files; returns a short sentence for the status line and the log. */
function copyLogs(dataDir, log) {
    const list = sticks();
    if (!list.length) {
        const seen = mounts().filter((m) => ROOTS.test(m.dir)).map((m) => m.dir + ' (' + m.type + (m.ro ? ', read-only' : '') + ')');
        log.info('usb copy: no USB stick found; mounts under the usual places: ' + (seen.join(', ') || 'none'));
        return 'No USB stick found. Plug one in (FAT32 or exFAT) and try again.';
    }
    const d = new Date(), z = (n) => (n < 10 ? '0' : '') + n;
    const stamp = d.getFullYear() + '-' + z(d.getMonth() + 1) + '-' + z(d.getDate()) + '_' + z(d.getHours()) + z(d.getMinutes());
    const errors = [];
    for (const m of list) {
        const dir = path.join(m.dir, 'P3 Clusters logs');
        try { if (!fs.existsSync(dir)) fs.mkdirSync(dir); } catch (e) { errors.push(m.dir + ': ' + e.code); continue; }
        let n = 0;
        for (const f of FILES) {
            const src = path.join(dataDir, f);
            if (!fs.existsSync(src)) continue;
            const ext = path.extname(f), base = f.slice(0, f.length - ext.length);
            try { fs.writeFileSync(path.join(dir, base + '_' + stamp + (ext || '.txt')), fs.readFileSync(src)); n++; } catch (e) { errors.push(f + ': ' + e.code); }
        }
        if (n) {
            try { fs.writeFileSync(path.join(dir, '.sync'), ''); fs.unlinkSync(path.join(dir, '.sync')); } catch (e) { /* only a nudge */ }
            log.info('usb copy: ' + n + ' file(s) to ' + dir + (errors.length ? ' (' + errors.join('; ') + ')' : ''));
            return 'Copied ' + n + ' file' + (n > 1 ? 's' : '') + ' to the USB stick, folder "P3 Clusters logs". Wait a few seconds before you unplug it.';
        }
    }
    log.info('usb copy failed: ' + errors.join('; '));
    return 'Could not write to the USB stick (' + (errors[0] || 'no files') + ').';
}

module.exports = { copyLogs, sticks };
