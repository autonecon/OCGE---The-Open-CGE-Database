"""MFN schedules at base year 2024 (data-2024 step 6; inputs D1 and D2 from the independent review, 3 Dec 2026).

Used only when BASE_YEAR > 2022. Choice tariff_layer: option D (decided 2026-12-04) = TRAINS 2023 else the 2022-build
schedule, WTO IDB not used, known 2024 changes as cited lines; option A = the IDB change rule below.
The 2022 build is untouched.

Order, per importer:
1. Reference schedule: WITS/TRAINS bulk MFN incl. AVE (UNCTAD U2) for 2023 where the importer has a file
   (dataset/data/wits_trains_bulk_2023/), else the 2022-build schedule (latest TRAINS year at or before 2022).
   TRAINS 2024 does not exist (D1 check, 3 Dec 2026).
2. WTO IDB applied MFN, HS6 simple averages (TTD analytical database), 2024, else 2023
   (dataset/data/wto_idb_mfn_2024/), used as a CHANGE from the reference year (IDB 2022 or 2023 files, D2b):
   rate = reference + (IDB latest - IDB reference year). The IDB average counts a specific duty without a member-notified AVE as zero
   (verified 3 Dec 2026: 3,398 of 4,031 dutiable Swiss HS6 in TRAINS 2023 are 0 in IDB 2024), so IDB is used only
   on HS6 whose reference lines are all ad valorem. Where the reference has AVE lines or lines with no AVE, the
   reference rate (with its AVE) or its specific-duty status is kept.
   The IDB rate on an all-ad-valorem HS6 is the same concept as TRAINS 'Reported, NBR_NA_LINES 0' (simple average
   of the national ad valorem lines in the HS6).
Each HS6 records where its rate came from (sch.src) for the reports and the 2022-vs-2024 check.
"""
# ---------------------------------------------------------------------------------------------
# s10_tariffs/mfn2024.py: MFN schedules at base year 2024 (method in the module docstring above).
# Reads: the WITS/TRAINS bulk MFN zip for 2023 (AVEMFN members), the WTO IDB HS6 applied MFN CSV files
#   (latest year and reference year) and config/che_industrial_exceptions_2024.csv.
# Writes: nothing itself. It replaces importer schedules in the dict passed in and returns report rows
#   (REPORT_HEADER) and a list of large IDB changes (LARGE_HEADER) for the caller to write.
# Switch: used only when BASE_YEAR > 2022; choice tariff_layer picks option D (default) or option A
#   (env S10_MFN24_MODE, comparison runs only). The 2022 build never calls this module.
# Rates are percent ad valorem throughout.
# ---------------------------------------------------------------------------------------------
import csv
import io
import os
import zipfile

from .sources import Schedule
from .config import CONFIG_DIR

# The 27 EU member states: they have no own schedule in the bulk file; EUN carries the common one.
EU27 = {'AUT', 'BEL', 'BGR', 'HRV', 'CYP', 'CZE', 'DNK', 'EST', 'FIN', 'FRA', 'DEU', 'GRC', 'HUN', 'IRL', 'ITA', 'LVA',
        'LTU', 'LUX', 'MLT', 'NLD', 'POL', 'PRT', 'ROU', 'SVK', 'SVN', 'ESP', 'SWE'}
# IDB classification label -> WITS nomenclature code (H6 = HS2022, H5 = HS2017).
IDB_NOMEN = {'HS22': 'H6', 'HS17': 'H5'}


# Text to float; blank or non-numeric text gives None (no published value).
def _f(text):
    text = (text or '').strip()
    try:
        return float(text)
    except ValueError:
        return None


# One Schedule per reporter from the bulk zip (zip of zips, one CSV per reporter and year).
# Per HS6: all lines ad valorem (no NA, no AVE lines) -> 'reported'; some lines carry an AVE -> 'ave';
# no valid line or no average -> stored as a specific duty with its count of lines with no AVE.
def load_bulk_mfn(zip_path, codemap, year):
    """{iso: Schedule} from the WITS bulk AVEMFN_<nomen>_<ISO>_<year>_U2 members. EU members are skipped (EUN
    carries the common schedule). An HS6 with no valid line is a specific duty with no AVE."""
    out = {}
    with zipfile.ZipFile(zip_path) as outer:
        for name in sorted(outer.namelist()):
            parts = name.split('_')
            # Member names look like AVEMFN_<nomen>_<reporter>_<year>_U2; other members and years are skipped.
            if len(parts) < 5 or parts[0] != 'AVEMFN' or parts[3] != str(year):
                continue
            nomen, rep = parts[1], parts[2]
            iso = codemap.from_reporter(rep)
            if iso in EU27:
                continue
            inner = zipfile.ZipFile(io.BytesIO(outer.read(name)))
            member = [m for m in inner.namelist() if m.lower().endswith('.csv')][0]
            sch = Schedule(iso, nomen, year, 'trains_bulk_mfn')
            sch.src = {}
            for row in csv.DictReader(io.StringIO(inner.read(member).decode('utf-8-sig', 'replace'))):
                code = (row.get('ProductCode') or '').strip().zfill(6)
                avg = _f(row.get('SimpleAverage'))
                na = int(_f(row.get('Nbr_NA_Lines')) or 0)
                n_ave = int(_f(row.get('Nbr_AVE_Lines')) or 0)
                valid = int(_f(row.get('TotalNoOfValidLines')) or 0)
                total = int(_f(row.get('TotalNoOfLines')) or 0)
                if len(code) != 6 or (total == 0 and avg is None):
                    continue                  # a row with no national lines (e.g. 271000, outside the HS): no rate, not a duty
                if valid <= 0 or avg is None:
                    sch.specific[code] = (avg if avg is not None else 0.0, na)
                    continue
                if na == 0 and n_ave == 0:
                    sch.reported[code] = avg
                    sch.set(code, avg, 'reported')
                else:
                    sch.ave[code] = avg
                    sch.set(code, avg, 'ave')
                sch.src[code] = f'trains_{year}'
            out[iso] = sch
    return out


# Reads the IDB files into one (year, nomen, rates) entry per reporter. Reporter code U918 is the EU.
# Stops the run if one reporter appears with two years or two nomenclatures.
def load_idb(paths, codemap):
    """{iso: (year, nomen, {hs6: value or None})}. A blank is no published rate; 0 is a published zero."""
    out = {}
    for path in paths:
        with open(path, newline='', encoding='utf-8-sig') as fh:
            for row in csv.DictReader(fh):
                row = {k.strip(): v for k, v in row.items()}
                rc = row['reporter_code']
                # IDB reporter codes are 'U' + M49 code (the EU is U918).
                iso = 'EUN' if rc == 'U918' else codemap.from_m49(rc[1:])
                if not iso:
                    raise SystemExit(f'IDB reporter {rc} {row["reporter_name"]} has no ISO')
                nomen = IDB_NOMEN[row['classification_version']]
                year = int(row['year'])
                slot = out.setdefault(iso, (year, nomen, {}))
                if (slot[0], slot[1]) != (year, nomen):
                    raise SystemExit(f'IDB {iso}: two years or nomenclatures ({slot[:2]} and {(year, nomen)})')
                slot[2][row['product_code'].strip().zfill(6)] = _f(row['value'])
    return out


# TRAINS bulk files checked and not used (the 2022-build schedule is kept, option D's fallback). Evidence in
# dataset/docs/data_2024/s10/ (6 Dec 2026).
REJECTED_BULK = {
    'ZWE': 'AVEMFN_H6_ZWE_2023 prints rates as fractions (0.05 for 5 percent: 1,993 HS6 at 0.05, 687 at 0.40, '
           'only 44 at 40.00); simple mean 4.63 against 16.9 to 17.1 in every year 2017-2021',
    # 6 Dec 2026 (ANSWERS_DATA part F, checked): Kiribati replaced import duties with VAT (Act No. 14 of 2013) and excise
    # (Act No. 15 of 2013) from 1 Jan 2014. The MFED 2024 Recurrent Budget, Table 1(B) (PDF p.22), has tax revenue = PIT +
    # company tax + excise + VAT only, with no import duty, in 2022 actual, 2023 and 2024 budget; the Customs Act 2019 s.72
    # only empowers an import tariff order. So the TRAINS 2021 schedule (0 on every line, the 2022 build) holds in 2024.
    'KIR': 'AVEMFN_H2_KIR_2023 is in HS2002 and averages 17% (clothing 60%, fish 60%, spirits to 447%): a pre-2014 '
           'schedule. Kiribati has levied no import duty since 1 Jan 2014 (VAT and excise instead; MFED 2024 Recurrent '
           'Budget Table 1(B): no import-duty revenue in 2022-2024; data/kiribati_tariff/)',
}
# LEVEL_BAND: allowed range of the ratio new mean / old mean (source not recorded in code beyond the
# Zimbabwe example below).
# A TRAINS 2023 schedule whose simple mean over the HS6 both schedules rate is outside this band times the
# 2022-build schedule stops the run until it is checked (Zimbabwe's 2023 file: 0.27).
LEVEL_BAND = (0.5, 2.0)


# Ratio of simple means (new over old) on the HS6 codes both schedules rate.
# Returns None with no old schedule, fewer than min_codes common codes (default 500) or a zero old sum.
def level_ratio(new, old, min_codes=500):
    """Simple mean of the new schedule over the old one, on the HS6 codes both rate (most HS6 codes are the same
    in HS2017 and HS2022)."""
    if old is None:
        return None
    common = [c for c in new.rate if c in old.rate and new.rate[c] is not None and old.rate[c] is not None]
    if len(common) < min_codes:
        return None
    o = sum(old.rate[c] for c in common)
    return sum(new.rate[c] for c in common) / o if o > 0 else None


# Main step. 1) Puts each TRAINS 2023 bulk schedule in place of the 2022-build one, unless rejected or
# out of LEVEL_BAND (that stops the run). 2) In mode D, stops there for importers with a reference
# schedule. In mode A, builds a new schedule from the IDB per HS6:
#   reference specific duty -> kept; reference AVE -> kept; no reference HS6 -> IDB level;
#   all ad valorem with an IDB base value -> max(0, reference + IDB latest - IDB base);
#   otherwise -> the reference rate. Reference HS6 not in the IDB are copied across.
# Args: schedules {iso: Schedule} (changed in place), bulk_zip path, idb_paths and idb_ref_paths lists,
# nomen (nomenclature converter), codemap, bulk_year, log function, idb_on_bulk (also apply the IDB
# change to bulk importers), mode 'D' or 'A'.
def build(schedules, bulk_zip, idb_paths, nomen, codemap, bulk_year, log, idb_ref_paths=(), idb_on_bulk=False, mode='D'):
    """Replace schedules in place. Returns (report rows, large changes).
    Change rule (D2b, 3 Dec 2026): on an all-ad-valorem reference HS6, rate = reference rate + (IDB latest - IDB in the
    reference year), floored at 0. IDB and TRAINS average the lines of an HS6 differently (specific duties as 0; one
    line of a tariff-quota pair: China wheat IDB 65 vs TRAINS 33), so only the IDB change is used, never its level,
    except for an importer with no reference schedule. With no IDB value in the reference year the reference is kept."""
    bulk = load_bulk_mfn(bulk_zip, codemap, bulk_year)
    for iso, sch in bulk.items():
        held = schedules.get(iso)
        if iso in REJECTED_BULK:
            log(f'MFN 2024: TRAINS {bulk_year} {iso} not used, the 2022-build schedule is kept: {REJECTED_BULK[iso]}')
            continue
        ratio = level_ratio(sch, held)
        if ratio is not None and not (LEVEL_BAND[0] <= ratio <= LEVEL_BAND[1]):
            raise SystemExit(f'MFN 2024: TRAINS {bulk_year} {iso} simple mean is {ratio:.2f} times the 2022-build '
                             f'schedule; check the file and list it in REJECTED_BULK with the evidence if it is wrong')
        schedules[iso] = sch
    log(f'MFN 2024: TRAINS {bulk_year} bulk schedules for {len(bulk)} reporters')
    idb = load_idb(idb_paths, codemap)
    idb_ref = load_idb(idb_ref_paths, codemap) if idb_ref_paths else {}
    rows, large = [], []
    # Mode D: an importer with a reference schedule keeps it; the IDB is only listed in the report.
    mode = os.environ.get('S10_MFN24_MODE', mode)   # choice tariff_layer: D (decided 2026-12-04) or A; env only for comparison runs
    for iso, (year, inomen, rates) in sorted(idb.items()):
        ref = schedules.get(iso)
        if ref is not None and mode == 'D':
            rows.append([iso, ref.source, ref.year, ref.nomen, year, inomen, 'not_used_trains_only', '', 0, 0, 0, 0, 0, 0, 0])
            continue
        if ref is not None and iso in bulk and not idb_on_bulk:
            # option A (proposed 2026-12-03): an importer with a TRAINS 2023 schedule keeps it as is; known
            # 2024 changes go in as cited single lines (sourced_line_overrides), not through the IDB change
            rows.append([iso, ref.source, ref.year, ref.nomen, year, inomen, 'not_used', '', 0, 0, 0, 0, 0, 0, 0])
            continue
        # An older reference schedule may have no per-HS6 source record yet; give each code its TRAINS year.
        if ref is not None and not hasattr(ref, 'src'):
            ref.src = {c: f'trains_{ref.year}' for c in ref.rate}
        new = Schedule(iso, inomen, year, 'wto_idb')
        new.src = {}
        # the TRQ fill reads the WITS bulk file of the reference; valid only when the codes are the same nomenclature
        new.bulk_year, new.bulk_nomen = (ref.year, ref.nomen) if ref is not None else (None, None)
        # Counters per importer for the report: idb change, AVE kept, specific kept, IDB blank, no IDB base,
        # IDB level only.
        n = dict(idb=0, ave=0, spec=0, blank=0, only=0, nobase=0)
        base = None                                    # (year, nomen, rates) of IDB in the reference year
        # The IDB base is the IDB value in the reference year: the latest file itself if the years match,
        # else the reference-year file.
        if ref is not None:
            if year == ref.year:
                base = (year, inomen, rates)
            elif iso in idb_ref and idb_ref[iso][0] == ref.year:
                base = idb_ref[iso]
        # Map each IDB HS6 to the reference schedule's code: same code if same nomenclature, else via the
        # HS2022 concordance (only possible when the IDB is in HS2022).
        for code, val in rates.items():
            hs22 = code if inomen == 'H6' else None
            rc = None
            if ref is not None:
                if ref.nomen == inomen:
                    rc = code
                elif hs22 is not None:
                    rc = nomen.code(ref.nomen, hs22, has=lambda c: c in ref.rate or c in ref.specific)
            rhow = ref.how.get(rc) if (ref is not None and rc) else None
            if ref is not None and rc and rc in ref.specific and rc not in ref.rate:
                new.specific[code] = ref.specific[rc]
                new.src[code] = f'specific_trains_{ref.year}'
                n['spec'] += 1
            elif rhow == 'ave':
                new.ave[code] = ref.rate[rc]
                new.set(code, ref.rate[rc], 'ave')
                new.src[code] = f'ave_trains_{ref.year}'
                n['ave'] += 1
            elif val is not None and rhow is None:
                new.reported[code] = val                 # no reference HS6: the IDB level (flagged in the report)
                new.set(code, val, 'reported')
                new.src[code] = f'idb_{year}_level_no_reference'
                n['only'] += 1
            elif val is not None and base is not None:
                bcode = code if base[1] == inomen else (nomen.code(base[1], hs22) if hs22 else None)
                bval = base[2].get(bcode) if bcode else None
                if bval is None:
                    new.set(code, ref.rate[rc], rhow)
                    if rhow == 'reported':
                        new.reported[code] = ref.rate[rc]
                    new.src[code] = f'{rhow}_trains_{ref.year}_no_idb_{base[0]}'
                    n['nobase'] += 1
                else:
                    # The change rule; floored at 0 so a cut larger than the reference rate gives duty free.
                    rate = max(0.0, ref.rate[rc] + val - bval)
                    new.reported[code] = rate
                    new.set(code, rate, 'reported')
                    new.src[code] = f'trains_{ref.year}_plus_idb_{base[0]}_{year}_change' if year != base[0] else f'trains_{ref.year}'
                    n['idb'] += 1
                    # Changes of 20 pp or more are listed for review (threshold source not recorded in code).
                    if abs(val - bval) >= 20.0:
                        large.append([iso, code, ref.year, f'{ref.rate[rc]:.4f}', base[0], f'{bval:.4f}', year, f'{val:.4f}',
                                      f'{rate:.4f}'])
            elif rhow is not None:                     # IDB blank, or no IDB reference-year file: the reference
                new.set(code, ref.rate[rc], rhow)
                if rhow == 'reported':
                    new.reported[code] = ref.rate[rc]
                new.src[code] = f'{rhow}_trains_{ref.year}_idb_blank' if val is None else f'{rhow}_trains_{ref.year}_no_idb_base'
                n['blank' if val is None else 'nobase'] += 1
        # Reference HS6 that the IDB does not cover keep the reference rate (same nomenclature only).
        n_ref_only = 0
        if ref is not None and ref.nomen == inomen:
            for code in ref.rate:
                if code not in new.rate and code not in new.specific:
                    new.set(code, ref.rate[code], ref.how[code])
                    new.src[code] = f'{ref.how[code]}_trains_{ref.year}_not_in_idb'
                    n_ref_only += 1
        schedules[iso] = new
        rows.append([iso, ref.source if ref is not None else 'none', ref.year if ref is not None else '',
                     ref.nomen if ref is not None else '', year, inomen, base[0] if base else '', base[1] if base else '',
                     n['idb'], n['ave'], n['spec'], n['blank'], n['nobase'], n['only'], n_ref_only])
    log(f'MFN 2024: WTO IDB change on {len(idb)} reporters (ad valorem HS6; AVE and specific HS6 from the reference); '
        f'{len(large)} HS6 with an IDB change of 20 pp or more')
    return rows, large


# Switzerland 2024: sets every HS6 in chapters 25-97 to 0 except the listed exceptions.
# Stops the run unless the schedule is in HS2022. Returns the number of HS6 set to zero.
def che_industrial_2024(sch, log, path=None):
    """tariff_che_industrial_2024 (decided 2026-12-04): Switzerland set every duty in HS chapters 25-97 to zero on 1 Jan 2024
    (Zolltarifgesetz amendment AS 2022 119; SECO 'Abolition of industrial tariffs'), except a few agricultural lines in
    chapters 35 and 38 (che_industrial_exceptions_2024.csv, from the SECO annex table). Those HS6 keep the TRAINS 2023
    rate (an upper value where only the feed line stays dutiable). Returns the number of HS6 set to zero."""
    path = path or os.path.join(CONFIG_DIR, 'che_industrial_exceptions_2024.csv')
    with open(path, newline='', encoding='utf-8') as fh:
        keep = {r['hs6'] for r in csv.DictReader(fh)}
    if sch.nomen not in ('H6', 'HS2022'):
        raise SystemExit(f'CHE schedule is {sch.nomen}; the 2024 abolition rule expects HS2022 codes')
    n = 0
    for code in sorted(set(sch.rate) | set(sch.specific)):
        if 25 <= int(code[:2]) <= 97 and code not in keep:
            sch.specific.pop(code, None)
            sch.set(code, 0.0, 'che_industrial_abolition_2024')
            if hasattr(sch, 'src'):
                sch.src[code] = 'che_industrial_abolition_2024'
            n += 1
    log(f'CHE industrial tariffs abolished 1 Jan 2024: {n} HS6 in chapters 25-97 set to 0; {len(keep)} HS6 kept')
    return n


# Column headers of the per-importer report and the large-change list written by the caller.
REPORT_HEADER = ['iso', 'reference_source', 'reference_year', 'reference_nomen', 'idb_year', 'idb_nomen', 'idb_base_year',
                 'idb_base_nomen', 'hs6_reference_plus_idb_change', 'hs6_reference_ave', 'hs6_reference_specific',
                 'hs6_reference_idb_blank', 'hs6_reference_no_idb_base', 'hs6_idb_level_no_reference', 'hs6_reference_not_in_idb']
LARGE_HEADER = ['iso', 'hs6', 'reference_year', 'reference_rate_pct', 'idb_base_year', 'idb_base_pct', 'idb_year', 'idb_pct',
                'rate_used_pct']
