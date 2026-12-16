"""Number formatting and writers shared by the S10 modules (same formats as the stage kit outputs)."""
# ---------------------------------------------------------------------------------------------
# s10_tariffs/util.py: small shared helpers for the S10 package.
# Reads nothing and writes only the files the caller names. Used by every S10 module that writes
# output, so all S10 files have the same number format and byte-stable gzip files.
# ---------------------------------------------------------------------------------------------
import csv
import gzip


# Number text for output files: NaN and infinity as 'nan', values below 5e-13 as '0', otherwise
# 10 decimals with trailing zeros (and a trailing point) removed. '-0' becomes '0'.
def fnum(x):
    x = float(x)
    if x != x or x in (float('inf'), float('-inf')):
        return 'nan'
    if abs(x) < 5e-13:
        return '0'
    s = f'{x:.10f}'
    if '.' in s:
        s = s.rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


# Plain CSV writer with Unix line ends.
def write_csv(path, cols, rows):
    with open(path, 'w', newline='') as fh:
        w = csv.writer(fh, lineterminator='\n')
        w.writerow(cols)
        w.writerows(rows)


def gz_write(path, header, lines):
    """Deterministic gzip: no file name, mtime 0, level 9."""
    with open(path, 'wb') as raw:
        with gzip.GzipFile(filename='', mode='wb', fileobj=raw, mtime=0, compresslevel=9) as gz:
            gz.write(header)
            for line in lines:
                gz.write(line)
