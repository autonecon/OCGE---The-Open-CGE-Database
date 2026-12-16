# ---------------------------------------------------------------------------
# S11 energy: official prices (choice official_prices).
#
# What it does: loads config/s11/official_prices.csv, keeps the rows of the
# base year that are class A or B and checked against the saved primary
# file, and writes their values over the typed rows of the three price
# tables named below. It also lists typed rows still in force whose source
# class is C (price_source_class.csv), for check S11-Hclassc.
# What it returns: used rows, left-out rows and change lists; it changes
# the given tables in place and writes no file.
# ---------------------------------------------------------------------------
"""Source review 2026-12-02 (Decision: every value read off web text is backed by an official dataset where one exists).

config/s11/official_prices.csv holds official 2022 and 2024 prices, each with its table and cell, tax basis, source class
(A dataset, B official document) and a saved copy. With the choice official_prices on (v5.6 and the 2024 build), the rows
of the base year that were checked against the saved primary file replace the typed rows of three tables:
transcribed_prices_2022.csv (target transcribed), electricity_tariffs_2022.csv (target ely_tariff) and
ely_industrial_prices_2022.csv (target ely_class). With it off (v5.5) nothing changes.

config/s11/price_source_class.csv gives the source class of every typed row of those three tables (from the source
register). source_class_c lists the rows still in force whose class is C (web text, news, trade press, commercial site).
"""
import os as _os
import sys as _sys
# Make lib/ importable when this module is imported on its own.
_LIB = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
if _LIB not in _sys.path:
    _sys.path.append(_LIB)
import decider as D  # noqa: E402  lib/decider.py: config rows with or without a decider column
import csv

OFFICIAL_COLUMNS = ('item', 'target', 'region', 'commodity', 'year', 'value', 'unit', 'fx_iso3', 'income_group', 'measure',
                    'tax_basis', 'source_class', 'checked', 'source', 'table_cell', 'url', 'saved_file', 'decided_by',
                    'decided_at', 'basis')
CLASS_COLUMNS = ('table', 'key', 'source_class', 'register')
TARGETS = ('transcribed', 'ely_tariff', 'ely_class')
# Values of the "checked" column: rows read against the saved primary file
# are used; other listed values wait for that check.
CHECKED_USED = ('checked_primary',)   # rows read against the saved primary file; secondary_only rows wait for that check
CHECKED_ALL = ('checked_primary', 'secondary_only')
TABLE_OF = {'transcribed': 'transcribed_prices_2022.csv', 'ely_tariff': 'electricity_tariffs_2022.csv',
            'ely_class': 'ely_industrial_prices_2022.csv'}
ROUTE_TABLE = 'energy_route_observed.csv'


# Key of an observed energy route: exporter-importer-commodity.
def route_key(r):
    return f'{r["exporter"]}-{r["importer"]}-{r["commodity"]}'


# Reads a config table and checks its header.
def read_rows(path, columns):
    with open(path, newline='') as fh:
        rd = csv.DictReader(fh)
        if not D.header_ok(rd.fieldnames, columns):
            raise SystemExit(f'{path}: columns {rd.fieldnames} are not {columns}')
        return list(rd)


def load_official(path, year):
    """Rows of the base year that are used: source class A or B and checked against the saved primary file.
    Returns (used rows, rows of the year left out with the reason)."""
    used, left = [], []
    seen = set()
    # Every row: a known target, class A or B, all required fields filled, an
    # allowed checked value, and one row per (item, year).
    for r in read_rows(path, OFFICIAL_COLUMNS):
        if r['target'] not in TARGETS:
            raise SystemExit(f'official_prices.csv: {r["item"]} has unknown target {r["target"]!r}')
        if r['source_class'] not in ('A', 'B'):
            raise SystemExit(f'official_prices.csv: {r["item"]} {r["year"]} is class {r["source_class"]!r}; only A or B may be listed')
        for col in D.required(('value', 'unit', 'source', 'table_cell', 'url', 'saved_file', 'tax_basis', 'decided_by', 'decided_at'), r):
            if not str(r[col]).strip():
                raise SystemExit(f'official_prices.csv: {r["item"]} {r["year"]} has no {col}')
        if r['checked'] not in CHECKED_ALL:
            raise SystemExit(f'official_prices.csv: {r["item"]} {r["year"]} checked {r["checked"]!r} is not one of {CHECKED_ALL}')
        k = (r['item'], r['year'])
        if k in seen:
            raise SystemExit(f'official_prices.csv: two rows for {k}')
        seen.add(k)
        if int(r['year']) != int(year):
            continue
        (used if r['checked'] in CHECKED_USED else left).append(r)
    return used, [(r, f'checked {r["checked"]}') for r in left]


def apply_official(rows, transcribed, tariff_tab, ely_cls_tab):
    """Replace the typed values in place. Returns [(target, key, old, new, unit)]."""
    out = []
    # One official row per target and key in a year.
    keys = [(r['target'], r['item'] if r['target'] == 'transcribed' else r['region']) for r in rows]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        raise SystemExit(f'official_prices.csv: two rows of one year for {dup}')
    tariff = {t['region']: t for t in tariff_tab}
    cls = {t['region']: t for t in ely_cls_tab}
    for r in rows:
        src = f'{r["source"]}; {r["table_cell"]} (official_prices.csv, source review 2026-12-02)'
        if r['target'] == 'transcribed':
            it = transcribed.get(r['item'])
            if it is None:
                raise SystemExit(f'official_prices.csv: no transcribed item {r["item"]!r}')
            if (it['commodity'], it['region'], it['unit'], it['fx_iso3']) != (r['commodity'], r['region'], r['unit'], r['fx_iso3']):
                raise SystemExit(f'official_prices.csv: {r["item"]} commodity, region, unit or fx differ from transcribed_prices_2022.csv')
            out.append(('transcribed', r['item'], it['value'], r['value'], r['unit']))
            it['value'] = r['value']
            it['basis'] = src
        elif r['target'] == 'ely_tariff':
            if r['commodity'] != 'ely' or r['unit'] != 'LCU/kWh':
                raise SystemExit(f'official_prices.csv: {r["item"]} must be ely in LCU/kWh')
            t = tariff.get(r['region'])
            if t is None:
                raise SystemExit(f'official_prices.csv: {r["region"]} is not in electricity_tariffs_2022.csv')
            old = f'{t["value"]} {t["unit"]}' if str(t['value']).strip() else 'income-group average'
            if r['income_group'] and t['income_group'] and r['income_group'] != t['income_group']:
                raise SystemExit(f'official_prices.csv: {r["region"]} income group {r["income_group"]} vs {t["income_group"]}')
            # an official row with fx_iso3 is converted at WDI; one without keeps the table's own rate (TWN: CBC 29.805, no WDI)
            # A row without fx_iso3 keeps the tariff table's own exchange rate.
            fx_own = '' if r['fx_iso3'] else str(t.get('fx_lcu_per_usd', '')).strip()
            if not r['fx_iso3'] and not fx_own:
                raise SystemExit(f'official_prices.csv: {r["item"]} has no fx_iso3 and {r["region"]} has no rate in the tariff table')
            t.update(value=r['value'], unit='LCU/kWh', fx_iso3=r['fx_iso3'], fx_lcu_per_usd=fx_own, source=src, url=r['url'],
                     tax_basis=r['tax_basis'], basis=r['basis'])
            out.append(('ely_tariff', r['region'], old, r['value'], r['unit']))
        else:
            t = cls.get(r['region'])
            if t is None:
                raise SystemExit(f'official_prices.csv: {r["region"]} is not in ely_industrial_prices_2022.csv')
            old = f'{t["value"]} {t["unit"]} used={t["used"]}'
            t.update(value=r['value'], unit=r['unit'], fx_iso3=r['fx_iso3'], measure=r['measure'], used='yes', source=src,
                     url=r['url'], basis=r['basis'])
            out.append(('ely_class', r['region'], old, r['value'], r['unit']))
    return out


def source_class_c(path, transcribed, tariff_tab, ely_cls_tab, replaced, routes=(), route_table=ROUTE_TABLE):
    """Typed rows in force whose source class is C and which no official row replaced: [(table, key)].
    routes: the rows of energy_route_observed.csv in force (empty when that choice is off)."""
    # Rows in force: every transcribed item, tariffs with a value, class rows
    # marked used, and observed routes in force. Each needs a class unless an
    # official row replaced it.
    cls = {(r['table'], r['key']): r['source_class'] for r in read_rows(path, CLASS_COLUMNS)}
    rep = {(TABLE_OF[t], k) for t, k, *_ in replaced}
    live = ([(TABLE_OF['transcribed'], k) for k in transcribed]
            + [(TABLE_OF['ely_tariff'], t['region']) for t in tariff_tab if str(t['value']).strip()]
            + [(TABLE_OF['ely_class'], t['region']) for t in ely_cls_tab if t['used'] == 'yes']
            + [(route_table, route_key(r)) for r in routes])
    missing = [k for k in live if k not in cls and k not in rep]   # a replaced row takes the class of its official row
    if missing:
        raise SystemExit(f'price_source_class.csv has no class for {missing}')
    return [k for k in live if k not in rep and cls[k] == 'C']
