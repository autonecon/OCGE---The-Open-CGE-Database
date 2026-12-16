"""tariff_usa_fuel_specific_ave (decided 2026-12-06): AVEs of the US specific duties on crude oil and refined fuels
(HTS headings 2709 and 2710) computed the standard GTAP way instead of taking the UNCTAD AVEs printed in TRAINS.

GTAP 12 ch.11B (MAcMap): the AVE of a specific rate is the duty over a unit value, and the HS6 rate is the simple
average of all national tariff lines in the HS6. Here:
- national lines: the HTS legal (8-digit) lines of the base year's HTS JSON under the HS6, each with its general
  (MFN) column: cents per barrel, percent, cents per kg plus percent, or Free;
- unit value: the base year's BACI US imports (all partners, value over quantity in tonnes): HS 270900 for crude
  and HS 271000 (where BACI books all of 2710) for refined fuels;
- barrels per tonne: Energy Institute Statistical Review 'Approximate conversion factors': crude oil 7.33 (worldwide
  average gravity); oil products 8.0577 (product basket), the basket matching the one 2710 unit value.

The TRAINS 2023 UNCTAD AVEs on these lines (e.g. 271012 5.77 to 6.01 percent; motor fuel lines 1.8 percent and more)
are several times the statutory duty over any 2022-2024 fuel price (52.5 cents/bbl over about 80 USD/bbl is
0.65 percent), and booked US chapter 27 duty was 12.8 times Census calculated duty (2024 run K).
"""
# ---------------------------------------------------------------------------------------------
# s10_tariffs/usa_fuel.py: US crude oil and refined fuel AVEs (method in the module docstring above).
# Reads: the base year's HTS JSON file and BACI US import values and quantities for HS 270900 and 271000.
# Changes: the US schedule's HS6 rates under headings 2709 and 2710 (in place).
# Returns: report rows (HEADER) for the caller to write.
# Switch: choice tariff_usa_fuel_specific_ave.
# ---------------------------------------------------------------------------------------------
import json
import re

# Barrels per tonne: crude 7.33, products 8.0577 (Energy Institute, as cited).
BBL_PER_TONNE = {'crude': 7.33, 'products': 8.057701639134846}   # EI 'Approximate conversion factors'
# HTS heading -> (BACI HS6 used for its unit value, product kind).
HEADINGS = {'2709': ('270900', 'crude'), '2710': ('271000', 'products')}

# Rate texts handled: '<x>¢/bbl', '<x>%', '<x>¢/kg + <y>%' and 'Free'.
_CBBL = re.compile(r'^([\d.]+)¢/bbl$')
_PCT = re.compile(r'^([\d.]+)%$')
_CKG_PCT = re.compile(r'^([\d.]+)¢/kg\s*\+\s*([\d.]+)%$')


# AVE (percent) of one general rate at a unit value:
#   cents per barrel: 100 x (cents / 100) / (USD per tonne / barrels per tonne);
#   cents per kg plus percent: 100 x (cents / 100) / (USD per tonne / 1000) + percent;
#   percent as printed; Free = 0. Any other text returns None (the caller then stops).
def line_ave(general, usd_per_tonne, bbl_per_tonne):
    """AVE in percent of one HTS general rate at a unit value (USD per tonne); None if the text is not handled."""
    g = (general or '').strip()
    if g == 'Free':
        return 0.0
    m = _PCT.match(g)
    if m:
        return float(m.group(1))
    m = _CBBL.match(g)
    if m:
        usd_per_bbl = usd_per_tonne / bbl_per_tonne
        return 100.0 * (float(m.group(1)) / 100.0) / usd_per_bbl
    m = _CKG_PCT.match(g)
    if m:
        return 100.0 * (float(m.group(1)) / 100.0) / (usd_per_tonne / 1000.0) + float(m.group(2))
    return None


# 8-digit HTS lines under the headings with a non-blank general rate, grouped by HS6. Where the JSON
# lists an 8-digit line more than once (e.g. under 10-digit statistical lines), the first is kept.
def hts_lines(path, prefixes=('2709', '2710')):
    """{hs6: [(hts8, general)]}: the HTS legal lines with a general rate under the headings."""
    out = {}
    seen = set()
    for r in json.load(open(path, encoding='utf-8')):
        code = (r.get('htsno') or '').replace('.', '')
        gen = (r.get('general') or '').strip()
        if len(code) < 8 or code[:4] not in prefixes or not gen:
            continue
        h8 = code[:8]
        if h8 in seen:
            continue
        seen.add(h8)
        out.setdefault(code[:6], []).append((h8, gen))
    return out


# Unit value per product kind: 1000 x value (thousand USD) / quantity (tonnes) = USD per tonne.
# Stops the run if the quantity is zero.
def unit_values(baci_vq):
    """{'crude': USD/t, 'products': USD/t} from {(hs22): [thousand USD, tonnes]} of US imports."""
    out = {}
    for head, (hs, kind) in HEADINGS.items():
        v, q = baci_vq.get(hs, (0.0, 0.0))
        if q <= 0:
            raise SystemExit(f'usa_fuel: BACI US imports of {hs} carry no quantity')
        out[kind] = 1000.0 * v / q
    return out


# Per HS6: rate = simple mean of the AVEs of its HTS lines. Any specific-duty marker is removed and the
# source is recorded as usa_fuel_specific_ave.
def apply(sch, hts_path, baci_vq, log):
    """Set the US schedule's 2709/2710 HS6 rates to the simple average of the statutory line AVEs.
    Returns report rows [hs6, n lines, lines, trains rate, new rate, unit value, bbl per tonne]."""
    uv = unit_values(baci_vq)
    rows = []
    for hs6, lines in sorted(hts_lines(hts_path).items()):
        kind = HEADINGS[hs6[:4]][1]
        aves = []
        for h8, gen in lines:
            a = line_ave(gen, uv[kind], BBL_PER_TONNE[kind])
            if a is None:
                raise SystemExit(f'usa_fuel: HTS {h8} general rate {gen!r} is not handled')
            aves.append((h8, gen, a))
        new = sum(a for _, _, a in aves) / len(aves)
        old = sch.rate.get(hs6)
        sch.specific.pop(hs6, None)
        sch.set(hs6, new, 'usa_fuel_specific_ave')
        if hasattr(sch, 'src'):
            sch.src[hs6] = 'usa_fuel_specific_ave'
        rows.append([hs6, len(aves), '; '.join(f'{h8} {gen} = {a:.3f}%' for h8, gen, a in aves),
                     '' if old is None else f'{old:.4f}', f'{new:.4f}', f'{uv[kind]:.2f}', f'{BBL_PER_TONNE[kind]}'])
    log(f'USA fuel AVEs (GTAP specific-duty method): ' + ', '.join(f'{r[0]} {r[3] or "-"} -> {r[4]}%' for r in rows)
        + f'; unit values crude {uv["crude"]:.1f}, products {uv["products"]:.1f} USD/t')
    return rows


# Column headers of the report written by the caller.
HEADER = ['hs6', 'n_lines', 'lines_and_aves', 'trains_rate_pct', 'rate_used_pct', 'baci_unit_value_usd_per_tonne',
          'bbl_per_tonne']
