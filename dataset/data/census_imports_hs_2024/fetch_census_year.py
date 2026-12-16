#!/usr/bin/env python3
"""Fetch the US Census international trade extracts used by S07/S08 for one year (annual, time=<year>-12).
Same queries as census_imports_hs_2022/fetch_census_2022.py, with the year as an argument (added 30 Nov 2026
for the 2024 build). CENSUS_API_KEY is optional (the API serves small volumes without a key); it is read from
the environment only and never written or logged.
Usage: python3 fetch_census_year.py 2024   (writes into census_imports_hs_<year>/ and census_state_trade_<year>/)"""
import os, json, sys, time, urllib.request, urllib.parse
Y = sys.argv[1]
KEY = os.environ.get("CENSUS_API_KEY", "")
BASE = "https://api.census.gov/data/timeseries/intltrade/"
here = os.path.dirname(os.path.abspath(__file__)); data = os.path.dirname(here)
T = f"{Y}-12"
Q = {
 (f"census_imports_hs_{Y}", f"imports_hs_hs6_charges_{Y}.json"): ("imports/hs", {"get":"I_COMMODITY,GEN_VAL_YR,GEN_CHA_YR,AIR_VAL_YR,AIR_CHA_YR,VES_VAL_YR,VES_CHA_YR","time":T,"COMM_LVL":"HS6"}),
 (f"census_imports_hs_{Y}", f"imports_hs_hs2_cty_charges_{Y}.json"): ("imports/hs", {"get":"I_COMMODITY,CTY_CODE,CTY_NAME,GEN_VAL_YR,GEN_CHA_YR,AIR_VAL_YR,AIR_CHA_YR,VES_VAL_YR,VES_CHA_YR","time":T,"COMM_LVL":"HS2"}),
 (f"census_state_trade_{Y}", f"pr_exports_statehs_hs6_{Y}.json"): ("exports/statehs", {"get":"STATE,CTY_CODE,CTY_NAME,E_COMMODITY,ALL_VAL_YR","STATE":"PR","time":T,"COMM_LVL":"HS6"}),
 (f"census_state_trade_{Y}", f"pr_imports_statehs_hs6_{Y}.json"): ("imports/statehs", {"get":"STATE,CTY_CODE,CTY_NAME,I_COMMODITY,GEN_VAL_YR","STATE":"PR","time":T,"COMM_LVL":"HS6"}),
 (f"census_state_trade_{Y}", f"vi_exports_statehs_hs6_{Y}.json"): ("exports/statehs", {"get":"STATE,CTY_CODE,CTY_NAME,E_COMMODITY,ALL_VAL_YR","STATE":"VI","time":T,"COMM_LVL":"HS6"}),
 (f"census_state_trade_{Y}", f"vi_imports_statehs_hs6_{Y}.json"): ("imports/statehs", {"get":"STATE,CTY_CODE,CTY_NAME,I_COMMODITY,GEN_VAL_YR","STATE":"VI","time":T,"COMM_LVL":"HS6"}),
}
bad = 0
for (folder, fn), (ep, params) in Q.items():
    q = dict(params, **({"key": KEY} if KEY else {}))
    url = BASE + ep + "?" + urllib.parse.urlencode(q, safe=",")
    for i in range(4):
        try:
            with urllib.request.urlopen(url, timeout=300) as r:
                d = json.loads(r.read())
            os.makedirs(os.path.join(data, folder), exist_ok=True)
            with open(os.path.join(data, folder, fn), "w") as f: json.dump(d, f)
            print(f"{folder}/{fn}: {len(d)-1} rows (endpoint {ep})"); break
        except Exception as e:
            err = type(e).__name__; time.sleep(5 * (i + 1))
    else:
        bad += 1; print(f"{folder}/{fn}: FAILED {err}")
sys.exit(1 if bad else 0)
