# File: prep_trade/reliability.py (bilateral goods trade reliability pick).
# What it does: for each country pair that both partners report, it decides
# whether to trust the exporter's report or the importer's report, using
# reliability indexes in the spirit of GTAP's reconciliation (method summarised
# in the docstring below).
# Reads: UN Comtrade total-trade JSON files, one per flow and reporter
# (X_<code>.json for exports, M_<code>.json for imports), from data/un_comtrade_pairs_<year>/.
# Returns: rows of chosen pair values (FOB basis, USD) and the indexes. It writes nothing.
# How it fits: called by the S07 stage, which scales BACI's HS6 mix inside each
# pair to the chosen pair total. Pairs reported by one side only keep BACI.
"""Stress test B8, option B (decided 2026-12-09 04:59 UTC): GTAP's reliability reconciliation of bilateral goods trade
(GTAP 7 ch.9A pp.9A-1 to 9A-3, Gehlhar's method): each reporter gets a reliability index as an importer and as an
exporter, the share of its reported trade that its partners' mirror reports confirm within a tolerance; each flow then
takes the report of the more reliable of its two reporters. Our version works on country-pair totals (each reporter's own
UN Comtrade total exports and imports by partner, data/un_comtrade_pairs_<Y>/) and keeps BACI's HS6 mix inside the pair:
BACI's pair values are scaled to the chosen report. Pairs with one report or none keep BACI (BACI already rests on the one
report). Choices that are ours (labelled): the 20% tolerance, the CIF/FOB factor (value-weighted: importer over
exporter reports summed on the pairs both report, from the same data) and the factor bounds."""
import glob
import json
import math
import os
from collections import defaultdict

# Agreement band. Compared in logs, so the band is symmetric: |ln(M / (cif x X))| <= ln(1.2).
TOL = 0.20          # reports agree when importer / (cif x exporter) is within 1/1.2 to 1.2
# Small pairs are left out: their ratios are noisy and would distort the indexes.
MIN_USD = 1e6       # pairs below 1 USD m on either report do not enter the index or the pick
# Bounds on the pair factor (chosen value over BACI). Outside them BACI is kept and the pair is reported.
BOUNDS = (0.2, 5.0)  # a pair factor outside these keeps BACI and is listed


def load_pairs(pair_dir):
    """{('X'|'M', reporter code, partner code): USD} from <flow>_<reporter>.json (partner 0 = World left out)."""
    out = {}
    # Each file holds a 'data' list of Comtrade records.
    for path in sorted(glob.glob(os.path.join(pair_dir, '[XM]_*.json'))):
        for d in json.load(open(path)).get('data') or []:
            p = int(d['partnerCode'])
            # Partner code 0 is World. Only the all-products total (cmdCode TOTAL) is used.
            if p == 0 or str(d.get('cmdCode')) != 'TOTAL':
                continue
            # Keep only the plain record: no second partner, all customs procedures (C00) and all transport modes (0).
            if int(d.get('partner2Code', 0)) != 0 or str(d.get('customsCode')) != 'C00' or int(d.get('motCode', 0)) != 0:
                continue
            # Key (flow X or M, reporter code, partner code). Records with the same key are summed.
            key = (d['flowCode'], int(d['reporterCode']), p)
            out[key] = out.get(key, 0.0) + float(d['primaryValue'] or 0.0)
    return out


def reliability(pairs, tol=TOL, min_usd=MIN_USD):
    """Returns (rows, info): rows = [(exporter code, importer code, X, M, chosen FOB USD, side, RI_x, RI_m)] for every pair
    both report; info = dict(cif=..., ri_x={code: index}, ri_m={code: index}, n_pairs=...)."""
    # X[(exporter, importer)] = exports reported by the exporter; M[(importer, exporter)] = imports reported by the importer.
    X = {(r, p): v for (f, r, p), v in pairs.items() if f == 'X'}
    M = {(r, p): v for (f, r, p), v in pairs.items() if f == 'M'}
    # Pairs where both reports exist and both are at least min_usd.
    both = [(e, i) for (e, i), x in X.items() if x >= min_usd and M.get((i, e), 0.0) >= min_usd]
    # CIF/FOB factor: value-weighted (sum of importer reports over sum of exporter reports on the pairs both report). The
    # unweighted median of pair ratios (1.167 at 2024) is pulled up by small pairs and cut every importer-chosen flow by
    # about 14%, world -1.5 tn in the dev run (9 Dec); the weighted factor is 1.025 at 2024, near Comtrade world M/X 1.012.
    sx = sum(X[(e, i)] for e, i in both)
    cif = sum(M[(i, e)] for e, i in both) / sx if sx > 0 else 1.0
    # A pair agrees when the importer's CIF report, put on a FOB basis by the cif factor,
    # is within the tolerance of the exporter's FOB report.
    band = math.log(1.0 + tol)
    agree = {(e, i): abs(math.log(M[(i, e)] / (cif * X[(e, i)]))) <= band for e, i in both}
    # Value-weighted reliability index per reporter:
    # RI_x[e] = sum over agreeing pairs of X / sum over all pairs of X (exporter side);
    # RI_m[i] = same with M on the importer side. Both lie in [0, 1].
    nx, dx, nm, dm = defaultdict(float), defaultdict(float), defaultdict(float), defaultdict(float)
    for e, i in both:
        dx[e] += X[(e, i)]
        dm[i] += M[(i, e)]
        if agree[(e, i)]:
            nx[e] += X[(e, i)]
            nm[i] += M[(i, e)]
    ri_x = {c: nx[c] / dx[c] for c in dx}
    ri_m = {c: nm[c] / dm[c] for c in dm}
    # Pick the report from the more reliable side; a tie goes to the importer.
    rows = []
    for e, i in both:
        x, m = X[(e, i)], M[(i, e)]
        if ri_m[i] >= ri_x[e]:
            # Importer report chosen: divide by the cif factor to put it on a FOB basis.
            rows.append((e, i, x, m, m / cif, 'importer', ri_x[e], ri_m[i]))
        else:
            # Exporter report chosen: already FOB.
            rows.append((e, i, x, m, x, 'exporter', ri_x[e], ri_m[i]))
    return rows, dict(cif=cif, ri_x=ri_x, ri_m=ri_m, n_pairs=len(both))
