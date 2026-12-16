"""2024 plan audit blind spots (the independent review, step 1 review point 3): list build-code lines that may hide a 2022 assumption.
Patterns: implicit 'latest' selectors, short year codes, days-in-year constants, HS vintage names, BACI/Comtrade release
codes, and year literals outside 2014-2026. One row per (pattern, file, line). Status is kept from the previous CSV and
set for stages already run at 2024 from CHECKED below. Usage: python3 tools/blind_spot_scan.py OUT.csv [PREVIOUS.csv]"""
import csv, os, re, sys
# File overview: development audit, not a build stage. Walks every .py file under dataset/build (except itself),
# tests each line against the patterns below and writes OUT.csv (pattern, file, line, text, status). The status
# of a row comes from CHECKED, else from the previous CSV by (pattern, file, line), else 'to classify'.
# Note: the scan reads comment lines too, and the previous-CSV key includes the line number, so any edit that
# shifts lines (comments included) resets the status of the rows below it.
BUILD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Regular expressions for lines that may assume a fixed year (2022) or vintage.
PAT = {
    'implicit_latest': re.compile(r'iloc\[-1\]|\.tail\(|year\w*\.max\(\)|max\(\s*\w*year|sorted\([^)]*\)\[-1\]|os\.listdir'),
    'short_year_code': re.compile(r'\bFY\d{2}\b|(?<![A-Za-z0-9])Y\d{2}(?!\d)'),
    'days_in_year': re.compile(r'\b36[56]\b|\b2[89]\s*days|\bleap\b', re.I),
    'hs_vintage': re.compile(r'\bHS\s?(?:19|20)?(?:07|12|17|22)\b'),
    'release_code': re.compile(r'(?<![A-Za-z])V20\d{4}(?!\d)'),
    'old_or_future_literal': re.compile(r'(?<!\d)(?:19[6-9]\d|200\d|201[0-3]|202[7-9]|20[3-9]\d)(?!\d)'),
}
# Folder or file prefixes already reviewed at 2024, with the status to give their rows.
# stages run at 2024 and checked line by line (step 3, 30 Nov 2026); release codes in S01 now come from the register (BREL)
CHECKED = {('s01_sets_registry.py', 's01_sets/', 's02_macro.py', 's02_capital/'): 'checked step 3: no effect on a 2024 result'}
# Status for a file under a CHECKED prefix (str.startswith accepts a tuple of prefixes); None otherwise.
def checked(f):
    for pre, s in CHECKED.items():
        if f.startswith(pre): return s
# Status kept from the previous run's CSV, if one is given.
prev = {}
if len(sys.argv) > 2 and os.path.exists(sys.argv[2]):
    for r in csv.DictReader(open(sys.argv[2])): prev[(r['pattern'], r['file'], r['line'])] = r['status']
rows = []
for d, _, fs in os.walk(BUILD):
    for fn in sorted(fs):
        if not fn.endswith('.py') or 'tools/blind_spot_scan.py' in os.path.join(d, fn): continue
        rel = os.path.relpath(os.path.join(d, fn), BUILD)
        for i, line in enumerate(open(os.path.join(d, fn), encoding='utf-8', errors='replace'), 1):
            for p, rx in PAT.items():
                if rx.search(line):
                    k = (p, rel, str(i))
                    st = checked(rel) or prev.get(k) or 'to classify'
                    rows.append([p, rel, i, line.strip()[:200], st])
rows.sort(key=lambda r: (r[1], r[2], r[0]))
# Write the rows and print the counts by pattern and by status.
with open(sys.argv[1], 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['pattern', 'file', 'line', 'text', 'status']); w.writerows(rows)
import collections
print(len(rows), dict(collections.Counter(r[0] for r in rows)), dict(collections.Counter(r[4] for r in rows)))
