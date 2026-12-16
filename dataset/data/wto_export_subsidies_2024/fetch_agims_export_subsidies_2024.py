#!/usr/bin/env python3
"""WTO AG-IMS export-subsidy notifications, re-fetch 2026-12-03 (keyless public search + 'Export to Excel').
Each report type in its own cookie session, all members, all products, all implementation years (1995-2026).
Writes the raw .xls exports unchanged. Derived table built by build_derived_le2024.py."""
import os, re, subprocess, urllib.parse
BASE = 'https://agims.wto.org/en/ExportSubsidies/'
here = os.path.dirname(os.path.abspath(__file__))
jobs = [('ES1MemberRC', 'agims_es1_members_rc_all_years.xls'),
        ('ES2DevlopingCRA', 'agims_es2_developing_art94_all_years.xls'),
        ('ES2SignificantExporter', 'agims_es2_significant_exporters_all_years.xls')]
for rt, name in jobs:
    ck = os.path.join(here, '.ck_' + rt)
    curl = lambda a: subprocess.run(['curl', '-sfS', '-m', '300', '-b', ck, '-c', ck] + a, check=True)
    page = os.path.join(here, '.sr.html'); curl(['-o', page, BASE + 'SearchResults'])
    h = open(page, encoding='utf-8', errors='ignore').read()
    prods = re.search(r"\$\('#hdnproducts'\)\.val\('([^']*)'", h).group(1)
    members = re.findall(r'<option value="(C\d+)">', re.search(r'<select id="e9".*?</select>', h, re.S).group(0))
    years = re.findall(r'<option value="(\d{4})"', re.search(r'<select id="e10".*?</select>', h, re.S).group(0))
    form = [('ExportSubsidiesReportType', rt), ('ProductCode', prods), ('ProductSelectedList', prods),
            ('IsAllMembersSelected', 'true')] + [('MembersSelectedList', m) for m in members] + \
           [('ImplementationYearsSelectedList', y) for y in years] + [('IsAllImpYearSelected', 'true')]
    vr = os.path.join(here, '.vr.html')
    curl(['-X', 'POST', '--data', urllib.parse.urlencode(form), '-o', vr, BASE + 'ViewResults'])
    v = open(vr, encoding='utf-8', errors='ignore').read()
    export = re.search(r'(ExportToExcel\w+\?Length=\d+)', v).group(1)
    curl(['-X', 'POST', '-d', '', '-o', os.path.join(here, name), BASE + export])
    print(rt, export, len(members), 'members', years[0], '-', years[-1])
    for f in (ck, page, vr): os.remove(f)
