# File: lib/screen_review.py. Used by S16 (final checks) to list population-screen explanations written by the build
# itself and to match them with a person's sign-off.
# Reads config/s10..s13/screen_explanations.csv and config/s16/screen_explanation_signoff.csv. Returns DataFrames.
# No switch; GTAP_RELEASE=1 (read in S16) makes an unsigned row a failure.
"""QA review E-05: the population-screen hard checks (S10-S13 -Hscreens) pass when a row of config/sNN/screen_explanations.csv
names the hit, and a row written by the builder cannot be told apart from a justified one. S16 lists every row not
Decided by a person (decided_by starting with 'builder') for review; a reviewer signs it in
config/s16/screen_explanation_signoff.csv (stage, importer, item, screen, reviewed_by, reviewed_at, verdict: agree or
disagree, note). A 'disagree' verdict always fails S16-Hscreenreview; an unsigned row fails it at release
(GTAP_RELEASE=1) and is a NOTE otherwise.
"""
import os as _os
import sys as _sys
# Put build/lib on sys.path so the decider helper can be imported.
_LIB = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
if _LIB not in _sys.path:
    _sys.path.append(_LIB)
import decider as D  # noqa: E402  lib/decider.py: config rows with or without a decider column
import csv
import os

import pandas as pd

# Stages whose screen hits can be explained by a config row.
STAGES = ('s10', 's11', 's12', 's13')
SIGNOFF_COLUMNS = ('stage', 'importer', 'item', 'screen', 'reviewed_by', 'reviewed_at', 'verdict', 'note')
VERDICTS = ('agree', 'disagree')
BUILDER = D.BUILDER


# builder_rows(build): build is the build/ folder path; stages are lower-case config folder names.
def builder_rows(build, stages=STAGES):
    """Every explanation row the builder decided, with its stage: columns stage, importer, item, screen, evidence class,
    source, decided_by, date."""
    out = []
    for s in stages:
        p = os.path.join(build, 'config', s, 'screen_explanations.csv')
        if not os.path.exists(p):
            continue
        d = pd.read_csv(p, dtype=str, keep_default_na=False)
        if 'decided_by' not in d.columns:   # public layout: no decider column, so no row is told apart
            continue
        # Keep only rows whose decider starts with the builder tag.
        d = d[d['decided_by'].str.startswith(BUILDER)]
        out.append(pd.DataFrame({'stage': s.upper(), 'importer': d['importer'], 'item': d['hs6/sector'], 'screen': d['screen'],
                                 'evidence_class': d['evidence class'], 'source': d['source file and page'],
                                 'decided_by': d['decided_by'], 'date': d['date']}))
    cols = ['stage', 'importer', 'item', 'screen', 'evidence_class', 'source', 'decided_by', 'date']
    # An empty frame with the same columns when no stage has builder rows.
    return pd.concat(out, ignore_index=True)[cols] if out else pd.DataFrame(columns=cols)


# read_signoff(path): read and validate the sign-off file. Each row needs an agree/disagree verdict and a
# reviewer who is not the builder. Returns {(STAGE, importer, item, screen): row}.
def read_signoff(path):
    if not os.path.exists(path):
        raise SystemExit(f'{path} is missing')
    with open(path, newline='') as fh:
        rd = csv.DictReader(fh)
        if not D.header_ok(rd.fieldnames, SIGNOFF_COLUMNS):
            raise SystemExit(f'{path}: columns {rd.fieldnames} are not {SIGNOFF_COLUMNS}')
        rows = list(rd)
    for r in rows:
        if r['verdict'] not in VERDICTS or D.blank(r, 'reviewed_by') or D.by_builder(r, 'reviewed_by'):
            raise SystemExit(f'{path}: row {r} needs a verdict ({VERDICTS}) and a reviewer who is not the builder')
    return {(r['stage'].upper(), r['importer'], r['item'], r['screen']): r for r in rows}


# review(rows, signoff): join each builder row to its sign-off by (stage, importer, item, screen).
# Unsigned rows get blank reviewed_by and verdict; n_unsigned counts them.
def review(rows, signoff):
    """rows with reviewed_by, verdict columns added; returns (rows, n_unsigned, disagreed list)."""
    key = list(zip(rows['stage'], rows['importer'], rows['item'], rows['screen']))
    rows = rows.copy()
    rows['reviewed_by'] = [signoff.get(k, {}).get('reviewed_by', '') for k in key]
    rows['verdict'] = [signoff.get(k, {}).get('verdict', '') for k in key]
    dis = [' '.join(k) for k in key if signoff.get(k, {}).get('verdict') == 'disagree']
    return rows, int((rows['verdict'] == '').sum()), dis
