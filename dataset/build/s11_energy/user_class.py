# ---------------------------------------------------------------------------
# S11 energy: user-class prices (choice user_class_prices).
#
# What it does: gives UNSD household and power-plant shares of use of
# electricity and gas, reads the household and all-customer price rows of
# config/s11/user_class_prices.csv, and forms the volume-weighted basic price
# over use classes described below.
# What it reads: the UNSD energy file and config/s11/user_class_prices.csv.
# What it returns: shares, rows and prices; s11_energy.py applies them to
# directly sourced purchasers' prices and writes user_class_prices_s11.csv.
# ---------------------------------------------------------------------------
"""S11 choice user_class_prices (data-2024 direct-price consistency pass; decided 2026-12-02 15:58 UTC, go via the independent review
review): every directly sourced purchasers' price of electricity and gas follows GTAP 12 ch.12 §12.3.8, the basic price
as the volume-weighted average over use classes of the basic prices from purchasers' prices (eq. 2, BP = PP / (1 + MR),
margin rates of Table 12.8: electricity 0 in every class; gas 1.30 industrial, 2.00 household).

Use classes and weights (our reading, labelled): households, utilities (gas to power plants only) and the rest (industry,
commerce, public services, non-energy use) at the region's industrial price; weights are UNSD 2022 volume shares,
households (1231) over final consumption (12), for gas over final consumption + non-energy use (11) + electricity and heat
plants (088). Utilities (power plants) take the industrial basic price (QA Q3 option a, 3 Dec 2026), our assumption.
The same two-class rule applies wherever a household series exists (as for Russia, official_prices rus_ely_tariff), so a
source's all-customer total is not used when its household price is in hand (it would price commerce at its own rate).
Where a source publishes only one revenue-over-volume average over all customers (HKG, OMN), that average is the price
(kind all_classes). Where no household or all-customer series is in hand the price stays the
industrial one and is tagged industrial_only.

Household series: Eurostat nrg_pc_204 (electricity, band DC 2,500-4,999 kWh) and nrg_pc_202 (gas, band D2 20-199 GJ),
X_TAX, mean of 2022-S1 and 2022-S2, the medium reference consumers as the industrial side uses band ID / I3; listed rows of
config/s11/user_class_prices.csv (household or all_classes, each with its saved file)."""
import os as _os
import sys as _sys
# Make lib/ importable when this module is imported on its own.
_LIB = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
if _LIB not in _sys.path:
    _sys.path.append(_LIB)
import decider as D  # noqa: E402  lib/decider.py: config rows with or without a decider column
import csv

from .sources import _unsd_rows, OWN_USE_COMBINATION_AREAS

MARGIN_HOUSEHOLD = {'gas': 2.00, 'ely': 0.0}       # GTAP 12 ch.12 Table 12.8
MARGIN_UTILITIES = {'gas': 0.73, 'ely': 0.0}       # Table 12.8 utilities column; not used since QA Q3 (a), 3 Dec 2026
MARGIN_INDUSTRIAL = {'gas': 1.30, 'ely': 0.0}
# Eurostat household tables, consumption band and unit for each good.
EUROSTAT_HH = {'ely': ('nrg_pc_204', 'KWH2500-4999', 'KWH'), 'gas': ('nrg_pc_202', 'GJ20-199', 'GJ_GCV')}
UNSD_CODE = {'ely': ('7000', 'GWHR'), 'gas': ('3000', 'TJ')}
HOUSEHOLDS, FINAL, NON_ENERGY, POWER_PLANTS = '1231', '12', '11', '088'  # UNSD transaction codes
COLUMNS = ('commodity', 'region', 'year', 'kind', 'value', 'unit', 'fx_iso3', 'measure', 'tax_basis', 'source', 'file',
           'decided_by', 'decided_at', 'basis')
KINDS = ('household', 'all_classes')


def household_shares(path, num_to_iso3):
    """{(commodity, iso3): (household share, power-plant share, denominator)} for ely and gas, UNSD 2022. Gas: the
    denominator is final consumption + non-energy use (feedstock, priced as industry) + power plants (review finding 3)."""
    out = {}
    # Gas denominator: final consumption + non-energy use + power plants;
    # electricity: final consumption only. Shares are clipped to at most 1.
    num_to_iso3 = {**num_to_iso3, **OWN_USE_COMBINATION_AREAS}     # UNSD reports FRA, ITA, NOR, CHE under its own area codes
    for c, (code, unit) in UNSD_CODE.items():
        parts = {}
        trs = (HOUSEHOLDS, FINAL) + ((NON_ENERGY, POWER_PLANTS) if c == 'gas' else ())
        for area, tr, v in _unsd_rows(path, code, trs, unit):
            iso = num_to_iso3.get(area)
            if iso:
                parts.setdefault(iso, {})[tr] = parts.setdefault(iso, {}).get(tr, 0.0) + v
        for iso, p in parts.items():
            pp = max(p.get(POWER_PLANTS, 0.0), 0.0) if c == 'gas' else 0.0
            den = max(p.get(FINAL, 0.0), 0.0) + pp + (max(p.get(NON_ENERGY, 0.0), 0.0) if c == 'gas' else 0.0)
            hh = max(p.get(HOUSEHOLDS, 0.0), 0.0)
            if den > 0:
                out[(c, iso)] = (min(hh / den, 1.0), min(pp / den, 1.0), den)
    return out


# Reads the rows of the base year; stops on a bad header, kind or good.
def read_rows(path, year):
    rows = []
    with open(path, newline='') as fh:
        for r in csv.DictReader(fh):
            if not D.header_ok(tuple(r), COLUMNS):
                raise SystemExit(f'{path}: columns {tuple(r)} are not {COLUMNS}')
            if r['kind'] not in KINDS or r['commodity'] not in ('ely', 'gas'):
                raise SystemExit(f'{path}: bad row {r}')
            if int(r['year']) == year:
                rows.append(r)
    return rows


# The u argument is kept for the call signature; power plants take the
# industrial basic price, so the formula reduces to the line below.
def weighted(p_ind_basic, pp_household, h, commodity, u=0.0):
    """§12.3.7-12.3.8: (1 - h - u) x industrial basic + u x utilities basic + h x household basic. Utilities (gas to power
    plants, share u) have no price series of their own here: they take the industrial BASIC price (QA answer Q3 option a,
    the independent review 2026-12-03). The earlier reading (industrial purchasers' price over 1 + the utilities margin 0.73) made
    the utilities basic price 2.30 / 1.73 = 1.33 x the industrial basic price, which no source supports. Power-plant volume
    stays in the denominator, so households are not over-weighted. Household basic = household PP / (1 + MR_household)."""
    return (1.0 - h) * p_ind_basic + h * pp_household / (1.0 + MARGIN_HOUSEHOLD[commodity])
