# File: s08_fetch_itic.py (helper for stage S08, international margins).
# What it does: downloads the OECD International Transport and Insurance Costs
# (ITIC) data for one year, at HS4 product detail, one SDMX call per importer,
# and keeps only the measure PT_IM_CIF (transport and insurance cost as a
# percent of the CIF import value).
# Reads: the list of importer codes in $ITIC_IMPORTERS (one ISO3 code a line,
# default /tmp/itic_importers.txt) and the public OECD SDMX API (no key).
# Writes: per-importer part files in $ITIC_PARTS (a resumable cache) and the
# merged, reduced file dataset/data/oecd_itic/hs4_<year>/itic_hs4_pt_im_cif_<year>.csv.gz
# with columns importer, counterpart, comm, obs_value, obs_status.
# How it fits: S08 (s08_margins.py) reads the reduced file and checks its SHA-256
# against MANIFEST. The file is not committed, so this script rebuilds it on a
# fresh clone. The ITIC ratio r (share of CIF) is turned into a margin on the
# FOB value in S08 as VTWR = VFOB x r / (1 - r).
# Switches: ITIC_YEAR (default 2022), ITIC_PARTS, ITIC_IMPORTERS, ITIC_WORKERS.
# Run by hand: python3 s08_fetch_itic.py
"""Fetch OECD ITIC 2022 HS4 PT_IM_CIF and reduce it (ITIC_YEAR picks another year; added 30 Nov 2026).

One SDMX call per importer. The key is public (no token). The reduced file keeps
importer, counterpart, commodity (HS4 or _T), the published percent of CIF, and
OBS_STATUS. It is not committed. The stage reads it and checks it against MANIFEST.
"""
import csv
import gzip
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

# Data year to fetch. 2022 is the base year of the main build.
Y = os.environ.get('ITIC_YEAR', '2022')
# Final reduced output, inside the repo data folder (not committed; MANIFEST holds its SHA-256).
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   'data', 'oecd_itic', f'hs4_{Y}', f'itic_hs4_pt_im_cif_{Y}.csv.gz')
# Folder of per-importer CSV parts. A non-empty part is reused, so a failed run can be restarted.
PARTS = os.environ.get('ITIC_PARTS', '/tmp/itic_hs4_parts' + ('' if Y == '2022' else f'_{Y}'))
# Text file of importer ISO3 codes to request, one a line.
LIST = os.environ.get('ITIC_IMPORTERS', '/tmp/itic_importers.txt')
# Number of parallel download threads.
WORKERS = int(os.environ.get('ITIC_WORKERS', '8'))


# SDMX query URL for one importer (OECD dataflow DSD_ITIC@DF_ITIC, version 1.1).
# The key is dot-separated, one position per dimension: the importer first, the
# unit PT_IM_CIF (percent of CIF import value) last, and the fixed codes C_F, C and A
# in between; an empty position means all values (all counterparts, all products).
# The meaning of C_F, C and A is not recorded in code (see the OECD DF_ITIC structure).
def url_for(iso):
    return ('https://sdmx.oecd.org/sti-public/rest/data/OECD.SDD.TPS,DSD_ITIC@DF_ITIC,1.1/'
            f'{iso}..C_F.C..A.PT_IM_CIF?startPeriod={Y}&endPeriod={Y}&format=csv')


# Keep only the rows we need from one SDMX CSV reply.
# Returns a list of tuples (importer, counterpart, commodity, value, OBS_STATUS).
# Commodity is a 4-digit HS2017 heading or '_T' (all products).
def reduce(iso, text):
    rows = []
    reader = csv.DictReader(text.splitlines())
    for row in reader:
        # Drop any other year the server may return.
        if row.get('TIME_PERIOD') != Y:
            continue
        # Drop any other unit (the measure of interest is percent of CIF only).
        if row.get('UNIT_MEASURE') != 'PT_IM_CIF':
            continue
        comm = row['COMM_HS2017']
        # Codes come as 'HS17_0101'; strip the prefix to get the plain HS4 code.
        if comm.startswith('HS17_'):
            comm = comm[5:]
        # Keep HS4 headings and the total '_T'; drop HS2 chapters, sections and other aggregates.
        if comm != '_T' and (len(comm) != 4 or not comm.isdigit()):
            continue
        val = row.get('OBS_VALUE', '')
        # Empty value means not published; skip rather than write a zero.
        if val == '':
            continue
        rows.append((row['REF_AREA'], row['COUNTERPART_AREA'], comm, val, row.get('OBS_STATUS', '')))
    return rows


# Download and reduce one importer, with up to 4 tries and a growing pause
# (2, 4, 6, 8 seconds). Returns (iso, status, rows written).
def fetch(iso):
    dest = os.path.join(PARTS, iso + '.csv')
    # Resume support: skip importers whose part file already exists and is not empty.
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return iso, 'cached', 0
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url_for(iso), headers={'User-Agent': 'gtap-s08-itic'})
            with urllib.request.urlopen(req, timeout=300) as resp:
                text = resp.read().decode('utf-8')
            rows = reduce(iso, text)
            with open(dest, 'w', newline='') as fh:
                w = csv.writer(fh, lineterminator='\n')
                w.writerows(rows)
            return iso, 'ok', len(rows)
        except Exception as exc:
            # Record only the error type; the loop tries again.
            last = type(exc).__name__
            time.sleep(2 * (attempt + 1))
    return iso, 'FAIL ' + str(last), 0


# Download all importers in parallel, stop if any failed, then merge the parts
# into one sorted, gzipped CSV.
def main():
    os.makedirs(PARTS, exist_ok=True)
    imps = [ln.strip() for ln in open(LIST) if ln.strip()]
    print(f'importers {len(imps)} workers {WORKERS}', flush=True)
    bad = []
    done = 0
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futs = [pool.submit(fetch, iso) for iso in imps]
        for fut in as_completed(futs):
            iso, status, n = fut.result()
            done += 1
            if status.startswith('FAIL'):
                bad.append((iso, status))
                print(f'{done}/{len(imps)} {iso} {status}', flush=True)
            elif done % 20 == 0 or status != 'cached':
                print(f'{done}/{len(imps)} {iso} {status} {n}', flush=True)
    # Any failed importer stops the run, so the output is never written from a partial set.
    if bad:
        print('FAILED', bad, flush=True)
        sys.exit(1)
    # Merge, drop exact duplicate keys, refuse conflicting values.
    seen = {}
    conflict = 0
    for iso in imps:
        with open(os.path.join(PARTS, iso + '.csv'), newline='') as fh:
            for imp, cp, comm, val, status in csv.reader(fh):
                key = (imp, cp, comm)
                prev = seen.get(key)
                if prev is None:
                    seen[key] = (val, status)
                elif prev[0] != val:
                    conflict += 1
    if conflict:
        print(f'conflicting duplicate ITIC keys {conflict}', flush=True)
        sys.exit(1)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + '.tmp'
    # gzip with mtime=0 and no file name in the header, so the same data always
    # gives the same bytes (and the same SHA-256 in MANIFEST).
    with open(tmp, 'wb') as raw:
        with gzip.GzipFile(filename='', mode='wb', fileobj=raw, mtime=0, compresslevel=9) as gz:
            gz.write(b'importer,counterpart,comm,obs_value,obs_status\n')
            for key in sorted(seen):
                val, status = seen[key]
                gz.write(f'{key[0]},{key[1]},{key[2]},{val},{status}\n'.encode())
    # Atomic replace: the final file only appears when fully written.
    os.replace(tmp, OUT)
    print(f'wrote {OUT} keys {len(seen)}', flush=True)


if __name__ == '__main__':
    main()
