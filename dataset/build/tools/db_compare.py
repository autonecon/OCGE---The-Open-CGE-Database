"""Deep comparison of our own data bases (decided 7 Dec 2026: 2024 and v5.6 against v5.5), from the S15 HAR files.

usage: <harpy python> tools/db_compare.py OUTDIR name1=dir1 name2=dir2 [...]
The first data base is the reference. Every measure of s16_final/gtap_compare.measures is taken on each data base with
the sectors, factors and regions as they are (the data bases share one set of codes), and compared with the reference:
  compare_long.csv.gz      every measure x item x region, value in each data base, gap in points against the reference
  region_summary.csv       per region: correlation and dissimilarity (half the sum of absolute share gaps, points) for
                           each share measure; GDP, X, M levels (USD bn) and their change
  world_summary.csv        world totals of the main flows (USD bn) per data base
  top_moves.csv            the largest material moves (weight >= 1% in either), by measure
Values are shares or rates, so a 2024 data base is compared on structure, not on levels (levels move with prices).
"""
# File overview: analysis tool run by hand (in the harpy environment); not a build stage. Reads the three S15 HAR
# files of each data base named on the command line and writes the comparison tables listed above to OUTDIR
# (plus median_by_measure.csv), printing the world totals and medians.
import os, sys
import numpy as np
import pandas as pd
from harpy import HarFileObj

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from s16_final.gtap_compare import measures  # noqa: E402

# Share measures (summarised by correlation and dissimilarity) and rate measures (summarised by a weighted mean
# absolute gap) of gtap_compare.measures.
SHARES = ['output_share', 'va_share', 'export_share', 'import_mix', 'household_budget', 'government_budget',
          'investment_budget', 'import_partner', 'factor_share_total']
RATES = ['tariff_rate', 'margin_rate', 'export_tax_rate', 'product_tax_rate', 'product_tax_rate_household',
         'product_tax_rate_firms', 'output_tax_rate', 'factor_tax_rate', 'income_tax_rate', 'va_over_output',
         'import_share_firms', 'import_share_household']


# Reads the three HAR files of one data base: numeric headers as Float64 arrays, set headers as element lists.
def load(src):
    arrays, chars = {}, {}
    for f in ('set', 'par', 'dat'):
        h = HarFileObj.loadFromDisk(os.path.join(src, f'gsdf{f}.har'))
        for name in h.getHeaderArrayNames():
            a = np.asarray(h.getHeaderArrayObj(name)['array'])
            if a.dtype.kind in 'US':
                chars[name.strip()] = [str(x).strip() for x in a.ravel()]
            else:
                arrays[name.strip()] = a.astype(np.float64)
    return arrays, chars


# Main flows by region in USD bn: GDP by expenditure, C, G, I, X (fob plus margin exports), M (cif), output, VA,
# margins on imports by importer and import duty.
def flows(D, regs):
    s = lambda a, ax: np.asarray(a, float).sum(axis=ax)
    C = s(D['VDPP'] + D['VMPP'], 0); G = s(D['VDGP'] + D['VMGP'], 0); I = s(D['VDIP'] + D['VMIP'], 0)
    X = s(D['VFOB'], (0, 2)) + s(D['VST'], 0); M = s(D['VCIF'], (0, 1))
    out = s(D['MAKB'], (0, 1)); va = s(D['EVFB'], (0, 1))
    return pd.DataFrame(dict(GDP=(C + G + I + X - M) / 1e3, C=C / 1e3, G=G / 1e3, I=I / 1e3, X=X / 1e3, M=M / 1e3,
                             output=out / 1e3, VA=va / 1e3, VTWR=s(D['VTWR'], (0, 1, 2)) / 1e3 if D['VTWR'].ndim == 4 else np.nan,
                             tariff=s(D['VMSB'] - D['VCIF'], (0, 1)) / 1e3), index=regs)


def main():
    outdir, specs = sys.argv[1], [a.split('=', 1) for a in sys.argv[2:]]
    os.makedirs(outdir, exist_ok=True)
    names = [n for n, _ in specs]
    long, fl, world = [], {}, {}
    for n, d in specs:
        D, c = load(d)
        regs = [r.upper() for r in c['REG']]
        m = measures(D, c['COMM'], c['ACTS'], c['ENDW'], regs)  # measures on the data base's own codes (no grouping)
        long.append(m.rename(columns={'value': f'value_{n}', 'weight': f'weight_{n}'}))
        fl[n] = flows(D, regs)
        world[n] = fl[n].sum().round(1)
        print(n, len(m), 'rows', len(regs), 'regions', flush=True)
    t = long[0]
    for m in long[1:]:
        t = t.merge(m, on=['measure', 'kind', 'item', 'region'], how='outer')
    ref = names[0]
    for n in names:
        t[f'value_{n}'] = t[f'value_{n}'].fillna(0.0); t[f'weight_{n}'] = t[f'weight_{n}'].fillna(0.0)  # a measure present in one data base only counts as 0 in the other
    for n in names[1:]:
        t[f'gap_{n}'] = 100 * (t[f'value_{n}'] - t[f'value_{ref}'])
    t.to_csv(os.path.join(outdir, 'compare_long.csv.gz'), index=False, float_format='%.6g')
    pd.DataFrame(world).to_csv(os.path.join(outdir, 'world_summary.csv'))
    rows = []
    for n in names[1:]:
        for (meas, r), d in t[t.measure.isin(SHARES)].groupby(['measure', 'region']):
            a, b = d[f'value_{ref}'].to_numpy(), d[f'value_{n}'].to_numpy()
            cor = np.corrcoef(a, b)[0, 1] if a.std() > 0 and b.std() > 0 else np.nan
            rows.append((n, meas, r, cor, 50 * np.abs(a - b).sum()))  # dissimilarity: half the sum of absolute share gaps, in points
        for meas in RATES:
            d = t[t.measure == meas]
            w = np.maximum(d[f'weight_{ref}'], d[f'weight_{n}'])
            g = (np.abs(d[f'gap_{n}']) * w).groupby(d.region).sum() / w.groupby(d.region).sum().clip(lower=1e-9)  # mean absolute gap weighted by the larger weight of the two data bases
            for r, v in g.items():
                rows.append((n, meas, r, np.nan, v))
    S = pd.DataFrame(rows, columns=['db', 'measure', 'region', 'corr', 'dissim_or_wgap_pts'])
    piv = S.pivot_table(index=['db', 'region'], columns='measure', values=['corr', 'dissim_or_wgap_pts'])
    piv.columns = [f'{a}:{b}' for a, b in piv.columns]
    lev = []
    for n in names[1:]:
        f = fl[n].join(fl[ref], rsuffix='_ref')
        for k in ('GDP', 'X', 'M', 'output'):
            f[f'{k}_chg_pct'] = 100 * (f[k] / f[f'{k}_ref'] - 1)
        f['db'] = n
        lev.append(f.reset_index().rename(columns={'index': 'region'}))
    lev = pd.concat(lev).set_index(['db', 'region'])
    piv.join(lev).round(4).to_csv(os.path.join(outdir, 'region_summary.csv'))
    top = []
    for n in names[1:]:
        mat = t[np.maximum(t[f'weight_{ref}'], t[f'weight_{n}']) >= 0.01].copy()  # material rows: weight at least 1% in either data base
        mat['db'] = n; mat['abs_gap'] = mat[f'gap_{n}'].abs()
        top.append(mat.sort_values('abs_gap', ascending=False).groupby('measure').head(40)
                   [['db', 'measure', 'item', 'region', f'value_{ref}', f'value_{n}', f'gap_{n}']].rename(columns={f'gap_{n}': 'gap_pts', f'value_{n}': 'value_db'}))
    pd.concat(top).round(5).to_csv(os.path.join(outdir, 'top_moves.csv'), index=False)
    med = S.groupby(['db', 'measure'])[['corr', 'dissim_or_wgap_pts']].median().round(3)
    med.to_csv(os.path.join(outdir, 'median_by_measure.csv'))
    print(pd.DataFrame(world).to_string()); print(med.to_string())


if __name__ == '__main__':
    main()
