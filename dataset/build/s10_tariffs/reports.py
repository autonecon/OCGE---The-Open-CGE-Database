"""Report-only comparisons: customs collections, Census duty for the USA, USA by HS chapter.

customs_check, us_duty_benchmark, usa_customs_compare, usa_chapter_far. Nothing here
changes a rate; booked duty is never scaled to a collection figure.
"""
# ---------------------------------------------------------------------------------------------
# s10_tariffs/reports.py: report-only checks of booked duty against outside figures.
# Reads: the US Census import file (calculated duty and consumption value by HS6 and country) and the
#   customs-collection file (collected duty per economy, USD million).
# Returns: rows for usa_chapter_s10.csv and the customs comparison, which the caller writes.
# Nothing here changes a rate or a booked duty.
# ---------------------------------------------------------------------------------------------
import csv
from collections import defaultdict

from .util import fnum

# Census country code for China (used to split the ex-China comparison).
CENSUS_CHINA_CTY = '5700'
USITC_BN = 90.101    # cited in the S10 handoff; not recomputed
# usa_chapter_far: named reasons for a chapter far from Census, ex-China.
# Chapters with a named reason when booked duty is far from Census: Section 232 steel and aluminium
# (72, 73, 76), crude oil and fuels (27) and chapters where the statutory rate is booked with no cap
# to collected duty.
CH_232 = (72, 73, 76)
CH_CRUDE = (27,)
CH_NOCAP = (3, 6, 10, 17, 18, 22, 23, 24, 33, 91)
# 18 and 91 added 6 Dec 2026 (2024 run O; within the bar at 2022, so 2022 is unchanged): ch.18 TRAINS 2023 prints
# USMCA (P22) rates of 5-8% on sugar-containing chocolate (180610/20/32/90; 0 in TRAINS 2022), the over-quota side of
# the USMCA sugar TRQ; ch.91 TRAINS 2023 UNCTAD AVEs of the HTS per-watch specific duties (910221 12.2%) at average
# unit values, above the duty Census records on Swiss watches. Both are statutory rates booked as TRAINS prints them
# (option D) and are listed in the S10 2024 QA file for review.


# Sums Census calculated duty (cal_dut, USD) and consumption imports (con_val, USD): totals, China
# totals and duty by HS chapter as [all partners, ex-China].
def census(path):
    tot = {'cal': 0.0, 'con': 0.0, 'chn_cal': 0.0, 'chn_con': 0.0}
    by_ch = defaultdict(lambda: [0.0, 0.0])
    with open(path, newline='') as fh:
        for row in csv.DictReader(fh):
            cal, con = float(row['cal_dut'] or 0.0), float(row['con_val'] or 0.0)
            tot['cal'] += cal
            tot['con'] += con
            hs6 = (row.get('hs6') or '').zfill(6)
            china = row['cty'] == CENSUS_CHINA_CTY
            if hs6[:2].isdigit():
                by_ch[int(hs6[:2])][0] += cal
                if not china:
                    by_ch[int(hs6[:2])][1] += cal
            if china:
                tot['chn_cal'] += cal
                tot['chn_con'] += con
    return tot, by_ch


# Per HS chapter 1-97: booked duty (BACI, thousand USD / 1e6 = USD billion) against Census duty
# (USD / 1e9 = USD billion), for all partners and ex-China.
# A chapter is far when |booked - Census| >= 0.02 bn and the ratio booked / Census is below 0.5 or
# above 2 (or Census is zero). The 0.02 bn, 0.5 and 2 bars are not sourced in code.
# Far ex-China chapters get a named reason or are listed as unexplained; chapters far only with China
# included are put down to Section 301 duties, which the baseline leaves out.
def usa_chapters(usa_ch, census_ch):
    """Rows for usa_chapter_s10.csv, the unexplained far chapters, and the China-only ones."""
    rows, far, china_only = [], [], []
    for ch in range(1, 98):
        # usa_ch per chapter: [duty, FOB value, ex-China duty, ex-China FOB value], thousand USD.
        b = usa_ch.get(ch) or [0.0, 0.0, 0.0, 0.0]
        c = census_ch.get(ch) or [0.0, 0.0]
        # Skip chapters with no booked trade and no Census duty.
        if b[1] <= 0 and c[0] <= 0:
            continue
        b_bn, bx_bn, c_bn, cx_bn = b[0] / 1e6, b[2] / 1e6, c[0] / 1e9, c[1] / 1e9
        rx = bx_bn / cx_bn if cx_bn > 1e-9 else ''
        ra = b_bn / c_bn if c_bn > 1e-9 else ''
        far_x = abs(bx_bn - cx_bn) >= 0.02 and (rx == '' or rx < 0.5 or rx > 2.0)
        far_all = abs(b_bn - c_bn) >= 0.02 and (ra == '' or ra < 0.5 or ra > 2.0)
        reason = ''
        if far_x:
            klass = 'gtap_rule'
            if ch in CH_232 and bx_bn < cx_bn:
                reason = 'section_232_not_in_baseline'
            elif ch in CH_CRUDE and bx_bn < cx_bn:
                reason = 'hts_specific_cents_per_barrel_not_scaled'
            elif ch in CH_CRUDE and bx_bn > cx_bn and rx != '' and rx <= 3.0:
                # bulk_code_271000 on (v5.6, 2024): refined fuels at the statutory 2710 rates (specific-duty AVEs);
                # Census collects less (foreign-trade zones and drawback on refinery trade). Named up to 3x Census (2022 with the
                # fix: 2.7x); beyond that it stays unexplained (2024: TRAINS 2023 UNCTAD AVEs on the US fuel lines).
                reason = 'statutory_fuel_rate_above_census_ftz_drawback'
            elif ch in CH_NOCAP and bx_bn > cx_bn:
                reason = 'statutory_above_census_no_cap'
            else:
                klass, reason = 'unexplained', 'no_named_reason'
                far.append(ch)
        elif far_all:
            klass, reason = 'gtap_rule', 'china_301_not_in_baseline'
            china_only.append(ch)
        else:
            klass = 'within_bar'
        rows.append([f'{ch:02d}', fnum(b_bn), fnum(b[1] / 1e6), fnum(bx_bn), fnum(b[3] / 1e6), fnum(c_bn), fnum(cx_bn),
                     fnum(rx) if rx != '' else '', fnum(bx_bn - cx_bn), klass, reason])
    return rows, far, china_only


# One row per economy in the collections file: collected cash duty, booked duty of its S10 region and
# their ratio, with a text of likely causes of a gap (GRS statutory against cash, year rule, federal
# only or not an S10 region). For the USA the Census duty (USD million) is shown alongside.
# Returns (rows sorted by ISO, count of rows per cause text).
def customs_rows(path, duty_region, region_set, iso_region, census_duty_m):
    rows, causes = [], defaultdict(int)
    with open(path, newline='') as fh:
        for row in csv.DictReader(fh):
            iso, collected, src = row['iso'], float(row['collected_million_usd'] or 0.0), row['source']
            cause = []
            if iso == 'USA':
                src += ' | OECD GRS T_5123, not Census'
            if 'GRS' in src:
                cause.append('statutory vs cash (E3)')
            if '2021' in src:
                cause.append('year-rule')
            if 'federal' in src.lower():
                cause.append('federal-only')
            if iso not in region_set:
                cause.append('not an S10 region; booked duty is the parent region total, a different unit')
            if not cause:
                cause.append('cash collection, report only (E3)')
            text = '; '.join(cause)
            causes[text] += 1
            booked = duty_region.get(iso) if iso in region_set else None
            # Ratio left blank when there is no booked duty or the collection is zero.
            ratio = fnum(booked / collected) if booked is not None and collected else ''
            rows.append([iso, fnum(collected), src, fnum(booked) if booked is not None else '', ratio,
                         iso if iso in region_set else iso_region.get(iso, ''), text,
                         'cash USD million vs booked duty on VCIF', fnum(census_duty_m) if iso == 'USA' else ''])
    rows.sort(key=lambda r: r[0])
    return rows, causes
