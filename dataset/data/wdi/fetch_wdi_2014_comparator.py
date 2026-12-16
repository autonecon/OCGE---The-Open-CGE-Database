"""WDI 2014 values for the GTAP 10 comparison column of qa/integrity/country_deep_dive.py (GTAP 10 = 2014 reference year).
Comparator only: these values never enter a build. Fetched from the World Bank API v2 (api.worldbank.org), one call per
series, all countries, date=2014. Output: wdi_2014_comparator.csv (series, iso3, year, value) + PROVENANCE line below.
Run: python data/wdi/fetch_wdi_2014_comparator.py (from dataset/)."""
import json, urllib.request, csv, datetime, os
SERIES = ['NY.GDP.MKTP.CD', 'NE.CON.PRVT.ZS', 'NE.CON.GOVT.ZS', 'NE.GDI.TOTL.ZS', 'NE.EXP.GNFS.ZS', 'NE.IMP.GNFS.ZS',
          'BX.GSR.MRCH.CD', 'BM.GSR.MRCH.CD', 'BX.GSR.NFSV.CD', 'BM.GSR.NFSV.CD']
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'wdi_2014_comparator.csv')
rows = []
for s in SERIES:
    url = f'https://api.worldbank.org/v2/country/all/indicator/{s}?date=2014&format=json&per_page=400'
    d = json.load(urllib.request.urlopen(url, timeout=60))
    for x in d[1]:
        if x['value'] is not None and x['countryiso3code']:
            rows.append((s, x['countryiso3code'], 2014, x['value']))
with open(out, 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['series', 'iso3', 'year', 'value']); w.writerows(rows)
with open(os.path.join(os.path.dirname(out), 'PROVENANCE.txt'), 'a') as f:
    f.write(f'wdi_2014_comparator.csv: World Bank API v2, {len(SERIES)} series, date=2014, fetched '
            f'{datetime.datetime.now(datetime.UTC):%Y-%m-%d %H:%M}Z by fetch_wdi_2014_comparator.py (GTAP 10 comparison only)\n')
print(len(rows), 'rows ->', out)
