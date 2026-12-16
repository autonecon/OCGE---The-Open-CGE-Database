# File: check_manifest.py. Stand-alone audit of the raw-data catalogue (not a stage, no STAMP).
# Reads data/MANIFEST.csv (path, sha256 and metadata per raw file) and data/SPLIT_FILES.sha256 (files committed
# as .partNN chunks). Recomputes every SHA-256 and lists files on disk with no MANIFEST row.
# Writes dataset/MANIFEST_AUDIT.md. Exit code 1 if a file is missing, has a SHA mismatch or is not catalogued.
"""Global audit of dataset/data/MANIFEST.csv (moved out of S01, review S01-M1).
Checks every MANIFEST file exists and its SHA-256 recomputes, and every data file on disk is in MANIFEST.
Not a stage: it writes no snapshot and gates nothing; run it after write_docs.py and before a release.
Not counted as data files: README.md and MANIFEST.csv, files at the top of data/ (split-file and fetch tooling),
and the <name>.partNN chunks of a file listed in SPLIT_FILES.sha256 (the rebuilt file has the MANIFEST row).
REBUILT lists git-ignored folders that a build script recreates; their rows are reported, not failed, when absent.
Writes dataset/MANIFEST_AUDIT.md and exits 1 on any problem."""
import os, re, sys
import pandas as pd
# Import the shared stage kit for the data path, the SHA-256 helper and the UTC+7 clock.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + '/lib')
from stagekit import DATA, ROOT, sha256, now

# Folders that are git-ignored and rebuilt by a script: an absent file there is reported, not failed.
REBUILT = {'oecd_itic/hs4_2022/': 'dataset/build/s08_fetch_itic.py (git-ignored; S08-H9)',
           'oecd_itic/hs4_2024/': 'dataset/build/s08_fetch_itic.py (git-ignored; S08-H9; 2024 build)'}

man = pd.read_csv(DATA + '/MANIFEST.csv')
# split: names of the rebuilt (joined) files; their .partNN chunks on disk are not counted as uncatalogued.
split = {ln.split()[1] for ln in open(DATA + '/SPLIT_FILES.sha256') if ln.strip()}
bad, absent = [], []
for r in man.itertuples():
    # Rows whose path starts with '(' are placeholders, not files on disk.
    if r.path.startswith('('): continue
    p = DATA + '/' + r.path
    rb = next((v for k, v in REBUILT.items() if r.path.startswith(k)), None)
    if not os.path.exists(p):
        (absent.append((r.path, f'absent, rebuilt by {rb}')) if rb else bad.append((r.path, 'missing')))
    elif sha256(p) != r.sha256: bad.append((r.path, 'sha mismatch'))
# on_disk: every file under data/, relative to data/, except READMEs and the MANIFEST itself.
on_disk = {os.path.relpath(os.path.join(rt, f), DATA) for rt, _, fs in os.walk(DATA) for f in fs if f not in ('README.md', 'MANIFEST.csv')}
# Drop files at the top level of data/ (no '/' in the relative path: tooling, not data) and .partNN chunks of a
# file listed in SPLIT_FILES.sha256.
on_disk = {p for p in on_disk if '/' in p and not (re.sub(r'\.part\d\d$', '', p) != p and re.sub(r'\.part\d\d$', '', p) in split)}
notman = sorted(on_disk - set(man.path))
folders = sorted(d for d in os.listdir(DATA) if os.path.isdir(os.path.join(DATA, d)))
md = ['# MANIFEST audit', '', f'Run {now()}.', '', f'- Source folders under data/: {len(folders)}', f'- MANIFEST rows checked: {len(man)}',
      f'- Missing or SHA mismatch: {len(bad)}', f'- Files on disk not in MANIFEST: {len(notman)}', f'- Absent by design (rebuilt by a script): {len(absent)}', '']
md += [f'- {a}: {b}' for a, b in bad] + [f'- not in MANIFEST: {x}' for x in notman] + [f'- {a}: {b}' for a, b in absent]
open(ROOT + '/MANIFEST_AUDIT.md', 'w').write('\n'.join(md) + '\n')
print('\n'.join(md))
# Absent-by-design files do not fail the audit; missing, mismatched and uncatalogued files do.
sys.exit(1 if bad or notman else 0)
