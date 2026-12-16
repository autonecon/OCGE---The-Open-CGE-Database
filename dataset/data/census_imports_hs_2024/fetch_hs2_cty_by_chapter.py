#!/usr/bin/env python3
"""imports_hs_hs2_cty_charges_<year>.json, one Census API call per HS2 chapter (the single all-chapter call of
fetch_census_year.py times out with HTTP 524 for 2024). Rows are concatenated under one header, the same layout as the
2022 file. CENSUS_API_KEY from the environment only (never written or logged). Usage: python3 fetch_hs2_cty_by_chapter.py 2024"""
import os, sys, json, time, urllib.request, urllib.parse, urllib.error
Y = sys.argv[1]; K = os.environ.get('CENSUS_API_KEY', '')
G = "I_COMMODITY,CTY_CODE,CTY_NAME,GEN_VAL_YR,GEN_CHA_YR,AIR_VAL_YR,AIR_CHA_YR,VES_VAL_YR,VES_CHA_YR"
hdr, rows, empty = None, [], []
for ch in [f'{i:02d}' for i in range(1, 100) if i != 77]:
    q = {"get": G, "time": f"{Y}-12", "COMM_LVL": "HS2", "I_COMMODITY": ch, **({"key": K} if K else {})}
    u = "https://api.census.gov/data/timeseries/intltrade/imports/hs?" + urllib.parse.urlencode(q, safe=",")
    for i in range(5):
        try:
            with urllib.request.urlopen(u, timeout=300) as r: body = r.read()
            if not body.strip(): empty.append(ch); break   # no data for this chapter (HTTP 204)
            d = [r[:-1] for r in json.loads(body)]  # drop the predicate column the API appends (2022 layout has none)
            hdr = hdr or d[0]; assert d[0] == hdr; rows += d[1:]; break
        except Exception as e:
            err = type(e).__name__; time.sleep(5 * (i + 1))
    else: sys.exit(f'chapter {ch} failed: {err}')
    time.sleep(0.5)
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), f'imports_hs_hs2_cty_charges_{Y}.json')
json.dump([hdr] + rows, open(out, 'w')); print(f'{len(rows)} rows; chapters with no data: {empty}')
