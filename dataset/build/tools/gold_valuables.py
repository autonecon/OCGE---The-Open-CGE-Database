"""Net gold imports by region (decided 9 Dec 2026, option A: valuables to investment; s13 choice gold_valuables).

Non-monetary gold (HS 7108) bought for vaults, bars and coins has no user in the source I-O tables, so the S13 fit
spread it over the industries that already bought metal (KHM crops and food, GBR vehicles and construction). The SNA
books acquisitions of valuables (P.53) in gross capital formation, and GTAP 12 ch.8 (Korea and UK tables, sections T.7)
puts them with changes in stocks, which our layout folds into investment. This writes each region's net HS 7108 imports
(BACI imports less exports, summed over the region's member countries, kept where positive), in USD million, for S13.

usage: python3 build/tools/gold_valuables.py <year> > build/config/s13/gold_valuables_<year>.csv"""
# File overview: helper run by hand for one base year; writes config/s13/gold_valuables_<year>.csv to stdout.
# Reads the BACI HS22 year file and country codes, and the S01 country-to-region map of that year's stages folder.
import os
import sys

import pandas as pd

Y = int(sys.argv[1])
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
baci = os.path.join(ROOT, 'data', 'baci', f'BACI_HS22_Y{Y}_V202601.csv')
codes = pd.read_csv(os.path.join(ROOT, 'data', 'baci', 'country_codes_V202601.csv'))
stages = 'stages' if Y == 2022 else f'stages_{Y}'
cmap = pd.read_csv(os.path.join(ROOT, stages, 'S01_sets_registry', 'output', 'country_region_map.csv'), dtype=str)
cmap = cmap[cmap['region'].fillna('') != ''].set_index('code')['region']
iso = dict(zip(codes['country_code'], codes['country_iso3']))
# BACI columns: i exporter, j importer, k HS6 code, v value in thousand USD (/1e3 gives USD million).
d = pd.read_csv(baci, dtype={'k': str}, usecols=['i', 'j', 'k', 'v'])
g = d[d['k'].str[:4] == '7108']
m = g.groupby('j')['v'].sum() / 1e3
x = g.groupby('i')['v'].sum() / 1e3
t = pd.DataFrame({'imports_musd': m, 'exports_musd': x}).fillna(0.0)
# Countries are summed into their regions, so trade between members of a composite region cancels in the net.
t['region'] = [cmap.get(iso.get(c, ''), '') for c in t.index]
t = t[t['region'] != ''].groupby('region')[['imports_musd', 'exports_musd']].sum()
t['net_gold_imports_musd'] = (t['imports_musd'] - t['exports_musd']).clip(lower=0.0)
t['source'] = f'BACI HS22 V202601 {Y}, HS 7108 (data/baci/BACI_HS22_Y{Y}_V202601.csv), member countries summed'
t = t[t['net_gold_imports_musd'] > 0].round(3).reset_index()
t[['region', 'net_gold_imports_musd', 'imports_musd', 'exports_musd', 'source']].to_csv(sys.stdout, index=False)
