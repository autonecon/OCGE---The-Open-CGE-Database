"""Report-only (decided 2026-11-30 09:29 UTC): Kenya and Zambia take their OECD ICIO 2026 edition 2024 tables; their IFPRI
Nexus SAMs (KEN 2023, ZMB 2021) are kept as a check. Compares shares only (the SAMs are in local currency, other years):
value added and output by the 26 SAM groups, and C, G, I, X, M as shares of GDP.
Run: python3 build/tools/compare_icio_sam_2024.py  -> docs/data_2024/step3/icio_vs_sam_KEN_ZMB_2024.csv and .md"""
# File overview: report-only script run by hand. Reads the 2024 S05 I-O table (io_s05.csv.gz), the IFPRI Nexus SAMs
# of Kenya and Zambia (through s05_composite.national_tables) and S02 macro data; writes a CSV and a Markdown
# comparison to docs/data_2024/s03_s05_2024/. Nothing here feeds the build.
import os, sys
import numpy as np
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.dirname(HERE)
ROOT = os.path.dirname(BUILD)
sys.path[:0] = [BUILD, BUILD + '/lib']
from s05_composite import national_tables as NT  # noqa: E402

CODES = ('KEN', 'ZMB')
io = pd.read_csv(ROOT + '/stages_2024/S05_composite/output/io_s05.csv.gz')
files = NT.read_files(BUILD + '/config/s05/national_tables.csv')
sam = NT.load_full(ROOT + '/data/ifpri_nexus_sams', {c: files[c] for c in CODES})
gof = {s: g for g, ss in NT.GROUPS.items() for s in ss}  # our sector -> SAM group
rows = []
s02 = pd.read_csv(ROOT + '/stages_2024/S02_macro/output/macro_country.csv').set_index('code')
for c in CODES:
    T = io[io.region == c].set_index('row')
    secs = [s for s in gof]
    va = T.loc['VA', secs].groupby(gof).sum()
    out = T.loc['OUT', secs].groupby(gof).sum()
    dom = T.loc[[r for r in T.index if r.startswith('dom_')]]
    imp = T.loc[[r for r in T.index if r.startswith('imp_')]]
    gdp = float(T.loc['VA', secs].sum() + T.loc['TLS', secs].sum() + T.loc['TLS', ['p', 'g', 'i']].sum())  # GDP at purchasers' prices: VA plus product taxes of activities and of final demand
    fin = {u: float(dom[u].sum() + imp[u].sum() + T.loc['TLS', u]) for u in ('p', 'g', 'i')}  # C, G, I at purchasers' prices
    x = float(dom['X'].sum())
    m = float(imp[secs + ['p', 'g', 'i']].sum().sum())  # imports used by activities and final demand
    icio_mac = dict(C=fin['p'] / gdp, G=fin['g'] / gdp, I=fin['i'] / gdp, X=x / gdp, M=m / gdp)
    n = sam[c]
    sg = float(n['gdp'])
    smac = dict(C=(float(n['dom']['p'].sum() + n['imp']['p'].sum() + n['tls']['p'])) / sg,
                G=(float(n['dom']['g'].sum() + n['imp']['g'].sum() + n['tls']['g'])) / sg,
                I=(float(n['dom']['i'].sum() + n['imp']['i'].sum() + n['tls']['i'] + n['dom']['st'].sum() + n['imp']['st'].sum())) / sg,  # SAM investment includes the stock change (st)
                X=float(n['dom']['X'].sum()) / sg, M=float(n['imp'].sum().sum()) / sg)
    for g in NT.G:
        rows.append(dict(iso3=c, item='VA share', group=g, icio_2024=va[g] / va.sum(), sam=float(n['va'][g] / n['va'].sum())))
    for g in NT.G:
        rows.append(dict(iso3=c, item='output share', group=g, icio_2024=out[g] / out.sum(), sam=float(n['out'][g] / n['out'].sum())))
    for k in icio_mac:
        rows.append(dict(iso3=c, item='share of GDP', group=k, icio_2024=icio_mac[k], sam=smac[k]))
df = pd.DataFrame(rows)
df['diff_pts'] = 100 * (df.icio_2024 - df.sam)
od = ROOT + '/../docs/data_2024/s03_s05_2024'
os.makedirs(od, exist_ok=True)
df.round(6).to_csv(od + '/icio_vs_sam_KEN_ZMB_2024.csv', index=False)
L = ['# Kenya and Zambia: OECD ICIO 2024 table against the IFPRI SAM (report only)', '',
     'Decision: decided 2026-11-30 09:29 UTC, OECD 2024 table used, SAM kept as a check. SAM years: '
     + ', '.join(f'{c} {files[c][1] if isinstance(files[c], tuple) else files[c]}' for c in CODES)
     + '. Shares only. Group VA half-L1 distance = half the sum of absolute share gaps.', '']
for c in CODES:
    d = df[df.iso3 == c]
    v = d[d.item == 'VA share']
    L.append(f'## {c}')
    L.append(f"VA mix distance {0.5 * (v.icio_2024 - v.sam).abs().sum():.1%}. Largest VA share gaps (points): "
             + ', '.join(f"{r.group} {r.diff_pts:+.1f}" for r in v.reindex(v.diff_pts.abs().sort_values(ascending=False).index).head(6).itertuples()))
    mm = d[d.item == 'share of GDP']
    L.append('Shares of GDP, ICIO 2024 vs SAM: ' + ', '.join(f"{r.group} {r.icio_2024:.1%} vs {r.sam:.1%}" for r in mm.itertuples()))
    w = s02.loc[c]
    L.append(f"S02 2024 (WDI): C {w.C_musd / w.GDP_musd:.1%}, G {w.G_musd / w.GDP_musd:.1%}, GFCF {w.GFCF_musd / w.GDP_musd:.1%} "
             '(GFCF excludes the stock change, which the I shares above include).')
    L.append('')
open(od + '/icio_vs_sam_KEN_ZMB_2024.md', 'w').write('\n'.join(L) + '\n')
print('\n'.join(L))
