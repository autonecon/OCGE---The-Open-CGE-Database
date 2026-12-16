#!/usr/bin/env python3
"""WTO AG-IMS Tariff and Other Quotas (Tables MA:1/MA:2), keyless public search + 'Export to Excel'.
Fetched 2026-12-03 as: python3 fetch_agims_trq.py MA2 <out.xls> C124,C756,C578,C392,C376,C156
Note: on 2026-12-03 the Excel export ignored both the report type (MA1 and MA2 gave the same rows) and the
member filter; it returned the full TRQ table for all 39 notifying members, all years (26,492 rows).
The file was saved unchanged as agims_trq_ma1_ma2_all_members_all_years.xls."""
import os, re, subprocess, sys, urllib.parse
BASE = 'https://agims.wto.org/en/TariffandOtherQuotas/'
here = os.path.dirname(os.path.abspath(__file__))
rt, out = sys.argv[1], sys.argv[2]; want = sys.argv[3].split(',') if len(sys.argv) > 3 else None
ck = os.path.join(here, '.ck_' + out)
curl = lambda a: subprocess.run(['curl', '-sfS', '-m', '600', '-b', ck, '-c', ck] + a, check=True)
page = os.path.join(here, '.sr.html'); curl(['-o', page, BASE + 'TRQSearchResults'])
h = open(page, encoding='utf-8', errors='ignore').read()
prods = re.search(r"\$\('#hdnproducts'\)\.val\('([^']*)'", h).group(1)
members = re.findall(r'<option value="(C\d+)">', re.search(r'<select id="e9".*?</select>', h, re.S).group(0))
years = re.findall(r'<option value="(\d{4})"', re.search(r'<select id="e10".*?</select>', h, re.S).group(0))
sel = [m for m in members if m in want] if want else members
form = [('TRQReportType', rt), ('ProductCode', prods), ('ProductSelectedList', prods),
        ('IsAllMembersSelected', 'false' if want else 'true')] + [('MembersSelectedList', m) for m in sel] + \
       [('ImplementationYearsSelectedList', y) for y in years] + [('IsAllImpYearSelected', 'true')]
vr = os.path.join(here, '.vr.html')
curl(['-X', 'POST', '--data', urllib.parse.urlencode(form), '-o', vr, BASE + 'ViewResults'])
v = open(vr, encoding='utf-8', errors='ignore').read()
export = re.search(r'(ExportToExcel\w+\?Length=\d+)', v).group(1)
curl(['-X', 'POST', '-d', '', '-o', os.path.join(here, out), BASE + export])
print(rt, export, len(sel), 'members', years[0], '-', years[-1])
for f in (ck, page, vr): os.remove(f)
