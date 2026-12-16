"""Beta v6 D2 (national_tables ifpri_sam_own): the 2022 aggregates the own-table year update takes (GTAP 12 ch.8, a
contributed table fitted to the base-year data), as shares of GDP: C and G at the level S13 closes them to (S02 times
the one factor that holds GDP with the 2022 trade), exports and imports as S13's NX defines them (X = XFOB + VST,
M = MCIF; s13_fit/method.py), so that the remainder 1 - C - G - X + M is S13's I. I is the remainder in S05 (it also gives way to the SAM's stock column). The levels depend on trade and S02 only, not on the
S05 tables (the S13 factor moves by under 0.3% between builds), so they are read from a finished build's S13. VST is
the exception: S08 allocates margin exports by transport output, so it moves with the own tables; the file is taken
from a build with the own tables on and checked as a fixed point (VST and X move under 1% on the next build). A
member of a composite region has no S13 row; S05 then moves only its C:G:I mix to S02's.

usage: python3 build/tools/own_table_targets.py <stages dir of a finished build> <members ;-separated>"""
# File overview: helper run by hand. Reads macro_s13.csv and trade_s13.csv.gz of a finished build and prints to
# stdout, for each listed member country, C, G, I, X and M as shares of GDP plus the S13 factor and GDP (USD
# million). The output is the target file that the own-table year update in S05 reads (ifpri_sam_own).
import sys

import pandas as pd

stages, members = sys.argv[1], sys.argv[2].split(';')
m = pd.read_csv(stages + '/S13_fit/output/macro_s13.csv').set_index('region')
t = pd.read_csv(stages + '/S13_fit/output/trade_s13.csv.gz').groupby('region')[['XFOB', 'VST', 'MCIF']].sum()  # exports = goods and services fob plus margin exports; imports at cif (S13 NX definition)
t = pd.DataFrame({'X': t['XFOB'] + t['VST'], 'M': t['MCIF']})
rows = []
for c in members:
    if c not in m.index:      # a member of a composite region (RWA, SDN): S05 measures its trade itself
        continue
    g = float(m.at[c, 'GDP_musd'])
    rows.append(dict(code=c, C=m.at[c, 'C'] / g, G=m.at[c, 'G'] / g, I_s13=m.at[c, 'I'] / g, X=t.at[c, 'X'] / g,
                     M=t.at[c, 'M'] / g, s13_factor=m.at[c, 'factor'], GDP_musd=g))
pd.DataFrame(rows).round(8).to_csv(sys.stdout, index=False)
