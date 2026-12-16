"""S10-Hyear: 2022 against 2024 applied tariffs (decided 2026-12-03 06:27 UTC: "if there's any big tariff changes, and
explain those, because that could be like an error flag"). Base year 2024 only.

Reads the frozen 2022 build (v5.5, dataset/stages/S10_tariffs_taxes/output/duty_bilateral_s10.csv.gz, read only) and
this run's duty_bilateral_s10.csv.gz. Trade-weighted applied rate = sum of duty / sum of CIF imports:
- importer by sector, and importer total (all goods);
- at each year's own bilateral weights, and the 2024 bilateral rates at 2022 bilateral weights (so that a change can be
  split into rate and trade-weight parts).
Flag: |change| > 2 percentage points, or > 25 percent of the 2022 rate with |change| >= 0.5 pp, on cells with at least
0.1 bn of 2024 imports (THRESHOLDS). A flag whose 2024 rates at 2022 weights breach neither test and stay within 0.5 pp
of the 2022 rate is explained automatically as a trade-weight shift. Each flag needs a row in
config/s10/tariff_change_explanations_2024.csv (importer, sector or *, cause, source); a flag without one fails the stage.
"""
# ---------------------------------------------------------------------------------------------
# s10_tariffs/year_compare.py: check S10-Hyear (method in the module docstring above).
# Reads: the frozen 2022 duty_bilateral_s10.csv.gz, this run's 2024 one and
#   config/s10/tariff_change_explanations_2024.csv.
# Returns: comparison rows (HEADER) and flag counts; the caller writes the file and fails the stage on
#   any unexplained flag. Runs only at base year 2024.
# ---------------------------------------------------------------------------------------------
# Adds the shared lib folder to the import path so lib/decider.py can be imported.
import os as _os
import sys as _sys
_LIB = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
if _LIB not in _sys.path:
    _sys.path.append(_LIB)
import decider as D  # noqa: E402  lib/decider.py: config rows with or without a decider column
import csv
import gzip
from collections import defaultdict

# Flag thresholds: pp = absolute change in percentage points, rel = relative change, rel_min_pp =
# smallest change for the relative test, min_imports_musd = smallest 2024 imports (USD million),
# auto_pp = band for the automatic trade-weight explanation. Set by project decision (see below);
# no outside source.
THRESHOLDS = {'pp': 2.0, 'rel': 0.25, 'rel_min_pp': 0.5, 'min_imports_musd': 100.0, 'auto_pp': 0.5}
# decided 2026-12-04 (the independent review QA of the 3 Dec proposals): the relative test counts only with a change of at least
# 0.5 pp (was 0.1); a flag is explained as a trade-weight shift automatically only when the 2024 rates at 2022 weights
# breach neither test and stay within 0.5 pp of the 2022 rate.


# True if the change r_new - r_old (percent) is above 2 pp, or above 25 percent of r_old while at least
# 0.5 pp. Missing rates never breach. A zero old rate has no relative test.
def breach(r_old, r_new):
    if r_old is None or r_new is None:
        return False
    ch = r_new - r_old
    rel = ch / r_old if r_old > 1e-9 else None
    return abs(ch) > THRESHOLDS['pp'] or (rel is not None and abs(rel) > THRESHOLDS['rel'] and abs(ch) >= THRESHOLDS['rel_min_pp'])
# Columns of the explanation file, the allowed causes and the output header.
EXPL_COLUMNS = ('importer', 'sector', 'cause', 'source', 'decided_by', 'decided_at')
CAUSES = ('new_mfn_schedule', 'agreement_in_force', 'gsp_change', 'hs_remap', 'trade_weight_shift', 'source_switch',
          'error_fixed', 'other')
HEADER = ['importer', 'sector', 'imports_2022_musd', 'imports_2024_musd', 'rate_2022_pct', 'rate_2024_pct',
          'rate_2024_at_2022_weights_pct', 'change_pp', 'change_rel', 'weight_part_pp', 'flag', 'explained', 'cause', 'source']


# Reads one bilateral duty file: duty and CIF imports (USD million) per importer, exporter and sector.
def read_bilateral(path):
    """{(importer, exporter, sector): (duty, vcif)} in million USD."""
    out = {}
    with gzip.open(path, 'rt', newline='') as fh:
        for r in csv.DictReader(fh):
            out[(r['importer'], r['exporter'], r['sector'])] = (float(r['duty_musd']), float(r['vcif_musd']))
    return out


# Reads the explanation file; stops the run on wrong columns, an unknown cause or a blank source.
# Returns {(importer, sector or '*'): row}.
def read_explanations(path):
    out = {}
    with open(path, newline='', encoding='utf-8') as fh:
        rd = csv.DictReader(fh)
        if not D.header_ok(rd.fieldnames, EXPL_COLUMNS):
            raise SystemExit(f'{path}: columns {rd.fieldnames} are not {EXPL_COLUMNS}')
        for r in rd:
            if r['cause'] not in CAUSES:
                raise SystemExit(f'{path}: {r["importer"]} {r["sector"]} cause {r["cause"]!r} is not one of {CAUSES}')
            if not r['source'].strip():
                raise SystemExit(f'{path}: {r["importer"]} {r["sector"]} has no source')
            out[(r['importer'], r['sector'])] = r
    return out


# Per (importer, sector) and per importer total ('*'), sums 2022 and 2024 duty and CIF and the 2024
# bilateral rates weighted by 2022 CIF. Domestic cells (importer = exporter) are skipped.
#   rate_y = 100 x duty_y / CIF_y; rate at 2022 weights = 100 x sum(r24_b x CIF22_b) / CIF22;
#   weight part = rate_2024 - rate at 2022 weights.
# A cell is flagged when its 2024 imports reach min_imports_musd and the rates breach the test.
def compare(path22, path24, expl_path):
    """Returns (rows, n_flags, n_unexplained, unexplained keys)."""
    a, b = read_bilateral(path22), read_bilateral(path24)
    expl = read_explanations(expl_path)
    agg = defaultdict(lambda: [0.0] * 5)    # (imp, sec): duty22, cif22, duty24, cif24, duty24 at 2022 weights
    for key in set(a) | set(b):
        imp, exp, sec = key
        if imp == exp:
            continue
        d22, c22 = a.get(key, (0.0, 0.0))
        d24, c24 = b.get(key, (0.0, 0.0))
        r24 = d24 / c24 if c24 > 0 else None
        for k in ((imp, sec), (imp, '*')):
            s = agg[k]
            s[0] += d22
            s[1] += c22
            s[2] += d24
            s[3] += c24
            # A partner with no 2024 imports has no 2024 rate and adds nothing to the 2022-weight sum.
            if r24 is not None:
                s[4] += r24 * c22
    rows, flags, unexplained = [], 0, []
    for (imp, sec), (d22, c22, d24, c24, f24) in sorted(agg.items()):
        r22 = 100 * d22 / c22 if c22 > 0 else None
        r24 = 100 * d24 / c24 if c24 > 0 else None
        rf = 100 * f24 / c22 if c22 > 0 else None
        ch = (r24 - r22) if (r22 is not None and r24 is not None) else None
        rel = (ch / r22) if (ch is not None and r22 > 1e-9) else None
        wpart = (r24 - rf) if (r24 is not None and rf is not None) else None
        flag = c24 >= THRESHOLDS['min_imports_musd'] and breach(r22, r24)
        e = expl.get((imp, sec))
        if flag and e is None and rf is not None and not breach(r22, rf) and abs(rf - r22) <= THRESHOLDS['auto_pp']:
            # rule 1 (decided 2026-12-04): at 2022 bilateral weights the 2024 rates do not move the cell, so the change is
            # the trade-weight shift; explained automatically
            e = {'cause': 'trade_weight_shift', 'source': 'auto: 2024 rates at 2022 weights within the thresholds'}
        if flag:
            flags += 1
            if e is None:
                unexplained.append(f'{imp} {sec}')
        rows.append([imp, sec, f'{c22:.3f}', f'{c24:.3f}', '' if r22 is None else f'{r22:.4f}', '' if r24 is None else f'{r24:.4f}',
                     '' if rf is None else f'{rf:.4f}', '' if ch is None else f'{ch:.4f}', '' if rel is None else f'{rel:.4f}',
                     '' if wpart is None else f'{wpart:.4f}', 'yes' if flag else '', 'yes' if e else '',
                     e['cause'] if e else '', e['source'] if e else ''])
    return rows, flags, len(unexplained), unexplained
