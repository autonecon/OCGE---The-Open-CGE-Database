#!/usr/bin/env python3
"""Fetch Eurostat freight tonnes by mode x partner country (SDMX 2.1, SDMX-CSV), 2021 onward.
Used for GTAP-method intra-EU mode shares (Nuno-Ledesma & Villoria 2019). Fetch only; no computation.
Large requests are queued by Eurostat (async): same URL is re-polled until CSV is returned.
Writes <ds>.csv.gz plus manifest.tsv (file, url template, UTC+7 time, bytes, sha256, rows).
Run: python3 fetch_eurostat_freight.py   (needs curl; proxy/CA from environment)"""
import subprocess, gzip, hashlib, time, os, sys, datetime
HERE = os.path.dirname(os.path.abspath(__file__))
B = "https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data"
P = "startPeriod=2021&endPeriod=2026&format=SDMX-CSV"
TZ = datetime.timezone(datetime.timedelta(hours=7))
GEOS = "AT BE BG CH CY CZ DE DK EE EL ES FI FR HR HU IE IS IT LI LT LU LV ME MK MT NL NO PL PT RO RS SE SI SK TR UK".split()
MAR = "BE BG CY DE DK EE EL ES FI FR HR IE IT LT LV ME MT NL NO PL PT RO SE SI TR UK".split()

def get(url, tries=40):
    for i in range(tries):
        r = subprocess.run(["curl", "-sS", "-m", "600", "--compressed", "-w", "\n%{http_code}", url], capture_output=True)
        body, _, code = r.stdout.rpartition(b"\n")
        if code == b"200" and body.startswith(b"DATAFLOW,"):
            return body.decode("utf8")
        if code == b"200" and b"SUBMITTED" in body or b"queued" in body:
            time.sleep(15); continue
        if code == b"404" or b"<faultcode>150<" in body or b"NO_DATA" in body or b"Not Found" in body:
            return None
        sys.stderr.write(f"retry {code} {url} {body[:150]!r}\n"); time.sleep(10)
    raise RuntimeError("giving up " + url)

def job(name, keyfmt, ds, geos=None):
    """keyfmt may contain {g}; one request per geo, concatenated."""
    urls, parts = [], []
    for g in (geos or [None]):
        u = f"{B}/{ds}/{keyfmt.format(g=g)}?{P}"
        urls.append(u); t = get(u)
        if t is None: print("  no data", u); continue
        parts.append(t if not parts else t.split("\n", 1)[1])
    txt = "".join(p if p.endswith("\n") else p + "\n" for p in parts)
    out = os.path.join(HERE, name + ".csv.gz")
    with gzip.open(out, "wt", encoding="utf8", compresslevel=9) as f: f.write(txt)
    raw = open(out, "rb").read()
    now = datetime.datetime.now(TZ).strftime("%Y-%m-%d %H:%M UTC+7")
    row = "\t".join([name + ".csv.gz", ds, urls[0] if len(urls) == 1 else urls[0].replace(geos[0], "{geo}") + f" (x{len(urls)} geos)", now, str(len(raw)), hashlib.sha256(raw).hexdigest(), str(txt.count("\n") - 1)])
    open(os.path.join(HERE, "manifest.tsv"), "a").write(row + "\n"); print(row)

open(os.path.join(HERE, "manifest.tsv"), "w").write("file\tdataset\turl\taccessed\tbytes\tsha256\trows\n")
job("road_go_ia_lgtt", "A.TOTAL...THS_T.", "road_go_ia_lgtt")
job("road_go_ia_ugtt", "A.TOTAL...THS_T.", "road_go_ia_ugtt")
job("road_go_ia_rc", "A...THS_T.{g}", "road_go_ia_rc", GEOS)
job("rail_go_intgong", "A.THS_T..", "rail_go_intgong")
job("rail_go_intcmgn", "A.THS_T..", "rail_go_intcmgn")
job("iww_go_atygofl_total", "A.TOTAL...THS_T.{g}", "iww_go_atygofl", GEOS)
job("avia_goocc_total", "A.T...{g}.TOTAL", "avia_goocc", GEOS)
for c in MAR:
    job(f"mar_go_am_{c.lower()}", "A..TOTAL.TOTAL.THS_T..%s" % c, f"mar_go_am_{c.lower()}")
# 8 Dec 2026: maritime by cargo type (liquid bulk, dry bulk, containers, Ro-Ro, other), to match goods to cargo classes
for c in MAR:
    job(f"mar_go_am_{c.lower()}_cargo", "A.IN+OUT.LBK+DBK+LCNT+RO_MSP+RO_MNSP+OTH.TOTAL.THS_T..%s" % c, f"mar_go_am_{c.lower()}")
