"""Extract line rates from the official tariff texts that WITS does not carry (S10).

Writes, beside each source folder, an extracted/ CSV of national lines with the 2022 rate
as printed. The stage reads the CSVs; this script needs pdftotext (poppler) and openpyxl.

    python3 dataset/build/tools/s10_extract_tariff_texts.py

New Caledonia: Tarif des douanes, consolidated 1 January 2023, DD column; the HS6 whose DD differed in 2022,
from the 2022 columns of DRDNC notice 22001425.
Tunisia: Lists I-III of Protocol I of the Türkiye-Tunisia FTA (needs LibreOffice for the .doc files).
Malaysia: the preferential schedules and gazetted orders whose 2022 rate can be read off a year
column, a "2019 and subsequent years" column or the last staging column (the final rate holds
after it): the bilateral FTAs, ACFTA, AHKFTA, ATIGA (P.U.(A) 199/2022), AKFTA (P.U.(A) 286/2015),
RCEP (P.U.(A) 64/2022, 2022 column) and CPTPP (P.U.(A) 406/2022, 2022 column). AJCEP is read from
Malaysia's schedule of categories: every staging category has reached its end rate by 2022.
A rate printed as specific, mixed, TRQ, unbound (U), excluded or not offered is kept as text with
pct blank. A line whose rate columns cannot be read is left out, so the line stays at MFN. Not
read: AIFTA (MICECA covers India) and AANZFTA (the only order here, P.U.(A) 220/2015, carries
rules of origin, not a schedule).
"""
# File overview: offline extractor run by hand (not called by run_stage.sh). Reads the tariff texts kept under
# dataset/data (PDF through pdftotext, xlsx through openpyxl, the Tunisia .doc files through LibreOffice) and
# writes extracted/ CSVs that S10 reads: ncl_customs_tariff/extracted/ncl_dd_lines_2023.csv and
# ncl_dd_2022_changed_hs6.csv, tunisia_turkey_fta/extracted/protocol1_lists.csv and
# malaysia_fta_schedules/extracted/mys_pref_lines_<year>.csv. With no argument it writes all four (Malaysia
# at 2022); with --malaysia-year YEAR it writes only the Malaysia file for that base year.
import csv
import os
import re
import subprocess
import sys

import openpyxl

# DATA: dataset/data, two folders up from this file. NUM: a plain number, decimal point or comma, optional %.
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'data')
NUM = re.compile(r'^(\d+(?:[.,]\d+)?)%?$')


# Text of a PDF, one string per printed line; -layout keeps the column positions that the readers rely on.
def pdf_lines(path):
    out = subprocess.run(['pdftotext', '-layout', path, '-'], capture_output=True, text=True, check=True).stdout
    return out.splitlines()


# Rate text -> percent: 'nil', 'ex' and 'free' are 0; a plain number (spaces dropped, comma as decimal point)
# is returned as a float; anything else (specific, mixed, excluded...) gives None and stays as text only.
def pct(text):
    t = (text or '').strip()
    if t.lower() in ('nil', 'ex', 'free'):
        return 0.0
    m = NUM.match(t.replace(' ', ''))
    return float(m.group(1).replace(',', '.')) if m else None


# ------------------------------------------------------------------ New Caledonia

# Column headings of the New Caledonia tariff; DD is the customs duty read here, TGC a general consumption tax.
NCL_COLS = ['UC', 'DD', 'TCI', 'TSPA', 'TAT', 'TAP', 'TPP', 'TAPP', 'TGC', 'TTE', 'TRM']


# New Caledonia keeps a few subheadings of earlier HS editions in its HS2022 tariff. Each is put on the
# HS2022 subheading(s) that hold the same goods: the UNSD correlation (3603, 8507.40, 8519.50) or the
# subheading text (2206 national splits, 7003.11 coloured sheets, 7009.90 other mirrors, 2835.21
# triammonium phosphate, 2930.50 captafol and methamidophos). Chapter 98 and 99 numbers are not HS
# codes (annex numbering read as codes) and are left out.
NCL_HS22 = {'220610': ('220600',), '220691': ('220600',), '220699': ('220600',),
            '360300': ('360310', '360320', '360330', '360340', '360350', '360360'),
            '700311': ('700312',), '700990': ('700991', '700992'), '283521': ('283529',),
            '293050': ('293080',), '850740': ('850780',), '851950': ('851981',)}


# Move the 2023 tariff rows onto HS2022 subheadings using NCL_HS22 (a row can become several) and drop
# chapters 98 and 99.
def ncl_hs22(rows):
    out = []
    for r in rows:
        if r['hs6'][:2] in ('98', '99'):
            continue
        for h in NCL_HS22.get(r['hs6'], (r['hs6'],)):
            out.append(dict(r, hs6=h))
    return out


# Read the consolidated New Caledonia tariff. The column heading line gives the centre of each column; every
# 8-digit line (dddd.dd.dd) then has its tokens put in the nearest column. Lines with a word of four or more
# lower-case letters are description text and are skipped. Returns one dict per 8-digit line.
def ncl(path):
    hdr, rows = None, []
    for line in pdf_lines(path):
        if re.search(r'\bUC\b.*\bDD\b.*\bTGC\b', line):
            hdr = {m.group(0): (m.start() + m.end()) / 2 for m in re.finditer(r'[A-Z]{2,4}', line) if m.group(0) in NCL_COLS}
            continue
        m = re.match(r'^(\s+)(\d{4}\.\d{2}\.\d{2})(\s.*)?$', line)
        if not m or hdr is None:
            continue
        start = m.end(2)
        rest = line[start:]
        if re.search(r'[a-zà-ü]{4}', rest):  # a lower-case word: description, not rates
            continue
        merged = []
        for t in re.finditer(r'\S+', rest):
            tok, a, b = t.group(0), start + t.start(), start + t.end()
            if tok == '%' and merged:  # a detached '%' is joined to the number before it
                merged[-1] = (merged[-1][0] + '%', merged[-1][1], b)
            else:
                merged.append((tok, a, b))
        row = {}
        for tok, a, b in merged:
            col = min(hdr, key=lambda k: abs(hdr[k] - (a + b) / 2))
            row[col] = (row.get(col, '') + ' ' + tok).strip()
        code = m.group(2).replace('.', '')
        dd = row.get('DD', '')
        rows.append({'code8': code, 'hs6': code[:6], 'dd_text': dd, 'dd_pct': '' if pct(dd) is None else pct(dd),
                     'tgc_text': row.get('TGC', ''), 'other_taxes': ' '.join(f'{k}={v}' for k, v in row.items()
                                                                            if k not in ('UC', 'DD', 'TGC'))})
    return rows


# Patterns for the DRDNC notice: a line starting with an 8-digit code (spaces allowed in it), any 8-digit
# code, and a DD figure ('ex' or a number with an optional decimal comma).
NCL_START = re.compile(r'^\s{0,14}(\d{4}\s?\d{2}\s?\d{2})\b')
NCL_CODE = re.compile(r'(\d{4}\s?\d{2}\s?\d{2})')
NCL_NUM = re.compile(r'(?<!\S)(ex|EX|\d+(?:,\d+)?)(?!\S)')


def ncl_2022(notice_path, rows_2023):
    """DRDNC notice 22001425: each tariff line changed on 1 January 2023, 'TARIF 2022' on the left and
    'Simplification COMEX 2023' on the right. A 2022 line's DD is the number printed under the left DD
    heading (a line with only a TGC figure has no DD: exempt, as EX lines in the tariff). For every HS6
    that the notice touches, the 2022 HS6 average is taken over its 2022 lines in the notice plus the
    2023 lines of that HS6 that the notice does not name (unchanged). Returns the HS6 whose 2022 average
    differs from the 2023 one."""
    # Find the heading line, then for every code on the left (2022) side read its DD figure from that line or
    # the next two, by column position. Codes printed on the right (2023) side are collected in new_side.
    lines = pdf_lines(notice_path)
    old, new_side, cols = {}, set(), None
    for i, line in enumerate(lines):
        if 'TARIF 2022' in line:
            tds = [m.start() for m in re.finditer(r'\bTD\b', line)]
            cols = (tds[1], line.index(' DD ') + 1, [m.start() for m in re.finditer(r'\bTGC\b', line)][0])  # (start of the right-hand side, DD column, TGC column)
            continue
        if cols is None:
            continue
        right, dd, tgc = cols
        for t in NCL_CODE.finditer(line[right - 8:]):
            new_side.add(t.group(1).replace(' ', ''))
        m = NCL_START.match(line)
        if not m:
            continue
        val = None
        for k in range(3):
            if i + k >= len(lines) or (k and NCL_START.match(lines[i + k])):
                break
            toks = list(NCL_NUM.finditer(lines[i + k][:right - 3]))
            hit = [t for t in toks if abs(t.start() - dd) <= 4 and t.start() < tgc - 2]  # within 4 characters of the DD heading and clear of TGC
            if hit:
                val = hit[0].group(1)
                break
            if any(abs(t.start() - tgc) <= 6 for t in toks):  # only a TGC figure: no DD, read as exempt
                val = 'EX'
                break
        old[m.group(1).replace(' ', '')] = val
    # Compare the 2022 and 2023 HS6 simple averages and keep the HS6 where they differ.
    # Note: float(r['dd_pct']) fails if any 2023 line has a text-only DD (dd_pct blank); see ncl() above.
    d23 = {r['code8']: float(r['dd_pct']) for r in rows_2023}
    out = []
    for h6 in sorted({c[:6] for c in old}):
        vals, detail = [], []
        for c in sorted(c for c in old if c[:6] == h6 and old[c] is not None):
            vals.append(0.0 if old[c].upper() == 'EX' else float(old[c].replace(',', '.')))
            detail.append(f'{c}={old[c]}')
        for c in sorted(d23):
            if c[:6] == h6 and c not in new_side and c not in old:
                vals.append(d23[c])
                detail.append(f'{c}={d23[c]:g} (2023 tariff, line not changed)')
        now = [v for c, v in d23.items() if c[:6] == h6]
        if vals and now and abs(sum(vals) / len(vals) - sum(now) / len(now)) > 1e-9:
            out.append({'hs6': h6, 'dd_2022_pct': round(sum(vals) / len(vals), 6),
                        'dd_2023_pct': round(sum(now) / len(now), 6), 'lines_2022': len(vals), 'lines': '; '.join(detail)})
    return out


# ------------------------------------------------------------------ Malaysia

def ahtn_full(path):
    """ACFTA layout: 'dddd.dd.dd dd  description  unit  rate' with one rate column (2019 and subsequent)."""
    rows = []
    for line in pdf_lines(path):
        m = re.match(r'^\s*(\d{4})\.(\d{2})\.(\d{2})\s(\d{2})\s+(.*)$', line.rstrip())
        if not m:
            continue
        parts = re.split(r'\s{2,}', m.group(5).strip())
        text = parts[-1] if len(parts) >= 3 else ''
        rows.append((''.join(m.groups()[:4]), text))
    return rows


# A rate token in the year-column layouts: a number (optional %), an exclusion mark, a dash or 'N.O.'.
RATE_TOK = re.compile(r'^(\d+(?:[.,]\d+)?%?|Excl\.?|EXCL|X|E|-|N\.[O0]\.)$')


def year_columns(path, ncols, pick):
    """Layouts with a 6-digit heading line ('dddd.dd', 'dddd.  dd', 'dddd .dd', 'dddd   .dd') and national
    suffix lines; a line is a rate line when it ends with ncols rate tokens. pick: column index (-1 last)."""
    rows, hs6 = [], None
    for line in pdf_lines(path):
        s = line.rstrip()
        m = re.match(r'^\s*(\d{4})\s*\.\s*(\d{2})(?:\s*\.\s*(\d{2}))?\b(.*)$', s)  # a 6-digit heading line, with or without an 8-digit suffix
        suffix = ''
        if m:
            hs6 = m.group(1) + m.group(2)
            rest = m.group(4)
            sm = re.match(r'^\s*(\d{2,4})?\s', (m.group(3) or '') + rest) if m.group(3) else re.match(r'^\s+(\d{3,4})\s', rest)
            suffix = (m.group(3) or '') + (sm.group(1) if sm and sm.group(1) and not m.group(3) else '')
            body = rest
        else:
            sm = re.match(r'^\s+(\d{3,4})\s+(.*)$', s)  # a national suffix line under the last heading
            if not sm or hs6 is None:
                continue
            suffix, body = sm.group(1), sm.group(2)
        toks = body.split()
        tail = []
        # Collect up to ncols rate tokens from the end of the line; fewer than ncols means not a rate line.
        for t in reversed(toks):
            if RATE_TOK.match(t) and len(tail) < ncols:
                tail.append(t)
            else:
                break
        if len(tail) < ncols:
            continue
        tail.reverse()
        rows.append((hs6 + suffix, tail[pick]))
    return rows


# AHTN_CODE: an AHTN 10-digit line ('dddd.dd.dd dd'); ORDER_TOK: a rate token in the gazetted orders
# (adds TRQ and U, unbound).
AHTN_CODE = re.compile(r'^\s*(\d{4})\.(\d{2})\.(\d{2})\s(\d{2})\b(.*)$')
ORDER_TOK = re.compile(r'^(\d+(?:[.,]\d+)?%?|N\.O\.?|Excl\.?|EXCL|X|TRQ|U)$')
RATE_COL = 70          # a one-column order prints its rate right of this; wrapped text ends before it


# The last ncols rate tokens of a line, in order, or None. On a later (continuation) line of a one-column
# order the rate must sit right of RATE_COL, so that a number at the end of wrapped description text is not
# taken as a rate.
def _order_tail(text, ncols, continuation=False):
    tail = []
    for t in reversed(text.split()):
        if ORDER_TOK.match(t) and len(tail) < ncols:
            tail.append(t)
        else:
            break
    if len(tail) != ncols:
        return None
    if continuation and ncols == 1 and text.rstrip().rfind(tail[0]) < RATE_COL:
        return None
    return tail[::-1]


def _page_furniture(lines, j):
    """The page number, the 'P.U. (A) n' running head and the repeated column headings, which can sit
    between a code line and its wrapped rate."""
    if re.search(r'P\.U\.|Heading|Quantity|\(1\)|subsequent|years', lines[j]):
        return True
    nxt = [x for x in lines[j + 1:j + 4] if x.strip()]
    return bool(nxt) and 'P.U.' in nxt[0] and re.fullmatch(r'\s*\d+\s*', lines[j]) is not None


def ahtn_order(path, ncols, pick):
    """Gazetted Customs Duties orders: 'dddd.dd.dd dd  description  unit  rate columns'. The rate is
    on the code line or, when the description wraps or the page breaks, on the first later line
    before the next code that ends with ncols rate tokens. pick: column index."""
    lines = pdf_lines(path)
    idx = [i for i, x in enumerate(lines) if AHTN_CODE.match(x)]
    rows = []
    for k, i in enumerate(idx):
        m = AHTN_CODE.match(lines[i])
        got = _order_tail(m.group(5), ncols)
        end = min(idx[k + 1] if k + 1 < len(idx) else len(lines), i + 30)  # look no further than the next code line or 30 lines
        j = i + 1
        while got is None and j < end:
            if not _page_furniture(lines, j):
                got = _order_tail(lines[j], ncols, continuation=True)
            j += 1
        if got is not None:
            rows.append((''.join(m.groups()[:4]), got[pick]))
    return rows


# AJCEP schedule: an entry line starts with a chapter, a heading (dd.dd), a subheading (dddd.dd) or a
# 9-digit national line (dddd.ddddd); the category (A, Bn, C, R, X, with an optional note letter for R)
# ends a line.
AJCEP_LINE = re.compile(r'^\s*(Chapter\s+\d{1,2}|\d{2}\.\d{2}|\d{4}\.\d{2}|\d{4}\.\d{5})\s')
AJCEP_CAT = re.compile(r'\s(A|B\d+\*?|C|R|X)(?:\s+\(([a-d])\))?\s*$')
AJCEP_R_END = {'a': 5.0, 'b': 10.0, 'c': 20.0, 'd': 20.0}      # Part 6 Section 1 note 2, end rates


def ajcep(path, hs02):
    """AJCEP Schedule of Malaysia (HS 2002 based: 8528.21 is listed, 8528.72 is not; Base Rate and Category columns). Entry into force for
    Malaysia 1 February 2009, so 2022 is year 14: A and every B category are free; C stays at the
    Base Rate; R takes the end rate of its note (a) 5, (b) 10, (c) 20, (d) 20 percent; X is excluded.
    A category set on a chapter, a heading (dd.dd) or a subheading (dddd.dd) covers the HS 2002 subheadings under it
    that have no national line of their own. Returns (code, rate text): a 9-digit national line, or a
    6-digit subheading filled from a heading or subheading entry."""
    lines = pdf_lines(path)
    idx = [i for i, x in enumerate(lines) if AJCEP_LINE.match(x)]
    entries = []
    for k, i in enumerate(idx):
        code = AJCEP_LINE.match(lines[i]).group(1).replace('.', '')
        if code.startswith('Chapter'):
            code = code.split()[1].zfill(2)
        end = idx[k + 1] if k + 1 < len(idx) else len(lines)
        for j in range(i, min(end, i + 6)):  # the category is on the entry line or within the next five lines
            m = AJCEP_CAT.search(lines[j])
            if m:
                cat, note = m.group(1), m.group(2)
                base = lines[j][:m.start()].split()
                # Base Rate: the last token before the category if it is a percentage and the text does not end in AND/OR
                # (a compound rate); otherwise blank.
                base = base[-1] if base and re.fullmatch(r'\d+(?:\.\d+)?%', base[-1]) and \
                    not re.search(r'(AND|OR)\s*$', lines[j][:m.start()]) else ''
                if cat == 'A' or cat.startswith('B'):
                    text = '0'
                elif cat == 'C':
                    text = base or 'C (specific base rate)'
                elif cat == 'R':
                    text = str(AJCEP_R_END[note]) if note in AJCEP_R_END else 'R'
                else:
                    text = 'X'
                entries.append((code, text))
                break
    # 9-digit national lines first; then each HS 2002 subheading with no national line takes its subheading,
    # heading or chapter entry, in that order.
    lines9 = {c: t for c, t in entries if len(c) == 9}
    have6 = {c[:6] for c in lines9}
    rows = sorted(lines9.items())
    sub = {c: t for c, t in entries if len(c) == 6}
    head = {c: t for c, t in entries if len(c) == 4}
    chap = {c: t for c, t in entries if len(c) == 2}
    for h6 in sorted(hs02):
        if h6 in have6:
            continue
        text = sub.get(h6) or head.get(h6[:4]) or chap.get(h6[:2])
        if text is not None:
            rows.append((h6, text))
    return rows


# HS 2002 subheadings, read from the UNSD HS 2017 -> HS 2002 correlation table kept in dataset/data.
def hs2002_subheadings():
    with open(os.path.join(DATA, 'unsd_hs_correlation', 'hs2017_to_hs2002.csv'), newline='') as fh:
        return {r['hs_earlier'] for r in csv.DictReader(fh)}


# AHKFTA (xlsx): find the header row holding the year, then read that column for every 10-digit code in
# column B. Numbers are fractions in the sheet and are written as percent.
def ahkfta(path, year=2022):
    wb = openpyxl.load_workbook(path, read_only=True)
    ws = wb.worksheets[0]
    col, rows = None, []
    for r in ws.iter_rows(values_only=True):
        if col is None and year in r:
            col = list(r).index(year)
            continue
        if col is None or not r[1]:
            continue
        code = re.sub(r'\D', '', str(r[1]))
        if len(code) == 10:
            v = r[col]
            if isinstance(v, (int, float)):         # cells are formatted '0%': 0.12 is 12 percent
                v = round(v * 100.0, 6)
            rows.append((code, '' if v is None else str(v)))
    wb.close()
    return rows


# Malaysia preferential schedules read for 2022: one row per agreement, as described in the first comment
# line of the list. 'N44', 'B39', '01B' and 'AJCEP' are partner groups, not single countries.
MYS = [
    # agreement, file, partner (WITS code), nomenclature of the 6-digit code, reader, rate column read
    ('ACFTA', 'acfta_malaysia_trs_ahtn2017.pdf', '156', 'H5', lambda p: ahtn_full(p), '2019 and subsequent years'),
    ('AHKFTA', 'ahkfta_malaysia_trs_hs2017.xlsx', '344', 'H5', lambda p: ahkfta(p), '2022'),
    ('MICECA', 'miceca_malaysia_jadual_tarif.pdf', '356', 'H3', lambda p: year_columns(p, 15, -1), '31-12-2019 onward'),
    ('MJEPA', 'mjepa_malaysia_schedule.pdf', '392', 'H2', lambda p: year_columns(p, 11, -1), 'last staging column (2016)'),
    ('MPCEPA', 'mpcepa_malaysia_schedule.pdf', '586', 'H3', lambda p: year_columns(p, 8, -1), 'last staging column (2015)'),
    ('MAFTA', 'mafta_perintah_duti_kastam_2012.pdf', '036', 'H4', lambda p: year_columns(p, 8, -1), '2020 and subsequent'),
    ('MNZFTA', 'mnzfta_malaysia_schedule.pdf', '554', 'H3', lambda p: year_columns(p, 7, -1), '2016 and subsequent'),
    ('MCFTA', 'mcfta_perintah_duti_kastam.pdf', '152', 'H4', lambda p: year_columns(p, 5, -1), '2016 and subsequent'),
    ('MTFTA', 'mtfta_malaysia_schedule_ahtn10.pdf', '792', 'H4', lambda p: year_columns(p, 9, 7), '2022'),
    ('ATIGA', 'pua199_2022_atiga_ahtn2022.pdf', 'N44', 'H6', lambda p: ahtn_order(p, 1, 0), 'P.U.(A) 199/2022 column (5)'),
    ('AKFTA', 'akfta_pua286_2015_3rd_protocol.pdf', '410', 'H4', lambda p: ahtn_order(p, 1, 0), '2016 and subsequent years'),
    ('RCEP', 'pua64_2022_rcep.pdf', 'B39', 'H5', lambda p: ahtn_order(p, 23, 0), '2022'),
    ('CPTPP', 'pua406_2022_cptpp.pdf', '01B', 'H6', lambda p: ahtn_order(p, 12, 0), '2022 (29 Nov - 31 Dec)'),
    ('AJCEP', 'ajcep_malaysia_schedule.pdf', 'AJCEP', 'H2', lambda p: ajcep(p, hs2002_subheadings()), 'category end rate (year 14)'),
]

# MYS_2024 replaces the reader and column label of the agreements listed; the others keep their 2022 entry.
# Base year 2024 (S10 at 2024): the agreements whose 2022 column was a year column move to their 2024 column; the
# others were read at a final column ('and subsequent years', a last staging column, or a category end rate) that
# still holds in 2024. Column headers checked 6 Dec 2026: RCEP P.U.(A) 64/2022 prints 2022, 2023, 2024, ... (pick 2);
# CPTPP P.U.(A) 406/2022 prints 2022 (29 Nov - 31 Dec), 2023, 2024, ... (pick 2); MTFTA prints 2015 to 2023 and no
# later year, so 2023 is its last staging column (pick 8); AHKFTA's sheet has a 2024 column. AJCEP: 2024 is year 16,
# past every category's end rate, as at year 14.
MYS_2024 = {
    'AHKFTA': (lambda p: ahkfta(p, 2024), '2024'),
    'MTFTA': (lambda p: year_columns(p, 9, 8), 'last staging column (2023)'),
    'RCEP': (lambda p: ahtn_order(p, 23, 2), '2024'),
    'CPTPP': (lambda p: ahtn_order(p, 12, 2), '2024'),
    'AJCEP': (lambda p: ajcep(p, hs2002_subheadings()), 'category end rate (year 16)'),
}


# The MYS list for the base year asked: 2022 as is, 2024 with MYS_2024 applied; any other year stops.
def mys_rows(year):
    if year == 2022:
        return MYS
    if year != 2024:
        raise SystemExit(f'no Malaysia column map for {year}')
    return [(a, f, partner, nomen) + MYS_2024.get(a, (reader, column)) for a, f, partner, nomen, reader, column in MYS]


# ------------------------------------------------------------------ Tunisia (Türkiye FTA, Protocol I)

def tunisia_lists(zip_path, work):
    """Lists I-III of Protocol I (Tunisian 11-digit lines, HS2002 basis), read from the RTA 35 annex .doc files
    with LibreOffice."""
    # Unpack the three list .doc files to a work folder, convert them to text with soffice, then keep each line
    # that is exactly an 11-digit code.
    import zipfile
    os.makedirs(work, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        names = [n for n in zf.namelist() if re.search(r'Protocol I LIST (I|II|III)\.doc$', n, re.I)]
        zf.extractall(work, names)
    subprocess.run(['soffice', '--headless', '--convert-to', 'txt:Text', '--outdir', work] +
                   [os.path.join(work, n) for n in names], capture_output=True, check=True)
    rows = []
    for n in sorted(names):
        lst = re.search(r'LIST (I{1,3})\.doc$', n, re.I).group(1).upper()
        with open(os.path.join(work, n[:-4] + '.txt'), encoding='utf-8', errors='replace') as fh:
            for line in fh:
                code = line.strip()
                if re.fullmatch(r'\d{11}', code):
                    rows.append({'list': lst, 'national_code': code, 'hs6_2002': code[:6], 'source_file': n})
    return rows


# Write mys_pref_lines_<year>.csv: every line of every agreement, the first read of a code kept (files is a
# ';' list so an agreement could span several files), with the rate text, the percent where it is a plain
# number, and the column read. Prints the line count per agreement.
def write_mys(year):
    out_mys = os.path.join(DATA, 'malaysia_fta_schedules', 'extracted')
    os.makedirs(out_mys, exist_ok=True)
    with open(os.path.join(out_mys, f'mys_pref_lines_{year}.csv'), 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['agreement', 'partner', 'nomen', 'national_code', 'hs6', 'rate_text', 'rate_pct', 'column', 'source_file'])
        for agr, files, partner, nomen, reader, column in mys_rows(year):
            n = 0
            seen = set()
            for f in files.split(';'):
                for code, text in reader(os.path.join(DATA, 'malaysia_fta_schedules', f)):
                    if code in seen:
                        continue
                    seen.add(code)
                    p = pct(text)
                    w.writerow([agr, partner, nomen, code, code[:6], text, '' if p is None else p, column, f])
                    n += 1
            print(agr, n)


def main():
    if len(sys.argv) > 1:                      # --malaysia-year 2024: only the Malaysia lines for that base year
        if sys.argv[1] != '--malaysia-year' or len(sys.argv) != 3:
            raise SystemExit('usage: s10_extract_tariff_texts.py [--malaysia-year YEAR]')
        return write_mys(int(sys.argv[2]))
    # New Caledonia: 2023 lines on HS2022, then the HS6 whose 2022 DD differs (from the DRDNC notice).
    out_ncl = os.path.join(DATA, 'ncl_customs_tariff', 'extracted')
    os.makedirs(out_ncl, exist_ok=True)
    rows = ncl_hs22(ncl(os.path.join(DATA, 'ncl_customs_tariff', 'tarif_des_douanes_mj01012023.pdf')))
    with open(os.path.join(out_ncl, 'ncl_dd_lines_2023.csv'), 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print('NCL lines', len(rows))
    changed = ncl_2022(os.path.join(DATA, 'ncl_customs_tariff', 'drdnc_ao_22001425_tarif_2022_vs_2023.pdf'), rows)
    with open(os.path.join(out_ncl, 'ncl_dd_2022_changed_hs6.csv'), 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=['hs6', 'dd_2022_pct', 'dd_2023_pct', 'lines_2022', 'lines'])
        w.writeheader()
        w.writerows(changed)
    print('NCL HS6 with a different 2022 DD', len(changed))
    # Tunisia: Protocol I lists, converted in a fresh temporary folder; then Malaysia at 2022.
    import tempfile
    out_tun = os.path.join(DATA, 'tunisia_turkey_fta', 'extracted')
    os.makedirs(out_tun, exist_ok=True)
    rows = tunisia_lists(os.path.join(DATA, 'tunisia_turkey_fta', 'rta35_turkey_tunisia_annexes_en.zip'), tempfile.mkdtemp())
    with open(os.path.join(out_tun, 'protocol1_lists.csv'), 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print('TUN list lines', len(rows))
    write_mys(2022)


if __name__ == '__main__':
    sys.exit(main())
