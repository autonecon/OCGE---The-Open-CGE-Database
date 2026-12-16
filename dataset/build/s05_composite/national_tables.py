# File: s05_composite/national_tables.py. Helper of stage S05 (composite regions: donor tables).
# Purpose: for donor-built members that have an IFPRI Nexus SAM (data/ifpri_nexus_sams/), use the SAM's own structure.
# Two values: ifpri_nexus_sam (apply(): the donor table is the frame, the SAM sets VA mix, column recipes and import
# shares by 25 groups) and ifpri_sam_own (own_table(): the SAM is the member's whole table, measured 2022 trade from
# BACI (goods) and BaTIS (services) splits it over our sectors, and year_update() moves it to the 2022 aggregates).
# Reads: the SAM files, BACI HS22 2022, the S01 HS22 and EBOPS concordances, BaTIS and TiSMoS (through S09's own
# functions), the UNSD energy own-use table. Returns tables and info dicts; writes nothing.
# Switch: config/s05/donor_guards.csv row national_tables (value; parameter = ';'-separated member codes).
# Notation used below: H = supplying groups (rows), G = using groups (columns), both the 25 groups in GROUPS.
"""Real national tables for donor-built members (beta v6 D2; config/s05/donor_guards.csv national_tables). Default off.

GTAP 12 builds a region's table from its own contributed national I-O table where one exists (ch.8 §8.3, Table 8.2) and
uses a composite of primary-region tables only where there is none (ch.8 §8.3 p.4, ch.9D). We have no contributed table
for the donor-built members, but IFPRI's Nexus SAMs (data/ifpri_nexus_sams/) are real national tables for 18 of them
(KEN, ETH, TZA, UGA, GHA ...). The S16 donor audit (p33_donor_audit/SAM_VALIDATION.md) found the donors give these
economies 5-16% of VA in agriculture against 19-35% in their SAMs.

With this choice on, a listed member keeps its donor table as the frame, and the SAM sets, by 26 sector groups:
  1. the VA mix: each group's VA share of the member's VA (sectors inside a group keep the donor's relative outputs);
  2. each sector column's recipe: VA / output, product taxes on inputs / output, and the input mix by supplying group;
  3. the import share of each supplying group (SAM imports over SAM supply), for every user.
Inside a supplying group the inputs are split over our sectors by the donor column's own pattern (GTAP's route for an
incomplete contributed table, ch.9B: the finer split from the representative table).

Valuation (ch.8 Appendix A logic): SAM uses are at purchasers' prices. A use of commodity c is split in the
proportions of c's column: basic supply (activities plus imports), transaction costs (trc) and product taxes (stax,
mtax). The basic part stays with c's group, the trc part goes to the margin groups in the proportions of the trc
column, and the tax part to TLS. One rate per commodity for every user (exports included), as GTAP's own
uniform-rate assumption where no detail is given.

Kept at the donor: the energy sectors coa, B06, pet and ely (S11 rebuilds them from volumes, as P37 ama_ex_energy);
total VA of the member table (the GDP scaling to S02 follows as for every member); final demand columns, except that
every product row is then closed on its new output the way P37 does (va_sections.close_rows). A row whose uses cannot
take the cut raises its own output to its sales (its column recipe is rebuilt; a fixed energy sector or a group
without SAM output instead scales its donor column), repeated until none is left.

Our extension, not in the GTAP text: the SAMs are not contributed GTAP tables and the year runs 2018-2023 (ratios
only are used). Labelled departure.

Value ifpri_sam_own (own_table below) replaces the donor frame: the SAM is the member's whole table and the donor only
splits the 26 groups over our sectors (ch.8 §8.3, ch.9B). Levels go to 2022 by the S02 GDP scaling and the S13 fit.
"""
import csv
import os

import numpy as np
import pandas as pd

from s05_composite import va_sections as VS

# FIXED: energy sectors kept at the donor under ifpri_nexus_sam (rebuilt from volumes in S11).
VALUES = ('off', 'ifpri_nexus_sam', 'ifpri_sam_own')
FIXED = ('coa', 'B06', 'pet', 'ely')
# beta v6 review §24 (ifpri_sam_own): the refining and power columns keep the donor's recipe (inputs by sector, product
# taxes and VA per unit of output), as ifpri_nexus_sam keeps its FIXED columns, because S11 rebuilds their fuel cells
# from volumes: the SAM's small fuel bills under its non-fuel coefficients left VA as the fit's remainder, and its
# Mining purchase into refining was split over ore, msp, fmp and stl
DONOR_RECIPE = ('pet', 'ely')
# K_CAP: largest allowed output factor of a group (1/K_CAP the smallest). (source not recorded in code)
K_CAP = 10.0

# our S05 sectors -> the 25 groups the Nexus accounts can be matched to (p33 SAM validation). Mining and Metals are
# one group: the SAMs book mined gold and copper under Mining, while HS 7108 and 7403 (BACI, S07) are nfm
GROUPS = {'AGR': ('crp',), 'FOR': ('for',), 'FSH': ('fsh',), 'MIN': ('coa', 'B06', 'ore', 'min', 'msp', 'stl', 'nfm', 'fmp'), 'FOOD': ('fbt',),
          'TEX': ('tal',), 'WOOD': ('wod', 'pap'), 'CHEM': ('pet', 'chm', 'pha', 'rpl'), 'NMM': ('nmm',),
          'MACH': ('elc', 'eeq', 'mac', 'mvh', 'shp', 'tre'), 'OMF': ('omf',), 'ELY': ('ely',),
          'WAT': ('wat',), 'CON': ('con',), 'TRD': ('trd',), 'TRN': ('rdt', 'sea', 'air', 'whs', 'pst'), 'HOS': ('hos',),
          'ICT': ('pub', 'tel', 'its'), 'FIN': ('fin',), 'RLE': ('rle',), 'BUS': ('pro', 'adm'), 'PUB': ('gov',),
          'EDU': ('edu',), 'HEA': ('hea',), 'OSV': ('art', 'ots', 'hhe')}
# NEXUS: (account name prefix, group) pairs; a name is matched by startswith(), first match wins.
NEXUS = (('Fisheries', 'FSH'), ('Forestry', 'FOR'), ('Mining', 'MIN'), ('Processed foods', 'FOOD'), ('Beverage', 'FOOD'),
         ('Textiles', 'TEX'), ('Wood and paper', 'WOOD'), ('Chemicals', 'CHEM'), ('Non-metal', 'NMM'), ('Metals', 'MIN'),
         ('Machinery', 'MACH'), ('Other manufacturing', 'OMF'), ('Electricity', 'ELY'), ('Water', 'WAT'),
         ('Construction', 'CON'), ('Wholesale', 'TRD'), ('Transportation', 'TRN'), ('Accommodation', 'HOS'),
         ('Information', 'ICT'), ('Finance', 'FIN'), ('Real estate', 'RLE'), ('Business services', 'BUS'),
         ('Public administration', 'PUB'), ('Education', 'EDU'), ('Health', 'HEA'), ('Other services', 'OSV'))
# FARM: crop and livestock activity names of the SAMs; all map to the AGR group.
FARM = ('Maize', 'Rice', 'Other cereals', 'Pulses', 'Oilseeds', 'Roots', 'Vegetables', 'Fruits and nuts', 'Sugarcane',
        'Tobacco', 'Cotton and fibres', 'Coffee, tea and cocoa', 'Other crops', 'Cattle and raw milk', 'Poultry and eggs',
        'Other livestock')
# G: the group codes in a fixed order, used as the row and column order of every group-level table.
G = tuple(GROUPS)


def members(parameter):
    return VS.members(parameter)


def nexus_group(label):
    """'Activities - Maize' / 'Commodities - Mining' -> group; raises on a line no rule covers."""
    # Text after ' - ' is the account name (e.g. 'Maize', 'Mining').
    name = label.split(' - ', 1)[1]
    for k, g in NEXUS:
        if name.startswith(k):
            return g
    if name in FARM:
        return 'AGR'
    raise ValueError(f'Nexus account {label!r} has no group')


def read_sam(path):
    """(M, labels): the square SAM (payments from column to row), indexed by account code."""
    # SAM file layout: column 0 = account label, column 1 = account code, then one column per account code.
    # The 'total' row and rows with no code are dropped.
    s = pd.read_csv(path, encoding='utf-8-sig', dtype=object)
    lab = [str(x) for x in s.iloc[:, 0].fillna('')]
    code = [str(x) for x in s.iloc[:, 1].fillna('')]
    keep = [i for i, c in enumerate(code) if c and c != 'total']
    # several files write thousands separators ('6,367.17'): strip them before the numeric parse
    M = s.iloc[keep, 2:].apply(lambda c: pd.to_numeric(c.str.replace(',', '', regex=False), errors='coerce')).fillna(0.0)
    M.index = [code[i] for i in keep]
    # Keep only columns that are also rows, then force the same order on both axes (square matrix).
    M = M[[c for c in M.columns if c in M.index]]
    if list(M.columns) != list(M.index):
        M = M.reindex(columns=M.index, fill_value=0.0)
    return M, {code[i]: lab[i] for i in keep}


def sam_groups(M, labels):
    # Steps: (1) for each commodity, split its column total Q (purchasers' prices) into basic supply (activities + imports),
    # transaction costs (margins) and product taxes; (2) value every intermediate use at basic prices with those shares
    # and sum by supplying group and using group; (3) add the margin part to the margin groups in the trc column's mix;
    # (4) product taxes on inputs go to TLS; (5) VA = factor payments plus the activity tax remainder.
    # imp_share(h) = imports of group h / (imports + domestic make of group h).
    """Group-level structure at basic prices: dict(out, va, tls, inp (H x G), imp_share (H), raw_va) as pd objects."""
    acts = [c for c in M.columns if labels[c].startswith('Activities')]
    coms = [c for c in M.index if labels[c].startswith('Commodities')]
    facs = [c for c in M.index if labels[c].startswith('Factors')]
    taxes = [c for c in M.index if labels[c].startswith('Taxes') and any(k in labels[c] for k in ('Imports', 'Sales'))]
    trc = [c for c in M.index if labels[c] == 'Transaction costs']
    row = [c for c in M.index if labels[c] == 'Rest of world']
    ag = pd.Series({a: nexus_group(labels[a]) for a in acts})
    cg = pd.Series({c: nexus_group(labels[c]) for c in coms})
    Q = M.loc[:, coms].sum(axis=0)                       # commodity column totals (supply at purchasers' prices)
    basic = M.loc[acts + row, coms].sum(axis=0)
    marg = M.loc[trc, coms].sum(axis=0) if trc else pd.Series(0.0, index=coms)
    tax = M.loc[taxes, coms].sum(axis=0) if taxes else pd.Series(0.0, index=coms)
    # sh: per commodity, the basic, margin and tax shares of its column total (0 where the total is 0).
    sh = pd.DataFrame({'basic': basic, 'marg': marg, 'tax': tax}).div(Q.replace(0, np.nan), axis=0).fillna(0.0)
    # margin services: the trc column's purchases of commodities
    tm = M.loc[coms, trc].sum(axis=1) if trc else pd.Series(0.0, index=coms)
    # tm_g: shares of the margin groups in all transaction-cost purchases.
    tm_g = tm.groupby(cg).sum()
    tm_g = tm_g / tm_g.sum() if tm_g.sum() > 0 else tm_g
    U = M.loc[coms, acts]                                # intermediate use at purchasers' prices
    # ub: basic-price intermediate use, summed to supplying group (rows) x using group (columns).
    ub = U.mul(sh['basic'], axis=0).groupby(cg).sum().T.groupby(ag).sum().T
    # um: each using group's total margin payments, then spread over margin groups by tm_g (outer product below).
    um = U.mul(sh['marg'], axis=0).sum(axis=0).groupby(ag).sum()
    inp = ub.reindex(index=G, columns=G, fill_value=0.0)
    inp = (inp + np.outer(tm_g.reindex(G, fill_value=0.0), um.reindex(G, fill_value=0.0))).clip(lower=0.0)   # ETH: a few small negative cells
    tls = U.mul(sh['tax'], axis=0).sum(axis=0).groupby(ag).sum().reindex(G, fill_value=0.0)
    va = M.loc[facs, acts].sum(axis=0).groupby(ag).sum().reindex(G, fill_value=0.0)
    out = M.loc[:, acts].sum(axis=0).groupby(ag).sum().reindex(G, fill_value=0.0)
    # the rest of the activity column is the activity (producer) tax, atax, where a SAM books one (GTM): it stays in VA,
    # signed, as other taxes on production sit in the ICIO VA row
    va = va + (out - inp.sum(axis=0) - tls - va)
    imp = M.loc[row, coms].sum(axis=0).groupby(cg).sum().reindex(G, fill_value=0.0)
    make = M.loc[acts, coms].sum(axis=0).groupby(cg).sum().reindex(G, fill_value=0.0)
    imp_share = (imp / (imp + make).replace(0, np.nan)).fillna(0.0)
    return dict(out=out, va=va, tls=tls, inp=inp, imp_share=imp_share)


def load(folder, files):
    """{iso3: sam_groups(...)} for the listed {iso3: file name}."""
    out = {}
    for c, f in sorted(files.items()):
        M, labels = read_sam(os.path.join(folder, f))
        out[c] = sam_groups(M, labels)
    return out


# read_files(): {iso3: SAM file name} from the file list table.
def read_files(path):
    with open(path, newline='') as fh:
        return {r['iso3']: r['file'] for r in csv.DictReader(fh)}


# Arguments: T the member table (changed in place); j the sector column; o_new its new output; nat the member's
# sam_groups() result; g the sector's group; sec the sector list; base_pat the donor's total use of each sector
# (a fallback pattern); o_old the donor output of column j; col_resid the donor column's rounding residual.
# Column recipe: VA = o_new * VA/output(g); TLS = o_new * TLS/output(g); inputs = the rest, split by supplying group in
# the SAM mix, inside a group by the donor column's own pattern, and between domestic and imported by imp_share.
def _column(T, j, o_new, nat, g, sec, gof, n_s, n_a, out_r, tls_r, va_r, base_pat, o_old, col_resid):
    """Rebuild sector column j for output o_new from the SAM recipe of group g; the donor column's carried rounding
    residual (costs less OUT) is kept, scaled with the output, so S05-H6 can still predict it."""
    o_g = float(nat['out'][g])
    va_r_ = float(nat['va'][g]) / o_g
    tls_r_ = float(nat['tls'][g]) / o_g
    # 1e-300 avoids a division by zero when the group buys no inputs.
    mix = nat['inp'][g] / max(float(nat['inp'][g].sum()), 1e-300)
    tot_in = o_new * max(1.0 - va_r_ - tls_r_, 0.0)
    col = np.zeros(2 * n_s)
    for h in G:
        idx = [sec.index(s) for s in GROUPS[h]]
        own = T[idx, j] + T[[n_s + i for i in idx], j]
        # Pattern inside a supplying group: the donor column's own purchases, else the donor's total use, else equal shares.
        pat = own if own.sum() > 0 else base_pat[idx]
        pat = np.clip(pat, 0.0, None)
        if pat.sum() <= 0:
            pat = np.ones(len(idx))
        v = tot_in * float(mix[h]) * pat / pat.sum()
        m = float(nat['imp_share'][h])
        col[idx] = v * (1.0 - m)
        col[[n_s + i for i in idx]] = v * m
    T[:2 * n_s, j] = col
    T[tls_r, j] = o_new * tls_r_
    T[va_r, j] = o_new * va_r_ + col_resid * (o_new / o_old if o_old > 0 else 1.0)
    T[out_r, j] = o_new


# Steps: (1) choose an output factor c(g) per group so that group VA shares follow the SAM, total VA staying the
# donor's; (2) rebuild every non-fixed sector column with the SAM recipe at the new output; (3) close each product row
# on its new output (va_sections.close_rows); (4) a row that cannot take its cut raises its output to its sales and the
# loop repeats, up to `tries` times.
def apply(T, sec, nat, n_s, n_a, final_cols, x_c, st_c, gr_c, out_c, out_r, tls_r, va_r, tries=30):
    """One member: returns (new table, info dict). T is the member table before the GDP scaling."""
    gof = {s: g for g, ss in GROUPS.items() for s in ss}
    if sorted(gof) != sorted(sec):
        raise ValueError(f'national_tables groups do not cover the S05 sectors: {sorted(set(sec) ^ set(gof))}')
    T0 = np.array(T, copy=True)
    T = np.array(T, copy=True)
    # resid: carried row residual (sales - output) of the donor table; col_resid0: carried column residual (costs - output).
    resid = VS.sales(T0, n_s, n_a, x_c, st_c, gr_c) - T0[:n_s, out_c]
    col_resid0 = T0[:va_r + 1, :n_s].sum(axis=0) - T0[out_r, :n_s]
    va = T0[va_r, :n_s]
    fixed = set(FIXED)
    whole = [g for g, ss in GROUPS.items() if all(s in fixed for s in ss)]
    # pool: donor VA less wholly fixed groups (the VA to be shared out in SAM proportions).
    pool = float(va.sum()) - sum(float(va[sec.index(s)]) for g in whole for s in GROUPS[g])
    sam_va = nat['va'].drop(whole)
    share = sam_va / sam_va.sum()
    # base_pat: donor's total use (domestic + imported, all sector columns) of each product; fallback split pattern.
    base_pat = np.clip(T0[:2 * n_s, :n_s].sum(axis=1), 0.0, None)
    base_pat = base_pat[:n_s] + base_pat[n_s:]
    c_g, info, bounded = {}, {}, []
    for g, ss in GROUPS.items():
        if g in whole:
            continue
        free = [sec.index(s) for s in ss if s not in fixed]
        fix = sum(float(va[sec.index(s)]) for s in ss if s in fixed)
        o_free = float(T0[out_r, free].sum())
        target = float(share[g]) * pool - fix
        if o_free <= 0 or float(nat['out'][g]) <= 0:
            c_g[g] = None          # no donor output or no SAM output: the donor columns stay
            info[g] = dict(donor_share=float(va[[sec.index(s) for s in ss]].sum()) / float(va.sum()), sam_share=float(share[g]), c=1.0)
            continue
        # c(g) = target VA / (SAM VA per unit of output * donor output of the free sectors), bounded to [1/K_CAP, K_CAP].
        raw = max(target, 0.0) / (float(nat['va'][g]) / float(nat['out'][g]) * o_free)
        cc = min(max(raw, 1.0 / K_CAP), K_CAP)
        if cc != raw:
            bounded.append(g)
        c_g[g] = cc
        info[g] = dict(donor_share=float(va[[sec.index(s) for s in ss]].sum()) / float(va.sum()), sam_share=float(share[g]), c=cc)
    o_new = np.array(T0[out_r, :n_s], dtype=float)
    rebuilt = [j for j, s in enumerate(sec) if s not in fixed and c_g.get(gof[s]) is not None]
    for j in rebuilt:
        o_new[j] = T0[out_r, j] * c_g[gof[sec[j]]]
    raised, scaled = [], []
    for _ in range(tries):
        for j in rebuilt:
            _column(T, j, o_new[j], nat, gof[sec[j]], sec, gof, n_s, n_a, out_r, tls_r, va_r, base_pat,
                    float(T0[out_r, j]), float(col_resid0[j]))
        # a raised row of a fixed energy sector, or of a group without SAM output, keeps the donor recipe: its
        # whole donor column (inputs, taxes, VA and the carried residual) is scaled to the new output
        for j in scaled:
            o0 = float(T0[out_r, j])
            if o0 <= 0:
                raise ValueError(f'national_tables: {sec[j]} must be raised but has no donor output to scale')
            T[:va_r + 1, j] = T0[:va_r + 1, j] * (o_new[j] / o0)
            T[out_r, j] = o_new[j]
        T[:n_s, out_c] = T[out_r, :n_s]
        # Replace any NaN or infinite cell in the product rows by 0 before closing.
        T[:n_s, :] = np.where(np.isfinite(T[:n_s, :]), T[:n_s, :], 0.0)
        Tc, to_x, open_rows = VS.close_rows(np.array(T, copy=True), resid, n_s, n_a, final_cols, x_c, st_c, gr_c, out_c)
        if not open_rows:
            T = Tc
            break
        # a row whose uses cannot take the cut: its output rises to its sales
        cur = VS.sales(T, n_s, n_a, x_c, st_c, gr_c)
        for j in open_rows:
            # Raise output to sales less residual; the factor 1.0000001 adds a tiny margin so the row can close on the next pass.
            o_new[j] = max(o_new[j], float(cur[j] - resid[j])) * 1.0000001
            if sec[j] in fixed or c_g.get(gof[sec[j]]) is None:
                if j not in scaled:
                    scaled.append(j)
            elif j not in rebuilt:
                rebuilt.append(j)
            raised.append(sec[j])
    else:
        raise ValueError(f'national_tables: rows {[sec[j] for j in open_rows]} still open after {tries} passes')
    return T, dict(groups=info, bounded=bounded, raised=sorted(set(raised)), scaled=sorted(sec[j] for j in scaled), to_x=[sec[j] for j in to_x],
                   va_before=float(va.sum()), va_after=float(T[va_r, :n_s].sum()))


# ---------------------------------------------------------------- ifpri_sam_own: the SAM as the member's own table
# GTAP's route for a contributed single-country table (ch.8 §8.3, ch.9B): the table itself is the country's, mapped to
# GTAP sectors; a representative table is used only to split a coarse account over the finer sectors, and bilateral trade
# comes from trade data (our S07). The donor is used only for those splits, the world total where the donor has none.

# FINAL: final-demand users of the group-level table: p household, g government, i investment, X exports, st stocks.
FINAL = ('p', 'g', 'i', 'X', 'st')


# Steps (all at group level): split purchases by user into basic, margin and tax parts as in sam_groups(); export and
# stock taxes go into those cells; re-exports (exports above domestic supply) are removed from exports and imports;
# imports are spread over non-export uses with one share per product group; domestic product rows are turned into
# industry rows with the make matrix (D = market shares); home consumption is added to household use.
def sam_full(M, labels):
    """Group-level table at basic prices from one SAM: dom and imp uses (H x users), tls (users), va and out (G),
    users = G (activity groups) + p, g, i, X (exports), st (change in stocks). Activity columns are the SAM's own (no
    scaling). Domestic product rows become industry rows through the make matrix's market shares (fixed product sales
    structure, the usual SUT-to-IOT step), so each industry row adds up to its activity output. The gap between a
    product's domestic supply and its domestic uses (export taxes, the SAM's own rounding, a negative margin cell) is
    booked in st, the stock column, before that step."""
    acts = [c for c in M.columns if labels[c].startswith('Activities')]
    coms = [c for c in M.index if labels[c].startswith('Commodities')]
    facs = [c for c in M.index if labels[c].startswith('Factors')]
    taxes = [c for c in M.index if labels[c].startswith('Taxes') and any(k in labels[c] for k in ('Imports', 'Sales'))]
    # taxes paid by activities that are not on products: producer (activity) taxes and taxes on factors, other taxes on
    # production as in the ICIO VA row
    ptax = [c for c in M.index if labels[c].startswith('Taxes') and any(k in labels[c] for k in ('Activity', 'Factors'))]
    trc = [c for c in M.index if labels[c] == 'Transaction costs']
    row = [c for c in M.index if labels[c] == 'Rest of world']
    hh = [c for c in M.columns if labels[c].startswith('Households')]
    gov = [c for c in M.columns if labels[c] == 'Government']
    inv = [c for c in M.columns if labels[c] == 'Savings-investment']
    stk = [c for c in M.columns if labels[c] == 'Change in stocks']
    if not (hh and gov and inv and row):
        raise ValueError('SAM lacks a household, government, savings-investment or rest-of-world account')
    ag = pd.Series({a: nexus_group(labels[a]) for a in acts})
    cg = pd.Series({c: nexus_group(labels[c]) for c in coms})
    Q = M.loc[:, coms].sum(axis=0)
    basic = M.loc[acts + row, coms].sum(axis=0)
    marg = M.loc[trc, coms].sum(axis=0) if trc else pd.Series(0.0, index=coms)
    # every tax row booked in a commodity column is a tax on that product (sales, imports, exports; TJK books a few
    # 'direct' cells there); anything else in a commodity column is an error
    ctax = [c for c in M.index if labels[c].startswith('Taxes')]
    tax = M.loc[ctax, coms].sum(axis=0)
    # Every commodity column must be fully explained by supply, margins and taxes (tolerance 1e-6 of total supply + 1).
    other = (Q - basic - marg - tax).abs()
    if float(other.max()) > 1e-6 * float(Q.sum()) + 1.0:
        raise ValueError(f'commodity column {labels[other.idxmax()]} holds a row that is not supply, margin or tax')
    sh = pd.DataFrame({'basic': basic, 'marg': marg, 'tax': tax}).div(Q.replace(0, np.nan), axis=0).fillna(0.0)
    tm = M.loc[coms, trc].sum(axis=1) if trc else pd.Series(0.0, index=coms)
    tm_neg = float(tm[tm < 0].sum())                                       # ETH: -43 m transport; left to the stock closure
    tm = tm.clip(lower=0.0)
    # the margin services the trc account buys are at purchasers' prices too: their basic part is the margin user's
    # purchase of the margin group, their product-tax part (HND, LKA: sales tax on trade services) the user's TLS
    # tm_w: weight of each commodity in transaction-cost purchases; tm_g its basic-plus-margin part by group; tm_t its tax part.
    tm_w = tm / tm.sum() if tm.sum() > 0 else tm
    tm_g = tm_w.mul(sh['basic'] + sh['marg']).groupby(cg).sum().reindex(G, fill_value=0.0)
    tm_t = float(tm_w.mul(sh['tax']).sum())
    # users: SAM accounts that make up each user column of the group table.
    users = {g: [a for a in acts if ag[a] == g] for g in G}
    users.update(p=hh, g=gov, i=inv, X=row, st=stk)
    cols = list(G) + list(FINAL)
    use = pd.DataFrame(0.0, index=G, columns=cols)
    tls = pd.Series(0.0, index=cols)
    for u in cols:
        if not users[u]:
            continue
        P_ = M.loc[coms, users[u]].sum(axis=1)                        # purchases of each commodity at purchasers' prices
        mg = float(P_.mul(sh['marg']).sum())                          # this user's transaction costs
        use[u] = P_.mul(sh['basic']).groupby(cg).sum().reindex(G, fill_value=0.0) + tm_g * mg
        tls[u] = float(P_.mul(sh['tax']).sum()) + tm_t * mg
    # export taxes have no TLS cell in the S05 layout: they stay in the export value; stocks carry no TLS either
    tls_x = tls['X']
    use['X'] = use['X'] + (tls_x * use['X'] / use['X'].sum() if use['X'].sum() > 0 else 0.0)
    tls['X'] = 0.0
    tls_st = tls['st']
    use['st'] = use['st'] + (tls_st * use['st'] / use['st'].sum() if use['st'].sum() != 0 else 0.0)
    tls['st'] = 0.0
    # Negative basic-price use is allowed only in the stock column; elsewhere a material negative stops the run, tiny ones
    # are clipped to 0.
    neg_use = float(use[list(G) + ['p', 'g', 'i', 'X']].clip(upper=0.0).sum().sum())
    if neg_use < -1e-6 * float(use.abs().sum().sum()):
        raise ValueError(f'negative basic-price use {neg_use:.3g} outside the stock column')
    use[list(G) + ['p', 'g', 'i', 'X']] = use[list(G) + ['p', 'g', 'i', 'X']].clip(lower=0.0)
    out_a = M.loc[:, acts].sum(axis=0).groupby(ag).sum().reindex(G, fill_value=0.0)
    fac = M.loc[facs, acts].sum(axis=0).groupby(ag).sum().reindex(G, fill_value=0.0)
    otp = (M.loc[ptax, acts].sum(axis=0).groupby(ag).sum().reindex(G, fill_value=0.0) if ptax
           else pd.Series(0.0, index=G))
    va = fac + otp                                  # factor payments plus other taxes on production (ICIO VA row)
    # anything else in an activity column would be an unbooked item: only rounding is accepted
    leftover = out_a - use[list(G)].sum(axis=0) - tls[list(G)] - va
    if float(leftover.abs().max()) > 1e-6 * float(out_a.sum()) + 1.0:
        raise ValueError(f'activity columns do not add up: largest gap {leftover.abs().idxmax()} {leftover.abs().max():.3g}')
    va = va + leftover
    mk = M.loc[acts, coms].groupby(ag).sum().T.groupby(cg).sum().T.reindex(index=G, columns=G, fill_value=0.0)
    make = mk.sum(axis=0)                                                   # domestic supply by product group
    imp = M.loc[row, coms].sum(axis=0).groupby(cg).sum().reindex(G, fill_value=0.0)
    out = out_a.copy()
    # exports are domestic product up to the group's domestic supply; exports above it are re-exports, dropped from
    # exports and imports alike (the S05 layout, like GTAP, has no imports into exports). Imports then serve the other
    # uses with one share per product group (GTAP's proportionality)
    x_dom = np.minimum(use['X'], make)
    reexp = use['X'] - x_dom
    non_x = use[list(G) + ['p', 'g', 'i', 'st']].sum(axis=1)
    # m(h) = (imports - re-exports) / non-export use of group h, bounded to [0, 1].
    m = ((imp - reexp).clip(lower=0.0) / non_x.where(non_x > 0)).fillna(0.0).clip(0.0, 1.0)
    dom = use.copy()
    impu = use.copy() * 0.0
    for u in list(G) + ['p', 'g', 'i', 'st']:
        impu[u] = use[u] * m
        dom[u] = use[u] * (1.0 - m)
    dom['X'] = x_dom
    reexports = float(reexp.sum())
    # st_gap: product supply not matched by domestic uses goes to the stock column.
    st_gap = make - dom.sum(axis=1)                                         # product supply less domestic uses
    dom['st'] = dom['st'] + st_gap
    # product rows -> industry rows by the market shares D[g, h] = make[g, h] / make[h]
    D = mk.div(make.replace(0, np.nan), axis=1).fillna(0.0)
    dom = pd.DataFrame(D.to_numpy() @ dom.to_numpy(), index=G, columns=dom.columns)
    # home consumption: activities sell straight to households at producer prices (IFPRI SAMs book it activity -> hh)
    hc = M.loc[acts, hh].sum(axis=1).groupby(ag).sum().reindex(G, fill_value=0.0)
    dom['p'] = dom['p'] + hc
    # After the make step, any remaining row gap (a product no activity makes) is put in the stock column.
    dom['st'] = dom['st'] + (out - dom.sum(axis=1))                         # a product nobody makes: rounding only
    return dict(dom=dom, imp=impu, tls=tls, va=va, out=out, m=m, make=make, imports=imp,
                va_share=(va / va.sum()), gdp=float(va.sum() + tls.sum()),
                st_gap=float(st_gap.abs().sum()), tm_neg=tm_neg, prod_tax=float(otp.sum()), reexports=reexports,
                home=float(hc.sum()))


# load_full(): {iso3: sam_full(...)} for the listed {iso3: file name}.
def load_full(folder, files):
    out = {}
    for c, f in sorted(files.items()):
        M, labels = read_sam(os.path.join(folder, f))
        out[c] = sam_full(M, labels)
    return out


# RAS: alternately scale rows and columns of the seed to the targets; tol is relative to the largest row target.
# Raises ValueError if it does not converge within iters rounds.
def _ras(seed, row_t, col_t, iters=20000, tol=1e-11):
    """Biproportional fit of a non-negative seed to row and column targets with equal sums."""
    A = np.array(seed, dtype=float)
    for _ in range(iters):
        rs = A.sum(axis=1)
        A *= np.divide(row_t, rs, out=np.zeros_like(rs), where=rs > 0)[:, None]
        cs = A.sum(axis=0)
        A *= np.divide(col_t, cs, out=np.zeros_like(cs), where=cs > 0)[None, :]
        if np.abs(A.sum(axis=1) - row_t).max() <= tol * max(1.0, float(np.abs(row_t).max())):
            break
    else:
        raise ValueError(f'RAS did not converge in {iters} rounds (largest row gap '
                         f'{float(np.abs(A.sum(axis=1) - row_t).max()):.4g})')
    return A


# Commodities of the energy volume table that make up each energy sector's production.
ENERGY_PROD = {'coa': ('coal',), 'B06': ('crude', 'gas'), 'pet': ('refined',)}


def zero_production(volumes, code):
    """Energy sectors with no measured 2022 production for this member (PREP volumes_2022.csv, production rows): coa,
    B06 (crude and gas) and pet with every listed commodity at 0. A missing value is not a zero."""
    v = volumes[(volumes['region'] == code) & (volumes['flow'] == 'production')].set_index('commodity')['value']
    out = set()
    for s_, coms in ENERGY_PROD.items():
        vals = [v.get(c) for c in coms]
        if all(x is not None and np.isfinite(x) and x == 0.0 for x in vals):
            out.add(s_)
    return out


def baci_exports(baci_path, codes_path, concord_path, members):
    """{iso3: pd.Series(sector -> 2022 goods exports, kUSD)} from BACI HS22 2022, mapped with the S01 HS22 concordance."""
    # BACI country numbers -> ISO3 for the members only.
    cc = pd.read_csv(codes_path, dtype={'country_code': int})
    num = {int(r.country_code): r.country_iso3 for r in cc.itertuples() if r.country_iso3 in members}
    con = pd.read_csv(concord_path, dtype={'hs22': str})
    con['hs22'] = con['hs22'].str.zfill(6)
    # The S01 concordance has final sectors 'oil' and 'gas'; at S05 both sit in B06.
    con['sector'] = con['sector'].replace({'oil': 'B06', 'gas': 'B06'})    # S01 names the final sectors; S05 has B06
    out = {}
    # BACI is read in chunks of 4 million rows; i = exporter number, k = HS6 code, v = value (thousand USD).
    for ch in pd.read_csv(baci_path, usecols=['i', 'k', 'v'], dtype={'i': int, 'k': str, 'v': float}, chunksize=4_000_000):
        ch = ch[ch['i'].isin(num)]
        if ch.empty:
            continue
        # Each HS22 code can map to several sectors with a 'share'; the value is split by that share.
        ch = ch.assign(k=ch['k'].str.zfill(6)).merge(con[['hs22', 'sector', 'share']], left_on='k', right_on='hs22')
        ch['val'] = ch['v'] * ch['share']
        for c, x in ch.groupby('i'):
            s_ = x.groupby('sector')['val'].sum()
            out[num[c]] = out[num[c]].add(s_, fill_value=0.0) if num[c] in out else s_
    return out


def baci_imports(baci_path, codes_path, concord_path, members):
    """{iso3: pd.Series(sector -> 2022 goods imports, kUSD, FOB as BACI reports)} from BACI HS22 2022 (importer j)."""
    cc = pd.read_csv(codes_path, dtype={'country_code': int})
    num = {int(r.country_code): r.country_iso3 for r in cc.itertuples() if r.country_iso3 in members}
    con = pd.read_csv(concord_path, dtype={'hs22': str})
    con['hs22'] = con['hs22'].str.zfill(6)
    con['sector'] = con['sector'].replace({'oil': 'B06', 'gas': 'B06'})
    out = {}
    for ch in pd.read_csv(baci_path, usecols=['j', 'k', 'v'], dtype={'j': int, 'k': str, 'v': float}, chunksize=4_000_000):
        ch = ch[ch['j'].isin(num)]
        if ch.empty:
            continue
        ch = ch.assign(k=ch['k'].str.zfill(6)).merge(con[['hs22', 'sector', 'share']], left_on='k', right_on='hs22')
        ch['val'] = ch['v'] * ch['share']
        for c, x in ch.groupby('j'):
            s_ = x.groupby('sector')['val'].sum()
            out[num[c]] = out[num[c]].add(s_, fill_value=0.0) if num[c] in out else s_
    return out


# BaTIS codes that S09 splits over several sectors (TiSMoS); here each sits on its main sector, as only the split inside
# a SAM group uses them. SDA business travel is household-type consumption of the host; it sits on hos.
BATIS_MAIN = {'SC1': 'sea', 'SC2': 'air', 'SC3': 'rdt', 'SDA': 'hos', 'SDB': 'hos', 'SJ3': 'adm', 'SK2': 'ots'}


def batis_services(ebops_path, concord_path, members):
    """({iso3: exports by sector}, {iso3: imports by sector}), USD million, from the OECD-WTO BaTIS 2022 file S09 reads
    (exports to W; imports = the partners' exports to the member, aggregate reporters such as EU27_2020 or OECD left
    out with S09's own list, s09_services.load_maps), leaves by the S01 EBOPS concordance."""
    import s09_services as S09
    # Element 7 of S09's load_maps() is the list of aggregate reporters (e.g. EU27_2020) to leave out.
    aggregates = S09.load_maps()[7]
    con = pd.read_csv(concord_path)
    # sec_of: BaTIS leaf code -> sector for the leaf rows of the concordance, plus the multi-sector codes on their main sector.
    sec_of = {r.code: r.sectors for r in con.itertuples() if r.role == 'leaf' and r.level == 'batis'}
    sec_of.update(BATIS_MAIN)
    xs, ms = {}, {}
    cols = ['REF_AREA', 'COUNTERPART_AREA', 'TRADE_FLOW', 'SERVICE', 'OBS_VALUE']
    for ch in pd.read_csv(ebops_path, usecols=cols, dtype=str, chunksize=2_000_000):
        ch = ch[(ch['TRADE_FLOW'] == 'X') & ch['SERVICE'].isin(sec_of)]
        ch = ch.assign(v=pd.to_numeric(ch['OBS_VALUE'], errors='coerce').fillna(0.0), sector=ch['SERVICE'].map(sec_of))
        # Exports: the member reports exports to the world ('W'). Imports: every single-country partner's exports to the member.
        ex = ch[ch['REF_AREA'].isin(members) & (ch['COUNTERPART_AREA'] == 'W')]
        im = ch[ch['COUNTERPART_AREA'].isin(members) & ~ch['REF_AREA'].isin(('W', 'WXD')) & ~ch['REF_AREA'].isin(aggregates)]
        for d, x, key in ((xs, ex, 'REF_AREA'), (ms, im, 'COUNTERPART_AREA')):
            for c, y in x.groupby(key):
                s_ = y.groupby('sector')['v'].sum()
                d[c] = d[c].add(s_, fill_value=0.0) if c in d else s_
    return xs, ms


def freight_on_imports(ebops_path, tismos_path, concord_path, members, side='imports'):
    """{iso3: dict(freight={mode: USD m}, gross={sector: USD m}, leaves={sector: USD m})}: the member's BaTIS transport
    imports (SC1 sea, SC2 air, SC3 road) split by S09's own function (s09_services: the exporter region's TiSMoS leaf
    shares by choose_shares, the leaves by apply_shares, each leaf on its TiSMoS sector): the freight leaf (FREIGHT_LEAF)
    is removed, as GTAP carries it inside the CIF value of the goods; gross is what batis_services booked on the main
    sector (BATIS_MAIN); a flow S09 cannot split is dropped, as S09 drops it. side='exports' splits the member's own
    transport exports (to W) the same way, by its own region's shares."""
    tismos_sector = {r.code: r.sectors for r in pd.read_csv(concord_path).itertuples() if r.level == 'tismos'}
    import s09_services as S09
    (iso_to_region, _st, regions, _mem, iso_geo, alias_iso, tismos_alias, aggregates, tismos_agg, _w,
     region_isos) = S09.load_maps()
    by_iso, world, _seen, _unm = S09.load_tismos(tismos_path, tismos_alias, tismos_agg, lambda *_: None)
    # mode_of: BaTIS transport parent code (SC1, SC2, SC3) -> transport mode.
    mode_of = {parent: mode for mode, (parent, _leaf) in S09.FREIGHT_LEAF.items()}
    # shares: cache of the TiSMoS leaf shares per (exporting region, parent code).
    shares = {}
    out = {}
    cols = ['REF_AREA', 'COUNTERPART_AREA', 'TRADE_FLOW', 'SERVICE', 'OBS_VALUE']
    for ch in pd.read_csv(ebops_path, usecols=cols, dtype=str, chunksize=2_000_000):
        ch = ch[(ch['TRADE_FLOW'] == 'X') & ch['SERVICE'].isin(mode_of)]
        ch = (ch[ch['REF_AREA'].isin(members) & (ch['COUNTERPART_AREA'] == 'W')] if side == 'exports' else
              ch[ch['COUNTERPART_AREA'].isin(members) & ~ch['REF_AREA'].isin(('W', 'WXD')) & ~ch['REF_AREA'].isin(aggregates)])
        key = 'REF_AREA' if side == 'exports' else 'COUNTERPART_AREA'
        for r in ch.itertuples(index=False):
            val = float(pd.to_numeric(r.OBS_VALUE, errors='coerce') or 0.0)
            exp = S09.region_of(r.REF_AREA, iso_to_region, alias_iso)
            if not exp or val == 0.0:
                continue
            parent = r.SERVICE
            if (exp, parent) not in shares:
                geos = [g for g in (regions.get(exp, {}).get('gtap_geo') or '').split('+') if g]
                own, any_row = S09.region_tismos(exp, region_isos, by_iso)
                shares[(exp, parent)] = S09.choose_shares(exp, parent, S09.SPLIT_LEAVES[parent], own, any_row, geos,
                                                          iso_geo, by_iso, world)[0]
            d = out.setdefault(getattr(r, key), dict(freight={}, gross={}, leaves={}))
            d['gross'][BATIS_MAIN[parent]] = d['gross'].get(BATIS_MAIN[parent], 0.0) + val
            # No shares: S09 cannot split this flow; only its gross value is recorded (it is dropped, as in S09).
            sh = shares[(exp, parent)]
            if not sh:
                continue
            mode = mode_of[parent]
            for leaf, part in S09.apply_shares(val, S09.SPLIT_LEAVES[parent], sh).items():
                if leaf == S09.FREIGHT_LEAF[mode][1]:
                    d['freight'][mode] = d['freight'].get(mode, 0.0) + part
                else:
                    d['leaves'][tismos_sector[leaf]] = d['leaves'].get(tismos_sector[leaf], 0.0) + part
    return out


def measured_imports(goods, services, freight):
    """The member's 2022 imports by sector, USD million, as the later stages hold them: goods at CIF (BACI, with the
    freight S09 takes out of the transport services added in proportion to the goods by value, not by route), transport services by S09's
    leaves net of that freight (freight = freight_on_imports for the member)."""
    # All inputs in USD million (S05 converts the BACI thousand-USD values before the call). Steps: take the gross transport value off its main
    # sector, add back the non-freight leaves on their sectors, and add the freight to goods in proportion to goods values
    # (goods become CIF).
    goods = goods.clip(lower=0.0)
    freight = freight or dict(freight={}, gross={}, leaves={})
    f = sum(freight['freight'].values())
    s_ = services.copy()
    for k, v in freight['gross'].items():
        s_[k] = float(s_.get(k, 0.0)) - v
    for k, v in freight['leaves'].items():
        s_[k] = float(s_.get(k, 0.0)) + v
    g_ = goods * (1.0 + f / goods.sum()) if goods.sum() > 0 else goods
    return g_.add(s_.clip(lower=0.0), fill_value=0.0)


def measured_exports(goods, services, split):
    """The member's 2022 exports by sector, USD million: goods (BACI), transport services by S09's leaves of its own
    TiSMoS shares (split = freight_on_imports(..., side='exports') for the member), the freight leaf on its mode
    (S01 concordance: SC12 sea, SC22 air, SC32 rdt), which supplies it to the margin pool (VST, S08) rather than as a
    services export (S09)."""
    split = split or dict(freight={}, gross={}, leaves={})
    # Exports: gross transport off its main sector; non-freight leaves and the freight leaf back on their own sectors.
    s_ = services.copy()
    for k, v in split['gross'].items():
        s_[k] = float(s_.get(k, 0.0)) - v
    for k, v in list(split['leaves'].items()) + list(split['freight'].items()):
        s_[k] = float(s_.get(k, 0.0)) + v
    return goods.add(s_.clip(lower=0.0), fill_value=0.0)


def group_imports(nat, imports, gof):
    """Rule 1 for imports across groups: the SAM's imports (one share per product group in each use, GTAP's
    proportionality) refitted by RAS so that each group's total follows the member's measured 2022 imports
    (measured_imports), with each user's total imports, and so its total use, unchanged. The stock column stays."""
    # RAS on the import cells of the current-use columns (groups plus p, g, i): rows to the measured group totals
    # (rescaled to the SAM's total imports), columns to each user's SAM import total. A tiny share of total use (1e-9) is
    # added to the seed so a group with measured imports but no SAM imports can receive some.
    imp_g = nat['imp']
    use_g = nat['dom'] + imp_g
    cu = list(G) + ['p', 'g', 'i']
    mg = pd.Series({h: float(sum(imports.get(s, 0.0) for s, g in gof.items() if g == h)) for h in G})
    seed = imp_g[cu].to_numpy().clip(min=0.0) + 1e-9 * use_g[cu].to_numpy().clip(min=0.0)
    # Groups with no seed at all cannot take imports; their measured target is set to 0.
    live = seed.sum(axis=1) > 0
    mg = mg.where(live, 0.0)
    tot = float(imp_g[cu].to_numpy().sum())
    if mg.sum() <= 0 or tot <= 0:
        return nat, None
    row_t = tot * mg.to_numpy() / mg.sum()
    col_t = imp_g[cu].to_numpy().sum(axis=0)
    seed[row_t == 0, :] = 0.0
    try:
        A = _ras(seed, row_t, col_t)
        shift = None
    except ValueError:
        # 2024 build (Mali): a user that buys only a few groups (government: services) can hold no more imports than
        # the measured imports of those groups, so the fit has no solution. Cap each such user's import total at what
        # its groups can supply (iterated, since the group targets scale with the total), and move the rest of its SAM
        # imports to domestic purchases of the same groups in its import mix, so its total use is unchanged.
        live_s = seed > 0
        cap = col_t.copy()
        for _ in range(200):
            rt = cap.sum() * mg.to_numpy() / mg.sum()
            # 0.98: a user capped exactly at its groups' supply leaves the RAS converging only in the limit
            new_cap = np.minimum(col_t, 0.98 * np.array([rt[live_s[:, j]].sum() for j in range(len(cu))]))
            if np.allclose(new_cap, cap, rtol=0, atol=1e-9):
                break
            cap = new_cap
        shift = col_t - cap
        row_t = cap.sum() * mg.to_numpy() / mg.sum()
        A = _ras(seed, row_t, cap)
    new = imp_g.copy()
    new[cu] = A
    # moved: change in each group's total imports caused by the refit.
    moved = pd.Series(A.sum(axis=1) - imp_g[cu].to_numpy().sum(axis=1), index=G)
    if shift is not None and shift.max() > 0:
        dom = nat['dom'].copy()
        old = imp_g[cu].to_numpy()
        for j, h in enumerate(cu):
            # The capped part of a user's SAM imports becomes domestic purchases of the same groups, in its import mix.
            if shift[j] > 0:
                w = old[:, j].clip(min=0.0)
                dom[h] = dom[h].to_numpy() + shift[j] * w / w.sum()
        nat = dict(nat, imp=new, dom=dom, import_cap={h: float(shift[j]) for j, h in enumerate(cu) if shift[j] > 0})
    else:
        nat = dict(nat, imp=new)
    return nat, moved


TJ_PER_KT_CRUDE = 41.868     # IEA conversion, 1 toe = 41.868 GJ; crude kt to TJ for the B06 (crude + gas) share


# Arguments: ref the donor table; i_ the sector indices of group h; cols_j the using columns; n_s sector count;
# dr_cols the DONOR_RECIPE sector indices; tgt and imp_t the domestic and imported purchase targets per column;
# row_t the domestic sales left to place in each sector of the group.
def donor_split(ref, i_, cols_j, n_s, dr_cols, tgt, imp_t, row_t):
    """v6.1 item 1: the cells of the DONOR_RECIPE columns (dr_cols, sector indices) on group i_'s rows, in the donor's
    own split inside the group. tgt / imp_t: each column's domestic / imported purchase of the group (cols_j order);
    row_t: the group's domestic sales to the columns. A domestic cell above its sector's remaining sales is imported in
    that column (a hydro member buys the donor's coal from abroad); the domestic total it no longer takes is returned as
    'over'. Inside S05 the group's imports therefore run above the SAM's measured imports by 'over' (the overflow is
    imported in the power/refining column); the later trade stages (S07 onward) restore the measured import totals, so
    this is expected (reviewer, 1 Nov 2026). Returns ({'cells', 'over'}, imported cells, positions of the columns in
    cols_j); no columns: ({...0}, 0, [])."""
    dr_k = [k_ for k_, j in enumerate(cols_j) if j in dr_cols and tgt[k_] + imp_t[k_] > 0]
    cells = np.zeros((len(i_), len(cols_j)))
    cells_m = np.zeros((len(i_), len(cols_j)))
    over = 0.0
    # room: domestic sales still available in each sector; each donor-recipe column takes from it in turn.
    room = np.clip(np.asarray(row_t, dtype=float), 0.0, None).copy()
    for k_ in list(dr_k):
        j = cols_j[k_]
        wd = np.clip(ref[i_, j], 0.0, None)
        wm = np.clip(ref[[n_s + i for i in i_], j], 0.0, None)
        if wd.sum() <= 0 and wm.sum() <= 0:
            dr_k.remove(k_)                      # the donor buys nothing of this group: the column stays in the RAS
            continue
        # Donor split inside the group (domestic weights wd, imported weights wm); each falls back to the other.
        wd = wd / wd.sum() if wd.sum() > 0 else wm / wm.sum()
        wm = wm / wm.sum() if wm.sum() > 0 else wd
        d = tgt[k_] * wd
        # o: the part of the domestic purchase above the sector's remaining room; it is imported instead.
        o = np.clip(d - room, 0.0, None)
        d = d - o
        room = room - d
        cells[:, k_] = d
        cells_m[:, k_] = imp_t[k_] * wm + o
        over += float(o.sum())
    return {'cells': cells, 'over': over}, cells_m, dr_k


def own_use_shares(unsd_own):
    """{iso3: {sector: share}} of energy-industry own use (plus losses for coal, crude and products; not for power, as
    S11's default rule) in production, UNSD 2022 (s11_energy.sources.unsd_own_use_2022), as S11 computes it for S13."""
    out = {}
    # put(): own use / production, bounded to [0, 1]; skipped when production is not positive.
    def put(iso, s_, own, prod):
        if prod > 0:
            out.setdefault(iso, {})[s_] = min(max(own / prod, 0.0), 1.0)
    for g, s_ in (('coa', 'coa'), ('pet', 'pet')):
        for iso, d in unsd_own.get(g, {}).items():
            put(iso, s_, d['own'] + d['losses'], d['production'])
    for iso, d in unsd_own.get('ely', {}).items():
        put(iso, 'ely', d['own'], d['production'])
    # B06 combines crude (kt, converted to TJ with TJ_PER_KT_CRUDE) and gas (TJ) before the share is taken.
    for iso in set(unsd_own.get('oil', {})) | set(unsd_own.get('gas', {})):
        o = unsd_own.get('oil', {}).get(iso, dict(own=0.0, losses=0.0, production=0.0))
        g_ = unsd_own.get('gas', {}).get(iso, dict(own=0.0, losses=0.0, production=0.0))
        put(iso, 'B06', (o['own'] + o['losses']) * TJ_PER_KT_CRUDE + g_['own'],
            o['production'] * TJ_PER_KT_CRUDE + g_['production'])
    return out


# Arguments: nat = sam_full() result; ref = the donor table (S05 layout); world_out = world output by sector (fallback
# split); sec the sector list; agents the final-demand agent codes in column order; X_C..VA_R the S05 layout indices;
# n_rows, n_cols the table shape; exports, imports measured 2022 trade by sector; zero_prod energy sectors without
# production; macro the 2022 aggregate shares of GDP; own_use the UNSD own-use shares.
def own_table(nat, ref, world_out, sec, n_s, n_a, agents, X_C, ST_C, GR_C, OUT_C, OUT_R, TLS_R, VA_R, n_rows, n_cols,
              exports=None, zero_prod=(), macro=None, imports=None, own_use=None):
    """The member's S05 table built from its SAM (nat = sam_full(...)). One principle (GTAP 12 ch.8, a contributed table
    is fitted to the base-year data): the prior is consistent with the 2022 data the later stages hold. The same steps
    for every member:
      1. measured trade first: a group's exports are split over our sectors by the member's 2022 exports (exports =
         pd.Series by sector: BACI goods as S07, BaTIS services as S09), its imports by the member's 2022 imports
         (imports = measured_imports: goods at CIF, services net of the freight S09 removes), both across the groups
         (group_imports, each user's total use unchanged) and inside each group; the donor (ref, the member's donor table) splits only what has no measurement: the
         domestic sales and the input recipes inside a group; world output where the donor has none. Energy sectors with
         no measured production (zero_prod, from the energy volumes) get no output;
      2. each group's column block (its SAM inputs by supplier and VA) is fitted to those sector outputs by RAS on the
         donor's coefficients; the group's product taxes are spread over its sectors by their intermediate inputs; an energy
         sector's purchase of its own output is at the UNSD 2022 own-use share S11 holds (own_use = {sector: share}),
         the difference netted out of its row and column;
      3. the year update (ch.8, a contributed table of another year): the table keeps the SAM's coefficients and the
         composition of each final-demand column and is brought to the 2022 aggregates the later stages hold: C, G and
         I at the S02 mix and the level S13 closes them to (S02 times one factor so that GDP holds with the 2022 trade),
         exports and imports at the 2022 trade (macro = shares of GDP); output follows by the Leontief inverse.
    Returns (T, info). Columns add up to OUT and rows to OUT exactly (no carried residual)."""
    gof = {s: g for g, ss in GROUPS.items() for s in ss}
    if sorted(gof) != sorted(sec):
        raise ValueError(f'national_tables groups do not cover the S05 sectors: {sorted(set(sec) ^ set(gof))}')
    # idx: group -> its sector indices; zp: True for energy sectors with no measured production.
    idx = {g: [sec.index(s) for s in GROUPS[g]] for g in G}
    zp = np.array([s in set(zero_prod) for s in sec])
    # Donor reference vectors: output, exports and total use (domestic + imported) by column, negative cells set to 0.
    ref_out = np.clip(ref[OUT_R, :n_s], 0.0, None)
    ref_x = np.clip(ref[:n_s, X_C], 0.0, None)
    ref_in = np.clip(ref[:n_s, :] + ref[n_s:2 * n_s, :], 0.0, None)     # donor use of each sector (dom + imp) by column
    # bx, bm: measured 2022 exports and imports by sector (0 when not given).
    bx = np.array([float(exports.get(s, 0.0)) if exports is not None else 0.0 for s in sec])
    bm = np.array([float(imports.get(s, 0.0)) if imports is not None else 0.0 for s in sec])
    src = {}

    def shares(h, *cands):
        """first candidate weight vector over group h's sectors with a positive sum, energy without production removed"""
        i_ = idx[h]
        live = ~zp[i_]
        if not live.any():
            live = np.ones(len(i_), dtype=bool)
        for name, w in cands + (('world', world_out), ('equal', np.ones(n_s))):
            w = np.clip(np.asarray(w, dtype=float)[i_], 0.0, None) * live
            if w.sum() > 0:
                return w / w.sum(), name
        raise ValueError(f'group {h} cannot be split')

    # beta v6 review §28c: the SAM's Mining activity is integrated (mine and smelter as one account, no internal ore sale),
    # so rule 1 below gives the measured cathode and gold exports to nfm and the mine-to-smelter sale is lost. The MIN group
    # is grossed up by that sale first: the donor's domestic ore-into-nfm coefficient times nfm's rule-1 output, booked as
    # MIN's purchase of its own output (row and column alike, so the SAM stays balanced); rule 2 then puts it on ore -> nfm
    gross = 0.0
    k_ore, k_nfm = sec.index('ore'), sec.index('nfm')
    # c_on: the donor's domestic ore input per unit of nfm output.
    c_on = float(ref[k_ore, k_nfm]) / float(ref_out[k_nfm]) if ref_out[k_nfm] > 0 and ref[k_ore, k_nfm] > 0 else 0.0
    if c_on > 0 and float(nat['out']['MIN']) > 0:
        i_ = idx['MIN']
        dom0 = nat['dom']
        O_g, X_g, st_g = float(nat['out']['MIN']), float(dom0.at['MIN', 'X']), float(dom0.at['MIN', 'st'])
        e, _ = shares('MIN', ('baci', bx), ('donor', ref_x), ('donor', ref_out))
        d, _ = shares('MIN', ('donor', ref_out - ref_x), ('donor', ref_out))
        # nfm output implied by rule 1 (its export share plus its domestic share of the group's other sales).
        nfm_out = X_g * e[i_.index(k_nfm)] + (O_g - X_g - st_g) * d[i_.index(k_nfm)]
        gross = max(c_on * nfm_out, 0.0)
        if gross > 0:
            nat = dict(nat)
            nat['dom'] = nat['dom'].copy()
            nat['out'] = nat['out'].copy()
            nat['dom'].at['MIN', 'MIN'] += gross
            nat['out']['MIN'] += gross
    moved_m = None
    if imports is not None:
        try:
            nat, moved_m = group_imports(nat, imports, gof)
        except ValueError as exc:
            raise ValueError(f'imports across groups: {exc}')
    dom_g, imp_g = nat['dom'], nat['imp']
    use_g = dom_g + imp_g
    T = np.zeros((n_rows, n_cols))
    out = np.zeros(n_s)
    xs = np.zeros(n_s)
    om, stw = {}, {}
    free_s = np.array([s not in FIXED for s in sec])
    # rule 1: sector exports and domestic sales (excluding the stock change), then the group's stock change in
    # proportion to those sales on its non-energy sectors, then outputs
    for g in G:
        i_ = idx[g]
        O_g, X_g, st_g = float(nat['out'][g]), float(dom_g.at[g, 'X']), float(dom_g.at[g, 'st'])
        e, e_src = shares(g, ('baci', bx), ('donor', ref_x), ('donor', ref_out))
        d, d_src = shares(g, ('donor', ref_out - ref_x), ('donor', ref_out))
        # Rule 1 in maths: out(s) = X_g * e(s) + (O_g - X_g - st_g) * d(s) + st_g * w(s), with e the export split, d the
        # domestic split and w the stock split (non-energy sectors first).
        xs[i_] = X_g * e
        base = xs[i_] + (O_g - X_g - st_g) * d
        w = base * free_s[i_] if (base * free_s[i_]).sum() > 0 else base
        stw[g] = w / w.sum() if w.sum() > 0 else d
        out[i_] = base + st_g * stw[g]
        if (out[i_] < -1e-9 * max(1.0, abs(O_g))).any():
            raise ValueError(f'group {g}: a stock draw-down larger than the non-energy sales')
        om[g] = out[i_] / out[i_].sum() if out[i_].sum() > 0 else d
        src[g] = f'exports {e_src}, domestic {d_src}'
    # rule 2: each group's column block fitted to its sector outputs; TLS (signed) at the group's SAM rate
    col_in = np.zeros((len(G), n_s))
    donor_cols = []
    pooled_groups = []
    for g in G:
        j_all = idx[g]
        if out[j_all].sum() <= 0:
            continue
        # a DONOR_RECIPE column: the donor column scaled to the sector's output; the group's SAM block, less it, goes to the rest
        # dr: DONOR_RECIPE sectors of this group with output in both the member and the donor.
        dr = [k for k in j_all if sec[k] in DONOR_RECIPE and out[k] > 0 and ref_out[k] > 0]
        dr_in = np.zeros(len(G) + 1)
        dr_tls = 0.0
        # beta v6 review §33-34: the product taxes on its inputs at the SAM group's rate (the donor's can be far off: XNF ely
        # 84% of output), the donor's VA per unit of output, and its inputs (by supplying group, the donor's mix) scaled so
        # that inputs + taxes + VA = output
        tls_g = float(nat['tls'][g]) / float(nat['out'][g]) if float(nat['out'][g]) > 0 else 0.0
        for k in dr:
            # sc: output scale from donor to member for this column.
            sc = out[k] / ref_out[k]
            col_in[:, k] = [float(ref_in[idx[h], k].sum()) * sc for h in G]
            T[TLS_R, k] = tls_g * out[k]
            # VA per unit of output as the donor's, capped so that VA plus TLS does not exceed output.
            T[VA_R, k] = min(max(float(ref[VA_R, k]), 0.0) * sc, max(out[k] - T[TLS_R, k], 0.0))
            room_in = max(out[k] - T[TLS_R, k] - T[VA_R, k], 0.0)
            # Inputs scaled so that inputs + TLS + VA = output.
            col_in[:, k] *= room_in / col_in[:, k].sum() if col_in[:, k].sum() > 0 else 0.0
            dr_in += np.append(col_in[:, k], T[VA_R, k])
            dr_tls += T[TLS_R, k]
            donor_cols.append(sec[k])
        j_ = [k for k in j_all if k not in dr]
        if not j_ or out[j_].sum() <= 0:
            continue
        # coef(r): a row of donor values per unit of donor output for the group's other sectors (0 where donor output is 0).
        coef = lambda r: np.divide(np.abs(r), ref_out[j_], out=np.zeros(len(j_)), where=ref_out[j_] > 0)
        # rows_t: the group's SAM purchases from each supplying group, then its VA (last row); donor-recipe columns taken out.
        rows_t = np.array([float(use_g.at[h, g]) for h in G] + [float(nat['va'][g])])
        rows_t = np.clip(rows_t - dr_in, 0.0, None) if dr else rows_t
        # the group's SAM product tax is a tax on its purchases: spread over its sectors by their intermediate inputs
        # (the donor recipe on these outputs), so a sector that buys nothing (hhe) carries none
        base = np.array([coef(ref_in[:, j_].sum(axis=0))[k] for k in range(len(j_))]) * out[j_]
        if rows_t[:-1].sum() > 0 and base.sum() <= 0:
            raise ValueError(f'group {g}: SAM inputs but no donor input recipe to carry its product tax')
        T[TLS_R, j_] = (float(nat['tls'][g]) - dr_tls) * (base / base.sum() if base.sum() > 0 else np.zeros(len(j_)))
        if rows_t[-1] < -1e-9 * max(1.0, float(nat['out'][g])):   # a negative group VA (none in the 18 SAMs) cannot enter the RAS
            raise ValueError(f'group {g} has negative VA')
        rows_t[-1] = max(rows_t[-1], 0.0)                              # rounding (NER MACH -1e-17)
        # RAS seed: the donor's purchases (by supplying group) and VA, per unit of donor output, times the member output.
        seed = np.vstack([np.array([coef(ref_in[idx[h]][:, j_].sum(axis=0))[k] for k in range(len(j_))]) for h in G]
                         + [coef(ref[VA_R, j_])]) * out[j_][None, :]
        # A tiny uniform term so that no cell needed by a target is exactly zero.
        seed = seed + 1e-9 * np.outer(np.ones(len(G) + 1), out[j_])
        seed[rows_t == 0, :] = 0.0
        # col_t: each sector's inputs plus VA = output - TLS.
        col_t = out[j_] - T[TLS_R, j_]
        if (col_t < 0).any():
            raise ValueError(f'group {g}: product taxes exceed output')
        if dr and rows_t.sum() > 0:
            # the group's SAM block less the donor columns, back to the rest's column totals (clipped cells, donor rounding)
            rows_t = rows_t * col_t.sum() / rows_t.sum()
        try:
            B = _ras(seed, rows_t, col_t)
        except ValueError as exc:
            raise ValueError(f'group {g} column block: {exc}; rows {rows_t.sum():.6g}, columns {col_t.sum():.6g}')
        # beta 2024: a sector left with no inputs while its group buys some (SLE 2024 MACH: the SAM block is 93% VA and the
        # donor's mvh column has no VA, so the RAS puts every input on mvh and none on elc, eeq, mac, shp, tre, which then
        # carry product tax on nothing). Redo the block with the group's pooled donor recipe for every sector, so inputs,
        # and the tax on them, follow output. Never triggered in the 2022 build.
        # only sectors whose donor recipe does buy inputs (hhe buys none by design)
        starved = (B[:-1].sum(axis=0) <= 1e-6 * out[j_]) & (out[j_] > 0) & (base > 1e-3 * out[j_])
        if starved.any() and rows_t[:-1].sum() > 0:
            pooled = seed.sum(axis=1) / out[j_].sum()
            seed = np.outer(pooled, out[j_]) + 1e-9 * np.outer(np.ones(len(G) + 1), out[j_])
            seed[rows_t == 0, :] = 0.0
            base = out[j_] * float(pooled[:-1].sum())
            T[TLS_R, j_] = (float(nat['tls'][g]) - dr_tls) * (base / base.sum())
            col_t = out[j_] - T[TLS_R, j_]
            if dr and rows_t.sum() > 0:
                rows_t = rows_t * col_t.sum() / rows_t.sum()
            try:
                B = _ras(seed, rows_t, col_t)
            except ValueError as exc:
                raise ValueError(f'group {g} column block (pooled recipe): {exc}')
            pooled_groups.append(f"{g} ({' '.join(sec[j_[i]] for i in np.flatnonzero(starved))})")
        col_in[:, j_] = B[:-1]
        T[VA_R, j_] = B[-1]
    # Output of every sector = inputs + TLS + VA (each column adds up exactly).
    out = col_in.sum(axis=0) + T[TLS_R, :n_s] + T[VA_R, :n_s]
    # rows: exports fixed by rule 1; group h's other domestic uses split over its sectors by RAS on the donor's row
    # pattern; the stock change on the non-energy sectors; imports by the donor's import pattern
    fin_cols = {'p': agents.index('p'), 'g': agents.index('g'), 'i': agents.index('i')}
    for u in ('p', 'g', 'i'):
        T[TLS_R, fin_cols[u]] = float(nat['tls'][u])
    dr_gap = np.zeros(n_s)
    split_imported = {}
    # Rows: for each supplying group h, set the domestic and imported purchase targets of every using column.
    for hi, h in enumerate(G):
        i_ = idx[h]
        m = float(nat['m'][h])
        cols_j = list(range(n_s)) + [fin_cols[u] for u in ('p', 'g', 'i')]
        tgt = np.zeros(len(cols_j))
        imp_t = np.zeros(len(cols_j))
        for k_, j in enumerate(cols_j):
            if j < n_s:
                ug = gof[sec[j]]                        # proportional import share of h in the using group, consistent with the make-matrix domestic rows
                mj = float(imp_g.at[h, ug]) / float(use_g.at[h, ug]) if float(use_g.at[h, ug]) > 0 else m
                tgt[k_], imp_t[k_] = col_in[hi, j] * (1.0 - mj), col_in[hi, j] * mj
            else:
                u = [x for x, c in fin_cols.items() if c == j][0]
                tgt[k_], imp_t[k_] = float(dom_g.at[h, u]), float(imp_g.at[h, u])
        T[i_, X_C] = xs[i_]
        free = free_s[i_].astype(float)
        sw = stw[h]
        st_k = float(dom_g.at[h, 'st']) * sw
        # row_t: domestic sales of each sector of h that go to intermediate and current final use.
        row_t = out[i_] - xs[i_] - st_k
        gap = float(row_t.sum() - tgt.sum())               # rounding of the group balance and the RAS above
        room_k = np.clip(row_t, 0.0, None)
        if donor_cols and gap > 0 and room_k.sum() > 0:
            # beta v6 review §24: the DONOR_RECIPE columns buy less of group h than the SAM block did; the unsold part is
            # split over the group's sectors by their domestic room, so no row is pushed below zero in the RAS
            gk = gap * room_k / room_k.sum()
        else:
            gk = gap * sw
        st_k = st_k + gk
        if donor_cols:
            # beta v6 review §31: held in the stock column only for the RAS below, then closed on the rows (close_rows
            # after the loop), so none of it stays a stock change
            dr_gap[i_] = gk
        row_t = out[i_] - xs[i_] - st_k
        # Seed for the row RAS: the donor's domestic cells, plus a tiny term in the group's output mix.
        seed = ref[np.ix_(i_, cols_j)].clip(min=0.0) + 1e-9 * np.outer(om[h], np.ones(len(cols_j)))
        # v6.1 item 1: a DONOR_RECIPE column buys group h's sectors in the donor's own split (domestic and imported), so
        # the row RAS cannot move its group purchase onto other members (hydro power buying the donor's coal and gas as
        # stl, msp, fmp and nfm); what a member does not produce (coal in a hydro system) is imported in that column
        fix_d, fix_m, dr_k = donor_split(ref, i_, cols_j, n_s, [sec.index(s_) for s_ in donor_cols], tgt, imp_t, row_t)
        if dr_k:
            extra = fix_d['over']
            if extra > 0:
                split_imported[h] = round(extra, 3)
            room_r = np.clip(row_t - fix_d['cells'].sum(axis=1), 0.0, None)
            if extra > 0 and room_r.sum() > 0:
                # the domestic output those columns no longer take is unsold, closed on the rows with the rest (§31)
                put = extra * room_r / room_r.sum()
                st_k = st_k + put
                dr_gap[i_] += put
                row_t = row_t - put
            tgt = tgt.copy()
            tgt[dr_k] = 0.0
            seed[:, dr_k] = 0.0
        try:
            row_r = np.clip(row_t - fix_d['cells'].sum(axis=1), 0.0, None) if dr_k else np.clip(row_t, 0.0, None)
            A = _ras(seed, row_r, tgt) if tgt.sum() > 0 else np.zeros_like(seed)
        except ValueError as exc:
            raise ValueError(f'group {h} domestic uses: {exc}; rows {row_t.round(3).tolist()}, uses {tgt.sum():.6g}')
        if dr_k:
            A = A + fix_d['cells']
        T[np.ix_(i_, cols_j)] = A
        # Stock column takes whatever closes each domestic row exactly.
        T[i_, ST_C] = out[i_] - A.sum(axis=1) - xs[i_]                 # exact row closure in the stock column
        # Imported rows: split by measured imports (RAS) where available, else by the donor's import pattern.
        seed_m = ref[np.ix_([n_s + i for i in i_], cols_j)].clip(min=0.0)
        mw = bm[i_]
        rows_m = [n_s + i for i in i_]
        imp_r = imp_t.copy()
        if dr_k:
            imp_r[dr_k] = 0.0
        if mw.sum() > 0 and imp_r.sum() > 0:       # measured 2022 imports split the group's imports over its sectors
            seed_m = seed_m + 1e-9 * np.outer(mw / mw.sum(), np.ones(len(cols_j)))
            seed_m[:, imp_r == 0.0] = 0.0
            mrow = imp_t.sum() * mw / mw.sum()
            if dr_k:
                # the measured imports less what the DONOR_RECIPE columns take in the donor's split, back to the rest's total
                mrow = np.clip(mrow - fix_m.sum(axis=1), 0.0, None)
                mrow = mrow * imp_r.sum() / mrow.sum() if mrow.sum() > 0 else imp_r.sum() * mw / mw.sum()
            try:
                T[np.ix_(rows_m, cols_j)] = _ras(seed_m, mrow, imp_r)
            except ValueError as exc:
                raise ValueError(f'group {h} imports: {exc}')
        else:
            for k_, j in enumerate(cols_j):
                if imp_r[k_] == 0.0:
                    continue
                w = seed_m[:, k_]
                w = w / w.sum() if w.sum() > 0 else om[h]
                T[rows_m, j] = imp_r[k_] * w
        for k_ in dr_k:
            T[rows_m, cols_j[k_]] = fix_m[:, k_]
        # Imported stock change is spread over the group's non-energy sectors by output mix.
        smw = om[h] * free if (om[h] * free).sum() > 0 else om[h]
        T[[n_s + i for i in i_], ST_C] = float(imp_g.at[h, 'st']) * smw / smw.sum()
    T[:n_s, OUT_C] = out
    T[OUT_R, :n_s] = out
    closed = None
    if donor_cols:
        # beta v6 review §31: the DONOR_RECIPE columns' purchases differ from the SAM block's; each product row is closed
        # on its output the way the ifpri_nexus_sam path and P37 close theirs (va_sections.close_rows): a row with unsold
        # output adds it to its final uses (exports where it has none), a row with too many sales moves the excess of its
        # domestic use and export cells to imports, users' totals unchanged. Not through the stock change
        T[:n_s, ST_C] -= dr_gap
        # beta v6 review §33: a DONOR_RECIPE sector's own unsold output is the SAM diagonal (own use) its donor column does
        # not buy: it goes back on the diagonal, where the UNSD own-use step below nets it out, not to final uses. The rest
        # of the column is scaled down by the same amount (its donor recipe per unit kept), so the column still adds up;
        # what that leaves unsold in the supplying rows is closed by close_rows below
        diag = {}
        for s_ in DONOR_RECIPE:
            k_ = sec.index(s_)
            rest = float(out[k_] - T[k_, k_])
            if dr_gap[k_] > 0 and s_ in (own_use or {}) and rest > dr_gap[k_]:
                f_ = (rest - dr_gap[k_]) / rest
                d0 = float(T[k_, k_])
                T[:VA_R + 1, k_] *= f_
                T[k_, k_] = d0 + dr_gap[k_]
                diag[s_] = round(float(dr_gap[k_]), 3)
                dr_gap[k_] = 0.0
        final_cols = [fin_cols[u] for u in ('p', 'g', 'i')] + [X_C]
        T, to_x, open_rows = VS.close_rows(T, np.zeros(n_s), n_s, n_a, final_cols, X_C, ST_C, GR_C, OUT_C)
        if open_rows:
            raise ValueError(f'rows {[sec[j] for j in open_rows]} cannot be closed on their output (close_rows)')
        closed = dict(gap_musd={sec[j]: round(float(dr_gap[j]), 3) for j in range(n_s) if abs(dr_gap[j]) >= 0.5},
                      to_exports=[sec[j] for j in to_x], to_own_use=diag)
    # energy own use: each energy sector's purchase of its own domestic output at the UNSD 2022 own-use share; the
    # difference to the SAM's diagonal is netted out of both the row and the column (output changes by it, nothing else)
    netted = {}
    # Maths: with share s and the off-diagonal output r = out - d_old, the new diagonal is d_new = s * r / (1 - s), so that
    # d_new / (r + d_new) = s. Output changes by d_new - d_old in both the row and the column.
    for s_, sh_ in (own_use or {}).items():
        k_ = sec.index(s_)
        if out[k_] <= 0:
            continue
        d_old = float(T[k_, k_])
        d_new = sh_ * (out[k_] - d_old) / (1.0 - sh_) if sh_ < 1.0 else d_old
        T[k_, k_] = d_new
        out[k_] += d_new - d_old
        T[k_, OUT_C] = T[OUT_R, k_] = out[k_]
        netted[s_] = round(d_new - d_old, 3)
    year = None
    if macro is not None:
        T, year = year_update(T, macro, n_s, n_a, agents, X_C, ST_C, OUT_C, OUT_R, TLS_R, VA_R)
    out = T[OUT_R, :n_s]
    info = dict(split=src, year=year, donor_recipe=sorted(set(donor_cols)), rows_closed=closed, donor_split_imported=split_imported, ore_to_nfm_gross_up=round(gross, 3), gdp=float(T[VA_R, :n_a].sum() + T[TLS_R, :n_a].sum()),
                va_by_group={g: float(T[VA_R, idx[g]].sum()) for g in G}, sam_va_share=nat['va_share'].to_dict(),
                zero_prod=sorted(zero_prod), own_use_netted=netted,
                imports_moved=None if moved_m is None else {h: round(float(v), 3) for h, v in moved_m.items() if abs(v) >= 0.5})
    if pooled_groups:
        info['pooled_recipe'] = pooled_groups
    if nat.get('import_cap'):   # 2024 build: users whose SAM imports exceeded what their groups' measured imports allow
        info['import_cap_to_domestic'] = {h: round(v, 3) for h, v in nat['import_cap'].items()}
    return T, info


def year_update(T, macro, n_s, n_a, agents, X_C, ST_C, OUT_C, OUT_R, TLS_R, VA_R, iters=5000, tol=1e-9):
    """ch.8: a contributed table of another year keeps its coefficients and final-demand compositions and is brought to
    the base-year aggregates the later stages hold: C, G and I at the S02 mix and the level S13 closes them to, exports
    and imports at the member's 2022 trade, all as shares of GDP (macro = dict(C, G, I, X, M); with X and M, I with
    the stock change, is the remainder; a row's domestic stock change moves with its other final sales). The final columns and
    exports are scaled (k); the import share of every use cell moves by one odds factor (lam) so that imports reach
    theirs, the cell's total use unchanged; output follows as x = (I - A_dom)^-1 f. Without X and M in macro (a member
    of a composite region, which has no S13 row) only the C:G:I mix moves, their total kept at the SAM's."""
    # Notation: At = total (domestic + imported) use coefficients, sig = import share of each intermediate cell,
    # tv and vv = TLS and VA per unit of output, Ft = total final use by user, Fs its import share,
    # fx exports, fst and mst the domestic and imported stock change.
    x0 = T[OUT_R, :n_s].copy()
    inv = np.divide(1.0, x0, out=np.zeros(n_s), where=x0 > 0)
    At = (T[:n_s, :n_s] + T[n_s:2 * n_s, :n_s]) * inv[None, :]           # total use coefficients
    sig = np.divide(T[n_s:2 * n_s, :n_s], T[:n_s, :n_s] + T[n_s:2 * n_s, :n_s], out=np.zeros((n_s, n_s)),
                    where=(T[:n_s, :n_s] + T[n_s:2 * n_s, :n_s]) > 0)
    tv = T[TLS_R, :n_s] * inv
    vv = T[VA_R, :n_s] * inv
    fc = {u: agents.index(u) for u in ('p', 'g', 'i')}
    Ft = {u: T[:n_s, c] + T[n_s:2 * n_s, c] for u, c in fc.items()}
    Fs = {u: np.divide(T[n_s:2 * n_s, c], Ft[u], out=np.zeros(n_s), where=Ft[u] > 0) for u, c in fc.items()}
    Ftls = {u: float(T[TLS_R, c]) for u, c in fc.items()}
    fx, fst, mst = T[:n_s, X_C].copy(), T[:n_s, ST_C].copy(), T[n_s:2 * n_s, ST_C].copy()
    trade = macro.get('X') is not None and macro.get('M') is not None
    tgt = {'p': macro['C'], 'g': macro['G'], 'i': macro['I']}
    if trade:
        tgt.update(X=macro['X'], M=macro['M'])
    k = {u: 1.0 for u in ('p', 'g', 'i', 'X')}
    lam = 1.0

    # odds(s, l): move a share s by odds factor l: s' = l*s / (1 - s + l*s). l = 1 leaves the share unchanged.
    def odds(s_, l_):
        return l_ * s_ / (1.0 - s_ + l_ * s_)

    fin0 = sum(Ft[u] * (1.0 - Fs[u]) for u in fc) + fx

    def stock_ratio(k, fs):
        """a row's domestic stock change moves with its other final sales, so no row's final demand turns negative"""
        fin = sum(k[u] * Ft[u] * (1.0 - fs[u]) for u in fc) + k['X'] * fx
        return np.divide(fin, fin0, out=np.full(n_s, k['i']), where=fin0 > 0)

    # solve(k, lam): output x = (I - Ad)^-1 * fd for the given final-demand factors k and import odds lam;
    # returns x, GDP (VA + TLS) and the shares of C, G, I, X and M in GDP.
    def solve(k, lam):
        sA = odds(sig, lam)
        Ad, Am = At * (1.0 - sA), At * sA
        fs = {u: odds(Fs[u], lam) for u in fc}
        st_r = stock_ratio(k, fs)
        fd = sum(k[u] * Ft[u] * (1.0 - fs[u]) for u in fc) + k['X'] * fx + st_r * fst
        x = np.linalg.solve(np.eye(n_s) - Ad, fd)
        gdp = float(vv @ x + tv @ x + sum(k[u] * Ftls[u] for u in fc) + k['i'] * T[TLS_R, ST_C])
        m = float((Am @ x).sum() + sum(k[u] * (Ft[u] * fs[u]).sum() for u in fc) + k['i'] * mst.sum())
        sh = {u: k[u] * (float(Ft[u].sum()) + Ftls[u]) / gdp for u in fc}
        sh['i'] += float(st_r @ fst + k['i'] * (mst.sum() + T[TLS_R, ST_C])) / gdp      # the stock change is investment
        sh.update(X=k['X'] * float(fx.sum()) / gdp, M=m / gdp)
        return x, gdp, sh, Ad, Am, fs
    x, gdp0, sh0, _, _, _ = solve(k, lam)
    if not trade:       # C:G:I mix only, their total kept at the SAM's (a member of a composite region: no S13 row)
        tot = {u: float(Ft[u].sum()) + Ftls[u] for u in fc}
        live = [u for u in fc if tot[u] > 0 and tgt[u] > 0]
        for u in live:
            k[u] = tgt[u] / sum(tgt[v] for v in live) * sum(tot[v] for v in live) / tot[u]
        iters = 0
        x, gdp, sh, Ad, Am, fs = solve(k, lam)
    # Fixed-point loop: scale each final column by target/actual share, move the import odds by the square root of the
    # import share ratio (a damped step), then rescale everything so GDP stays at the SAM's level.
    for _ in range(iters):
        x, gdp, sh, Ad, Am, fs = solve(k, lam)
        if trade:       # I, with the stock change, is the remainder of the 2022 aggregates
            tgt['i'] = 1.0 - tgt['p'] - tgt['g'] - tgt['X'] + tgt['M']
        if max(abs(sh[u] / tgt[u] - 1.0) for u in tgt if tgt[u] > 0 and sh[u] > 0) < tol:
            break
        for u in ('p', 'g', 'i', 'X'):
            if u in tgt and tgt[u] > 0 and sh[u] > 0:
                k[u] *= tgt[u] / sh[u]
        if trade and tgt['M'] > 0 and sh['M'] > 0:
            lam *= (tgt['M'] / sh['M']) ** 0.5
        for u in k:                                  # the level stays at the SAM's GDP
            k[u] *= gdp0 / gdp
    else:
        if iters:
            raise ValueError(f'year update did not reach the 2022 shares in {iters} rounds (shares {sh}, targets {tgt})')
    if (x < -1e-9 * max(1.0, float(np.abs(x).max()))).any():
        _j = int(np.argmin(x))
        raise ValueError(f'year update gives a negative output (sector {_j}: x {x[_j]:.4g}, was {x0[_j]:.4g}; '
                         f'factors {k}, import odds {lam:.4g})')
    x = np.clip(x, 0.0, None)
    # Rebuild the table from the solved outputs and factors.
    U = T.copy()
    U[:n_s, :n_s] = Ad * x[None, :]
    U[n_s:2 * n_s, :n_s] = Am * x[None, :]
    U[TLS_R, :n_s] = tv * x
    U[VA_R, :n_s] = vv * x
    for u, c in fc.items():
        U[:n_s, c] = k[u] * Ft[u] * (1.0 - fs[u])
        U[n_s:2 * n_s, c] = k[u] * Ft[u] * fs[u]
        U[TLS_R, c] = k[u] * Ftls[u]
    U[:n_s, X_C] = k['X'] * fx
    U[:n_s, ST_C] = stock_ratio(k, fs) * fst
    U[n_s:2 * n_s, ST_C] = k['i'] * mst
    U[TLS_R, ST_C] = k['i'] * T[TLS_R, ST_C]
    U[:n_s, OUT_C] = x
    U[OUT_R, :n_s] = x
    return U, dict(C=round(k['p'], 4), G=round(k['g'], 4), I=round(k['i'], 4), X=round(k['X'], 4),
                   import_odds=round(lam, 4), x_gdp_sam=round(sh0['X'], 4), x_gdp=round(sh['X'], 4),
                   m_gdp_sam=round(sh0['M'], 4), m_gdp=round(sh['M'], 4),
                   shares={u: round(sh[u], 4) for u in sh}, targets={u: round(tgt[u], 4) for u in tgt})
