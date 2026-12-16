"""Fetch one year of the HK C&SD Trade-IDDS tables S07 reads, into year-named files (data-2024 step 6, 1 Dec 2026).

Usage: python3 fetch_hk_year.py 2024 [out_dir]
Writes tx_hs2_<Y>.json, rx_hs2_<Y>.json, rx_od_<Y>.json, dx_hs2_<Y>.json, m_co_hs2_<Y>.json and totals_<Y>.json with
the same row layout as the 2022 files. Same queries as build/prep_trade/fetch_sources.py (and the 2026-10-23 m_co_hs2
pull), with one difference: no cell is ever dropped. A batch that keeps failing stops the script; a rerun resumes
from the batches already saved in <out_dir>/.hk_<Y>_parts/. Country codes: Annex 1 of API_eng.txt in this folder.
"""
import json
import os
import subprocess
import sys
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'build', 'prep_trade'))
os.environ.setdefault('TRADE_PREP_CACHE', '/tmp/trade-prep')
from fetch_sources import parse_hk_codes  # noqa: E402

BASE = 'https://tradeidds.censtatd.gov.hk/api/bb6578c6535a4269b76c5e7034a3b337/get'
YEAR = int(sys.argv[1])
OUT = sys.argv[2] if len(sys.argv) > 2 else HERE
PARTS = os.path.join(OUT, f'.hk_{YEAR}_parts')
os.makedirs(PARTS, exist_ok=True)
COOKIE = os.path.join(PARTS, 'cookies.txt')
PERIOD = f'{YEAR},{YEAR}'


def call(params, tries=12):
    url = BASE + '?' + urllib.parse.urlencode(params, safe=',')
    last = None
    for i in range(tries):
        p = subprocess.run(['curl', '-sS', '-L', '-m', '180', '-A', 'Mozilla/5.0', '-H', 'Accept: application/json',
                            '-c', COOKIE, '-b', COOKIE, url], capture_output=True)
        try:
            d = json.loads(p.stdout.decode())
        except Exception as e:
            last = f'{e} {p.stderr[:200]!r}'
            time.sleep(5 * (i + 1))
            continue
        st = d.get('header', {}).get('status', {})
        if st.get('name') == 'Success':
            return d.get('dataSet') or []
        msg = ' '.join(str(m) for m in (st.get('message') or []))
        if 'No record found' in msg:
            return []
        last = msg
        time.sleep((30 if ('limit' in msg.lower() or 'too many' in msg.lower()) else 5) * (i + 1))
    raise SystemExit(f'HK API failed after {tries} tries: {params} :: {last}')


def batched(name, base_params, groups):
    out = os.path.join(OUT, f'{name}_{YEAR}.json')
    if os.path.exists(out):
        print('skip', name, flush=True)
        return
    acc = []
    for k, extra in enumerate(groups):
        part = os.path.join(PARTS, f'{name}_{k:04d}.json')
        if os.path.exists(part):
            rows = json.load(open(part))
        else:
            rows = call({**base_params, **extra})
            json.dump(rows, open(part, 'w'))
            time.sleep(0.5)
        acc.extend(rows)
        if k % 20 == 0:
            print(f'{name} batch {k + 1}/{len(groups)} rows {len(acc)}', flush=True)
    json.dump(acc, open(out, 'w'))
    print(f'{name} rows {len(acc)}', flush=True)


codes = parse_hk_codes(open(os.path.join(HERE, 'API_eng.txt'), encoding='utf-8', errors='replace').read())
chapters = [f'{i:02d}' for i in range(1, 98) if i != 77] + ['98']
cg = [codes[i:i + 30] for i in range(0, len(codes), 30)]
hg = [chapters[i:i + 20] for i in range(0, len(chapters), 20)]
common = {'lang': 'en', 'sv': 'VCy', 'freq': 'A', 'period': PERIOD}
by_cc_hs = [{'ccclass': 'C', 'cc': ','.join(c), 'codeclass': 'HKHS2', 'code': ','.join(h)} for c in cg for h in hg]
print(f'year {YEAR}: {len(codes)} codes, {len(chapters)} chapters', flush=True)

totals = {}
for ttype, name in ((1, 'imports'), (2, 'domestic_exports'), (3, 'reexports'), (4, 'total_exports')):
    d = call({**common, 'ttype': str(ttype)})
    totals[name] = d[0]['figure']
    totals[name + '_unit'] = d[0]['unitEN']
    time.sleep(0.5)
json.dump(totals, open(os.path.join(OUT, f'totals_{YEAR}.json'), 'w'), indent=2)
print('totals', totals, flush=True)

batched('tx_hs2', {**common, 'ttype': '4'}, by_cc_hs)
batched('rx_hs2', {**common, 'ttype': '3'}, by_cc_hs)
batched('rx_od', {**common, 'ttype': '3'},
        [{'coclass': 'C', 'co': ','.join(o), 'ccclass': 'C', 'cc': ','.join(c)} for o in cg for c in cg])
batched('dx_hs2', {**common, 'ttype': '2'}, by_cc_hs)
batched('m_co_hs2', {**common, 'ttype': '1'},
        [{'coclass': 'C', 'co': ','.join(c), 'codeclass': 'HKHS2', 'code': ','.join(h)} for c in cg for h in hg])
print('done', flush=True)
