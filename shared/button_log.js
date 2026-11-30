'use strict';
/**
 * button_log.js - logging only: which buttons, keys and stalks the head unit tells an app about (P3 Clusters 0.32.2).
 *
 * Goal (jsalicru, Nov 2026): a favorite button (1-8, best 8) or the BC button that toggles Vetro's Map + Music. The
 * album art probe's catalog (art-probe.txt, Nov 30 2026) found the interfaces that carry them:
 *   CenterStack.statusFunctionalBookmarkButtons   the favorite buttons (FBM, StatusPushButtonFBM)
 *   SteeringWheelPushButton.*                     the wheel's keys (FAV, menu / special function, phone, voice, roller)
 *   body.Light.IndicatorSteeringColumn(Complete)  the left stalk (where the BC button may show up)
 *   MyCarButton.operationModeButtons / MyCar      the mode and My Car buttons
 * Each is optional in app.json, so a unit without one still installs the app. Every value that comes in is written to
 * the app's log ("button: Iface.field = {...}"), the first MAX_LINES of them per start, repeats dropped; the roller
 * and volume (many steps a turn) only their first MAX_NOISY. Nothing is set, called or drawn.
 *
 * Node 8: no object spread.
 */

const MAX_LINES = 600;          // per app start
const MAX_NOISY = 40;           // per field, for fields that fire many times a turn
const NOISY = /Rotary|Steps|Volume/;

const FIELDS = {
    'de.bmw.infotainment.controlelements.CenterStack': ['statusFunctionalBookmarkButtons', 'statusPushButtonMode',
        'statusPushButtonSkip', 'statusPushButtonAudio', 'statusPushButtonAmFmTP', 'statusAudioVolumeButtonCS'],
    'de.bmw.infotainment.controlelements.SteeringWheelPushButton': ['operationSteerWheelFAV', 'operationSteerWheelFC',
        'statusSpecialFunctionButton', 'statusSpecialFunctionButton2', 'statusTelephoneButton', 'statusPTTButton1',
        'statusSearchSwitch1', 'statusRotaryPress', 'statusRotarySteps', 'statusAudioVolumeButton'],
    'de.bmw.body.Light': ['IndicatorSteeringColumn', 'IndicatorSteeringColumnComplete'],
    'de.bmw.infotainment.controlelements.MyCarButton': ['operationModeButtons', 'operationMyCarButton'],
};

class ButtonLog {
    constructor(log) {
        this.log = log;
        this.lines = 0;
        this.last = {};
        this.count = {};
    }

    /** The extra signals for car.js: { iface: { field: handler } }. */
    signals() {
        const out = {};
        Object.keys(FIELDS).forEach((iface) => {
            out[iface] = {};
            FIELDS[iface].forEach((f) => { out[iface][f] = (v) => this.feed(iface, f, v); });
        });
        return out;
    }

    feed(iface, field, v) {
        try {
            if (this.lines >= MAX_LINES) return;
            const key = iface.split('.').pop() + '.' + field;
            let s;
            try { s = JSON.stringify(v); } catch (e) { s = String(v); }
            if (s === undefined) s = String(v);
            if (this.last[key] === s) return;
            this.last[key] = s;
            const n = this.count[key] = (this.count[key] || 0) + 1;
            if (NOISY.test(field) && n > MAX_NOISY) return;
            this.lines++;
            this.log.info('button: ' + key + ' #' + n + ' = ' + s.slice(0, 600) + (this.lines === MAX_LINES ? ' (last button line this start)' : ''));
        } catch (e) { /* logging only: never take the app down */ }
    }
}

ButtonLog.FIELDS = FIELDS;
module.exports = ButtonLog;
