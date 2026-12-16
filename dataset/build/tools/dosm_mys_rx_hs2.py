"""Malaysia 2024 re-export shares by HS2 from DOSM (12 Dec 2026, agent QA proportional fixes Q6).

Malaysia does not report re-exports (RX) to UN Comtrade for 2024 (agent check: reporter 458 RX TOTAL count 0), so the
S07 tier-1 re-export removal had nothing for it. DOSM publishes exports and domestic exports by SITC Rev.4 division
(Final External Trade Statistics 2025, Table 3, 2024 column; data/dosm_2024/dosm_malaysia_reexports_2024_sitc2d.csv).

What this script does:
1. Reads the DOSM re-export share (re-exports / exports) for each SITC 2-digit division.
2. Gives each HS 2017 6-digit line the share of its SITC division (UNSD HS2017 -> SITC Rev.4 conversion table).
3. Weights the HS6 shares by Malaysia's BACI 2024 exports to get one share per HS2 chapter.
4. Writes RX_458_HS2.json and X_458_HS2.json in the same layout as the UN Comtrade files, so that S07's
   carry_rx_shares reads them like any other reporter (only the RX / X ratio is used, not the levels).
Run: python3 build/tools/dosm_mys_rx_hs2.py   (from dataset/)
"""
import csv, json, os, subprocess, io
from collections import defaultdict
import openpyxl

DATA = os.path.join(os.path.dirname(__file__), '..', '..', 'data')
OUT = os.path.join(DATA, 'dosm_2024', 'hs2')

# 1. DOSM share by SITC division (re-exports / exports, both RM million).
div_share = {}
for r in csv.DictReader(open(os.path.join(DATA, 'dosm_2024', 'dosm_malaysia_reexports_2024_sitc2d.csv'), newline='')):
    x = float(r['exports_2024_rm_m'] or 0)
    div_share[r['sitc_division'].zfill(2)] = float(r['re_exports_2024_rm_m'] or 0) / x if x > 0 else 0.0

# 2. HS 2017 6-digit -> SITC division (first two digits of the SITC Rev.4 code).
wb = openpyxl.load_workbook(os.path.join(DATA, 'unsd_hs_correlation', 'HS2017toSITC4ConversionAndCorrelationTables.xlsx'), read_only=True)
hs_div = {}
for i, row in enumerate(wb['Conversion HS17-SITC4'].iter_rows(values_only=True)):
    if i == 0 or not row[0]:
        continue
    hs_div[str(row[0]).zfill(6)] = str(row[1])[:2]
# BACI reports some lines only at HS4 (e.g. 271000 for all refined oil): those take the division of the HS4's first
# HS6 line (one division per HS4 in every case met: 2710 -> 33).
for k, d in list(hs_div.items()):
    hs_div.setdefault(k[:4] + '00', d)

# 3. Malaysia's BACI 2024 exports by HS6 (BACI HS17 V202601, exporter code 458, value in thousand USD).
p = subprocess.run(['unzip', '-p', os.path.join(DATA, 'baci', 'BACI_HS17_V202601.zip'), 'BACI_HS17_Y2024_V202601.csv'],
                   capture_output=True, text=True, check=True)
x6 = defaultdict(float)
for r in csv.DictReader(io.StringIO(p.stdout)):
    if r['i'] == '458':
        x6[r['k'].zfill(6)] += float(r['v'])

# HS2 totals: X = BACI exports; RX = sum of HS6 exports x their division's DOSM share.
x2, rx2, unmapped = defaultdict(float), defaultdict(float), 0.0
for k, v in x6.items():
    x2[k[:2]] += v
    d = hs_div.get(k)
    if d is None or d not in div_share:
        unmapped += v          # line with no SITC division in DOSM: share 0 (kept as domestic)
        continue
    rx2[k[:2]] += v * div_share[d]

# 4. Write in UN Comtrade preview layout (primaryValue in USD).
os.makedirs(OUT, exist_ok=True)
for flow, vals in (('RX', rx2), ('X', x2)):
    rows = [{'cmdCode': h, 'flowCode': flow, 'reporterCode': 458, 'period': 2024, 'primaryValue': round(v * 1000.0, 2)}
            for h, v in sorted(vals.items())]
    json.dump({'source': 'DOSM 2024 SITC 2-digit re-export shares on BACI 2024 HS6 weights (build/tools/dosm_mys_rx_hs2.py)',
               'data': rows}, open(os.path.join(OUT, f'{flow}_458_HS2.json'), 'w'), indent=1)
tot_x, tot_rx = sum(x2.values()) / 1e3, sum(rx2.values()) / 1e3
print(f'MYS BACI X {tot_x:,.1f} m; implied RX {tot_rx:,.1f} m ({tot_rx / tot_x:.1%}); unmapped X {unmapped / 1e3:,.1f} m')
for h in sorted(x2, key=lambda h: -rx2[h])[:8]:
    print(h, round(x2[h] / 1e3, 1), round(rx2[h] / 1e3, 1), f'{rx2[h] / x2[h]:.1%}')
