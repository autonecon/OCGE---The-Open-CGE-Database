"""Intra-EU transport margin shares by mode, by GTAP's own method on our own data (deep QA bug 2; decided 8 Dec 2026:
no GTAP 10 data in any build; compute it ourselves).

Method (Nuno-Ledesma and Villoria 2019, JGEA 4(1), pp. 31-37; the method behind GTAP 9.1 and 10 transport modes):
  margin share of mode m on route (o, d, sector g) = tau_m V_m / sum_m tau_m V_m, where V_m is the value shipped by mode m
  and tau_m the ad valorem transport cost of mode m from the Hummels et al. (2014) equations they use (paper eq. 4-7):
    water (4): ln tau = -4.16 + 0.39 ln WV + 0.35 ln oil + 0.03 DIS + 0.01 ln(oil) DIS
    air   (5): ln tau = -3.80 + 0.44 ln WV + 0.21 ln jet + 0.03 DIS + 0.02 ln(jet) DIS
    road  (6): ln tau = -8.18 + 0.23 ln WV + 0.86 ln oil + 1.21 ln DIS - 0.37 ln(oil) ln DIS
    rail  (7): ln tau = -4.37 + 0.54 ln WV + 0.08 ln oil - 0.90 ln DIS - 0.22 ln(oil) ln DIS
  oil = Brent spot, USD per barrel; jet = US Gulf Coast kerosene-type jet fuel spot, USD per gallon (EIA, as the paper
  p.36); DIS in thousand km: CERDI-seadistance for water, CEPII GeoDist distw otherwise (as the paper p.36-37);
  WV = weight / value of exporter o's shipments of sector g to all destinations (paper eq. 8; BACI tonnes per thousand
  USD = kg per USD). GTAP modes: water (maritime) -> sea, air -> air, road + rail -> rdt (paper p.33); inland waterway left out as in the paper
  (p.36: water, rail, road and air only; the equations cover those four), its tonnes reported in iww_kt.
Departure (data): the paper observes value and weight by mode for each flow (Eurostat 1999 customs data, which recorded the
mode of intra-EU trade then). Customs no longer record it, so V_m is the route's BACI value split by the Eurostat freight
statistics' tonnes by mode for the country pair (road_go_ia_rc, rail_go_intgong/intcmgn, iww_go_atygofl, mar_go_am_<cc>,
avia_goocc): one weight per tonne across modes within a pair and sector, so air (high value per tonne) is understated.

usage: python3 build/tools/intra_eu_mode_shares.py <year> > build/config/s08/intra_eu_mode_shares_<year>.csv"""
# File overview: offline helper run by hand for one year; it writes the S08 config table of intra-EU transport
# margin shares by mode (rdt, sea, air) for each exporter, importer and sector to stdout. Reads the Eurostat
# freight tables, CEPII GeoDist and CERDI sea distances, the BACI country codes and HS22 year file, and the S01
# HS22 concordance of the 2024 stages folder (that path is fixed in the code, whatever the year).
import csv
import glob
import math
import os
import sys
from collections import defaultdict

import pandas as pd

YEAR = int(sys.argv[1])
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'data')
FR = os.path.join(D, 's08_mode_sources', 'EUROSTAT_FREIGHT')  # Eurostat freight extracts
# Brent (USD per barrel) and jet fuel (USD per gallon) annual spot prices by year; only 2022 and 2024 are listed.
FUEL = {2022: (100.93, 3.374), 2024: (80.52, 2.338)}   # EIA EIA_PET_PRI_SPT_S1_A.xls Data 1 (Brent) and Data 6 (jet), annual
EU27 = set('AUT BEL BGR HRV CYP CZE DNK EST FIN FRA DEU GRC HUN IRL ITA LVA LTU LUX MLT NLD POL PRT ROU SVK SVN ESP SWE'.split())

# BACI country codes: Eurostat two-letter codes -> ISO3 (Eurostat uses EL for Greece and UK for the United
# Kingdom), and BACI numeric codes -> ISO3.
cc = pd.read_csv(os.path.join(D, 'baci', 'country_codes_V202601.csv'), dtype=str, keep_default_na=False)
i2 = dict(zip(cc['country_iso2'], cc['country_iso3']))
i2.update({'EL': 'GRC', 'UK': 'GBR'})
num3 = dict(zip(cc['country_code'].astype(int), cc['country_iso3']))


def iso3(x):
    return i2.get(str(x).strip(), '')


# One Eurostat SDMX CSV, filtered to the year, with the numeric value in column v (rows with no value dropped).
def frame(path, year=YEAR):
    f = pd.read_csv(path, dtype=str, keep_default_na=False)
    f = f[f['TIME_PERIOD'] == str(year)]
    f = f.assign(v=pd.to_numeric(f['OBS_VALUE'], errors='coerce')).dropna(subset=['v'])
    return f


# Cargo classes (8 Dec 2026): a pair's tonnes by mode are split into liquid bulk, dry bulk and general cargo, so heavy bulk
# shipping does not set the mode mix of manufactures. Goods to class: CLASS_OF (sectors); port cargo types and road NST2007
# groups to class below. Rail has no goods split by pair: it takes the pair's road plus sea class mix. Air is general cargo.
CLASS_OF = dict.fromkeys(['oil', 'gas', 'pet'], 'liq')
CLASS_OF.update(dict.fromkeys(['crp', 'for', 'coa', 'ore', 'min'], 'dry'))
SEA_CLASS = {'LBK': 'liq', 'DBK': 'dry', 'LCNT': 'gen', 'RO_MSP': 'gen', 'RO_MNSP': 'gen', 'OTH': 'gen'}
NST_CLASS = {'GT01': 'dry', 'GT02': 'dry', 'GT03': 'dry', 'GT07': 'liq'}     # agriculture; coal, crude and gas; ores; coke and refined
CLASSES = ('liq', 'dry', 'gen')
T = defaultdict(lambda: defaultdict(float))   # (o, d, class) -> mode -> thousand tonnes
eu_pair = lambda o, d_: o in EU27 and d_ in EU27 and o != d_
# road: pair totals of every reporting country's hauliers (road_go_ia_rc), split by the class shares of the loading
# country's hauliers for that pair (road_go_ia_lgtt, NST2007); else the loading country's class shares over all partners
f = frame(os.path.join(FR, 'road_go_ia_rc.csv.gz'))
f = f[f['unit'] == 'THS_T']
road = defaultdict(float)
for o, d_, v in zip(f['c_load'].map(iso3), f['c_unload'].map(iso3), f['v']):
    if eu_pair(o, d_):
        road[(o, d_)] += v
f = frame(os.path.join(FR, 'road_go_ia_lgtt.csv.gz'))
f = f[(f['unit'] == 'THS_T') & (f['nst07'] != 'TOTAL')]
rcls = defaultdict(lambda: defaultdict(float))
rcls_o = defaultdict(lambda: defaultdict(float))
for g, d_, n, v in zip(f['geo'].map(iso3), f['c_unload'].map(iso3), f['nst07'], f['v']):
    c = NST_CLASS.get(n, 'gen')
    rcls[(g, d_)][c] += v
    rcls_o[g][c] += v


# Splits a tonnage tot over the three cargo classes in proportion to the weights w; None when w is empty or zero.
def split(tot, w):
    s = sum(w.values()) if w else 0.0
    return {c: tot * w.get(c, 0.0) / s for c in CLASSES} if s > 0 else None


for k, v in road.items():
    sh = split(v, rcls.get(k)) or split(v, rcls_o.get(k[0])) or {'liq': 0.0, 'dry': 0.0, 'gen': v}  # pair class mix, else the loading country's mix, else all general cargo
    for c, x in sh.items():
        T[k + (c,)]['road'] += x
# sea: goods loaded in o's main ports for d (OUT) and unloaded in d's from o (IN), by cargo type; mean of the reports
sea = defaultdict(list)
for p in sorted(glob.glob(os.path.join(FR, 'mar_go_am_*_cargo.csv.gz'))):
    f = frame(p)
    f = f[(f['unit'] == 'THS_T') & (f['natvessr'] == 'TOTAL') & f['direct'].isin(['IN', 'OUT']) & f['cargo'].isin(list(SEA_CLASS))]
    acc = defaultdict(float)
    for r, pa, dr, cg, v in zip(f['rep_mar'].map(iso3), f['par_mar'].map(iso3), f['direct'], f['cargo'], f['v']):
        if r and pa:
            acc[((r, pa) if dr == 'OUT' else (pa, r)) + (SEA_CLASS[cg],)] += v
    for k, v in acc.items():
        sea[k].append(v)
for k, vs in sea.items():
    if eu_pair(k[0], k[1]):
        T[k]['sea'] += sum(vs) / len(vs)  # mean of the reports from the two ends
# rail: loading reporter and its mirror (unloading reporter); the larger; split by the pair's road plus sea class mix
rail = defaultdict(lambda: [0.0, 0.0])
f = frame(os.path.join(FR, 'rail_go_intgong.csv.gz'))
for o, d_, v in zip(f['geo'].map(iso3), f['c_unload'].map(iso3), f['v']):
    rail[(o, d_)][0] += v
f = frame(os.path.join(FR, 'rail_go_intcmgn.csv.gz'))
for o, d_, v in zip(f['c_load'].map(iso3), f['geo'].map(iso3), f['v']):
    rail[(o, d_)][1] += v
for k, (a, b) in rail.items():
    if eu_pair(*k) and max(a, b) > 0:  # the larger of the two reports
        w = {c: T[k + (c,)]['road'] + T[k + (c,)]['sea'] for c in CLASSES}
        for c, x in (split(max(a, b), w) or {'liq': 0.0, 'dry': 0.0, 'gen': max(a, b)}).items():
            T[k + (c,)]['rail'] += x
# inland waterway (reported, not used in the shares: the paper's four modes): reporting loading or unloading country
f = frame(os.path.join(FR, 'iww_go_atygofl_total.csv.gz'))
f = f[f['unit'] == 'THS_T']
iww = defaultdict(float)
for o, d_, g, v in zip(f['c_load'].map(iso3), f['c_unload'].map(iso3), f['geo'].map(iso3), f['v']):
    if g in (o, d_):
        iww[(o, d_)] = max(iww[(o, d_)], v)  # a reporting country at either end; the larger report is kept
# air: freight loaded (o reporting, partner d) and unloaded (d reporting, partner o), tonnes; the larger; general cargo
f = frame(os.path.join(FR, 'avia_goocc_total.csv.gz'))
air = defaultdict(lambda: [0.0, 0.0])
for g, pa, m, v in zip(f['geo'].map(iso3), f['partner'].map(iso3), f['tra_meas'], f['v']):
    if m == 'FRM_LD':
        air[(g, pa)][0] += v / 1e3
    elif m == 'FRM_NLD':
        air[(pa, g)][1] += v / 1e3
for k, (a, b) in air.items():
    if eu_pair(*k):
        T[k + ('gen',)]['air'] += max(a, b)

# distances (thousand km)
geo = pd.read_stata(os.path.join(D, 's08_mode_sources', 'CEPII_GEODIST', 'dist_cepii.dta'))
dland = {(a, b): float(x) / 1e3 for a, b, x in zip(geo['iso_o'], geo['iso_d'], geo['distw']) if pd.notna(x)}  # population-weighted distance (km) -> thousand km
cer = pd.read_stata(os.path.join(D, 's08_mode_sources', 'CERDI_SEADIST', 'CERDI-seadistance_V1.1.dta'))
dsea = {}
for a, b, x in zip(cer['iso1'], cer['iso2'], cer['seadistance']):
    if pd.notna(x) and x > 0:
        dsea[(a, b)] = dsea[(b, a)] = float(x) / 1e3  # symmetric: stored both ways

# WV: exporter x sector, BACI HS22 (k HS6, v thousand USD, q tonnes) with the S01 HS22 concordance shares
# The S01 concordance gives (sector, share) for each HS22 code; BACI rows are restricted to EU exporters.
conc = defaultdict(list)
with open(os.path.join(D, '..', 'stages_2024', 'S01_sets_registry', 'output', 'concord_hs22_to_sector.csv')) as fh:
    for r in csv.DictReader(fh):
        if r['share'] and float(r['share']) > 0:
            conc[int(r['hs22'])].append((r['sector'], float(r['share'])))
wv_v = defaultdict(float)
wv_q = defaultdict(float)
eu_num = {n for n, i in num3.items() if i in EU27}
for ch in pd.read_csv(os.path.join(D, 'baci', f'BACI_HS22_Y{YEAR}_V202601.csv'), usecols=['i', 'k', 'v', 'q'],
                      dtype={'i': int, 'k': int, 'v': float, 'q': str}, chunksize=2_000_000):
    ch = ch[ch['i'].isin(eu_num)]
    ch = ch.assign(q=pd.to_numeric(ch['q'].str.strip(), errors='coerce'))  # BACI quantity can be blank; such rows are dropped from both value and weight
    ch = ch.dropna(subset=['q'])
    g = ch.groupby(['i', 'k'])[['v', 'q']].sum()
    for (i, k), x in g.iterrows():
        for s, sh in conc.get(k, ()):
            wv_v[(num3[i], s)] += sh * x['v']
            wv_q[(num3[i], s)] += sh * x['q']

oil, jet = FUEL[YEAR]
lo, lj = math.log(oil), math.log(jet)


# Ad valorem transport cost of a mode (paper eq. 4-7) for weight/value wv and distance dis (thousand km).
# Water and air use the distance in levels, road and rail in logs (floored at 1 km to keep the log finite).
def tau(mode, wv, dis):
    lw, ld = math.log(wv), math.log(max(dis, 1e-3))
    if mode == 'water':
        return math.exp(-4.16 + 0.39 * lw + 0.35 * lo + 0.03 * dis + 0.01 * lo * dis)
    if mode == 'air':
        return math.exp(-3.80 + 0.44 * lw + 0.21 * lj + 0.03 * dis + 0.02 * lj * dis)
    if mode == 'road':
        return math.exp(-8.18 + 0.23 * lw + 0.86 * lo + 1.21 * ld - 0.37 * lo * ld)
    return math.exp(-4.37 + 0.54 * lw + 0.08 * lo - 0.90 * ld - 0.22 * lo * ld)


w = csv.writer(sys.stdout, lineterminator='\n')
w.writerow(['exporter', 'importer', 'sector', 'rdt', 'sea', 'air', 'road_kt', 'rail_kt', 'iww_kt', 'sea_kt', 'air_kt', 'wv_kg_per_usd',
            'dist_land_kkm', 'dist_sea_kkm', 'year'])
sectors = sorted({s for v in conc.values() for s, _ in v})
pairs = sorted({k[:2] for k in T})
# For each EU pair with a land distance and each sector: the margin share of each mode is its cost tau_m times
# its tonnes, over the sum; rdt = road + rail. The sea distance falls back to the land distance when missing.
for (o, d_) in pairs:
    if (o, d_) not in dland:
        continue
    dl = dland[(o, d_)]
    ds = dsea.get((o, d_), dl)
    for s in sectors:
        t = T.get((o, d_, CLASS_OF.get(s, 'gen')))  # the pair's tonnes by mode for the sector's cargo class
        if not t or sum(t.values()) <= 0 or wv_v.get((o, s), 0) <= 0 or wv_q.get((o, s), 0) <= 0:
            continue
        wv = wv_q[(o, s)] / wv_v[(o, s)]          # tonnes per thousand USD = kg per USD
        c = dict(road=tau('road', wv, dl) * t['road'], rail=tau('rail', wv, dl) * t['rail'],
                 sea=tau('water', wv, ds) * t['sea'], air=tau('air', wv, dl) * t['air'])
        tot = sum(c.values())
        if tot <= 0:
            continue
        w.writerow([o, d_, s, f"{(c['road'] + c['rail']) / tot:.9f}", f"{c['sea'] / tot:.9f}", f"{c['air'] / tot:.9f}",
                    round(t['road'], 3), round(t['rail'], 3), round(iww.get((o, d_), 0.0), 3), round(t['sea'], 3), round(t['air'], 3),
                    f'{wv:.6g}', f'{dl:.4f}', f'{ds:.4f}', YEAR])
