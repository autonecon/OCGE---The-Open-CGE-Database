"""Section 301 and 232 scenario layer (us_301_232). Not in the baseline power of the tariff.

GTAP 12 ch.11B §B.4 leaves trade remedies out of the baseline. The layer is written as
a separate file for a scenario. HTS 2022 revision 12 footnotes give the 301 list and the
232 steel (note 16) and aluminium (note 19) lines; each HS6 is the unweighted share of
its 8- and 10-digit leaves. us_section232_calendar.csv gives the months each partner
faced the 232 duty in 2022.
"""
# ---------------------------------------------------------------------------------------------
# s10_tariffs/addon.py
# Reads: the USITC HTS JSON (footnotes name the Section 301 lists and the Section 232 notes) and
#   config/s10/us_section232_calendar.csv.
# Returns: per (partner region, sector) add-on rates for US imports. build.TariffBuild.write turns
#   them into tariffs_301_232_addon_s10.csv (scenario file only; never added to baseline tm).
# ---------------------------------------------------------------------------------------------
import json
import re
from collections import defaultdict

from .config import BASE_YEAR, ConfigError, read_table
from .preferences import EU27

# The leaf counts the HTS reading must reproduce (PR #73 review).
# HTS 2022 rev 12 at 2022; HTS 2024 rev 10 at 2024 (first read 2026-12-03, data-2024 step 6). Scenario file only (us_301_232).
US_EXPECTED = {2022: {'hs6_with_301': 5162, 'hs6_with_steel': 171, 'hs6_with_aluminium': 24},
               2024: {'hs6_with_301': 5045, 'hs6_with_steel': 171, 'hs6_with_aluminium': 24}}[BASE_YEAR]
# HTS chapter 99 headings that mark Section 301 lists 1-3 (25 percent) and list 4A (7.5 percent),
# and two headings whose presence marks an exclusion.
LIST_1_3 = ('9903.88.01', '9903.88.02', '9903.88.03', '9903.88.04')
LIST_4A = '9903.88.15'
EXCLUDED = ('9903.88.66', '9903.88.67')


# 301 rate and the 232 steel and aluminium marks named in one line's footnote text.
def _flags(notes):
    low = notes.lower()
    rate = 0.0
    if not any(x in notes for x in EXCLUDED):
        if any(x in notes for x in LIST_1_3):
            rate = 25.0
        elif LIST_4A in notes:
            rate = 7.5
    return rate, 'note 16 to subchapter' in low, 'note 19 to subchapter' in low


def us_extra(path):
    """HS6 -> (301 percent, steel leaf share, aluminium leaf share)."""
    with open(path, encoding='utf-8') as fh:
        data = json.load(fh)
    notes = {}
    for row in data:
        code = re.sub(r'\D', '', row.get('htsno') or '')
        # Chapter 99 lines are the measures themselves, not products.
        if len(code) not in (8, 10) or code.startswith('99'):
            continue
        text = ' '.join((fn.get('value') or '') for fn in (row.get('footnotes') or []))
        notes[code] = (notes.get(code, '') + ' ' + text).strip()
    parents = {c[:8] for c in notes if len(c) == 10}
    own_markers = LIST_1_3 + (LIST_4A,) + EXCLUDED

    # A 10-digit line inherits its 8-digit parent's marks unless its own footnote sets them.
    def resolved(code):
        rate, steel, alum = _flags(notes.get(code, ''))
        if len(code) == 10:
            p_rate, p_steel, p_alum = _flags(notes.get(code[:8], ''))
            text = notes.get(code, '')
            if not any(x in text for x in own_markers):
                rate = p_rate
            if 'note 16 to subchapter' not in text.lower():
                steel = p_steel
            if 'note 19 to subchapter' not in text.lower():
                alum = p_alum
        return rate, steel, alum

    # Leaves: every 10-digit line, and every 8-digit line with no 10-digit children.
    leaves = defaultdict(list)
    for code in notes:
        if len(code) == 10 or code not in parents:
            leaves[code[:6]].append(code)
    out = {}
    stats = {'hs6_with_301': 0, 'hs6_with_steel': 0, 'hs6_with_aluminium': 0}
    for hs, codes in leaves.items():
        got = [resolved(c) for c in codes]
        n = float(len(got))
        # HS6 values = unweighted mean over its leaves (301 rate; share of leaves under 232 steel and aluminium).
        rec = (sum(g[0] for g in got) / n, sum(1.0 for g in got if g[1]) / n, sum(1.0 for g in got if g[2]) / n)
        if any(rec):
            out[hs] = rec
            stats['hs6_with_301'] += rec[0] > 0
            stats['hs6_with_steel'] += rec[1] > 0
            stats['hs6_with_aluminium'] += rec[2] > 0
    # The leaf counts must match the pinned ones, so a change in the HTS reading cannot pass silently.
    if stats != US_EXPECTED:
        raise ConfigError(f'HTS leaf counts {stats} differ from {US_EXPECTED}')
    return out


def calendar(path=None):
    """partner ISO -> (steel share of 2022, aluminium share), and the default."""
    out, default = {}, None
    for row in read_table('us_section232_calendar.csv', ('group', 'members', 'steel_months_on', 'aluminium_months_on'), path=path):
        # Share of the year each partner faced the 232 duty = months in force / 12.
        pair = (int(row['steel_months_on']) / 12.0, int(row['aluminium_months_on']) / 12.0)
        if row['group'] == 'default':
            default = pair
            continue
        for iso in row['members'].split(';'):
            if iso in out:
                raise ConfigError(f'{iso} is in two Section 232 groups')
            out[iso] = pair
    if default is None or EU27 - set(out):
        raise ConfigError('Section 232 calendar lacks the default or an EU member')
    return out, default


class AddonAccumulator:
    """Per (partner region, sector): BACI-weighted 301 and 232 add-on percent on USA imports."""

    def __init__(self, extra, cal, default):
        self.extra, self.cal, self.default = extra, cal, default
        self.n301 = defaultdict(float)
        self.n232 = defaultdict(float)
        self.den = defaultdict(float)
        self.outside = [0, 0.0]

    # Add one BACI flow (US importer). Section 301 applies to China only. Section 232:
    #   steel 25% x share of year x steel leaf share; aluminium 10% x share of year x aluminium leaf share
    # (the 25 and 10 percent rates are written in the code; source not recorded in code).
    def add(self, exp_iso, partner_region, short, hs, v, goods):
        rec = self.extra.get(hs)
        if short not in goods:
            if rec:
                self.outside[0] += 1
                self.outside[1] += v
            return
        key = (partner_region, short)
        self.den[key] += v
        if not rec:
            return
        r301, steel, alum = rec
        steel_on, alum_on = self.cal.get(exp_iso, self.default)
        if exp_iso == 'CHN' and r301:
            self.n301[key] += r301 * v
        if steel and steel_on:
            self.n232[key] += 25.0 * steel_on * steel * v
        if alum and alum_on:
            self.n232[key] += 10.0 * alum_on * alum * v

    # Add-on rate = sum(add-on x value) / sum(value) over all US imports of the cell.
    def rates(self):
        out = {}
        for key, den in self.den.items():
            if den > 0 and (self.n301[key] > 1e-12 or self.n232[key] > 1e-12):
                out[key] = (self.n301[key] / den, self.n232[key] / den)
        return out
