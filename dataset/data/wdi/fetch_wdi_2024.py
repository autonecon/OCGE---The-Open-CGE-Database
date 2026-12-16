#!/usr/bin/env python3
"""Fetch the WDI files for the 2024 base-year build (added 30 Nov 2026), in the same layouts as the 2022 files.
Keyless World Bank API v2: https://api.worldbank.org/v2/country/all/indicator/<SERIES>?date=<a>:<b>&format=json
Writes (this folder unless noted):
  wdi_2017_2024_extract.csv      long: series,iso3,year,value   (the 22 series of wdi_2017_2022_extract.csv)
  wdi_capital_series_1960_2024.csv long: series,iso3,year,value (the 5 series of FETCH_NOTES_capital_series.md)
  wdi_services_2024.csv          long: iso3,series,year,value   (BX/BM.GSR.NFSV.CD)
  wdi_accounts_2024.csv          wide: countrycode,year,<series> (the 20 series of wdi_accounts.csv), years 2017 and 2024
  ../wdi_bop/wdi_bop_goods_services_2024.csv wide: countrycode,year,BX/BM.GSR.MRCH.CD,BX/BM.GSR.NFSV.CD
Aggregates: see rows_of (fixed 30 Nov 2026, step 3, to match the 2022 files).
Usage: python3 fetch_wdi_2024.py"""
import csv, json, os, time, urllib.request, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
URL = 'https://api.worldbank.org/v2/country/all/indicator/{s}?date={a}:{b}&format=json&per_page=30000'

def get(s, a, b):
    for k in range(5):
        try:
            with urllib.request.urlopen(URL.format(s=s, a=a, b=b), timeout=180) as r:
                meta, rows = json.load(r)
            return meta, rows or []
        except Exception as e:
            print('retry', s, e); time.sleep(5 * (k + 1))
    raise RuntimeError(s)

def rows_of(s, a, b):
    meta, rows = get(s, a, b)
    print(s, a, b, 'lastupdated', meta.get('lastupdated'), 'rows', len(rows))
    # Income-group aggregates come back with an empty ISO3 and a 2-letter id (XD, XM, XN, XT, XY). To match the 2022
    # files (fixed 30 Nov 2026, step 3): long files keep them with an empty iso3; the wide accounts file names them
    # HIC/LIC/LMC/UMC as wdi_accounts.csv does; the capital and BoP files leave them out, as their 2022 versions do.
    return [(r['countryiso3code'], r['country']['id'], r['date'], r['value']) for r in rows]
INCOME = {'XD': 'HIC', 'XM': 'LIC', 'XN': 'LMC', 'XT': 'UMC'}

def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()

ex = sorted({r['series'] for r in csv.DictReader(open(HERE + '/wdi_2017_2022_extract.csv'))})
cap = ['NE.GDI.FTOT.CD', 'NE.GDI.FTOT.KD', 'NE.GDI.FTOT.CN', 'NY.GDP.DEFL.ZS', 'NY.GDP.MKTP.CN']
acc = [c for c in next(csv.reader(open(HERE + '/wdi_accounts.csv'))) if c not in ('countrycode', 'year')]
out = []
def long(path, series, a, b, order, keep_blank=True):
    with open(path, 'w', newline='') as f:
        w = csv.writer(f); w.writerow(order)
        for s in series:
            for iso, _id, y, v in rows_of(s, a, b):
                if v is None and order[0] == 'series': continue
                if not iso and not keep_blank: continue
                d = dict(series=s, iso3=iso, year=y, value='' if v is None else repr(v))
                w.writerow([d[c] for c in order])
    out.append(path)
def wide(path, series, years, a, b, income=True):
    tab = {}
    for s in series:
        for iso, _id, y, v in rows_of(s, a, b):
            iso = iso or (INCOME.get(_id, '') if income else '')
            if iso and int(y) in years: tab.setdefault((iso, y), {})[s] = '' if v is None else repr(v)
    with open(path, 'w', newline='') as f:
        w = csv.writer(f); w.writerow(['countrycode', 'year'] + series)
        for (iso, y) in sorted(tab):
            w.writerow([iso, y] + [tab[(iso, y)].get(s, '') for s in series])
    out.append(path)
long(HERE + '/wdi_2017_2024_extract.csv', ex, 2017, 2024, ['series', 'iso3', 'year', 'value'])
long(HERE + '/wdi_capital_series_1960_2024.csv', cap, 1960, 2024, ['series', 'iso3', 'year', 'value'], keep_blank=False)
long(HERE + '/wdi_services_2024.csv', ['BX.GSR.NFSV.CD', 'BM.GSR.NFSV.CD'], 2024, 2024, ['iso3', 'series', 'year', 'value'])
wide(HERE + '/wdi_accounts_2024.csv', acc, {2017, 2024}, 2017, 2024)
wide(HERE + '/../wdi_bop/wdi_bop_goods_services_2024.csv', ['BX.GSR.MRCH.CD', 'BM.GSR.MRCH.CD', 'BX.GSR.NFSV.CD', 'BM.GSR.NFSV.CD'], {2024}, 2024, 2024, income=False)
for p in out:
    print(os.path.relpath(p, HERE), os.path.getsize(p), sha(p))
