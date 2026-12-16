# File: s05_composite/va_sections.py. Helper of stage S05 (composite regions: donor tables).
# Purpose: optional move of a donor-built member table's value added by sector group to the member's own UN AMA value
# added shares (see the method note below). Reads data/unsd_ama/gva_gdp_current_usd.csv via read_ama().
# Returns rescaled tables and factors; writes nothing.
# Switch: config/s05/donor_guards.csv row donor_va_sections (value off, ama_7 or ama_ex_energy; parameter = scope).
"""Donor VA by section group (beta v4 P37; config/s05/donor_guards.csv donor_va_sections). the decision; default off.

A donor-built member's table carries its donor's production pattern. With this choice on, each member table's sector
value added is moved to the member's own 2022 UN AMA value added by ISIC section group (data/unsd_ama/
gva_gdp_current_usd.csv, current USD), before the GDP scaling. GTAP 12 does not do this: ch.9D §D.3 p.3 builds the
composite table from the donors' tables by GDP weights and adjusts it only in the FIT (macroeconomic aggregates, trade,
protection and energy), and ch.9A p.2 does not apply the agricultural production targets to composite regions. Ch.8
§8.3 p.4 aims at "the composite region's income level and production pattern". This choice is a labelled departure.

The method is a demand-side Leontief move. Every sector column in a group (inputs, taxes, value added and output) is
multiplied by the group's factor, so input coefficients and VA shares within a sector stay the donor's. Each
domestic product row is then closed on its final uses (household, government, investment and exports, in proportion
to their positive values), keeping the row's carried rounding residual. Import rows are uses and follow the columns.

AMA groups (ISIC Rev.3 letters as AMA publishes them): ag A-B; mu C and E (mining and utilities: AMA C-E less D);
mfg D; con F; gh G-H; tsc I (transport, storage and communications; for ISIC Rev.4 reporters AMA's I is H + J, so
publishing and IT services go to tsc, corrected 14 Dec 2026); oth J-P.

Values: ama_7 scales all seven groups so the member's VA shares equal AMA's and total VA is the donor's.
ama_ex_energy leaves the mining and utilities group and petroleum products at the donor's VA (S11 rebuilds energy
from volumes); the other groups share the rest of the donor's VA in AMA's proportions (mfg's free part takes its
target less pet), so total VA is still the donor's.
Factors are bounded to [1 / K_CAP, K_CAP]; a bound hit is reported.

Scope (beta v5 S1; the guard row's parameter column): blank applies the value to every donor-built member (P37 as coded
in beta v4); a ';'-separated list of member codes applies it to those members only. Beta v5 uses ama_ex_energy for TLS
only (decided 2026-10-27 08:39 UTC): the Myanmar donor gives Timor-Leste crops 69% of GDP in the prior.
"""
import csv

import numpy as np

# S05 sectors: oil and gas are one column, B06, until S11 splits it.
# GROUPS: model sector codes in each AMA group. Every S05 sector must sit in exactly one group (group_of checks this).
GROUPS = {
    'ag': ('crp', 'for', 'fsh'),
    'mu': ('coa', 'B06', 'ore', 'min', 'msp', 'ely', 'wat'),
    'mfg': ('fbt', 'tal', 'wod', 'pap', 'pet', 'chm', 'pha', 'rpl', 'nmm', 'stl', 'nfm', 'fmp', 'elc', 'eeq', 'mac',
            'mvh', 'shp', 'tre', 'omf'),
    'con': ('con',),
    'gh': ('trd', 'hos'),
    # AMA's 'Transport, storage and communication (ISIC I)' is ISIC Rev.4 H + J for Rev.4 reporters: checked on OECD
    # Table 6 2022, AMA I matches H + J to 0.2 points on average (H alone: 5.3 points off). So publishing (pub) and IT
    # services (its) sit here with telecoms (independent review 14 Dec 2026, verified against OECD Table 6).
    'tsc': ('rdt', 'sea', 'air', 'whs', 'pst', 'tel', 'pub', 'its'),
    'oth': ('fin', 'rle', 'pro', 'adm', 'gov', 'edu', 'hea', 'art', 'ots', 'hhe'),
}
# AMA_COLUMNS: column of the AMA file for each group (value added in current USD).
AMA_COLUMNS = {'ag': 'gva_10_ag', 'mfg': 'gva_12_mfg', 'con': 'gva_13_f', 'gh': 'gva_14_gh', 'tsc': 'gva_15_i',
               'oth': 'gva_16_jp'}          # mu = gva_11_ce - gva_12_mfg
VALUES = ('off', 'ama_7', 'ama_ex_energy')
# FIXED: sectors whose VA stays the donor's under each value.
FIXED = {'off': (), 'ama_7': (), 'ama_ex_energy': GROUPS['mu'] + ('pet',)}
# K_CAP: the largest allowed group factor (and 1/K_CAP the smallest). (source not recorded in code)
K_CAP = 5.0
YEAR = 2022


def members(parameter):
    """The guard parameter -> None (every donor-built member) or the set of member codes it lists."""
    p = (parameter or '').strip()
    if not p:
        return None
    # Accept only three-letter upper-case codes separated by ';'.
    out = {x.strip() for x in p.split(';') if x.strip()}
    if not all(len(x) == 3 and x.isalpha() and x.isupper() for x in out):
        raise ValueError(f'donor_va_sections parameter {parameter!r} is not blank or a ;-separated list of ISO3 codes')
    return out


def group_of(sectors):
    """sector -> group; raises ValueError when a sector has no group or two."""
    out = {}
    for g, ss in GROUPS.items():
        for s in ss:
            out[s] = g
    missing = [s for s in sectors if s not in out]
    # Also fail if a group names a sector that S05 does not have.
    extra = [s for s in out if s not in sectors]
    if missing or extra:
        raise ValueError(f'va_sections groups: sectors without a group {missing}; group sectors not in S05 {extra}')
    return out


def read_ama(path, year=YEAR, unused=()):
    """{iso3: {group: USD}} for the year, with mu = C-E less manufacturing. Rows with a missing or negative group
    are left out (the member keeps its donor's pattern). Groups in `unused` (wholly fixed under the chosen value, so
    their AMA figure is never read) are not tested: TLS 2024 has C-E below manufacturing (mining and utilities
    -21.7m USD as Bayu-Undan runs down), which ama_ex_energy does not use."""
    out = {}
    with open(path, newline='') as fh:
        for r in csv.DictReader(fh):
            if int(r['year']) != year:
                continue
            try:
                # A row with a blank or non-numeric group value is skipped (the member keeps its donor pattern).
                v = {g: float(r[c]) for g, c in AMA_COLUMNS.items()}
                v['mu'] = float(r['gva_11_ce']) - v['mfg']
            except (TypeError, ValueError):
                continue
            # Keep the row only if every used group is non-negative and the total is positive.
            if all(x >= 0 for g, x in v.items() if g not in unused) and sum(v.values()) > 0:
                out[r['iso3']] = v
    return out


def factors(va, sectors, ama, value, k_cap=K_CAP):
    """Group factors for one member: va is the member table's sector VA (in `sectors` order), ama its AMA groups.
    Returns ({group: k}, {group: (donor share, AMA share, raw k)}, [groups bounded]). A group with no positive free
    donor VA keeps k = 1."""
    # Maths: let pool = donor total VA less wholly fixed groups, and share_a(g) = AMA VA(g) / AMA VA of the non-fixed groups.
    # Target VA of group g = share_a(g) * pool. Only the free (non-fixed) sectors of g are scaled, so
    # k(g) = (share_a(g) * pool - fixed VA in g) / free VA in g, then bounded to [1/k_cap, k_cap].
    # va: sector VA of the member table (same order as sectors); ama: {group: USD}; value: one of VALUES.
    gof = group_of(sectors)
    fixed = set(FIXED[value])
    total = float(sum(va))
    # a wholly fixed group keeps its donor VA; the other groups share the rest of the donor's total VA in AMA's
    # proportions, so total VA stays the donor's under every value
    whole = [g for g, ss in GROUPS.items() if all(s in fixed for s in ss)]
    pool = total - sum(float(va[sectors.index(s)]) for g in whole for s in GROUPS[g])
    ama_total = sum(v for g, v in ama.items() if g not in whole)
    k, info, bounded = {}, {}, []
    for g, ss in GROUPS.items():
        idx = [sectors.index(s) for s in ss]
        free = float(sum(va[i] for i in idx if sectors[i] not in fixed))
        fix = float(sum(va[i] for i in idx if sectors[i] in fixed))
        share_d = (free + fix) / total if total else 0.0
        share_a = ama[g] / ama_total if g not in whole else share_d
        if free <= 0 or g in whole:
            k[g] = 1.0
            info[g] = (share_d, share_a, 1.0)
            continue
        raw = (share_a * pool - fix) / free
        kk = min(max(raw, 1.0 / k_cap), k_cap)
        if kk != raw:
            bounded.append(g)
        k[g] = kk
        info[g] = (share_d, share_a, raw)
    assert set(gof.values()) == set(GROUPS)
    return k, info, bounded


# sector_factors(): expand group factors to one factor per sector (fixed sectors get 1).
def sector_factors(k, sectors, value):
    fixed = set(FIXED[value])
    gof = group_of(sectors)
    return np.array([1.0 if s in fixed else k[gof[s]] for s in sectors])


# M: single-region table; x_c, st_c, gr_c: column index of exports, stock gap and G-revision gap.
def sales(M, n_s, n_a, x_c, st_c, gr_c):
    """Domestic product row sales: uses, exports and the stock gap, less the G-revision gap."""
    return M[:n_s, :n_a].sum(axis=1) + M[:n_s, x_c] + M[:n_s, st_c] - M[:n_s, gr_c]


# ks: one factor per sector; final_cols: indices of the final-demand columns (household, government, investment);
# out_c and out_r: index of the output column and the output row.
def rescale(T, ks, n_s, n_a, final_cols, x_c, st_c, gr_c, out_c, out_r):
    """Scale sector column j by ks[j], then close each domestic product row j on its new output, keeping the row
    residual (sales - OUT). A row short of sales adds the gap to its final uses (final_cols) in proportion to their
    positive values (to exports when it has none). A row with too many sales scales its positive use and export cells
    by one factor, and the use cells taken off domestic supply move to the import row of the same product, so every
    user's column total is unchanged (domestic to imported). Returns (new table, rows short of sales with no positive
    final use, whose gap went to exports; rows whose positive cells cannot take the cut, left open: the caller keeps
    those sectors at factor 1, see member_factors)."""
    T = np.array(T, copy=True)
    # resid: the carried residual of each domestic row (sales - output) before scaling; it is kept after scaling.
    resid = sales(T, n_s, n_a, x_c, st_c, gr_c) - T[:n_s, out_c]
    # Scale every row of sector columns up to and including the OUT row, and the matching output column entries.
    T[:out_r + 1, :n_s] *= ks[None, :]
    T[:n_s, out_c] *= ks
    return close_rows(T, resid, n_s, n_a, final_cols, x_c, st_c, gr_c, out_c)


def close_rows(T, resid, n_s, n_a, final_cols, x_c, st_c, gr_c, out_c):
    """Close each domestic product row of T (changed in place) on its output column out_c, keeping the residual resid
    (the rescale rules). Returns (T, rows whose gap went to exports, rows left open)."""
    # gap > 0: the row needs more sales to reach output + residual; gap < 0: it has too many.
    cur = sales(T, n_s, n_a, x_c, st_c, gr_c)
    gap = T[:n_s, out_c] + resid - cur
    # use_cols: all intermediate and final-demand columns (0..n_a-1).
    use_cols = np.arange(n_a)
    to_x, open_rows = [], []
    for j in range(n_s):
        if gap[j] > 0:
            # Short row: spread the gap over the positive final-use cells in proportion to their values.
            fd = T[j, final_cols]
            pos = np.clip(fd, 0.0, None)
            if pos.sum() > 1e-9:   # 2024 build (RWA coal): float residue in the final cells must not pick the closing column
                T[j, final_cols] = fd + gap[j] * pos / pos.sum()
            else:
                T[j, x_c] += gap[j]
                to_x.append(j)
        elif gap[j] < 0:
            # Long row: scale the positive use cells and positive exports by one factor f = (flex + gap) / flex.
            u = T[j, use_cols]
            up = np.clip(u, 0.0, None)
            xp = max(T[j, x_c], 0.0)
            flex = up.sum() + xp
            # The positive cells cannot absorb the cut: leave the row open for the caller.
            if flex + gap[j] < 0:
                open_rows.append(j)
                continue
            f = (flex + gap[j]) / flex
            moved = (1.0 - f) * up
            # Use taken off domestic supply moves to the matching import row, so each user's column total is unchanged.
            T[j, use_cols] = u - moved
            T[n_s + j, use_cols] += moved
            T[j, x_c] -= (1.0 - f) * xp
    return T, to_x, open_rows


def member_factors(T, ks, n_s, n_a, final_cols, x_c, st_c, gr_c, out_c, out_r, tries=10):
    """rescale, with every sector whose product row cannot take its cut held at factor 1 (repeated until none is
    left). Returns (table, sector factors used, rows to exports, sectors held at 1)."""
    ks = np.array(ks, dtype=float)
    held = []
    # Each pass holds the sectors of the rows that could not be closed at factor 1 and re-runs the whole rescale from the
    # original table.
    for _ in range(tries):
        out, to_x, open_rows = rescale(T, ks, n_s, n_a, final_cols, x_c, st_c, gr_c, out_c, out_r)
        if not open_rows:
            return out, ks, to_x, held
        ks[open_rows] = 1.0
        held += open_rows
    raise ValueError(f'va_sections: rows {open_rows} still cannot be closed after {tries} passes')
