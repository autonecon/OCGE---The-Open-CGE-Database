# File: s07_trade.py (stage S07, merchandise trade; GTAP 12 ch.17B stage order).
# What it does: builds bilateral merchandise trade (VXSB, exports at basic prices,
# FOB, USD) for every exporter x importer x goods sector of the 167 S01 regions, from
# CEPII BACI (reconciled UN Comtrade, HS2017 at HS6, thousand USD FOB). It cleans
# BACI of re-exports and other recording artefacts, applies the rules listed in
# config/s07/trade_choices.csv in a fixed order, maps HS6 to model sectors and checks
# that every step keeps the trade totals it should. It does not change any
# input-output (I-O) cell: comparisons with the OECD ICIO table are report only.
# Reads: BACI (and the HK, SG and CBS re-export statistics through prep_trade/), the
# S01 sets and the HS6-to-sector concordance, UN Comtrade extracts (re-exports, own
# customs totals, metals, partner exports, pair totals), WTO and WDI totals for the
# import caps, US Census Puerto Rico and Virgin Islands trade, BaTIS services, the
# config/s07/ decision tables and the World Bank Pink Sheet for the gold price.
# Writes (stage snapshot S07): the bilateral goods trade table by sector, the
# adjustment ledger, flags, checks and a report (see the outputs section).
# How it fits: S07 feeds S08 (international margins: VXSB -> VXWD -> VIWS) and the
# later trade and tax stages. Energy lines (oil, gas, coal, refined products and
# electricity) are rebuilt from physical volumes in S11.
# Switches: GTAP_BASE_YEAR (2022 default), the variant (lib/variant.py, v5.6) and
# each row of config/s07/trade_choices.csv (choice -> allowed value, see ALLOWED).
"""S07R merchandise trade. Reconciled BACI for every pair. No I-O cell changes.

Rules are the rows of config/s07/trade_choices.csv. This script does not choose.
goods_source=baci_all_pairs is built. pri_vir_trade=in_baci_842 retires the carve.
"""
import os as _os
import sys as _sys
_LIB = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), 'lib'))
if _LIB not in _sys.path:
    _sys.path.append(_LIB)
import decider as D  # noqa: E402  lib/decider.py: config rows with or without a decider column
import csv
import gc
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import sys
import unicodedata
import zipfile
from collections import defaultdict

import duckdb
import pandas as pd

# Base year of the build. Each base year has its own trade-prep cache and output folder.
_Y = os.environ.get('GTAP_BASE_YEAR', '2022')   # a separate prep cache per base year (data-2024 step 6)
os.environ.setdefault('TRADE_PREP_CACHE', '/tmp/trade-prep' if _Y == '2022' else f'/tmp/trade-prep-{_Y}')
os.environ.setdefault('TRADE_PREP_ART', '/tmp/trade-prep-art' if _Y == '2022' else f'/tmp/trade-prep-art-{_Y}')

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + '/lib')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + '/prep_trade')
from stagekit import BASE_YEAR, BUILD, DATA, ROOT, STAGES, Stage, sha256, ICIO_COUNTS
from stagekit import VARIANT, vname  # noqa: E402  (v5.6 variant: lib/variant.py)
# YEAR is the base year as read by stagekit.
YEAR = BASE_YEAR   # data-2024 step 6: year-named inputs follow the base year (2022 reads exactly the files it read before)
# Mine-output source named in role and check text (the rows themselves carry their sources)
GOLD_SRC = 'USGS MYB 2022' if YEAR == 2022 else 'config rows'


# Config and data file names: 2022 uses the undated name (or its v5.6 twin);
# other base years use the year-named file.
def yf(name):
    """Undated 2022 file name -> its year-named twin for other base years (tx_hs2.json -> tx_hs2_2024.json)."""
    stem, ext = os.path.splitext(name)
    if YEAR == 2022:   # v5.6 variant: a config twin <stem>_v56<ext> in config/s07 replaces the 2022 file (lib/variant.py)
        return vname(f'{BUILD}/config/s07', name)
    return vname(f'{BUILD}/config/s07', f'{stem}_{YEAR}{ext}')   # 2024c twin: <stem>_2024_c<ext> where it exists
import baci_reexports as BR
import retained_imports as RI
import reliability as REL

# Quotes used on ledger and flag rows. Chapter, section, PDF page.
# Short source quotes written on ledger and flag rows (document, page, quoted text).
Q_BAL = ('Aguiar et al. 2022 p.6 ("the initial trade data is not balanced, i.e., world exports differ from world imports")')
Q_RET = ('Aguiar et al. 2025 p.12 ("converting total imports into retained imports"); GTAP 7 ch.9A p.2; '
         f'C&SD Annual Digest of Statistics {YEAR + 1} Table 3.1 p.67 and note 3.7 p.60')
Q_REEX = ('Aguiar et al. 2025 p.12 §3.2.6 ("re-exports are reassigned to the country of origin" and "only domestically-produced exports are recorded")')
Q_GTAP7 = ('GTAP 7 ch.9A p.1 ("Indirect trade is not permitted in the GTAP Data Base and it must be dealt with")')
Q_HS = ('Aguiar et al. 2022 p.11 §3.2.6 ("We use a concordance between the HS6 and GTAP sectors to aggregate the HS6 flows")')
Q_FIT = ('GTAP 12 ch.17B §B.9 p.7 ("there is a trade module where merchandise and services trade data is prepared"; FIT reconciles the I-O table with trade)')
Q_TRADE_WINS = ('GTAP 12 ch.9A p.3 ("it is the production targets, not the export targets, that must give way")')
Q_TRAVEL = ('GTAP 12 ch.10B p.3 ("traveler\'s expenditures are allocated as trade among countries using information about private consumption")')
Q_ENERGY = ('Aguiar et al. 2025 p.14 ("energy trade data is constructed using data from IEA")')
Q_VFOB = ('GTAP 12 ch.02 p.5 ("Export Duties VFOB / VXSB")')
Q_SELECT = ('GTAP 7 ch.9A p.6 §9.A.4 ("the actual trade flow is more likely represented by one of the country\'s reports rather than by an adjusted average of the both reports")')
Q_LIE = ('GTAP 12 ch.10A resource 7646 abstract ("Liechtenstein is reported within Switzerland"); not in the public chapter text on disk')

# Goods sectors whose trade S07 builds (S01 sector codes). The last five (wat, pub,
# art, pro, pst) are sectors with some goods lines that S01 moved; they stay in VXSB.
GOODS = (
    'crp for fsh coa oil gas ore min fbt tal wod pap pet chm pha rpl nmm stl nfm fmp elc eeq mac mvh shp tre omf '
    'wat pub art pro pst'
).split()
MOVED = ('wat', 'pub', 'art', 'pro', 'pst')
# ICIO goods industries: oil and gas are one ICIO industry (B06) and are split by HS line.
ICIO_GOODS = []
for _s in GOODS:
    if _s in MOVED:
        ICIO_GOODS.append(_s)
        continue
    _ic = 'B06' if _s in ('oil', 'gas') else _s
    if _ic not in ICIO_GOODS:
        ICIO_GOODS.append(_ic)
ELY = 'ely'
# HS6 lines that define crude oil and natural gas (PLAN_ERRATA E29: LPG and NGL go to pet).
OIL_HS = ('270900', '271410')
GAS_HS = ('271111', '271121')
# Constants below name each option of a trade choice. The long tokens are the exact
# values allowed in config/s07/trade_choices.csv; a row with any other value stops the run.
# beta v4 P26 tier 1 (choice reexport_comtrade_rx): Comtrade 2022 RX / X by HS2 for every single-country region that reports
# re-exports (not HKG, NLD, SGP, which have their own rule; not the USA or BEL unless reexport_rx_usa_bel), energy lines (HS 27)
# left to S11, each region x sector removal capped at its BACI exports above the prior's exports
RX_TIER1 = 'comtrade_rx_x_hs2_single_country_reporters_capped_at_baci_exports_above_prior_exports_energy_to_s11'
RX_OWN_RULE = ('HKG', 'NLD', 'SGP')
RX_EXTRA = {'off': (), 'usa': ('USA',), 'usa_bel': ('USA', 'BEL'), 'usa_bel_nbb': ('USA', 'BEL')}
BEL_SHARE_FILE = f'bel_quasi_transit_{YEAR}/bel_quasi_transit_share_hs2_{YEAR}.csv'    # Comext community less Comtrade (NBB) national concept
# beta v4 P18 (choice transit_import_cap): importer-total cap for the traced transit regions
TRANSIT_CAP = 'importer_goods_imports_capped_at_wto_merchandise_imports_excluding_energy_and_precious_metal_lines'
TRANSIT_CAP_COLUMNS = ('region', 'goods_imports_musd', 'excluded_hs_prefixes', 'source', 'url', 'decided_by', 'decided_at', 'basis')
# beta v4 P39 (choice gold_reexport): exports of a listed gold line above recorded imports plus mine output are re-exports of
# unrecorded dore, rerouted to the destinations from the listed origin
GOLD_RX = 'listed_exporters_hs7108_exports_above_recorded_imports_plus_usgs_mine_output_rerouted_from_listed_origin'
GOLD_RX_COLUMNS = ('region', 'hs_prefix', 'mine_output_kg', 'origin', 'source', 'url', 'decided_by', 'decided_at', 'basis')
GOLD_PRICE_SHEET = 'wb_pinksheet/CMO-Historical-Data-Annual.xlsx'
# Kilograms per troy ounce (gold prices are per troy ounce).
TROY_OZ_KG = 0.0311034768
# beta v5 G (choice gold_reexport = METAL_RX): P39 generalised. Each row of config/s07/metal_reexport_2022.csv caps the
# region's BACI exports on its HS prefix at max(own customs exports, mine output + recorded imports); the excess is
# rerouted from the origin (as P39) or, with origin `drop`, removed from both sides (the importers' reports of smuggled
# artisanal gold that the exporter's customs and national accounts never record)
METAL_RX = 'metal_reexport_excess_above_max_own_customs_or_mine_plus_imports_dropped_or_rerouted'
METAL_RX_COLUMNS = ('region', 'hs_prefix', 'mine_output_kg', 'price', 'own_customs', 'origin', 'source', 'url',
                    'decided_by', 'decided_at', 'basis')
METAL_CUSTOMS_DIR = f'un_comtrade_metals_{YEAR}'      # Comtrade 2022 exports to World by reporter, comtrade_X_<prefix>_2022.json
# Tolerance (USD million) on the metal ceiling check S07-H23.
METAL_CEILING_TOL_MUSD = 200.0
# 8 Dec 2026 (deep QA bug 5): own_customs keys that cap at the exporter's official value (config/s07/metal_official_value_<year>.csv)
METAL_OFFICIAL_KEYS = ('official', 'official_value_only')
METAL_OFFICIAL_COLUMNS = ('region', 'hs_prefix', 'value_musd', 'source', 'url', 'decided_by', 'decided_at', 'basis')                     # S07-H23: no listed row ends more than 0.2 bn above its ceiling
# beta v5 T1 (three choices, Aguiar et al. 2025 p.12; GTAP 7 ch.9A p.9A-2): re-exports the v4 tier-1 cap kept
RX_HIGH = 'rx_share_at_least_0.90_capped_at_baci_less_comtrade_domestic_exports_not_at_the_prior'
# Re-export share threshold for the RX_HIGH rule.
RX_HIGH_SHARE = 0.9
RX_SURPLUS = 'listed_non_reporters_sector_exports_above_prior_capped_at_imports_where_imports_exceed_exports'
RX_SURPLUS_COLUMNS = ('region', 'source', 'decided_by', 'decided_at', 'basis')
HKG_DX_CAP = 'hkg_exports_above_csd_domestic_exports_by_destination_and_hs2_to_the_origin'
# beta v5 T2 (choice reexport_rx_usa_bel = usa_bel_nbb): BEL from NBB's own national and community concept tables
NBB_BEL_FILE = f'nbb_bel_trade_{YEAR}/bel_nbb_concepts_hs2_{YEAR}.csv'   # hs2, national_eur, community_eur (exports)
# beta v5 B (choice importer_floor): the mirror of the transit cap. A listed importer's BACI imports outside energy (S11)
# and precious metals are raised to its own customs total (UN Comtrade, CIF over the importer's beta v4 VCIF/VFOB), the
# top-up placed on the partner x HS2 cells where the importer reports more than BACI holds
IMPORTER_FLOOR = 'listed_importers_baci_imports_raised_to_own_customs_by_partner_hs2_excluding_energy_precious_and_reimports'
IMPORTER_FLOOR_COLUMNS = ('region', 'reporter_code', 'cif_fob', 'excluded_hs_prefixes', 'source', 'url', 'decided_by',
                          'decided_at', 'basis')
FLOOR_DIR = f'un_comtrade_import_floor_{YEAR}'        # M_<code>/M_<code>_<hs2>.json, M_<code>_TOTAL.json
# beta v5 B follow-up (choice importer_floor_partner_cap; rebuild QA 2026-10-27: TWN exports 540.9 bn after the
# floor against 477.8 bn in its own customs): a partner's top-up is cut so its BACI goods exports stay at most its own
# UN Comtrade 2022 total exports (FOB), single-country regions only; the cut part is not placed elsewhere
FLOOR_PARTNER_CAP = 'partner_topup_capped_at_own_comtrade_total_exports'
PARTNER_X_FILE = f'un_comtrade_partner_x_{YEAR}/comtrade_X_TOTAL_{YEAR}.json'
# beta v5 B2, M1, M2 (choice transit_import_cap = TRANSIT_CAP_V5): the v4 rows plus POL and KEN, and KGZ tightened to
# retained imports; cap_scope all_lines caps all goods lines with the excluded lines' BACI value inside the total
TRANSIT_CAP_V5 = 'importer_goods_imports_capped_at_wto_merchandise_imports_v5_rows_with_pol_ken_and_kgz_retained_imports'
TRANSIT_CAP_V5_COLUMNS = TRANSIT_CAP_COLUMNS + ('cap_scope', 'cif_fob', 'fix')
# v6.1 (choice transit_import_cap = TRANSIT_CAP_V61): the v5 rows, and every metal re-export region whose excess gold
# exports are dropped (config/s07/metal_reexport_2022.csv, origin drop) and that has no v5 row has its goods imports capped at
# its own BoP goods imports (WDI BM.GSR.MRCH.CD 2022, FOB, read from data/wdi_bop). Those regions' exports already follow
# their own customs and mine data over the partners' mirror reports; the cap applies the same more reliable reporter to their
# imports (GTAP 7 ch.9A pp.9A-1 to 9A-3). All goods lines are capped (all_lines; energy and precious-metal lines keep their
# BACI value inside the total) and the BoP total is already FOB (cif_fob 1). Cap only: a region below its BoP total is left
# alone. Which reporter is the more reliable for these regions is our reading; labelled departure.
TRANSIT_CAP_V61 = TRANSIT_CAP_V5 + '_and_gold_drop_regions_at_own_bop_goods_imports'
TRANSIT_CAP_V61_PREFIXES = ['27', '7102', '7106', '7108', '7110', '7112']
WDI_BOP_FILE = f'wdi_bop/wdi_bop_goods_services_{YEAR}.csv'
# Stress test B8 (9 Dec 2026, DECISION_services_floor_and_mirror_exports_2026-12-09.md option A): listed exporters whose BACI
# (importer-dominated) exports run far above their own customs exports. GTAP 7 ch.9A pp.9A-1 to 9A-3 takes, per flow, the report
# of the more reliable reporter; for these exporters we read the exporter's own customs report as the more reliable one. Their
# BACI exports outside the main energy lines (S11 rebuilds them from volumes) and gold (the metal rule) are scaled down to at most
# EXPORTER_CAP_MARGIN times the same lines in their own Comtrade report (total less the HS 2701, 2709, 2710, 271111, 271121,
# 2716 and 7108 exports already on disk, FOB); both sides of each flow fall. Mirror of transit_import_cap.
# Stress test B8 option B (decided 2026-12-09 04:59 UTC): GTAP's reliability reconciliation (prep_trade/reliability.py)
REL_PICK = 'gtap_reliability_index_pick_per_country_pair_on_own_comtrade_totals_baci_hs6_mix_kept'
REL_DIR = f'un_comtrade_pairs_{YEAR}'
EXPORTER_CAP = 'listed_exporters_scaled_to_own_comtrade_exports_x1.1_outside_main_energy_lines_and_gold'
# Exports of a listed exporter may be at most 1.1 x its own customs exports (source not recorded in code; labelled choice).
EXPORTER_CAP_MARGIN = 1.1
EXPORTER_CAP_LINES = ('2701', '2709', '2710', '271111', '271121', '2716', '7108')
# 12 Dec 2026 (choice processing_roundtrip; the independent review reply Q4, approved plan):
# goods sent abroad for processing and returned without a change of ownership are not exports or imports of the
# processing economy (BPM6 10.62-10.64, SNA 2008 14.112; GTAP 12 ch.10B drops the processing fee, BaTIS SA). Customs
# (BACI) books both legs at the full value of the goods. For each listed (region, partner, HS prefix) both legs are
# removed: region -> partner and partner -> region on the prefix. Rows in config/s07/processing_roundtrip_<year>.csv,
# each with the evidence that the pair is processing (BoP goods vs customs gap, BoP SA processing fees).
PROC_RT = 'listed_goods_for_processing_round_trips_removed_both_legs_bpm6'
PROC_RT_COLUMNS = ('region', 'partner', 'hs_prefix', 'source', 'decided_by', 'decided_at', 'basis')
# 12 Dec 2026 (choice hkg_rx_china_by_origin; China trade-gap scope Part B, approved for the China twins 11 Dec 16:37Z
# with the independent review watchpoints): Hong Kong's re-exports to China by origin (C&SD Trade-IDDS rx_od) that BACI never puts on
# the origin -> CHN route are added to it. Per origin O: the C&SD re-exports O -> HK -> CN at re-export value (the HK
# margin step that follows takes HK's margin off, leaving import value), less what the HKG hub step already moved to O ->
# CHN, capped at what the HKG retained-import step deleted from O -> HKG (so it is a reroute of goods already in O's
# exports: O's total never rises above its pre-retained level and no other route of O is cut), spread by spread_by_record
# (15 Dec 2026: HS2 room under China's own record by origin, then HS6 by those deletions); the whole addition capped so that CHN's imports stay at most its China-customs floor target (when the floor
# is on). GTAP 7 ch.9A (re-exports to origin); Aguiar et al. 2022 (retained imports of re-exporters).
HK_RX_CHN = 'hkg_reexports_to_chn_by_origin_rerouted_from_retained_import_deletions_capped_at_chn_customs'
# 12 Dec 2026 (choice hub_pool_consistency; China twins, we 12 Dec 08:31Z): goods an exporter ships to a re-export hub
# are deleted from the hub route by the retained-import steps, and the importers that finally receive them record them by
# origin. When those importers' records together exceed what went through the hubs, part of the same goods is counted
# twice. The rule is the same for every exporter; see hub_pool_consistency().
HUB_POOL = 'origin_claims_above_own_records_scaled_to_hub_routed_pool_where_exports_exceed_own_total'
HUB_POOL_HUBS = ('HKG', 'SGP', 'NLD')
# 14 Dec 2026 (choice hub_reexport_room_guard; Taiwan QA reply 5c0007b6, the independent review): the mirror pick sets a pair
# whose importer is the more reliable reporter to the importer's own record, which counts goods by ORIGIN, so it already
# holds the origin's goods that reached it through a re-export hub. The hub and Comtrade re-export steps that follow then
# add the same goods to origin -> destination again (settle_claim). With this choice on, that addition is capped at the
# room left under the importer's own record (record - current flow), the same guard hkg_rx_china uses for China. The
# re-export still leaves the hub's exports; only the second count on origin -> destination is withheld. Gehlhar (2017)
# slide 3: mirror flows are taken excluding re-exported commodities before the re-exports are added back (A+B+C+D).
# 14 Dec 2026 (choice own_export_ceiling; China twins, the decision 14 Dec 11:13Z after the independent review QA reply 5c0007b6):
# Taiwan's partners record 680 bn of imports from Taiwan against Taiwan's own customs exports of 475 bn (2024); even
# without Hong Kong and Singapore they exceed Taiwan's whole export total by 74 bn, mostly chips (HS 8542), whose
# origin is the wafer-fab country wherever they are packaged (US CBP rulings N326981, H341544), so the same silicon
# is counted by the packaging country and by the final buyer. Goods that never left Taiwan cannot be its exports
# (GTAP 7 ch.9A p.9A-1 "Indirect trade is not permitted"; Aguiar et al. 2025 s.3.2.6 "only domestically-produced
# exports are recorded"). The listed region's exports are scaled down, every route alike (China included, no floor
# by partner), so that each product group is at most its own customs record: HS 84, HS 8542, the rest of HS 85, and
# all other goods (own ALL less own 84 and 85, less our energy and gold lines, which keep their value). Our rule; it
# extends importer_floor_partner_cap (no partner above its own total). Runs last in the prep, on HS6 flows.
OWN_CEIL = 'listed_exporters_scaled_to_own_customs_record_by_product_group_hs84_hs8542_hs85rest_other'
OWN_CEIL_COLUMNS = ['region', 'files', 'source', 'decided_by', 'decided_at', 'basis']
OWN_CEIL_GROUPS = ('hs84', 'hs8542', 'hs85_rest', 'other')
HUB_ROOM_GUARD = 'hub_reexport_additions_capped_at_room_under_importer_own_record_where_the_pick_chose_the_importer'   # the hubs with a retained-import step in S07 (retained_imports_s07r.csv)
HUB_POOL_MIN_SHARE = 0.05               # our choice: hub-routed exports at least 5% of the exporter's own total
# 14 Dec 2026 (choice hub_routed_exporter_record; China deep dive, we 14 Dec 14:10Z: fix our own routing errors, keep
# the real differences between records, force nothing). The mirror reliability pick runs before the hub steps. Where it
# takes the EXPORTER's record for a pair O -> D, that record books goods O shipped via a hub to the hub (China books its
# goods for Germany that land in Rotterdam to the Netherlands), while D's own record counts them as from O (country of
# origin). The hub retained-import steps then delete them from O -> hub, and the hub step re-routes only what BACI shows
# leaving the hub for D, which is little when D records by origin. Those goods end up on no route. This step puts them
# back on O -> D, bounded twice so nothing is forced:
#   (1) Hong Kong, with data: C&SD re-exports O -> HK -> D (rx_od, re-export value; the HK margin step that follows takes
#       HK's margin off), times the exporter-record share of the pair, less what the HKG hub step already moved onto O -> D;
#   (2) Netherlands and Singapore, which publish no origin x destination table: the gap between D's own record of imports
#       from O (put on a FOB basis by the pick's cif factor) and O's record, on the exporter-record pairs, less what the NLD
#       and SGP hub steps and (1) already put on O -> D.
# Each addition comes out of what the hub's retained-import step deleted from O -> hub (less what Part B already used),
# spread by spread_by_record (15 Dec 2026: HS2 room under the destination's own record for CHN and MEX, wants capped at
# that room first; elsewhere the route's own HS2 mix; HS6 by those deletions), so O's total never rises above its level
# before the retained-import step and CHN and MEX never rise above their own HS2 records by origin (other importers have
# no HS2 record here). GTAP 7 ch.9A p.9A-1 and §9.A.5 p.9A-7 (re-exports reassigned to the origin);
# Aguiar et al. 2022 (retained imports of re-exporters). Our rule (not_in_gtap_text in this form).
HUB_ROUTED = 'hub_routed_goods_on_exporter_record_pairs_rerouted_from_retained_deletions_capped_at_importer_record'
# Every choice that must have a row in config/s07/trade_choices.csv, in the order they are read.
CHOICE_ORDER = (
    'goods_source', 'icio_compare', 'goods_sectors', 'mixed_sectors', 'dpabr_excluded',
    'reexport_hubs', 'baci_vintage', 'mirror_reconciliation', 'row_row_level', 'intra_composite',
    'valuation', 'b06_split', 'energy_override', 'hub_cap', 'pri_vir_trade', 'pri_vir_source',
    'flag_registry_ships', 'hub_margins', 'absent_pairs_fill', 'currency_lines', 'reexport_comtrade_rx', 'reexport_rx_usa_bel',
    'transit_import_cap', 'gold_reexport',
    'reexport_high_share', 'reexport_import_surplus', 'hkg_domestic_export_cap', 'importer_floor',
    'importer_floor_partner_cap', 'exporter_own_customs_cap', 'mirror_reliability_pick', 'processing_roundtrip',
    'hkg_rx_china_by_origin', 'hub_routed_exporter_record', 'hub_pool_consistency', 'hub_reexport_room_guard', 'own_export_ceiling',
)

# beta v4 P13 (choice absent_pairs_fill); data-2024 step 9b (external review, verified 2 Dec 2026): a pair absent in the
# base year is filled from the LATEST year back to FILL_FLOOR in which it has rows. At 2022 this is 2021 only (unchanged);
# at 2024 a one-year lookback to 2023 lost RUS-BLR (42.8 bn), IRN-IRQ (7.3 bn) and other pairs that stopped reporting in 2022.
FILL_FLOOR = 2021
# Years searched for an absent-pair fill, latest first.
FILL_YEARS = list(range(YEAR - 1, FILL_FLOOR - 1, -1))
ABSENT_FILL_TOKEN = (f'baci_{YEAR - 1}_hs6_times_world_hs2_growth_where_the_country_pair_is_absent_on_every_{YEAR}_line'
                     if len(FILL_YEARS) == 1 else
                     f'latest_baci_year_{YEAR - 1}_back_to_{FILL_FLOOR}_hs6_times_world_hs2_growth_where_the_country_pair_is_absent_on_every_{YEAR}_line')
FILL_LABEL = str(FILL_YEARS[0]) if len(FILL_YEARS) == 1 else f'{FILL_YEARS[0]}-{FILL_FLOOR} (latest year with rows)'
# data-2024 step 9b review A3 (2 Dec 2026): at non-2022 base years a pair is filled only if NEITHER partner is a base-year
# Comtrade reporter in the release BACI V202601 was built from. Reporter = in the Comtrade data-availability list for the
# base year (public getDA, HS, annual; data/un_comtrade_reporters/da_HS_<year>.json) with firstReleased before
# BACI_CUTOFF. A reporter's absent pair is its own reported zero, not a gap. BACI_CUTOFF is an assumption: CEPII released
# V202601 in January 2026 and does not publish its extraction date. The 2022 build is frozen (no guard).
BACI_CUTOFF = '2026-01-01'
REPORTER_GUARD = YEAR != 2022


# Read the Comtrade data-availability list and return the reporters released before the cut-off.
def base_year_reporters(path, cutoff=BACI_CUTOFF):
    """ISO3 codes of the base-year Comtrade reporters released before cutoff (getDA JSON)."""
    rows = json.load(open(path))['data']
    return sorted({r['reporterISO'] for r in rows if r.get('reporterISO') and str(r.get('firstReleased', ''))[:10] < cutoff})


# Allowed values per choice. Any other value in trade_choices.csv stops the run.
ALLOWED = {
    'goods_source': {'baci_all_pairs'},
    'icio_compare': {'icio_goods_compare_s07r_report_only'},
    'goods_sectors': {' '.join(GOODS)},
    'mixed_sectors': {'ely_to_S11_only'},
    'dpabr_excluded': {'yes'},
    'reexport_hubs': {'HKG,NLD,SGP'},
    'baci_vintage': {f'BACI HS17 V202601 year {YEAR}'},
    'mirror_reconciliation': {'baci_cepii_as_published'},
    'row_row_level': {'baci_fob'},
    'intra_composite': {'diagonal'},
    'valuation': {'fob_pre_export_tax'},
    'b06_split': {'baci_hs_direct'},
    'energy_override': {'defer_to_S11'},
    'hub_cap': {'report_only'},
    'pri_vir_trade': {'in_baci_842'},
    'pri_vir_source': {f'census_intltrade_statehs_{YEAR}_hs6'},
    'flag_registry_ships': {'drop_hs8901_8906_open_registries'},
    'hub_margins': {'hkg_reexport_margin_to_trd_services'},
    # beta v4 P13 and P22 (2026-10-26)
    'absent_pairs_fill': {ABSENT_FILL_TOKEN, 'off'},
    'currency_lines': {'drop_hs490700_banknotes_and_securities', 'off'},
    # beta v4 P26 (tier 1 on; USA and BEL are the decision) and P18
    'reexport_comtrade_rx': {RX_TIER1, 'off'},
    'reexport_rx_usa_bel': set(RX_EXTRA),
    'transit_import_cap': {TRANSIT_CAP, TRANSIT_CAP_V5, TRANSIT_CAP_V61, 'off'},
    'gold_reexport': {GOLD_RX, METAL_RX, 'off'},
    # beta v5 (We approved the v5 package 2026-10-27 08:39 UTC): T1, B
    'reexport_high_share': {RX_HIGH, 'off'},
    'reexport_import_surplus': {RX_SURPLUS, 'off'},
    'hkg_domestic_export_cap': {HKG_DX_CAP, 'off'},
    'importer_floor': {IMPORTER_FLOOR, 'off'},
    'importer_floor_partner_cap': {FLOOR_PARTNER_CAP, 'off'},
    'exporter_own_customs_cap': {EXPORTER_CAP, 'off'},
    'mirror_reliability_pick': {REL_PICK, 'off'},
    'processing_roundtrip': {PROC_RT, 'off'},
    'hkg_rx_china_by_origin': {HK_RX_CHN, 'off'},
    'hub_pool_consistency': {HUB_POOL, 'off'},
    'hub_reexport_room_guard': {HUB_ROOM_GUARD, 'off'},
    'own_export_ceiling': {OWN_CEIL, 'off'},
    'hub_routed_exporter_record': {HUB_ROUTED, 'off'},
}
# Short aliases of the tokens used in the code below.
ABSENT_FILL = ABSENT_FILL_TOKEN
CURRENCY_DROP = 'drop_hs490700_banknotes_and_securities'
CURRENCY_HS6 = ('490700',)
FILL_YEAR = YEAR - 1   # first (most recent) fill year; FILL_YEARS lists all, latest first
# Status values a choice row may carry: follows GTAP, an approved departure, a logged
# departure, or a point the GTAP text does not cover.
GTAP_STATUS = {'gtap', 'approved_departure', 'departure_logged', 'not_in_gtap_text'}
# The 27 merchandise industries. wat pub art pro pst stay in VXSB but are not in the ICIO goods residual.
GOODS_27 = tuple(s for s in GOODS if s not in MOVED)
ICIO_INDUSTRIES = []
for _s in GOODS_27:
    _ic = 'B06' if _s in ('oil', 'gas') else _s
    if _ic not in ICIO_INDUSTRIES:
        ICIO_INDUSTRIES.append(_ic)
# Concordance still labels these ely. They are not electricity. Remap before the DuckDB sum.
# 220190 is GTAP BT (links split fbt/ely/wat); the whole line goes to fbt.
# 270500 is GTAP GDT, which S01 merges into ely; it is booked as gas and flagged.
# 284450 is GTAP CHM. 271600 stays ely.
ELY_NOT_ELEC = {'220190': 'fbt', '270500': 'gas', '284450': 'chm'}
# Census items of the Puerto Rico and Virgin Islands control file and the HS6 JSON extracts read.
CENSUS_CONTROL_ITEMS = (
    'PR_exports', 'PR_imports', 'VI_exports', 'VI_imports', 'excluded_sectors', 'excluded_limit',
)
CENSUS_JSON_FILES = (
    ('PR', 'exports', f'pr_exports_statehs_hs6_{YEAR}.json'),
    ('PR', 'imports', f'pr_imports_statehs_hs6_{YEAR}.json'),
    ('VI', 'exports', f'vi_exports_statehs_hs6_{YEAR}.json'),
    ('VI', 'imports', f'vi_imports_statehs_hs6_{YEAR}.json'),
)
# DROP: values below this (thousand USD) are treated as zero when writing.
# SIZE_LIMIT: output files above 50 MiB are written in parts or compressed (see the writers below).
DROP = 1e-12
SIZE_LIMIT = 50 * 1024 * 1024


# Format a number for the CSV outputs: up to 10 decimals, trailing zeros removed,
# '0' for tiny values and negative zero, 'nan' for NaN.
def fnum(x):
    x = float(x)
    if x != x:
        return 'nan'
    if abs(x) < 5e-13:
        return '0'
    s = f'{x:.10f}'
    if '.' in s:
        s = s.rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


# Make dst a symbolic link to src (replacing any other file or link there).
def link(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.lexists(dst):
        if os.path.realpath(dst) == os.path.realpath(src):
            return
        os.remove(dst)
    os.symlink(src, dst)


def ensure_cache(paths, fill_year=None):
    """Point the prep's cache at the MANIFEST files, and extract the 2022 BACI year (and fill_year, beta v4 P13). Returns the
    fill year's CSV path, or None."""
    # The prep scripts read fixed paths inside the cache; link the MANIFEST-checked files there.
    raw = os.path.join(os.environ['TRADE_PREP_CACHE'], 'raw')
    link(paths['baci_zip'], os.path.join(raw, 'BACI_HS17_V202601.zip'))
    link(paths['xlsx'], os.path.join(raw, 'ref', 'HS2017toSITC4.xlsx'))
    link(paths['countries'], os.path.join(raw, 'ref', 'countries.json'))
    link(paths['api_txt'], os.path.join(raw, 'probes', 'API_eng.txt'))
    for name in ('tx_hs2.json', 'rx_hs2.json', 'rx_od.json', 'dx_hs2.json', 'totals.json', 'm_co_hs2.json'):
        link(paths[name], os.path.join(raw, 'hk', name))
    for name in ('M451521.json', 'M451501.json', 'M451001.json', 'M451001_imports.json'):
        link(paths[name], os.path.join(raw, 'sg', name))
    for name in (f'typed_{YEAR}.json', 'landen.json', 'sitc.json'):
        link(paths[name], os.path.join(raw, 'cbs', name))
    dest = os.path.join(raw, 'baci')
    os.makedirs(dest, exist_ok=True)
    csv_path = os.path.join(dest, f'BACI_HS17_Y{YEAR}_V202601.csv')
    cc_path = os.path.join(dest, 'country_codes_V202601.csv')
    # Extract the base-year BACI CSV only if it is missing or looks truncated (under 300 MB).
    if not (os.path.exists(csv_path) and os.path.getsize(csv_path) > 300_000_000 and os.path.exists(cc_path)):
        with zipfile.ZipFile(paths['baci_zip']) as zf:
            zf.extract(f'BACI_HS17_Y{YEAR}_V202601.csv', dest)
            zf.extract('country_codes_V202601.csv', dest)
    if fill_year is not None:
        # beta v4 P13 (choice absent_pairs_fill): the 2021 year file of the same locked zip
        name = f'BACI_HS17_Y{fill_year}_V202601.csv'
        if not (os.path.exists(os.path.join(dest, name)) and os.path.getsize(os.path.join(dest, name)) > 300_000_000):
            with zipfile.ZipFile(paths['baci_zip']) as zf:
                zf.extract(name, dest)
        return os.path.join(dest, name)
    return None


# Read config/s07/trade_choices.csv into {choice: row}.
def load_choices(path):
    rows = list(csv.DictReader(open(path)))
    return {r['choice']: r for r in rows}


# Hub re-export step used inside S07 (same accounting as baci_reexports.apply_hub,
# without the HS6 ledger). For a funded amount f on origin O, hub H, destination D:
# H -> D falls by f, O -> H falls by f (unless debit_imports is False), O -> D rises by f
# (intra-region when O = D). Returns the funded, added and intra totals (thousand USD).
def apply_hub_slim(con, hub, identified_sql, weight_sql, debit_imports=True):
    """The prep's hub update without the HS6 ledger (that table is tens of millions of rows).

    Totals are the same identities as baci_reexports.apply_hub: funded removal, the
    origin-to-destination addition, and the intra-region addition.
    """
    for table in ('identified', 'claim', 'scale', 'funded', 'delta'):
        con.execute(f'DROP TABLE IF EXISTS {table}')
    con.execute(f'CREATE TABLE identified AS {identified_sql}')
    con.execute(f'CREATE TABLE claim AS {weight_sql}')
    stats = settle_claim(con, hub, debit_imports=debit_imports)
    for table in ('identified', 'claim'):
        con.execute(f'DROP TABLE IF EXISTS {table}')
    return {'funded': stats[0], 'added': stats[1], 'intra': stats[2], 'withheld': stats[3]}


def settle_claim(con, hub, imports=None, debit_imports=True):
    """Fund the claim table from the hub's imports and move the funded value to origin -> destination.

    imports: a table of the hub's imports (origin, hs6, value) to read in place of flows; same rows for these HS6.
    debit_imports False (beta v5 T1, HKG domestic-export cap): the origin -> hub imports are not lowered, because the
    retained-import step (retained_imports.apply) later sets them to the published retained imports, which already
    leave out every re-export. The funding cap by origin x HS6 still applies.
    Returns (funded, added, intra) in thousand USD.
    """
    # Funding source: a given table of hub imports, or the current flows into the hub.
    src = (f"{imports} m ON m.origin = c.origin AND m.hs6 = c.hs6" if imports else
           f"flows m ON m.exporter = c.origin AND m.importer = '{hub}' AND m.hs6 = c.hs6")
    # Scale per origin x HS6: the claims on one origin cannot use more than its exports to
    # the hub in that HS6. scale = 1 if covered, 0 if nothing is there, else available / claims.
    con.execute(f"""
        CREATE TABLE scale AS
        SELECT c.origin, c.hs6,
               SUM(c.claim) AS claim_sum,
               COALESCE(m.value, 0) AS available,
               CASE
                 WHEN SUM(c.claim) <= COALESCE(m.value, 0) THEN 1.0
                 WHEN COALESCE(m.value, 0) <= 0 THEN 0.0
                 ELSE COALESCE(m.value, 0) / SUM(c.claim)
               END AS scale
        FROM claim c
        LEFT JOIN {src}
        GROUP BY c.origin, c.hs6, m.value
    """)
    con.execute("""
        CREATE TABLE funded AS
        SELECT c.dest, c.hs6, c.origin, c.claim * s.scale AS funded
        FROM claim c
        JOIN scale s USING (origin, hs6)
        WHERE c.claim * s.scale > 0
    """)
    # choice hub_reexport_room_guard: when table room_guard_rec exists (built after the mirror pick), the origin ->
    # destination addition of a guarded pair is scaled by k = room / addition (at most 1), where room = the importer's
    # own record of imports from the origin (FOB, thousand USD) less the pair's current flow, all lines. Pairs not in
    # room_guard_rec keep k = 1. What is withheld is logged per hub x origin x destination in room_guard_log.
    guard = con.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 'room_guard_rec'").fetchone()[0] > 0
    con.execute('DROP TABLE IF EXISTS add_k')
    if guard:
        con.execute("""
            CREATE TABLE add_k AS
            SELECT a.origin, a.dest, a.wanted, r.rec, COALESCE(c.cur, 0) AS cur,
                   GREATEST(r.rec - COALESCE(c.cur, 0), 0) AS room,
                   LEAST(1.0, GREATEST(r.rec - COALESCE(c.cur, 0), 0) / a.wanted) AS k
            FROM (SELECT origin, dest, SUM(funded) AS wanted FROM funded WHERE origin <> dest GROUP BY 1, 2) a
            JOIN room_guard_rec r ON r.exporter = a.origin AND r.importer = a.dest
            LEFT JOIN (SELECT exporter, importer, SUM(value) AS cur FROM flows GROUP BY 1, 2) c
              ON c.exporter = a.origin AND c.importer = a.dest
            WHERE a.wanted > 0
        """)
        con.execute(f"""INSERT INTO room_guard_log SELECT '{hub}', origin, dest, wanted, rec, cur, wanted * k FROM add_k WHERE k < 1""")
    else:
        con.execute('CREATE TABLE add_k(origin VARCHAR, dest VARCHAR, wanted DOUBLE, rec DOUBLE, cur DOUBLE, room DOUBLE, k DOUBLE)')
    # Net change per cell from the three legs (see the docstring of apply_hub_slim); the third leg is scaled by add_k.
    con.execute(f"""
        CREATE TABLE delta AS
        SELECT exporter, importer, hs6, SUM(d_value) AS d_value
        FROM (
            SELECT '{hub}' AS exporter, dest AS importer, hs6, -SUM(funded) AS d_value
            FROM funded GROUP BY dest, hs6
            UNION ALL
            SELECT origin AS exporter, '{hub}' AS importer, hs6, -SUM(funded) AS d_value
            FROM funded WHERE {'TRUE' if debit_imports else 'FALSE'} GROUP BY origin, hs6
            UNION ALL
            SELECT f.origin AS exporter, f.dest AS importer, f.hs6, SUM(f.funded * COALESCE(k.k, 1.0)) AS d_value
            FROM funded f LEFT JOIN add_k k ON k.origin = f.origin AND k.dest = f.dest
            WHERE f.origin <> f.dest GROUP BY f.origin, f.dest, f.hs6
        )
        GROUP BY 1, 2, 3
    """)
    # Funded value with origin = destination leaves bilateral trade and goes to intra-region.
    con.execute(f"""
        INSERT INTO intra_add
        SELECT '{hub}', origin, hs6, SUM(funded)
        FROM funded WHERE origin = dest
        GROUP BY origin, hs6
    """)
    # Change existing cells (quantities cleared), then insert new origin -> destination cells.
    con.execute("""
        UPDATE flows
        SET value = flows.value + delta.d_value, qty = NULL, qty_ok = FALSE
        FROM delta
        WHERE flows.exporter = delta.exporter
          AND flows.importer = delta.importer
          AND flows.hs6 = delta.hs6
    """)
    con.execute("""
        INSERT INTO flows
        SELECT d.exporter, d.importer, d.hs6, d.d_value, NULL, FALSE
        FROM delta d
        ANTI JOIN flows f USING (exporter, importer, hs6)
    """)
    stats = con.execute("""
        SELECT COALESCE(SUM(funded), 0),
               COALESCE(SUM(funded) FILTER (WHERE origin <> dest), 0),
               COALESCE(SUM(funded) FILTER (WHERE origin = dest), 0)
        FROM funded
    """).fetchone()
    # Value the room guard withheld in this call (0 when the guard is off), returned as a fourth figure.
    withheld = con.execute('SELECT COALESCE(SUM(wanted * (1 - k)), 0) FROM add_k').fetchone()[0]
    for table in ('scale', 'funded', 'delta', 'add_k'):
        con.execute(f'DROP TABLE IF EXISTS {table}')
    return (*stats, withheld)


# Comtrade re-export step in chunks of HS2 chapters, so the claim table never holds
# more than about CLAIM_CHUNK_ROWS rows at once (memory and disk limit).
# Claim rows per chunk in apply_rx_chunked. A Comtrade RX region's claim is destination x HS6 x origin; whole, the
# first region's claim and the UPDATE of flows from it spilled past the container disk (S16 dry run 2, 26 Oct).
CLAIM_CHUNK_ROWS = 2_000_000


def apply_rx_chunked(con, hub, identified_sql, budget=CLAIM_CHUNK_ROWS, debit_imports=True):
    """apply_hub_slim with baci_reexports.claim_import_share, settled in HS2 chunks of at most `budget` claim rows.

    The same result: identified is built once over all HS6 (the sector cap in identified_rx needs every HS6), and every
    later table and the flows update are per HS6. A chunk changes only its own HS6 cells, so the hub's imports read once
    at the start are the imports each later chunk would have read. A single HS2 above the budget is its own chunk.
    """
    for table in ('identified_all', 'hub_m', 'hub_t', 'identified', 'claim'):
        con.execute(f'DROP TABLE IF EXISTS {table}')
    con.execute(f'CREATE TABLE identified_all AS {identified_sql}')
    # hub_m: the hub's imports by origin x HS6; hub_t: its total import per HS6.
    con.execute(f"""
        CREATE TABLE hub_m AS
        SELECT exporter AS origin, hs6, value FROM flows
        WHERE importer = '{hub}' AND exporter <> '{hub}' AND value > 0
    """)
    con.execute('CREATE TABLE hub_t AS SELECT hs6, SUM(value) AS total_import FROM hub_m GROUP BY hs6')
    # Expected claim rows per HS2 = sum over HS6 of (destinations identified x origins).
    sizes = con.execute("""
        SELECT substr(i.hs6, 1, 2) AS hs2, SUM(i.k * m.n) AS rows
        FROM (SELECT hs6, COUNT(*) AS k FROM identified_all GROUP BY hs6) i
        JOIN (SELECT hs6, COUNT(*) AS n FROM hub_m GROUP BY hs6) m USING (hs6)
        GROUP BY 1 ORDER BY 1
    """).fetchall()
    # Group HS2 chapters into chunks within the row budget.
    chunks, cur, n = [], [], 0
    for hs2, rows in sizes:
        if cur and n + rows > budget:
            chunks.append(cur)
            cur, n = [], 0
        cur.append(hs2)
        n += rows
    if cur:
        chunks.append(cur)
    tot = [0.0, 0.0, 0.0]
    for chunk in chunks:
        keys = ', '.join(f"'{h}'" for h in chunk)
        con.execute(f'CREATE TABLE identified AS SELECT * FROM identified_all WHERE substr(hs6, 1, 2) IN ({keys})')
        # Claim of each origin = identified x its share of the hub's imports of the HS6.
        con.execute("""
            CREATE TABLE claim AS
            SELECT i.dest, i.hs6, m.origin, i.identified * m.value / t.total_import AS claim
            FROM identified i
            JOIN hub_m m ON m.hs6 = i.hs6
            JOIN hub_t t ON t.hs6 = i.hs6
        """)
        st = settle_claim(con, hub, imports='hub_m', debit_imports=debit_imports)
        tot = [a + b for a, b in zip(tot, st)]
        for table in ('identified', 'claim'):
            con.execute(f'DROP TABLE {table}')
    for table in ('identified_all', 'hub_m', 'hub_t'):
        con.execute(f'DROP TABLE {table}')
    return {'funded': tot[0], 'added': tot[1], 'intra': tot[2], 'chunks': len(chunks),
            'claim_rows': sum(r for _h, r in sizes)}


# Run the whole trade cleaner in memory (DuckDB, thousand USD) and return sector
# aggregates and the statistics each check needs. Steps, in order:
# load re-export shares and retained-import ratios; load BACI; reliability pick (option);
# fill absent pairs (option); drop the currency line (option), flag-registry ships and
# known defect rows; record raw coverage; load the options' extra inputs (Comtrade
# re-export shares, import floors, partner caps, own exports, metal rows); then the hub
# steps and the later rules (in the body below).
def run_prep(S, hs_rows, composite_regions, retained_cfg, flag_isos, fill_csv=None, drop_cash=False, rx_dir=None, rx_extra=(),
             prior_x=None, transit_caps=None, bel_csv=None, gold_rows=None, rx_high=None, bel_nbb=False, surplus_regions=(),
             hkg_dx=False, floor=None, metal=None, fill_reporters=None, defects=(), xcap=None, rel_dir=None, rel_bop=None, proc=None, hk_chn=False, hub_pool=False,
             room_guard=False, own_ceil=None, hub_routed=False):
    """Run the prep cleaner in memory and return sector aggregates. Thousand USD inside DuckDB.

    Beta v5: rx_high (T1 reexport_high_share), surplus_regions (T1 reexport_import_surplus), hkg_dx (T1
    hkg_domestic_export_cap), floor = (rows, floor_dir, partner exports file or None) (B importer_floor, importer_floor_partner_cap), metal = (rows, customs_dir, {price key: USD per kg})
    (G gold_reexport = METAL_RX, in place of gold_rows), bel_nbb (T2). Off (None, (), False) is beta v4."""
    prep_checks = []
    iso_to_region, regions = BR.load_region_map()
    if len(regions) != 167:
        raise SystemExit(f'expected 167 regions, got {len(regions)}')
    overrides = BR.load_overrides()
    iso2, names, _ambiguous = BR.load_iso2_to_iso3()
    con = duckdb.connect()
    con.execute("SET preserve_insertion_order = false")
    # DuckDB settings: one thread for repeatable floating-point sums, a memory cap and a spill folder.
    # One thread so the SUM of 11 million BACI rows is the same on the second run.
    con.execute("SET threads = 1")
    con.execute("SET memory_limit = '3GB'")
    duck_dir = os.path.join(os.environ['TRADE_PREP_CACHE'], 'duck')
    os.makedirs(duck_dir, exist_ok=True)
    os.makedirs(BR.OUT, exist_ok=True)
    con.execute(f"SET temp_directory = '{duck_dir}'")
    con.execute("SET max_temp_directory_size = '80GB'")
    S.log('prep: loading HK, SG and NL shares')
    BR.load_hk_shares(con, iso2, iso_to_region, prep_checks)
    BR.load_sg_shares(con, names, overrides, iso_to_region, prep_checks)
    BR.load_nl_shares(con, iso2, overrides, iso_to_region, prep_checks)
    # Retained-import ratios of the three hubs (see prep_trade/retained_imports.py).
    hk_overall, hk_a, hk_published = RI.load_hk_ratios(con, BR.RAW, retained_cfg, iso2, iso_to_region, prep_checks)
    sg_overall = RI.load_sg_ratios(con, BR.RAW, BR.HS_SITC, prep_checks, retained_cfg['SGP']['margin_factor'])
    nl_overall, nl_totals = RI.load_nl_ratios(con, BR.RAW, prep_checks)
    ri_overall = {'HKG': hk_overall, 'SGP': sg_overall, 'NLD': nl_overall}
    # Published all-goods retained/imports ratios: Table 3.1 for HKG; SingStat totals for SGP
    # (the SGP fit ratio is the published one, margin factor 1); CBS national-concept totals for NLD.
    ri_published = {'HKG': hk_published, 'SGP': sg_overall, 'NLD': nl_overall}
    # Table 'overall' (hub, all-goods ratio) is the last fallback in retained_imports.ratio_sql.
    con.execute('CREATE TABLE overall(hub VARCHAR, ratio DOUBLE)')
    con.executemany('INSERT INTO overall VALUES (?, ?)', sorted(ri_overall.items()))
    # HS6 -> model sector, with the S01 'agrees' flag (yes when the concordances agree).
    con.execute('CREATE TABLE hs(hs6 VARCHAR, sector VARCHAR, agrees VARCHAR)')
    con.executemany('INSERT INTO hs VALUES (?, ?, ?)', hs_rows)
    S.log('prep: loading BACI')
    BR.load_baci(con, iso_to_region)
    # stress test B8 option B (choice mirror_reliability_pick): each pair both report at the more reliable report
    rel = reliability_pick(con, rel_dir, bop_m=rel_bop) if rel_dir else None
    # BACI country codes -> ISO3 (table cc is gone by the China twin step, which needs it for China's own records by origin)
    cc_codes = dict(con.execute('SELECT code, iso3 FROM cc').fetchall()) if (hk_chn or hub_pool or hub_routed) and rel_dir else {}
    # beta v4 P13 and P22: fill the country pairs absent in 2022 from BACI 2021; drop the currency line (before the ships
    # drop, which rebuilds flows and intra from mapped)
    fill = fill_absent_pairs(con, fill_csv, reporters=fill_reporters) if fill_csv else dict(rows=0, value_kusd=0.0, value_year_kusd=0.0, pairs=[], by_hs2=[],
                                                                    by_iso=[], by_metal={})
    cash = drop_currency_lines(con) if drop_cash else dict(rows=0, value_kusd=0.0, top=[], left=0)
    ships = drop_flag_ships(con, flag_isos)
    S.log(f'flag-registry ships (HS 8901-8906) dropped: {ships["value"]:.3f} kUSD in {ships["rows"]} rows')
    defects_out = drop_defect_rows(con, defects)
    if defects_out['rows']:
        S.log(f'BACI defect rows dropped: {defects_out["value"]:.3f} kUSD in {defects_out["rows"]} rows')
    # Coverage and the raw geography, saved before the big tables are dropped.
    # Before the big tables are dropped: unmapped value, negative raw values, value on HS6
    # codes with no sector, the region of code S19 (BACI 490, which S01 maps to TWN), value
    # touching S19 and value on HS6 lines whose concordances disagree.
    unmapped_value, unmapped_rows = con.execute(
        'SELECT COALESCE(SUM(value), 0), COUNT(*) FROM unmapped').fetchone()
    neg_raw = con.execute('SELECT COALESCE(SUM(value < 0), 0) FROM raw').fetchone()[0]
    hs_gap, hs_n = con.execute("""
        SELECT COALESCE(SUM(m.value), 0), COUNT(DISTINCT m.hs6)
        FROM mapped m ANTI JOIN hs h ON m.hs6 = h.hs6
    """).fetchone()
    s19_region = con.execute("SELECT COALESCE(MAX(region), '') FROM reg WHERE iso3 = 'S19'").fetchone()[0]
    f6_value = con.execute("""
        SELECT COALESCE(SUM(value), 0) FROM mapped WHERE exp_iso = 'S19' OR imp_iso = 'S19'
    """).fetchone()[0]
    disagree = con.execute("""
        SELECT COALESCE(SUM(m.value), 0) FROM mapped m JOIN hs h USING (hs6) WHERE h.agrees <> 'yes'
    """).fetchone()[0]
    # Raw (uncleaned) bilateral trade by sector in USD million, kept for the reports.
    con.execute("""
        CREATE TABLE raw_bi AS
        SELECT exp_region AS e, imp_region AS i, h.sector AS sector, SUM(m.value) / 1000.0 AS musd
        FROM mapped m JOIN hs h ON m.hs6 = h.hs6
        WHERE exp_region IS NOT NULL AND imp_region IS NOT NULL AND exp_region <> imp_region
        GROUP BY 1, 2, 3
    """)
    # XWE composite split for the report: Iceland on its own and the rest of XWE ('XWEr').
    con.execute("""
        CREATE TABLE raw_xwe_to AS
        SELECT exp_region AS e,
               CASE WHEN imp_iso = 'ISL' THEN 'ISL' ELSE 'XWEr' END AS i,
               h.sector AS sector, SUM(m.value) / 1000.0 AS musd
        FROM mapped m JOIN hs h ON m.hs6 = h.hs6
        WHERE imp_region = 'XWE' AND exp_region IS NOT NULL AND exp_region <> 'XWE'
        GROUP BY 1, 2, 3
    """)
    con.execute("""
        CREATE TABLE raw_xwe_from AS
        SELECT CASE WHEN exp_iso = 'ISL' THEN 'ISL' ELSE 'XWEr' END AS e,
               CASE WHEN imp_iso = 'ISL' THEN 'ISL' WHEN imp_region = 'XWE' THEN 'XWEr' ELSE imp_region END AS i,
               h.sector AS sector, SUM(m.value) / 1000.0 AS musd
        FROM mapped m JOIN hs h ON m.hs6 = h.hs6
        WHERE exp_region = 'XWE' AND imp_region IS NOT NULL
        GROUP BY 1, 2, 3
    """)
    raw_bi = con.execute('SELECT e, i, sector, musd FROM raw_bi').fetchdf()
    raw_to = con.execute('SELECT e, i, sector, musd FROM raw_xwe_to').fetchdf()
    raw_from = con.execute('SELECT e, i, sector, musd FROM raw_xwe_from').fetchdf()
    # Hub exports before any cleaning, for the report.
    pre_hub = {}
    for code in ('HKG', 'NLD', 'SGP', 'BEL', 'ARE', 'PAN'):
        pre_hub[code] = con.execute(
            'SELECT COALESCE(SUM(value), 0) FROM flows WHERE exporter = ?', [code]).fetchone()[0]
    raw_bilateral = con.execute('SELECT COALESCE(SUM(value), 0) FROM flows').fetchone()[0]
    raw_intra = con.execute('SELECT COALESCE(SUM(value), 0) FROM intra').fetchone()[0]
    # BACI numeric codes that map to the USA and to Canada (used by the Census and Comtrade readers).
    baci_usa_codes = con.execute("""
        SELECT ce.code, ce.iso3 FROM cc ce
        JOIN reg re ON re.iso3 = ce.iso3
        WHERE re.region = 'USA'
        ORDER BY ce.code
    """).fetchall()
    baci_can_codes = con.execute("""
        SELECT ce.code, ce.iso3 FROM cc ce
        JOIN reg re ON re.iso3 = ce.iso3
        WHERE re.region = 'CAN'
        ORDER BY ce.code
    """).fetchall()
    # beta v4 P26 tier 1: Comtrade RX / X shares by HS2, read while BACI's country codes are loaded
    rx_regions, rx_left = [], []
    if rx_dir:
        # Single-country regions only: a region that is its own ISO3 and is not a composite.
        single = {iso: reg for iso, reg in iso_to_region.items() if iso == reg and reg not in composite_regions}
        rx_regions, rx_left = load_rx_shares(con, rx_dir, single, rx_extra, bel_csv, high=rx_high, bel_nbb=bel_nbb)
        rx_regions += carry_rx_shares(con, rx_regions, high=rx_high)
    if rx_dir or surplus_regions:
        con.execute('CREATE TABLE prior_x(region VARCHAR, sector VARCHAR, x DOUBLE)')
        # prior_x: a prior of exports by region x sector (USD million in the input, thousand USD here).
        con.executemany('INSERT INTO prior_x VALUES (?, ?, ?)', [(r, s, v * 1000.0) for (r, s), v in (prior_x or {}).items()])
    # beta v5 B and G: the importer's own Comtrade imports and the exporters' own Comtrade metal exports, read while
    # BACI's country codes are loaded
    floor_stats = load_floor_imports(con, floor[1], floor[0]) if floor else {}
    partner_caps, partner_left = load_partner_caps(con, floor[2], composite_regions) if floor and floor[2] else (None, [])
    xcap_own = {}
    if xcap:      # stress test B8: own Comtrade totals of the listed exporters, thousand USD
        own_all, _left = load_partner_caps(con, xcap[1], composite_regions)
        miss = [r for r in xcap[0] if r not in own_all]
        if miss:
            raise SystemExit(f'exporter_own_customs_cap: no own Comtrade {YEAR} total for {miss}')
        codes = dict(con.execute('SELECT code, iso3 FROM cc').fetchall())
        own_ex = defaultdict(float)
        for path in xcap[2]:
            for iso, v in metal_own_customs(path, codes).items():
                own_ex[iso] += v
        xcap_own = {r: (own_all[r], own_ex[r]) for r in xcap[0]}
    metal_rows = []
    if metal:
        codes = dict(con.execute('SELECT code, iso3 FROM cc').fetchall())
        own_by = {}
        # Metal rows: own customs exports from Comtrade, or the exporter's official value, or none.
        for reg, prefix, kg, price, own_key, origin in metal[0]:
            if own_key == 'comtrade' and prefix not in own_by:
                own_by[prefix] = metal_own_customs(os.path.join(metal[1], f'comtrade_X_{prefix}_{YEAR}.json'), codes)
            if own_key in METAL_OFFICIAL_KEYS:
                # 8 Dec 2026 (deep QA bug 5): the exporter's own official figure (central bank BoP), thousand USD
                own = metal[3][(reg, prefix)] * 1000.0
            else:
                own = own_by[prefix].get(reg, 0.0) if own_key == 'comtrade' else 0.0
            metal_rows.append((reg, prefix, kg, metal[2].get(price, 0.0), own, origin, own_key))
    # Drop the large raw tables to save memory.
    for table in ('raw', 'mapped', 'unmapped', 'cc', 'raw_bi', 'raw_xwe_to', 'raw_xwe_from'):
        con.execute(f'DROP TABLE IF EXISTS {table}')
    gc.collect()
    # The three hub re-export steps, in the order HKG, NLD, SGP (see prep_trade/baci_reexports.py).
    # Snapshots before and after each step let the retained-import step rebuild the gross
    # hub imports later. SGP uses the fitted destination x category re-export factors.
    con.execute('CREATE TABLE intra_add(hub VARCHAR, region VARCHAR, hs6 VARCHAR, value DOUBLE)')
    # choice hub_reexport_room_guard: the importer's own record (FOB, thousand USD) of each pair the mirror pick set to
    # the importer's report, by region pair (single-country regions only: a composite region's pairs mix picked and
    # unpicked members). An importer the pick's hub guard scaled down (rel['hub_cut'], factor k) keeps that cut: its
    # record is taken x k, so the room never lifts it back. settle_claim reads this table; room_guard_log collects
    # what each re-export step withheld (hub, origin, destination, wanted, record, flow before, added).
    room_out = None
    if room_guard and rel:
        lo, hi = REL.BOUNDS
        cut_k = {iso: k for iso, _b, _a, _t, k in rel.get('hub_cut', [])}
        con.execute('CREATE TABLE room_cut(iso3 VARCHAR, k DOUBLE)')
        con.executemany('INSERT INTO room_cut VALUES (?, ?)', sorted(cut_k.items()))
        comp = "('" + "', '".join(sorted(composite_regions)) + "')" if composite_regions else "('')"
        con.execute(f"""
            CREATE TABLE room_guard_rec AS
            SELECT ge.region AS exporter, gi.region AS importer, SUM(r.fob * COALESCE(c.k, 1.0)) AS rec
            FROM rel_fac r
            JOIN reg ge ON ge.iso3 = r.exp_iso
            JOIN reg gi ON gi.iso3 = r.imp_iso
            LEFT JOIN room_cut c ON c.iso3 = r.imp_iso
            WHERE r.side = 'importer' AND r.f BETWEEN {lo!r} AND {hi!r}
              AND ge.region NOT IN {comp} AND gi.region NOT IN {comp} AND ge.region <> gi.region
            GROUP BY 1, 2
        """)
        con.execute('CREATE TABLE room_guard_log(hub VARCHAR, origin VARCHAR, dest VARCHAR, wanted DOUBLE, rec DOUBLE, cur DOUBLE, added DOUBLE)')
    flows_before = {}
    hub_stats = {}
    if hub_routed:
        # choice hub_routed_exporter_record: pair totals before the hub steps, after HKG and after all three
        con.execute('CREATE OR REPLACE TABLE hr_pre AS SELECT exporter, importer, SUM(value) AS v FROM flows GROUP BY 1, 2')
    for hub, ident, claim in (
        ('HKG', BR.identified_hk(), BR.claim_hk()),
        ('NLD', BR.identified_nl(), BR.claim_import_share('NLD')),
        ('SGP', RI.identified_sg_fitted(), BR.claim_import_share('SGP')),
    ):
        flows_before[hub] = con.execute('SELECT COALESCE(SUM(value), 0) FROM flows').fetchone()[0]
        S.log(f'prep: removing {hub} re-exports')
        if hub in RI.HUBS:
            RI.snapshot(con, hub, 'pre')
        if hub == 'SGP':
            RI.fit_sg_identified(con, prep_checks)
        if hub == 'HKG' and hk_chn:
            # choice hkg_rx_china_by_origin: each origin's flows into CHN before the HKG step (to measure what it moves there)
            con.execute("CREATE OR REPLACE TABLE hk_chn_pre AS SELECT exporter, SUM(value) AS v FROM flows WHERE importer = 'CHN' GROUP BY 1")
        stats = apply_hub_slim(con, hub, ident, claim)
        if hub == 'HKG' and hk_chn:
            con.execute("CREATE OR REPLACE TABLE hk_chn_post AS SELECT exporter, SUM(value) AS v FROM flows WHERE importer = 'CHN' GROUP BY 1")
        if hub_routed and hub in ('HKG', 'SGP'):
            # after HKG (HK moves) and after SGP, the last hub (NLD and SGP moves = this less the HKG snapshot)
            con.execute(f'CREATE OR REPLACE TABLE hr_after_{hub.lower()} AS SELECT exporter, importer, SUM(value) AS v FROM flows GROUP BY 1, 2')
        if hub in RI.HUBS:
            RI.snapshot(con, hub, 'post')
        stats['flows_after'] = con.execute('SELECT COALESCE(SUM(value), 0) FROM flows').fetchone()[0]
        stats['flows_before'] = flows_before[hub]
        stats['exports_after'] = con.execute(
            'SELECT COALESCE(SUM(value), 0) FROM flows WHERE exporter = ?', [hub]).fetchone()[0]
        hub_stats[hub] = stats
        S.log(f'{hub} funded {stats["funded"]:.3f} kUSD; bilateral sum {stats["flows_before"]:.3f} -> {stats["flows_after"]:.3f}')
    # beta v5 T1 (choice hkg_domestic_export_cap): HKG exports above C&SD domestic exports by destination x HS2 go to the
    # origin; HKG imports are left to the retained-import step (no debit)
    hkg_dx_stats = {}
    # Option hkg_domestic_export_cap: HKG exports above C&SD domestic exports go back to the origin.
    if hkg_dx:
        x0 = con.execute("SELECT COALESCE(SUM(value), 0) FROM flows WHERE exporter = 'HKG'").fetchone()[0]
        w0 = con.execute('SELECT COALESCE(SUM(value), 0) FROM flows').fetchone()[0]
        hkg_dx_stats = apply_hub_slim(con, 'HKG', identified_hk_dx(retained_cfg['HKG']['usd_hkd']), BR.claim_hk(), debit_imports=False)
        hkg_dx_stats['exports_before'] = x0
        hkg_dx_stats['exports_after'] = con.execute("SELECT COALESCE(SUM(value), 0) FROM flows WHERE exporter = 'HKG'").fetchone()[0]
        hkg_dx_stats['world_before'] = w0
        hkg_dx_stats['world_after'] = con.execute('SELECT COALESCE(SUM(value), 0) FROM flows').fetchone()[0]
        hkg_dx_stats['by_hs2'] = con.execute("""
            SELECT substr(hs6, 1, 2), SUM(value) FROM flows WHERE exporter = 'HKG' AND value > 0 GROUP BY 1 ORDER BY 2 DESC LIMIT 10
        """).fetchall()
        S.log(f'T1 HKG domestic-export cap: funded {hkg_dx_stats["funded"]:.3f} kUSD; HKG exports {x0:.3f} -> {hkg_dx_stats["exports_after"]:.3f}')
    # beta v4 P26 tier 1 (choice reexport_comtrade_rx; Aguiar et al. 2025 p.12, GTAP 7 ch.9A p.9A-2): every other Comtrade RX
    # reporter's re-exports leave its exports and its imports and go to the origin -> destination flow, as for NLD and SGP
    rx_stats = {}
    # Option reexport_comtrade_rx: one chunked re-export step per Comtrade re-export reporter.
    for reg in rx_regions:
        x0 = con.execute('SELECT COALESCE(SUM(value), 0) FROM flows WHERE exporter = ?', [reg]).fetchone()[0]
        st = apply_rx_chunked(con, reg, identified_rx(reg, rx_high))
        st['exports_before'] = x0
        st['exports_after'] = con.execute('SELECT COALESCE(SUM(value), 0) FROM flows WHERE exporter = ?', [reg]).fetchone()[0]
        rx_stats[reg] = st
        S.log(f'P26 tier 1 {reg}: funded {st["funded"]:.3f} kUSD; {st["claim_rows"]} claim rows in {st["chunks"]} chunks')
    if rx_regions:
        S.log(f'P26 tier 1: {len(rx_regions)} Comtrade RX regions, removed {sum(s["funded"] for s in rx_stats.values()) / 1e6:.3f} bn')
    # beta v5 T1 (choice reexport_import_surplus): the listed non-reporters' re-export sectors by the import-surplus test
    surplus_stats = {}
    # Option reexport_import_surplus: the same step for the listed non-reporters.
    for reg in surplus_regions:
        x0 = con.execute('SELECT COALESCE(SUM(value), 0) FROM flows WHERE exporter = ?', [reg]).fetchone()[0]
        st = apply_rx_chunked(con, reg, identified_surplus(reg))
        st['exports_before'] = x0
        st['exports_after'] = con.execute('SELECT COALESCE(SUM(value), 0) FROM flows WHERE exporter = ?', [reg]).fetchone()[0]
        surplus_stats[reg] = st
        S.log(f'T1 import surplus {reg}: funded {st["funded"]:.3f} kUSD')
    # choice hub_reexport_room_guard: what the re-export steps withheld, by hub x origin x destination (thousand USD);
    # the guard tables are dropped so no later step reads them
    if room_guard and rel:
        rows_ = con.execute('''SELECT hub, origin, dest, SUM(wanted), MAX(rec), MIN(cur), SUM(added) FROM room_guard_log
                               GROUP BY 1, 2, 3 ORDER BY SUM(wanted) - SUM(added) DESC''').fetchall()
        room_out = dict(rows=[dict(hub=h, origin=o, dest=d, wanted=w, rec=r, cur=c, added=a, withheld=w - a)
                              for h, o, d, w, r, c, a in rows_],
                        n_pairs=con.execute('SELECT COUNT(*) FROM room_guard_rec').fetchone()[0])
        for table in ('room_guard_rec', 'room_guard_log', 'room_cut'):
            con.execute(f'DROP TABLE IF EXISTS {table}')
    # beta v4 P18 (choice transit_import_cap): the transit regions' imports capped at their national merchandise imports
    transit = transit_cap(con, transit_caps) if transit_caps else []
    # stress test B8 (choice exporter_own_customs_cap): listed exporters scaled to their own customs total x 1.1
    xcap_out = exporter_cap(con, xcap_own) if xcap_own else []
    # beta v5 B (choice importer_floor): the listed importers' imports raised to their own customs totals
    floor_out = importer_floor(con, [r[0] for r in floor[0]], {r[0]: r[3] for r in floor[0]}, partner_caps) if floor else []
    for rec in floor_out:
        rec.update(floor_stats.get(rec['region'], {}))
        S.log(f'B importer floor {rec["region"]}: {rec["before"]:.3f} -> target {rec["target"]:.3f} kUSD; added {rec["added"]:.3f}'
              + (f'; held back by partner caps {rec["capped"]:.3f} (' + ', '.join(f'{p} {r:.0f} room' for p, _x, _c, _a, r in rec['capped_by']) + ')'
                 if rec['capped_by'] else ''))
    # beta v4 P39 (choice gold_reexport): unrecorded dore re-exported from the listed regions, rerouted from the origin;
    # beta v5 G (gold_reexport = METAL_RX): the generalised rule with the drop mode
    gold = gold_reexport(con, gold_rows[0], gold_rows[1]) if gold_rows else []
    metal_out = metal_reexport(con, metal_rows) if metal else []
    # 12 Dec 2026 (choice processing_roundtrip): listed goods-for-processing round trips removed, both legs (BPM6 10.62)
    proc_out = processing_roundtrip(con, proc) if proc else []
    for rec in proc_out:
        S.log(f'processing round trip {rec["region"]}-{rec["partner"]} HS {rec["prefix"]}: exports {rec["out"]:.0f} and imports '
              f'{rec["back"]:.0f} kUSD removed')
    # Retained imports for each hub (sets hub import cells to ratio x gross; see retained_imports.apply).
    # other_before / other_after must be equal: only the hub's import cells may change.
    # Hub imports become retained imports (retained_imports.py). Hub import cells only.
    retained = {}
    for hub in RI.HUBS:
        S.log(f'prep: {hub} imports to retained imports')
        before_other = con.execute(
            f"SELECT COALESCE(SUM(value), 0), COUNT(*) FROM flows WHERE importer <> '{hub}' OR exporter = '{hub}'").fetchone()
        retained[hub] = RI.apply(con, hub)
        if hub == 'HKG' and hk_chn:
            # choice hkg_rx_china_by_origin: what the retained-import step deleted from each origin -> HKG cell
            con.execute('CREATE OR REPLACE TABLE hk_deleted AS SELECT exporter, hs6, current - final AS del FROM target WHERE final < current')
        if hub_routed:
            # choice hub_routed_exporter_record: every hub's deletions, by origin and HS6
            if hub == RI.HUBS[0]:
                con.execute('CREATE OR REPLACE TABLE hr_deleted(hub VARCHAR, exporter VARCHAR, hs6 VARCHAR, del DOUBLE)')
            con.execute(f"INSERT INTO hr_deleted SELECT '{hub}', exporter, CAST(hs6 AS VARCHAR), current - final FROM target WHERE final < current")
        after_other = con.execute(
            f"SELECT COALESCE(SUM(value), 0), COUNT(*) FROM flows WHERE importer <> '{hub}' OR exporter = '{hub}'").fetchone()
        retained[hub]['other_before'] = before_other
        retained[hub]['other_after'] = after_other
        retained[hub]['overall'] = ri_overall[hub]
        retained[hub]['published'] = ri_published[hub]
        # data-2024 step 8 (agent step 6 QA, verified): HK trade statistics exclude gold (Annual Digest 2025, Section 3,
        # para. 3.2), so the R10 comparison leaves HS 7108 out of both sides. Report only.
        retained[hub]['gold'] = con.execute(
            # Gold (HS 7108) part of the retained-import comparison, reported apart.
            "SELECT COALESCE(SUM(gross), 0), COALESCE(SUM(final), 0) FROM target WHERE CAST(hs6 AS VARCHAR) LIKE '7108%'").fetchone()
        if hub == 'SGP':
            retained[hub]['oil_ratio'] = con.execute("SELECT ratio FROM sg_ret WHERE cat = 'oil'").fetchone()[0]
        retained[hub]['chn'] = con.execute(
            "SELECT COALESCE(SUM(gross), 0), COALESCE(SUM(current), 0), COALESCE(SUM(final), 0) FROM target WHERE exporter = 'CHN'"
        ).fetchone()
        retained[hub]['by_origin_sector'] = con.execute("""
            SELECT t.exporter, h.sector, SUM(t.gross) / 1000.0, SUM(t.current) / 1000.0, SUM(t.final) / 1000.0,
                   SUM(t.current - t.final) FILTER (WHERE t.basis NOT IN ('origin_hs2', 'category')) / 1000.0
            FROM target t JOIN hs h ON h.hs6 = t.hs6
            GROUP BY 1, 2 ORDER BY 1, 2
        """).fetchall()
        S.log(f'{hub} retained: gross {retained[hub]["gross"]:.3f} kUSD; before {retained[hub]["before"]:.3f}; '
              f'after {retained[hub]["after"]:.3f}; removed {retained[hub]["removed"]:.3f} in {retained[hub]["cells"]} cells')
    hk_chn_out = None
    if hk_chn:
        _ft = {r['region']: r['target'] for r in floor_out}.get('CHN')
        # the floor's excluded prefixes for CHN, so the cap measures CHN's imports on the floor's own basis
        _fx = {r[0]: r[3] for r in floor[0]}.get('CHN', ()) if floor else ()
        # China's own customs imports by origin (UN Comtrade pairs, reporter 156, CIF USD), as FOB thousand USD by region
        # at China's own CIF/FOB factor (15 Dec 2026): no origin's flow into CHN may end above China's own record of it
        # (12 Dec 2026 twin fix; GTAP 7 ch.9A p.9A-10: China's imports stay close to China's reported trade)
        _rec = None
        if rel_dir and rel:
            _codes = cc_codes
            # 15 Dec 2026 (review should-fix 3): China's own CIF/FOB (importer_floors.csv, the factor floor_m uses: 1.0633 in
            # 2024, 1.0683 in 2022), so this per-origin cap and the HS2 room in spread_by_record sit on one basis; the
            # reliability pick's world average (rel['cif']) only when China has no floor row
            _cn_cif = {r[0]: float(r[2]) for r in floor[0]}.get('CHN', rel['cif']) if floor else rel['cif']
            _rec = defaultdict(float)
            for (fl, rep, par), usd in REL.load_pairs(rel_dir).items():
                if fl == 'M' and rep == 156 and par in _codes:
                    _reg = iso_to_region.get(_codes[par], '')
                    if _reg and _reg not in ('CHN', 'HKG'):
                        _rec[_reg] += usd / 1000.0 / _cn_cif
            if not _rec.get('TWN'):
                raise SystemExit('China twin B: China own records by origin did not map (no TWN row)')
            S.log('China twin B: China own records by origin, bn FOB: ' + ', '.join(
                f'{o} {_rec[o] / 1e6:.1f}' for o in ('TWN', 'KOR', 'JPN', 'MYS', 'VNM', 'THA', 'USA') if o in _rec))
        hk_chn_out = hkg_rx_china(con, BR.RAW, retained_cfg['HKG']['usd_hkd'], iso2, iso_to_region, _ft, _fx, _rec)
        S.log(f'China twin B: HKG re-exports to CHN by origin added {hk_chn_out["added"]:.3f} kUSD (wanted {hk_chn_out["wanted"]:.3f}, '
              f'capped by retained deletions {hk_chn_out["capped_ri"]:.3f}, CHN customs scale {hk_chn_out["scale"]:.4f})')
    hub_routed_out = None
    if hub_routed and rel:                   # needs the reliability pick's rel_fac table
        hub_routed_out = hub_routed_exporter_record(con, BR.RAW, retained_cfg['HKG']['usd_hkd'], iso2, iso_to_region,
                                                    (hk_chn_out or {}).get('rows', []), rel['cif'] if rel else 1.0, rel_dir=rel_dir,
                                                    cc_codes=cc_codes)
        S.log(f'hub-routed goods on exporter-record pairs: HK {hub_routed_out["added_hk"]:.3f} kUSD (wanted '
              f'{hub_routed_out["wanted_hk"]:.3f}), NL+SG {hub_routed_out["added_ns"]:.3f} kUSD (gap {hub_routed_out["gap_ns"]:.3f}); '
              'importer-total guard cut (kUSD): ' + (', '.join(f'{d} {v:.0f}' for d, v in sorted(hub_routed_out['importer_total_cut'].items())) or 'none'))
    if SPREAD_LOG:                           # independent review 15 Dec (should-fix 8): the two kinds of drop, apart
        S.log('spread_by_record calls (Part B, then hub routing by hub): ' + '; '.join(
            f'booked {r["booked"]:.0f}, no room {r["no_room"]:.0f}, no weight {r["no_weight"]:.0f} kUSD' for r in SPREAD_LOG))
        SPREAD_LOG.clear()
    S.log('prep: HKG re-export margin to HKG trd exports')
    # HKG re-export margin: taken off origin -> destination goods flows; later booked as HKG trd exports.
    hkm = RI.hk_margin(con, BR.RAW, hk_a, retained_cfg['HKG']['usd_hkd'], iso2, iso_to_region, prep_checks)
    hkm['by_dest'] = con.execute('SELECT dest, value / 1000.0 FROM hk_margin ORDER BY dest').fetchall()
    hkm['by_pair'] = con.execute(
        'SELECT exporter, importer, applied / 1000.0 FROM hkm WHERE applied > 0 ORDER BY applied DESC LIMIT 10').fetchall()
    # choice hub_pool_consistency (12 Dec 2026): exporters' own export records by partner (UN Comtrade pairs, the files the
    # reliability pick reads), mapped to regions; then the hub-pool rule on every exporter
    hub_pool_out = None
    if hub_pool and rel_dir:
        own_x = defaultdict(lambda: defaultdict(float))
        # hub_m[e][h]: hub h's own record of its imports from e (CIF -> FOB at the reliability pick's factor), so a hub
        # shipment counts in the pool only when the hub confirms it (12 Dec 2026, Niger fix: NER's own records put 0.30 bn
        # on Singapore that Singapore records as 0.04 bn, and leave out its uranium to France and China)
        hub_m = defaultdict(lambda: defaultdict(float))
        _cif = rel['cif'] if rel else 1.0
        for (fl, rep_, par), usd in REL.load_pairs(rel_dir).items():
            if rep_ not in cc_codes or par not in cc_codes:
                continue
            a_, b_ = iso_to_region.get(cc_codes[rep_], ''), iso_to_region.get(cc_codes[par], '')
            if not (a_ and b_) or a_ == b_:
                continue
            if fl == 'X':
                own_x[a_][b_] += usd / 1000.0          # exporter a_'s own record of exports to b_, USD -> thousand USD
            elif fl == 'M' and a_ in HUB_POOL_HUBS:
                hub_m[b_][a_] += usd / 1000.0 / _cif   # hub a_'s record of imports from b_, CIF -> FOB thousand USD
        hub_pool_out = hub_pool_consistency(con, own_x, hub_m)
        S.log('hub_pool_consistency: ' + '; '.join(f'{r["exporter"]} cut {r["cut"] / 1e6:.2f} bn (pool {r["pool"] / 1e6:.2f}, '
                                                   f'claims {r["claims"] / 1e6:.2f})' for r in hub_pool_out['exporters']))
    # choice own_export_ceiling (14 Dec 2026): the listed exporters scaled to their own customs record by product group
    own_ceil_out = [own_export_ceiling(con, reg, own) for reg, own in sorted(own_ceil.items())] if own_ceil else None
    neg_n, neg_min = con.execute(
        'SELECT COUNT(*), COALESCE(MIN(value), 0) FROM flows WHERE value < -1e-6').fetchone()
    post_hub = {}
    for code in ('HKG', 'NLD', 'SGP', 'BEL', 'ARE', 'PAN'):
        post_hub[code] = con.execute(
            'SELECT COALESCE(SUM(value), 0) FROM flows WHERE exporter = ?', [code]).fetchone()[0]
    S.log('prep: aggregating cleaned flows to sectors')
    # Cleaned bilateral trade by exporter x importer x sector, USD million.
    # Values between -1e-6 and 0 thousand USD are rounding dust and are set to zero.
    clean_bi = con.execute("""
        SELECT f.exporter AS e, f.importer AS i, h.sector AS sector,
               SUM(CASE WHEN f.value < 0 AND f.value > -1e-6 THEN 0 ELSE f.value END) / 1000.0 AS musd
        FROM flows f JOIN hs h ON f.hs6 = h.hs6
        WHERE f.exporter <> f.importer
        GROUP BY 1, 2, 3
    """).fetchdf()
    # Intra-region trade (original plus what the hub steps moved there), by region and sector.
    clean_intra = con.execute("""
        SELECT t.region AS r, h.sector AS sector, SUM(t.value) / 1000.0 AS musd
        FROM (
            SELECT region, hs6, value FROM intra
            UNION ALL
            SELECT region, hs6, value FROM intra_add
        ) t JOIN hs h ON t.hs6 = h.hs6
        GROUP BY 1, 2
    """).fetchdf()
    clean_bilateral = con.execute('SELECT COALESCE(SUM(value), 0) FROM flows').fetchone()[0]
    clean_intra_sum = con.execute("""
        SELECT COALESCE((SELECT SUM(value) FROM intra), 0) + COALESCE((SELECT SUM(value) FROM intra_add), 0)
    """).fetchone()[0]
    # Check H5: the oil and gas sectors must hold exactly the oil HS lines (270900, 271410)
    # and the gas HS lines (271111, 271121, 270500). Returns the largest gap of each.
    h5_gap = con.execute("""
        WITH bi AS (
            SELECT f.exporter AS e, f.importer AS i, h.sector AS sector,
                   SUM(CASE WHEN f.value < 0 AND f.value > -1e-6 THEN 0 ELSE f.value END) / 1000.0 AS musd
            FROM flows f JOIN hs h ON f.hs6 = h.hs6
            WHERE f.exporter <> f.importer
            GROUP BY 1, 2, 3
        ),
        og AS (
            SELECT f.exporter AS e, f.importer AS i,
                   SUM(CASE WHEN f.hs6 IN ('270900', '271410')
                            THEN CASE WHEN f.value < 0 AND f.value > -1e-6 THEN 0 ELSE f.value END
                            ELSE 0 END) / 1000.0 AS oil,
                   SUM(CASE WHEN f.hs6 IN ('271111', '271121', '270500')
                            THEN CASE WHEN f.value < 0 AND f.value > -1e-6 THEN 0 ELSE f.value END
                            ELSE 0 END) / 1000.0 AS gas
            FROM flows f
            WHERE f.exporter <> f.importer
            GROUP BY 1, 2
        )
        SELECT COALESCE(MAX(ABS(COALESCE(bo.musd, 0) - COALESCE(og.oil, 0))), 0),
               COALESCE(MAX(ABS(COALESCE(bg.musd, 0) - COALESCE(og.gas, 0))), 0)
        FROM og
        LEFT JOIN bi bo ON bo.e = og.e AND bo.i = og.i AND bo.sector = 'oil'
        LEFT JOIN bi bg ON bg.e = og.e AND bg.i = og.i AND bg.sector = 'gas'
    """).fetchone()
    # Value on the oil or gas HS lines that sits in another sector (must be zero).
    wrong_parent = con.execute("""
        SELECT COALESCE(SUM(CASE WHEN f.value < 0 AND f.value > -1e-6 THEN 0 ELSE f.value END), 0)
        FROM flows f JOIN hs h ON f.hs6 = h.hs6
        WHERE (f.hs6 IN ('270900', '271410') AND h.sector <> 'oil')
           OR (f.hs6 IN ('271111', '271121', '270500') AND h.sector <> 'gas')
    """).fetchone()[0]
    usa_isos = [r[0] for r in con.execute(
        "SELECT DISTINCT iso3 FROM reg WHERE region = 'USA' ORDER BY 1").fetchall()]
    can_isos = [r[0] for r in con.execute(
        "SELECT DISTINCT iso3 FROM reg WHERE region = 'CAN' ORDER BY 1").fetchall()]
    # Goods totals used by the world-balance checks (ely is left to S11).
    # Independent of the Python cell dict. Goods only: bilateral plus composite diagonals, ely excluded.
    con.execute('CREATE TABLE composite_regions(region VARCHAR)')
    if composite_regions:
        con.executemany('INSERT INTO composite_regions VALUES (?)', [(r,) for r in sorted(composite_regions)])
    # SQL text of the rounding-dust clip used in the sums below.
    clip = 'CASE WHEN f.value < 0 AND f.value > -1e-6 THEN 0 ELSE f.value END'
    goods_bi_kusd = con.execute(f"""
        SELECT COALESCE(SUM({clip}), 0)
        FROM flows f JOIN hs h ON f.hs6 = h.hs6
        WHERE f.exporter <> f.importer AND h.sector <> 'ely'
    """).fetchone()[0]
    composite_intra_goods_kusd = con.execute("""
        SELECT COALESCE(SUM(CASE WHEN t.value < 0 AND t.value > -1e-6 THEN 0 ELSE t.value END), 0)
        FROM (
            SELECT region, hs6, value FROM intra
            UNION ALL
            SELECT region, hs6, value FROM intra_add
        ) t
        JOIN hs h ON t.hs6 = h.hs6
        JOIN composite_regions c ON t.region = c.region
        WHERE h.sector <> 'ely'
    """).fetchone()[0]
    # World exports and world imports by sector (bilateral only). Note: both queries
    # are the same, so sec_x and sec_m are equal by construction.
    sec_x = dict(con.execute(f"""
        SELECT h.sector, COALESCE(SUM({clip}), 0)
        FROM flows f JOIN hs h ON f.hs6 = h.hs6
        WHERE f.exporter <> f.importer AND h.sector <> 'ely'
        GROUP BY 1
    """).fetchall())
    sec_m = dict(con.execute(f"""
        SELECT h.sector, COALESCE(SUM({clip}), 0)
        FROM flows f JOIN hs h ON f.hs6 = h.hs6
        WHERE f.exporter <> f.importer AND h.sector <> 'ely'
        GROUP BY 1
    """).fetchall())
    # Composite diagonals (trade inside a composite region) by sector.
    sec_intra = dict(con.execute("""
        SELECT h.sector, COALESCE(SUM(CASE WHEN t.value < 0 AND t.value > -1e-6 THEN 0 ELSE t.value END), 0)
        FROM (
            SELECT region, hs6, value FROM intra
            UNION ALL
            SELECT region, hs6, value FROM intra_add
        ) t
        JOIN hs h ON t.hs6 = h.hs6
        JOIN composite_regions c ON t.region = c.region
        WHERE h.sector <> 'ely'
        GROUP BY 1
    """).fetchall())
    # USA -> CAN motor vehicles, used by a check further down.
    usa_can_mvh_kusd = con.execute(f"""
        SELECT COALESCE(SUM({clip}), 0)
        FROM flows f JOIN hs h ON f.hs6 = h.hs6
        WHERE f.exporter = 'USA' AND f.importer = 'CAN' AND h.sector = 'mvh'
    """).fetchone()[0]
    # Trade on the HS lines the concordance labels ely but that are not electricity (ELY_NOT_ELEC).
    ely_moved = {}
    for hs6 in sorted(ELY_NOT_ELEC):
        bi_k, intra_k, single_k = con.execute("""
            SELECT
              COALESCE((
                SELECT SUM(CASE WHEN f.value < 0 AND f.value > -1e-6 THEN 0 ELSE f.value END)
                FROM flows f WHERE f.hs6 = ? AND f.exporter <> f.importer
              ), 0),
              COALESCE((
                SELECT SUM(t.value) FROM (
                    SELECT region, value FROM intra WHERE hs6 = ?
                    UNION ALL
                    SELECT region, value FROM intra_add WHERE hs6 = ?
                ) t JOIN composite_regions c ON t.region = c.region
              ), 0),
              COALESCE((
                SELECT SUM(t.value) FROM (
                    SELECT region, value FROM intra WHERE hs6 = ?
                    UNION ALL
                    SELECT region, value FROM intra_add WHERE hs6 = ?
                ) t ANTI JOIN composite_regions c ON t.region = c.region
              ), 0)
        """, [hs6, hs6, hs6, hs6, hs6]).fetchone()
        ely_moved[hs6] = {'bilateral_kusd': bi_k, 'composite_kusd': intra_k, 'single_kusd': single_k}
    con.close()
    return dict(
        prep_checks=prep_checks, unmapped_value=unmapped_value, unmapped_rows=unmapped_rows,
        neg_raw=neg_raw, hs_gap=hs_gap, hs_n=hs_n, s19_region=s19_region, f6_value=f6_value,
        disagree=disagree, raw_bi=raw_bi, raw_to=raw_to, raw_from=raw_from, pre_hub=pre_hub,
        post_hub=post_hub, hub_stats=hub_stats, neg_n=neg_n, neg_min=neg_min,
        clean_bi=clean_bi, clean_intra=clean_intra, raw_bilateral=raw_bilateral, raw_intra=raw_intra,
        clean_bilateral=clean_bilateral, clean_intra_sum=clean_intra_sum,
        h5_oil_gap=h5_gap[0], h5_gas_gap=h5_gap[1], wrong_parent_kusd=wrong_parent,
        usa_isos=usa_isos, can_isos=can_isos,
        baci_usa_codes=baci_usa_codes, baci_can_codes=baci_can_codes,
        goods_bi_kusd=goods_bi_kusd, composite_intra_goods_kusd=composite_intra_goods_kusd,
        sec_x_kusd=sec_x, sec_m_kusd=sec_m, sec_intra_kusd=sec_intra,
        usa_can_mvh_kusd=usa_can_mvh_kusd, ely_moved=ely_moved, retained=retained,
        ships=ships, defects=defects_out, hk_margin=hkm, nl_totals=nl_totals, fill=fill, cash=cash,
        rx_stats=rx_stats, rx_left=rx_left, transit=transit, gold=gold,
        hkg_dx=hkg_dx_stats, surplus=surplus_stats, floor=floor_out, metal=metal_out, xcap=xcap_out, rel=rel, proc=proc_out, hk_chn=hk_chn_out, hub_pool=hub_pool_out,
        room_guard=room_out, own_ceil=own_ceil_out, hub_routed=hub_routed_out,
    )


# HS4 headings of ships and floating structures (dropped for flag-registry exporters).
SHIP_HS4 = ('8901', '8902', '8903', '8904', '8905', '8906')


def fill_absent_pairs(con, csv_fill, year=FILL_YEAR, reporters=None):
    """Beta v4 P13 (choice absent_pairs_fill; labelled departure: GTAP 12's merchandise-trade method is not public and GTAP 7
    ch.9A only selects between two reports). BACI is a mirror database, so a country pair where neither partner reported in
    the base year is missing on every HS line (RUS and BLR: 36.5 bn in 2021). For every country pair with no base-year row in
    mapped, the HS6 rows of the LATEST fill year in which the pair has rows (csv_fill: [(year, path)], latest first; at 2022
    only 2021) enter mapped at value x the world base-year/fill-year growth of the HS2 chapter (all BACI rows of both years),
    tonnes as in that year (S11 then prices energy from them and RASes the volumes). Called before flows and intra are rebuilt
    (drop_flag_ships). Returns dict(rows, value_kusd, value_year_kusd, pairs: [(exp_region, imp_region, kUSD, energy kUSD)])."""
    if isinstance(csv_fill, str):
        csv_fill = [(year, csv_fill)]
    # reporters (review A3): ISO3 of base-year Comtrade reporters; None = no guard (2022). A pair with a reporter on either
    # side is that reporter's own zero and is not filled.
    # Base-year Comtrade reporters: a pair with a reporter on either side is not filled.
    con.execute('CREATE TABLE fill_reporters (iso3 VARCHAR)')
    if reporters:
        con.executemany('INSERT INTO fill_reporters VALUES (?)', [(r,) for r in reporters])
    con.execute('CREATE TABLE fill_rows (hs6 VARCHAR, value DOUBLE, qty DOUBLE, value_year DOUBLE, exp_iso VARCHAR, imp_iso VARCHAR, '
                'exp_region VARCHAR, imp_region VARCHAR, exp_code INTEGER, imp_code INTEGER, fill_year INTEGER)')
    # For each fill year, latest first. A pair already filled from a later year is skipped.
    for fy, path in csv_fill:
        con.execute(f"""
            CREATE TABLE raw_fill AS
            SELECT lpad(CAST(k AS VARCHAR), 6, '0') AS hs6, CAST(i AS INTEGER) AS exp_code, CAST(j AS INTEGER) AS imp_code,
                   CAST(v AS DOUBLE) AS value, CAST(q AS DOUBLE) AS qty
            FROM read_csv('{path}', header=true, all_varchar=true)
            WHERE CAST(t AS INTEGER) = {int(fy)}
        """)
        # Growth factor by HS2 chapter: world base-year value / world fill-year value (1 if not defined).
        con.execute("""
            CREATE TABLE fill_growth AS
            SELECT a.ch, CASE WHEN b.v > 0 THEN a.v / b.v ELSE 1.0 END AS g
            FROM (SELECT substr(hs6, 1, 2) AS ch, SUM(value) AS v FROM raw GROUP BY 1) a
            JOIN (SELECT substr(hs6, 1, 2) AS ch, SUM(value) AS v FROM raw_fill GROUP BY 1) b USING (ch)
        """)
        # Fill rows: pairs (by BACI country code) with no base-year row and no earlier fill,
        # both ends mapped to a region, not the same country, and no base-year reporter on either side.
        # value = fill-year value x chapter growth; quantity is the fill-year quantity.
        con.execute(f"""
            INSERT INTO fill_rows
            SELECT f.hs6, f.value * COALESCE(g.g, 1.0) AS value, f.qty, f.value AS value_year,
                   ce.iso3 AS exp_iso, ci.iso3 AS imp_iso, re.region AS exp_region, ri.region AS imp_region,
                   f.exp_code, f.imp_code, {int(fy)}
            FROM raw_fill f
            ANTI JOIN (SELECT DISTINCT exp_code, imp_code FROM raw
                       UNION SELECT DISTINCT exp_code, imp_code FROM fill_rows) p
                 ON p.exp_code = f.exp_code AND p.imp_code = f.imp_code
            LEFT JOIN fill_growth g ON g.ch = substr(f.hs6, 1, 2)
            LEFT JOIN cc ce ON ce.code = f.exp_code
            LEFT JOIN cc ci ON ci.code = f.imp_code
            LEFT JOIN reg re ON re.iso3 = ce.iso3
            LEFT JOIN reg ri ON ri.iso3 = ci.iso3
            WHERE re.region IS NOT NULL AND ri.region IS NOT NULL AND ce.iso3 <> ci.iso3
              AND ce.iso3 NOT IN (SELECT iso3 FROM fill_reporters) AND ci.iso3 NOT IN (SELECT iso3 FROM fill_reporters)
        """)
        con.execute('DROP TABLE raw_fill')
        con.execute('DROP TABLE fill_growth')
    rows, v, v0 = con.execute('SELECT COUNT(*), COALESCE(SUM(value), 0), COALESCE(SUM(value_year), 0) FROM fill_rows').fetchone()
    pairs = con.execute("""
        SELECT exp_region, imp_region, SUM(value), SUM(CASE WHEN substr(hs6, 1, 2) = '27' THEN value ELSE 0 END)
        FROM fill_rows WHERE exp_region <> imp_region GROUP BY 1, 2 ORDER BY 3 DESC
    """).fetchall()
    # Report only (data-2024 step 6 review): fill by HS2 chapter, by country on either side, and on the metal lines
    by_hs2 = con.execute("""SELECT substr(hs6, 1, 2), SUM(value) FROM fill_rows WHERE exp_region <> imp_region
                            GROUP BY 1 ORDER BY 2 DESC""").fetchall()
    by_iso = con.execute("""SELECT iso, SUM(v) FROM (
                                SELECT exp_iso AS iso, value AS v FROM fill_rows WHERE exp_region <> imp_region
                                UNION ALL SELECT imp_iso, value FROM fill_rows WHERE exp_region <> imp_region)
                            GROUP BY 1 ORDER BY 2 DESC LIMIT 12""").fetchall()
    by_metal = {(r, p): v for r, p, v in con.execute("""
        SELECT exp_region, substr(hs6, 1, 4), SUM(value) FROM fill_rows
        WHERE exp_region <> imp_region AND substr(hs6, 1, 4) IN ('7108', '7403') GROUP BY 1, 2""").fetchall()}
    # Fill rows enter 'mapped', so the later rebuild of flows and intra includes them.
    con.execute("""
        INSERT INTO mapped (hs6, value, qty, exp_iso, imp_iso, exp_region, imp_region)
        SELECT hs6, value, qty, exp_iso, imp_iso, exp_region, imp_region FROM fill_rows
    """)
    by_year = con.execute('SELECT fill_year, SUM(value) FROM fill_rows WHERE exp_region <> imp_region GROUP BY 1 ORDER BY 1 DESC').fetchall()
    con.execute('DROP TABLE fill_rows')
    return dict(rows=rows, value_kusd=v, value_year_kusd=v0, pairs=pairs, by_hs2=by_hs2, by_iso=by_iso, by_metal=by_metal,
                by_year=by_year)


def drop_currency_lines(con, hs6=CURRENCY_HS6):
    """Beta v4 P22 (choice currency_lines; labelled departure, GTAP is silent): HS 490700 (banknotes, unused stamps, cheque forms,
    share and bond certificates) leaves the BACI table before the region sums. IMTS 2010 excludes currency in circulation and
    securities from merchandise trade; ARE to ARM was 1.45 bn for 13.7 t, cash shipments. Called before flows and intra are
    rebuilt (drop_flag_ships). Returns dict(rows, value_kusd, top: [(exp_iso, imp_iso, kUSD)])."""
    # Delete the currency line from 'mapped' (before flows and intra are rebuilt).
    lines = ','.join(f"'{h}'" for h in hs6)
    rows, v = con.execute(f'SELECT COUNT(*), COALESCE(SUM(value), 0) FROM mapped WHERE hs6 IN ({lines})').fetchone()
    top = con.execute(f"""SELECT exp_iso, imp_iso, SUM(value) FROM mapped WHERE hs6 IN ({lines})
                         GROUP BY 1, 2 ORDER BY 3 DESC LIMIT 15""").fetchall()
    con.execute(f'DELETE FROM mapped WHERE hs6 IN ({lines})')
    left = con.execute(f'SELECT COUNT(*) FROM mapped WHERE hs6 IN ({lines})').fetchone()[0]
    return dict(rows=rows, value_kusd=v, top=top, left=left)


# Log of re-export shares carried from another year (filled by carry_rx_shares).
RX_CARRIED = []   # (region, code, source year, rows) carried into a base year whose Comtrade RX file lacks the reporter


def carry_rx_shares(con, have, high=None):
    """8 Dec 2026 (GTAP finding F4; Aguiar et al. 2022 JGEA 7(2) §3.2.6: GTAP books no re-exports): a base year other than
    2022 takes, for each region listed in config/s07/rx_share_carried_<year>.csv that its own Comtrade RX file does not
    report, the region's RX / X shares by HS2 from the source year's file (UAE 2024: no RX report; S07 removed 90.0 bn of
    UAE re-exports in 2022 and none in 2024). The shares go into rx_share (and rx_dom with reexport_high_share) (not rx_dom: the
    source year's export levels are not this year's). Returns the regions added."""
    # Not used at 2022; at other base years only regions listed in the carried-share file.
    if YEAR == 2022:
        return []
    path = f'{BUILD}/config/s07/rx_share_carried_{YEAR}.csv'
    if not os.path.exists(path):
        return []
    added = []
    for r in csv.DictReader(open(path)):
        reg, code, src = r['region'], int(r['comtrade_code']), int(r['source_year'])
        # A listed region that its own file already reports is skipped; a missing source or
        # attribution on a row that would be used stops the run.
        if reg in have or not D.filled(r, ('source', 'decided_by', 'decided_at')):
            if reg not in have:
                raise SystemExit(f'{path}: {reg} row has a blank source or attribution')
            continue
        # Default: the source year's UN Comtrade RX/X files. 12 Dec 2026 (agent QA proportional fixes Q6): a row may name
        # its own folder (source_dir, under data/) holding files in the same layout, e.g. Malaysia's DOSM SITC shares
        # turned into HS2 RX/X files by tools/dosm_mys_rx_hs2.py (Malaysia reports no RX to Comtrade in any year).
        d = f'{DATA}/{r["source_dir"]}' if (r.get('source_dir') or '').strip() else f'{DATA}/un_comtrade_rx_{src}/hs2'
        vals = {}
        for flow in ('RX', 'X'):
            f = f'{d}/{flow}_{code}_HS2.json'
            if not os.path.exists(f):
                raise SystemExit(f'{path}: {reg} needs {f}')
            for x in json.load(open(f)).get('data', []):
                vals[(flow, str(x['cmdCode']).zfill(2))] = float(x['primaryValue'] or 0.0)
        n = 0
        for (flow, hs2), xv in vals.items():
            if flow != 'X' or xv <= 0:
                continue
            # share = RX / X, clipped to [0, 1].
            sh = min(max(vals.get(('RX', hs2), 0.0) / xv, 0.0), 1.0)
            con.execute('INSERT INTO rx_share VALUES (?, ?, ?)', [reg, hs2, sh])   # shares only: the source year's levels are not this year's
            n += 1
        RX_CARRIED.append((reg, code, src, n))
        added.append(reg)
    return added


def load_rx_shares(con, rx_dir, regions, extra=(), bel_csv=None, high=None, bel_nbb=False):
    """Beta v4 P26 tier 1: table rx_share(region, hs2, share) from UN Comtrade 2022 RX and X by HS2 to World
    (rx_dir: RX_<code>_HS2.json and X_<code>_HS2.json), share = RX / X clipped to [0, 1]. Reporter codes map to ISO3
    through BACI's country codes (table cc; the same Comtrade codes); a reporter enters only where it is a region of its own
    (regions: {iso3: region} of single-member regions), and not HKG, NLD, SGP (own rule) or the USA unless extra names it.
    BEL (extra) takes the NBB national-concept quasi-transit share file bel_csv (hs2, share). Returns the regions used and the
    reporters left out with a reason.

    high (beta v5 T1, reexport_high_share): every other reporter also gets rx_dom rows (BACI-side cap at Comtrade X - RX)
    for its chapters with RX / X >= high. bel_nbb (beta v5 T2, usa_bel_nbb): bel_csv holds NBB's own tables (hs2,
    national_eur, community_eur; exports, 2022) and the share is 1 - national / community, clipped to [0, 1]."""
    # Read every RX_<code>_HS2.json and X_<code>_HS2.json in rx_dir into rx_hs2 (USD).
    con.execute('DROP TABLE IF EXISTS rx_hs2')
    con.execute('CREATE TABLE rx_hs2(code INTEGER, flow VARCHAR, hs2 VARCHAR, value DOUBLE)')
    rows = []
    for name in sorted(os.listdir(rx_dir)):
        m = re.match(r'^(RX|X)_(\d+)_HS2\.json$', name)
        if not m:
            continue
        for d in json.load(open(os.path.join(rx_dir, name))).get('data', []):
            rows.append((int(m.group(2)), m.group(1), str(d['cmdCode']).zfill(2), float(d['primaryValue'] or 0.0)))
    con.executemany('INSERT INTO rx_hs2 VALUES (?, ?, ?, ?)', rows)
    # Map Comtrade reporter codes to ISO3 through BACI's country codes, then decide who takes part.
    codes = con.execute('SELECT DISTINCT r.code, c.iso3 FROM rx_hs2 r LEFT JOIN cc c ON c.code = r.code').fetchall()
    used, left = {}, []
    for code, iso in codes:
        reg = regions.get(iso)
        if reg is None:
            left.append((code, iso or '?', 'not a single-country region'))
        elif reg in RX_OWN_RULE:
            left.append((code, iso, 'own re-export rule'))
        elif reg in ('USA', 'BEL') and reg not in extra:
            left.append((code, iso, 'reexport_rx_usa_bel off'))
        else:
            used[code] = reg
    con.execute('DROP TABLE IF EXISTS rx_share')
    con.execute('CREATE TABLE rx_share(region VARCHAR, hs2 VARCHAR, share DOUBLE)')
    # rx_share(region, hs2) = RX / X clipped to [0, 1], for HS2 chapters with positive exports.
    for code, reg in used.items():
        con.execute("""
            INSERT INTO rx_share
            SELECT ?, x.hs2, LEAST(GREATEST(COALESCE(r.value, 0) / x.value, 0), 1)
            FROM rx_hs2 x LEFT JOIN rx_hs2 r ON r.code = x.code AND r.hs2 = x.hs2 AND r.flow = 'RX'
            WHERE x.code = ? AND x.flow = 'X' AND x.value > 0
        """, [reg, code])
    # USA (extra): BACI's US rows already hold part of the US re-exports, so the removal in each HS2 is capped at BACI US
    # exports less Comtrade US domestic exports (X - RX), thousand USD (S16 2026-10-26; identified_rx)
    # rx_dom(region, hs2) = Comtrade domestic exports X - RX, thousand USD (USD / 1000).
    con.execute('DROP TABLE IF EXISTS rx_dom')
    con.execute('CREATE TABLE rx_dom(region VARCHAR, hs2 VARCHAR, dom DOUBLE)')
    for code, reg in used.items():
        if reg == 'USA':
            con.execute("""
                INSERT INTO rx_dom
                SELECT ?, x.hs2, GREATEST(x.value - COALESCE(r.value, 0), 0) / 1000.0
                FROM rx_hs2 x LEFT JOIN rx_hs2 r ON r.code = x.code AND r.hs2 = x.hs2 AND r.flow = 'RX'
                WHERE x.code = ? AND x.flow = 'X'
            """, [reg, code])
        elif high is not None:
            con.execute("""
                INSERT INTO rx_dom
                SELECT ?, x.hs2, GREATEST(x.value - COALESCE(r.value, 0), 0) / 1000.0
                FROM rx_hs2 x LEFT JOIN rx_hs2 r ON r.code = x.code AND r.hs2 = x.hs2 AND r.flow = 'RX'
                WHERE x.code = ? AND x.flow = 'X' AND x.value > 0 AND COALESCE(r.value, 0) / x.value >= ?
            """, [reg, code, float(high)])
    # BEL: the share comes from the quasi-transit file (or, with bel_nbb, 1 - national / community
    # concept exports from NBB's own tables), clipped to [0, 1].
    if 'BEL' in extra:
        if not (bel_csv and os.path.exists(bel_csv)):
            raise SystemExit(f'reexport_rx_usa_bel with BEL needs the share file {bel_csv}')
        for r in csv.DictReader(open(bel_csv)):
            if bel_nbb:
                nat, com = float(r['national_eur']), float(r['community_eur'])
                share = 1.0 - nat / com if com > 0 else 0.0
            else:
                share = float(r['share'])
            con.execute('INSERT INTO rx_share VALUES (?, ?, ?)', ['BEL', str(r['hs2']).zfill(2), min(max(share, 0.0), 1.0)])
        # Marker entry so BEL appears among the regions used (-56 is not a Comtrade code read from a file).
        used[-56] = 'BEL'
    con.execute('DROP TABLE rx_hs2')
    return sorted(set(used.values())), sorted(left)


def identified_rx(region, high=None):
    """Beta v4 P26 tier 1: the region's exports times its Comtrade RX / X share of the HS2 chapter, energy (HS 27) left to S11,
    scaled down by sector so the sector's removal is at most its BACI exports above the prior's exports (table prior_x,
    thousand USD): what BACI already credits to the origin is not removed twice. A region in table rx_dom (the USA) is first
    capped by HS2 at its BACI exports less its Comtrade domestic exports (X - RX): only the re-exports BACI holds come out.

    high (beta v5 T1, choice reexport_high_share): an HS2 chapter whose RX / X is at least `high` is mostly re-exports in
    the national data, so the prior (whose exports include them) is no guard there. Such a chapter is capped by HS2 at
    BACI exports less Comtrade domestic exports (rx_dom rows for the chapter) and not at the prior; its removal uses up
    the sector's prior room first, and the other chapters of the sector share what room is left. None = beta v4."""
    # Re-exports identified per destination x HS6 (thousand USD), in steps:
    # base0: ident0 = BACI export x RX / X share of its HS2 (HS 27 left out);
    # base: where rx_dom has a row, the chapter is scaled so its removal is at most BACI
    # chapter exports - Comtrade domestic exports: ident = ident0 x min(1, max(x2 - dom, 0) / it2);
    # room: per sector, BACI exports above the prior's exports (max(x - prior, 0));
    # final: identified = ident x min(1, room / total ident of the sector).
    if high is None:
        return f"""
        WITH base0 AS (
            SELECT f.importer AS dest, f.hs6, f.value, f.value * s.share AS ident0, h.sector, s.hs2
            FROM flows f
            JOIN hs h ON h.hs6 = f.hs6
            JOIN rx_share s ON s.region = '{region}' AND s.hs2 = substr(f.hs6, 1, 2)
            WHERE f.exporter = '{region}' AND f.value > 0 AND s.share > 0 AND substr(f.hs6, 1, 2) <> '27'
        ),
        h2 AS (
            SELECT substr(f.hs6, 1, 2) AS hs2, SUM(f.value) AS x2 FROM flows f
            WHERE f.exporter = '{region}' AND f.value > 0 GROUP BY 1
        ),
        i2 AS (SELECT hs2, SUM(ident0) AS it2 FROM base0 GROUP BY 1),
        base AS (
            SELECT b.dest, b.hs6, b.value, b.sector,
                   b.ident0 * CASE WHEN d.dom IS NULL THEN 1.0
                                   ELSE LEAST(1.0, GREATEST(h2.x2 - d.dom, 0) / i2.it2) END AS ident
            FROM base0 b JOIN h2 USING (hs2) JOIN i2 USING (hs2)
            LEFT JOIN rx_dom d ON d.region = '{region}' AND d.hs2 = b.hs2
        ),
        xb AS (
            SELECT h.sector, SUM(f.value) AS x FROM flows f JOIN hs h ON h.hs6 = f.hs6
            WHERE f.exporter = '{region}' AND f.value > 0 GROUP BY 1
        ),
        room AS (
            SELECT xb.sector, GREATEST(xb.x - COALESCE(p.x, 0), 0) AS room
            FROM xb LEFT JOIN prior_x p ON p.region = '{region}' AND p.sector = xb.sector
        ),
        tot AS (SELECT sector, SUM(ident) AS it FROM base GROUP BY 1)
        SELECT b.dest, b.hs6, b.value AS export_value, b.ident * LEAST(1.0, r.room / t.it) AS identified
        FROM base b JOIN tot t USING (sector) JOIN room r USING (sector)
        WHERE t.it > 0 AND r.room > 0
    """
    # With 'high': chapters with share >= high (hi) keep ident in full; they use the sector's
    # room first, and the other chapters share what is left: min(1, max(room - ih, 0) / it).
    return f"""
        WITH base0 AS (
            SELECT f.importer AS dest, f.hs6, f.value, f.value * s.share AS ident0, h.sector, s.hs2,
                   s.share >= {float(high)!r} AS hi
            FROM flows f
            JOIN hs h ON h.hs6 = f.hs6
            JOIN rx_share s ON s.region = '{region}' AND s.hs2 = substr(f.hs6, 1, 2)
            WHERE f.exporter = '{region}' AND f.value > 0 AND s.share > 0 AND substr(f.hs6, 1, 2) <> '27'
        ),
        h2 AS (
            SELECT substr(f.hs6, 1, 2) AS hs2, SUM(f.value) AS x2 FROM flows f
            WHERE f.exporter = '{region}' AND f.value > 0 GROUP BY 1
        ),
        i2 AS (SELECT hs2, SUM(ident0) AS it2 FROM base0 GROUP BY 1),
        base AS (
            SELECT b.dest, b.hs6, b.value, b.sector, b.hi,
                   b.ident0 * CASE WHEN d.dom IS NULL THEN 1.0
                                   ELSE LEAST(1.0, GREATEST(h2.x2 - d.dom, 0) / i2.it2) END AS ident
            FROM base0 b JOIN h2 USING (hs2) JOIN i2 USING (hs2)
            LEFT JOIN rx_dom d ON d.region = '{region}' AND d.hs2 = b.hs2
        ),
        xb AS (
            SELECT h.sector, SUM(f.value) AS x FROM flows f JOIN hs h ON h.hs6 = f.hs6
            WHERE f.exporter = '{region}' AND f.value > 0 GROUP BY 1
        ),
        room AS (
            SELECT xb.sector, GREATEST(xb.x - COALESCE(p.x, 0), 0) AS room
            FROM xb LEFT JOIN prior_x p ON p.region = '{region}' AND p.sector = xb.sector
        ),
        tot AS (
            SELECT sector, COALESCE(SUM(ident) FILTER (WHERE NOT hi), 0) AS it,
                   COALESCE(SUM(ident) FILTER (WHERE hi), 0) AS ih
            FROM base GROUP BY 1
        )
        SELECT b.dest, b.hs6, b.value AS export_value,
               CASE WHEN b.hi THEN b.ident
                    ELSE b.ident * LEAST(1.0, GREATEST(COALESCE(r.room, 0) - t.ih, 0) / t.it) END AS identified
        FROM base b JOIN tot t USING (sector) LEFT JOIN room r USING (sector)
        WHERE b.ident > 0 AND (b.hi OR (t.it > 0 AND COALESCE(r.room, 0) - t.ih > 0))
    """


def identified_surplus(region):
    """Beta v5 T1 (choice reexport_import_surplus; Aguiar et al. 2025 p.12, GTAP 7 ch.9A p.9A-2): for a listed region with no
    Comtrade RX report (the Gulf non-reporters, config/s07/reexport_surplus_regions.csv), a sector whose BACI imports are at
    least its BACI exports and whose exports are above the prior's (S06) is a re-export sector: the exports above the prior,
    at most the imports, are re-exports. Energy (HS 27, S11) and precious metals (HS 71, a caveat) are left out. Spread over
    the sector's HS6 x destination cells by export value; origins by claim_import_share, as for tier 1."""
    # xs: the region's exports by destination x HS6 (HS 27 and 71 left out); xsec, msec: by sector.
    # rx: re-exports r = min(max(x - prior, 0), m) for sectors with imports m >= exports x.
    # identified = export value x r / x (spread by export value).
    return f"""
        WITH xs AS (
            SELECT f.importer AS dest, f.hs6, f.value, h.sector FROM flows f JOIN hs h ON h.hs6 = f.hs6
            WHERE f.exporter = '{region}' AND f.value > 0 AND substr(f.hs6, 1, 2) NOT IN ('27', '71')
        ),
        xsec AS (SELECT sector, SUM(value) AS x FROM xs GROUP BY 1),
        msec AS (
            SELECT h.sector, SUM(f.value) AS m FROM flows f JOIN hs h ON h.hs6 = f.hs6
            WHERE f.importer = '{region}' AND f.exporter <> '{region}' AND f.value > 0 AND substr(f.hs6, 1, 2) NOT IN ('27', '71')
            GROUP BY 1
        ),
        rx AS (
            SELECT x.sector, x.x, LEAST(GREATEST(x.x - COALESCE(p.x, 0), 0), m.m) AS r
            FROM xsec x JOIN msec m USING (sector)
            LEFT JOIN prior_x p ON p.region = '{region}' AND p.sector = x.sector
            WHERE m.m >= x.x AND x.x > 0
        )
        SELECT s.dest, s.hs6, s.value AS export_value, s.value * r.r / r.x AS identified
        FROM xs s JOIN rx r USING (sector)
        WHERE r.r > 0
    """


def identified_hk_dx(usd_hkd):
    """Beta v5 T1 (choice hkg_domestic_export_cap; Aguiar et al. 2025 p.12, GTAP 7 ch.9A §9.A.6): after the HKG hub step,
    HKG's BACI exports to a destination in an HS2 chapter above C&SD domestic exports to it (Trade-IDDS dx, HK$ thousand
    over HK$ per USD = thousand USD; table hk_share) are re-exports that BACI books to Hong Kong. Only cells with a
    Trade-IDDS row are touched. Spread over the cell's HS6 lines by value; origins by claim_hk.
    Stress test B7 (TR-05): a destination C&SD reports (any row in hk_share) with no row for an HS2 chapter has no
    domestic exports in it (Trade-IDDS lists only non-zero cells), so its whole BACI cell is re-exports; the inner join
    left those cells uncapped (HKG goods exports 49.3 bn against 33.2 bn of domestic exports; 7.9 bn of transport
    equipment). Destinations with no C&SD row at all stay untouched."""
    # x: HKG exports by destination x HS2 (thousand USD); excess = x2 - domestic exports / usd_hkd
    # (a missing chapter for a reported destination counts as zero domestic exports).
    # identified = export value x excess / x2.
    return f"""
        WITH x AS (
            SELECT f.importer AS dest, substr(f.hs6, 1, 2) AS hs2, SUM(f.value) AS x2 FROM flows f
            WHERE f.exporter = 'HKG' AND f.value > 0 GROUP BY 1, 2
        ),
        ex AS (
            SELECT x.dest, x.hs2, x.x2, GREATEST(x.x2 - COALESCE(s.dx, 0) / {float(usd_hkd)!r}, 0) AS excess
            FROM x LEFT JOIN hk_share s ON s.dest = x.dest AND s.hs2 = x.hs2
            WHERE x.dest IN (SELECT DISTINCT dest FROM hk_share)
        )
        SELECT f.importer AS dest, f.hs6, f.value AS export_value, f.value * e.excess / e.x2 AS identified
        FROM flows f JOIN ex e ON e.dest = f.importer AND e.hs2 = substr(f.hs6, 1, 2)
        WHERE f.exporter = 'HKG' AND f.value > 0 AND e.excess > 0
    """


def transit_cap(con, caps):
    """Beta v4 P18 (choice transit_import_cap; GTAP 7 ch.9A pp.9A-1 to 9A-3, choose the more reliable report): for each listed
    importer, its BACI imports outside the excluded HS prefixes (energy, which S11 rebuilds from volumes, and precious metals,
    a caveat) are scaled down to the national merchandise-imports total where they exceed it; both sides of each flow fall
    (the exporter's mirror report is the transit). caps: [(region, total USD million, [prefixes])], or (beta v5 B2, M1, M2)
    [(region, total, [prefixes], scope, cif_fob)]: the total is divided by cif_fob (CIF to the FOB basis of BACI), and with
    scope all_lines it caps all goods lines, the excluded lines' BACI value counting inside it (they are not scaled).
    Returns [(region, before kUSD, cap kUSD, factor, excluded kUSD)]; for all_lines, before and cap are the non-excluded
    lines' values."""
    out = []
    # before: the importer's imports on non-excluded lines; ex: on excluded lines (thousand USD).
    for row in caps:
        reg, total, prefixes = row[:3]
        scope, cif_fob = (row[3], float(row[4])) if len(row) > 3 else ('non_excluded', 1.0)
        excl = ' OR '.join(f"hs6 LIKE '{p}%'" for p in prefixes) or 'FALSE'
        before, ex = con.execute(f"""
            SELECT COALESCE(SUM(value) FILTER (WHERE NOT ({excl})), 0), COALESCE(SUM(value) FILTER (WHERE {excl}), 0)
            FROM flows WHERE importer = ? AND value > 0
        """, [reg]).fetchone()
        # Cap in thousand USD on the FOB basis (total is USD million, CIF / cif_fob).
        cap = total * 1000.0 / cif_fob
        if scope == 'all_lines':
            cap = max(cap - ex, 0.0)
        elif scope != 'non_excluded':
            raise SystemExit(f'transit_cap: {reg} scope {scope}')
        # k = cap / before when imports exceed the cap; values and quantities scale by k (both sides of the flow fall).
        k = cap / before if before > cap else 1.0
        if k < 1.0:
            con.execute(f"""
                UPDATE flows SET value = value * {k!r}, qty = qty * {k!r}
                WHERE importer = ? AND value > 0 AND NOT ({excl})
            """, [reg])
        out.append((reg, before, cap, k, ex))
    return out


def reliability_pick(con, rel_dir, bounds=REL.BOUNDS, bop_m=None):
    """Stress test B8 option B (GTAP 7 ch.9A pp.9A-1 to 9A-3): BACI's HS6 rows of each country pair that both partners report
    to UN Comtrade are scaled to the report of the more reliable reporter (prep_trade/reliability.py), value and quantity.
    Runs on table mapped (thousand USD), before the ships drop rebuilds flows and intra. Energy and precious-metal lines
    (EXPORTER_CAP_LINES) keep their BACI value, as in the transit and exporter caps: S11 prices them from their own volumes,
    and a pair-wide factor would move their unit values (9 Dec rebuild: v5.6 DNK gas export price doubled). The pair's other
    lines take the rest of the chosen report: f = (chosen - BACI excluded lines) / BACI other lines. Returns stats."""
    # Chosen pair reports from prep_trade/reliability.py; Comtrade codes -> ISO3 via BACI codes;
    # Comtrade USD / 1000 = thousand USD.
    rows, info = REL.reliability(REL.load_pairs(rel_dir))
    excl = '(' + ' OR '.join(f"hs6 LIKE '{p}%'" for p in EXPORTER_CAP_LINES) + ')'
    codes = dict(con.execute('SELECT code, iso3 FROM cc').fetchall())
    con.execute('CREATE TABLE rel_pick(exp_iso VARCHAR, imp_iso VARCHAR, fob DOUBLE, side VARCHAR, x DOUBLE, m DOUBLE)')
    con.executemany('INSERT INTO rel_pick VALUES (?, ?, ?, ?, ?, ?)',
                    [(codes[e], codes[i], fob / 1000.0, side, x / 1000.0, m / 1000.0)
                     for e, i, x, m, fob, side, _rx, _rm in rows if e in codes and i in codes and codes[e] != codes[i]])
    # Factor per pair: f = (chosen report - BACI excluded lines) / BACI other lines.
    con.execute("""
        CREATE TABLE rel_fac AS
        SELECT r.exp_iso, r.imp_iso, r.fob, r.side, r.x, r.m, b.v AS baci, b.vx AS baci_excl, (r.fob - b.vx) / (b.v - b.vx) AS f
        FROM rel_pick r JOIN (SELECT exp_iso, imp_iso, SUM(value) AS v, SUM(CASE WHEN {excl} THEN value ELSE 0 END) AS vx
                              FROM mapped GROUP BY 1, 2) b
          ON b.exp_iso = r.exp_iso AND b.imp_iso = r.imp_iso
        WHERE b.v - b.vx > 0
    """.format(excl=excl))
    # Pairs with f outside the bounds keep BACI and are listed.
    lo, hi = bounds
    out_b = con.execute(f'SELECT exp_iso, imp_iso, baci, fob FROM rel_fac WHERE f < {lo!r} OR f > {hi!r} ORDER BY baci DESC').fetchall()
    before = con.execute('SELECT COALESCE(SUM(value), 0) FROM mapped').fetchone()[0]
    con.execute(f"""
        UPDATE mapped SET value = mapped.value * q.f, qty = mapped.qty * q.f
        FROM (SELECT exp_iso, imp_iso, f FROM rel_fac WHERE f BETWEEN {lo!r} AND {hi!r}) q
        WHERE mapped.exp_iso = q.exp_iso AND mapped.imp_iso = q.imp_iso AND NOT {excl}
    """)
    # 10 Dec 2026 (test round): a hub's own customs report counts goods it re-exports or passes on (quasi-transit), and
    # GTAP keeps retained imports only (Aguiar et al. 2022 JGEA 7(2) p.9: "converting total imports into retained
    # imports"; GTAP 7 ch.9A p.9A-2). The pick may not lift an importer's goods imports outside the energy and
    # precious-metal lines above the larger of its BACI value and its own BoP goods imports (WDI BM.GSR.MRCH.CD, FOB) at
    # the CIF/FOB factor: the excess is scaled off its imports outside those lines (MYS 300 vs BoP 225 bn before).
    # Hub guard (only with bop_m): for each importer the pick raised, imports outside the
    # excluded lines are scaled down so the importer's total is at most
    # max(its total before the pick, own BoP goods imports x cif factor).
    hub_cut = []
    if bop_m:
        pre = dict(con.execute(f'SELECT imp_iso, SUM(baci) FROM rel_fac GROUP BY 1').fetchall())
        tot = con.execute(f"""SELECT imp_iso, SUM(value) FILTER (WHERE NOT {excl}), SUM(value) FILTER (WHERE {excl})
                              FROM mapped WHERE exp_iso <> imp_iso GROUP BY 1""").fetchall()
        tot_pre = dict(con.execute(f"""SELECT imp_iso, SUM(v) FROM (SELECT r.imp_iso, r.fob - r.baci AS v FROM rel_fac r
                              WHERE r.f BETWEEN {lo!r} AND {hi!r}) GROUP BY 1""").fetchall())
        for iso, ne, ex in tot:
            ne, ex = float(ne or 0.0), float(ex or 0.0)
            raised = float(tot_pre.get(iso, 0.0))
            if iso not in bop_m or raised <= 0:
                continue
            before_tot = ne + ex - raised
            target = max(before_tot, bop_m[iso] * info['cif'])
            if ne + ex > target and ne > 0:
                k = max(target - ex, 0.0) / ne
                con.execute(f'UPDATE mapped SET value = value * {k!r}, qty = qty * {k!r} WHERE imp_iso = ? AND exp_iso <> imp_iso AND NOT {excl}', [iso])
                hub_cut.append((iso, before_tot, ne + ex, target, k))
    after = con.execute('SELECT COALESCE(SUM(value), 0) FROM mapped').fetchone()[0]
    # Report: BACI and chosen pair totals by exporter region and by importer region, and the value taken from each side.
    by_exp = con.execute(f"""
        SELECT g.region, SUM(baci), SUM(CASE WHEN f BETWEEN {lo!r} AND {hi!r} THEN fob ELSE baci END)
        FROM rel_fac JOIN reg g ON g.iso3 = rel_fac.exp_iso GROUP BY 1
    """).fetchall()
    by_imp = con.execute(f"""
        SELECT g.region, SUM(baci), SUM(CASE WHEN f BETWEEN {lo!r} AND {hi!r} THEN fob ELSE baci END)
        FROM rel_fac JOIN reg g ON g.iso3 = rel_fac.imp_iso GROUP BY 1
    """).fetchall()
    sides = dict(con.execute('SELECT side, SUM(fob) FROM rel_fac GROUP BY 1').fetchall())
    n = con.execute('SELECT COUNT(*) FROM rel_fac').fetchone()[0]
    con.execute('DROP TABLE rel_pick')
    return dict(cif=info['cif'], ri_x=info['ri_x'], ri_m=info['ri_m'], n_pairs=n, before=before, after=after, out_of_bounds=out_b,
                by_exp=by_exp, by_imp=by_imp, sides=sides, codes=codes, hub_cut=hub_cut)


def own_customs_total(path, year):
    """World total (USD) of one Taiwan MOF FSCE010R country-comparison file: the row whose code is TOTAL, in the
    column headed '<year>/01 - <year>/12'. Stops if either is missing."""
    import openpyxl
    rows = list(openpyxl.load_workbook(path, read_only=True).active.iter_rows(values_only=True))
    hdr = next((i for i, r in enumerate(rows) if r and r[0] == 'CODE'), None)
    if hdr is None or f'{year}/01 - {year}/12' not in rows[hdr]:
        raise SystemExit(f'{path}: no CODE header or no {year} full-year column')
    col = rows[hdr].index(f'{year}/01 - {year}/12')
    tot = [r[col] for r in rows[hdr + 1:] if r and str(r[0]).strip() == 'TOTAL']
    if len(tot) != 1:
        raise SystemExit(f'{path}: expected one TOTAL row, found {len(tot)}')
    return float(str(tot[0]).replace(',', ''))


def own_export_ceiling(con, region, own):
    """Choice own_export_ceiling: scale `region`'s exports (every partner alike) so each product group is at most its own
    customs record. own = {'all', 'hs84', 'hs8542', 'hs85': FOB thousand USD}. Groups: hs84 = HS 84; hs8542 = HS 8542;
    hs85_rest = HS 85 less 8542; other = every other line outside EXPORTER_CAP_LINES (energy and gold keep their value,
    S11 prices them from volumes), whose ceiling is own all - own 84 - own 85 - our value on those excluded lines.
    Factor per group k = min(1, ceiling / ours): never raised. Value and quantity scale together. Returns a dict with
    the group rows and the route rows (importer x group, before and after, thousand USD)."""
    excl = ' OR '.join(f"hs6 LIKE '{p}%'" for p in EXPORTER_CAP_LINES)
    # Group of each HS6 line (the order matters: 8542 before the rest of 85; energy and gold before 'other')
    grp = (f"CASE WHEN hs6 LIKE '84%' THEN 'hs84' WHEN hs6 LIKE '8542%' THEN 'hs8542' WHEN hs6 LIKE '85%' THEN 'hs85_rest' "
           f"WHEN {excl} THEN 'excl' ELSE 'other' END")
    ours = dict(con.execute(f"SELECT {grp} AS g, SUM(value) FROM flows WHERE exporter = ? AND importer <> ? GROUP BY 1",
                            [region, region]).fetchall())
    ceil = {'hs84': own['hs84'], 'hs8542': own['hs8542'], 'hs85_rest': own['hs85'] - own['hs8542'],
            'other': own['all'] - own['hs84'] - own['hs85'] - ours.get('excl', 0.0)}
    k = {g: min(1.0, max(ceil[g], 0.0) / ours[g]) if ours.get(g, 0.0) > 0 else 1.0 for g in OWN_CEIL_GROUPS}
    # Routes before the scaling (importer x group), for the report
    before = con.execute(f"SELECT importer, {grp} AS g, SUM(value) FROM flows WHERE exporter = ? AND importer <> ? GROUP BY 1, 2",
                         [region, region]).fetchall()
    con.execute('CREATE OR REPLACE TABLE oc_k(g VARCHAR, k DOUBLE)')
    con.executemany('INSERT INTO oc_k VALUES (?, ?)', sorted(k.items()))
    con.execute(f"""
        UPDATE flows SET value = flows.value * q.k, qty = flows.qty * q.k
        FROM (SELECT hs6 AS h, {grp} AS g FROM (SELECT DISTINCT hs6 FROM flows WHERE exporter = '{region}')) m
        JOIN oc_k q ON q.g = m.g
        WHERE flows.exporter = '{region}' AND flows.importer <> '{region}' AND flows.hs6 = m.h AND q.k < 1
    """)
    con.execute('DROP TABLE oc_k')
    after = dict(((r[0], r[1]), r[2]) for r in con.execute(
        f"SELECT importer, {grp} AS g, SUM(value) FROM flows WHERE exporter = ? AND importer <> ? GROUP BY 1, 2", [region, region]).fetchall())
    groups = [dict(region=region, group=g, own=ceil[g], ours_before=ours.get(g, 0.0), k=k[g],
                   ours_after=ours.get(g, 0.0) * k[g]) for g in OWN_CEIL_GROUPS]
    groups.append(dict(region=region, group='excl', own=float('nan'), ours_before=ours.get('excl', 0.0), k=1.0,
                       ours_after=ours.get('excl', 0.0)))
    routes = [dict(region=region, importer=i, group=g, before=v, after=after.get((i, g), 0.0)) for i, g, v in before]
    return dict(region=region, groups=groups, routes=routes,
                total_before=sum(v for _i, _g, v in before), total_after=sum(after.values()), own_all=own['all'])


def exporter_cap(con, own, margin=EXPORTER_CAP_MARGIN, prefixes=EXPORTER_CAP_LINES):
    """Stress test B8 (choice exporter_own_customs_cap; GTAP 7 ch.9A pp.9A-1 to 9A-3): own = {region: (own Comtrade total
    exports, own exports on the excluded lines), thousand USD}. Each exporter's BACI exports outside the excluded lines are
    scaled down to at most margin x its own exports outside them; both sides of each flow fall. Returns
    [(region, all lines before kUSD, own outside the excluded lines kUSD, factor, excluded lines before kUSD)]."""
    # own_ne = own exports outside the excluded lines; room = margin x own_ne;
    # k = room / BACI exports outside those lines when BACI is above the room.
    out = []
    excl = ' OR '.join(f"hs6 LIKE '{p}%'" for p in prefixes)
    for reg in sorted(own):
        own_tot, own_ex = own[reg]
        own_ne = max(own_tot - own_ex, 0.0)
        before, ex = con.execute(f"""
            SELECT COALESCE(SUM(value) FILTER (WHERE NOT ({excl})), 0), COALESCE(SUM(value) FILTER (WHERE {excl}), 0)
            FROM flows WHERE exporter = ? AND importer <> ? AND value > 0
        """, [reg, reg]).fetchone()
        room = margin * own_ne
        k = room / before if before > room else 1.0
        if k < 1.0:
            con.execute(f"""
                UPDATE flows SET value = value * {k!r}, qty = qty * {k!r}
                WHERE exporter = ? AND importer <> ? AND value > 0 AND NOT ({excl})
            """, [reg, reg])
        out.append((reg, before + ex, own_ne, k, ex))
    return out


def read_transit_v5(path, regions):
    """config/s07/transit_import_caps_v5.csv -> [(region, total USD million, [prefixes], scope, cif_fob)]; stop on a blank
    attribution, an unknown region or scope, or a CIF/FOB ratio outside [1, 1.3)."""
    with open(path, newline='') as fh:
        rd = csv.DictReader(fh)
        if not D.header_ok(rd.fieldnames, TRANSIT_CAP_V5_COLUMNS):
            raise SystemExit(f'{path}: columns {rd.fieldnames} are not {TRANSIT_CAP_V5_COLUMNS}')
        rows = list(rd)
    out = []
    for r in rows:
        # Row rules: every required column filled, a known region, a known scope, 1 <= cif_fob < 1.3
        # and a positive total; a region may appear only once.
        if (any(not r[c].strip() for c in D.required(TRANSIT_CAP_V5_COLUMNS, r) if c != 'excluded_hs_prefixes') or r['region'] not in regions
                or r['cap_scope'] not in ('non_excluded', 'all_lines') or not 1.0 <= float(r['cif_fob']) < 1.3
                or not float(r['goods_imports_musd']) > 0):
            raise SystemExit(f'{path}: bad row {r}')
        out.append((r['region'], float(r['goods_imports_musd']), [x for x in r['excluded_hs_prefixes'].split(';') if x],
                    r['cap_scope'], float(r['cif_fob'])))
    if len({r[0] for r in out}) != len(out):
        raise SystemExit(f'{path}: a region is listed twice')
    return out


def gold_drop_bop_caps(metal_rows, bop_path, listed):
    """v6.1 TRANSIT_CAP_V61: the metal re-export regions with origin drop that are not in listed (the v5 rows) ->
    [(region, BoP goods imports USD million, prefixes, 'all_lines', 1.0)], sorted by region. Stops on a region with no positive
    BM.GSR.MRCH.CD in the WDI BoP file (no silent skip)."""
    # BM.GSR.MRCH.CD (BoP goods imports, current USD) / 1e6 = USD million, by ISO3 country code.
    bop = {}
    with open(bop_path, newline='') as fh:
        for r in csv.DictReader(fh):
            if r.get('BM.GSR.MRCH.CD', '').strip():
                bop[r['countrycode']] = float(r['BM.GSR.MRCH.CD']) / 1e6
    out = []
    # Regions whose metal row has origin 'drop' and no row of their own in the v5 list.
    for reg in sorted({r[0] for r in metal_rows if r[5] == 'drop'} - set(listed)):
        if not bop.get(reg, 0.0) > 0:
            raise SystemExit(f'transit_import_cap {TRANSIT_CAP_V61}: {reg} has no BoP goods imports in {bop_path}')
        out.append((reg, bop[reg], list(TRANSIT_CAP_V61_PREFIXES), 'all_lines', 1.0))
    return out


# Filled in main and read by check S07-H21v.
TRANSIT_VALUATION = []   # filled in main: [(region, source basis, evidence, cif_fob)] for S07-H21v
WTO_META_ZIP = 'wto_stats_2024/WtoDataCSV_20261201060529.zip'


def transit_valuation(path, data_dir):
    """S07-H21v (data-2024 step 9 QA; decided 2 Dec 2026: verify how each source reports): the valuation of each transit-cap
    total, read from the source itself, not from the config text. National-accounts and balance-of-payments totals
    (WDI NE.IMP.GNFS.CD, BM.GSR.*) are FOB by definition (BPM6 para 10.30; 2008 SNA para 3.149; quoted by the external QA, data-2024 step 9b). WTO merchandise imports
    (TM.VAL.MRCH.CD.WT, ITS_MTV_AM) are CIF (WTO World Trade Statistical Review 2023, technical notes) unless the WTO
    metadata for the reporter says imports are valued f.o.b. Returns [(region, basis, evidence, cif_fob)]."""
    # WTO metadata notes on how each reporter values its merchandise imports (ITS_MTV_AM).
    notes = defaultdict(list)
    zpath = os.path.join(data_dir, WTO_META_ZIP)
    if os.path.exists(zpath):
        with zipfile.ZipFile(zpath) as z:
            for name in z.namelist():
                if 'Metadata' in name:
                    for r in csv.DictReader(io.StringIO(z.read(name).decode('utf-8-sig'))):
                        if r.get('Indicator Code') == 'ITS_MTV_AM':
                            notes[r['Reporting Economy ISO3A Code']].append(f"{r['Category']}: {r['Value']}")
    out = []
    with open(path, newline='') as fh:
        for r in csv.DictReader(fh):
            url, reg, ratio = r['url'], r['region'], float(r['cif_fob'])
            if 'NE.IMP.GNFS' in url or 'BM.GSR' in url:
                out.append((reg, 'FOB', 'national accounts / BoP series (FOB by definition)', ratio))
                continue
            n = ' | '.join(sorted(set(notes.get(reg, []))))
            # only an explicit f.o.b. note makes a WTO total FOB; a balance-of-payments basis says nothing about valuation
            # (BEN: WTO 4,835.2 m = BCEAO CAF total at 606.34 XOF/USD; data-2024 step 9b external QA)
            # review B2 (2 Dec 2026): read the import sentences only and accept "f.o.b.", "f.o.b" and "FOB"; an import
            # sentence that names both CIF and FOB is 'unclear', which fails the hard check until a person reads it
            # Keep the sentences about imports and look for 'f.o.b.' and 'c.i.f.' in their usual spellings.
            sents = [x for x in re.split(r'(?<=[.;|])\s+', n) if re.search(r'import', x, re.I)]
            fob = any(re.search(r'\bf\.?\s?o\.?\s?b\b', x, re.I) for x in sents)
            cif = any(re.search(r'\bc\.?\s?i\.?\s?f\b', x, re.I) for x in sents)
            basis = 'unclear' if (fob and cif) else ('FOB' if fob else 'CIF')
            out.append((reg, basis, ('WTO metadata: ' + n[:160]) if n else 'WTO default (imports CIF; no reporter note)', ratio))
    return out


def load_floor_imports(con, floor_dir, rows):
    """Beta v5 B: table floor_m(region, partner, hs2, value) in thousand USD, FOB basis, from the importer's own Comtrade 2022
    imports by partner and HS2 (floor_dir/M_<code>/M_<code>_<hs2>.json; CIF / cif_fob). Partners map to regions through
    BACI's country codes (table cc; the same UN codes) and table reg; re-imports (partner in the importer's own region),
    World and partners with no region are left out and counted. The excluded HS2 chapters are left out. rows: [(region,
    code, cif_fob, [prefixes])]. Returns {region: dict(total, own, unmapped, kept)} in thousand USD."""
    con.execute('DROP TABLE IF EXISTS floor_m')
    con.execute('CREATE TABLE floor_m(region VARCHAR, partner VARCHAR, hs2 VARCHAR, value DOUBLE)')
    pmap = dict(con.execute('SELECT c.code, r.region FROM cc c JOIN reg r ON r.iso3 = c.iso3').fetchall())
    stats = {}
    for reg, code, cif_fob, prefixes in rows:
        tot_path = os.path.join(floor_dir, f'M_{code}', f'M_{code}_TOTAL.json')
        # Partner code 0 = World. The total row tells how the importer values its imports (CIF or FOB).
        tot_rows = [d for d in json.load(open(tot_path))['data'] if int(d['partnerCode']) == 0]
        total = sum(float(d['primaryValue'] or 0) for d in tot_rows)
        # how the importer reports its imports (S07-H26v): Comtrade fills cifvalue for a CIF reporter and fobvalue for an FOB one
        basis = ('CIF' if any(d.get('cifvalue') is not None for d in tot_rows) and all(d.get('fobvalue') is None for d in tot_rows)
                 else 'FOB' if any(d.get('fobvalue') is not None for d in tot_rows) and all(d.get('cifvalue') is None for d in tot_rows)
                 else 'unclear')
        acc = defaultdict(float)
        own = unmapped = chapters = 0.0
        # Read each HS2 chapter file; check every row is this reporter's base-year imports of that chapter.
        for ch in range(1, 100):
            hs2 = f'{ch:02d}'
            path = os.path.join(floor_dir, f'M_{code}', f'M_{code}_{hs2}.json')
            if not os.path.exists(path):
                continue
            for d in json.load(open(path))['data']:
                if (str(d['cmdCode']).zfill(2) != hs2 or d['flowCode'] != 'M' or int(d['reporterCode']) != int(code)
                        or str(d.get('period')) != str(YEAR)):
                    raise SystemExit(f'{path}: unexpected row {d}')
                pc = int(d['partnerCode'])
                # USD -> thousand USD on the FOB basis: value / cif_fob / 1000.
                v = float(d['primaryValue'] or 0) / cif_fob / 1000.0
                # World rows are summed for the chapter total only.
                if pc == 0:
                    chapters += v
                    continue
                if hs2 in prefixes:
                    continue
                pr = pmap.get(pc)
                if pr is None:
                    unmapped += v
                elif pr == reg:
                    own += v
                else:
                    acc[(pr, hs2)] += v
        con.executemany('INSERT INTO floor_m VALUES (?, ?, ?, ?)', [(reg, p, h, v) for (p, h), v in sorted(acc.items())])
        stats[reg] = dict(total=total / cif_fob / 1000.0, chapters=chapters, own=own, unmapped=unmapped, kept=sum(acc.values()),
                          reported_basis=basis, cif_fob=cif_fob)
    return stats


def importer_floor(con, rows, excluded, partner_cap=None):
    """Beta v5 B (choice importer_floor; GTAP 7 ch.9A pp.9A-1 to 9A-3, choose the more reliable report; the mirror of the P18
    transit cap): for each listed importer, its BACI imports from other regions outside the excluded prefixes are raised to
    its own customs total of those lines (table floor_m, FOB basis) where they fall short. The shortfall goes to the partner x
    HS2 cells where the importer reports more than BACI holds, each cell's gap scaled by one factor so the total lands on the
    customs figure; inside a cell, by the cell's HS6 values, else by the importer's HS6 imports of that chapter, else by the
    partner's HS6 exports of the chapter (new rows, no tonnes). The exporter's mirror figure rises with it. rows: [region];
    excluded: {region: [prefixes]}. Returns [dict(region, before, target, added, factor, unplaced, capped, capped_by)] in
    thousand USD.

    partner_cap (choice importer_floor_partner_cap): {partner region: own customs total exports, thousand USD}. A listed
    partner's top-up is scaled down so its goods exports (all lines, to every other region, at this step) stay at most that
    total; the value cut (capped) is not moved to other partners, so the importer lands below its target by it."""
    out = []
    for reg in rows:
        prefixes = excluded[reg]
        excl = ' OR '.join(f"f.hs6 LIKE '{p}%'" for p in prefixes) or 'FALSE'
        # before: BACI imports outside the excluded lines; target: own customs imports (floor_m); need = target - before.
        before = con.execute(f"""
            SELECT COALESCE(SUM(f.value), 0) FROM flows f
            WHERE f.importer = ? AND f.exporter <> ? AND f.value > 0 AND NOT ({excl})
        """, [reg, reg]).fetchone()[0]
        target = con.execute('SELECT COALESCE(SUM(value), 0) FROM floor_m WHERE region = ?', [reg]).fetchone()[0]
        need = target - before
        rec = dict(region=reg, before=before, target=target, added=0.0, factor=0.0, unplaced=0.0, capped=0.0, capped_by=[])
        if need <= 0:
            out.append(rec)
            continue
        # fl_b: BACI imports by partner x HS2; fl_gap: cells where own customs is above BACI and the gap.
        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE fl_b AS
            SELECT f.exporter AS partner, substr(f.hs6, 1, 2) AS hs2, SUM(f.value) AS v FROM flows f
            WHERE f.importer = '{reg}' AND f.exporter <> '{reg}' AND f.value > 0 AND NOT ({excl}) GROUP BY 1, 2
        """)
        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE fl_gap AS
            SELECT m.partner, m.hs2, m.value - COALESCE(b.v, 0) AS gap, COALESCE(b.v, 0) AS baci
            FROM floor_m m LEFT JOIN fl_b b USING (partner, hs2)
            WHERE m.region = '{reg}' AND m.value > COALESCE(b.v, 0)
        """)
        # One factor for all gaps so the total added equals the need: fct = min(1, need / sum of gaps).
        gsum = con.execute('SELECT COALESCE(SUM(gap), 0) FROM fl_gap').fetchone()[0]
        fct = min(1.0, need / gsum) if gsum > 0 else 0.0
        # HS6 weights per (partner, hs2): the cell's own lines, else the importer's lines of the chapter, else the partner's
        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE fl_w AS
            WITH own AS (
                SELECT g.partner, g.hs2, f.hs6, f.value AS w FROM fl_gap g
                JOIN flows f ON f.exporter = g.partner AND f.importer = '{reg}' AND substr(f.hs6, 1, 2) = g.hs2 AND f.value > 0
                WHERE g.baci > 0
            ),
            imp AS (
                SELECT g.partner, g.hs2, f.hs6, SUM(f.value) AS w FROM fl_gap g
                JOIN flows f ON f.importer = '{reg}' AND f.exporter <> '{reg}' AND substr(f.hs6, 1, 2) = g.hs2 AND f.value > 0
                WHERE g.baci <= 0 GROUP BY 1, 2, 3
            ),
            ex AS (
                SELECT g.partner, g.hs2, f.hs6, SUM(f.value) AS w FROM fl_gap g
                JOIN flows f ON f.exporter = g.partner AND substr(f.hs6, 1, 2) = g.hs2 AND f.value > 0
                WHERE g.baci <= 0 AND NOT EXISTS (SELECT 1 FROM imp i WHERE i.partner = g.partner AND i.hs2 = g.hs2)
                GROUP BY 1, 2, 3
            ),
            w AS (SELECT * FROM own UNION ALL SELECT * FROM imp UNION ALL SELECT * FROM ex)
            SELECT w.partner, w.hs2, w.hs6, w.w / SUM(w.w) OVER (PARTITION BY w.partner, w.hs2) AS share
            FROM w
        """)
        # Partner caps: a partner's top-up is scaled by room / add so its goods exports stay at most its own total.
        con.execute('CREATE OR REPLACE TEMP TABLE fl_cap(partner VARCHAR, scale DOUBLE)')
        capped, capped_by = 0.0, []
        if partner_cap:
            adds = con.execute('SELECT partner, SUM(gap) FROM fl_gap GROUP BY 1').fetchall()
            for partner, gap in adds:
                cap = partner_cap.get(partner)
                add = gap * fct
                if cap is None or add <= 0:
                    continue
                x_now = con.execute('SELECT COALESCE(SUM(value), 0) FROM flows WHERE exporter = ? AND importer <> ? AND value > 0',
                                    [partner, partner]).fetchone()[0]
                room = max(cap - x_now, 0.0)
                if room < add:
                    con.execute('INSERT INTO fl_cap VALUES (?, ?)', [partner, room / add])
                    capped += add - room
                    capped_by.append((partner, x_now, cap, add, room))
        # fl_add: added value per partner x HS6 = gap x fct x HS6 share x partner scale.
        con.execute(f"""
            CREATE OR REPLACE TEMP TABLE fl_add AS
            SELECT w.partner, w.hs6, g.gap * {fct!r} * w.share * COALESCE(c.scale, 1.0) AS add
            FROM fl_w w JOIN fl_gap g USING (partner, hs2) LEFT JOIN fl_cap c USING (partner)
        """)
        added = con.execute('SELECT COALESCE(SUM(add), 0) FROM fl_add').fetchone()[0]
        # Raise existing cells (quantities scaled in proportion), then insert new cells (no quantity).
        con.execute(f"""
            UPDATE flows SET value = flows.value + a.add,
                             qty = CASE WHEN flows.value > 0 THEN flows.qty * (flows.value + a.add) / flows.value ELSE flows.qty END
            FROM fl_add a WHERE flows.exporter = a.partner AND flows.importer = '{reg}' AND flows.hs6 = a.hs6
        """)
        con.execute(f"""
            INSERT INTO flows (exporter, importer, hs6, value, qty, qty_ok)
            SELECT a.partner, '{reg}', a.hs6, a.add, NULL, FALSE FROM fl_add a
            WHERE NOT EXISTS (SELECT 1 FROM flows f WHERE f.exporter = a.partner AND f.importer = '{reg}' AND f.hs6 = a.hs6)
        """)
        # with partner caps: each partner that received a top-up, with its goods exports after it and its cap (S07-H27)
        topped = []
        if partner_cap:
            for partner, add in con.execute('SELECT partner, SUM(add) FROM fl_add GROUP BY 1 HAVING SUM(add) > 0').fetchall():
                if partner in partner_cap:
                    x_after = con.execute('SELECT COALESCE(SUM(value), 0) FROM flows WHERE exporter = ? AND importer <> ? AND value > 0',
                                          [partner, partner]).fetchone()[0]
                    topped.append((partner, x_after, partner_cap[partner], add))
        for t in ('fl_b', 'fl_gap', 'fl_w', 'fl_add', 'fl_cap'):
            con.execute(f'DROP TABLE {t}')
        # unplaced = value the factor wanted but no HS6 weight could hold, after the partner caps.
        rec.update(added=added, factor=fct, unplaced=gsum * fct - capped - added, capped=capped, capped_by=capped_by, topped=topped)
        out.append(rec)
    return out


def load_partner_caps(con, path, composite_regions):
    """Beta v5 B follow-up (choice importer_floor_partner_cap): {region: total exports, thousand USD} from UN Comtrade 2022
    total exports to World as each reporter records them (FOB; path: comtrade_X_TOTAL_2022.json). Reporter codes map to
    regions through BACI's country codes (table cc; 490 is S19, TWN) and table reg; composite regions are left out, since
    one member's total is not the region's. Returns (caps, left) where left lists the unmapped or composite reporters."""
    # Comtrade reporter code -> region via BACI country codes. USD / 1000 = thousand USD.
    pmap = dict(con.execute('SELECT c.code, r.region FROM cc c JOIN reg r ON r.iso3 = c.iso3').fetchall())
    caps, left = {}, []
    for d in json.load(open(path))['data']:
        if (str(d['cmdCode']) != 'TOTAL' or d['flowCode'] != 'X' or int(d['partnerCode']) != 0
                or str(d.get('period')) != str(YEAR)):
            raise SystemExit(f'{path}: unexpected row {d}')
        code = int(d['reporterCode'])
        reg = pmap.get(code)
        if reg is None or reg in composite_regions:
            left.append((code, reg or '?'))
            continue
        if reg in caps:
            raise SystemExit(f'{path}: two reporters map to {reg}')
        caps[reg] = float(d['primaryValue'] or 0) / 1000.0
    return caps, left


def read_floor_rows(path, regions):
    """config/s07/importer_floors.csv -> [(region, Comtrade code, cif_fob, [prefixes])]; stop on a blank attribution, an
    unknown region or a CIF/FOB ratio outside [1, 1.3)."""
    with open(path, newline='') as fh:
        rd = csv.DictReader(fh)
        if not D.header_ok(rd.fieldnames, IMPORTER_FLOOR_COLUMNS):
            raise SystemExit(f'{path}: columns {rd.fieldnames} are not {IMPORTER_FLOOR_COLUMNS}')
        rows = list(rd)
    out = []
    for r in rows:
        # Row rules: every required column filled, a known region, 1 <= cif_fob < 1.3, a numeric
        # reporter code and exclusions given as whole HS2 chapters.
        if (any(not r[c].strip() for c in D.required(IMPORTER_FLOOR_COLUMNS, r)) or r['region'] not in regions
                or not 1.0 <= float(r['cif_fob']) < 1.3 or not r['reporter_code'].isdigit()
                or any(len(x) != 2 for x in r['excluded_hs_prefixes'].split(';') if x)):
            raise SystemExit(f'{path}: bad row {r}')    # the Comtrade side is by HS2, so exclusions are whole chapters
        out.append((r['region'], int(r['reporter_code']), float(r['cif_fob']), [x for x in r['excluded_hs_prefixes'].split(';') if x]))
    return out


def gold_reexport(con, rows, usd_per_kg):
    """Beta v4 P39 (choice gold_reexport; labelled departure, in the style of P26): for each listed region, its BACI exports on
    the listed HS prefix above its recorded imports on that prefix plus its own mine output (kg x usd_per_kg) are taken as
    re-exports of unrecorded dore. They leave the region's exports to every destination but the origin in one proportion and
    go to the same destination and HS line from the origin (value and tonnes). The region's imports are not changed (the
    dore was never recorded). rows: [(region, prefix, mine kg, origin)]. Returns [dict(region, origin, exports, imports,
    mine, moved, factor)] in thousand USD."""
    out = []
    # For each row: x = the region's exports on the prefix, xo = its exports to the origin,
    # m = its imports on the prefix, mine = mine output in thousand USD (kg x USD per kg / 1000).
    # moved = min(max(x - m - mine, 0), x - xo); its exports to all destinations but the origin
    # are scaled by k = (base - moved) / base, and the removed part is added to origin -> destination.
    for reg, prefix, kg, origin in rows:
        like = f"hs6 LIKE '{prefix}%'"
        x, xo, m = con.execute(f"""
            SELECT COALESCE(SUM(value) FILTER (WHERE exporter = ?), 0),
                   COALESCE(SUM(value) FILTER (WHERE exporter = ? AND importer = ?), 0),
                   COALESCE(SUM(value) FILTER (WHERE importer = ?), 0)
            FROM flows WHERE {like} AND value > 0
        """, [reg, reg, origin, reg]).fetchone()
        mine = float(kg) * float(usd_per_kg) / 1000.0
        base = x - xo                                   # exports that can move (not those to the origin itself)
        moved = min(max(x - m - mine, 0.0), base)
        k = (base - moved) / base if base > 0 else 1.0
        if moved > 0:
            con.execute(f"""
                CREATE OR REPLACE TEMP TABLE gold_mv AS
                SELECT importer, hs6, value * {1.0 - k!r} AS v, COALESCE(qty, 0) * {1.0 - k!r} AS q
                FROM flows WHERE exporter = ? AND importer <> ? AND {like} AND value > 0
            """, [reg, origin])
            con.execute(f"UPDATE flows SET value = value * {k!r}, qty = qty * {k!r} WHERE exporter = ? AND importer <> ? AND {like} AND value > 0",
                        [reg, origin])
            con.execute("""
                UPDATE flows SET value = flows.value + g.v, qty = COALESCE(flows.qty, 0) + g.q
                FROM gold_mv g WHERE flows.exporter = ? AND flows.importer = g.importer AND flows.hs6 = g.hs6
            """, [origin])
            con.execute("""
                INSERT INTO flows (exporter, importer, hs6, value, qty, qty_ok)
                SELECT ?, g.importer, g.hs6, g.v, g.q, TRUE FROM gold_mv g
                WHERE NOT EXISTS (SELECT 1 FROM flows f WHERE f.exporter = ? AND f.importer = g.importer AND f.hs6 = g.hs6)
            """, [origin, origin])
            con.execute('DROP TABLE gold_mv')
        out.append(dict(region=reg, origin=origin, exports=x, imports=m, mine=mine, moved=moved, factor=k))
    return out


def metal_reexport(con, rows):
    """Beta v5 G (choice gold_reexport = METAL_RX; labelled departure: our application of GTAP 7 ch.9A pp.9A-1 to 9A-3, the
    more reliable report, P39 generalised). For each row, the region's BACI exports on the HS prefix are capped at
    ceiling = max(own customs exports, mine output + recorded imports), where own customs is the exporter's own Comtrade
    2022 export figure (0 where it does not report) and mine output is kg x the row's price (USD per kg). The excess leaves
    the region's exports to every destination but the origin in one proportion (value and tonnes) and, for a listed origin,
    goes to the same destination and HS line from the origin (as P39); with origin `drop` it is removed, so the importers'
    imports fall too (gold that the exporter's customs and national accounts never record). Rows run in file order.
    rows: [(region, prefix, mine kg, USD per kg, own customs kUSD, origin)]. Returns [dict(region, origin, prefix,
    exports, imports, mine, own, ceiling, moved, factor, after)] in thousand USD."""
    out = []
    # ceiling = max(own customs, mine + imports), or the official value alone for the
    # official keys; moved = min(max(x - ceiling, 0), x - xo); k as in gold_reexport.
    # With origin 'drop' the excess is removed (keep_dest '' means no destination is spared).
    for reg, prefix, kg, usd_kg, own, origin, own_key in rows:
        like = f"hs6 LIKE '{prefix}%'"
        keep_dest = origin if origin != 'drop' else ''
        x, xo, m = con.execute(f"""
            SELECT COALESCE(SUM(value) FILTER (WHERE exporter = ?), 0),
                   COALESCE(SUM(value) FILTER (WHERE exporter = ? AND importer = ?), 0),
                   COALESCE(SUM(value) FILTER (WHERE importer = ?), 0)
            FROM flows WHERE {like} AND value > 0
        """, [reg, reg, keep_dest, reg]).fetchone()
        mine = float(kg) * float(usd_kg) / 1000.0
        ceiling = max(float(own), mine + m)
        if own_key in METAL_OFFICIAL_KEYS:
            # 8 Dec 2026 (deep QA bug 5; GTAP 7 ch.9A: the more reliable report): capped at the exporter's own official
            # value; official_value_only keeps the tonnes (a CIF-like partner valuation of a real FOB volume)
            ceiling = float(own)
        value_only = own_key == 'official_value_only'
        base = x - xo
        moved = min(max(x - ceiling, 0.0), base)
        k = (base - moved) / base if base > 0 else 1.0
        if moved > 0:
            if origin != 'drop':
                con.execute(f"""
                    CREATE OR REPLACE TEMP TABLE metal_mv AS
                    SELECT importer, hs6, value * {1.0 - k!r} AS v, COALESCE(qty, 0) * {1.0 - k!r} AS q
                    FROM flows WHERE exporter = ? AND importer <> ? AND {like} AND value > 0
                """, [reg, origin])
            # official_value_only keeps the quantities (only the value is lowered).
            qset = '' if value_only else f', qty = qty * {k!r}'
            con.execute(f"UPDATE flows SET value = value * {k!r}{qset} WHERE exporter = ? AND importer <> ? AND {like} AND value > 0",
                        [reg, keep_dest])
            if origin != 'drop':
                con.execute("""
                    UPDATE flows SET value = flows.value + g.v, qty = COALESCE(flows.qty, 0) + g.q
                    FROM metal_mv g WHERE flows.exporter = ? AND flows.importer = g.importer AND flows.hs6 = g.hs6
                """, [origin])
                con.execute("""
                    INSERT INTO flows (exporter, importer, hs6, value, qty, qty_ok)
                    SELECT ?, g.importer, g.hs6, g.v, g.q, TRUE FROM metal_mv g
                    WHERE NOT EXISTS (SELECT 1 FROM flows f WHERE f.exporter = ? AND f.importer = g.importer AND f.hs6 = g.hs6)
                """, [origin, origin])
                con.execute('DROP TABLE metal_mv')
        after = con.execute(f'SELECT COALESCE(SUM(value), 0) FROM flows WHERE {like} AND value > 0 AND exporter = ?', [reg]).fetchone()[0]
        out.append(dict(region=reg, origin=origin, prefix=prefix, exports=x, imports=m, mine=mine, own=float(own), ceiling=ceiling,
                        moved=moved, factor=k, after=after))
    return out


# China twin Part B (choice hkg_rx_china_by_origin): Hong Kong re-exports to China rerouted onto origin -> CHN.
SPREAD_LOG = []                              # one row per spread_by_record call: booked, no_room, no_weight (thousand USD)


# Product spread of rerouted additions (15 Dec 2026; we 06:56Z: "the sectoral and regional composition of that trade
# is accurate, not just the total"; China twins report 15 Dec: spreading by the hub-deletion mix put CHN omf imports at 1.52
# of China's record, tre 1.36, mac 1.22, while e.g. MYS -> CHN electronics went to 43.2 vs China's record 32.3).
def record_room(con):
    """15 Dec 2026 (review M1 of the product-spread build): {(O, D): room} for every destination with its own customs record
    by partner and HS2 (table floor_m, FOB thousand USD: CHN and MEX), where room = sum over HS2 of max(D's record from O
    less what O -> D holds now, 0), energy and gold lines (EXPORTER_CAP_LINES) left out on both sides, exactly the room
    spread_by_record will find. Hub routing caps its wants at this room BEFORE sharing out an origin's pool, so pool money
    is not aimed at routes Part B (or an earlier hub) already filled and then dropped. Empty when floor_m is absent."""
    if con.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 'floor_m'").fetchone()[0] == 0:
        return {}
    excl = ' OR '.join(f"CAST(f.hs6 AS VARCHAR) LIKE '{p}%'" for p in EXPORTER_CAP_LINES)
    rows = con.execute(f"""
        WITH cur AS (SELECT f.exporter, f.importer, SUBSTR(CAST(f.hs6 AS VARCHAR), 1, 2) AS hs2, SUM(f.value) AS v
                     FROM flows f WHERE f.value > 0 AND f.importer IN (SELECT DISTINCT region FROM floor_m)
                     AND NOT ({excl}) GROUP BY 1, 2, 3)
        SELECT m.partner, m.region, SUM(GREATEST(m.value - COALESCE(c.v, 0), 0))
        FROM floor_m m LEFT JOIN cur c ON c.exporter = m.partner AND c.importer = m.region AND c.hs2 = m.hs2
        GROUP BY 1, 2""").fetchall()
    return {(o, d): float(r) for o, d, r in rows}


def spread_by_record(con, adds, del_sql):
    """adds: [(hub, origin, dest, amount)] thousand USD; del_sql: a SELECT giving (hub, exporter, hs6, del), the deletions the
    additions come out of. Writes table spread_add(exporter, importer, hs6, v) and returns (booked, dropped) thousand USD.
    Step 1, HS2 mix of each addition. Destination with its own customs record by partner and HS2 (table floor_m, FOB basis,
    the importer-floor file: CHN and MEX): the addition fills, HS2 by HS2, the room between that record and what O -> D
    already holds, shared in proportion to the room; whatever exceeds the total room is DROPPED, never booked above the
    destination's own record (GTAP 7 ch.9A: the more reliable report bounds the pair). Other destinations: the existing O -> D
    HS2 mix (what O is known to sell to D), else the deletion mix. Step 2, HS6 within each HS2: O's deletions at that hub in
    the HS2, else O -> D's own HS6 mix there, else O's exports to all partners there. Energy and gold lines
    (EXPORTER_CAP_LINES) are left out of every mix, as in the other exporter caps."""
    excl = ' OR '.join(f"hs6 LIKE '{p}%'" for p in EXPORTER_CAP_LINES)
    con.execute(f"CREATE OR REPLACE TEMP TABLE sp_del AS SELECT hub, exporter, CAST(hs6 AS VARCHAR) AS hs6, del FROM ({del_sql}) "
                f"WHERE del > 0 AND NOT ({excl})")
    pairs = sorted({(o, d) for _h, o, d, a in adds if a > 0})
    con.execute('CREATE OR REPLACE TEMP TABLE sp_pairs(exporter VARCHAR, importer VARCHAR)')
    if pairs:
        con.executemany('INSERT INTO sp_pairs VALUES (?, ?)', pairs)
    cur2 = defaultdict(dict)                 # (O, D) -> {hs2: value now on O -> D}
    for o, d, h2, v in con.execute(f"""SELECT f.exporter, f.importer, SUBSTR(CAST(f.hs6 AS VARCHAR), 1, 2), SUM(f.value)
                                       FROM flows f JOIN sp_pairs p ON p.exporter = f.exporter AND p.importer = f.importer
                                       WHERE f.value > 0 AND NOT ({excl.replace('hs6', 'CAST(f.hs6 AS VARCHAR)')}) GROUP BY 1, 2, 3""").fetchall():
        cur2[(o, d)][h2] = float(v)
    rec = defaultdict(dict)                  # (O, D) -> {hs2: D's own record from O, FOB}
    has_floor = con.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 'floor_m'").fetchone()[0] > 0
    rec_dest = set()
    if has_floor:
        for d, o, h2, v in con.execute('SELECT region, partner, hs2, value FROM floor_m').fetchall():
            rec[(o, d)][h2] = float(v); rec_dest.add(d)
    del2 = defaultdict(dict)
    for h, o, h2, v in con.execute('SELECT hub, exporter, SUBSTR(hs6, 1, 2), SUM(del) FROM sp_del GROUP BY 1, 2, 3').fetchall():
        del2[(h, o)][h2] = float(v)
    alloc, dropped = [], 0.0                 # alloc rows (hub, O, D, hs2, v)
    # used: room already taken on (O, D, hs2) by an earlier addition in the SAME call. Today every call holds at most one
    # addition per (O, D) (Part B: one per origin; hub routing: one call per hub, and book_spread refreshes the flows
    # between calls), so it stays 0; it matters only if rows of several hubs are ever passed in one call (independent review 15 Dec).
    used = defaultdict(float)
    for h, o, d, a in sorted(adds):
        if a <= 0:
            continue
        if d in rec_dest:
            room = {h2: max(r - cur2[(o, d)].get(h2, 0.0) - used[(o, d, h2)], 0.0) for h2, r in rec[(o, d)].items()}
            tot = sum(room.values())
            take = min(a, tot)
            dropped += a - take
            for h2, r in room.items():
                if r > 0 and take > 0:
                    v = take * r / tot
                    alloc.append((h, o, d, h2, v)); used[(o, d, h2)] += v
            continue
        mix = cur2.get((o, d)) or del2.get((h, o)) or {}
        tot = sum(mix.values())
        if tot <= 0:
            dropped += a
            continue
        for h2, m in mix.items():
            alloc.append((h, o, d, h2, a * m / tot))
    con.execute('CREATE OR REPLACE TEMP TABLE sp_alloc(hub VARCHAR, exporter VARCHAR, importer VARCHAR, hs2 VARCHAR, v DOUBLE)')
    if alloc:
        con.executemany('INSERT INTO sp_alloc VALUES (?, ?, ?, ?, ?)', alloc)
    # HS6 weights, first source found per (hub, O, D, hs2): deletions, then O -> D's own HS6 mix, then O's exports to all.
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE sp_w AS
        WITH dw AS (SELECT a.hub, a.exporter, a.importer, a.hs2, d.hs6, d.del AS w, 1 AS src
                    FROM sp_alloc a JOIN sp_del d ON d.hub = a.hub AND d.exporter = a.exporter AND SUBSTR(d.hs6, 1, 2) = a.hs2),
             pw AS (SELECT a.hub, a.exporter, a.importer, a.hs2, CAST(f.hs6 AS VARCHAR) AS hs6, f.value AS w, 2 AS src
                    FROM sp_alloc a JOIN flows f ON f.exporter = a.exporter AND f.importer = a.importer
                         AND SUBSTR(CAST(f.hs6 AS VARCHAR), 1, 2) = a.hs2
                    WHERE f.value > 0 AND NOT ({excl.replace('hs6', 'CAST(f.hs6 AS VARCHAR)')})),
             ow AS (SELECT a.hub, a.exporter, a.importer, a.hs2, CAST(f.hs6 AS VARCHAR) AS hs6, SUM(f.value) AS w, 3 AS src
                    FROM sp_alloc a JOIN flows f ON f.exporter = a.exporter AND SUBSTR(CAST(f.hs6 AS VARCHAR), 1, 2) = a.hs2
                    WHERE f.value > 0 AND f.importer <> f.exporter AND NOT ({excl.replace('hs6', 'CAST(f.hs6 AS VARCHAR)')})
                    GROUP BY 1, 2, 3, 4, 5),
             allw AS (SELECT * FROM dw UNION ALL SELECT * FROM pw UNION ALL SELECT * FROM ow),
             best AS (SELECT hub, exporter, importer, hs2, MIN(src) AS src FROM allw GROUP BY 1, 2, 3, 4)
        SELECT w.* FROM allw w JOIN best b USING (hub, exporter, importer, hs2) WHERE w.src = b.src
    """)
    con.execute("""
        CREATE OR REPLACE TEMP TABLE spread_add AS
        SELECT a.exporter, a.importer, w.hs6, SUM(a.v * w.w / t.wt) AS v
        FROM sp_alloc a
        JOIN sp_w w USING (hub, exporter, importer, hs2)
        JOIN (SELECT hub, exporter, importer, hs2, SUM(w) AS wt FROM sp_w GROUP BY 1, 2, 3, 4) t USING (hub, exporter, importer, hs2)
        GROUP BY 1, 2, 3
    """)
    booked = float(con.execute('SELECT COALESCE(SUM(v), 0) FROM spread_add').fetchone()[0])
    no_w = float(con.execute("""SELECT COALESCE(SUM(a.v), 0) FROM sp_alloc a
                                WHERE NOT EXISTS (SELECT 1 FROM sp_w w WHERE w.hub = a.hub AND w.exporter = a.exporter
                                                  AND w.importer = a.importer AND w.hs2 = a.hs2)""").fetchone()[0])
    for t in ('sp_del', 'sp_pairs', 'sp_alloc', 'sp_w'):
        con.execute(f'DROP TABLE IF EXISTS {t}')
    # independent review 15 Dec (should-fix 8): the two kinds of drop, apart, for the callers' logs (the return keeps its two values
    # so callers on both branches are unchanged).
    SPREAD_LOG.append(dict(no_room=dropped, no_weight=no_w, booked=booked))
    return booked, dropped + no_w


def book_spread(con):
    """Adds table spread_add(exporter, importer, hs6, v) onto flows (new cells inserted; quantities dropped as in the hub steps)."""
    con.execute("""UPDATE flows SET value = flows.value + g.v, qty = NULL, qty_ok = FALSE
                   FROM spread_add g WHERE flows.exporter = g.exporter AND flows.importer = g.importer AND CAST(flows.hs6 AS VARCHAR) = g.hs6""")
    con.execute("""INSERT INTO flows (exporter, importer, hs6, value, qty, qty_ok)
                   SELECT g.exporter, g.importer, g.hs6, g.v, NULL, FALSE FROM spread_add g
                   WHERE NOT EXISTS (SELECT 1 FROM flows f WHERE f.exporter = g.exporter AND f.importer = g.importer
                                     AND CAST(f.hs6 AS VARCHAR) = g.hs6)""")
    con.execute('DROP TABLE IF EXISTS spread_add')


def hkg_rx_china(con, raw, usd_hkd, iso2, iso_to_region, chn_target=None, excl_prefixes=(), chn_rec=None):
    """12 Dec 2026 (choice hkg_rx_china_by_origin; see HK_RX_CHN). Needs tables hk_chn_pre, hk_chn_post (each origin's
    flows into CHN before and after the HKG hub step) and hk_deleted (exporter, hs6, del: the HKG retained-import step's
    deletions). wanted(O) = C&SD re-exports O -> HK -> CN (rx_od, HK$ thousand / usd_hkd, re-export value) less the HKG
    step's move into O -> CHN; added(O) = min(wanted, deleted(O)), spread over O's HS6 as its deletions; then every
    addition scaled by one factor so CHN's imports end at most chn_target (thousand USD; None = no cap). Returns totals
    and rows by origin, thousand USD.

    Fix 12 Dec 2026 (first twin run added nothing): the cap compares like with like. chn_target is the importer floor's
    customs target, which leaves out the floor's excluded lines (energy, which S11 rebuilds, and precious metals), so
    CHN's imports before the move (chn0) and the additions that count against the cap are both measured outside those
    same excl_prefixes. Additions on excluded lines are still made; they just do not count against the cap.

    Fix 12 Dec 2026 (twin QA, Taiwan): chn_rec = {origin region: China's own customs imports from it, FOB thousand USD}.
    An origin's addition is also capped at the room between that record and its flow into CHN before the move, so
    no origin -> CHN flow ends above what China itself records (v5.6c had TWN -> CHN at 283 bn against China's 232 bn
    FOB, because the import floor had already lifted the route to China's record before the move)."""
    rx = defaultdict(float)
    for r in json.load(open(os.path.join(raw, 'hk', 'rx_od.json'))):
        if r.get('unitEN', "HK$ '000") != "HK$ '000" or str(r.get('period')) != f'{YEAR}':
            raise SystemExit('unexpected unit or period in rx_od.json')
        if r.get('cc') != 'CN' or r.get('co') in RI.HK_NOT_ECONOMY or r.get('co') not in iso2:
            continue
        o = iso_to_region.get(iso2[r['co']], '')
        if o and o not in ('CHN', 'HKG'):
            rx[o] += RI._num(r['figure']) / usd_hkd
    pre = {e: float(v) for e, v in con.execute('SELECT exporter, v FROM hk_chn_pre').fetchall()}
    post = {e: float(v) for e, v in con.execute('SELECT exporter, v FROM hk_chn_post').fetchall()}
    dele = {e: float(v) for e, v in con.execute('SELECT exporter, SUM(del) FROM hk_deleted GROUP BY 1').fetchall()}
    # cur[o]: origin o's flows into CHN now (all lines, thousand USD), for the room under China's own record
    cur = {e: float(v) for e, v in con.execute(
        "SELECT exporter, SUM(value) FROM flows WHERE importer = 'CHN' AND value > 0 GROUP BY 1").fetchall()}
    rows, add = [], {}
    for o in sorted(rx):
        moved = max(post.get(o, 0.0) - pre.get(o, 0.0), 0.0)
        want = max(rx[o] - moved, 0.0)
        a = min(want, max(dele.get(o, 0.0), 0.0))
        # room under China's own record of imports from o (no cap when China's record of o is not available)
        room = max(chn_rec[o] - cur.get(o, 0.0), 0.0) if chn_rec and o in chn_rec else float('inf')
        a = min(a, room)
        rows.append(dict(origin=o, rx_cn=rx[o], moved_by_hub=moved, wanted=want, deleted=dele.get(o, 0.0),
                         chn_record=(chn_rec or {}).get(o, float('nan')), room=room, added=a))
        if a > 0:
            add[o] = a
    # excl: SQL test for the floor's excluded HS prefixes (energy, precious metals); FALSE when none are given
    excl = ' OR '.join(f"hs6 LIKE '{p}%'" for p in excl_prefixes) or 'FALSE'
    # chn0: CHN imports from other regions outside the excluded lines, as the floor measures them (thousand USD)
    chn0 = float(con.execute(f"SELECT COALESCE(SUM(value), 0) FROM flows WHERE importer = 'CHN' AND exporter <> 'CHN' "
                             f"AND value > 0 AND NOT ({excl})").fetchone()[0])
    # ne_share[o]: share of origin o's retained-import deletions outside the excluded lines (the part that counts)
    # (hs6 is read as six-digit text here, whatever its column type, so the prefix test matches the floor's)
    excl_d = excl.replace('hs6 LIKE', "LPAD(CAST(hs6 AS VARCHAR), 6, '0') LIKE")
    ne_share = {e: (float(n or 0.0) / float(t) if t else 0.0) for e, n, t in con.execute(
        f"SELECT exporter, SUM(del) FILTER (WHERE NOT ({excl_d})), SUM(del) FROM hk_deleted WHERE del > 0 GROUP BY 1").fetchall()}
    tot = sum(a * ne_share.get(o, 0.0) for o, a in add.items())   # additions that count against the floor target
    # (15 Dec 2026: spread_by_record leaves energy and gold out of the spread, so ne_share now only matters when an
    # origin's deletions are all on those lines; kept so the cap measure matches the floor's.)
    # one factor on every addition so CHN's imports outside the excluded lines stay at most its customs floor target
    k = 1.0 if chn_target is None or tot <= 0 else max(0.0, min(1.0, (chn_target - chn0) / tot))
    # 15 Dec 2026: the addition a x k is spread by spread_by_record (HS2 room against China's own record by origin, then
    # HS6 by the origin's deletions), not by the deletion mix alone; what finds no room under China's record is dropped.
    _bk, _dr = spread_by_record(con, [('HKG', o, 'CHN', a * k) for o, a in add.items()],
                                'SELECT \'HKG\' AS hub, exporter, CAST(hs6 AS VARCHAR) AS hs6, del FROM hk_deleted')
    got = dict(con.execute('SELECT exporter, SUM(v) FROM spread_add GROUP BY 1').fetchall())
    book_spread(con)
    for r in rows:
        r['added'] = float(got.get(r['origin'], 0.0))   # what was booked after the HS2 room test
    chn1 = float(con.execute(f"SELECT COALESCE(SUM(value), 0) FROM flows WHERE importer = 'CHN' AND exporter <> 'CHN' "
                             f"AND value > 0 AND NOT ({excl})").fetchone()[0])   # same measure as chn0
    for t in ('hk_chn_pre', 'hk_chn_post', 'hk_deleted', 'hk_add'):
        con.execute(f'DROP TABLE IF EXISTS {t}')
    return dict(rows=rows, wanted=sum(r['wanted'] for r in rows), capped_ri=sum(min(r['wanted'], max(r['deleted'], 0.0)) for r in rows),
                capped_rec=sum(min(r['wanted'], max(r['deleted'], 0.0)) - min(r['wanted'], max(r['deleted'], 0.0), r['room'])
                               for r in rows),
                added=sum(r['added'] for r in rows), scale=k, chn_before=chn0, chn_after=chn1, chn_target=chn_target,
                dropped_no_room=_dr)




# Hub-pool consistency (choice hub_pool_consistency), the same rule for every exporter.
def hub_pool_consistency(con, own_x, hub_m, hubs=HUB_POOL_HUBS, min_share=HUB_POOL_MIN_SHARE, excl_lines=EXPORTER_CAP_LINES):
    """12 Dec 2026 (China twins; we approved 12 Dec 08:31Z). own_x = {exporter: {importer: its own recorded exports,
    thousand USD FOB}} (UN Comtrade, all goods). For each exporter e, on the flows as they stand (thousand USD FOB):
      pool   = what e's own records send to the hubs and our flows no longer carry there (deleted as re-exports),
               summed over HKG, SGP and NLD; on each hub route e's record counts only as far as the hub's own import
               record confirms it (hub_m = {exporter: {hub: hub's record of imports from it, thousand USD FOB}}), so
               shipments only one side records (traders' invoicing, missing records) do not make a pool;
      claims = over every other partner, how far our flow (the importer's origin-based record, as BACI and the
               reliability pick keep it) is above e's own record of that route.
    The goods in the pool end up with the claiming importers. When claims exceed the pool, the difference is counted
    twice. The rule acts only when (a) the pool is at least min_share of e's own total, (b) claims exceed the pool and
    (c) e's total exports are above its own total. It then cuts min(claims - pool, total - own total, pool), shared over the
    claiming routes in proportion to their claims, on lines outside excl_lines (energy and gold keep their values, as
    in the other exporter caps). An exporter never ends below its own total. Basis: GTAP 7 ch.9A p.9A-1 (indirect
    trade is not permitted) and p.9A-10 (China, Hong Kong and partners made consistent, flows between the reports).
    Returns dict(exporters=[...], routes=[...])."""
    excl = '(' + ' OR '.join(f"CAST(hs6 AS VARCHAR) LIKE '{p}%'" for p in excl_lines) + ')'
    # ours[e][i]: all lines; ok[e][i]: the lines the rule may cut (thousand USD)
    ours, ok = defaultdict(dict), defaultdict(dict)
    for e, i, v, w in con.execute(f"SELECT exporter, importer, SUM(value), SUM(value) FILTER (WHERE NOT {excl}) "
                                  "FROM flows WHERE value > 0 GROUP BY 1, 2").fetchall():
        ours[e][i], ok[e][i] = float(v), float(w or 0.0)
    out_e, out_r = [], []
    for e in sorted(own_x):
        own = own_x[e]
        own_tot = sum(own.values())                   # the exporter's own total over the partners it reports
        tot = sum(ours[e].get(i, 0.0) for i in own)   # our flows over the same partners
        # pool: hub routes where our flows are below the exporter's own record (the deleted re-exported goods)
        # (each hub route: the smaller of e's record and the hub's own record, less what our flows carry there)
        pool = sum(max(min(own.get(h, 0.0), hub_m.get(e, {}).get(h, 0.0)) - ours[e].get(h, 0.0), 0.0)
                   for h in hubs if h != e)
        # claims: other routes where our flow (importer's origin-based record) is above the exporter's own record
        # (a claim is limited to the route's lines the rule may cut, so a route whose excess is energy or gold does not
        # get its other lines wiped out; 13 Dec 2026 fix after the independent review)
        claims = {i: min(ours[e].get(i, 0.0) - own[i], ok[e].get(i, 0.0)) for i in own if i not in hubs and i != e}
        claims = {i: c for i, c in claims.items() if c > 0}
        c_tot = sum(claims.values())
        if own_tot <= 0 or pool < min_share * own_tot or c_tot <= pool or tot <= own_tot:
            continue
        # never below the exporter's own total, and never more than the pool: only goods that went through a hub can
        # be counted twice (12 Dec run: without this bound, small exporters with thin own records, e.g. SUR with a
        # 0.01 bn pool, were cut by up to 1.7 bn for gaps that have nothing to do with hubs)
        cut = min(c_tot - pool, tot - own_tot, pool)
        for i, c in claims.items():
            ci = cut * c / c_tot                      # this route's share of the cut, by its claim
            base = ok[e].get(i, 0.0)
            f = max(1.0 - ci / base, 0.0) if base > 0 else 1.0
            con.execute(f'UPDATE flows SET value = value * ?, qty = qty * ? WHERE exporter = ? AND importer = ? AND NOT {excl}',
                        [f, f, e, i])
            out_r.append(dict(exporter=e, importer=i, ours=ours[e].get(i, 0.0), own=own[i], claim=c, cut=min(ci, base)))
        # the cut actually applied (sum over routes), which is what the report shows
        applied = sum(r['cut'] for r in out_r if r['exporter'] == e)
        out_e.append(dict(exporter=e, own_total=own_tot, ours_total=tot, pool=pool, claims=c_tot, cut=applied))
    return dict(exporters=out_e, routes=out_r)
# Choice hub_routed_exporter_record (14 Dec 2026; see HUB_ROUTED): hub-routed goods on exporter-record pairs put back on O -> D.
def hub_routed_exporter_record(con, raw, usd_hkd, iso2, iso_to_region, partb_rows, cif, bounds=REL.BOUNDS, rel_dir=None,
                               cc_codes=None):
    """Needs tables rel_fac (the pick, per ISO pair), hr_pre / hr_after_hkg / hr_after_sgp (pair totals before the hub steps,
    after HKG, after all three) and hr_deleted (hub, exporter, hs6, del: the retained-import deletions). partb_rows: Part B's
    rows (origin, added), already taken out of the HK pool. All values thousand USD. Returns totals and rows by pair."""
    # Exporter-record share of each region pair (value of ISO pairs where the pick took the exporter's record, in bounds)
    # and the importer-record excess on those pairs: sum over them of max(D's record / cif - O's record, 0).
    lo, hi = bounds
    # 16 Dec 2026 (release blocker, twins final report): D's own record from O, all ISO pairs D reports (FOB basis), for the
    # Hong Kong part's pair guard. v5.6c Macau: 5.3 bn of HK re-exports put back on O -> MAC took MAC's net exports from
    # -9.4 to -30.7% of GDP (WDI -0.8).
    imp_rec = {(e, i): float(v) for e, i, v in con.execute(f"""
        SELECT ge.region, gi.region, SUM(r.m / {cif!r}) FROM rel_fac r JOIN reg ge ON ge.iso3 = r.exp_iso JOIN reg gi ON gi.iso3 = r.imp_iso
        WHERE ge.region <> gi.region AND r.m > 0 GROUP BY 1, 2""").fetchall()}
    cur_pair = {(e, i): float(v) for e, i, v in con.execute(
        'SELECT exporter, importer, SUM(value) FROM flows WHERE value > 0 AND exporter <> importer GROUP BY 1, 2').fetchall()}
    pair = {}
    for e, i, tot, xs, gap in con.execute(f"""
        SELECT ge.region, gi.region, SUM(r.baci),
               SUM(CASE WHEN r.side = 'exporter' AND r.f BETWEEN {lo!r} AND {hi!r} THEN r.baci ELSE 0 END),
               SUM(CASE WHEN r.side = 'exporter' AND r.f BETWEEN {lo!r} AND {hi!r} THEN GREATEST(r.m / {cif!r} - r.x, 0) ELSE 0 END)
        FROM rel_fac r JOIN reg ge ON ge.iso3 = r.exp_iso JOIN reg gi ON gi.iso3 = r.imp_iso
        WHERE ge.region <> gi.region GROUP BY 1, 2
    """).fetchall():
        if tot and tot > 0:
            pair[(e, i)] = (float(xs) / float(tot), float(gap))
    snap = lambda t: {(e, i): float(v) for e, i, v in con.execute(f'SELECT exporter, importer, v FROM {t}').fetchall()}
    pre, ahk, ans = snap('hr_pre'), snap('hr_after_hkg'), snap('hr_after_sgp')
    # Energy and gold lines (EXPORTER_CAP_LINES) are left out of the pool and the HS6 spread, as in the other exporter
    # caps. 15 Dec 2026 twin run: with them in, Singapore's and Rotterdam's deletions of piped gas and fuel (consumed at
    # the hub, not re-exported) were spread onto routes such as IDN -> CHE gas (0 -> 10.7 USD m) and the S11 RAS then
    # raised them x35 to x76 (S11-Hscalegate FAIL: gas IDN->CHE 820, PER->CHE 182, pet USA->MWI 100 USD m).
    excl = ' OR '.join(f"hs6 LIKE '{p}%'" for p in EXPORTER_CAP_LINES)
    con.execute(f'DELETE FROM hr_deleted WHERE {excl}')
    pool = defaultdict(float)
    for hub, e, v in con.execute('SELECT hub, exporter, SUM(del) FROM hr_deleted GROUP BY 1, 2').fetchall():
        pool[(hub, e)] += float(v)
    for r in partb_rows:                     # Part B already used part of the HK pool
        pool[('HKG', r['origin'])] -= r.get('added', 0.0)
    # (1) Hong Kong: C&SD re-exports O -> HK -> D (rx_od, HK$ thousand / usd_hkd = thousand USD at re-export value).
    rx = defaultdict(float)
    for r in json.load(open(os.path.join(raw, 'hk', 'rx_od.json'))):
        if r.get('unitEN', "HK$ '000") != "HK$ '000" or str(r.get('period')) != f'{YEAR}':
            raise SystemExit('unexpected unit or period in rx_od.json')
        if r.get('co') in RI.HK_NOT_ECONOMY or r.get('cc') in RI.HK_NOT_ECONOMY or r.get('co') not in iso2 or r.get('cc') not in iso2:
            continue
        o, d = iso_to_region.get(iso2[r['co']], ''), iso_to_region.get(iso2[r['cc']], '')
        if o and d and o != d and 'HKG' not in (o, d) and d != 'CHN':     # O -> HK -> CHN is Part B
            rx[(o, d)] += RI._num(r['figure']) / usd_hkd
    # room under the destination's own HS2 record, measured now (after Part B was booked), for CHN and MEX (review M1)
    room = record_room(con)
    rows, adds = [], defaultdict(float)      # adds[(hub pool, O, D)]
    want_hk = defaultdict(dict)
    for (o, d), v in rx.items():
        w = pair.get((o, d), (0.0, 0.0))[0]
        moved = max(ahk.get((o, d), 0.0) - pre.get((o, d), 0.0), 0.0)
        want = max(v * w - moved, 0.0)
        if (o, d) in room:                   # destination with its own HS2 record (MEX): no more than the room left
            want = min(want, room[(o, d)])
        elif (o, d) in imp_rec:              # 16 Dec: no more than D's own record from O less what O -> D already holds
            want = min(want, max(imp_rec[(o, d)] - cur_pair.get((o, d), 0.0), 0.0))
        if want > 0:
            want_hk[o][d] = want
    wanted_hk = sum(sum(x.values()) for x in want_hk.values())
    for o, wd in want_hk.items():            # one factor per origin when its pool is short
        tot = sum(wd.values()); k = min(1.0, max(pool[('HKG', o)], 0.0) / tot) if tot > 0 else 0.0
        for d, v in wd.items():
            adds[('HKG', o, d)] = v * k
    # (2) Netherlands and Singapore: the importer-record gap on exporter-record pairs, less the NLD/SGP moves and (1).
    gap_ns = 0.0
    want_ns = defaultdict(dict)
    for (o, d), (w, gap) in pair.items():
        if gap <= 0 or d in ('NLD', 'SGP', 'HKG'):
            continue
        moved = max(ans.get((o, d), 0.0) - ahk.get((o, d), 0.0), 0.0)
        g = max(gap - moved - adds.get(('HKG', o, d), 0.0), 0.0)
        if (o, d) in room:                   # CHN, MEX: no more than the HS2 room left after Part B and the HK part (review M1)
            g = min(g, max(room[(o, d)] - adds.get(('HKG', o, d), 0.0), 0.0))
        if g > 0:
            want_ns[o][d] = g; gap_ns += g
    for o, wd in want_ns.items():
        avail = max(pool[('NLD', o)], 0.0) + max(pool[('SGP', o)], 0.0)
        tot = sum(wd.values()); k = min(1.0, avail / tot) if tot > 0 else 0.0
        sh = {h: max(pool[(h, o)], 0.0) / avail for h in ('NLD', 'SGP')} if avail > 0 else {}
        for d, v in wd.items():
            for h, s_ in sh.items():
                if s_ > 0:
                    adds[(h, o, d)] = v * k * s_
    # 16 Dec 2026 importer-total guard (release blocker, Macau 2022): for a single-country destination that reports its
    # imports, all additions into D together may lift D's imports to at most its own customs total (World, at the pick's
    # CIF/FOB factor); above that the additions into D are scaled down by one factor and the rest dropped. The pair guards
    # bound each route; this bounds their sum.
    tot_cut = {}
    if rel_dir:
        # cc_codes: {UN code: ISO3}, read in run_prep before the BACI staging tables (cc among them) are dropped
        # (16 Dec 2026: the table cc no longer exists by the time hub routing runs)
        code_of = {iso: c for c, iso in (cc_codes or {}).items()}
        isos = defaultdict(list)
        for iso, r in con.execute('SELECT iso3, region FROM reg').fetchall():
            isos[r].append(iso)
        cur_m = {i: float(v) for i, v in con.execute(
            'SELECT importer, SUM(value) FROM flows WHERE value > 0 AND exporter <> importer GROUP BY 1').fetchall()}
        for d in sorted({dd for (_h, _o, dd) in adds}):
            if len(isos.get(d, [])) != 1 or isos[d][0] not in code_of:
                continue
            fn = os.path.join(rel_dir, f'M_{code_of[isos[d][0]]}.json')
            if not os.path.exists(fn):
                continue
            w = [float(x.get('primaryValue') or 0) for x in json.load(open(fn)).get('data') or []
                 if int(x.get('partnerCode', -1)) == 0 and str(x.get('cmdCode')) == 'TOTAL']
            if not w:
                continue
            room_d = max(w[0] / 1000.0 / cif - cur_m.get(d, 0.0), 0.0)
            into = sum(a for (_h, _o, dd), a in adds.items() if dd == d)
            if into > room_d:
                k = room_d / into
                for key in [key for key in adds if key[2] == d]:
                    adds[key] *= k
                tot_cut[d] = into - room_d
    # Book: 15 Dec 2026, spread_by_record (HS2 room against the destination's own record where we hold it, CHN and MEX,
    # else the O -> D product mix; HS6 by O's deletions at that hub). rows carry what was booked per hub, O, D.
    add_rows = [(h, o, d, a) for (h, o, d), a in sorted(adds.items()) if a > 0]
    booked_by = {}
    for hub_ in ('HKG', 'NLD', 'SGP'):       # one hub at a time so each pair's booked value is known by hub
        sub = [r for r in add_rows if r[0] == hub_]
        if not sub:
            continue
        spread_by_record(con, sub, 'SELECT hub, exporter, hs6, del FROM hr_deleted')
        for o, d, v in con.execute('SELECT exporter, importer, SUM(v) FROM spread_add GROUP BY 1, 2').fetchall():
            booked_by[(hub_, o, d)] = float(v)
        book_spread(con)
    rows = [dict(hub=h, origin=o, dest=d, wanted=a, added=booked_by.get((h, o, d), 0.0)) for h, o, d, a in add_rows]
    for t in ('hr_pre', 'hr_after_hkg', 'hr_after_sgp', 'hr_deleted'):
        con.execute(f'DROP TABLE IF EXISTS {t}')
    return dict(rows=rows, wanted_hk=wanted_hk, added_hk=sum(r['added'] for r in rows if r['hub'] == 'HKG'),
                gap_ns=gap_ns, added_ns=sum(r['added'] for r in rows if r['hub'] != 'HKG'),
                # wanted after the pool share but not booked (no HS2 room or no HS6 weight), thousand USD
                dropped=sum(max(r['wanted'] - r['added'], 0.0) for r in rows), importer_total_cut=tot_cut)


# Goods-for-processing round trips (choice processing_roundtrip): both customs legs of a listed pair and HS prefix removed.
def processing_roundtrip(con, rows):
    """12 Dec 2026 (choice processing_roundtrip; BPM6 10.62-10.64, GTAP 12 ch.10B): for each (region, partner, prefix) the
    BACI flows region -> partner and partner -> region on the HS prefix are deleted (goods processed for a foreign owner
    and returned: no change of ownership, so neither leg is trade of the processing economy). rows: [(region, partner,
    prefix)]. Returns [dict(region, partner, prefix, out, back)] in thousand USD (the values removed)."""
    out = []
    for reg, partner, prefix in rows:
        like = f"hs6 LIKE '{prefix}%'"
        # out_v: region -> partner (the processed goods returned); back_v: partner -> region (the goods sent in)
        out_v, back_v = con.execute(f"""
            SELECT COALESCE(SUM(value) FILTER (WHERE exporter = ? AND importer = ?), 0),
                   COALESCE(SUM(value) FILTER (WHERE exporter = ? AND importer = ?), 0)
            FROM flows WHERE {like} AND value > 0
        """, [reg, partner, partner, reg]).fetchone()
        con.execute(f"DELETE FROM flows WHERE {like} AND ((exporter = ? AND importer = ?) OR (exporter = ? AND importer = ?))",
                    [reg, partner, partner, reg])
        out.append(dict(region=reg, partner=partner, prefix=prefix, out=float(out_v), back=float(back_v)))
    return out


# Exports to World by reporter, USD -> thousand USD, keyed by ISO3 through BACI codes.
def metal_own_customs(path, codes):
    """Comtrade 2022 exports to World by reporter (comtrade_X_<prefix>_2022.json) -> {iso3: kUSD}; codes: {UN code: iso3}
    (BACI's country codes)."""
    out = {}
    for d in json.load(open(path))['data']:
        if d.get('flowCode') != 'X' or int(d.get('partnerCode', -1)) != 0 or str(d.get('period')) != str(YEAR):
            raise SystemExit(f'{path}: unexpected row {d}')
        iso = codes.get(int(d['reporterCode']))
        if iso:
            out[iso] = out.get(iso, 0.0) + float(d['primaryValue'] or 0) / 1000.0
    return out


def read_metal_rows(path, regions):
    """config/s07/metal_reexport_2022.csv -> [(region, prefix, mine kg, price key, own_customs key, origin)]; stop on a blank
    source or attribution, an unknown region or origin, a price other than gold or none (none needs mine 0), or an
    own_customs other than comtrade or none."""
    with open(path, newline='') as fh:
        rd = csv.DictReader(fh)
        if not D.header_ok(rd.fieldnames, METAL_RX_COLUMNS):
            raise SystemExit(f'{path}: columns {rd.fieldnames} are not {METAL_RX_COLUMNS}')
        rows = list(rd)
    out = []
    for r in rows:
        # Row rules: filled source and attribution, known region, origin 'drop' or another known
        # region, mine output >= 0, a known price key (none needs mine 0), a known own_customs key
        # (official keys need price none and origin drop), a numeric prefix; no duplicate region x prefix.
        if (not D.filled(r, ('source', 'decided_by', 'decided_at', 'hs_prefix', 'basis')) or r['region'] not in regions
                or (r['origin'] != 'drop' and (r['origin'] not in regions or r['origin'] == r['region']))
                or not float(r['mine_output_kg']) >= 0 or r['price'] not in ('gold', 'copper', 'none')
                or (r['price'] == 'none' and float(r['mine_output_kg']) != 0) or r['own_customs'] not in ('comtrade', 'none') + METAL_OFFICIAL_KEYS
                or (r['own_customs'] in METAL_OFFICIAL_KEYS and (r['price'] != 'none' or r['origin'] != 'drop'))
                or not r['hs_prefix'].isdigit()):
            raise SystemExit(f'{path}: bad row {r}')
        out.append((r['region'], r['hs_prefix'], float(r['mine_output_kg']), r['price'], r['own_customs'], r['origin']))
    if len({(r[0], r[1]) for r in out}) != len(out):
        raise SystemExit(f'{path}: a region and prefix is listed twice')
    return out


# Find the column whose header (row 7 of the sheet) is exactly 'name' and the row of the base year.
def pink_price(path, name):
    """World Bank Pink Sheet (CMO annual, nominal) base-year price of the one column headed `name`, in its own unit."""
    import pandas as pd
    d = pd.read_excel(path, sheet_name='Annual Prices (Nominal)', header=None)
    col = [j for j in range(d.shape[1]) if str(d.iloc[6, j]).strip() == name]
    row = [i for i in range(d.shape[0]) if str(d.iloc[i, 0]).strip() == f'{YEAR}']
    if len(col) != 1 or len(row) != 1:
        raise SystemExit(f'{path}: no single {YEAR} {name} price')
    return float(d.iloc[row[0], col[0]])


def gold_price_2022(path):
    """World Bank Pink Sheet (CMO annual, nominal) 2022 gold price, USD per troy ounce."""
    import pandas as pd
    d = pd.read_excel(path, sheet_name='Annual Prices (Nominal)', header=None)
    # Same as pink_price for the column whose header contains 'Gold' (USD per troy ounce).
    col = [j for j in range(d.shape[1]) if 'Gold' in str(d.iloc[6, j])]
    row = [i for i in range(d.shape[0]) if str(d.iloc[i, 0]).strip() == f'{YEAR}']
    if len(col) != 1 or len(row) != 1:
        raise SystemExit(f'{path}: no single {YEAR} gold price')
    return float(d.iloc[row[0], col[0]])


def read_gold_rows(path, regions):
    """config/s07/gold_reexport_2022.csv -> [(region, prefix, mine kg, origin)]; stop on a blank source or attribution or an
    unknown region."""
    with open(path, newline='') as fh:
        rd = csv.DictReader(fh)
        if not D.header_ok(rd.fieldnames, GOLD_RX_COLUMNS):
            raise SystemExit(f'{path}: columns {rd.fieldnames} are not {GOLD_RX_COLUMNS}')
        rows = list(rd)
    out = []
    for r in rows:
        # Row rules: filled source and attribution, known region, origin another known region, mine output >= 0.
        if (not D.filled(r, ('source', 'decided_by', 'decided_at', 'hs_prefix')) or r['region'] not in regions
                or r['origin'] not in regions or r['origin'] == r['region'] or not float(r['mine_output_kg']) >= 0):
            raise SystemExit(f'{path}: bad row {r}')
        out.append((r['region'], r['hs_prefix'], float(r['mine_output_kg']), r['origin']))
    return out


def drop_defect_rows(con, rows):
    """Stress test B6 (SG-05; GTAP 12 ch.9: the reconciled trade data screened for implausible unit values): single BACI
    rows listed in config/s07/baci_row_defects_<year>.csv (exporter ISO3, importer ISO3, HS6) whose value or tonnes are a
    recording defect leave the table before the region sums; flows and intra are rebuilt as in drop_flag_ships."""
    out = dict(rows=0, value=0.0, items=[])
    # Delete each listed (exporter ISO3, importer ISO3, HS6) row and count what left.
    for e, m, h in rows:
        v, k = con.execute('SELECT COALESCE(SUM(value), 0), COUNT(*) FROM mapped WHERE exp_iso = ? AND imp_iso = ? AND hs6 = ?',
                           [e, m, h]).fetchone()
        con.execute('DELETE FROM mapped WHERE exp_iso = ? AND imp_iso = ? AND hs6 = ?', [e, m, h])
        out['rows'] += k
        out['value'] += v
        out['items'].append((e, m, h, v))
    # Rebuild flows and intra from 'mapped' (same SQL as baci_reexports.load_baci).
    if out['rows']:
        con.execute('DROP TABLE flows')
        con.execute('DROP TABLE intra')
        con.execute("""
            CREATE TABLE flows AS
            SELECT exp_region AS exporter, imp_region AS importer, hs6,
                   SUM(value) AS value, SUM(qty) AS qty, TRUE AS qty_ok
            FROM mapped
            WHERE exp_region IS NOT NULL AND imp_region IS NOT NULL
              AND exp_region <> imp_region
            GROUP BY 1, 2, 3
        """)
        con.execute("""
            CREATE TABLE intra AS
            SELECT exp_region AS region, hs6, SUM(value) AS value, SUM(qty) AS qty
            FROM mapped
            WHERE exp_region IS NOT NULL AND imp_region IS NOT NULL
              AND exp_region = imp_region
            GROUP BY 1, 2
        """)
    return out


def drop_flag_ships(con, flag_isos):
    """Vessel trade (HS 8901-8906) to or from an open registry is a change of flag, not a purchase by that economy.

    GTAP 12 ch.10B treatment of ships (QA review D-01 / C-06): the rows leave the BACI table before
    the region sums, and flows and intra are rebuilt from what is left (same SQL as baci_reexports.load_baci).
    """
    # cond: ship headings with an open-registry country on either side.
    con.execute('CREATE TABLE flagreg(iso3 VARCHAR)')
    con.executemany('INSERT INTO flagreg VALUES (?)', [(c,) for c in sorted(flag_isos)])
    hs = ','.join(f"'{h}'" for h in SHIP_HS4)
    cond = (f"substr(hs6, 1, 4) IN ({hs}) AND (exp_iso IN (SELECT iso3 FROM flagreg) "
            f"OR imp_iso IN (SELECT iso3 FROM flagreg))")
    value, rows = con.execute(f'SELECT COALESCE(SUM(value), 0), COUNT(*) FROM mapped WHERE {cond}').fetchone()
    # Dropped value by registry country (importer side, then exporter side when the importer is not a registry).
    by_iso = con.execute(f"""
        SELECT iso, SUM(v) FROM (
            SELECT imp_iso AS iso, value AS v FROM mapped WHERE {cond} AND imp_iso IN (SELECT iso3 FROM flagreg)
            UNION ALL
            SELECT exp_iso AS iso, value AS v FROM mapped WHERE {cond} AND exp_iso IN (SELECT iso3 FROM flagreg)
              AND imp_iso NOT IN (SELECT iso3 FROM flagreg)
        ) GROUP BY 1 ORDER BY 2 DESC
    """).fetchall()
    con.execute(f'DELETE FROM mapped WHERE {cond}')
    con.execute('DROP TABLE flows')
    con.execute('DROP TABLE intra')
    con.execute("""
        CREATE TABLE flows AS
        SELECT exp_region AS exporter, imp_region AS importer, hs6,
               SUM(value) AS value, SUM(qty) AS qty, TRUE AS qty_ok
        FROM mapped
        WHERE exp_region IS NOT NULL AND imp_region IS NOT NULL
          AND exp_region <> imp_region
        GROUP BY 1, 2, 3
    """)
    con.execute("""
        CREATE TABLE intra AS
        SELECT exp_region AS region, hs6, SUM(value) AS value, SUM(qty) AS qty
        FROM mapped
        WHERE exp_region IS NOT NULL AND imp_region IS NOT NULL
          AND exp_region = imp_region
        GROUP BY 1, 2
    """)
    left = con.execute(f'SELECT COUNT(*) FROM mapped WHERE {cond}').fetchone()[0]
    return dict(value=value, rows=rows, by_iso=by_iso, left=left)


# Yield the given columns of each row of a data frame (nothing for an empty frame).
def frame_records(df, cols):
    if df is None or len(df) == 0:
        return
    for row in df.itertuples(index=False):
        yield tuple(getattr(row, c) for c in cols)



# Normalise a country name: strip accents, upper case, '&' -> AND, single spaces.
def norm_name(text):
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(ch for ch in text if not unicodedata.combining(ch))
    text = text.upper().replace('&', ' AND ')
    return re.sub(r'[^A-Z0-9]+', ' ', text).strip()


# Census controls for Puerto Rico and the US Virgin Islands: the four published totals,
# the sectors left out and the limit on their value. Every row must carry its attribution.
def load_census_controls(path):
    rows = list(csv.DictReader(open(path)))
    by_item = {}
    for rec in rows:
        for col in D.required(('item', 'value', 'decided_by', 'decided_at', 'basis'), rec):
            if not rec.get(col, '').strip():
                raise SystemExit('census_controls.csv row missing ' + col)
        by_item[rec['item'].strip()] = rec
    if set(by_item) != set(CENSUS_CONTROL_ITEMS):
        raise SystemExit('census_controls.csv items must be ' + ' '.join(CENSUS_CONTROL_ITEMS))
    totals = {
        ('PR', 'exports'): float(by_item['PR_exports']['value']),
        ('PR', 'imports'): float(by_item['PR_imports']['value']),
        ('VI', 'exports'): float(by_item['VI_exports']['value']),
        ('VI', 'imports'): float(by_item['VI_imports']['value']),
    }
    excluded = tuple(by_item['excluded_sectors']['value'].split())
    limit = float(by_item['excluded_limit']['value'])
    return totals, excluded, limit


# Name bridge for Census partner names: alias list, ISO3 overrides, the S01 country map
# (by code and by normalised name) and the set of ICIO-measured regions.
def load_name_bridge(alias_path, override_path, map_rows, region_rows):
    aliases = {}
    for rec in csv.DictReader(open(alias_path)):
        for col in D.required(('census_name', 'iso3', 'decided_by', 'decided_at', 'basis'), rec):
            if not rec.get(col, '').strip():
                raise SystemExit('census_schedule_c_aliases.csv row missing ' + col)
        aliases[norm_name(rec['census_name'])] = rec['iso3'].strip()
    overrides = {}
    for rec in csv.DictReader(open(override_path)):
        for col in D.required(('iso3', 'partner', 'decided_by', 'decided_at', 'basis'), rec):
            if not rec.get(col, '').strip():
                raise SystemExit('census_partner_overrides.csv row missing ' + col)
        overrides[rec['iso3'].strip()] = rec['partner'].strip()
    by_code = {rec['code']: rec for rec in map_rows if rec['code']}
    by_norm = {}
    for rec in map_rows:
        if rec['code'] and rec['name']:
            by_norm.setdefault(norm_name(rec['name']), rec['code'])
    icio = {rec['region'] for rec in region_rows if rec['icio_measured'] == 'yes'}
    return aliases, overrides, by_code, by_norm, icio


# Census partner name -> (partner code, 'yes' if the partner is ICIO-measured or Iceland).
def census_partner(name, aliases, overrides, by_norm, by_code, icio):
    iso = aliases.get(norm_name(name)) or by_norm.get(norm_name(name))
    if not iso:
        return None, None
    iso = overrides.get(iso, iso)
    if iso == 'ISL' or iso in icio:
        return iso, 'yes'
    rec = by_code.get(iso)
    if rec is None or not rec.get('region'):
        return None, None
    region = rec['region']
    flag = 'yes' if region in icio or region == 'ISL' else 'no'
    return region, flag


# Rebuild the Puerto Rico and Virgin Islands partner x sector table (USD million) from the
# raw Census statehs JSON, to check the committed table. Each JSON is a list of rows whose
# first row is the header.
def rederive_census(json_paths, concord_rows, aliases, overrides, by_norm, by_code, icio):
    """Partner x sector USD million from the raw statehs JSON.

    Country rows are Schedule C codes 1000-7999. The dash rows are the
    per-HS total and are checked against those country rows. Group rows
    are dropped. HS2022 uses the S01 concordance, share-weighted. A code
    with no sector, including chapter 98, is unmapped.
    """
    # HS2022 code -> [(sector, share)] from the S01 HS22 concordance.
    concord = {}
    for rec in concord_rows:
        sector = rec['sector'].strip()
        share = rec['share'].strip()
        if not sector or not share:
            continue
        concord.setdefault(rec['hs22'].strip().zfill(6), []).append((sector, float(share)))
    derived = defaultdict(float)
    flags = {}
    dash = defaultdict(int)
    country = defaultdict(int)
    unmapped = []
    for state, direction, path in json_paths:
        data = json.load(open(path))
        header = data[0]
        code_i = header.index('CTY_CODE')
        name_i = header.index('CTY_NAME')
        # Exports use E_COMMODITY and ALL_VAL_YR; imports use I_COMMODITY and GEN_VAL_YR (USD).
        comm = 'E_COMMODITY' if direction == 'exports' else 'I_COMMODITY'
        valn = 'ALL_VAL_YR' if direction == 'exports' else 'GEN_VAL_YR'
        ci, vi = header.index(comm), header.index(valn)
        for row in data[1:]:
            code = row[code_i]
            val = int(row[vi] or 0)
            if code == '-':
                dash[(state, direction)] += val
                continue
            try:
                ncode = int(code)
            except ValueError:
                continue
            # Schedule C country codes are 1000 to 7999; other codes are groups and are skipped.
            if not 1000 <= ncode <= 7999:
                continue
            country[(state, direction)] += val
            partner, flag = census_partner(row[name_i], aliases, overrides, by_norm, by_code, icio)
            if partner is None:
                unmapped.append(row[name_i])
                continue
            parts = concord.get(str(row[ci]).zfill(6)) or [('unmapped', 1.0)]
            for sector, share in parts:
                # USD x share / 1e6 = USD million.
                derived[(state, direction, partner, sector)] += val * share / 1e6
            flags[(state, direction, partner)] = flag
    return dict(derived=derived, flags=flags, dash=dict(dash), country=dict(country), unmapped=sorted(set(unmapped)))



# USD million -> USD billion (divide by 1000). Callers pass thousand USD / 1000 first.
def bn(x):
    return float(x) / 1000.0


# Path of the previous S07 goods table: the live output when this run writes elsewhere,
# else the latest archived snapshot. Report only.
def old_vxsb_path(S):
    """The previous Decision-1 file, for the report. Not an input of the new values."""
    canon = ROOT + '/stages/S07_trade'
    live = canon + '/output/vxsb_goods_s07.csv.gz'
    if os.path.abspath(S.out) != os.path.abspath(canon + '/output'):
        return live if os.path.exists(live) else ''
    arch = canon + '/archive'
    found = []
    if os.path.isdir(arch):
        for name in sorted(os.listdir(arch)):
            p = os.path.join(arch, name, 'output', 'vxsb_goods_s07.csv.gz')
            if os.path.exists(p):
                found.append(p)
    return found[-1] if found else ''


# Sum of vxsb_musd over a gzipped goods table (None if there is no file).
def sum_vxsb(path):
    if not path or not os.path.exists(path):
        return None
    total = 0.0
    with gzip.open(path, 'rt', newline='') as fh:
        for row in csv.DictReader(fh):
            total += float(row['vxsb_musd'])
    return total


# Scan the given files and folders for anything that looks like an API key (and for the
# CENSUS_API_KEY value itself when set). Returns the file names with a hit; the key is never printed.
def secret_hits(paths):
    """Pattern scan, plus the env value when CENSUS_API_KEY is set. The value is never printed."""
    pat = re.compile(br'(?i)(?:api[_-]?key|key=)[A-Za-z0-9]{20,}')
    env_key = os.environ.get('CENSUS_API_KEY', '')
    env_blob = env_key.encode('utf-8') if env_key else b''
    env_set = bool(env_blob)
    skip_ext = ('.zip', '.xlsx', '.xls', '.gz', '.pdf', '.rar', '.jls', '.png', '.jpg')
    hits = []
    for root in paths:
        if not os.path.exists(root):
            continue
        files = [root] if os.path.isfile(root) else []
        if not files:
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if d != 'archive']
                files.extend(os.path.join(dirpath, fn) for fn in filenames)
        for path in files:
            if path.endswith(skip_ext):
                continue
            try:
                if os.path.getsize(path) > 8_000_000:
                    continue
                blob = open(path, 'rb').read()
            except OSError:
                continue
            matched = pat.search(blob) is not None
            if env_set and env_blob in blob:
                matched = True
            if matched:
                hits.append(os.path.basename(path))
    return hits, env_set


# Stage S07 main. Sections: inputs; choice rows (S07-H2); sets and concordance; option
# inputs; the in-memory cleaner (run_prep); sector tables, checks and outputs.
def main():
    S = Stage('S07', 'trade')
    # I(path, note) registers an input with its hash and returns the path; S.upstream
    # registers a stage snapshot that must be stamped.
    I = S.inp
    S01 = S.upstream(STAGES + '/S01_sets_registry')
    S02 = S.upstream(STAGES + '/S02_macro')
    S04 = S.upstream(STAGES + '/S04_disagg_gov')
    S06 = S.upstream(STAGES + '/S06_apt')
    S09 = STAGES + '/S09_services'

    # Inputs of the re-export prep (linked into its cache by ensure_cache).
    paths = {
        'baci_zip': I(DATA + '/baci/BACI_HS17_V202601.zip', f'BACI HS17 V202601 (Etalab 2.0); year file {YEAR} is read from the zip'),
        'tx_hs2.json': I(DATA + '/hk_trade_idds/' + yf('tx_hs2.json'), f'HK Trade-IDDS {YEAR} total exports by consignment and HKHS2'),
        'rx_hs2.json': I(DATA + '/hk_trade_idds/' + yf('rx_hs2.json'), f'HK Trade-IDDS {YEAR} re-exports by consignment and HKHS2'),
        'rx_od.json': I(DATA + '/hk_trade_idds/' + yf('rx_od.json'), f'HK Trade-IDDS {YEAR} re-exports by origin and consignment'),
        'dx_hs2.json': I(DATA + '/hk_trade_idds/' + yf('dx_hs2.json'), f'HK Trade-IDDS {YEAR} domestic exports by consignment and HKHS2'),
        'totals.json': I(DATA + '/hk_trade_idds/' + yf('totals.json'), f'HK Trade-IDDS {YEAR} published totals'),
        'api_txt': I(DATA + '/hk_trade_idds/API_eng.txt', 'HK Trade-IDDS API annex, country codes'),
        'M451521.json': I(DATA + '/singstat/' + yf('M451521.json'), f'SingStat M451521 merchandise exports by market, {YEAR}'),
        'M451501.json': I(DATA + '/singstat/' + yf('M451501.json'), f'SingStat M451501 domestic exports by market, {YEAR}'),
        'M451001.json': I(DATA + '/singstat/' + yf('M451001.json'), 'SingStat M451001 commodity sections, diagnostic only'),
        f'typed_{YEAR}.json': I(DATA + f'/cbs_85429ned/typed_{YEAR}.json', f'CBS 85429NED typed data, {YEAR}JJ00'),
        'landen.json': I(DATA + '/cbs_85429ned/landen.json', 'CBS 85429NED country dimension'),
        'sitc.json': I(DATA + '/cbs_85429ned/sitc.json', 'CBS 85429NED SITC dimension'),
        'xlsx': I(DATA + '/unsd_hs_correlation/HS2017toSITC4ConversionAndCorrelationTables.xlsx', 'UNSD HS2017 to SITC Rev.4 correlation'),
        'countries': I(DATA + '/restcountries/countries.json', 'Country names for the SingStat partner match'),
        'm_co_hs2.json': I(DATA + '/hk_trade_idds/' + yf('m_co_hs2.json'), f'HK Trade-IDDS {YEAR} imports by origin and HKHS2'),
        'M451001_imports.json': I(DATA + '/singstat/' + yf('M451001_imports.json'), f'SingStat M451001 imports by commodity section, {YEAR}'),
    }
    I(DATA + f'/hk_csd_digest/B1010003{YEAR + 1}AN{(YEAR + 1) % 100}B0100.pdf', f'C&SD Hong Kong Annual Digest of Statistics {YEAR + 1} (Table 3.1 retained imports)')
    retained_path = I(BUILD + '/config/s07/' + yf('retained_imports.csv'), 'S07 retained-import totals, cited')
    flags_path = I(BUILD + '/config/s07/flag_registries.csv', 'S07 open ship registries (HS 8901-8906 dropped)')
    choices_path = I(BUILD + '/config/s07/' + yf('trade_choices.csv'), 'S07 choice rows')
    controls_path = I(BUILD + '/config/s07/' + yf('census_controls.csv'), 'Census API totals, the exclusion list and the 650 USD million cap')
    alias_path = I(BUILD + '/config/s07/census_schedule_c_aliases.csv', 'Census Schedule C display names to ISO3')
    override_path = I(BUILD + '/config/s07/census_partner_overrides.csv', 'Census partners folded into FRA or ITA before the S01 lookup')
    census_path = I(
        DATA + f'/census_statehs_{YEAR}/census_pr_vi_{YEAR}_by_partner_sector.csv',
        f'US Census CY{YEAR} PR and VI merchandise trade by partner and sector, USD million',
    )
    census_json_dir = DATA + f'/census_state_trade_{YEAR}'
    census_json = []
    for state, direction, fn in CENSUS_JSON_FILES:
        census_json.append((
            state, direction,
            I(census_json_dir + '/' + fn, f'US Census CY{YEAR} {state} {direction} statehs HS6, time={YEAR}-12'),
        ))
    I(census_json_dir + '/fetch_census_2022.py' if YEAR == 2022 else DATA + f'/census_imports_hs_{YEAR}/fetch_census_year.py',
      'Census fetch script. Reads CENSUS_API_KEY from the environment only. This stage does not run it.')
    I(census_json_dir + '/README.md', 'Provenance for the raw Census statehs extracts')
    I(BUILD + '/config/s05/oil_check_codes.csv', 'S05 oil-check list, carried onto the export report')
    I(ROOT + '/prep/trade/adjustment_summary.csv', 'Prep adjustment_summary.csv at 1fcc7ab, the R3 reference')
    regions_path = I(S01 + '/output/regions.csv', 'S01 regions')
    sectors_path = I(S01 + '/output/sectors.csv', 'S01 sectors')
    map_path = I(S01 + '/output/country_region_map.csv', 'S01 country-to-region map')
    members_path = I(S01 + '/output/composite_members.csv', 'S01 composite members')
    concord_path = I(S01 + '/output/concord_hs17_to_sector.csv', 'S01 HS17 concordance (not committed)')
    concord_hs22_path = I(S01 + '/output/concord_hs22_to_sector.csv', 'S01 HS22 concordance, Census IMDB and the PR/VI extract')
    macro_path = I(S02 + '/output/macro_regions.csv', 'S02 region macro, USA output')
    io04_path = I(S04 + '/output/io_s04.csv.gz', 'S04 I-O table, ICIO comparison only')
    io06_path = I(S06 + '/output/io_s06.csv.gz', 'S06 I-O table, byte-copied')
    # S09 runs after S07; the 2022 build reads the S09 snapshot of its earlier pass (the S07R rerun). On a first pass at another
    # base year there is no S09 snapshot yet, so this report-only margin column is empty until S07 is rerun after S09.
    s09_file = S09 + '/output/icio_services_compare_s09.csv.gz'
    s09_compare = (I(s09_file, 'S09 trd and rdt margin excess, report only')
                   if (YEAR == 2022 and not VARIANT) or os.path.exists(s09_file) else None)   # v5.6 first pass as at 2024
    imdb_path = I(DATA + f'/census_imdb_{YEAR}/hs6_cty_rp_{YEAR}.csv', f'Census IMDB CY{YEAR} HS6, report only')
    charges_path = I(
        DATA + f'/census_imports_hs_{YEAR}/imports_hs_hs2_cty_charges_{YEAR}.json',
        'Census HS2 partner names for the IMDB top-partner report',
    )

    # Check S07-H2: every choice has a row, an attribution, a GTAP status and an allowed value.
    choices = load_choices(choices_path)
    missing = [k for k in CHOICE_ORDER if k not in choices]
    bad_value, bad_status, blank_who = [], [], []
    for key in CHOICE_ORDER:
        row = choices.get(key)
        if row is None:
            continue
        if D.blank(row) or not row.get('decided_at', '').strip() or not row.get('value', '').strip():
            blank_who.append(key)
        if row.get('gtap_status') not in GTAP_STATUS:
            bad_status.append(key)
        if row.get('value', '') not in ALLOWED[key]:
            bad_value.append(f'{key}={row.get("value", "")}')
    n_choices = len(CHOICE_ORDER)
    h2_ok = not (missing or bad_value or bad_status or blank_who or len(choices) != n_choices)
    detail = []
    if missing:
        detail.append('missing ' + ' '.join(missing))
    if blank_who:
        detail.append('blank decided_by, decided_at or value: ' + ' '.join(blank_who))
    if bad_status:
        detail.append('gtap_status: ' + ' '.join(bad_status))
    if bad_value:
        detail.append('value: ' + '; '.join(bad_value))
    if len(choices) != n_choices:
        detail.append(f'row count {len(choices)}')
    S.check(
        'S07-H2',
        f'trade_choices.csv has the {n_choices} choices, each with decided_by, decided_at and a value in its allowed set. '
        'goods_source=baci_all_pairs and pri_vir_trade=in_baci_842 are both required',
        'hard',
        f'{len(choices)} rows; bad {len(bad_value) + len(missing) + len(blank_who) + len(bad_status)}',
        f'{n_choices} rows; 0 bad',
        h2_ok and choices.get('goods_source', {}).get('value') == 'baci_all_pairs'
        and choices.get('pri_vir_trade', {}).get('value') == 'in_baci_842',
        'goods_source; pri_vir_trade', ' '.join(detail),
    )
    # A bad choice file stops the stage here (no outputs).
    if not h2_ok:
        S.finish()
        return

    goods = choices['goods_sectors']['value'].split()
    if goods != GOODS:
        raise SystemExit('goods_sectors token does not match the implemented 32-sector list')
    goods_set = set(goods)
    # Region sets from S01: 167 regions, ICIO-measured regions and the constructed rest
    # (composites and regions ICIO does not measure).
    regions = list(csv.DictReader(open(regions_path)))
    region_order = [r['region'] for r in regions]
    region_ok = set(region_order)
    icio79 = [r['region'] for r in regions if r['icio_measured'] == 'yes']
    row88 = [r['region'] for r in regions if r['type'] == 'composite' or r['icio_measured'] == 'no']
    if len(region_order) != 167 or len(icio79) != ICIO_COUNTS['icio_regions'] or len(row88) != ICIO_COUNTS['constructed_regions']:
        raise SystemExit(f'region counts {len(region_order)} {len(icio79)} {len(row88)}')
    row_set = set(row88)
    icio_set = set(icio79)
    oil_check = set()
    # Regions S05 flagged for an oil check after the energy stage.
    with open(BUILD + '/config/s05/oil_check_codes.csv') as fh:
        for r in csv.DictReader(fh):
            if r['flag'] == 'OIL-CHECK-POST-ENERGY':
                oil_check.add(r['code'])

    composite_set = {r['region'] for r in regions if r['type'] == 'composite'}
    single_set = {r['region'] for r in regions if r['type'] == 'single'}
    # HS6 -> sector concordance (HS2017). Each HS6 must have one sector with share 1;
    # the lines in ELY_NOT_ELEC must be labelled ely in the source and are moved here.
    concord = pd.read_csv(concord_path, dtype=str, keep_default_na=False)
    seen_hs, dup_hs, bad_share = {}, [], []
    hs_rows = []
    ely_src_bad = []
    for rec in concord.itertuples(index=False):
        hs6 = str(rec.hs6).strip().zfill(6)
        share = float(rec.share)
        if hs6 in seen_hs:
            dup_hs.append(hs6)
        seen_hs[hs6] = rec.sector
        if abs(share - 1.0) > 1e-12:
            bad_share.append(hs6)
        sector = rec.sector
        if hs6 in ELY_NOT_ELEC:
            if rec.sector != ELY:
                ely_src_bad.append(f'{hs6}={rec.sector}')
            sector = ELY_NOT_ELEC[hs6]
        hs_rows.append((hs6, sector, rec.agrees_with_gtap))
    missing_ely = sorted(set(ELY_NOT_ELEC) - set(seen_hs))
    if missing_ely or ely_src_bad or seen_hs.get('271600') != ELY:
        raise SystemExit(
            'ely remap: missing ' + ' '.join(missing_ely)
            + '; not ely ' + ' '.join(ely_src_bad)
            + f'; 271600={seen_hs.get("271600")}'
        )
    # The oil and gas HS lines must sit in the oil and gas sectors.
    oil_codes = {h for h, s, _a in hs_rows if s == 'oil'}
    gas_codes = {h for h, s, _a in hs_rows if s == 'gas'}
    oil_ok = set(OIL_HS) <= oil_codes and set(GAS_HS) <= gas_codes
    outside = sorted({s for _h, s, _a in hs_rows if s not in goods_set and s != ELY})

    # Absent-pair fill: extract the fill years' BACI files; at base years after 2022 also read the reporter list.
    fill_on = choices['absent_pairs_fill']['value'] == ABSENT_FILL if 'absent_pairs_fill' in choices else False
    fill_csv = [(y, ensure_cache(paths, y)) for y in FILL_YEARS] if fill_on else None
    fill_reporters = (base_year_reporters(I(DATA + f'/un_comtrade_reporters/da_HS_{YEAR}.json',
                                            f'UN Comtrade {YEAR} data availability (reporters) for the absent-pair fill guard'))
                      if fill_on and REPORTER_GUARD else None)
    # Retained-import settings per hub (for example usd_hkd, margin_factor), each with a source.
    retained_cfg = defaultdict(dict)
    for rec in csv.DictReader(open(retained_path)):
        for col in D.required(('hub', 'item', 'value', 'source', 'decided_by', 'decided_at', 'basis'), rec):
            if not rec.get(col, '').strip():
                raise SystemExit('retained_imports.csv row missing ' + col)
        retained_cfg[rec['hub']][rec['item']] = float(rec['value'])
    flag_isos = [r['iso3'] for r in csv.DictReader(open(flags_path))]
    # beta v4 P26 tier 1 and P18
    # Comtrade re-export option: check the SHA-256 of every file listed in SHA256SUMS.
    rx_on = choices['reexport_comtrade_rx']['value'] == RX_TIER1
    rx_extra = RX_EXTRA[choices['reexport_rx_usa_bel']['value']]
    rx_dir = DATA + f'/un_comtrade_rx_{YEAR}/hs2'
    prior_x = {}
    if rx_on:
        sums = I(rx_dir + '/SHA256SUMS', f'UN Comtrade {YEAR} RX and X by HS2 to World, {"57 RX reporters" if YEAR == 2022 else "RX reporters"} (beta v4 P26; public preview API)')
        for line in open(sums):
            h, name = line.split()
            if sha256(os.path.join(rx_dir, name)) != h:
                raise SystemExit(f'{rx_dir}/{name}: SHA256 does not match SHA256SUMS')
        # prior_x: S06 exports (column X, USD million) of each domestic row 'dom_<sector>' by region.
        with gzip.open(io06_path, 'rt', newline='') as fh:
            for rec in csv.DictReader(fh):
                if rec['row'].startswith('dom_'):
                    prior_x[(rec['region'], rec['row'][4:])] = float(rec['X'] or 0.0)
    bel_nbb = choices['reexport_rx_usa_bel']['value'] == 'usa_bel_nbb'
    if bel_nbb:
        # beta v5 T2: only once NBB's national- and community-concept 2022 tables are on disk (the stage stops without them)
        bel_csv = I(DATA + '/' + NBB_BEL_FILE, f'beta v5 T2 NBB {YEAR} goods exports by HS2, national and community concept (EUR)')
    elif 'BEL' in rx_extra:
        bel_csv = I(DATA + '/' + BEL_SHARE_FILE, 'beta v4 P26 BEL quasi-transit share by HS2 (Comext less Comtrade national concept)')
    else:
        bel_csv = None
    region_set = {x['region'] for x in regions}
    # Transit import caps (option transit_import_cap): every row needs an attribution and a known region.
    # v4 uses transit_import_caps.csv; v5 and v6.1 use the v5 file and record each total's valuation basis.
    tcap_path = I(BUILD + '/config/s07/' + yf('transit_import_caps.csv'), 'beta v4 P18 transit-region merchandise import totals (WTO via WDI)')
    tcap_rows = list(csv.DictReader(open(tcap_path)))
    for rec in tcap_rows:
        if any(not rec.get(c, '').strip() for c in D.required(TRANSIT_CAP_COLUMNS, rec) if c != 'excluded_hs_prefixes') or rec['region'] not in region_set:
            raise SystemExit(f'transit_import_caps.csv: bad row {rec}')
    transit_caps = ([(r['region'], float(r['goods_imports_musd']), [x for x in r['excluded_hs_prefixes'].split(';') if x])
                     for r in tcap_rows] if choices['transit_import_cap']['value'] == TRANSIT_CAP else None)
    if choices['transit_import_cap']['value'] in (TRANSIT_CAP_V5, TRANSIT_CAP_V61):
        # beta v5 B2 (POL), M1 (KEN), M2 (KGZ tightened to retained imports)
        transit_caps = read_transit_v5(I(BUILD + '/config/s07/' + yf('transit_import_caps_v5.csv'),
                                         'beta v5 transit caps: the v4 rows, POL and KEN, KGZ at retained imports (WDI)'), region_set)
        I(DATA + '/' + WTO_META_ZIP, 'WTO Stats metadata (ITS_MTV_AM valuation notes) for S07-H21v')
        TRANSIT_VALUATION[:] = transit_valuation(BUILD + '/config/s07/' + yf('transit_import_caps_v5.csv'), DATA)
    # Gold and metal re-export rows, with the base-year gold price (USD per troy ounce) from the Pink Sheet.
    gold_path = I(BUILD + f'/config/s07/gold_reexport_{YEAR}.csv', f'beta v4 P39 gold re-export regions, mine output ({GOLD_SRC}) and origin')
    gold_rows = read_gold_rows(gold_path, region_set)
    gold_usd_oz = gold_price_2022(I(DATA + '/' + GOLD_PRICE_SHEET, f'World Bank Pink Sheet {YEAR} gold price (beta v4 P39 mine output value)'))
    gold_on = choices['gold_reexport']['value'] == GOLD_RX
    metal = None
    if choices['gold_reexport']['value'] == METAL_RX:
        metal_rows = read_metal_rows(I(BUILD + f'/config/s07/metal_reexport_{YEAR}.csv',
                                       f'beta v5 G metal re-export rows: ceiling basis, {GOLD_SRC} mine output, origin or drop'), region_set)
        # Metal option: check the Comtrade metal files against their SHA256SUMS.
        mdir = DATA + '/' + METAL_CUSTOMS_DIR
        for line in open(I(mdir + '/SHA256SUMS', f'UN Comtrade {YEAR} HS 7108 and 7403 exports to World by reporter (beta v5 G; public preview API)')):
            h, name = line.split()
            if sha256(os.path.join(mdir, name)) != h:
                raise SystemExit(f'{mdir}/{name}: SHA256 does not match SHA256SUMS')
        # USD per kg by price key. copper (Pink Sheet USD per tonne / 1000) added for the 2024 build (COG SX-EW cathode,
        # USGS MYB 2024); the 2022 rows use gold and none only, so the 2022 values are unchanged.
        # USD per kg: gold = USD per troy ounce / kg per troy ounce.
        unit = {'gold': gold_usd_oz / TROY_OZ_KG}
        if any(r[3] == 'copper' for r in metal_rows):
            unit['copper'] = pink_price(I(DATA + '/' + GOLD_PRICE_SHEET, f'World Bank Pink Sheet {YEAR} copper price (metal ceiling)'), 'Copper') / 1000.0
        official = {}
        if any(r[4] in METAL_OFFICIAL_KEYS for r in metal_rows):
            op = I(BUILD + f'/config/s07/metal_official_value_{YEAR}.csv', 'deep QA bug 5: exporters\' official export values (central bank BoP) for the metal ceiling')
            with open(op, newline='') as fh:
                rd = csv.DictReader(fh)
                if not D.header_ok(rd.fieldnames, METAL_OFFICIAL_COLUMNS):
                    raise SystemExit(f'{op}: columns {rd.fieldnames} are not {METAL_OFFICIAL_COLUMNS}')
                for r in rd:
                    if not D.filled(r, ('source', 'decided_by', 'decided_at', 'basis')) or not float(r['value_musd']) > 0:
                        raise SystemExit(f'{op}: bad row {r}')
                    official[(r['region'], r['hs_prefix'])] = float(r['value_musd'])
            miss = [(r[0], r[1]) for r in metal_rows if r[4] in METAL_OFFICIAL_KEYS and (r[0], r[1]) not in official]
            if miss:
                raise SystemExit(f'{op}: no official value for {miss}')
        metal = (metal_rows, mdir, unit, official)
    # v6.1: add the gold-drop regions' caps at their own BoP goods imports.
    if choices['transit_import_cap']['value'] == TRANSIT_CAP_V61:
        if metal is None:
            raise SystemExit(f'transit_import_cap {TRANSIT_CAP_V61} needs gold_reexport = {METAL_RX}')
        transit_caps = transit_caps + gold_drop_bop_caps(
            metal[0], I(DATA + '/' + WDI_BOP_FILE, f'WDI BoP goods imports {YEAR}, FOB (v6.1 transit_import_cap: gold-drop regions)'),
            {r[0] for r in transit_caps})
    # reexport_high_share only works together with the Comtrade re-export option.
    rx_high = RX_HIGH_SHARE if choices['reexport_high_share']['value'] == RX_HIGH else None
    if rx_high is not None and not rx_on:
        raise SystemExit('reexport_high_share needs reexport_comtrade_rx on')
    surplus_regions = ()
    # Import-surplus option: listed single-country regions; needs the S06 export prior.
    if choices['reexport_import_surplus']['value'] == RX_SURPLUS:
        sp = I(BUILD + '/config/s07/' + yf('reexport_surplus_regions.csv'), 'beta v5 T1 Gulf non-reporters for the import-surplus re-export test')
        with open(sp, newline='') as fh:
            rd = csv.DictReader(fh)
            if not D.header_ok(rd.fieldnames, RX_SURPLUS_COLUMNS):
                raise SystemExit(f'{sp}: columns {rd.fieldnames} are not {RX_SURPLUS_COLUMNS}')
            srows = list(rd)
        if any(not all(r[c].strip() for c in D.required(RX_SURPLUS_COLUMNS, r)) or r['region'] not in single_set for r in srows):
            raise SystemExit(f'{sp}: bad row')
        surplus_regions = tuple(r['region'] for r in srows)
        if not prior_x:
            with gzip.open(io06_path, 'rt', newline='') as fh:
                for rec in csv.DictReader(fh):
                    if rec['row'].startswith('dom_'):
                        prior_x[(rec['region'], rec['row'][4:])] = float(rec['X'] or 0.0)
    floor = None
    # Importer floor option: rows, Comtrade imports (SHA-checked) and, with the partner cap, partner exports.
    if choices['importer_floor']['value'] == IMPORTER_FLOOR:
        frows = read_floor_rows(I(BUILD + '/config/s07/' + yf('importer_floors.csv'), 'beta v5 B importer floors: Comtrade reporter, CIF/FOB, exclusions'), region_set)
        fdir = DATA + '/' + FLOOR_DIR
        for line in open(I(fdir + '/SHA256SUMS', f'UN Comtrade {YEAR} imports by partner and HS2, CHN and MEX (beta v5 B; public preview API)')):
            h, name = line.split()
            if sha256(os.path.join(fdir, name)) != h:
                raise SystemExit(f'{fdir}/{name}: SHA256 does not match SHA256SUMS')
        pcap = None
        if choices['importer_floor_partner_cap']['value'] == FLOOR_PARTNER_CAP:
            pcap = I(DATA + '/' + PARTNER_X_FILE, f'UN Comtrade {YEAR} total exports to World by reporter (beta v5 B partner cap; public preview API)')
        floor = (frows, fdir, pcap)
    rel_dir, rel_bop = None, None
    # Reliability pick option: Comtrade pair totals (SHA-checked) and the BoP bound.
    if choices.get('mirror_reliability_pick', {}).get('value') == REL_PICK:
        rel_dir = DATA + '/' + REL_DIR
        for line in open(I(rel_dir + '/SHA256SUMS', f'UN Comtrade {YEAR} own total exports and imports by partner, every reporter (stress test B8 option B; public preview API)')):
            h, name = line.split()
            if sha256(os.path.join(rel_dir, name)) != h:
                raise SystemExit(f'{rel_dir}/{name}: SHA256 does not match SHA256SUMS')
        # 10 Dec 2026: own BoP goods imports (FOB, thousand USD) bound the pick's lift of an importer (retained imports)
        rel_bop = {}
        with open(I(DATA + '/' + WDI_BOP_FILE, f'WDI BoP goods imports {YEAR}, FOB (reliability pick: retained-import bound)'), newline='') as fh:
            for r in csv.DictReader(fh):
                if r.get('BM.GSR.MRCH.CD', '').strip():
                    # BM.GSR.MRCH.CD is in USD; / 1e3 = thousand USD, the unit of the 'mapped' table.
                    rel_bop[r['countrycode']] = float(r['BM.GSR.MRCH.CD']) / 1e3
    xcap = None
    # Exporter cap option: listed single-country exporters, their own Comtrade totals and own
    # exports on the excluded lines (HS 2701, 2709, 2710, 271111, 271121, 2716 and 7108).
    if choices.get('exporter_own_customs_cap', {}).get('value') == EXPORTER_CAP:
        xp = I(BUILD + '/config/s07/' + yf('exporter_own_customs_cap.csv'), 'stress test B8: listed exporters capped at own customs exports x 1.1')
        with open(xp, newline='') as fh:
            xrows = list(csv.DictReader(fh))
        bad = [r for r in xrows if r.get('region') not in region_set or r.get('region') in composite_set or not D.filled(r, ('reason', 'decided_by', 'decided_at'))]
        if bad or not xrows:
            raise SystemExit(f'{xp}: bad rows {bad}')
        xcap = ([r['region'] for r in xrows],
                I(DATA + '/' + PARTNER_X_FILE, f'UN Comtrade {YEAR} total exports to World by reporter (stress test B8 exporter cap; public preview API)'),
                [I(DATA + f'/un_comtrade_rx_{YEAR}/comtrade_X_{c}_{YEAR}.json', f'UN Comtrade {YEAR} HS {c} exports to World (stress test B8 exporter cap)')
                 for c in EXPORTER_CAP_LINES if c != '7108']
                + [I(DATA + '/' + METAL_CUSTOMS_DIR + f'/comtrade_X_7108_{YEAR}.json', f'UN Comtrade {YEAR} HS 7108 exports to World (stress test B8 exporter cap)')])
    proc = None
    # 12 Dec 2026 (choice processing_roundtrip): listed goods-for-processing pairs, both legs removed
    if choices.get('processing_roundtrip', {}).get('value') == PROC_RT:
        pp_ = I(BUILD + '/config/s07/' + yf('processing_roundtrip.csv'), 'goods-for-processing round trips removed (BPM6 10.62; agent QA 12 Dec 2026)')
        with open(pp_, newline='') as fh:
            rd = csv.DictReader(fh)
            if not D.header_ok(rd.fieldnames, PROC_RT_COLUMNS):
                raise SystemExit(f'{pp_}: columns {rd.fieldnames} are not {PROC_RT_COLUMNS}')
            prows = list(rd)
        bad = [r for r in prows if r['region'] not in region_set or r['region'] in composite_set or r['partner'] not in region_set
               or r['partner'] in composite_set or not r['hs_prefix'].isdigit() or not D.filled(r, ('source', 'decided_by', 'decided_at', 'basis'))]
        if bad or not prows:
            raise SystemExit(f'{pp_}: bad rows {bad}')
        proc = [(r['region'], r['partner'], r['hs_prefix']) for r in prows]
    # choice own_export_ceiling (14 Dec 2026): each listed region's own customs exports (FOB USD) for ALL, HS 84, HS 85 and
    # HS 8542, read from the saved customs files (TOTAL row, the full-year column), SHA-checked; thousand USD
    own_ceil = None
    if choices.get('own_export_ceiling', {}).get('value') == OWN_CEIL:
        oc_ = I(BUILD + '/config/s07/' + yf('own_export_ceiling.csv'), 'exporters scaled to their own customs record by product group (14 Dec 2026)')
        with open(oc_, newline='') as fh:
            rd = csv.DictReader(fh)
            if not D.header_ok(rd.fieldnames, OWN_CEIL_COLUMNS):
                raise SystemExit(f'{oc_}: columns {rd.fieldnames} are not {OWN_CEIL_COLUMNS}')
            orows = list(rd)
        bad = [r for r in orows if r['region'] not in region_set or r['region'] in composite_set
               or not D.filled(r, ('files', 'source', 'decided_by', 'decided_at', 'basis'))]
        if bad or not orows:
            raise SystemExit(f'{oc_}: bad rows {bad}')
        own_ceil = {}
        for r in orows:
            # files = <folder under data>/<stem>; the stem takes _ALL, _HS84, _HS85, _HS8542 .xlsx (Taiwan MOF FSCE010R)
            fdir, stem = os.path.split(DATA + '/' + r['files'])
            sums = dict(reversed(line.split()) for line in open(I(fdir + '/SHA256SUMS', f'{r["region"]} own customs exports by HS, checksums')))
            own = {}
            for key, code in (('all', 'ALL'), ('hs84', 'HS84'), ('hs85', 'HS85'), ('hs8542', 'HS8542')):
                fn = f'{stem}_{code}.xlsx'
                path = I(os.path.join(fdir, fn), f'{r["region"]} own customs exports {code} {YEAR} ({r["source"]})')
                if sums.get(fn) != sha256(path):
                    raise SystemExit(f'{path}: SHA256 does not match SHA256SUMS')
                own[key] = own_customs_total(path, YEAR) / 1000.0   # USD -> thousand USD
            own_ceil[r['region']] = own
            S.log(f'own_export_ceiling {r["region"]}: own customs bn ' + ', '.join(f'{k} {v / 1e6:.3f}' for k, v in own.items()))
    defect_rows = []
    # Known BACI defect rows to drop, if the file exists for this base year.
    _dp = BUILD + '/config/s07/' + yf('baci_row_defects.csv')
    if os.path.exists(_dp):
        _dd = pd.read_csv(I(_dp, f'S07 BACI {YEAR} rows dropped as recording defects (stress test B6)'), dtype=str)
        defect_rows = [(r.exporter_iso3, r.importer_iso3, r.hs6) for r in _dd.itertuples()]
    # Run the cleaner with every option set above.
    prep = run_prep(S, hs_rows, composite_set, retained_cfg, flag_isos, fill_csv=fill_csv, fill_reporters=fill_reporters, defects=defect_rows,
                    drop_cash=choices.get('currency_lines', {}).get('value') == CURRENCY_DROP,
                    rx_dir=rx_dir if rx_on else None, rx_extra=rx_extra, prior_x=prior_x, transit_caps=transit_caps, bel_csv=bel_csv,
                    gold_rows=(gold_rows, gold_usd_oz / TROY_OZ_KG) if gold_on else None,
                    rx_high=rx_high, bel_nbb=bel_nbb, surplus_regions=surplus_regions,
                    hkg_dx=choices['hkg_domestic_export_cap']['value'] == HKG_DX_CAP, floor=floor, metal=metal, xcap=xcap, rel_dir=rel_dir, rel_bop=rel_bop, proc=proc,
                    hk_chn=choices.get('hkg_rx_china_by_origin', {}).get('value') == HK_RX_CHN,
                    hub_pool=choices.get('hub_pool_consistency', {}).get('value') == HUB_POOL,
                    room_guard=choices.get('hub_reexport_room_guard', {}).get('value') == HUB_ROOM_GUARD, own_ceil=own_ceil,
                    hub_routed=choices.get('hub_routed_exporter_record', {}).get('value') == HUB_ROUTED)
    S.log('aggregating cleaned BACI to the 32 goods sectors')

    # Sector cells (sector, exporter, importer) in USD million. Electricity (ely) is left to S11
    # and only totalled; sectors outside the goods list are counted as 'other'.
    cells = defaultdict(float)
    ely_world = 0.0
    ely_usa_im = 0.0
    other_value = 0.0
    for e, i, sector, musd in frame_records(prep['clean_bi'], ('e', 'i', 'sector', 'musd')):
        musd = float(musd)
        if sector == ELY:
            ely_world += musd
            if i == 'USA' and e != 'USA':
                ely_usa_im += musd
        elif sector in goods_set:
            cells[(sector, e, i)] += musd
        else:
            other_value += musd
    dropped_rows = []
    # Intra-region trade: a composite keeps it as a diagonal cell (trade between its members);
    # a single-country region's intra rows are dropped (domestic, not trade).
    for r, sector, musd in frame_records(prep['clean_intra'], ('r', 'sector', 'musd')):
        musd = float(musd)
        if r in composite_set:
            if sector == ELY:
                ely_world += musd
            elif sector in goods_set:
                cells[(sector, r, r)] += musd
            else:
                other_value += musd
            continue
        dropped_rows.append((r, sector, musd))
        if sector == ELY:
            ely_world += musd
        elif sector not in goods_set:
            other_value += musd

    # Rows of the output table. VXSB and VFOB are equal here (export taxes are added in S10).
    rows_out = []
    exp_by, imp_by = defaultdict(float), defaultdict(float)
    neg_n = nan_n = 0
    bad_region = []
    world = 0.0
    single_diag = 0.0
    single_diag_n = 0
    for (sector, e, i), v in sorted(cells.items()):
        if abs(v) < DROP:
            continue
        source = 'intra_composite' if e == i else 'baci_all_pairs'
        rows_out.append((sector, e, i, v, v, 'yes', source, 'fob'))
        world += v
        exp_by[sector] += v
        imp_by[sector] += v
        if e == i and e in single_set:
            single_diag += v
            single_diag_n += 1
        if e not in region_ok or i not in region_ok:
            bad_region.append(f'{e}->{i}')
        if v != v:
            nan_n += 1
        elif v < -1e-9:
            neg_n += 1
    # Check H6: the Python cell sum equals the DuckDB goods total, overall and by sector.
    duck_world = (prep['goods_bi_kusd'] + prep['composite_intra_goods_kusd']) / 1000.0
    h6_rel = abs(world - duck_world) / abs(duck_world) if duck_world else 1.0
    h6_xm = h6_xr = 0.0
    for s in goods:
        duck_x = (prep['sec_x_kusd'].get(s, 0.0) + prep['sec_intra_kusd'].get(s, 0.0)) / 1000.0
        duck_m = (prep['sec_m_kusd'].get(s, 0.0) + prep['sec_intra_kusd'].get(s, 0.0)) / 1000.0
        h6_xm = max(h6_xm, abs(exp_by[s] - duck_x), abs(imp_by[s] - duck_m))
        # relative to the sector total (at least 1 USD m): the chunked RX step (P26) sums in another order
        h6_xr = max(h6_xr, abs(exp_by[s] - duck_x) / max(abs(duck_x), 1.0), abs(imp_by[s] - duck_m) / max(abs(duck_m), 1.0))

    out_dir = S.out
    # The I-O table is copied unchanged (S07 changes no I-O cell).
    shutil.copyfile(io06_path, out_dir + '/io_s07.csv.gz')
    S.log('copied io_s06.csv.gz to io_s07.csv.gz without re-gzipping')
    # Output: vxsb_goods_s07r.csv.gz, one row per sector x exporter x importer (USD million, FOB).
    # gzip with mtime 0 so the bytes are the same on every run.
    vx_path = out_dir + '/vxsb_goods_s07r.csv.gz'
    raw_io = open(vx_path, 'wb')
    with gzip.GzipFile(filename='', mode='wb', fileobj=raw_io, mtime=0, compresslevel=9) as gz:
        gz.write(b'sector,exporter,importer,vxsb_musd,vfob_musd,pre_tax,source,basis\n')
        for sector, e, i, vx, vf, pre, source, basis in rows_out:
            gz.write(f'{sector},{e},{i},{fnum(vx)},{fnum(vf)},{pre},{source},{basis}\n'.encode())
    raw_io.close()
    S.log(f'output vxsb_goods_s07r.csv.gz rows {len(rows_out)} bytes {os.path.getsize(vx_path)}')

    # ICIO comparison (report only): ICIO goods exports at basic prices against cleaned BACI FOB,
    # by ICIO pair and against ICIO's ROW. Columns of the S04 table are '<region>_<use>'; they
    # are summed to the destination region. Iceland is an ICIO country inside the model's XWE.
    # ICIO comparison. Not used to set a value.
    S.log(f'reading {io04_path} for the comparison file')
    df = pd.read_csv(io04_path, index_col=0)
    groups = defaultdict(list)
    for col in df.columns:
        if col == 'OUT' or str(col).endswith('_dpabr'):
            continue
        groups[str(col).split('_', 1)[0]].append(col)
    agg = pd.DataFrame({d: df[cs].sum(axis=1) for d, cs in groups.items()})
    del df
    gc.collect()
    econ = icio79 + ['ISL']
    baci_lookup = defaultdict(float)
    for (sector, e, i), v in cells.items():
        # ICIO has oil and gas together as B06.
        if sector in ('oil', 'gas'):
            baci_lookup[('B06', e, i)] += v
        baci_lookup[(sector, e, i)] += v

    def gz_rows(path, header, records):
        raw = open(path, 'wb')
        with gzip.GzipFile(filename='', mode='wb', fileobj=raw, mtime=0, compresslevel=9) as gz:
            gz.write(header)
            for rec in records:
                gz.write(rec)
        raw.close()

    compare_path = out_dir + '/icio_goods_compare_s07r.csv.gz'
    compare_n = 0
    raw = open(compare_path, 'wb')
    with gzip.GzipFile(filename='', mode='wb', fileobj=raw, mtime=0, compresslevel=9) as gz:
        gz.write(b'sector,exporter,importer,icio_basic_musd,baci_fob_musd\n')
        for s in ICIO_GOODS:
            for e in econ:
                series = agg.loc[f'{e}_{s}']
                ee = 'XWE' if e == 'ISL' else e
                for d in econ:
                    if d == e:
                        continue
                    v = float(series[d])
                    if v == 0.0:
                        continue
                    dd = 'XWE' if d == 'ISL' else d
                    baci_v = baci_lookup[(s, ee, dd)]
                    gz.write(f'{s},{ee},{dd},{fnum(v)},{fnum(baci_v)}\n'.encode())
                    compare_n += 1
                row_v = float(series['ROW'])
                if row_v != 0.0:
                    baci_row = sum(baci_lookup[(s, ee, r)] for r in row88)
                    gz.write(f'{s},{ee},ROW,{fnum(row_v)},{fnum(baci_row)}\n'.encode())
                    compare_n += 1
            series = agg.loc[f'ROW_{s}']
            for e in econ:
                v = float(series[e])
                if v == 0.0:
                    continue
                ee = 'XWE' if e == 'ISL' else e
                baci_row = sum(baci_lookup[(s, r, ee)] for r in row88)
                gz.write(f'{s},ROW,{ee},{fnum(v)},{fnum(baci_row)}\n'.encode())
                compare_n += 1
    raw.close()
    del agg
    gc.collect()
    S.log(f'comparison rows {compare_n}')

    # trd_icio, rdt_icio, built. Net margin is ICIO trd+rdt minus BaTIS built, same rows.
    # Report only: per exporter, ICIO trd and rdt exports and the BaTIS-built value from S09.
    margin = defaultdict(lambda: [0.0, 0.0, 0.0])
    if s09_compare is None:
        S.log('S09 snapshot not built yet at this base year: margin columns of the goods residual report are 0 (report only; '
              'filled when S07 is rerun after S09)')
    with (gzip.open(s09_compare, 'rt', newline='') if s09_compare else io.StringIO('sector,kind\n')) as fh:
        for row in csv.DictReader(fh):
            if row['sector'] not in ('trd', 'rdt'):
                continue
            if row['kind'] not in ('icio_pair', 'row_export'):
                continue
            slot = 0 if row['sector'] == 'trd' else 1
            margin[row['exporter']][slot] += float(row['icio_musd'])
            margin[row['exporter']][2] += float(row['built_musd'])
    margin_rows = []
    for exporter in sorted(margin):
        trd, rdt, built = margin[exporter]
        margin_rows.append(dict(
            exporter=exporter, trd_icio_musd=fnum(trd), rdt_icio_musd=fnum(rdt),
            excess_musd=fnum(trd + rdt), built_musd=fnum(built), net_musd=fnum(trd + rdt - built),
            note='Net is ICIO trd+rdt minus BaTIS built on icio_pair and row_export. Not subtracted from VXSB.',
        ))

    # Write a small CSV report into the stage output folder.
    def write_csv(name, recs, cols):
        path = out_dir + '/' + name
        with open(path, 'w', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=cols, lineterminator='\n')
            w.writeheader()
            w.writerows(recs)
        S.log(f'output {name}: {len(recs)} rows')

    # Re-export residual report (report only): per exporter,
    # residual = BACI goods exports (27 merchandise industries) - ICIO goods exports - net margin,
    # net margin = ICIO trd + rdt exports - BaTIS-built services exports (from S09).
    goods_27 = set(GOODS_27)
    ind_set = set(ICIO_INDUSTRIES)
    icio_goods = defaultdict(float)
    with gzip.open(compare_path, 'rt', newline='') as fh:
        for row in csv.DictReader(fh):
            if row['exporter'] == 'ROW' or row['sector'] not in ind_set:
                continue
            icio_goods[row['exporter']] += float(row['icio_basic_musd'])
    baci_27 = defaultdict(float)
    for (sector, e, _i), v in cells.items():
        if abs(v) < DROP or sector not in goods_27:
            continue
        baci_27[e] += v
    # ISL is inside XWE in BACI and is labeled XWE in the goods comparison. Its margin row stays ISL.
    residual_keys = set(region_order) | set(icio_goods) | set(margin) | set(baci_27)
    residual_rows = []
    for e in sorted(residual_keys):
        group = 'icio' if e in icio_set else 'no_icio'
        b = baci_27.get(e, 0.0)
        ic = icio_goods.get(e, 0.0)
        trd, rdt, built = margin.get(e, (0.0, 0.0, 0.0))
        gross = trd + rdt
        net = gross - built
        note = ''
        if e == 'XWE':
            note = 'ICIO goods on this row are ISL, labeled XWE. BACI is the whole XWE composite.'
        elif e == 'ISL':
            note = 'ISL is not an S01 region. Its goods are inside XWE. Margin only.'
        residual_rows.append(dict(
            exporter=e, group=group, baci_fob_musd=b, icio_goods_musd=ic,
            margin_icio_musd=gross, margin_built_musd=built, margin_net_musd=net,
            residual_musd=b - ic - net, note=note,
        ))
    icio_residual = [r for r in residual_rows if r['group'] == 'icio']
    icio_residual_sorted = sorted(icio_residual, key=lambda r: -r['residual_musd'])
    no_icio_residual = sum(r['residual_musd'] for r in residual_rows if r['group'] == 'no_icio')
    icio_residual_sum = sum(r['residual_musd'] for r in icio_residual)
    write_csv(
        'reexport_residual_s07r.csv',
        [dict(
            exporter=r['exporter'], group=r['group'],
            baci_fob_musd=fnum(r['baci_fob_musd']), icio_goods_musd=fnum(r['icio_goods_musd']),
            margin_icio_musd=fnum(r['margin_icio_musd']), margin_built_musd=fnum(r['margin_built_musd']),
            margin_net_musd=fnum(r['margin_net_musd']), residual_musd=fnum(r['residual_musd']),
            note=r['note'],
        ) for r in residual_rows],
        ['exporter', 'group', 'baci_fob_musd', 'icio_goods_musd', 'margin_icio_musd',
         'margin_built_musd', 'margin_net_musd', 'residual_musd', 'note'],
    )
    # Intra-region trade of single-country regions that was dropped (domestic re-imports), by region and sector.
    dropped_goods = [(r, s, v) for r, s, v in dropped_rows if s in goods_set and abs(v) >= DROP]
    dropped_by = defaultdict(float)
    for r, _s, v in dropped_goods:
        dropped_by[r] += v
    dropped_total = sum(dropped_by.values())
    write_csv(
        'reimport_dropped_s07r.csv',
        [dict(region=r, sector=s, musd=fnum(v), reason='single-country diagonal dropped')
         for r, s, v in sorted(dropped_rows, key=lambda t: (t[0], t[1])) if abs(v) >= DROP],
        ['region', 'sector', 'musd', 'reason'],
    )
    write_csv(
        'margin_excess_s07r.csv', margin_rows,
        ['exporter', 'trd_icio_musd', 'rdt_icio_musd', 'excess_musd', 'built_musd', 'net_musd', 'note'],
    )

    # Checks. Each S.check records id, text, 'hard' (fails the stage) or 'report', value,
    # threshold, pass flag, the rule it follows and detail.
    # ---------------------------------------------------------------- checks
    # S07-H1: every HS6 maps to a goods sector or ely, no unmapped country, S19 maps to TWN,
    # oil and gas lines in place and no value outside the goods sectors.
    h1_ok = (abs(prep['hs_gap']) < 1e-6 and prep['hs_n'] == 0 and not dup_hs and not bad_share
             and prep['unmapped_value'] == 0 and prep['s19_region'] == 'TWN' and oil_ok
             and not outside and abs(other_value) < 1e-6)
    S.check(
        'S07-H1',
        'Every BACI HS6 maps to one of the 32 goods sectors or to ely, with share 1. No unmapped value',
        'hard',
        f'unmapped HS value {prep["hs_gap"]:.3f} kUSD across {prep["hs_n"]} codes; unmapped country {prep["unmapped_value"]:.3f} kUSD; '
        f'outside sectors {len(outside)}; other value {other_value:.6f}',
        '0 unmapped; share 1; S19 = TWN; ely is the only non-goods sector',
        h1_ok, 'goods_sectors; mixed_sectors',
        f'S19 -> {prep["s19_region"] or "UNMAPPED"}. Outside {outside[:8]}',
    )
    # S07-H5: oil and gas sectors hold exactly their HS lines; no ICIO B06 sector is written.
    h5_gap = max(prep['h5_oil_gap'], prep['h5_gas_gap'])
    b06_left = sum(1 for sector, _e, _i, _v, _vf, _p, _s, _b in rows_out if sector == 'B06')
    S.check(
        'S07-H5',
        'Oil equals HS 270900 and 271410, and gas equals HS 271111, 271121 and the remapped 270500, on every pair, to 1e-6. No B06 sector is written',
        'hard',
        f'max abs gap {h5_gap:.3e}; wrong-parent kUSD {prep["wrong_parent_kusd"]:.3e}; B06 rows {b06_left}',
        '1e-6 USD million; 0 B06 rows',
        h5_gap <= 1e-6 and prep['wrong_parent_kusd'] == 0 and b06_left == 0,
        'b06_split', 'Oil HS 270900 and 271410. Gas HS 271111, 271121 and 270500.',
    )
    S.check(
        'S07-H6',
        'World VXSB equals the DuckDB sum of cleaned bilateral goods plus composite-only intra, with ely excluded, '
        'and each sector export and import equals that DuckDB sector sum',
        'hard',
        f'written {world:.6f}; duckdb {duck_world:.6f}; relative gap {h6_rel:.3e}; max sector gap {h6_xm:.3e} USD million, '
        f'relative {h6_xr:.3e}',
        'relative 1e-9, world and each sector (sector total at least 1 USD million)',
        h6_rel <= 1e-9 and h6_xr <= 1e-9, Q_BAL,
        'The sector figure is an HS-level DuckDB sum against the pair-level sum. Summation order moves the last digits (beta v4 dry run 2: '
        '1.6e-5 USD million after the chunked P26 RX step, about 1e-11 of the sector); a dropped HS line would be far above 1e-9.',
    )
    prep_fail = [c for c in prep['prep_checks'] if c['kind'] == 'hard' and not c['passed']]
    # S07-H7: no negative cell, and for each hub the change of world bilateral trade equals
    # -(funded + funded - added): hub -> dest and origin -> hub each fall by funded, and
    # origin -> dest rises by 'added' (the part with origin <> dest), less what the room guard withheld.
    h7_hub = True
    h7_bits = []
    for hub in ('HKG', 'NLD', 'SGP'):
        st = prep['hub_stats'][hub]
        change = st['flows_after'] - st['flows_before']
        # choice hub_reexport_room_guard: the part of 'added' the guard withheld never reaches origin -> dest
        formula = -(st['funded'] + st['funded'] - st['added']) - st.get('withheld', 0.0)
        gap = abs(change - formula)
        h7_bits.append(f'{hub} gap {gap:.6f} kUSD')
        if gap > 1.0:
            h7_hub = False
    h7_ok = h7_hub and prep['neg_n'] == 0 and not prep_fail
    S.check(
        'S07-H7',
        'No negative cleaned BACI cell; each hub conserves value within 1 thousand USD',
        'hard',
        f'negative cells {prep["neg_n"]} min {prep["neg_min"]:.3e}; ' + '; '.join(h7_bits) + f'; prep hard fails {len(prep_fail)}',
        '0 negative cells below -1e-6 kUSD; hub gap < 1 kUSD',
        h7_ok, Q_REEX + '; ' + Q_GTAP7,
        'Prep hard failures: ' + ('; '.join(c['id'] + ' ' + c['value'] for c in prep_fail) if prep_fail else 'none'),
    )
    # Retained imports: only hub import cells move, none is raised, everything else is untouched.
    # S07-H15: retained imports only lower hub import cells; all other flows are unchanged.
    ri_rows = []
    h11_bits = []
    h11_ok = True
    for hub in RI.HUBS:
        st = prep['retained'][hub]
        same_other = st['other_before'] == st['other_after']
        h11_ok = h11_ok and same_other and st['raised'] == 0 and st['removed'] >= 0
        h11_bits.append(
            f'{hub} cells lowered {st["cells"]}, raised {st["raised"]}, other flows sum/count '
            f'{"unchanged" if same_other else "CHANGED"}; imports {bn(st["before"] / 1000.0):.3f} -> {bn(st["after"] / 1000.0):.3f} bn '
            f'(gross {bn(st["gross"] / 1000.0):.3f}; after/gross {st["after"] / st["gross"]:.4f}; '
            f'fitted all-goods ratio {st["overall"]:.4f}; published ratio {st["published"]:.4f})')
        for exp_, sec_, g_, c_, f_, fb_ in st['by_origin_sector']:
            ri_rows.append(dict(hub=hub, exporter=exp_, sector=sec_, gross_musd=fnum(g_), before_musd=fnum(c_),
                                after_musd=fnum(f_), removed_musd=fnum(c_ - f_), fallback_removed_musd=fnum(fb_ or 0)))
    write_csv('retained_imports_s07r.csv', ri_rows,
              ['hub', 'exporter', 'sector', 'gross_musd', 'before_musd', 'after_musd', 'removed_musd', 'fallback_removed_musd'])
    S.check(
        'S07-H15',
        'Hub imports become retained imports: only cells with HKG, SGP or NLD as importer change, none is raised, '
        'and the sum and count of every other BACI flow are unchanged',
        'hard', '; '.join(h11_bits), '0 raised; other flows identical', h11_ok, Q_RET,
        'Per-cell detail by hub, exporter and sector in retained_imports_s07r.csv. fallback_removed_musd is the part '
        'removed with an HS2-wide (HKG) or all-goods ratio because the finer cell had no published import.',
    )
    # S07-H16: flag-registry ship rows are gone; the dropped value is logged by registry country.
    ships = prep['ships']
    S.check(
        'S07-H16',
        'Vessel trade (HS 8901-8906) to or from an open registry (config/s07/flag_registries.csv) is out of the BACI table',
        'hard', f'dropped {bn(ships["value"] / 1000.0):.3f} bn in {ships["rows"]} rows; rows left {ships["left"]}', '0 rows left',
        ships['left'] == 0, 'GTAP 12 ch.10B (ships); QA review D-01, C-06',
        'By registry, bn: ' + ', '.join(f'{c} {bn(v / 1000.0):.3f}' for c, v in ships['by_iso']),
    )
    # Defect rows (report) and their ledger entries.
    dfx = prep['defects']
    S.check('S07-Rdefect', 'Stress test B6: BACI rows listed in config/s07/baci_row_defects_<year>.csv (value or tonnes a recording '
            'defect) dropped before the region sums', 'report', f'{bn(dfx["value"] / 1000.0):.3f} bn in {dfx["rows"]} rows', 'n/a', True,
            'GTAP 12 ch.9 (screened reconciled trade); stress test SG-05',
            '; '.join(f'{e}->{m} {h} {v / 1000.0:.1f} USD m' for e, m, h, v in dfx['items']) or 'none')
    for e, m, h, v in dfx['items']:
        S.adjust(e, f'exports to {m}, HS {h} (USD million)', fnum(v / 1000.0), '0', 'BACI-ROW-DEFECT',
                 'GTAP 12 ch.9 (screened trade); stress test B6 SG-05', 'baci_row_defect')
    for c, v in ships['by_iso']:
        S.adjust(c, 'shp (HS 8901-8906, USD million)', '', fnum(-v / 1000.0), 'FLAG-REGISTRY-SHIPS',
                 'GTAP 12 ch.10B (ships); QA review D-01', 'flag_registry_ships')
    # beta v4 P13: country pairs absent from BACI 2022 on every line, filled from BACI 2021 (choice absent_pairs_fill)
    # S07-R18: report of absent pairs filled from an earlier BACI year; pairs of 100 USD million or more go to the ledger.
    fill = prep['fill']
    write_csv('absent_pairs_filled_s07r.csv',
              [dict(exporter=e, importer=m, musd=fnum(v / 1000.0), hs27_musd=fnum(v27 / 1000.0)) for e, m, v, v27 in fill['pairs']],
              ['exporter', 'importer', 'musd', 'hs27_musd'])
    S.check(
        'S07-R18', f'Beta v4 P13 (choice absent_pairs_fill; labelled departure): country pairs with no BACI {YEAR} row on any HS line and rows in '
        f'BACI {FILL_LABEL} (' + (f'neither partner a {YEAR} Comtrade reporter released before {BACI_CUTOFF}' if REPORTER_GUARD else 'no partner check') + f'), entered at {FILL_LABEL} HS6 value x the world {YEAR}/{FILL_LABEL} growth of the HS2 chapter; region pairs by '
        'value (absent_pairs_filled_s07r.csv)', 'report',
        f'{len(fill["pairs"])} region pairs, {bn(fill["value_kusd"] / 1000.0):.3f} bn ({FILL_LABEL} value {bn(fill["value_year_kusd"] / 1000.0):.3f} bn) in {fill["rows"]} rows' + ('' if len(FILL_YEARS) == 1 else '; by fill year ' + ', '.join(f'{y} {bn(v / 1000.0):.2f} bn' for y, v in fill.get('by_year', []))),
        '', True, 'absent_pairs_fill; GTAP 7 ch.9A p.6 (selects reports, silent on gaps)',
        '; '.join(f'{e}->{m} {bn(v / 1000.0):.2f} (HS27 {bn(v27 / 1000.0):.2f})' for e, m, v, v27 in fill['pairs'][:25]),
    )
    for e, m, v, _v27 in fill['pairs']:
        if v / 1000.0 >= 100.0:
            S.adjust(f'{e}->{m}', f'all goods (BACI {FILL_LABEL} x HS2 growth, USD million)', '0', fnum(v / 1000.0), 'ABSENT-PAIR-FILL',
                     'beta v4 P13; labelled departure', 'absent_pairs_fill')
    # beta v4 P22: the currency line HS 490700 out of merchandise trade (choice currency_lines)
    # S07-H19: the currency line HS 490700 is gone (hard when anything was dropped).
    cash = prep['cash']
    S.check(
        'S07-H19', 'Beta v4 P22 (choice currency_lines; IMTS 2010 excludes currency in circulation and securities): HS 490700 is out of the BACI '
        'table', 'hard' if cash['rows'] else 'report', f'dropped {bn(cash["value_kusd"] / 1000.0):.3f} bn in {cash["rows"]} rows; rows left {cash["left"]}',
        '0 rows left', cash['left'] == 0, 'currency_lines; labelled departure (GTAP silent)',
        'Largest pairs, USD m: ' + ', '.join(f'{a}->{b} {v / 1000.0:.1f}' for a, b, v in cash['top']),
    )
    for a, b, v in cash['top']:
        if v / 1000.0 >= 100.0:
            S.adjust(f'{a}->{b}', 'pap (HS 490700, USD million)', fnum(v / 1000.0), '0', 'CURRENCY-HS490700',
                     'beta v4 P22; IMTS 2010', 'currency_lines')
    # beta v4 P26 tier 1: Comtrade RX reporters' re-exports reassigned to the origin (choice reexport_comtrade_rx)
    # Comtrade re-export option: per-region report and S07-H20, which checks that each region's
    # exports fell by exactly the funded re-exports (relative 1e-6).
    rxs = prep['rx_stats']
    write_csv('reexport_rx_tier1_s07r.csv',
              [dict(region=r, exports_before_musd=fnum(s['exports_before'] / 1000.0), removed_musd=fnum(s['funded'] / 1000.0),
                    origin_to_dest_musd=fnum(s['added'] / 1000.0), back_to_origin_region_musd=fnum(s['intra'] / 1000.0),
                    exports_after_musd=fnum(s['exports_after'] / 1000.0)) for r, s in sorted(rxs.items(), key=lambda kv: -kv[1]['funded'])],
              ['region', 'exports_before_musd', 'removed_musd', 'origin_to_dest_musd', 'back_to_origin_region_musd', 'exports_after_musd'])
    rx_bad = [r for r, s in rxs.items() if abs((s['exports_before'] - s['exports_after']) - s['funded']) > 1e-6 * max(1.0, s['exports_before'])]
    S.check('S07-Rrxcarried', 'GTAP finding F4 (8 Dec 2026): regions whose Comtrade RX / X shares by HS2 are carried from an earlier year because this year\'s RX file does not report them (config/s07/rx_share_carried_<year>.csv)',
            'report', len(RX_CARRIED), 'listed rows', True, 'reexport_comtrade_rx',
            '; '.join(f'{r_} (code {c_}) from {y_}: {n_} HS2 shares' for r_, c_, y_, n_ in RX_CARRIED) or 'none')
    S.check('S07-H20', 'Beta v4 P26 tier 1 (choice reexport_comtrade_rx; Aguiar et al. 2025 p.12, GTAP 7 ch.9A p.9A-2; Comtrade RX as the national '
            'data is our choice of source): each reporter\'s exports fall by exactly the re-exports funded from its imports (removal capped by '
            'sector at BACI exports above the prior\'s exports; HS 27 left to S11)', 'hard' if rxs else 'report',
            f'{len(rxs)} regions; removed {bn(sum(s["funded"] for s in rxs.values()) / 1000.0):.3f} bn; {len(rx_bad)} mismatches',
            '0 mismatches', not rx_bad, 'reexport_comtrade_rx; reexport_rx_usa_bel',
            '; '.join(f'{r} {bn(s["funded"] / 1000.0):.2f}' for r, s in sorted(rxs.items(), key=lambda kv: -kv[1]['funded'])[:20])
            + ('; left out: ' + ', '.join(f'{iso} ({why})' for _c, iso, why in prep['rx_left']) if prep['rx_left'] else ''))
    for r, s in rxs.items():
        if s['funded'] / 1000.0 >= 100.0:
            S.adjust(r, 'goods exports (Comtrade RX re-exports to the origin, USD million)', fnum(s['exports_before'] / 1000.0),
                     fnum(s['exports_after'] / 1000.0), 'REEXPORT-RX-TIER1', 'beta v4 P26; Aguiar et al. 2025 p.12', 'reexport_comtrade_rx')
    # beta v4 P18: transit regions' imports capped at national merchandise imports (choice transit_import_cap)
    # S07-R21: transit import caps applied, per region (before -> after, factor, excluded lines kept).
    tr = prep['transit']
    S.check('S07-R21', 'Beta v4 P18 (choice transit_import_cap; GTAP 7 ch.9A pp.9A-1 to 9A-3, the more reliable report): transit regions\' '
            'BACI imports outside energy and precious-metal lines capped at each source total (WTO merchandise imports, CIF, '
            'or national-accounts/BoP goods imports, FOB, as in the cap file), divided by its CIF/FOB ratio (checked by S07-H21v)', 'report',
            f'{sum(1 for x in tr if x[3] < 1)} of {len(tr)} capped; {bn(sum(b - min(b, c) for _r, b, c, _k, _e in tr) / 1000.0):.3f} bn removed', '', True,
            'transit_import_cap', '; '.join(f'{r} {bn(b / 1000.0):.2f} -> {bn(min(b, c) / 1000.0):.2f} (x{k:.3f}; excluded lines {bn(e / 1000.0):.2f})'
                                            for r, b, c, k, e in tr))
    for r, b, c, k, e in tr:
        if k < 1:
            S.adjust(r, 'goods imports outside energy and precious metals (USD million)', fnum(b / 1000.0), fnum(c / 1000.0),
                     'TRANSIT-IMPORT-CAP', 'beta v4 P18; GTAP 7 ch.9A pp.9A-1 to 9A-3', 'transit_import_cap')
    # S07-Rreliab: reliability pick report; regions moved by 0.1 bn (100,000 thousand USD) or more.
    rl = prep.get('rel')
    if rl:
        ch_e = sorted(((e, b, a) for e, b, a in rl['by_exp'] if abs(a - b) >= 100000.0), key=lambda t: -abs(t[2] - t[1]))
        ch_i = sorted(((e, b, a) for e, b, a in rl['by_imp'] if abs(a - b) >= 100000.0), key=lambda t: -abs(t[2] - t[1]))
        S.check('S07-Rreliab', 'Stress test B8 option B (choice mirror_reliability_pick; GTAP 7 ch.9A pp.9A-1 to 9A-3, Gehlhar): country pairs both '
                'partners report take the report of the more reliable reporter (reliability index: the share of its reported trade its partners '
                f'confirm within {REL.TOL:.0%}, CIF/FOB factor {rl["cif"]:.4f} from the data); BACI HS6 mix kept; energy and precious-metal lines keep BACI; exporters and importers '
                'moved by 0.1 bn or more, bn before -> after', 'report', rl['n_pairs'], 'n/a', True, 'mirror_reliability_pick',
                f'world {bn(rl["before"] / 1000.0):.1f} -> {bn(rl["after"] / 1000.0):.1f} bn; importer reports {bn(rl["sides"].get("importer", 0) / 1000.0):.0f} bn, exporter reports '
                f'{bn(rl["sides"].get("exporter", 0) / 1000.0):.0f} bn; {len(rl["out_of_bounds"])} pairs outside {REL.BOUNDS} kept at BACI; exporters: '
                + '; '.join(f'{e} {bn(b / 1000.0):.2f} -> {bn(a / 1000.0):.2f}' for e, b, a in ch_e[:30]) + '; importers: '
                + '; '.join(f'{e} {bn(b / 1000.0):.2f} -> {bn(a / 1000.0):.2f}' for e, b, a in ch_i[:30])
                + '; importers held at max(BACI, own BoP x CIF/FOB) (retained imports): '
                + ('; '.join(f'{i} {bn(a / 1000.0):.1f} -> {bn(t / 1000.0):.1f} (BACI {bn(b / 1000.0):.1f})' for i, b, a, t, _k in sorted(rl.get('hub_cut', []), key=lambda z: z[3] - z[2])) or 'none'))
        S.write('reliability_index_s07r.csv', pd.DataFrame(
            [dict(code=c, iso3=rl['codes'].get(c, ''), ri_exports=rl['ri_x'].get(c), ri_imports=rl['ri_m'].get(c)) for c in sorted(set(rl['ri_x']) | set(rl['ri_m']))]))
        for e, b, a in ch_e:
            S.adjust(e, 'goods exports on pairs both report (BACI -> more reliable report, USD million)', fnum(b / 1000.0), fnum(a / 1000.0),
                     'MIRROR-RELIABILITY-PICK', 'stress test B8 option B; GTAP 7 ch.9A pp.9A-1 to 9A-3', 'mirror_reliability_pick')
    # S07-Rhkchn: China twin Part B (choice hkg_rx_china_by_origin)
    hc_ = prep.get('hk_chn')
    S.check('S07-Rhkchn', 'China twin B (choice hkg_rx_china_by_origin; GTAP 7 ch.9A, Aguiar et al. 2022): Hong Kong re-exports to China by '
            'origin (C&SD rx_od) rerouted onto origin -> CHN from the HKG retained-import deletions, capped at CHN customs, USD bn',
            'report', (f'added {hc_["added"] / 1e6:.3f} bn (wanted {hc_["wanted"] / 1e6:.3f}, scale {hc_["scale"]:.4f}, held back by China\'s record by '
                       f'origin {hc_.get("capped_rec", 0.0) / 1e6:.3f}, no room under China\'s record by origin and HS2 '
                       f'{hc_.get("dropped_no_room", 0.0) / 1e6:.3f}); CHN imports '
                       f'{hc_["chn_before"] / 1e6:.1f} -> {hc_["chn_after"] / 1e6:.1f}' + (f' vs target {hc_["chn_target"] / 1e6:.1f}' if hc_['chn_target'] else ''))
            if hc_ else 'off', '', True, 'hkg_rx_china_by_origin',
            '; '.join(f'{r["origin"]} {r["added"] / 1e6:.2f} (rx {r["rx_cn"] / 1e6:.2f}, hub moved {r["moved_by_hub"] / 1e6:.2f}, deleted {r["deleted"] / 1e6:.2f})'
                      for r in sorted((hc_ or {}).get('rows', []), key=lambda r: -r['added'])[:15]))
    if hc_:
        write_csv('hkg_rx_china_s07r.csv', hc_['rows'], ['origin', 'rx_cn', 'moved_by_hub', 'wanted', 'deleted', 'chn_record', 'room', 'added'])
        for r in hc_['rows']:
            if r['added'] > 0:
                S.adjust(r['origin'], 'goods exports to CHN (HK re-exports by origin, USD million)', 0.0, fnum(r['added'] / 1000.0),
                         'HKG-RX-CHINA-ORIGIN', 'GTAP 7 ch.9A; Aguiar et al. 2022; HK C&SD Trade-IDDS rx_od', 'hkg_rx_china_by_origin')
    # S07-Rroomguard: re-export additions withheld where the importer's own record already counts them (choice
    # hub_reexport_room_guard). Withheld = what the hub steps wanted to add to origin -> destination above the room.
    rg_ = prep.get('room_guard')
    S.check('S07-Rroomguard', 'Hub re-export room guard (choice hub_reexport_room_guard; Gehlhar 2017 slide 3, GTAP 7 ch.9A p.9A-1): '
            're-export additions to origin -> destination capped at the room under the importer\'s own record where the mirror '
            'pick took the importer\'s report, USD bn', 'report',
            (f'{rg_["n_pairs"]} guarded pairs; withheld {sum(r["withheld"] for r in rg_["rows"]) / 1e6:.3f} bn of '
             f'{sum(r["wanted"] for r in rg_["rows"]) / 1e6:.3f} bn wanted on capped pairs') if rg_ else 'off', '', True,
            'hub_reexport_room_guard',
            '; '.join(f'{r["hub"]} {r["origin"]}->{r["dest"]} {r["withheld"] / 1e6:.2f}' for r in (rg_ or {}).get('rows', [])[:20]))
    if rg_:
        write_csv('room_guard_s07r.csv', rg_['rows'], ['hub', 'origin', 'dest', 'wanted', 'rec', 'cur', 'added', 'withheld'])
        by_o = defaultdict(float)
        for r in rg_['rows']:
            by_o[r['origin']] += r['withheld']
        for o, w in sorted(by_o.items()):
            if w > 0:
                S.adjust(o, 'goods exports, hub re-export additions withheld above the importer record (USD million)', fnum(w / 1000.0), 0.0,
                         'HUB-RX-ROOM-GUARD', 'Gehlhar 2017 slide 3; GTAP 7 ch.9A p.9A-1', 'hub_reexport_room_guard')
    # S07-Rownceil / S07-Hownceil: listed exporters scaled to their own customs record by product group (choice
    # own_export_ceiling). The report gives each group's factor and the main routes; the hard check confirms no group
    # ends above its ceiling and no group was raised.
    oc_ = prep.get('own_ceil')
    oc_txt = []
    for x in oc_ or []:
        oc_txt.append(f'{x["region"]} {x["total_before"] / 1e6:.1f} -> {x["total_after"] / 1e6:.1f} bn (own all {x["own_all"] / 1e6:.1f}); '
                      + ', '.join(f'{g["group"]} {g["ours_before"] / 1e6:.1f}->{g["ours_after"] / 1e6:.1f} (own {g["own"] / 1e6:.1f}, k {g["k"]:.4f})'
                                  for g in x['groups'] if g['group'] != 'excl'))
    S.check('S07-Rownceil', 'Own export ceiling (choice own_export_ceiling; GTAP 7 ch.9A p.9A-1, Aguiar et al. 2025 s.3.2.6; our rule): listed '
            'exporters scaled, every route alike, so HS 84, HS 8542, the rest of HS 85 and other goods are each at most their own customs '
            'record, USD bn', 'report', ' | '.join(oc_txt) if oc_ else 'off', '', True, 'own_export_ceiling',
            '; '.join(f'{r["region"]}->{r["importer"]} {r["before"] / 1e6:.1f}->{r["after"] / 1e6:.1f}'
                      for x in (oc_ or []) for r in sorted(
                          [dict(region=x['region'], importer=i, before=sum(q['before'] for q in x['routes'] if q['importer'] == i),
                                after=sum(q['after'] for q in x['routes'] if q['importer'] == i)) for i in {q['importer'] for q in x['routes']}],
                          key=lambda r: -r['before'])[:12]))
    oc_bad = [(x['region'], g['group']) for x in (oc_ or []) for g in x['groups'] if g['group'] != 'excl'
              and (g['ours_after'] > max(g['own'], 0.0) * (1 + 1e-9) + 1e-6 and g['k'] < 1 or g['k'] > 1)]
    S.check('S07-Hownceil', 'Own export ceiling: no product group of a listed exporter ends above its own customs record after the '
            'scaling, and no group is raised', 'hard', ('off' if not oc_ else f'{len(oc_bad)} groups out of bounds {oc_bad}'),
            '0', not oc_bad, 'own_export_ceiling')
    if oc_:
        write_csv('own_export_ceiling_s07r.csv', [g for x in oc_ for g in x['groups']], ['region', 'group', 'own', 'ours_before', 'k', 'ours_after'])
        write_csv('own_export_ceiling_routes_s07r.csv', [r for x in oc_ for r in x['routes']], ['region', 'importer', 'group', 'before', 'after'])
        for x in oc_:
            S.adjust(x['region'], 'goods exports scaled to own customs record by product group (USD million)', fnum(x['total_before'] / 1000.0),
                     fnum(x['total_after'] / 1000.0), 'OWN-EXPORT-CEILING', 'GTAP 7 ch.9A p.9A-1; Aguiar et al. 2025 s.3.2.6; Taiwan MOF customs',
                     'own_export_ceiling')
    # S07-Rhubpool: hub-routed goods counted twice, scaled to the hub pool (choice hub_pool_consistency)
    hp_ = prep.get('hub_pool')
    S.check('S07-Rhubpool', 'Hub-pool consistency (choice hub_pool_consistency; GTAP 7 ch.9A pp.9A-1, 9A-10): exporters whose '
            'origin-based claims on other routes exceed what their own records sent through HKG, SGP and NLD, cut by '
            'min(claims - pool, exports - own total, pool), USD bn', 'report',
            (f'{len(hp_["exporters"])} exporters; {sum(x["cut"] for x in hp_["exporters"]) / 1e6:.3f} bn cut') if hp_ else 'off', '', True,
            'hub_pool_consistency',
            '; '.join(f'{x["exporter"]} cut {x["cut"] / 1e6:.2f} (own total {x["own_total"] / 1e6:.1f}, ours {x["ours_total"] / 1e6:.1f}, '
                      f'pool {x["pool"] / 1e6:.1f}, claims {x["claims"] / 1e6:.1f})' for x in (hp_ or {}).get('exporters', [])))
    if hp_:
        write_csv('hub_pool_s07r.csv', hp_['exporters'], ['exporter', 'own_total', 'ours_total', 'pool', 'claims', 'cut'])
        write_csv('hub_pool_routes_s07r.csv', hp_['routes'], ['exporter', 'importer', 'ours', 'own', 'claim', 'cut'])
        for x in hp_['exporters']:
            S.adjust(x['exporter'], 'goods exports, hub-routed goods counted twice removed (USD million)', fnum(x['ours_total'] / 1000.0),
                     fnum((x['ours_total'] - x['cut']) / 1000.0), 'HUB-POOL-CONSISTENCY', 'GTAP 7 ch.9A pp.9A-1, 9A-10', 'hub_pool_consistency')
    # S07-Rhubrouted: hub-routed goods on exporter-record pairs (choice hub_routed_exporter_record)
    hr_ = prep.get('hub_routed')
    if hr_:
        byo = defaultdict(float)
        for r in hr_['rows']:
            byo[r['origin']] += r['added']
    S.check('S07-Rhubrouted', 'Hub-routed goods on exporter-record pairs put back on origin -> destination (choice hub_routed_exporter_record; '
            'GTAP 7 ch.9A p.9A-1, §9.A.5): HK by C&SD rx_od, NL and SG by the importer-record gap, both out of the retained-import '
            'deletions, USD bn', 'report',
            (f'HK {hr_["added_hk"] / 1e6:.3f} bn (wanted {hr_["wanted_hk"] / 1e6:.3f}); NL+SG {hr_["added_ns"] / 1e6:.3f} bn '
             f'(importer-record gap {hr_["gap_ns"] / 1e6:.3f}); dropped, no HS2 room or HS6 weight {hr_.get("dropped", 0.0) / 1e6:.3f}') if hr_ else 'off', '', True, 'hub_routed_exporter_record',
            '; '.join(f'{o} {v / 1e6:.2f}' for o, v in sorted(byo.items(), key=lambda z: -z[1])[:15]) if hr_ else '')
    if hr_:
        write_csv('hub_routed_s07r.csv', hr_['rows'], ['hub', 'origin', 'dest', 'wanted', 'added'])
        for o, v in sorted(byo.items()):
            if v > 0:
                S.adjust(o, 'goods exports (hub-routed goods on exporter-record pairs, USD million)', 0.0, fnum(v / 1000.0),
                         'HUB-ROUTED-EXPORTER-RECORD', 'GTAP 7 ch.9A p.9A-1 and 9.A.5; HK C&SD rx_od; UN Comtrade pair records', 'hub_routed_exporter_record')
    # S07-Rproc: goods-for-processing round trips removed (choice processing_roundtrip)
    pr_ = prep.get('proc') or []
    S.check('S07-Rproc', 'Goods-for-processing round trips removed, both legs (choice processing_roundtrip; BPM6 10.62-10.64, '
            'GTAP 12 ch.10B): listed pairs and HS prefixes, USD bn', 'report',
            f'{len(pr_)} pairs; {sum(x["out"] + x["back"] for x in pr_) / 1e6:.3f} bn removed' if pr_ else 'off', '', True, 'processing_roundtrip',
            '; '.join(f'{x["region"]}->{x["partner"]} HS {x["prefix"]} {x["out"] / 1e6:.2f}, {x["partner"]}->{x["region"]} {x["back"] / 1e6:.2f}' for x in pr_))
    for x in pr_:
        S.adjust(x['region'], f'goods exports to {x["partner"]} on HS {x["prefix"]} (processing round trip, USD million)', fnum(x['out'] / 1000.0), 0.0,
                 'PROCESSING-ROUNDTRIP', 'BPM6 10.62-10.64; GTAP 12 ch.10B; config/s07/processing_roundtrip', 'processing_roundtrip')
        S.adjust(x['region'], f'goods imports from {x["partner"]} on HS {x["prefix"]} (processing round trip, USD million)', fnum(x['back'] / 1000.0), 0.0,
                 'PROCESSING-ROUNDTRIP', 'BPM6 10.62-10.64; GTAP 12 ch.10B; config/s07/processing_roundtrip', 'processing_roundtrip')
    # S07-Rxcap: exporter cap report; value removed = (before - excluded lines) x (1 - k).
    xc = prep.get('xcap') or []
    S.check('S07-Rxcap', 'Stress test B8 (choice exporter_own_customs_cap; GTAP 7 ch.9A pp.9A-1 to 9A-3, the more reliable report): listed '
            f'exporters\' goods exports outside the main energy lines and gold scaled to at most {EXPORTER_CAP_MARGIN} x '
            'the same lines in their own UN Comtrade report (FOB)', 'report',
            f'{sum(1 for x in xc if x[3] < 1)} of {len(xc)} capped; {bn(sum((b - e) * (1 - k) for _r, b, _o, k, e in xc) / 1000.0):.3f} bn removed' if xc else 'off',
            '', True, 'exporter_own_customs_cap',
            '; '.join(f'{r} {bn((b - e) / 1000.0):.2f} own {bn(o / 1000.0):.2f} (x{k:.3f}; energy and gold lines {bn(e / 1000.0):.2f} kept)' for r, b, o, k, e in xc))
    for r, b, o, k, e in xc:
        if k < 1:
            S.adjust(r, 'goods exports outside the main energy lines and gold (USD million)', fnum((b - e) / 1000.0), fnum((b - e) * k / 1000.0),
                     'EXPORTER-OWN-CUSTOMS-CAP', 'stress test B8; GTAP 7 ch.9A pp.9A-1 to 9A-3', 'exporter_own_customs_cap')
    # S07-H21v: each transit cap's CIF/FOB ratio must match the source's valuation
    # (FOB sources ratio 1, CIF sources ratio above 1). Hard at base years after 2022.
    tv_bad = [reg for reg, basis, _ev, ratio in TRANSIT_VALUATION
              if not ((basis == 'FOB' and ratio == 1.0) or (basis == 'CIF' and ratio > 1.0))]
    S.check('S07-H21v', 'Source valuation: each transit-cap CIF/FOB ratio matches how the source values the total (national accounts '
            'and BoP: FOB, ratio 1; WTO merchandise imports: CIF, ratio above 1, unless the WTO metadata says f.o.b.)',
            'hard' if TRANSIT_VALUATION and YEAR != 2022 else 'report',
            '; '.join(f'{reg} {basis} ratio {ratio:.4f} ({ev[:70]})' for reg, basis, ev, ratio in TRANSIT_VALUATION) or 'off',
            'ratio consistent with the source valuation', not tv_bad, 'transit_import_caps_v5 (url column; ' + WTO_META_ZIP + ')',
            ' '.join(tv_bad))
    # beta v4 P39: unrecorded dore re-exports rerouted from the origin (choice gold_reexport)
    # S07-R22: v4 gold re-export report and ledger rows.
    gd = prep['gold']
    S.check('S07-R22', f'Beta v4 P39 (choice gold_reexport; labelled departure, P26 style): gold exports above recorded imports plus mine output '
            f'({GOLD_SRC} kg at the Pink Sheet {YEAR} price {gold_usd_oz:.2f} USD/oz) rerouted from the listed origin', 'report',
            f'{bn(sum(g["moved"] for g in gd) / 1000.0):.3f} bn moved', '', True, 'gold_reexport',
            '; '.join(f'{g["region"]} exports {bn(g["exports"] / 1000.0):.3f} bn, imports {bn(g["imports"] / 1000.0):.3f}, mine {bn(g["mine"] / 1000.0):.3f}, '
                      f'{bn(g["moved"] / 1000.0):.3f} bn moved to {g["origin"]} (x{g["factor"]:.3f})' for g in gd) or 'off')
    for g in gd:
        if g['moved'] > 0:
            S.adjust(g['region'], 'gold exports (HS 7108, USD million)', fnum(g['exports'] / 1000.0), fnum((g['exports'] - g['moved']) / 1000.0),
                     'GOLD-REEXPORT', 'beta v4 P39; labelled departure', 'gold_reexport')
    # beta v5 G: metal re-exports capped at max(own customs, mine + imports), dropped or rerouted (choice gold_reexport)
    # v5 metal re-export report (metal_reexport_s07r.csv) and its checks.
    md = prep['metal']
    write_csv('metal_reexport_s07r.csv',
              [dict(region=g['region'], hs_prefix=g['prefix'], origin=g['origin'], exports_musd=fnum(g['exports'] / 1000.0),
                    imports_musd=fnum(g['imports'] / 1000.0), mine_musd=fnum(g['mine'] / 1000.0), own_customs_musd=fnum(g['own'] / 1000.0),
                    ceiling_musd=fnum(g['ceiling'] / 1000.0), moved_musd=fnum(g['moved'] / 1000.0), exports_after_musd=fnum(g['after'] / 1000.0))
               for g in md],
              ['region', 'hs_prefix', 'origin', 'exports_musd', 'imports_musd', 'mine_musd', 'own_customs_musd', 'ceiling_musd',
               'moved_musd', 'exports_after_musd'])
    # A row fails when its exports end more than 0.2 bn above the ceiling, unless it is a
    # reroute row whose remaining excess is the exports to the origin (which are kept).
    m_bad = [g for g in md if g['after'] - g['ceiling'] > METAL_CEILING_TOL_MUSD * 1000.0
             and not (g['origin'] != 'drop' and g['after'] - g['ceiling'] <= g['exports'] - g['moved'] - g['ceiling'] + 1e-6)]
    S.check('S07-H23', 'Beta v5 G (choice gold_reexport = metal re-export; labelled departure, our application of GTAP 7 ch.9A pp.9A-1 to 9A-3): '
            'after the step, no listed region\'s exports on its HS prefix are more than 0.2 bn above its ceiling, max(own customs exports '
            f'(UN Comtrade {YEAR}), mine output ({GOLD_SRC} kg at the Pink Sheet {YEAR} price) + recorded imports); exports to a reroute origin stay',
            'hard' if md else 'report',
            f'{len(md)} rows; {bn(sum(g["moved"] for g in md) / 1000.0):.3f} bn moved ({bn(sum(g["moved"] for g in md if g["origin"] == "drop") / 1000.0):.3f} dropped); '
            f'{len(m_bad)} above ceiling', '0 above ceiling + 0.2 bn', not m_bad, f'gold_reexport (metal_reexport_{YEAR}.csv)',
            '; '.join(f'{g["region"]} {g["prefix"]} {bn(g["exports"] / 1000.0):.2f} -> {bn(g["after"] / 1000.0):.2f} bn (ceiling {bn(g["ceiling"] / 1000.0):.2f}; '
                      f'{"dropped" if g["origin"] == "drop" else "to " + g["origin"]})' for g in md) or 'off')
    for g in md:
        if g['moved'] > 0:
            S.adjust(g['region'], f'exports HS {g["prefix"]} (USD million)', fnum(g['exports'] / 1000.0), fnum((g['exports'] - g['moved']) / 1000.0),
                     'METAL-REEXPORT-DROP' if g['origin'] == 'drop' else 'METAL-REEXPORT-REROUTE', 'beta v5 G; labelled departure', 'gold_reexport')
    # beta v5 T1: the HKG domestic-export cap, the high-share relaxation and the import-surplus test
    # S07-R24: HKG domestic-export cap report and ledger row.
    hd = prep['hkg_dx']
    S.check('S07-R24', 'Beta v5 T1 (choice hkg_domestic_export_cap; Aguiar et al. 2025 p.12, GTAP 7 ch.9A §9.A.6): HKG exports above C&SD '
            'domestic exports (Trade-IDDS, by destination and HS2) moved to the origin by the HK origin weights; HKG imports left to the '
            'retained-import step', 'report',
            (f'HKG exports {bn(hd["exports_before"] / 1000.0):.3f} -> {bn(hd["exports_after"] / 1000.0):.3f} bn; funded {bn(hd["funded"] / 1000.0):.3f} bn '
             f'(back to the origin region {bn(hd["intra"] / 1000.0):.3f})') if hd else 'off', '', True, 'hkg_domestic_export_cap',
            ('Largest HKG chapters left, bn: ' + ', '.join(f'{h} {bn(v / 1000.0):.3f}' for h, v in hd['by_hs2'])) if hd else '')
    if hd:
        S.adjust('HKG', 'goods exports above C&SD domestic exports (USD million)', fnum(hd['exports_before'] / 1000.0),
                 fnum(hd['exports_after'] / 1000.0), 'HKG-DOMESTIC-EXPORT-CAP', 'beta v5 T1; Aguiar et al. 2025 p.12', 'hkg_domestic_export_cap')
    # S07-H25: each import-surplus region's exports fell by exactly the funded re-exports (relative 1e-6).
    sp = prep['surplus']
    sp_bad = [r for r, st in sp.items() if abs((st['exports_before'] - st['exports_after']) - st['funded']) > 1e-6 * max(1.0, st['exports_before'])]
    S.check('S07-H25', 'Beta v5 T1 (choice reexport_import_surplus; GTAP 7 ch.9A p.9A-2): each listed non-reporter\'s exports fall by exactly the '
            're-exports funded from its imports (sectors with imports at least exports; exports above the prior, at most the imports; HS 27 and 71 out)',
            'hard' if sp else 'report', f'{len(sp)} regions; removed {bn(sum(st["funded"] for st in sp.values()) / 1000.0):.3f} bn; {len(sp_bad)} mismatches',
            '0 mismatches', not sp_bad, 'reexport_import_surplus', '; '.join(f'{r} {bn(st["funded"] / 1000.0):.3f}' for r, st in sp.items()) or 'off')
    for r, st in sp.items():
        if st['funded'] / 1000.0 >= 50.0:
            S.adjust(r, 'goods exports (import-surplus re-exports to the origin, USD million)', fnum(st['exports_before'] / 1000.0),
                     fnum(st['exports_after'] / 1000.0), 'REEXPORT-IMPORT-SURPLUS', 'beta v5 T1; Aguiar et al. 2025 p.12', 'reexport_import_surplus')
    # beta v5 B: the importer floor at own customs totals
    # Importer floor report (importer_floor_s07r.csv) and checks S07-H26, S07-H26v, S07-H27.
    fo = prep['floor']
    write_csv('importer_floor_s07r.csv',
              [dict(region=f['region'], baci_before_musd=fnum(f['before'] / 1000.0), customs_target_musd=fnum(f['target'] / 1000.0),
                    added_musd=fnum(f['added'] / 1000.0), gap_factor=fnum(f['factor']), unplaced_musd=fnum(f['unplaced'] / 1000.0),
                    customs_total_fob_musd=fnum(f.get('total', 0.0) / 1000.0), reimports_musd=fnum(f.get('own', 0.0) / 1000.0),
                    unmapped_partners_musd=fnum(f.get('unmapped', 0.0) / 1000.0), partner_capped_musd=fnum(f.get('capped', 0.0) / 1000.0),
                    capped_partners='; '.join(f'{p} exports {x / 1e3:.1f} own customs {c / 1e3:.1f} top-up {a / 1e3:.1f} kept {r / 1e3:.1f}'
                                              for p, x, c, a, r in f.get('capped_by', []))) for f in fo],
              ['region', 'baci_before_musd', 'customs_target_musd', 'added_musd', 'gap_factor', 'unplaced_musd', 'customs_total_fob_musd',
               'reimports_musd', 'unmapped_partners_musd', 'partner_capped_musd', 'capped_partners'])
    # a row passes when it was not short, or lands on its target (the partner x HS2 gaps cover the shortfall: factor < 1),
    # or every gap is filled (factor 1); the value with no HS6 line to sit on (unplaced) may be at most 0.1% of the target
    f_bad = [f['region'] for f in fo
             if not (f['before'] >= f['target']
                     or (abs(f['unplaced']) <= 1e-3 * f['target']
                         and (f['factor'] >= 1.0 - 1e-12
                              or abs(f['before'] + f['added'] + f['unplaced'] + f.get('capped', 0.0) - f['target']) <= 1e-6 * f['target'])))]
    S.check('S07-H26', 'Beta v5 B (choice importer_floor; GTAP 7 ch.9A pp.9A-1 to 9A-3, the more reliable report; the mirror of P18): each listed '
            f'importer\'s BACI imports outside energy and precious metals reach its own customs total of those lines (UN Comtrade {YEAR}, by partner '
            'and HS2, CIF over its beta v4 VCIF/VFOB, re-imports out) where they fell short, less what the partner caps hold back '
            '(importer_floor_partner_cap: no partner\'s goods exports above its own Comtrade total)', 'hard' if fo else 'report',
            '; '.join(f'{f["region"]} {bn(f["before"] / 1000.0):.2f} -> {bn((f["before"] + f["added"]) / 1000.0):.2f} bn (target {bn(f["target"] / 1000.0):.2f}; '
                      f'+{bn(f["added"] / 1000.0):.2f}' + (f'; {bn(f["capped"] / 1000.0):.2f} held back by partner caps' if f.get('capped') else '') + ')'
                      for f in fo) or 'off', 'at the target (to 1e-6) where the gaps allow', not f_bad,
            'importer_floor (importer_floors.csv)', ' '.join(sorted(set(f_bad))))
    # data-2024 step 9 QA (decided 2 Dec 2026: verify how each source reports): the CIF/FOB ratio must match the importer's own
    # valuation in the Comtrade file (CIF reporter: ratio above 1; FOB reporter, e.g. Mexico: ratio 1). Hard at non-2022 years;
    # report only at 2022 (frozen build: MEX 1.0728 on FOB data, a known error left as approved).
    # S07-H26v: CIF reporters need a ratio above 1, FOB reporters a ratio of exactly 1.
    v_bad = [f['region'] for f in fo
             if not ((f.get('reported_basis') == 'CIF' and f.get('cif_fob', 0) > 1.0)
                     or (f.get('reported_basis') == 'FOB' and f.get('cif_fob', 0) == 1.0))]
    S.check('S07-H26v', 'Source valuation: each importer-floor CIF/FOB ratio matches how the importer reports its imports in the '
            f'UN Comtrade {YEAR} file (cifvalue filled = CIF, ratio above 1; fobvalue filled = FOB, ratio 1)',
            'hard' if fo and YEAR != 2022 else 'report',
            '; '.join(f'{f["region"]} reports {f.get("reported_basis", "?")}, ratio {f.get("cif_fob", float("nan")):.4f}' for f in fo) or 'off',
            'ratio consistent with the reported valuation', not v_bad, 'importer_floor (importer_floors.csv, M_<code>_TOTAL.json)',
            ' '.join(sorted(set(v_bad))))
    # beta v5 B follow-up (choice importer_floor_partner_cap): no partner the floor tops up ends above its own customs exports
    # (a partner already above them before the floor gets no top-up and is left as BACI has it)
    pc_on = choices['importer_floor_partner_cap']['value'] == FLOOR_PARTNER_CAP
    topped = [t for f in fo for t in f.get('topped', [])]
    t_bad = [t for t in topped if t[1] - t[2] > 1e-6 * max(1.0, t[2])]
    S.check('S07-H27', 'Beta v5 B follow-up (choice importer_floor_partner_cap; ours, on GTAP 7 ch.9A pp.9A-1 to 9A-3): every partner the '
            'importer floor tops up ends with goods exports (at the floor step, all lines, to other regions) at most its own UN Comtrade '
            f'{YEAR} total exports; partners already above them get no top-up', 'hard' if pc_on and fo else 'report',
            (f'{len(topped)} partners topped up; {len(t_bad)} above own customs; held back {bn(sum(f.get("capped", 0.0) for f in fo) / 1000.0):.2f} bn'
             if pc_on and fo else 'off'), '0 above own customs (rel 1e-6)', not t_bad, f'importer_floor_partner_cap (un_comtrade_partner_x_{YEAR})',
            '; '.join(f'{p} {bn(x / 1000.0):.2f} > {bn(c / 1000.0):.2f}' for p, x, c, _a in t_bad))
    for f in fo:
        if f['added'] > 0:
            S.adjust(f['region'], 'goods imports outside energy and precious metals (USD million)', fnum(f['before'] / 1000.0),
                     fnum((f['before'] + f['added']) / 1000.0), 'IMPORTER-FLOOR', 'beta v5 B; GTAP 7 ch.9A pp.9A-1 to 9A-3', 'importer_floor')
    # HKG re-export margin written as HKG trd services exports by destination (hub_margin_s07r.csv);
    # S07-H17 checks it equals the amount taken off the goods flows.
    hkm = prep['hk_margin']
    margin_rows = [dict(sector='trd', exporter='HKG', importer=d, musd=fnum(v), source='hkg_reexport_margin')
                   for d, v in hkm['by_dest'] if v > 0]
    write_csv('hub_margin_s07r.csv', margin_rows, ['sector', 'exporter', 'importer', 'musd', 'source'])
    hkm_sum = sum(v for _d, v in hkm['by_dest'])
    S.check(
        'S07-H17',
        'HKG re-export margin: the origin goods flows fall by the margin written to hub_margin_s07r.csv (trd, HKG to the '
        'destination), to 1e-3 USD million',
        'hard', f'booked {hkm_sum:.6f} USD m; prep {hkm["applied"] / 1000.0:.6f}',
        'equal', abs(hkm_sum - hkm['applied'] / 1000.0) <= 1e-3, 'GTAP 7 ch.9A §9.A.6; QA review D-01',
        f'a {hkm["a"]:.6f}; wanted {bn(hkm["wanted"] / 1000.0):.3f} bn; short {bn(hkm["short"] / 1000.0):.3f}; '
        f'not booked: re-exports back to the origin {bn(hkm["to_origin"] / 1000.0):.3f} bn, unmapped {bn(hkm["unmapped"] / 1000.0):.3f}. '
        'Largest origin -> destination cuts, bn: ' + ', '.join(f'{o}->{d} {bn(v):.3f}' for o, d, v in hkm['by_pair']),
    )
    S.adjust('HKG', 'trd exports, re-export margin (USD million)', '0', fnum(hkm_sum), 'HKG-REEXPORT-MARGIN',
             'GTAP 7 ch.9A §9.A.6; QA review D-01', 'hub_margins')
    # S07-R9 and S07-R10: which ratio basis each hub used, and the overall retained / gross
    # ratio against the published ratio. At base years after 2022, HKG gold (HS 7108) is
    # left out of both sides because the HK statistics exclude gold.
    r9_bits = []
    r10_bits = []
    for hub in RI.HUBS:
        st = prep['retained'][hub]
        r9_bits.append(f'{hub}: ' + ', '.join(
            f'{b} gross {bn(g / 1000.0):.3f} bn ({g / st["gross"]:.2%}) -> {bn(f / 1000.0):.3f}'
            for b, (g, f) in st['by_basis'].items()))
        g_gold, a_gold = st.get('gold', (0.0, 0.0)) if (hub == 'HKG' and YEAR != 2022) else (0.0, 0.0)
        gross_c, after_c = st['gross'] - g_gold, st['after'] - a_gold
        r10_bits.append(
            f'{hub}: after/gross {after_c / gross_c:.4f} vs published {st["published"]:.4f} '
            f'(after {bn(after_c / 1000.0):.3f} bn; at the published ratio {bn(st["published"] * gross_c / 1000.0):.3f} bn; '
            f'gap {(after_c / gross_c) / st["published"] - 1:+.2%})'
            + (f' [HS 7108 left out of both sides, as HK statistics exclude gold: gross {bn(g_gold / 1000.0):.3f} bn, '
               f'after {bn(a_gold / 1000.0):.3f} bn]' if g_gold else ''))
    S.check(
        'S07-R9',
        'Retained-import ratio basis by gross value: HKG origin x HS2, HS2 all origins, all goods; '
        'SGP SingStat category by HS6, by HS4 heading (BACI codes outside HS2017), all goods; NLD CBS SITC section, all goods',
        'report', ' | '.join(r9_bits), 'report', True, Q_RET,
        'gross is the hub import before re-export cleaning; the value after it is the retained import',
    )
    S.check(
        'S07-R10',
        f'Retained imports over gross BACI imports against the published all-goods ratio (HKG Annual Digest {YEAR + 1} '
        'Table 3.1 retained / imports; SGP SingStat M451001 1 - re-exports / imports; NLD CBS 85429NED 1 - re-exports / '
        '(imports - incoming transit))',
        'report', ' | '.join(r10_bits), 'report', True, Q_RET,
        'The ratios need not match: the per-cell ratios are weighted by the BACI import mix, not the national one; '
        'BACI hub imports differ from the national totals (mirror values, CIF/FOB); and no cell is raised above its '
        'current value, so where the hub funded re-export step already cut a cell below ratio x gross, that cut stays '
        '(see flag SGP-FUNDED-PET). HKG also keeps the RAS shortfall of PREP-R-HK-RAS in retained imports.',
    )
    ri_prep = [c for c in prep['prep_checks'] if c['id'].startswith('PREP-R-')]
    S.check(
        'S07-R8',
        'Retained-import ratio inputs (prep checks PREP-R-*; their hard checks also gate S07-H7)',
        'report', '; '.join(f'{c["id"]} {"PASS" if c["passed"] else "FAIL"}' for c in ri_prep), 'report', True, Q_RET,
        ' | '.join(f'{c["id"]} ({c["kind"]}): {c["value"]}' for c in ri_prep),
    )
    # S07-H8: the I-O table must be a byte copy of the S06 table.
    same_io = sha256(out_dir + '/io_s07.csv.gz') == sha256(io06_path)
    S.check('S07-H8', 'io_s07.csv.gz is a byte copy of io_s06.csv.gz',
            'hard', sha256(out_dir + '/io_s07.csv.gz'), sha256(io06_path), same_io, Q_FIT, 'cmp by SHA-256')
    # S07-H9: no negative or NaN values, only S01 regions and goods sectors, every file under 50 MB.
    sizes = {fn: os.path.getsize(out_dir + '/' + fn) for fn in os.listdir(out_dir)}
    too_big = [f'{fn} {sz}' for fn, sz in sizes.items() if sz >= SIZE_LIMIT]
    bad_sector = [s for s, _e, _i, _v, _vf, _p, _so, _b in rows_out if s not in goods_set]
    h9_ok = neg_n == 0 and nan_n == 0 and not bad_region and not bad_sector and not too_big
    S.check(
        'S07-H9',
        'No negative or NaN VXSB; exporters and importers are the 167 regions; 32 sectors; each output file is under 50 MB',
        'hard',
        f'negative {neg_n}; NaN {nan_n}; bad regions {len(bad_region)}; bad sectors {len(bad_sector)}; files over 50 MB {len(too_big)}',
        '0; 167 regions; 32 sectors; 50 MB',
        h9_ok, 'goods_sectors', ' '.join(too_big[:6]),
    )
    # S07-H10: one cell recomputed independently in DuckDB, and BACI codes 842 (USA) and 124 (CAN) are the only codes for those regions.
    usa_can = cells.get(('mvh', 'USA', 'CAN'), 0.0)
    usa_can_duck = prep['usa_can_mvh_kusd'] / 1000.0
    usa_can_gap = abs(usa_can - usa_can_duck)
    # country_codes is read all_varchar, so the BACI code is the text "842", not an int.
    def as_codes(pairs):
        return [(str(code), iso) for code, iso in pairs]
    code_ok = as_codes(prep['baci_usa_codes']) == [('842', 'USA')] and as_codes(prep['baci_can_codes']) == [('124', 'CAN')]
    S.check(
        'S07-H10',
        'The USA to CAN motor-vehicle cell equals a separate DuckDB sum of cleaned USA to CAN mvh, and the only reporters are BACI 842 and 124',
        'hard',
        f'cell {usa_can:.6f}; duckdb {usa_can_duck:.6f}; gap {usa_can_gap:.3e}; codes USA {prep["baci_usa_codes"]} CAN {prep["baci_can_codes"]}',
        'gap 1e-6 USD million; BACI 842 is the only USA reporter and 124 is the only CAN reporter',
        code_ok and usa_can_gap <= 1e-6, 'goods_source',
        'The cleaner aggregates to S01 regions before the hubs, so the DuckDB sum is exporter USA and importer CAN. PRI and VIR are not BACI reporters.',
    )
    # S07-H12: no value in the output comes from ICIO.
    S.check(
        'S07-H14',
        'No single-country region has a diagonal VXSB cell',
        'hard',
        f'{single_diag_n} cells; {bn(single_diag):.6f} bn; dropped goods {bn(dropped_total):.3f} bn across {len(dropped_by)} regions',
        '0 USD million on (r, r) for type=single',
        single_diag_n == 0 and abs(single_diag) <= 1e-9, 'intra_composite',
        'Top dropped: ' + ', '.join(f'{r} {bn(v):.2f}' for r, v in sorted(dropped_by.items(), key=lambda kv: -kv[1])[:8]),
    )
    sources = {source for _s, _e, _i, _v, _vf, _p, source, _b in rows_out}
    icio_src = [s for s in sources if s.startswith('icio_')]
    S.check(
        'S07-H12',
        'No icio_* source in vxsb_goods_s07r.csv.gz',
        'hard', f'sources {sorted(sources)}; icio sources {len(icio_src)}', '0',
        not icio_src, 'goods_source', '',
    )
    # S07-H13: the five moved sectors are written as cleaned BACI (compares two sums over the same cells).
    h13 = 0.0
    for sector in MOVED:
        booked = exp_by[sector]
        raw_s = sum(v for (s, _e, _i), v in cells.items() if s == sector)
        h13 = max(h13, abs(booked - raw_s))
    S.check(
        'S07-H13',
        'wat, pub, art, pro and pst VXSB equal cleaned BACI for their HS6, to 1e-6',
        'hard', f'max abs gap {h13:.3e}', '1e-6 USD million', h13 <= 1e-6, 'goods_sectors',
        ' '.join(f'{s} {bn(exp_by[s]):.3f} bn' for s in MOVED),
    )
    # S07-H11: one row per sector, exporter, importer and source.
    n_keys = len({(s, e, i, source) for s, e, i, _v, _vf, _p, source, _b in rows_out})
    S.check(
        'S07-H11',
        'Each sector, exporter, importer and source key is written once',
        'hard', f'rows {len(rows_out)}; keys {n_keys}', 'one row per key',
        n_keys == len(rows_out), 'goods_source', '',
    )

    # Census Puerto Rico and Virgin Islands checks (the Census table is report only).
    # S07-HC1: country rows (USD / 1e6) match the API totals in the controls file within 0.5 USD million.
    # Census extract stays report-only, with the key scan hard.
    census_totals, _excluded, _limit = load_census_controls(controls_path)
    census_rows = list(csv.DictReader(open(census_path)))
    map_rows = list(csv.DictReader(open(map_path)))
    concord22 = list(csv.DictReader(open(concord_hs22_path)))
    aliases, overrides, by_code, by_norm, icio_codes = load_name_bridge(alias_path, override_path, map_rows, regions)
    derived = rederive_census(census_json, concord22, aliases, overrides, by_norm, by_code, icio_codes)
    country_gap = 0.0
    for key, target in census_totals.items():
        country_gap = max(country_gap, abs(derived['country'].get(key, 0) / 1e6 - target))
    S.check(
        'S07-HC1',
        'Census country rows sum to the API total for all countries, by state and direction',
        'hard', f'max gap {country_gap:.4f} USD million', '0.5 USD million',
        country_gap <= 0.5, 'pri_vir_source', '',
    )
    # S07-HC7: no API key text in outputs, config, the Census folders, the log or this script.
    # Note: this script is scanned too, so its comments must not hold text that looks like a key.
    secret_paths, census_key_set = secret_hits([
        out_dir, BUILD + '/config', DATA + f'/census_statehs_{YEAR}', DATA + f'/census_state_trade_{YEAR}',
        S.dir + '/build.log', BUILD + '/s07_trade.py', BUILD + '/specs/S07_trade.md',
    ])
    S.check(
        'S07-HC7',
        'No Census API key is written. The scan is a key= or api_key pattern, plus CENSUS_API_KEY when that variable is set. The value is never printed. The check passes when the variable is absent',
        'hard', f'{len(secret_paths)} hits; env var {"set" if census_key_set else "absent"}', '0 hits',
        not secret_paths, 'US Census International Trade API',
        'Matching text is not printed. Files over 8 MB and compressed outputs are not scanned. ' + ' '.join(secret_paths[:8]),
    )
    # S07-HC8: the committed Census CSV matches the re-derivation cell by cell (0.0001 USD million),
    # no larger cell is missing from the CSV, the per-HS total rows match the controls,
    # and no partner is unmapped.
    csv_cells = {}
    for rec in census_rows:
        key = (rec['state'].strip(), rec['direction'].strip(), rec['partner_s01'].strip(), rec['sector'].strip())
        csv_cells[key] = float(rec['census_musd'])
    cell_gap = 0.0
    n_cell_bad = 0
    for key, val in csv_cells.items():
        got = derived['derived'].get(key)
        if got is None or abs(got - val) > 0.0001 + 1e-9:
            n_cell_bad += 1
            cell_gap = max(cell_gap, abs((got or 0.0) - val))
    only_big = sum(1 for key, val in derived['derived'].items() if key not in csv_cells and val >= 0.0005 - 1e-12)
    dash_gap = 0.0
    for key, target in census_totals.items():
        dash_gap = max(dash_gap, abs(derived['dash'].get(key, 0) / 1e6 - target))
    hc8_ok = n_cell_bad == 0 and only_big == 0 and dash_gap <= 0.5 and not derived['unmapped']
    S.check(
        'S07-HC8',
        'The committed Census CSV equals a re-derivation from the raw JSON, within 0.0001 USD million on every cell',
        'hard',
        f'bad cells {n_cell_bad}; gap {cell_gap:.6f}; JSON-only >= 0.0005 {only_big}; dash vs config {dash_gap:.4f}',
        '0.0001 USD million per cell',
        hc8_ok, 'pri_vir_source', ' '.join(derived['unmapped'][:8]),
    )

    # Reports (no effect on values).
    # ---------------------------------------------------------------- reports
    old_path = old_vxsb_path(S)
    old_total = sum_vxsb(old_path)
    old_txt = 'missing' if old_total is None else f'{bn(old_total):.3f} bn'
    S.check(
        'S07-R0',
        'World goods VXSB against the Decision-1 file',
        'report',
        f'new {bn(world):.3f} bn; previous {old_txt}',
        'report', True, 'goods_source', old_path or 'no previous file',
    )
    # Blocks on the 27 goods industries. Moved sectors are merchandise in VXSB and are not in this comparison.
    # S07-R1: goods trade in four blocks (ICIO -> ICIO, ICIO -> rest, rest -> ICIO, rest -> rest)
    # for BACI and for ICIO, 27 merchandise industries only.
    baci_ii = baci_ir = baci_ri = baci_rr = 0.0
    for (sector, e, i), v in cells.items():
        if sector not in goods_27 or e == i:
            continue
        if e in icio_set and i in icio_set:
            baci_ii += v
        elif e in icio_set and i in row_set:
            baci_ir += v
        elif e in row_set and i in icio_set:
            baci_ri += v
        elif e in row_set and i in row_set:
            baci_rr += v
    icio_ii = icio_ir = icio_ri = 0.0
    with gzip.open(compare_path, 'rt', newline='') as fh:
        for row in csv.DictReader(fh):
            if row['sector'] not in ind_set:
                continue
            v = float(row['icio_basic_musd'])
            if row['exporter'] != 'ROW' and row['importer'] != 'ROW':
                icio_ii += v
            elif row['importer'] == 'ROW' and row['exporter'] != 'ROW':
                icio_ir += v
            elif row['exporter'] == 'ROW':
                icio_ri += v
    margin_net_icio = 0.0
    for e, (trd, rdt, built) in margin.items():
        if e in icio_set:
            margin_net_icio += trd + rdt - built
    S.check(
        'S07-R1',
        'Blocks on the 27 goods industries, BACI against ICIO, and ICIO trd/rdt net of BaTIS built',
        'report',
        f'BACI II {bn(baci_ii):.1f} IR {bn(baci_ir):.1f} RI {bn(baci_ri):.1f} RR {bn(baci_rr):.1f}; '
        f'ICIO II {bn(icio_ii):.1f} IR {bn(icio_ir):.1f} RI {bn(icio_ri):.1f}; net margin of ICIO exporters {bn(margin_net_icio):.1f} bn',
        'report', True, 'icio_compare',
        f'ICIO-exporter residual (27 sectors, net margin) {bn(icio_residual_sum):.1f} bn. '
        f'Non-ICIO residual {bn(no_icio_residual):.1f} bn. The comparison file is not used to set a value.',
    )
    # S07-R2 input: gross output by region and sector from the OUT row of the S06 table
    # (oil and gas share the ICIO B06 column).
    # R2: output is the OUT row of io_s06, not a REG_SEC label. B06 is the oil and gas output.
    out_by = {}
    with gzip.open(io06_path, 'rt', newline='') as fh:
        hdr = fh.readline().rstrip('\n').split(',')
        col_i = {name: i for i, name in enumerate(hdr)}
        for need in ('region', 'row', 'B06'):
            if need not in col_i:
                raise SystemExit('io_s06 missing column ' + need)
        for sec in goods:
            if sec not in ('oil', 'gas') and sec not in col_i:
                raise SystemExit('io_s06 missing sector column ' + sec)
        seen_out = set()
        for line in fh:
            parts = line.rstrip('\n').split(',')
            if parts[col_i['row']] != 'OUT':
                continue
            reg = parts[col_i['region']]
            seen_out.add(reg)
            b06 = float(parts[col_i['B06']])
            for sec in goods:
                if sec in ('oil', 'gas'):
                    out_by[(reg, sec)] = (b06, 'B06')
                else:
                    out_by[(reg, sec)] = (float(parts[col_i[sec]]), sec)
    missing_out = [r for r in region_order if r not in seen_out]
    # S07-R2 (report): exports above gross output per region and sector; counted when the gap
    # is above 10 USD million (GTAP: production targets give way, not export targets).
    exp_reg = defaultdict(float)
    for (sector, e, _i), v in cells.items():
        if abs(v) >= DROP:
            exp_reg[(sector, e)] += v
    above = []
    r2_rows = []
    for reg in region_order:
        for sec in goods:
            ex = exp_reg.get((sec, reg), 0.0)
            outv, out_row = out_by.get((reg, sec), (0.0, 'missing'))
            gap = ex - outv
            exceeds = ex > outv
            counted = exceeds and ex > 10.0
            if counted:
                above.append((gap, reg, sec, ex, outv))
            r2_rows.append(dict(
                region=reg, sector=sec, exports_musd=fnum(ex), out_musd=fnum(outv), out_row=out_row,
                x_minus_out=fnum(gap), exceeds='yes' if exceeds else 'no',
                counted='yes' if counted else 'no',
                oil_check='yes' if sec == 'oil' and reg in oil_check else 'no',
            ))
    above.sort(reverse=True)
    write_csv(
        'exports_vs_output_s07r.csv', r2_rows,
        ['region', 'sector', 'exports_musd', 'out_musd', 'out_row', 'x_minus_out', 'exceeds', 'counted', 'oil_check'],
    )
    oil_note = []
    for code in sorted(oil_check):
        ex = exp_reg.get(('oil', code), 0.0)
        outv = out_by.get((code, 'oil'), (0.0, 'missing'))[0]
        oil_note.append(f'{code} oil {bn(ex):.1f} vs B06 output {bn(outv):.2f}')
    chn_elc_ex = exp_reg.get(('elc', 'CHN'), 0.0)
    chn_elc_out = out_by.get(('CHN', 'elc'), (0.0, 'missing'))[0]
    S.check(
        'S07-R2',
        'Exports above S06 output, read from the OUT row. Counted when exports exceed output and 10 USD million. Oil and gas use the B06 OUT cell',
        'report', f'{len(above)} region-sectors; missing OUT rows {len(missing_out)}', 'report', True, Q_TRADE_WINS,
        f'CHN elc exports {bn(chn_elc_ex):.1f} bn vs output {bn(chn_elc_out):.1f} bn. '
        'Largest: ' + '; '.join(f'{r} {s} {bn(ex):.1f} vs {bn(o):.2f}' for _g, r, s, ex, o in above[:8])
        + '. ' + '; '.join(oil_note)
        + ('. Missing OUT: ' + ' '.join(missing_out) if missing_out else ''),
    )
    # S07-R3 (report): the 20 largest re-export residuals among ICIO exporters.
    top20 = icio_residual_sorted[:20]
    S.check(
        'S07-R3',
        'Like-for-like residual, ICIO exporters only: 27 goods sectors, cleaned BACI minus ICIO goods industries minus net margin. Non-ICIO regions are reported separately and are not in this ranking',
        'report',
        f'ICIO residual {bn(icio_residual_sum):.1f} bn; non-ICIO {bn(no_icio_residual):.1f} bn; '
        f'top {top20[0]["exporter"]} {bn(top20[0]["residual_musd"]):.1f}',
        f'27 goods industries, {"79 " if YEAR == 2022 else ""}ICIO exporters, net of BaTIS built',
        True, 'reexport_hubs',
        '; '.join(f'{r["exporter"]} {bn(r["residual_musd"]):.0f}' for r in top20),
    )
    # S07-R4 (report): Census Puerto Rico and Virgin Islands trade beside BACI USA imports.
    # BACI code 842 already includes them, so nothing is added.
    pri_x = sum(float(r['census_musd']) for r in census_rows if r['direction'] == 'exports')
    pri_m = sum(float(r['census_musd']) for r in census_rows if r['direction'] == 'imports')
    usa_im_off = sum(v for (_s, e, i), v in cells.items() if i == 'USA' and e != 'USA')
    S.check(
        'S07-R4',
        'Census PR and VI foreign trade against BACI 842, record only. USA to USA is excluded. The carve is retired',
        'report',
        f'Census exports {bn(pri_x):.3f} bn; imports {bn(pri_m):.3f} bn; USA BACI imports excluding USA to USA {bn(usa_im_off):.3f} bn',
        'report', True, 'pri_vir_trade',
        'BACI 842 already includes PR and VI. The share of code 842 that is PR or VI is not computable: '
        '842 is one customs territory and BACI has no PR or VI reporter. Census is not added. E37 is met by code 842.',
    )
    # S07-R6 (report): USA imports and exports against the Census IMDB file (con_val, USD),
    # by sector (S01 HS22 concordance) and top partners.
    # R6 USA vs Census IMDB
    hs22 = {}
    for rec in concord22:
        if rec.get('sector') and rec.get('share'):
            hs22[rec['hs22'].zfill(6)] = rec['sector']
    names = {}
    try:
        blob = json.load(open(charges_path))
    except json.JSONDecodeError:
        blob = []
    # The charges extract is a list of lists, or a dict. Accept both.
    if isinstance(blob, dict):
        rows_j = blob.get('data') or blob.get('dataset') or []
    else:
        rows_j = blob
    if rows_j and isinstance(rows_j[0], list):
        header = [str(x) for x in rows_j[0]]
        if 'CTY_CODE' in header and 'CTY_NAME' in header:
            ic, nc = header.index('CTY_CODE'), header.index('CTY_NAME')
            for rec in rows_j[1:]:
                names.setdefault(str(rec[ic]), str(rec[nc]))
    cen_sec = defaultdict(float)
    cen_partner = defaultdict(float)
    cen_goods = cen_all = 0.0
    with open(imdb_path, newline='') as fh:
        for rec in csv.DictReader(fh):
            con_val = float(rec['con_val'] or 0)
            cen_all += con_val
            sec = hs22.get(rec['hs6'].zfill(6), '')
            if sec not in goods_set:
                continue
            cen_goods += con_val
            cen_sec[sec] += con_val
            cen_partner[rec['cty']] += con_val
    usa_im = sum(v for (_s, _e, i), v in cells.items() if i == 'USA' and _e != 'USA')
    usa_ex = sum(v for (_s, e, _i), v in cells.items() if e == 'USA' and _i != 'USA')
    top_baci = defaultdict(float)
    for (_s, e, i), v in cells.items():
        if i == 'USA' and e != 'USA':
            top_baci[e] += v
    top_baci_s = sorted(top_baci.items(), key=lambda kv: -kv[1])[:10]
    top_cen = sorted(cen_partner.items(), key=lambda kv: -kv[1])[:10]
    sec_lines = []
    for sec in goods:
        baci_s = sum(v for (s, _e, i), v in cells.items() if s == sec and i == 'USA' and _e != 'USA')
        sec_lines.append(f'{sec} BACI {bn(baci_s):.2f} Census {cen_sec[sec]/1e9:.2f}')
    write_csv(
        'usa_scrutiny_s07r.csv',
        [dict(item='imports', baci_musd=fnum(usa_im), census_usd=fnum(cen_goods / 1e6), note='Census con_val on the 32 goods sectors, dollars in the source file, here USD million via /1e6')]
        + [dict(item=f'baci_partner_{e}', baci_musd=fnum(v), census_usd='', note='cleaned BACI imports') for e, v in top_baci_s]
        + [dict(item=f'census_cty_{c}', baci_musd='', census_usd=fnum(v / 1e6), note=names.get(c, '')) for c, v in top_cen],
        ['item', 'baci_musd', 'census_usd', 'note'],
    )
    S.check(
        'S07-R6',
        'USA BACI 842 imports and exports by sector and top partner, against Census IMDB con_val mapped with S01 HS22',
        'report',
        f'cleaned imports {bn(usa_im):.3f} bn; exports {bn(usa_ex):.3f} bn; Census goods con_val {cen_goods/1e9:.3f} bn; all-HS con_val {cen_all/1e9:.3f} bn',
        ('about 3,153 bn cleaned against Census about 3,075 bn on goods' if YEAR == 2022 else 'cleaned against Census on goods'),
        True, 'goods_source',
        'Top BACI partners: ' + ', '.join(f'{e} {bn(v):.1f}' for e, v in top_baci_s)
        + '. Top Census cty: ' + ', '.join(f'{c} {names.get(c, "")} {v/1e9:.1f}' for c, v in top_cen)
        + '. Sectors: ' + '; '.join(sec_lines),
    )
    # S07-R7 (report): the five moved sectors, world and USA.
    moved_world = sum(exp_by[s] for s in MOVED)
    moved_usa = sum(v for (s, e, i), v in cells.items() if s in MOVED and i == 'USA' and e != 'USA')
    census_moved_bn = sum(cen_sec[s] for s in MOVED) / 1e9
    S.check(
        'S07-R7',
        'Moved-out goods booked as merchandise. USA imports are BACI and Census con_val',
        'report',
        f'world {bn(moved_world):.3f} bn; USA BACI imports {bn(moved_usa):.3f} bn; USA Census con_val {census_moved_bn:.3f} bn',
        'BACI and Census con_val, both reported',
        True, 'goods_sectors',
        ' '.join(f'{s} {bn(exp_by[s]):.2f}' for s in MOVED),
    )
    # S07-R5 (report): byte-for-byte repeat check against another run, when S07_R5_SHA256SUMS is set.
    other_sha = os.environ.get('S07_R5_SHA256SUMS', '')
    if other_sha and os.path.exists(other_sha):
        same = open(out_dir + '/SHA256SUMS').read() == open(other_sha).read() if os.path.exists(out_dir + '/SHA256SUMS') else False
        # SHA256SUMS is written in finish(), after this check. Compare by hashing outputs except the sums file.
        def tree_hash(directory):
            h = hashlib.sha256()
            for fn in sorted(os.listdir(directory)):
                if fn == 'SHA256SUMS':
                    continue
                h.update(fn.encode())
                h.update(sha256(os.path.join(directory, fn)).encode())
            return h.hexdigest()
        # (The 'same' value above is replaced by this hash comparison of the two output folders.)
        other_dir = os.path.dirname(other_sha)
        same = tree_hash(out_dir) == tree_hash(other_dir)
        S.check('S07-R5', 'Two runs write the same output bytes',
                'report', f'match {same}', 'match', same, 'stage kit', other_sha)
    else:
        S.check('S07-R5', 'Two runs write the same output bytes',
                'report', 'other run not set', 'S07_R5_SHA256SUMS', True, 'stage kit',
                'Set S07_R5_SHA256SUMS to the other run output/SHA256SUMS. The canonical run compares it.')

    # Flags (open points and decisions) and ledger rows.
    # flags and ledger
    ely_bits = []
    for hs6, dest in sorted(ELY_NOT_ELEC.items()):
        part = prep['ely_moved'][hs6]
        booked = (part['bilateral_kusd'] + part['composite_kusd']) / 1000.0
        ely_bits.append(
            f'{hs6}->{dest} booked {bn(booked):.3f} bn, single-country diagonal {part["single_kusd"] / 1e6:.3f} bn not booked'
        )
    S.flag(
        'ELY-HS-MOVED', '220190 270500 284450',
        'Three non-electricity lines leave ely before the sector sum. ' + '; '.join(ely_bits)
        + '. 220190 (GTAP BT) goes to fbt. 270500 (GTAP GDT; S01 maps GDT to ely) goes to gas. 284450 (GTAP CHM) goes to chm. 271600 stays ely.',
        'no', 'mixed_sectors', 'GTAP sector column BT, GDT, CHM',
    )
    S.flag('ELY-TO-S11', 'ely', f'HS 271600 stays out of VXSB. Cleaned value {bn(ely_world):.3f} bn, USA imports {bn(ely_usa_im):.3f} bn.',
           'no', 'mixed_sectors', 'Aguiar et al. 2025 pp.9, 14')
    S.flag('F6-TWN-490', 'TWN', 'BACI 490 (ISO3 S19) is TWN.', 'no', 'baci_vintage', 'S01 source_aliases')
    S.flag('REEXPORT-NOT-ADJUSTED', 'BEL ARE PAN', 'Three hubs are cleaned. BEL, ARE and PAN are not adjusted.',
           'no', 'reexport_hubs', Q_REEX)
    # Extra flags at base years after 2022 (report only).
    if YEAR != 2022:
        # data-2024 step 6 review (1 Dec 2026): base-year data issues, report only; the 2022 build is unchanged
        S.flag('NONREPORTERS-FILL', ' '.join(i for i, _v in fill['by_iso'][:4]),
               f'BACI {YEAR} has no row for country pairs where neither partner reported (UAE and Iran are not {YEAR} Comtrade '
               f'reporters in this release). S07-R18 fills them from BACI {FILL_LABEL} x HS2 world growth: '
               f'{bn(fill["value_kusd"] / 1000.0):.1f} bn. Countries on either side of filled pairs, bn: '
               + ', '.join(f'{i} {bn(v / 1000.0):.1f}' for i, v in fill['by_iso'][:8])
               + '. By HS2, bn: ' + ', '.join(f'{h} {bn(v / 1000.0):.1f}' for h, v in fill['by_hs2'][:8])
               + '. Replace with BACI V202701 when it is out, and check the UAE totals against WTO ITS.',
               'yes', 'absent_pairs_fill', 'BACI V202601 coverage; Comtrade reporters list')
        metal_bits = []
        for r in prep['metal']:
            fv = fill['by_metal'].get((r['region'], r['prefix']), 0.0)
            if r['moved'] > 0 and fv > 0:
                metal_bits.append(f'{r["region"]} {r["prefix"]}: moved or dropped {bn(r["moved"] / 1000.0):.2f} bn, of which up to '
                                  f'{bn(min(fv, r["moved"]) / 1000.0):.2f} bn is {FILL_LABEL} fill')
        if metal_bits:
            S.flag('METAL-AFTER-FILL', ' '.join(b.split(' ')[0] for b in metal_bits),
                   'The metal ceiling (S07 metal step) runs after the absent-pair fill, so part of what it removes is '
                   f'{FILL_LABEL} trade carried forward, not {YEAR} data: ' + '; '.join(metal_bits)
                   + '. Open choice: leave HS 71 out of the fill, or keep as is (the ceiling still holds).',
                   'yes', 'gold_reexport', 'independent review 1 Dec 2026, finding 1')
        if s09_compare is None:
            S.flag('S09-MARGIN-PENDING', 'trd rdt',
                   f'S09 is not built yet at {YEAR}, so the margin columns of the goods residual report (S07-R3) are 0 and R3 '
                   'cannot be compared with 2022. Rerun S07 after S09; this rerun is a gate before S13 uses S07.',
                   'yes', 'stage_order', 'independent review 1 Dec 2026, finding 5')
        hk_after, hk_gross = defaultdict(float), defaultdict(float)
        for r in ri_rows:
            if r['hub'] == 'HKG':
                hk_after[r['sector']] += float(r['after_musd'])
                hk_gross[r['sector']] += float(r['gross_musd'])
        hk = prep['retained']['HKG']
        hg, ha = hk.get('gold', (0.0, 0.0))
        S.flag('HKG-RETAINED-GAP', 'HKG',
               f'HKG retained imports after cleaning, excluding gold (HS 7108; HK statistics exclude gold, Annual Digest 2025 para. 3.2), are '
               f'{bn((hk["after"] - ha) / 1000.0):.1f} bn, against '
               f'{bn(hk["published"] * (hk["gross"] - hg) / 1000.0):.1f} bn at the Table 3.1 ratio (S07-R10; gold gross {bn(hg / 1000.0):.1f} bn, '
               f'retained {bn(ha / 1000.0):.1f} bn). By sector, retained bn '
               '(gross): ' + ', '.join(f'{k} {bn(hk_after[k]):.1f} ({bn(hk_gross[k]):.1f})'
                                       for k in sorted(hk_after, key=lambda k: -hk_after[k])[:6])
               + '. The rule is unchanged; open choice is an all-goods control to Table 3.1 for this year.',
               'yes', 'reexport_hubs', 'independent review 1 Dec 2026, finding 2')
        for reg, total, *_rest in transit_caps or []:
            if reg == 'KGZ':
                S.flag('KGZ-CAP-BOP', 'KGZ',
                       f'The KGZ transit cap ({bn(total):.2f} bn) is {YEAR} national-accounts goods imports less BoP services imports, '
                       'times (1 - 0.2185), the 2022 bazaar re-export share. The 2022 formula (national-accounts less BoP exports) '
                       'no longer measures re-exports because the NBKR 2024 BoP records non-monetary gold in exports (BPM6). '
                       'we chose the 2022 share at the step 9b go (2 Dec 2026); a published 2024 re-export figure would replace it.',
                       'no', 'transit_import_cap', 'independent review 1 Dec 2026, finding 3; step 9b (config/s07/transit_import_caps_v5_2024.csv)')
    S.flag('RETAINED-IMPORTS', 'HKG SGP NLD',
           f'HKG, SGP and NLD imports are set to their official retained-import ratios (HKG C&SD Annual Digest {YEAR + 1} Table 3.1; '
           'SGP SingStat M451001 by section; NLD CBS 85429NED by SITC section, national concept: imports less incoming '
           'transit, QA review D-01). ARE is not converted: no UAE statistics host '
           'was reachable from the build machine (FCSC, Dubai Statistics Center). '
           'Ratio fills, in order: HKG origin x HS2 (RAS fit), else HS2 across origins, else all goods; '
           'SGP SingStat category of the HS6 code (UNSD HS2017-SITC Rev.4 conversion), else the category of its HS4 '
           'heading when unique (BACI codes outside HS2017, e.g. 271000), else all goods; NLD SITC section of the HS6 code '
           '(UNSD correlation), else all goods. Value by fill in S07-R9; '
           'gap to the published ratios in S07-R10.',
           'no', 'reexport_hubs', Q_RET)
    sg = prep['retained']['SGP']
    pet_g = sum(g for _e, sec, g, _c, _f, _fb in sg['by_origin_sector'] if sec == 'pet')
    pet_c = sum(c for _e, sec, _g, c, _f, _fb in sg['by_origin_sector'] if sec == 'pet')
    S.flag('SGP-FUNDED-PET', 'SGP pet',
           f'SGP pet imports before the retained-import step are {bn(pet_c):.3f} bn of {bn(pet_g):.3f} bn gross '
           f'({pet_c / pet_g:.3f}); SingStat oil retained/imports is {sg["oil_ratio"]:.3f}. The SGP funded re-export '
           f'step identifies re-exports by destination x category, fitted to the SingStat destination and category '
           f're-export shares (PREP-R-SG-FIT, retained_imports.fit_sg_identified). The earlier uniform destination share '
           f'cut pet imports to 35.164 bn (0.554). We chose to fix it (2026-10-23 22:20 UTC).',
           'no', 'reexport_hubs', Q_REEX)
    chn_g, chn_c, chn_f = prep['retained']['HKG']['chn']
    S.flag('HKG-MARGIN-CHN', 'HKG CHN',
           f'C&SD does not publish re-export margins by origin, so one factor (imports - retained) / re-exports from '
           f'Table 3.1 is used for every origin. Most HKG re-exports are of Chinese origin, so CHN->HKG imports fall '
           f'from {bn(chn_c / 1000.0):.3f} to {bn(chn_f / 1000.0):.3f} bn (gross {bn(chn_g / 1000.0):.3f}); '
           f'chapters 84, 85, 71 and 90 from China are close to zero. '
           f'If Chinese goods carry a larger Hong Kong re-export markup '
           f'than others (Feenstra and Hanson 2004 study this), the uniform factor removes too much from CHN and too '
           f'little from other origins. Decided: we chose to keep the published single margin '
           f'(2026-10-23 22:17 UTC).',
           'no', 'reexport_hubs', Q_RET)
    S.flag('MIRROR-BACI', 'BACI', 'Mirrors stay as CEPII published them. GTAP 7 selects the more reliable report. GTAP 12 method is not public.',
           'no', 'mirror_reconciliation', Q_SELECT)
    S.flag('INTRA-COMPOSITE-DIAGONAL', 'composites',
           'Trade between members of one composite region is VXSB(r, r). A single country has no diagonal.',
           'no', 'intra_composite', 'not in GTAP text')
    S.flag(
        'REIMPORT-DROPPED', 'single regions',
        f'Single-country diagonals after hub cleaning are not VXSB. Goods dropped {bn(dropped_total):.3f} bn '
        f'across {len(dropped_by)} regions. Logged in reimport_dropped_s07r.csv.',
        'no', 'intra_composite', 'Aguiar et al. 2025 p.12',
    )
    S.flag('PRI-VIR-IN-BACI-842', 'USA', 'The PR/VI carve is retired. BACI 842 includes them. Census is report-only.',
           'no', 'pri_vir_trade', 'E37')
    # Ledger: funded re-exports per hub, retained-import change per hub, and world exports per sector.
    for hub in ('HKG', 'NLD', 'SGP'):
        st = prep['hub_stats'][hub]
        S.adjust('world', f'REEXPORT-HUB-{hub}', '', fnum(st['funded'] / 1000.0), f'REEXPORT-HUB-{hub}', Q_REEX, '')
    for hub in RI.HUBS:
        st = prep['retained'][hub]
        S.adjust(hub, 'goods imports (USD million)', fnum(st['before'] / 1000.0), fnum(st['after'] / 1000.0),
                 f'RETAINED-IMPORTS-{hub}', Q_RET, 'RETAINED-IMPORTS')
    for sector in goods:
        S.adjust('world', sector, '', fnum(exp_by[sector]), 'BACI-ALL-PAIRS', Q_HS, '')
    moved_flag = ' '.join(f'{s} {bn(exp_by[s]):.2f}' for s in MOVED)
    S.flag('MERCHANDISE-MOVED', 'wat pub art pro pst', f'Booked from BACI. World bn: {moved_flag}.',
           'no', 'goods_sectors', 'Aguiar et al. 2022 p.11')

    # Write REVIEW_BRIEF.md and OPEN_DECISIONS.md, then let stagekit write the checks, sums and STAMP.
    write_notes(S, choices, dict(
        world_bn=bn(world), old_bn=None if old_total is None else bn(old_total),
        usa_im_bn=bn(usa_im), usa_ex_bn=bn(usa_ex),
        census_goods_bn=cen_goods / 1e9, census_all_bn=cen_all / 1e9,
        moved_world_bn=bn(moved_world), moved_usa_bn=bn(moved_usa), census_moved_bn=census_moved_bn,
        ely_bn=bn(ely_world), residual_bn=bn(icio_residual_sum), no_icio_bn=bn(no_icio_residual),
        dropped_bn=bn(dropped_total),
        top='; '.join(f'{r["exporter"]} {bn(r["residual_musd"]):.0f}' for r in top20[:8]),
        pri_x_bn=bn(pri_x), pri_m_bn=bn(pri_m),
        baci_ii_bn=bn(baci_ii), icio_ii_bn=bn(icio_ii), margin_bn=bn(margin_net_icio),
    ))
    S.finish()


# Short review notes for the stage folder, and the list of flags that need a decision.
def write_notes(S, choices, summary):
    lines = [
        '# S07R merchandise trade',
        '',
        f'Build commit `{S.head}`. Goods source `{choices["goods_source"]["value"]}` '
        f'({D.by(choices['goods_source'])}, {choices["goods_source"]["decided_at"]}).',
        '',
        f'World VXSB {summary["world_bn"]:.3f} bn. Previous Decision-1 file '
        f'{summary["old_bn"] if summary["old_bn"] is not None else "not on this run"} bn.',
        f'USA imports {summary["usa_im_bn"]:.3f} bn. USA exports {summary["usa_ex_bn"]:.3f} bn. '
        f'Census IMDB goods con_val {summary["census_goods_bn"]:.3f} bn. All-HS con_val {summary["census_all_bn"]:.3f} bn.',
        f'Moved-out goods {summary["moved_world_bn"]:.3f} bn world. USA BACI imports {summary["moved_usa_bn"]:.3f} bn. '
        f'USA Census con_val {summary["census_moved_bn"]:.3f} bn. ely (HS 271600) left for S11: {summary["ely_bn"]:.3f} bn. '
        f'HS 220190, 270500 and 284450 are booked as fbt, gas and chm.',
        f'Single-country diagonals dropped: {summary["dropped_bn"]:.3f} bn. Composite diagonals stay.',
        f'Like-for-like residual (27 goods, {"79 " if YEAR == 2022 else ""}ICIO exporters, net of BaTIS built) {summary["residual_bn"]:.1f} bn. '
        f'Non-ICIO residual {summary["no_icio_bn"]:.1f} bn. Top ICIO: {summary["top"]}.',
        f'BACI ICIO-to-ICIO on the 27 goods {summary["baci_ii_bn"]:.1f} bn. ICIO goods-industry pairs {summary["icio_ii_bn"]:.1f} bn. '
        f'Net margin of ICIO exporters {summary["margin_bn"]:.1f} bn.',
        f'Census PR+VI exports {summary["pri_x_bn"]:.3f} bn, imports {summary["pri_m_bn"]:.3f} bn. Not added to USA. '
        f'The PR/VI share of BACI 842 is not computable.',
        '',
        'VXSB equals VFOB. pre_tax is yes. S10 divides by the export-tax power.',
        'io_s07.csv.gz is a byte copy of io_s06.csv.gz.',
        '',
        '## Open points',
        '',
        '- Re-export cleaning is still three hubs. R3 is the like-for-like residual.',
        '- HKG, SGP and NLD imports are converted to retained imports (S07-H15, retained_imports_s07r.csv). '
        'NLD, BEL, ARE and PAN imports are not converted.',
        '- S09 wording that there is no wat trade should say no wat services, once S09 is rerun. Not started here.',
        '- BACI mirror averaging is used as published.',
        '- The tariff concordance move waits for the S10 rerun. We confirmed 2026-10-21 14:01 UTC+7 that S10 will use S01 at 5ddbe4d.',
        '- S13 removes the ICIO trd/rdt export-margin cells in FIT.',
    ]
    open(S.dir + '/REVIEW_BRIEF.md', 'w').write('\n'.join(lines) + '\n')
    asks = [f for f in S.flags if f['needs_decision'] == 'yes']
    open(S.dir + '/OPEN_DECISIONS.md', 'w').write(
        '# OPEN_DECISIONS\n\n'
        + (''.join(f'- **{f["id"]}** ({f["subject"]}): {f["text"]}\n' for f in asks) if asks else 'None.\n')
        + '\nEarlier decisions: decided 2026-10-21 13:52 UTC+7, reversed Decision 1. '
        'decided 2026-10-21 14:00 UTC+7, retired the Puerto Rico carve.\n'
    )


if __name__ == '__main__':
    main()
