# File: s02_capital/gdp_official.py. Helper of stage S02 (macro totals) for choice gdp_lcu_official_rate.
# Purpose: for listed economies (Cuba), take GDP, C, G and GFCF in national currency from the UN SNA table 1.1
# extract (data_file per row) and convert them to USD million at a listed official rate, or at a rate computed
# with the UNSD AMA "PARE" method (pare_rate below). Reads config/s02/gdp_official_rate_2022.csv. Returns dicts.
# Switch: config/s02/s02_choices.csv row gdp_lcu_official_rate (ON value or 'off').
"""Beta v5 Cuba (S02 choice gdp_lcu_official_rate): GDP from the national statistics office's own national-currency
accounts, converted at a listed official rate.

UN AMA converts Cuban GDP at the old 1 CUP = 1 USD peg (AMA 147.1 bn USD in 2022), and its national-currency series (147.1
bn CUP) is not the series ONEI reports after the 2021 currency unification: ONEI's own 2022 GDP, as reported to UNSD
(UN SNA table 1.1, series 300), is 633.4 bn CUP. Neither WDI nor the IMF WEO publishes a USD GDP for Cuba. With the
choice on, each economy in config/s02/gdp_official_rate_2022.csv takes GDP, household consumption, government consumption
and GFCF from the official table, divided by the listed official rate (Cuba: 24 CUP per USD, the Banco Central de Cuba rate
for 2022). The choice of rate is ours (labelled departure; GTAP 12 ch.7 takes GDP from WDI, then UN sources).
"""
import os as _os
import sys as _sys
# Put build/lib on sys.path so the decider helper can be imported.
_LIB = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
if _LIB not in _sys.path:
    _sys.path.append(_LIB)
import decider as D  # noqa: E402  lib/decider.py: config rows with or without a decider column
import csv

CHOICE = 'gdp_lcu_official_rate'
ON = 'listed_economies_official_lcu_gdp_and_expenditure_at_the_listed_official_rate'
VALUES = (ON, 'off')
# Columns of the rate table: one row per economy; lcu_per_usd is national currency units per US dollar.
COLUMNS = ('iso3', 'year', 'lcu_per_usd', 'rate_source', 'data_file', 'decided_by', 'decided_at', 'basis')
# 2024 build (decided 30 Nov 2026): rate_method 'pare' computes the rate from the data (UNSD AMA methodology, section E,
# paras 20-24: the base-year rate moved by the national GDP deflator relative to the US GDP deflator); lcu_per_usd is blank
COLUMNS_PARE = COLUMNS + ('rate_method', 'pare_base_year', 'pare_base_rate')
# S02 variable -> (SNA code, item text) in UN SNA table 1.1
# '*' in 'B.1*g' is part of the UN code as printed, not a wildcard; matching below is exact on code and item text.
ITEMS = {'GDP': ('B.1*g', 'Equals: GROSS DOMESTIC PRODUCT'), 'C': ('P.3', 'Household final consumption expenditure'),
         'G': ('P.3', 'General government final consumption expenditure'), 'I': ('P.51', 'Gross fixed capital formation')}


def load_rows(path):
    """config/s02/gdp_official_rate_2022.csv -> {iso3: row}; stop on a missing column, source or attribution or a rate <= 0."""
    with open(path, newline='') as fh:
        rd = csv.DictReader(fh)
        if not (D.header_ok(rd.fieldnames, COLUMNS) or D.header_ok(rd.fieldnames, COLUMNS_PARE)):
            raise SystemExit(f'{path}: columns {rd.fieldnames} are not {COLUMNS} (or with {COLUMNS_PARE[len(COLUMNS):]})')
        rows = list(rd)
    out = {}
    for r in rows:
        # Each economy once, with a rate source, a data file and an attribution.
        if r['iso3'] in out or not D.filled(r, ('rate_source', 'data_file', 'decided_by', 'decided_at')):
            raise SystemExit(f'{path}: row {r["iso3"]} is listed twice or has no source or attribution')
        # PARE rows: the base year must precede the row year and the base rate must be positive.
        if r.get('rate_method', '').strip() == 'pare':
            if not (int(r['pare_base_year']) < int(r['year']) and float(r['pare_base_rate']) > 0):
                raise SystemExit(f'{path}: {r["iso3"]} PARE needs a base year before the row year and a positive base rate')
        elif not float(r['lcu_per_usd']) > 0:
            raise SystemExit(f'{path}: {r["iso3"]} rate must be positive')
        out[r['iso3']] = r
    return out


def read_table(path, iso3, year):
    """{S02 variable: value in national currency} from a UN SNA table 1.1 extract (columns iso3, item, code, year, value_lcu).
    Stops when an item is missing or listed twice."""
    got = {}
    with open(path, newline='') as fh:
        for r in csv.DictReader(fh):
            if r['iso3'] != iso3 or int(r['year']) != year:
                continue
            # A row is kept only if both the SNA code and the item text match exactly; C and G share code P.3 and are told
            # apart by the item text.
            for k, (code, item) in ITEMS.items():
                if r['code'] == code and r['item'].strip() == item:
                    if k in got:
                        raise SystemExit(f'{path}: {iso3} {year} {item} listed twice')
                    got[k] = float(r['value_lcu'])
    miss = [k for k in ITEMS if k not in got]
    if miss:
        raise SystemExit(f'{path}: {iso3} {year} has no {miss}')
    return got


def to_musd(values, lcu_per_usd):
    # v / rate gives USD; / 1e6 gives USD million.
    """National currency units -> USD million."""
    return {k: v / float(lcu_per_usd) / 1e6 for k, v in values.items()}


def pare_rate(base_rate, lcu_now, lcu_base, real_now, real_base, us_cur_now, us_cur_base, us_con_now, us_con_base):
    # Arguments: base_rate = x_b, the rate in the PARE base year; lcu_* = national-currency GDP at current prices,
    # real_* = GDP at constant prices (now = year t, base = year b); us_cur_* and us_con_* = US GDP at current and
    # constant prices. Returns (PARE rate for year t, national deflator ratio d_t/d_b, US deflator ratio).
    """UNSD AMA methodology section E para 24: PARE_t = x_b x (d_t / d_b) / (dUS_t / dUS_b), deflator d = current / constant.
    The national deflator ratio is the official national-currency GDP ratio over the real GDP ratio."""
    d = (lcu_now / lcu_base) / (real_now / real_base)
    dus = (us_cur_now / us_cur_base) / (us_con_now / us_con_base)
    return base_rate * d / dus, d, dus
