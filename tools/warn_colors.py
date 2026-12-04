"""warn_colors.py - one set of warning colours for every theme (Dec 4 2026, Sweep's and Vetro's), as "lowWhen" lists.

Temperatures in deg C (the car's), the range in km. The colour roles (cold, warn, hot, low) come from the theme, or
from shared/hud_themes.js WARN_ROLES when the theme has none.
    oil      red over 260 F, orange over 235 F, blue under 160 F
    coolant  red over 240 F, blue under 160 F
    intake   red over 180 F
    range    yellow under 50 mi
"""
F = lambda f: round((f - 32) * 5 / 9, 2)
OIL_HOT, OIL_WARM, COLD = F(260), F(235), F(160)
COOL_HOT, INTAKE_HOT = F(240), F(180)
RANGE_LOW = round(50 * 1.609344, 2)

WARN = {
    'oil': [dict(signal='oil', above=OIL_HOT, color='hot'), dict(signal='oil', above=OIL_WARM, color='warn'),
            dict(signal='oil', below=COLD, color='cold')],
    'coolant': [dict(signal='coolant', above=COOL_HOT, color='hot'), dict(signal='coolant', below=COLD, color='cold')],
    'intake': [dict(signal='intake', above=INTAKE_HOT, color='hot')],
    'range': [dict(signal='range', below=RANGE_LOW, color='low')],
}


def for_text(t):
    """The lowWhen list for a text showing {{oil}}, {{coolant}}, {{intake}} or {{range}}, else None."""
    for k in ('oil', 'coolant', 'intake', 'range'):
        if '{{%s}}' % k in t:
            return [dict(r) for r in WARN[k]]
    return None


def red_from(lo, hi, signal):
    """Where a bar from lo to hi (deg C) turns red, 0..1: at the hot line."""
    at = {'oil': OIL_HOT, 'coolant': COOL_HOT, 'intake': INTAKE_HOT}[signal]
    return round((at - lo) / float(hi - lo), 3)
