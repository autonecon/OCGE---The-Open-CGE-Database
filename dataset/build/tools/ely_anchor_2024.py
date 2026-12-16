#!/usr/bin/env python3
"""config/s13/ely_output_anchor_<year>.csv for a base year other than 2022 (2024 port of S13, 6 Dec 2026).

Eurostat-priced regions: tools/ely_anchor_eurostat.py (the 2022 rule at the year). The other regions: prices in local
currency per kWh from config/s13/ely_anchor_lcu_<year>.csv (each row cites its source and is marked verified or
UNVERIFIED), at the WDI PA.NUS.FCRF rate of the year (or the row's own rate where WDI has none, marked PROVISIONAL);
a non-household price given in parts is weighted by UNSD electricity use of the listed transactions (the 2022 rule);
the household share is UNSD electricity households (1231) / final consumption (12), latest complete balance.

usage: python3 -I tools/ely_anchor_2024.py 2024     (writes config/s13/ely_output_anchor_2024.csv)
"""
# File overview: helper run by hand when the base year is not 2022. Builds config/s13/ely_output_anchor_<year>.csv,
# the electricity price anchors S13 uses (household share of use, household and non-household prices in USD per
# MWh, each with its source). Eurostat regions come from ely_anchor_eurostat.rows(); every other region comes from
# config/s13/ely_anchor_lcu_<year>.csv converted at the WDI exchange rate. Reads UNSD energy, WDI and the two
# config tables; writes the anchor table and prints old and new values for the non-Eurostat regions.
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ely_anchor_eurostat as E   # noqa: E402

# Region codes where the ISO code differs from the build's region code.
REGION = {'PSE': 'PAL'}   # ISO 3166 code to the build's region code
DB = 'builder'


# Sums the UNSD electricity rows by transaction for each area, using only the file holding that area's latest
# complete balance; also returns the year of the balance used.
def unsd_use(paths, num):
    """{iso: {transaction: GWh}} for electricity (7000), from each area's latest complete balance."""
    sys.path.insert(0, E.BUILD)
    from s11_energy.sources import unsd_area_file
    pick = unsd_area_file([os.path.join(E.DATA, p) for p in paths])
    out, src = {}, {}
    for i, p in enumerate(paths):
        for r in csv.DictReader(open(os.path.join(E.DATA, p), newline='')):
            a = r['REF_AREA'].zfill(3)
            if pick.get(a) != i or r['COMMODITY'] != '7000':
                continue
            iso = REGION.get(num.get(a), num.get(a))
            try:
                v = float(r['OBS_VALUE'])
            except ValueError:
                continue
            if iso:
                out.setdefault(iso, {})
                out[iso][r['TRANSACTION']] = out[iso].get(r['TRANSACTION'], 0.0) + v
                src[iso] = r['TIME_PERIOD']
    return out, src


# Official exchange rate (local currency per USD, WDI PA.NUS.FCRF) of every country in the year.
def wdi_fx(path, year):
    return {r['iso3']: float(r['value']) for r in csv.DictReader(open(os.path.join(E.DATA, path), newline=''))
            if r['series'] == 'PA.NUS.FCRF' and r['year'] == str(year)}


def main(year):
    f = E.FILES[year]  # the year's input files (Eurostat, UNSD, WDI)
    eu, missing, base = E.rows(year)
    if missing:
        raise SystemExit(f'Eurostat rows missing: {missing}')
    a2, num = E.iso_maps()
    use, use_year = unsd_use(f['unsd'], num)
    fx = wdi_fx(f['wdi'], year)
    spec = {r['region']: r for r in csv.DictReader(open(os.path.join(E.CFG, f'ely_anchor_lcu_{year}.csv'), newline=''))}
    done = {r['region'] for r in eu}
    need = [b['region'] for b in base if b['region'] not in done]
    if sorted(need) != sorted(spec):  # the local-currency table must list exactly the regions Eurostat does not price
        raise SystemExit(f'ely_anchor_lcu_{year}.csv regions {sorted(spec)} are not the non-Eurostat regions {sorted(need)}')
    out = {r['region']: r for r in eu}
    for b in base:
        r = b['region']
        if r in out:
            continue
        s = spec[r]
        u = use.get(r, {})
        if u.get('12', 0) <= 0:
            raise SystemExit(f'{r}: no UNSD electricity final consumption')
        share = u.get('1231', 0.0) / u['12']  # household share of electricity final consumption
        # A rate given in the row itself overrides WDI (marked PROVISIONAL in the source text).
        if s['fx_value']:
            rate, fx_txt = float(s['fx_value']), f'{float(s["fx_value"]):.4f} {s["currency"]} per USD ({s["fx_note"]})'
        else:
            rate = fx[s['fx_iso']]
            fx_txt = f'{rate:.4f} {s["currency"]} per USD (WDI PA.NUS.FCRF {s["fx_iso"]} {year}, data/{f["wdi"]})'
        # Non-household price: 'price:t1+t2|price:t3' parts, each weighted by UNSD use of its listed transactions.
        num_, den, parts = 0.0, 0.0, []
        for part in s['nh_parts'].split('|'):
            price, trs = part.split(':')
            w = sum(u.get(t, 0.0) for t in trs.split('+'))
            parts.append(f'{price} on {trs} ({w:,.0f} GWh)')
            num_ += float(price) * w
            den += w
        if den <= 0:
            raise SystemExit(f'{r}: no UNSD use for the non-household weights {s["nh_parts"]}')
        nh = num_ / den
        tag = '' if s['status'] == 'verified' else 'UNVERIFIED (secondary source): '
        prov = 'PROVISIONAL rate: ' if s['fx_value'] else ''
        ys = use_year.get(r, '')
        out[r] = dict(region=r, household_share=f'{share:.4f}', household_price_usd_mwh=f'{float(s["hh_lcu_kwh"]) * 1000 / rate:.2f}',  # local currency per kWh x 1000 / (local currency per USD) = USD per MWh
                      nonhousehold_price_usd_mwh=f'{nh * 1000 / rate:.2f}',
                      share_source=f'UNSD Energy Statistics {ys} (data/unsd_energy; latest complete balance, the S11 rule): electricity (7000) households (1231) / final consumption (12)',
                      household_price_source=f'{tag}{s["hh_source"]}; {s["hh_lcu_kwh"]} {s["currency"]}/kWh at {prov}{fx_txt}; data/s13_2024_sources/',
                      nonhousehold_price_source=f'{tag}{s["nh_source"]}; {"; ".join(parts) if len(parts) > 1 else parts[0].split(" on ")[0]} = {nh:.4f} {s["currency"]}/kWh at {prov}{fx_txt}',
                      decided_by=DB, decided_at='2026-12-06', basis=b['basis'])
    path = os.path.join(E.CFG, f'ely_output_anchor_{year}.csv')
    cols = list(eu[0])  # same columns as the Eurostat rows
    with open(path, 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator='\n')
        w.writeheader()
        w.writerows(out[b['region']] for b in base)
    print(f'{len(out)} rows -> {path}')
    for b in base:
        x = out[b['region']]
        if b['region'] in spec:
            print(f'  {b["region"]}: share {b["household_share"]} -> {x["household_share"]}; hh {b["household_price_usd_mwh"]} -> {x["household_price_usd_mwh"]}; '
                  f'nh {b["nonhousehold_price_usd_mwh"]} -> {x["nonhousehold_price_usd_mwh"]} {spec[b["region"]]["status"]}')


if __name__ == '__main__':
    main(int(sys.argv[1]))
