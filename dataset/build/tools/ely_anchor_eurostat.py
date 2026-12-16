#!/usr/bin/env python3
"""Rows of config/s13/ely_output_anchor_<year>.csv that come from Eurostat and UNSD (2024 port of S13, 6 Dec 2026).

For each region whose 2022 row is Eurostat-priced, the same rule at the year:
  household_share = UNSD electricity (7000) households (1231) / final consumption (12), from the area's latest complete
                    balance (s11_energy.sources.unsd_area_file: the year's file, else the previous year's);
  household_price = Eurostat nrg_pc_204 E7000 TOT_KWH X_TAX EUR, mean of S1 and S2, at the WDI PA.NUS.FCRF EMU rate;
  nonhousehold_price = Eurostat nrg_pc_205, the same.
With --check 2022 it recomputes the 2022 rows and compares them with the committed table (each value to its rounding).

usage: python3 -I tools/ely_anchor_eurostat.py 2024 OUT.csv     |  python3 -I tools/ely_anchor_eurostat.py --check 2022
"""
# File overview: helper run by hand (and imported by ely_anchor_2024.py). Rebuilds the Eurostat-priced rows of the
# S13 electricity anchor table for a year, by the rule used for 2022. Reads Eurostat nrg_pc_204/205 prices, UNSD
# energy balances, WDI exchange rates and config/s13/ely_output_anchor_2022.csv (which regions are Eurostat-priced).
# Writes the rows to OUT.csv, or with --check compares a recomputed year with the committed table.
import csv
import os
import sys

# Folders: dataset/build, dataset/data and the S13 config folder.
BUILD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(os.path.dirname(BUILD), 'data')
CFG = os.path.join(BUILD, 'config', 's13')
A2 = {'EL': 'GR', 'UK': 'GB', 'XK': 'XK'}  # Eurostat geo codes that differ from ISO alpha-2 (Greece, United Kingdom; Kosovo kept)
# Input files by year (paths under dataset/data).
FILES = {2022: dict(hh='eurostat_energy_prices_households/nrg_pc_204_2022S1_2022S2.csv', nh='eurostat_energy_prices/nrg_pc_205_2017S1_2022S2.csv',
                    unsd=['unsd_energy/undata_energy_2022.csv'], wdi='wdi/wdi_2017_2022_extract.csv'),
         2024: dict(hh='eurostat_energy_prices_households/nrg_pc_204_2024S1_2024S2.csv', nh='eurostat_energy_prices/nrg_pc_205_2017S1_2024S2.csv',
                    unsd=['unsd_energy/undata_energy_2024.csv', 'unsd_energy/undata_energy_2023.csv'], wdi='wdi/wdi_2017_2024_extract.csv')}


UNSD_NUM = {'251': 'FRA', '382': 'ITA', '579': 'NOR', '757': 'CHE', '842': 'USA', '699': 'IND'}   # UNSD area codes off ISO 3166


# ISO alpha-2 -> alpha-3, and UNSD numeric area code -> alpha-3 (UNSD_NUM first for the areas listed there).
def iso_maps():
    a2, num = {}, dict(UNSD_NUM)
    for r in csv.DictReader(open(os.path.join(BUILD, 'config', 'prep_energy', 'iso3166_alpha.csv'), newline='')):
        a2[r['alpha2']] = r['alpha3']
        num.setdefault(r['numeric'].zfill(3), r['alpha3'])
    return a2, num


# Mean electricity price (EUR per kWh, excluding taxes, consumption band `band`) by country over the semesters of
# the year: {iso3: (mean, number of semesters)}.
def eurostat(path, year, a2, band='TOT_KWH'):
    vals = {}
    for r in csv.DictReader(open(os.path.join(DATA, path), newline='')):
        if (r['siec'], r['nrg_cons'], r['unit'], r['tax'], r['currency']) != ('E7000', band, 'KWH', 'X_TAX', 'EUR'):
            continue
        if not r['TIME_PERIOD'].startswith(str(year)):
            continue
        try:
            v = float(r['OBS_VALUE'])
        except ValueError:
            continue
        if v > 0:
            iso = a2.get(A2.get(r['geo'], r['geo']))
            if iso:
                vals.setdefault(iso, []).append(v)
    return {k: (sum(v) / len(v), len(v)) for k, v in vals.items()}


# Household share of electricity final consumption by area: {iso3: (share, 'base' or 'previous' year file)}.
def unsd_share(paths, num):
    sys.path.insert(0, BUILD)
    from s11_energy.sources import unsd_area_file   # the latest complete balance per area (the S11 rule)
    pick = unsd_area_file([os.path.join(DATA, p) for p in paths])
    hh, fc, src = {}, {}, {}
    for i, p in enumerate(paths):
        for r in csv.DictReader(open(os.path.join(DATA, p), newline='')):
            a = r['REF_AREA'].zfill(3)
            if pick.get(a) != i or r['COMMODITY'] != '7000':
                continue
            try:
                v = float(r['OBS_VALUE'])
            except ValueError:
                continue
            iso = num.get(a)
            if iso:
                src[iso] = 'base' if i == 0 else 'previous'
            if iso and r['TRANSACTION'] == '1231':
                hh[iso] = hh.get(iso, 0.0) + v
            elif iso and r['TRANSACTION'] == '12':
                fc[iso] = fc.get(iso, 0.0) + v
    return {k: (hh[k] / fc[k], src[k]) for k in hh if fc.get(k, 0) > 0}


# EUR per USD in the year (WDI PA.NUS.FCRF for the euro area, EMU).
def wdi_emu(path, year):
    for r in csv.DictReader(open(os.path.join(DATA, path), newline='')):
        if r['series'] == 'PA.NUS.FCRF' and r['iso3'] == 'EMU' and r['year'] == str(year):
            return float(r['value'])
    raise SystemExit(f'no WDI PA.NUS.FCRF EMU {year}')


# Builds the Eurostat rows for the year. Returns (rows, regions with missing data, the 2022 table rows).
def rows(year):
    f = FILES[year]
    a2, num = iso_maps()
    hh, nh = eurostat(f['hh'], year, a2), eurostat(f['nh'], year, a2)
    nh_id = eurostat(f['nh'], year, a2, 'MWH2000-19999')   # band ID where TOT_KWH is not reported (the 2022 rule: GEO, LVA, MLT)
    sh = unsd_share(f['unsd'], num)
    fx = wdi_emu(f['wdi'], year)
    base = list(csv.DictReader(open(os.path.join(CFG, 'ely_output_anchor_2022.csv'), newline='')))
    out, missing = [], []
    for b in base:
        if not b['household_price_source'].startswith('Eurostat nrg_pc_204'):
            continue
        r = b['region']
        id_band = r not in nh and r in nh_id
        if id_band:
            nh[r] = nh_id[r]
        if r not in hh or r not in nh or r not in sh:
            missing.append(f'{r} (hh {r in hh}, non-hh {r in nh}, UNSD share {r in sh})')
            continue
        unsd_note = f'UNSD Energy Statistics {year}' if sh[r][1] == 'base' else f'UNSD Energy Statistics {year - 1} (the {year} balance is incomplete: latest complete balance, the S11 rule)'
        sem = lambda n: f'mean of {year}-S1 and {year}-S2' if n == 2 else f'{year}, {n} semester(s) reported'
        out.append(dict(region=r, household_share=f'{sh[r][0]:.4f}', household_price_usd_mwh=f'{hh[r][0] * 1000 / fx:.2f}',  # EUR per kWh x 1000 / (EUR per USD) = USD per MWh
                        nonhousehold_price_usd_mwh=f'{nh[r][0] * 1000 / fx:.2f}',
                        share_source=f'{unsd_note} (data/unsd_energy): electricity (7000) households (1231) / final consumption (12)',
                        household_price_source=f'Eurostat nrg_pc_204 ({os.path.dirname(f["hh"])}) E7000 TOT_KWH X_TAX EUR, {sem(hh[r][1])}, at {fx:.4f} EUR per USD (WDI PA.NUS.FCRF EMU {year})',
                        nonhousehold_price_source=f'Eurostat nrg_pc_205 ({os.path.dirname(f["nh"])}) E7000 {"MWH2000-19999 (band ID; TOT_KWH not reported)" if id_band else "TOT_KWH"} X_TAX EUR, {sem(nh[r][1])}, at {fx:.4f} EUR per USD (WDI PA.NUS.FCRF EMU {year})',
                        decided_by='builder', decided_at='2026-12-06',
                        basis=b['basis']))
    return out, missing, base


if __name__ == '__main__':
    if sys.argv[1] == '--check':
        out, missing, base = rows(int(sys.argv[2]))
        b = {x['region']: x for x in base}
        # Tolerances: half a unit of the last printed decimal (4 decimals for the share, 2 for prices), plus a little.
        bad = [(x['region'], k, x[k], b[x['region']][k]) for x in out for k in ('household_share', 'household_price_usd_mwh', 'nonhousehold_price_usd_mwh')
               if abs(float(x[k]) - float(b[x['region']][k])) > (0.00051 if k == 'household_share' else 0.011)]
        print(f'{len(out)} rows recomputed; {len(bad)} differ; missing {missing}')
        for x in bad:
            print('  ', x)
    else:
        out, missing, _ = rows(int(sys.argv[1]))
        with open(sys.argv[2], 'w', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=list(out[0]), lineterminator='\n')
            w.writeheader()
            w.writerows(out)
        print(f'{len(out)} rows -> {sys.argv[2]}; missing {missing}')
