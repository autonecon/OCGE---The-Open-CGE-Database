#!/usr/bin/env python3
# File: dataset/build/s13_fit.py (stage S13 of the database build, FIT).
# What it does: for every region, fits the cleaned national input-output table (io_s12 from S12) to the held
# targets with GTAP's FIT method (GTAP 12 ch.17A): held trade, C, G and I that give the S02 GDP, held tax rates,
# held energy output values and S12 factor shares. Each region is one cross-entropy problem (s13_fit/fit.py).
# Reads (all registered as inputs of the stage): S01 regions and sectors; S02 macro totals; S03 representative
# table; S05 donor weights; S09 services and travel trade; S10 goods trade, tax rates, farm support and product-tax
# layers; S11 energy trade, VST, energy values and caps, own-use shares, fuel subsidies and power fuels; S12 io_s12
# and factor payments; data/ extracts named below (UNSD energy, IMF WoRLD, Eurostat, UN AMA); config/s13/ tables.
# Writes (stages/S13_fit/output): io_s13.csv.gz (the fitted table), factors_s13.csv.gz, trade_s13.csv.gz,
# macro_s13.csv, energy_targets_s13.csv, tax rates and cells plus one report CSV per check family.
# Switch: run as a stage (python3 s13_fit.py); method choices come from config/s13/s13_choices.csv. The environment
# variables S13_ANALYSIS_CHOICES and S13_ANALYSIS_REGIONS make an analysis run that never stamps.
# Units: USD million at base-year prices (GTAP_BASE_YEAR, default 2022). Purchases at basic prices in the output.
# Basis of trade: exports at basic (VXSB) and FOB (VFOB) values, imports at CIF (VCIF) and basic (VMSB) values.
"""S13 FIT (GTAP 12 ch.17A; PLAN §3(i)).

Each region's table is fitted to the held targets by GTAP's FIT objective (eq. 17.1 + 17.2 with unit
weights, the column-share cross-entropy weighted by column totals); the method is in the s13_fit package.

1. Held trade: exports at basic prices (goods S10, energy S11, services and travel S09) and VST (S11);
   imports at basic prices (same sources). B06 travel is split into oil and gas; travel on an energy good is
   kept within the domestic sales S11 leaves (output target less S11 exports).
2. C, G and I: S02 values times one factor per region so that GDP = S02 GDP with trade fixed (decision 2).
3. Tax rates (ch.17A items 4-5, held): the energy rows carry GTAP ad valorem energy-tax rates, the S10 specific
   rates over the S11 basic prices (ch.12 §12.4.4; fix list A1), on top of the column's general rate, the io_s12
   net product-tax rate of the other purchases, placed by commodity with the S10 VAT and excise layers and the
   Eurostat product control, the column total unchanged (non_energy_rates, QA round 2 P1; ch.2 Table 2.3, ch.8);
   and the S10 farm support on crp as an output tax and an input tax (ch.11A; the decision 2026-10-23).
4. Energy: the S11 coal, oil, gas and petroleum output values with target = yes.
5. The prior: io_s12 with stock change and the G-revision gap removed, dpabr in households, negative
   purchases cleaned, representative-table columns for activities with exports or a target and no prior
   column (ch.9D), shut rows and columns where output is zero, and the ch.12 §12.4.1 smears.
6. Value added is split by the S12 factor shares; factor taxes move with EVFP (factors_s13).

Any region that does not reach every held row stops the stamp and is named (no plugs, PLAN §3(i)).
Choices come from config/s13/s13_choices.csv (s13_fit/config.py).
"""
import gzip
import os
import subprocess
import sys

import numpy as np
import pandas as pd

# Make the build folder importable (lib/, s13_fit/, s12_factors/, screens/).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib.stagekit import Stage, ROOT, BUILD, STAGES, DATA, BASE_YEAR, data_file  # noqa: E402
from lib.stagekit import vfile  # noqa: E402  (v5.6 SAM-off twin)
from lib.private_files import private_paths  # noqa: E402
from s13_fit import config as C  # noqa: E402
from s13_fit import method as M  # noqa: E402
from s13_fit import checks as K  # noqa: E402
from s13_fit import energy as EN  # noqa: E402
from s13_fit import ptax_source as PS  # noqa: E402
from s13_fit.method import FD, FACTORS, ENERGY_TRADE  # noqa: E402
from s12_factors.checks import secret_scan  # noqa: E402
import screens.s13_suite as SCR  # noqa: E402

# UP: the upstream stage folders whose stamped outputs S13 reads.
UP = {
    'S01': STAGES + '/S01_sets_registry',
    'S02': STAGES + '/S02_macro',
    'S03': STAGES + '/S03_io_cleaning',
    'S05': STAGES + '/S05_composite',
    'S09': STAGES + '/S09_services',
    'S10': STAGES + '/S10_tariffs_taxes',
    'S11': STAGES + '/S11_energy',
    'S12': STAGES + '/S12_factors',
}
# CITE: the citation written to the ledger for each kind of change to the prior (rule name -> source).
CITE = {
    'dpabr_to_households': 'GTAP 12 ch.10B p.3',
    'negative_cells': 'GTAP 12 ch.8 §8.3 p.3',
    'negative_va': 'S12 negative_va; S13 config negative_va',
    'zero_output_no_domestic_sales': 'GTAP 12 ch.17A (no output, no sales)',
    'target_all_exported_no_domestic_sales': 'GTAP 12 ch.12 §12.4.1 targets; S13 config all_exported_energy',
    'zero_output_column_prior': 'GTAP 12 ch.9D (representative table)',
    'zero_imports': 'GTAP 12 ch.17A item 2 (imports held)',
    'gov_inv_energy_removed': 'GTAP 12 ch.17A footnote 4',
    'io12_column_imbalance': 'GTAP 12 ch.17A eq. 17.22 (output equals cost); S12 io_s12 gap',
    'io12_row_imbalance': 'GTAP 12 ch.17A eq. 17.28 (output equals sales); S12 io_s12 gap',
    'rep_column_tls_in_va': 'GTAP 12 ch.9D (representative table); S13 config zero_output_column',
    'shut_column': 'S13 config shut_activity',
    'prior_without_va': 'GTAP 12 ch.9D (representative table); S13 config prior_without_va (we, S14 card 2026-10-24)',
    'fuel_subsidies': 'Chepeliev, McDougall and van der Mensbrugghe (2018) §3.1-3.2; GTAP 12 ch.3 §3.2.4 (fix-round B15, decided 2026-10-24)',
    'overgrown_column_structure': 'GTAP 12 ch.9D (representative table), narrowed to income peers (QA of the shock report, 11 Dec 2026)',
    'product_tax_source': 'GTAP 12 ch.8 Appendix A (tax revenue scaled to the reported revenue), ch.9D (representative table for structure), ch.15 (IMF GFS)',
}
# Report thresholds (source not recorded in code): a cell "moved" if it changed by more than 25% and is at least
# USD 100 million; 20 top moves per region are written; ICIO_GATE 2% is the PLAN fit-report gate on intermediate
# cells; BAND 10% is the PLAN band for the C, G and I factor.
MOVE_REL, MOVE_MUSD, TOP_MOVES = 0.25, 100.0, 20
ICIO_GATE = 0.02
BAND = 0.10



H90FIT_ABS_TOL = 1e-4   # beta v5 build: S13-H90fit tolerance on the ratio (fit rounding)

OWN_TARGET_TOL = 0.05     # beta v6 D2: S13 vs the S05 own-table targets; 2.2% seen between builds (ZMB M)


# USD million -> USD billion.
def bn(x):
    return x / 1000.0


# income_peer_columns(): cost shares of the income peers of one activity (overgrown_column_structure, QA of the
# shock report 11 Dec 2026). GTAP 12 ch.9D fills a region's missing structure from a representative table; here the
# table is narrowed to the region's income peers, as asked by the QA (a world average gives a low-income electronics
# assembler the cost structure of a rich-country plant).
#   io: io_s12 (all regions); gdppc: log GDP per head by region; sectors: activities; reg, c: region and activity;
#   excluded: {(region, activity)} that cannot be peers (their own column is overgrown); imp_share: {good: the region's
#   own import share of the good}.
# Returns (shares, peers): shares = {'domestic X' | 'imported X' | 'va' | 'tls': share of the column, summing to 1},
# native commodity codes (oil and gas apart); or (None, []) when fewer than C.PEER_MIN_COUNT peers qualify.
def income_peer_columns(io_c, gdppc, reg, c, excluded, imp_share):
    col = io_c[c]                                   # io_s12 column c, rows by (region, row)
    out = col.xs('OUT', level='row')                # S12 output of activity c by region
    va_rows = [x for x in col.index.get_level_values('row').unique() if x.startswith('EVFP_')] + ['OTAX']
    # Candidate peers: another region, own output of c at least PEER_MIN_OUT, positive value added, not overgrown.
    cand = []
    for p_, o_ in out.items():
        if p_ == reg or o_ < C.PEER_MIN_OUT or (p_, c) in excluded or p_ not in gdppc.index:
            continue
        va_p = sum(float(col.get((p_, x), 0.0)) for x in va_rows)
        if va_p <= 0:
            continue
        cand.append((abs(gdppc[p_] - gdppc[reg]), p_))
    peers = [p_ for _, p_ in sorted(cand)[:C.PEER_COUNT]]
    if len(peers) < C.PEER_MIN_COUNT:
        return None, []
    # Each peer's column as shares of its own total; negative cells count 0; the peers are averaged with equal weight
    # (a structure, not a volume), then normalised to sum to 1.
    acc = {}
    for p_ in peers:
        cp = col.xs(p_, level='region')
        sh = {}
        for x, v in cp.items():
            # domestic and imported purchases of a good are added: the peers' sourcing is theirs, not this region's
            # (dev run 11 Dec: income peers' nfm buys imported ore, so Chile's and Guinea's refiners lost domestic ore)
            if x.startswith(('dom_', 'imp_')):
                sh['use ' + x[4:]] = sh.get('use ' + x[4:], 0.0) + max(float(v), 0.0)
        sh['va'] = max(sum(float(cp.get(x, 0.0)) for x in va_rows), 0.0)
        sh['tls'] = max(float(cp.get('TLS', 0.0)), 0.0)
        tot = sum(sh.values())
        for k, v in sh.items():
            acc[k] = acc.get(k, 0.0) + v / tot / len(peers)
    tot = sum(acc.values())
    use = {k: v / tot for k, v in acc.items()}
    # Each good's use is split into domestic and imported at the region's own import share of that good (its io_s12
    # rows: imports over domestic plus imports, every buyer), the import-proportionality rule GTAP uses for tables
    # that have no import matrix (chapter reference to confirm); a good with no use in the region's rows is taken as domestic.
    out = {'va': use.get('va', 0.0), 'tls': use.get('tls', 0.0)}
    for k, v in use.items():
        if not k.startswith('use '):
            continue
        g = k[4:]
        m_sh = imp_share.get(g, 0.0)
        out['domestic ' + g] = v * (1.0 - m_sh)
        out['imported ' + g] = v * m_sh
    return out, peers


# main(): the whole stage, in sections: inputs; 1. held trade; 2. macro targets; 3-5. fit every region with its
# fallbacks; 6. factors; checks; screens; outputs.
def main():
    choices = C.load_choices()
    V = {k: r['value'] for k, r in choices.items()}
    # analysis runs only (QA review A-02 hold ablation, tools/s13_hold_ablation.py): S13_ANALYSIS_CHOICES overrides choice
    # values (choice=value,...), S13_ANALYSIS_REGIONS fits a subset; either one marks the run dirty, so it never stamps
    an_choices = dict(kv.split('=', 1) for kv in os.environ.get('S13_ANALYSIS_CHOICES', '').split(',') if kv)
    an_regions = [x for x in os.environ.get('S13_ANALYSIS_REGIONS', '').split(',') if x]
    for k, v in an_choices.items():
        if k not in C.CHOICES or v not in C.CHOICES[k]:
            raise SystemExit(f'S13_ANALYSIS_CHOICES: {k}={v} is not an implemented choice value')
        V[k] = v
    # Stage (lib/stagekit.py) records inputs, checks, ledger adjustments, flags and outputs, and stamps the stage only
    # when no hard check fails.
    S = Stage('S13', 'fit')
    if an_choices or an_regions:
        S.dirty = True
        S.log(f'ANALYSIS RUN (no STAMP): choices {an_choices or "-"}; regions {an_regions or "all"}')
    I = S.inp
    S.check('S13-Hconfig', f'config/s13/s13_choices.csv has the {len(C.CHOICES)} choices this code implements, each with decided_by and decided_at',
            'hard', len(choices), len(C.CHOICES), len(choices) == len(C.CHOICES), 's13_choices',
            'Departures and choices not in the GTAP text: ' + ', '.join(k for k, r in choices.items() if r['gtap_status'] in ('departure_logged', 'not_in_gtap_text')))
    for k in UP.values():
        S.upstream(k)
    I(C.CHOICES_PATH, 'S13 choices')

    # Inputs. I(path, label) registers each file as a stage input (SHA checked against the manifest) and returns its path.
    # ------------------------------------------------------------- inputs
    regions = pd.read_csv(I(UP['S01'] + '/output/regions.csv', 'S01 regions'))
    sectors = pd.read_csv(I(UP['S01'] + '/output/sectors.csv', 'S01 sectors'))['sector'].tolist()
    macro = pd.read_csv(I(UP['S02'] + '/output/macro_regions.csv', 'S02 GDP, C, G, GFCF'))
    rep = pd.read_csv(I(UP['S03'] + '/output/representative_table.csv', 'S03 representative table (ch.9D)'))
    svc = pd.read_csv(I(UP['S09'] + '/output/vxsb_services_s09.csv.gz', 'S09 services trade'))
    trv = pd.read_csv(I(UP['S09'] + '/output/travel_s09.csv.gz', 'S09 travel goods'))
    gx = pd.read_csv(I(UP['S10'] + '/output/vfob_s10.csv.gz', 'S10 goods exports VXSB/VFOB'))
    gm = pd.read_csv(I(UP['S10'] + '/output/vmsb_s10.csv.gz', 'S10 goods imports VCIF/VMSB'))
    sup = pd.read_csv(I(UP['S10'] + '/output/support_s10.csv', 'S10 farm support (PSE)'))
    # S10 specific energy-tax rates by use class, needed when the energy rows carry GTAP ad valorem energy-tax rates.
    spec10 = None
    if V['tax_rates'].startswith('energy_rows'):
        spec10 = pd.read_csv(I(UP['S10'] + '/output/energy_tax_s10.csv', 'S10 specific energy-tax rates by use class (fix list A1; GTAP 12 ch.12 §12.4.4)'),
                             keep_default_na=False, na_values=[''])
    # Non-energy product-tax structure by commodity (VAT and excise layers, Eurostat control), per region.
    pt_layers = {}
    pt_src = None
    if V['non_energy_rates'] != 'one_general_rate_per_column':
        # QA round 2 P1: the commodity structure of the non-energy product taxes (S10 product_tax_pattern)
        pt_ctl = pd.read_csv(I(UP['S10'] + '/output/product_tax_control_s10.csv', 'S10 Eurostat product control (non_energy_rates)'))
        if V['non_energy_rates'] == C.NON_ENERGY_SOURCE_RATES:
            # deep QA bug 1: the control as a source rate per group, D21X31 / (TS_BP - P6) of the same Eurostat tables
            from s10_tariffs.product_tax import CPA_GROUPS
            from lib.stagekit import OLDER_BY_DESIGN
            eu = {k: pd.read_csv(I(data_file(k), f'Eurostat {k} (non_energy_rates source rates, deep QA bug 1)'))
                  for k in ('s13_eurostat_ts_bp', 's13_eurostat_ts_bp_prev', 's13_eurostat_p6_bp', 's13_eurostat_p6_bp_prev',
                            's13_eurostat_p6_pp', 's13_eurostat_p3_hh')}
            for k in ('s13_eurostat_ts_bp_prev', 's13_eurostat_p6_bp_prev'):
                OLDER_BY_DESIGN[os.path.normpath(data_file(k))] = ('earlier years of the Eurostat use table at basic prices: the export-share '
                                                                   'fallback for countries without a base-year table')
            pt_src = PS.eurostat_source_rates(pt_ctl, CPA_GROUPS, [eu['s13_eurostat_ts_bp'], eu['s13_eurostat_ts_bp_prev']],
                                              [eu['s13_eurostat_p6_bp'], eu['s13_eurostat_p6_bp_prev']], [eu['s13_eurostat_p6_pp']],
                                              [eu['s13_eurostat_p3_hh']])
        pt_layers = M.product_tax_layers(
            pd.read_csv(I(UP['S10'] + '/output/product_tax_pattern_s10.csv', 'S10 VAT weights by agent and commodity (non_energy_rates)')),
            pd.read_csv(I(UP['S10'] + '/output/product_tax_layers_s10.csv', 'S10 GRS VAT and excise revenue (non_energy_rates)')),
            pt_ctl, sectors, source_rates=pt_src)
    ex = pd.read_csv(I(UP['S11'] + '/output/vfob_energy_s11.csv.gz', 'S11 energy exports'))
    xt10 = pd.read_csv(I(UP['S10'] + '/output/export_tax_s10.csv', 'S10 export-tax rates (fix list A2: S13-Hxtax)'))
    em = pd.read_csv(I(UP['S11'] + '/output/vmsb_energy_s11.csv.gz', 'S11 energy imports'))
    vst = pd.read_csv(I(UP['S11'] + '/output/vst_s11.csv', 'S11 VST'))
    evs = pd.read_csv(I(UP['S11'] + '/output/energy_values_s11.csv', 'S11 energy output values (targets)'))
    ecaps = pd.read_csv(I(UP['S11'] + '/output/energy_use_caps_s11.csv', 'S11 energy-balance caps: refinery crude intake, gas own use (fix-round A10)'))
    # capd: the S11 energy-balance caps by region (refinery crude intake, gas own use), unless the choice is off.
    capd = {x['region']: x for x in ecaps.to_dict('records')} if V['energy_use_caps'] != 'off' else {}
    # fix round wG (QA round 2 P5): S11 UNSD own use + losses shares of output, the cap on the energy diagonals
    ou11 = pd.read_csv(I(UP['S11'] + '/output/own_use_s11.csv', 'S11 own use + losses shares of output'))
    # own_capd[region][good] = UNSD own use + losses share of output: the cap on each energy diagonal.
    own_capd = {}
    if V['own_use_cap'] != 'off':
        for x in ou11.dropna(subset=['own_use_share']).itertuples():
            if x.commodity == 'pet' and V['own_use_cap'] == C.OWN_USE_CAP_V3:
                continue                # beta v3 rule: the refinery diagonal is not capped
            own_capd.setdefault(x.region, {})[x.commodity] = float(x.own_use_share)
    # beta v5 N1 (s13 choice own_use_cap_listed; our rule, not in the GTAP text): listed non-energy diagonals (NGA fbt)
    own_listed = C.read_own_use_listed(I(C.OWN_USE_LISTED_PATH, 'listed non-energy own-use caps (beta v5 N1)')) if V['own_use_cap_listed'] == C.OWN_USE_LISTED else {}
    for reg_, d_ in own_listed.items():
        own_capd.setdefault(reg_, {}).update(d_)
    # fix round wG (QA round 2 P7): PSE B1 sub-items on the input they pay for
    # PSE (OECD Producer Support Estimate) input items: at base year 2022 the v5.6 official-outturn values may replace them.
    pse_path = (C.CONFIG_DIR + '/pse_input_items_2022_v56.csv' if BASE_YEAR == 2022 and V['pse_input_items_2022_values'] == 'official_outturns_v56'
                else C.year_table('pse_input_items'))
    pse_items = C.read_pse_items(pse_path) if V['pse_input_items'] != 'off' else {}
    I(pse_path, 'PSE B1 variable-input items by input')
    # fix-round B15: the S11 IEA consumption subsidies (GTAP's booking; the decision 2026-10-24): the IEA price-gap rows and,
    # since our 2026-10-24 extension, every other row with an IEA subsidy (fuel_subsidies_s11.csv source_rule)
    fuel_on = V['fuel_subsidies'] != 'off'
    fsub = pd.read_csv(I(UP['S11'] + '/output/fuel_subsidies_s11.csv', 'S11 fuel consumption subsidies (fix-round B15)')) if fuel_on else None
    # round 3 final QA 2 items 3 and 5: the S11 power-column fuel values and the energy balance's crude users
    pcs = pd.read_csv(I(UP['S11'] + '/output/crude_cell_split_s11.csv', 'S11 listed crude users: UNSD crude, gas and pet burn at S11 prices (power_fuel_cells)'))
    crude_cfg = pd.read_csv(I(BUILD + '/config/s11/crude_direct_users.csv', 'S11 listed crude users (crude_smear_users)'))
    # crude_cols: the columns allowed to buy crude (refining, the oil industry, listed direct users and households
    # unless the no-households value is chosen). B06 in the S11 config is the combined oil and gas column.
    crude_cols = None
    if V['crude_smear_users'] in (M.CRUDE_SMEAR_USERS, M.CRUDE_SMEAR_USERS_NO_HH):
        # households keep their small smear weight: the model's CDE private demand needs a positive purchase of every
        # good in every region (a zero qpa/ppa is 0/0 at calibration, S15-Hjulia)
        crude_cols = {('oil' if c == 'B06' else c) for c in crude_cfg['io_column']} | {M.CRUDE_REFINERY, 'oil', 'p'}
        if V['crude_smear_users'] == M.CRUDE_SMEAR_USERS_NO_HH:
            # 8 Dec 2026 (deep QA bug 3; GTAP 12 ch.12 §12.2.2-12.2.4): households are not a crude user; the S15
            # household seed keeps the CDE purchase positive (household_crude_seed_s15.csv)
            crude_cols = crude_cols - {'p'}
    # io: the S12 table in long-wide form (one row per region and table row, one column per agent).
    io = pd.read_csv(I(UP['S12'] + '/output/io_s12.csv.gz', 'io_s12'))
    # Electricity output target: several options decide whether the ely row is held and at what value (see ely_floor).
    # beta v4 P1 floor only (s11 choice ely_output_value, decided 2026-10-26; our rule, not in the GTAP text): the S11 ely value
    # only raises the prior ely column; the donor-scaled regions keep the S11 value (ely_target_rule = value)
    ely_lb = V['ely_floor_mode'] == C.ELY_FLOOR_LOWER
    # beta v4 H2 (s13 choice ely_hold_net_own_use, default off; our rule, not in the GTAP text): the hold takes the prior net
    # of the domestic own use the cap nets out, and in the IEA electricity-subsidy regions at least the S11 value
    ely_h2 = V['ely_hold_net_own_use'] == C.ELY_HOLD_NET and not ely_lb
    ely_net = M.ely_netted_own_use(io, own_capd) if ely_h2 else {}
    ely_smin = (set(fsub.loc[(fsub['commodity'] == 'ely') & (fsub['subsidy_musd'] > 0), 'region'])
                if ely_h2 and fsub is not None else set())
    # beta v5.5 (s13 choice ely_subsidy_region_hold; decided 2026-10-27 22:14 UTC; our rule, not in the GTAP text): these regions
    # keep the tariff-level hold, and their booked ely subsidy rate is capped (method.ELY_SUB_RHO_MAX) to fit inside it
    ely_sub_cap = set()
    if V['ely_subsidy_region_hold'] == C.ELY_SUB_TARIFF:
        ely_sub_cap, ely_smin = ely_smin, set()
    # beta v4 H2 add-on (s13 choice ely_hold_cap, default off): the held value at most the S11 value marked up by m
    ely_cap_m = M.ELY_HOLD_CAP.get(V['ely_hold_cap']) if not ely_lb else None
    if ely_lb and (V['ely_hold_net_own_use'] != 'off' or V['ely_hold_cap'] != 'off' or V['ely_output_anchor'] != 'off'):
        # review of PR #105: H2 and the cap act on the hold only; with the lower-bound floor they would be silently inert
        raise SystemExit('s13 ely_floor_mode is the lower bound: set ely_hold_net_own_use, ely_hold_cap and ely_output_anchor to off (they act on the hold only)')
    # beta v4 anchor B (s13 choice ely_output_anchor, default off; GTAP 12 ch.12 §12.3.6-12.4.3): in the listed regions the ely
    # hold is the measured value, use-class prices x S11 volumes plus any 2022 price-shield payment to suppliers
    ely_anc_on = V['ely_output_anchor'] == C.ELY_ANCHOR and not ely_lb
    I(C.year_table('ely_output_anchor'), f'ely {BASE_YEAR} household share and use-class prices by region (anchor B)')
    I(C.year_table('ely_price_shield'), f'ely {BASE_YEAR} price-shield payments to suppliers (anchor B)')
    anc_tab = C.read_ely_anchor() if ely_anc_on else {}
    ely_shield = C.read_ely_shield() if ely_anc_on else {}
    ely_anchor = M.ely_anchor_values(evs, anc_tab, ely_shield)
    ely_sub_cap -= set(ely_anchor)          # beta v5.5: a measured-price anchor region keeps its v5 hold and subsidy
    # v6.1 item 4 (s13 choice ely_output_national_accounts, default off): the listed regions (AGO, GNQ) are held at the
    # output sized to their 2022 national-accounts power VA (or output) share of GDP; they stay in the ely subsidy cap
    I(C.ELY_NA_PATH, f'ely target outputs at the {BASE_YEAR} national-accounts power VA or output share of GDP (v6.1 item 4)')
    ely_na = C.read_ely_national_accounts(V['ely_output_national_accounts']) if V['ely_output_national_accounts'] != 'off' and not ely_lb else {}
    if set(ely_na) & set(ely_anchor):
        raise SystemExit(f's13: regions in both ely_output_anchor and ely_output_national_accounts: {sorted(set(ely_na) & set(ely_anchor))}')
    # ely_fl rows: (region, S11 value, prior, floor, held); held NaN means the row fits free first.
    evs, ely_fl = M.ely_floor(evs, io, lower_bound=ely_lb, net_own=ely_net, s11_min=ely_smin, cap_m=ely_cap_m, anchor={**ely_anchor, **ely_na},
                              exports_plus_domestic=V['ely_floor_exports_bind'] == 'exports_plus_s11_domestic_sales')
    ely_free = {reg_: f_ for reg_, v_, p_, f_, h_ in ely_fl if not np.isfinite(h_)}     # fitted free, held at f_ if below
    ely_second = []
    for reg_, v_, p_, f_, h_ in ely_fl:
        if np.isfinite(h_) and h_ != v_:
            S.adjust(reg_, 'ely output target (S11 value, USD million)', v_, h_, 'ely_output_value floor',
                     'beta v4 P1 floor: max(prior ely column, 90 percent rule floor or S11 value); our rule, not in the GTAP text'
                     + ('; H2: prior less the netted own use, at least the S11 value in IEA ely-subsidy regions' if ely_h2 else ''), 'ELY-FLOOR')
    # raised: regions held at a floor above their prior, largest rise first (for the report).
    raised = sorted((x for x in ely_fl if np.isfinite(x[4]) and x[4] > x[2] + 1e-9), key=lambda x: -(x[4] - x[2]))
    fac12 = pd.read_csv(I(UP['S12'] + '/output/factors_s12.csv.gz', 'S12 factor payments and taxes'))
    # fix list A1 (GTAP 12 ch.12 §12.4.4): the S10 specific energy-tax rates as ad valorem rates at the S11 basic prices
    tls_energy, energy_notes = (M.energy_ad_valorem(spec10, evs, io, sectors) if spec10 is not None else (None, []))
    # QA review F-04 (s13 choice energy_tax_revenue): a source region's energy-tax rates scaled to its S10 revenue on the
    # S11-valued energy rows before the fit (GTAP 12 ch.8 Appendix A); the fit then holds the rates (ch.17A items 4-5)
    erev, erev_notes = None, []
    if tls_energy is not None and V['energy_tax_revenue'] == M.ENERGY_TAX_REVENUE:
        tls_energy, erev, erev_notes = M.scale_energy_rates_to_source(tls_energy, spec10, evs, io, sectors,
                                                                      targets=M.output_targets(V['energy_targets']))   # beta v4 P34

    R_ = regions.set_index('region')
    regs = sorted(R_.index)
    # fix round S16 (QA review C-03): gas into pipeline transport (msp) at most the UNSD 2022 pipeline-transport gas flow
    # (commodity 3000, transaction 1226, TJ) at the S11 domestic gas price (40 GJ per kcm, S11 basis); single economies that report it
    # Pipeline gas cap in USD million: TJ x 1000 GJ / (40 GJ per thousand cubic metres) x the S11 domestic gas price
    # (per thousand cubic metres) / 1e6, i.e. TJ x price / 40e3 (40 GJ per kcm is the S11 conversion stated above).
    pipe_caps = {}
    if V['energy_user_cells'] == M.ENERGY_USER_CELLS:
        un = pd.read_csv(I(data_file('unsd_energy'), f'UNSD {BASE_YEAR} pipeline-transport gas (energy_user_cells)'), dtype=str,
                         usecols=['REF_AREA', 'COMMODITY', 'TRANSACTION', 'OBS_VALUE', 'UNIT_MEASURE'])
        if BASE_YEAR != 2022:   # 2024 port: an area with no base-year row takes its previous-year rows (the PREP and S11 rule)
            un_p = pd.read_csv(I(data_file('unsd_energy_prev'), f'UNSD {BASE_YEAR - 1} (areas with no {BASE_YEAR} rows)'), dtype=str,
                               usecols=['REF_AREA', 'COMMODITY', 'TRANSACTION', 'OBS_VALUE', 'UNIT_MEASURE'])
            from s11_energy.sources import unsd_area_file   # the latest complete balance per area (the S11 rule)
            pick_ = unsd_area_file([data_file('unsd_energy'), data_file('unsd_energy_prev')])
            # Keep, per area, the rows of the file holding its latest complete balance (0 = base year, 1 = previous year).
            un = pd.concat([un[un['REF_AREA'].str.zfill(3).map(pick_) == 0], un_p[un_p['REF_AREA'].str.zfill(3).map(pick_) == 1]], ignore_index=True)
        iso = pd.read_csv(I(BUILD + '/config/prep_energy/iso3166_alpha.csv', 'ISO 3166 numeric to alpha-3'), dtype=str)
        un = un[(un['COMMODITY'] == '3000') & (un['TRANSACTION'] == '1226') & (un['UNIT_MEASURE'] == 'TJ')]
        un = un.assign(region=un['REF_AREA'].map(dict(zip(iso['numeric'], iso['alpha3']))), tj=un['OBS_VALUE'].astype(float))
        gp = evs[evs['commodity'] == 'gas'].set_index('region')['domestic_price']
        for x in un.dropna(subset=['region']).itertuples():
            if x.region in R_.index and x.region in gp.index and np.isfinite(gp[x.region]) and x.tj > 0:
                pipe_caps[x.region] = {('gas', 'msp'): float(x.tj) * float(gp[x.region]) / 40e3}  # USD million
        S.log(f'pipeline-transport gas caps: {len(pipe_caps)} regions')
    if sorted(io['region'].unique()) != regs:
        raise SystemExit('io_s12 regions do not match the S01 regions')
    # Energy goods' trade comes from S11, so they are removed from the S10 goods files.
    gx = gx[~gx['sector'].isin(ENERGY_TRADE)]
    gm = gm[~gm['sector'].isin(ENERGY_TRADE)]
    evs_t = evs[evs['target'] == 'yes']
    # tout[(region, good)] = held output value (USD million) of every S11 row marked target = yes.
    tout = {(r.region, r.commodity): float(r.output_value) for r in evs_t.itertuples()}
    for reg_ in ely_free:          # beta v4 P1 lower bound: the ely row fits free (held at the floor only if it lands below)
        tout.pop((reg_, 'ely'), None)
    # beta v4 P38 (choice tiny_energy_activity, default off; labelled departure): tiny energy activities with no exports shut
    tiny = M.tiny_energy(evs_t) if V['tiny_energy_activity'] == C.TINY_ENERGY else []
    # beta v4 dry run 3 (CHL coal, S13-Hfit): the target falls to the activity's S11 exports (at most TINY_MAX_EXPORT), not to 0;
    # CHL coal keeps 5 USD of exports, which no output of 0 can supply (MC_coa infeasible). With exports the row is all
    # exported (no domestic sales, as with a zero target); with none the activity shuts
    tiny_x = {(x.region, x.commodity): max(float(x.export_value), 0.0) for x in evs_t.itertuples()}
    for reg_, com_, v_, m_ in tiny:
        tout[(reg_, com_)] = tiny_x[(reg_, com_)]
        S.adjust(reg_, f'{com_} output (S11 target, USD million)', v_, tout[(reg_, com_)], V['tiny_energy_activity'],
                 'beta v4 P38; not in the GTAP 12 text', 'TINY-ENERGY-SHUT')
    S.check('S13-Rtiny', 'Beta v4 P38 (choice tiny_energy_activity; default off; not in the GTAP 12 text): S11 energy activities below '
            f'{M.TINY_MAX_MUSD:g} USD million and {M.TINY_MAX_SHARE:.0%} of output plus imports, or below {M.TINY_ABS_MUSD:g} USD million, with exports of '
            f'at most {M.TINY_MAX_EXPORT * 1e3:g} thousand USD: output target cut to the exports (none: shut)',
            'report', len(tiny), 'n/a', True, 'tiny_energy_activity',
            f"{V['tiny_energy_activity']}; " + ('; '.join(f'{r} {c} {v:.2f} (imports {m:.0f})' for r, c, v, m in tiny) or 'none'))
    # repd[sector] = the S03 representative-table cost shares of the sector (used for activities with no prior column).
    # rep_b06: the world split of B06 purchases into oil and gas, domestic and imported.
    rep = rep[rep['side'] == 'cost']
    repd = {s: dict(zip(g['item'], g['share'])) for s, g in rep.groupby('sector')}
    dsum = io[io['row'].isin(['dom_oil', 'dom_gas'])].groupby('row')[sectors].sum().sum(axis=1)
    isum = io[io['row'].isin(['imp_oil', 'imp_gas'])].groupby('row')[sectors].sum().sum(axis=1)
    rep_b06 = {('dom', 'oil'): dsum['dom_oil'] / dsum.sum(), ('dom', 'gas'): dsum['dom_gas'] / dsum.sum(),
               ('imp', 'oil'): isum['imp_oil'] / isum.sum(), ('imp', 'gas'): isum['imp_gas'] / isum.sum()}
    # supd[region] = S10 farm support on crops (crp) by basis (input, output), plus the listed PSE input items.
    supd = {r: g.groupby('basis')['value_musd'].sum().to_dict() for r, g in sup[sup['sector'] == 'crp'].groupby('region')}
    for r, it in pse_items.items():
        if r in supd:
            supd[r]['input_items'] = it
    # round-3 QA item 9: the PSE input remainder on the region's B1 rows instead of every crp input
    pse_rem = C.read_pse_remainder() if V['pse_input_items'].startswith('listed_items_on_their_row_remainder_on_the_listed_b1_rows') else {}
    I(C.year_table('pse_input_remainder'), 'PSE B1 rows of the input-support remainder by region (round-3 QA item 9)')
    for r, rr in pse_rem.items():
        if r in supd:
            supd[r]['remainder_rows'] = rr
    # Fuel subsidies (fix-round B15): one row per (region, good) with the S11 IEA subsidy, the NEERS part already in
    # the S10 energy-tax rates and the amount left to book; sub_book[region][good] = money to book in the prior.
    # B15 double counting: the S10 energy rates are net of the NEERS subsidies (s10 choice energy_subsidies). On a row that
    # gets the IEA subsidy, the NEERS subsidy S10 already placed there is part of it, so S13 books the rest only.
    sub_rows, sub_book, neer_src = [], {}, {}
    neer_col = tls_energy is not None and 'neer_subsidy_rate' in tls_energy.columns
    if fuel_on and len(fsub):
        if tls_energy is not None:
            te = tls_energy[tls_energy['commodity'].isin(M.SUBSIDY_COMMODITIES)]
            neer_src = {k: str(g['source'].iloc[0]) for k, g in te.groupby(['region', 'commodity'])}
            neer_amt = ((te['neer_subsidy_rate'] * te['basic_musd']).groupby([te['region'], te['commodity']]).sum().to_dict()
                        if neer_col else {})
        else:
            neer_amt = {}
        net = V['fuel_subsidy_neer_overlap'] == 'iea_subsidy_net_of_the_neer_subsidy_on_the_row'
        for x in fsub.itertuples():
            nm = float(neer_amt.get((x.region, x.commodity), 0.0))
            # To book = IEA subsidy less the NEERS subsidy on the row (NEERS amounts are negative, so -nm is the subsidy).
            book = max(float(x.subsidy_musd) - max(-nm, 0.0), 0.0) if net else float(x.subsidy_musd)
            sub_rows.append(dict(region=x.region, commodity=x.commodity, s11_subsidy_musd=float(x.subsidy_musd), neer_subsidy_musd=nm,
                                 to_book_musd=book, kind='held' if x.commodity in M.output_targets(V['energy_targets']) else 'prior',
                                 rho=0.0, basis='', status='not_fitted', booked_prior_musd=0.0, booked_fitted_musd=np.nan, money_held=False,
                                 capped_musd=0.0, capped_fit_musd=0.0))
            if book > 0:
                sub_book.setdefault(x.region, {})[x.commodity] = book
    # beta v4 anchor B: a 2022 price-shield payment to electricity suppliers is a consumption subsidy on electricity (booked
    # like the IEA subsidy, B15); without fuel_subsidies it stays in the anchor only (reported in S13-Relyanchor)
    shield_booked = {}
    if fuel_on:
        for reg_, amt_ in ely_shield.items():
            if amt_ <= 0 or reg_ not in R_.index:
                continue
            row_ = next((x for x in sub_rows if x['region'] == reg_ and x['commodity'] == 'ely'), None)
            if row_ is None:
                row_ = dict(region=reg_, commodity='ely', s11_subsidy_musd=0.0, neer_subsidy_musd=0.0, to_book_musd=0.0,
                            kind='held' if 'ely' in M.output_targets(V['energy_targets']) else 'prior', rho=0.0, basis='',
                            status='not_fitted', booked_prior_musd=0.0, booked_fitted_musd=np.nan, money_held=False,
                            capped_musd=0.0, capped_fit_musd=0.0)
                sub_rows.append(row_)
            row_['to_book_musd'] += amt_
            row_['shield_musd'] = row_.get('shield_musd', 0.0) + amt_     # S13-Hsubneer: not an IEA gap, nothing to net
            sub_book.setdefault(reg_, {})['ely'] = sub_book.get(reg_, {}).get('ely', 0.0) + amt_
            shield_booked[reg_] = amt_
    sub_ix = {(x['region'], x['commodity']): x for x in sub_rows}
    # sub_mask: the columns that carry a fuel subsidy (activities, households, government; energy activities out by choice).
    sub_mask = M.subsidy_columns(list(sectors) + list(FD), sectors, V['fuel_subsidy_users'] == M.FUEL_SUBSIDY_NON_ENERGY)
    # power_t[region]: the S11 fuel values the power column holds.
    if V['power_fuel_cells'] == M.POWER_FUEL_CELLS_ALL:
        pf11 = pd.read_csv(I(UP['S11'] + '/output/power_fuels_s11.csv', 'S11 power fuels by region: coal, crude, gas and pet values of the power column (QA review D-06)'))
        power_t = M.power_cell_targets_all(pf11, set(regs))
    else:
        power_t = M.power_cell_targets(pcs, set(regs), V['power_fuel_cells'] == M.POWER_FUEL_CELLS)
    # Report collectors filled region by region in the fit loop.
    power_rows, user_rows, free_users, partial_users, vat_rows = [], [], [], [], []
    power_scaled = []       # QA review F-08: (region, factor) where the power fuel cells are held below their S11 values
    power_dropped, va_trigger = [], []     # beta v4: regions whose power column is free; P5 ladder firings (region, factor, VA before, after)
    sub_tls_gap = 0.0

    # ------------------------------------------------------------- 1. held trade
    # trade: one row per (region, commodity) with X, XFOB, M, MCIF and VST; dropped: travel on energy goods beyond the
    # domestic room S11 leaves (ledgered).
    trade, travel_used, dropped = M.assemble_trade(gx, gm, ex, em, svc, trv, vst, M.b06_split(io, sectors), tout)
    for x in dropped.itertuples():
        S.adjust(x.exporter, f'travel {x.sector} to {x.importer}', float(x.v), 0.0, V['energy_travel'],
                 'GTAP 12 ch.10B p.3; ch.12 §12.4.1 (S11 output targets)', 'TRAVEL-ENERGY-DROPPED')
    S.log(f'travel on energy goods dropped beyond the S11 domestic room: {dropped["v"].sum():.3f} USD million in {len(dropped)} rows')
    T = trade.set_index(['region', 'sector'])
    # overgrown_column_structure (QA 11 Dec 2026): io_c = io_s12 by (region, row); gdppc = log GDP per head (S02);
    # og_need[(region, activity)] = what the column must produce (max of held exports and S11 output target), for the
    # columns with a prior that is tiny next to it (> OVERGROWN_RATIO x prior output and > OVERGROWN_MIN_MUSD). These
    # columns can't be peers of each other.
    og_on = V['overgrown_column_structure'] == C.OVERGROWN_COLUMN_PEERS
    og_need, og_rows = {}, []
    if og_on:
        io_c = io.set_index(['region', 'row'])[sectors]
        _m = macro.set_index('region')
        gdppc = np.log(_m['GDP_musd'] / _m['POP'])
        for (reg_, row_), v_ in io_c.xs('OUT', level='row', drop_level=False).iterrows():
            for c_ in sectors:
                x_ = float(T.loc[(reg_, c_), 'X']) if (reg_, c_) in T.index else 0.0
                need_ = max(x_, tout.get((reg_, c_), 0.0))
                if c_ not in C.PEER_EXCLUDED and v_[c_] > 0 and need_ > C.OVERGROWN_RATIO * v_[c_] and need_ > C.OVERGROWN_MIN_MUSD:
                    og_need[(reg_, c_)] = (float(v_[c_]), need_)
    n, det = K.export_tax_held(trade, ex, xt10, gx)
    S.check('S13-Hxtax', 'Fix list A2: the held trade carries the export tax: by region and commodity, XFOB - X is the S10 export-tax rate times the S11 VFOB on coa, oil, gas and pet, the S10 wedge on other goods, and 0 on services and travel', 'hard',
            n, 0, n == 0, 'GTAP 12 ch.17A item 2 and eq. 17.30; fix list A2', det or
            f'{bn((trade["XFOB"] - trade["X"]).sum()):.3f} bn of net export tax held, of which energy {bn((trade.loc[trade["sector"].isin(K.ENERGY_XT), "XFOB"] - trade.loc[trade["sector"].isin(K.ENERGY_XT), "X"]).sum()):.3f} bn')

    # ------------------------------------------------------------- 2. macro targets
    # mt: per region GDP, the C, G and I factor and the C, G, I targets (purchasers' prices).
    mt = M.macro_targets(macro, trade).set_index('region')
    # s13 choice product_tax_source (round-3 final QA2 item 1): representative-table regions' product-tax money from the
    # IMF GFS G114 (WoRLD) instead of the donor's io_s12 money; rates held where no 2022 G114 covers the region
    psrc, PSRC = {}, None
    if V['product_tax_source'] != 'io_s12_money_every_region':
        dw = pd.read_csv(I(UP['S05'] + '/output/donor_weights.csv', 'S05 donors and member weights (product_tax_source)'))
        wld = pd.read_csv(I(DATA + f'/imf_world/imf_world_2017_{BASE_YEAR}.csv', 'IMF WoRLD G114 taxes on goods and services, % of GDP (product_tax_source)'),
                          usecols=['COUNTRY', 'GFS_STO', 'SECTOR', 'TIME_PERIOD', 'OBS_VALUE'], low_memory=False)
        nst = pd.read_csv(I(C.year_table('no_general_sales_tax'), f'config: regions with no VAT, sales tax or excise in {BASE_YEAR} (product_tax_source)'))
        # stress test B17 (TX-08, GNQ): with g114_latest_year on, a member with no base-year G114 takes its latest of the 3 years before
        g114_sh = PS.g114_shares_latest(wld) if V['g114_latest_year'] == C.G114_LATEST_YEAR else PS.g114_shares(wld)
        PSRC = PS.donor_regions_g114(dw, g114_sh, mt['GDP_musd'].to_dict(), statutory_zero=dict(zip(nst['region'], nst['basis'])))
        psrc = {x['region']: x for x in PSRC.to_dict('records')}
        for x in PSRC[PSRC['mode'] == 'rates'].itertuples():
            S.flag('PTAX-RATES-HELD', x.region, f'representative-table region, {x.note} (members without G114: {x.members_missing or "-"}; donors {x.donors})',
                   rule=V['product_tax_source'], citation=CITE['product_tax_source'])
        S.log('product_tax_source: ' + '; '.join(f'{x.region} {x.mode}' + (f' {x.g114_pct_gdp:.2f}%' if x.mode == 'g114' else '') for x in PSRC.itertuples()))
    # QA review C-09 (s13 choice vat_final_demand): the GCC VAT states' VAT on households and government at the IMF GFS money
    vatd = {}
    if V['vat_final_demand'] != 'off':
        vreg = PS.read_vat_regions(I(C.year_table('vat_final_demand'), 'GCC VAT states and their VAT law (vat_final_demand)'))
        wld_v = pd.read_csv(I(DATA + f'/imf_world/imf_world_2017_{BASE_YEAR}.csv', 'IMF WoRLD G114 and G1142, % of GDP (vat_final_demand)'),
                            usecols=['COUNTRY', 'GFS_STO', 'SECTOR', 'TIME_PERIOD', 'OBS_VALUE'], low_memory=False)
        parts = PS.gfs_parts(wld_v)
        # beta v5 V (s13 choice vat_exemptions): the exempt rows of the listed regions' VAT laws (config/s13/vat_exempt_rows.csv)
        vex = (PS.read_vat_exempt(I(BUILD + '/config/s13/vat_exempt_rows.csv', 'VAT-exempt rows of the listed VAT regions (beta v5 V)'), vreg)
               if V['vat_exemptions'] == C.VAT_EXEMPTIONS else {})
        for r_ in vreg:
            if (r_, 'G114') not in parts:
                # 2024 port (7 Dec 2026): the latest WoRLD year at or before the base year, as a share of GDP (the year rule used for
                # the ILO and UNSD fills); ARE has no 2024 G114 in WoRLD 3.0.1 (2023 is its latest)
                for yy in range(PS.G114_YEAR - 1, 2016, -1):
                    pp = PS.gfs_parts(wld_v, year=yy)
                    if (r_, 'G114') in pp:
                        parts.update({k: v for k, v in pp.items() if k[0] == r_})
                        S.flag('VAT-G114-YEAR', r_, f'no {PS.G114_YEAR} G114 in WoRLD: {yy} share of GDP used (G114 {pp[(r_, "G114")]:.4f}%, '
                               f'G1142 {pp.get((r_, "G1142"), 0.0):.4f}%) on the {BASE_YEAR} GDP', rule=V['vat_final_demand'])
                        break
                else:
                    raise SystemExit(f'vat_final_demand: {r_} has no G114 value at or before {PS.G114_YEAR} in the WoRLD data')
            vatd[r_] = dict(g114_pct=parts[(r_, 'G114')], g1142_pct=parts.get((r_, 'G1142'), 0.0), gdp_musd=float(mt.loc[r_, 'GDP_musd']),
                            statutory_rate_pct=float(vreg[r_]['statutory_rate_pct']), excise_part=vreg[r_]['excise_part'], exempt_rows=vex.get(r_, []))
    # A non-positive factor means net exports exceed GDP: C, G and I cannot be scaled to meet GDP.
    n_neg, det = K.factor_positive(mt)
    S.check('S13-Hfactor', 'The C, G and I scale factor is positive in every region (GDP = S02 GDP with trade fixed can be met)', 'hard',
            n_neg, 0, n_neg == 0, 'decision 2; GTAP 12 ch.7 p.2; macro_gate', det)
    # beta v6 D2 (A2 guard): the own-table year update (S05 national_tables ifpri_sam_own) takes C, G, X and M from
    # config/s05/own_table_targets_2022.csv, written from a finished build's S13; a stale file stops the build here
    _g = pd.read_csv(vfile(BUILD + '/config/s05/donor_guards.csv'), dtype=str, keep_default_na=False).set_index('guard')
    if _g.at['national_tables', 'value'] == 'ifpri_sam_own':       # off: nothing read, the stage unchanged
        S.inp(vfile(BUILD + '/config/s05/donor_guards.csv'), 'S05 guards (national_tables members)')
        _tg = pd.read_csv(S.inp(vfile(BUILD + f'/config/s05/own_table_targets_{BASE_YEAR}.csv'), f'S05 own-table {BASE_YEAR} aggregates')).set_index('code')
        _tt = trade.groupby('region')[['XFOB', 'VST', 'MCIF']].sum()
        _bad = []
        for _c in _tg.index:
            if _c not in mt.index:
                continue
            _gd = float(mt.at[_c, 'GDP_musd'])
            # X and M as this stage's NX (XFOB + VST - MCIF); the targets' I remainder must then be S13's I
            # Shares of GDP now (C, G, X = XFOB + VST, M = MCIF, I) compared with the own-table targets, within OWN_TARGET_TOL.
            _now = dict(C=mt.at[_c, 'C'] / _gd, G=mt.at[_c, 'G'] / _gd, X=(_tt.at[_c, 'XFOB'] + _tt.at[_c, 'VST']) / _gd,
                        M=_tt.at[_c, 'MCIF'] / _gd, I=mt.at[_c, 'I'] / _gd)
            _ref = {k: float(_tg.at[_c, k]) for k in ('C', 'G', 'X', 'M')}
            _ref['I'] = 1.0 - _ref['C'] - _ref['G'] - _ref['X'] + _ref['M']
            _bad += [f'{_c} {k} {v:.4f} vs {_ref[k]:.4f}' for k, v in _now.items() if abs(v / _ref[k] - 1.0) > OWN_TARGET_TOL]
        S.check('S13-Hownref', 'Beta v6 D2: each own-table member\'s S13 C, G, X = XFOB + VST and M = MCIF (shares of GDP, '
                'the NX this stage closes GDP with) and I are within '
                f'{OWN_TARGET_TOL:.0%} of config/s05/own_table_targets_2022.csv (I: the remainder 1 - C - G - X + M its S05 '
                'year update takes), the 2022 aggregates its S05 year update took '
                '(rebuild the file with build/tools/own_table_targets.py when trade or S02 change)', 'hard', len(_bad), 0, not _bad,
                'national_tables ifpri_sam_own', '; '.join(_bad[:12]) or 'none')
    out_band = mt[(mt['factor'] - 1).abs() > BAND].sort_values('factor')
    gdp_share = out_band['GDP_musd'].sum() / mt['GDP_musd'].sum()
    S.check('S13-Rband', f'Regions whose C, G and I factor is outside 1 ± {BAND:.0%} (PLAN gate, report-only by decision; the large economies\' macro structure is checked hard against WDI at S14-Hmacro and S16-Hmacro, QA review E-04)', 'report',
            len(out_band), 0, True, 'macro_gate (decided 2026-10-23)',
            f'{gdp_share:.1%} of world GDP. ' + '; '.join(f'{r} {f:.3f}' for r, f in out_band['factor'].items()))

    # ------------------------------------------------------------- 3-5. fit every region
    # world_energy: the world purchase structure of each energy good (for the 1/32 smears); world_sh: the world factor
    # composition of each sector (for new activities).
    world_energy = M.world_energy_structure(io, sectors, crude_cols)
    world_sh = M.world_composition(fac12[['region', 'sector', 'factor', 'evfp']], sectors)
    # Collectors of the fitted tables and of every report, filled in the region loop below.
    tables, comps, fit_rows, smears, prior_zero, rates, supp_rows, status_rows = [], {}, [], [], {}, [], [], []
    presmear_zero, io12_gap = {}, []
    held_neg = set()
    own_netted = {}                  # beta v4 H2 report: region -> domestic ely own use netted out of the prior
    cap_rows, esplit_moved = [], 0.0
    own_cap_rows, pse_item_rows, own_hold_rows, own_drop_rows = [], [], [], []
    cells, placed_rows, pt_rows, ptax_rows = [], [], [], []
    pt_grp_rows = []     # deep QA bug 1: fitted group rates against the Eurostat source rates
    ptax_drop, ptax_src_rows = {}, []
    # s13 choice crop_output_targets (GTAP 12 ch.9A FAO crop target; GTAP10 compare N2, decided 6 Dec 2026: Cambodia only)
    crop_t, crop_rows = {}, []
    # Crop output target (GTAP 12 ch.9A, listed regions only): max(FAO target, prior crop output), capped where a
    # listed cap keeps fitted agricultural VA within UN AMA ISIC A value added.
    if V['crop_output_targets'] == C.CROP_APT:
        listed = pd.read_csv(I(C.CROP_APT_PATH, 'S13 crop-target regions (crop_output_targets)'), dtype=str, keep_default_na=False)
        if tuple(listed.columns) != C.CROP_APT_COLUMNS or (listed[['decided_by', 'decided_at']] == '').any().any():
            raise SystemExit(f'{C.CROP_APT_PATH}: columns must be {C.CROP_APT_COLUMNS}, each row decided')
        apt = pd.read_csv(I(STAGES + '/S06_apt/output/apt_targets.csv', 'S06 GTAP ch.9A FAO crop targets')).set_index('region')
        ama_f = DATA + ('/unsd_ama/gva_gdp_current_usd.csv' if BASE_YEAR == 2022 else f'/unsd_ama/gva_gdp_current_usd_{BASE_YEAR}.csv')
        ama = pd.read_csv(I(ama_f, 'UN AMA value added by ISIC group (crop-target guard-rail)'))
        ama = ama[ama['year'] == BASE_YEAR].set_index('iso3')
        # optional caps where the fitted ISIC A VA passes AMA (S13-Hcroptgt: 'a failure means the target needs a cap')
        _cp = vfile(os.path.join(C.CONFIG_DIR, f'crop_output_caps_{BASE_YEAR}.csv'))
        crop_caps = {}
        if os.path.exists(_cp):
            _cc = pd.read_csv(I(_cp, 'S13 crop-target caps (ISIC A VA guard-rail)'))
            crop_caps = dict(zip(_cc['region'], _cc['cap_musd'].astype(float)))
        for reg_ in listed['region']:
            rr = io[io['region'] == reg_].set_index('row')
            vrows = [x for x in rr.index if str(x).startswith('EVFP_')]
            out_ = {c: float(rr.at['OUT', c]) for c in ('crp', 'for', 'fsh')}
            va_ = {c: float(rr.loc[vrows, c].sum()) for c in ('crp', 'for', 'fsh')}
            fao = float(apt.at[reg_, 'target_adj']) if reg_ in apt.index and pd.notna(apt.at[reg_, 'target_adj']) else np.nan
            ag = float(ama.at[reg_, 'gva_10_ag']) / 1e6 if reg_ in ama.index else np.nan
            sh = va_['crp'] / out_['crp'] if out_['crp'] > 0 else np.nan
            # the guard-rail acts on the fitted value added (S13-Hcroptgt): the fit lowers crp's VA share, so a cap at the
            # prior share (va_cap_out_musd, reported) binds too early (KHM 2022: 8.9 bn against FAO 14.1 bn, fitted ISIC A VA 6.3 bn)
            # cap: crop output at which crop VA, at its prior VA share, plus forestry and fishing VA equals AMA ISIC A VA (reported only).
            cap = (ag - va_['for'] - va_['fsh']) / sh if np.isfinite(ag) and sh > 0 else np.inf
            t_ = max(fao, out_['crp']) if np.isfinite(fao) else np.nan
            if reg_ in crop_caps and np.isfinite(t_) and crop_caps[reg_] < t_:      # S13-Hcroptgt guard-rail cap (secant from a fit)
                S.adjust(reg_, 'crp output target (USD million)', t_, crop_caps[reg_], 'crop_output_targets',
                         'S13-Hcroptgt guard-rail (fitted ISIC A VA within UN AMA), secant from a fit', 'CROP-CAP-ISIC-A')
                t_ = crop_caps[reg_]
            if np.isfinite(t_):
                crop_t[reg_] = t_
            crop_rows.append(dict(region=reg_, prior_crp_out_musd=out_['crp'], prior_crp_va_share=sh, prior_for_va_musd=va_['for'],
                                  prior_fsh_va_musd=va_['fsh'], fao_target_musd=fao, ama_isic_a_va_musd=ag, va_cap_out_musd=cap,
                                  target_musd=t_, binding=('none' if not np.isfinite(t_) else 'floor_prior' if fao < out_['crp'] else 'fao')))
            S.log(f'{reg_}: crop output target {t_:,.1f} (FAO {fao:,.1f}, prior {out_["crp"]:,.1f}; ISIC A VA guard {ag:,.1f}) USD million')
    # s13 choice mine_output_targets (12 Dec 2026): {region: [(activity, buyer, target USD million)]} from the listed rows
    mine_t = {}
    if V['mine_output_targets'] == C.MINE_T:
        _mp = vfile(os.path.join(C.CONFIG_DIR, f'mine_output_targets_{BASE_YEAR}.csv'))
        _mt = pd.read_csv(I(_mp, 'S13 mine output targets (USGS mine output x Pink Sheet price)'), dtype=str, keep_default_na=False)
        if tuple(_mt.columns) != C.MINE_T_COLUMNS or (_mt[['source', 'decided_by', 'decided_at', 'basis']] == '').any().any():
            raise SystemExit(f'{_mp}: columns must be {C.MINE_T_COLUMNS}, each row sourced and decided')
        for r_ in _mt.itertuples():
            if r_.activity not in sectors or r_.buyer not in sectors or not float(r_.target_musd) > 0:
                raise SystemExit(f'{_mp}: bad row {r_}')
            mine_t.setdefault(r_.region, []).append((r_.activity, r_.buyer, float(r_.target_musd)))
            S.adjust(r_.region, f'{r_.activity} output target (USD million; buyer {r_.buyer} takes the rest of the row)', 0.0, float(r_.target_musd),
                     'mine_output_targets', 'GTAP 12 ch.9A (outside output targets held in FIT); USGS MYB + World Bank Pink Sheet', 'MINE-OUTPUT-TARGET')
    # choice0: the s13 choices that build_problem reads, in one dict (copied per region so a fallback can change one).
    choice0 = {'farm_support': V['farm_support'], 'prior_without_va': V['prior_without_va'], 'tax_rates': V['tax_rates'], 'excise_at_source': V['excise_at_source'], 'excise_cap_g114': V['excise_cap_g114'],
              'product_tax_totals': V['product_tax_totals'], 'electricity_subsidy_money': V['electricity_subsidy_money'],
              'own_use_share': V['own_use_share'], 'pse_iea_overlap': V['pse_iea_overlap'],
              'fuel_subsidy_users': V['fuel_subsidy_users'], 'own_use_cap_valuation': V['own_use_cap_valuation'],
              'ely_hold_net_own_use': V['ely_hold_net_own_use'],
              'ely_subsidy_rate_cap_regions': frozenset(ely_sub_cap),
              'energy_user_cells': V['energy_user_cells'], 'fuel_subsidy_rate_cap': V['fuel_subsidy_rate_cap'],
              'crop_targets': crop_t, 'mine_targets': mine_t,
              'energy_targets': V['energy_targets'], 'energy_user_pool_split': V['energy_user_pool_split'],
              'no_refinery_crude_use': V['no_refinery_crude_use'], 'partial_users_extraction': V['partial_users_extraction'],
              'investment_con_share': V['investment_con_share'], 'gold_valuables': V['gold_valuables'],
              'import_excess_split': V['import_excess_split'], 'excise_vat_share': V['excise_vat_share'], 'firm_rate_cap': V['firm_rate_cap'], 'own_labour_refit': V['own_labour_refit'],
              'g114_money_held': V['g114_money_held']}
    # decided 9 Dec 2026 (option A): net gold imports (HS 7108) to investment (method.hold_gold_valuables)
    gold_amt, gold_rep = {}, {}
    # stress test A15 (FA-05): regions whose S12 labour split was scaled to their own UN SNA D1 total (donor_own_total)
    own_lab, own_lab_rows = {}, []
    _olp = UP['S12'] + '/output/donor_own_total_s12.csv'
    if V['own_labour_refit'] == M.OWN_LABOUR_REFIT and os.path.exists(_olp):
        _ol = pd.read_csv(I(_olp, 'S12 own UN SNA D1 totals of the donor-built regions (v6.1 donor_own_total)'))
        # 10 Dec 2026 fix: the target is each region's S12 labour share as S12 finished it (the own D1 total, then the
        # self-employed uplift and the ILO cap, ISSUES §49-50 and the Gollin rule), not the D1-only share: the 9 Dec
        # version took own_d1_share and so took the self-employed labour income out of 42 regions (THA 0.53 -> 0.35)
        _f12 = fac12[(fac12['region'].isin(set(_ol['region']))) & (fac12['sector'] != 'hhe')]
        _lab12 = _f12[~_f12['factor'].isin(['land', 'capital', 'natres'])].groupby('region')['evfp'].sum()
        own_lab = (_lab12 / _f12.groupby('region')['evfp'].sum()).dropna().to_dict()
    if V['gold_valuables'] == M.GOLD_VALUABLES:
        _gt = pd.read_csv(I(C.year_table('gold_valuables'), f'net gold (HS 7108) imports {BASE_YEAR} by region (tools/gold_valuables.py)'))
        gold_amt = dict(zip(_gt['region'], _gt['net_gold_imports_musd'].astype(float)))
    con_dropped = []                 # beta v5 C: regions whose fit with construction's investment share held did not converge
    fuel_cap_rows = []               # beta v5 F: the fuel-share caps set, by region and pass
    own_basic = V['own_use_cap_valuation'] == M.OWN_USE_BASIC
    extreme_rows = []
    own_rows, held_own = [], M.own_use_held(sectors, V['own_use_share'])
    # Region loop. Each region: build the problem, fit it, and if the fit fails try the fallbacks in a fixed order;
    # every fallback that is used is flagged. A region that still fails stops the stamp (S13-Hfit).
    for reg in (an_regions or regs):
        choice = dict(choice0)       # per region: the beta v5 C fallback below turns investment_con_share off for one region
        choice['gold_musd'] = gold_amt.get(reg, 0.0)
        fcap = {}                    # beta v5 F: this region's fuel-share caps {(good, column): basic USD million}
        ugoods = None                # the held user rows of the current fit (None: every one; the partial fallback drops pet)
        r = io[io['region'] == reg].set_index('row')
        if (V['ptax_pattern_from_donor'] == C.PTAX_PATTERN_FROM_DONOR and reg in psrc and psrc[reg].get('mode') == 'g114'
                and len(str(psrc[reg].get('donors') or '').split()) == 1):
            # rebuild 11 Dec 2026: an own table with no product tax (XNF = Sudan SAM) takes its S05 donor's column rates
            dn = str(psrc[reg]['donors']).split()[0]
            pcols = [c for c in list(sectors) + list(FD) + ['dpabr'] if c in r.columns]
            dp = PS.donor_pattern(r, io[io['region'] == dn].set_index('row'), pcols) if dn in set(io['region']) else None
            if dp is not None:
                r = r.copy()
                r.loc['TLS', pcols] = dp[0].to_numpy()
                S.adjust(reg, 'product tax on io_s12 flows (no product-tax account in the own table)', 0.0, dp[1], 'ptax_pattern_from_donor',
                         f'GTAP 12 ch.9D (structure from the representative table {dn}) and ch.8 Appendix A (rates on flows, scaled to G114 next)', 'PTAX-DONOR-PATTERN')
        # tr_r[('X' | 'M' | 'VST', commodity)] = the region's held trade.
        tr_r = {}
        if reg in T.index.get_level_values(0):
            for c, row in T.loc[reg].iterrows():
                tr_r[('X', c)], tr_r[('M', c)], tr_r[('VST', c)] = row['X'], row['M'], row['VST']
        # overgrown_column_structure: income-peer cost shares for this region's overgrown columns and for its columns with
        # no prior that must produce; build_problem fits these as representative columns from the peer shares.
        if og_on:
            pc_, og_ = {}, set()
            # the region's own import share of each good, over every buyer in its io_s12 rows
            _rr = r[[c for c in r.columns if c not in ('region', 'OUT', 'X', 'stock_gap', 'grev_gap')]]
            ish_ = {}
            for g_ in sectors:
                d_ = float(_rr.loc[f'dom_{g_}'].clip(lower=0).sum()) if f'dom_{g_}' in _rr.index else 0.0
                m_ = float(_rr.loc[f'imp_{g_}'].clip(lower=0).sum()) if f'imp_{g_}' in _rr.index else 0.0
                ish_[g_] = m_ / (d_ + m_) if d_ + m_ > 0 else 0.0
            for c_ in sectors:
                out0_ = float(r.loc['OUT', c_])
                need_ = max(tr_r.get(('X', c_), 0.0), tout.get((reg, c_), 0.0))
                if c_ in C.PEER_EXCLUDED:
                    continue                 # energy columns keep their own rules (see C.PEER_EXCLUDED)
                if (reg, c_) in og_need or (out0_ <= 0 and need_ > 0):
                    sh_, peers_ = income_peer_columns(io_c, gdppc, reg, c_, og_need, ish_)
                    if sh_ is None:
                        continue             # too few peers: S03 world representative table, as before
                    pc_[c_] = sh_
                    if (reg, c_) in og_need:
                        og_.add(c_)
                    og_rows.append(dict(region=reg, activity=c_, prior_out_musd=out0_, need_musd=need_,
                                        kind='overgrown' if (reg, c_) in og_need else 'no_prior', peers=' '.join(peers_)))
                    S.adjust(reg, f'{c_} cost structure ({"overgrown prior column" if c_ in og_ else "no prior column"}; '
                             f'prior output {out0_:.2f}, need {need_:.1f} USD million)', 0.0, 1.0, 'overgrown_column_structure',
                             'GTAP 12 ch.9D (representative structure), narrowed to income peers: ' + ' '.join(peers_),
                             'PEER-COLUMN')
            choice['peer_columns'], choice['overgrown_columns'] = pc_, og_
        energy = M.energy_rates_of(tls_energy, reg, list(sectors) + list(FD)) if tls_energy is not None else None
        pw_r = power_t.get(reg)
        hu = V['energy_user_cells'] == M.ENERGY_USER_CELLS
        hx = False          # QA review F-06: the extraction fallback, carried into the own-use refits below
        P, info = M.build_problem(reg, r, sectors, tr_r, mt.loc[reg], tout, repd, rep_b06, supd.get(reg, {}), world_energy, choice,
                                  energy=energy, energy_caps=capd.get(reg), subsidies=sub_book.get(reg), own_caps=own_capd.get(reg),
                                  product_layers=pt_layers.get(reg), power_cells=pw_r, crude_cols=crude_cols, ptax_source=psrc.get(reg), hold_users=hu, user_caps=pipe_caps.get(reg), vat=vatd.get(reg), user_share_caps=fcap)
        R, held_r = None, set(held_own)
        if mt.loc[reg, 'factor'] > 0:
            # First fit with every hold on.
            R = M.fit_region(P, info, sectors)
            # beta v4 P1 lower bound, second pass: a free ely row that lands below its floor (or a free fit that fails) is
            # refitted with the row held at the floor; the fallbacks below then keep that hold
            if reg in ely_free and (not R['ok'] or R['out'][sectors.index('ely')] < ely_free[reg] * (1 - 1e-9)):
                ely_second.append((reg, float(R['out'][sectors.index('ely')]) if R['ok'] else np.nan, ely_free[reg]))
                tout[(reg, 'ely')] = ely_free[reg]
                P, info = M.build_problem(reg, r, sectors, tr_r, mt.loc[reg], tout, repd, rep_b06, supd.get(reg, {}), world_energy, choice,
                                          energy=energy, energy_caps=capd.get(reg), subsidies=sub_book.get(reg), own_caps=own_capd.get(reg),
                                          product_layers=pt_layers.get(reg), power_cells=pw_r, crude_cols=crude_cols, ptax_source=psrc.get(reg), hold_users=hu, user_caps=pipe_caps.get(reg), vat=vatd.get(reg), user_share_caps=fcap)
                R = M.fit_region(P, info, sectors)
            # Fallback C: construction's share of investment not held.
            if not R['ok'] and choice['investment_con_share'] == M.INVESTMENT_CON_SHARE:
                # beta v5 C: a region whose fit cannot carry construction's source-table share of investment fits it free, flagged
                choice['investment_con_share'] = 'off'
                Pn, infon = M.build_problem(reg, r, sectors, tr_r, mt.loc[reg], tout, repd, rep_b06, supd.get(reg, {}), world_energy, choice,
                                            energy=energy, energy_caps=capd.get(reg), subsidies=sub_book.get(reg), own_caps=own_capd.get(reg),
                                            product_layers=pt_layers.get(reg), power_cells=pw_r, crude_cols=crude_cols, ptax_source=psrc.get(reg), hold_users=hu, user_caps=pipe_caps.get(reg), vat=vatd.get(reg), user_share_caps=fcap)
                Rn = M.fit_region(Pn, infon, sectors)
                if Rn['ok']:
                    S.log(f'{reg}: construction share of investment not held (the fit with it did not converge); fitted free')
                    S.flag('INV-CON-SHARE-FREE', reg, 'the fit with construction held at its io_s12 share of investment did not converge; the investment column fitted free',
                           rule=V['investment_con_share'])
                    P, info, R = Pn, infon, Rn
                    con_dropped.append(reg)
                else:
                    choice['investment_con_share'] = choice0['investment_con_share']     # not the cause: the other fallbacks keep it
            # _bp(power cells, hold users, held goods): rebuild the problem with the given holds (all other arguments fixed).
            def _bp(pw, users, goods=None):
                return M.build_problem(reg, r, sectors, tr_r, mt.loc[reg], tout, repd, rep_b06, supd.get(reg, {}), world_energy, choice,
                                       energy=energy, energy_caps=capd.get(reg), subsidies=sub_book.get(reg), own_caps=own_capd.get(reg),
                                       product_layers=pt_layers.get(reg), power_cells=pw, crude_cols=crude_cols, ptax_source=psrc.get(reg),
                                       hold_users=users, user_caps=pipe_caps.get(reg), user_goods=goods, vat=vatd.get(reg), user_share_caps=fcap)
            # Fallback order (final round 2026-10-25, D-06 in every region): the S11 power fuel values come from the energy
            # balance (GTAP 12 ch.12 §12.4) and rank ahead of the other agents' prior user shares, so a region that cannot
            # carry both first frees the petroleum users, then every energy user, and only then scales or drops the power
            # cells. (The earlier order tried four power scales and four rounds of freed activities first: about 7 failed
            # fits per region, hours once every power column holds its fuels.)
            # Fallback 1: free the users of petroleum products only.
            if not R['ok'] and hu:
                # diagnostic (11 Dec 2026): which constraint the failed fit could not meet, for tracing a fallback
                S.log(f"{reg}: fit with every hold did not converge (largest residual {R.get('resid', float('nan')):.3g} at {R.get('worst')})")
                # the goods: every energy row's users held except the rows in M.USER_DROP_GOODS (petroleum products: DNK,
                # MLT, XWE, YEM, BIH fit with the coa, oil and gas users held), flag ENERGY-USERS-GOODS
                for drop in M.USER_DROP_GOODS:
                    keep = tuple(g for g in M.ENERGY_USER_GOODS if g not in drop)
                    Pp, infop = _bp(pw_r, hu, keep)
                    Rp = M.fit_region(Pp, infop, sectors)
                    if Rp['ok']:
                        S.log(f'{reg}: energy users of {" ".join(drop)} not held (the fit with them did not converge); {" ".join(keep)} held')
                        S.flag('ENERGY-USERS-GOODS', reg, f'users of {" ".join(drop)} fitted free; the users of {" ".join(keep)} held at their prior shares',
                               rule=V['energy_user_cells'])
                        P, info, R, ugoods = Pp, infop, Rp, keep
                        partial_users.append((reg, 'all users of ' + ' '.join(drop)))
                        break
            # Fallback 2: free every energy user cell (power fuel cells still held).
            if not R['ok'] and hu:
                # fix round S16 (QA review C-01): a region whose fit cannot carry the held energy user cells fits them free,
                # flagged, with the power fuel cells still held
                Pn, infon = _bp(pw_r, False)
                Rn = M.fit_region(Pn, infon, sectors)
                if Rn['ok']:
                    S.log(f'{reg}: energy user cells not held (the fit with them did not converge); the free fit stays')
                    S.flag('ENERGY-USERS-FREE', reg, 'the fit with the energy rows held at their prior user shares did not converge; energy rows fitted free',
                           rule=V['energy_user_cells'])
                    P, info, R, hu = Pn, infon, Rn, False
                    free_users.append(reg)
            # Fallback 3: hold the power fuel cells at a lower level (S11 fuel mix kept), users free.
            if not R['ok'] and pw_r and V['power_cells_scaled'] == M.POWER_CELLS_SCALED:
                # QA review F-08 (IRQ): a power column that cannot carry the S11 fuel values keeps their S11 mix (crude, gas and
                # pet split) at the highest level the fit carries, before the free power column (energy users free)
                for lam in M.POWER_CELL_SCALES:
                    pw_s = dict(pw_r, scale=lam)
                    Pn, infon = _bp(pw_s, False)
                    Rn = M.fit_region(Pn, infon, sectors)
                    if Rn['ok']:
                        S.log(f'{reg}: power fuel cells held at {lam:g} of the S11 values (S11 mix kept)')
                        S.flag('POWER-CELLS-SCALED', reg, f'the S11 crude, gas and pet power cells held at {lam:g} of their values, the S11 mix kept '
                               '(the fit cannot carry the full values)', rule=V['power_cells_scaled'])
                        if hu:
                            S.flag('ENERGY-USERS-FREE', reg, 'the fit with the energy rows held at their prior user shares did not converge; energy rows fitted free',
                                   rule=V['energy_user_cells'])
                            free_users.append(reg)
                        P, info, R, pw_r, hu = Pn, infon, Rn, pw_s, False
                        power_scaled.append((reg, lam))
                        break
            # Fallback 4: free power column.
            if not R['ok'] and pw_r:
                # round 3 (final QA 2 item 3): a region whose fit cannot carry the held power fuel cells keeps the free power
                # column, flagged (S13-Hpowercell then checks only the regions that hold them)
                Pn, infon = _bp(None, False)
                Rn = M.fit_region(Pn, infon, sectors)
                if Rn['ok']:
                    S.log(f'{reg}: power fuel cells not held (the fit with them did not converge); the free power column stays'
                          + (' (energy user cells not held either)' if hu else ''))
                    S.flag('POWER-CELLS-DROPPED', reg, 'the fit with the S11 crude, gas and pet power cells held did not converge; power column fitted free',
                           rule=V['power_fuel_cells'])
                    if hu:
                        S.flag('ENERGY-USERS-FREE', reg, 'the fit with the energy rows held at their prior user shares did not converge; energy rows fitted free',
                               rule=V['energy_user_cells'])
                        free_users.append(reg)
                    P, info, R, pw_r, hu = Pn, infon, Rn, None, False
                    power_dropped.append(reg)
            # After a fallback that freed the users: try holding the extraction columns' shares of the energy rows.
            if (R['ok'] and not hu and V['energy_user_cells'] == M.ENERGY_USER_CELLS and V['energy_users_fallback'] == M.ENERGY_USERS_FALLBACK):
                # QA review F-06 (YEM oil buying refined products at 74% of its output) and C-01: where the held user cells cannot
                # be carried, the extraction columns' cells of the held energy rows keep their prior share of the row (eq. 17.8-17.9
                # for those agents only), every other buyer free
                Pn, infon = M.build_problem(reg, r, sectors, tr_r, mt.loc[reg], tout, repd, rep_b06, supd.get(reg, {}), world_energy, choice,
                                            energy=energy, energy_caps=capd.get(reg), subsidies=sub_book.get(reg), own_caps=own_capd.get(reg),
                                            product_layers=pt_layers.get(reg), power_cells=pw_r, crude_cols=crude_cols, ptax_source=psrc.get(reg), hold_users=False,
                                            user_caps=pipe_caps.get(reg), vat=vatd.get(reg), user_share_caps=fcap, hold_extraction=True)
                Rn = M.fit_region(Pn, infon, sectors)
                if Rn['ok']:
                    S.log(f'{reg}: the extraction columns hold their prior shares of the energy rows (the other energy user cells free)')
                    S.flag('ENERGY-EXTRACTION-SHARES', reg, 'energy user cells not held; the coal, oil and gas columns keep their prior share of each held energy row',
                           rule=V['energy_users_fallback'])
                    P, info, R, hx = Pn, infon, Rn, True
                else:
                    S.log(f'{reg}: the fit with the extraction columns\' energy cells held did not converge; the free fit stays')
            # Optional: if power value added is below VA_FORCE (3%) of output, try lower power-cell levels.
            if R['ok'] and pw_r and V['power_va_trigger'] == C.POWER_VA_TRIGGER and 'ely' in sectors:
                # beta v4 P5 (our choice, not in the GTAP text; the only GTAP floor is the 90 percent rule, §12.4.3 p.28): a converged
                # fit that leaves power VA below 3% of output tries the F-08 levels below the one it holds, users held first, then free
                je = sectors.index('ely')
                sh0 = float(R['va'][je] / R['out'][je]) if R['out'][je] > 0 else np.nan
                if np.isfinite(sh0) and sh0 < K.VA_FORCE:
                    got = None
                    for lam in [x for x in M.POWER_CELL_SCALES if x < float(pw_r.get('scale', 1.0))]:
                        for users in ((hu, False) if hu else (False,)):
                            pw_s = dict(pw_r, scale=lam)
                            Pn, infon = _bp(pw_s, users)
                            Rn = M.fit_region(Pn, infon, sectors)
                            if Rn['ok'] and Rn['out'][je] > 0 and Rn['va'][je] / Rn['out'][je] >= K.VA_FORCE:
                                got = (lam, users, Pn, infon, Rn, pw_s)
                                break
                        if got:
                            break
                    if got:
                        lam, users, P, info, R, pw_r = got
                        if hu and not users:
                            free_users.append(reg)
                        hu = users
                        power_scaled.append((reg, lam))
                        va_trigger.append((reg, lam, sh0, float(R['va'][je] / R['out'][je])))
                        S.flag('POWER-VA-TRIGGER', reg, f'converged power VA {sh0:.2%} of output, below {K.VA_FORCE:.0%}: the S11 fuel cells held at {lam:g} '
                               f'of their values (S11 mix kept), VA {va_trigger[-1][3]:.2%}' + ('' if users else '; energy user cells free'),
                               rule=V['power_va_trigger'])
                    else:
                        va_trigger.append((reg, np.nan, sh0, sh0))
                        S.flag('POWER-VA-TRIGGER-NO-FIT', reg, f'converged power VA {sh0:.2%} of output; no F-08 level reaches {K.VA_FORCE:.0%}: the fit stays',
                               rule=V['power_va_trigger'])
            # Optional: fuel-share caps on non-energy activities, refitting up to FUEL_CAP_PASSES times.
            if R['ok'] and hu and V['fuel_share_cap'] == M.FUEL_SHARE_CAP:
                # beta v5 F (our rule, not in the GTAP text): a non-energy activity's held fuel cell at most max(2 x its prior
                # share, prior share + 5 points) of its fitted output; refit with the caps until none binds (or the refit fails)
                for pass_ in range(M.FUEL_CAP_PASSES):
                    caps_n, fr = M.fuel_share_caps(R, info, sectors, fcap)
                    if not fr:
                        break
                    keep_caps = fcap
                    fcap = caps_n
                    Pn, infon = _bp(pw_r, hu, ugoods)
                    Rn = M.fit_region(Pn, infon, sectors)
                    if not Rn['ok']:
                        fcap = keep_caps
                        S.flag('FUEL-SHARE-CAP-NO-FIT', reg, f'pass {pass_ + 1}: the refit with {len(fr)} more fuel-share caps did not converge; '
                               f'{len(fcap)} caps of the earlier passes kept', rule=V['fuel_share_cap'])
                        break
                    P, info, R = Pn, infon, Rn
                    fuel_cap_rows.extend(dict(region=reg, pass_=pass_ + 1, **x) for x in fr)
                for x in info.get('energy_users', []):
                    if x.get('share_capped_musd', 0.0) > M.FUEL_CAP_REMAINDER_FLAG * x['row_musd'] > 0:
                        S.flag('FUEL-SHARE-CAP-REMAINDER', f'{reg} {x["good"]} {x["kind"]}', f'the capped excess {x["share_capped_musd"]:.1f} m is above '
                               f'{M.FUEL_CAP_REMAINDER_FLAG:.0%} of the held row ({x["row_musd"]:.1f} m): the S11 row value or the prior structure may be wrong',
                               rule=V['fuel_share_cap'])
            # neg(R, info): the factor cells with negative operating surplus in a fit, used to accept or reject refits.
            ev12 = r.loc[[f'EVFP_{f}' for f in FACTORS], sectors].to_numpy(float)
            hm = V['factor_tax_totals'] == 's12_money_held_by_region_and_factor'
            neg = (lambda R_, i_: M.negative_surplus(reg, R_, i_, sectors, tr_r, ev12, world_sh, fac12, hm))
            # Own-use caps: second pass and the check that the caps add no negative operating surplus.
            if R['ok'] and own_capd.get(reg):
                # fix round wG, second pass: a free fit that takes a capped energy diagonal above its UNSD share refits with
                # that diagonal's share of the column held at its (capped) prior share; the refit is kept only if it converges
                # and adds no negative operating surplus (17B p.3 signs)
                over = EN.own_use_overshoot(P, R, sectors, {c: v for c, v in own_capd[reg].items() if info['status'].get(c) == 'prior'},
                                            tau_cell=info['tau_cell'] if own_basic else None)
                if pw_r:
                    # the held power fuel cells fix part of the ely column: its own-use share is not also held
                    over = {c: v for c, v in over.items() if c != 'ely'}
                if over:
                    P2, info2 = M.build_problem(reg, r, sectors, tr_r, mt.loc[reg], tout, repd, rep_b06, supd.get(reg, {}), world_energy, choice,
                                                energy=energy, energy_caps=capd.get(reg), subsidies=sub_book.get(reg), own_caps=own_capd.get(reg),
                                                hold_own=tuple(over), product_layers=pt_layers.get(reg), power_cells=pw_r,
                                                crude_cols=crude_cols, ptax_source=psrc.get(reg), hold_users=hu, user_caps=pipe_caps.get(reg), vat=vatd.get(reg), user_share_caps=fcap, hold_extraction=hx)
                    R2 = M.fit_region(P2, info2, sectors)
                    why = '' if R2['ok'] else 'did not converge'
                    if R2['ok']:
                        added = set(neg(R2, info2)) - set(neg(R, info))
                        if added:
                            why = 'negative EVOS ' + ', '.join(sorted(added))
                    own_hold_rows.extend(dict(region=reg, good=c, fitted_free=f, cap=cp, refit_ok=not why, refit_note=why) for c, (f, cp) in over.items())
                    if not why:
                        P, info, R = P2, info2, R2
                        held_r |= set(over)
                    else:
                        S.log(f'{reg}: own-use refit with {sorted(over)} held not kept ({why}); the free fit stays')
                # a capped fit that leaves negative operating surplus where the uncapped prior does not: the caps are dropped
                n1 = neg(R, info) if R['ok'] else []
                if n1:
                    P0, info0 = M.build_problem(reg, r, sectors, tr_r, mt.loc[reg], tout, repd, rep_b06, supd.get(reg, {}), world_energy, choice,
                                                energy=energy, energy_caps=capd.get(reg), subsidies=sub_book.get(reg),
                                                product_layers=pt_layers.get(reg), power_cells=pw_r, crude_cols=crude_cols, ptax_source=psrc.get(reg), hold_users=hu, user_caps=pipe_caps.get(reg), vat=vatd.get(reg), user_share_caps=fcap, hold_extraction=hx)
                    R0 = M.fit_region(P0, info0, sectors)
                    n0 = neg(R0, info0) if R0['ok'] else None
                    keep = n0 is not None and len(n0) < len(n1)
                    own_drop_rows.append(dict(region=reg, negative_capped='; '.join(n1), negative_uncapped='' if n0 is None else '; '.join(n0),
                                              caps_dropped=keep, goods='; '.join(f'{x["item"]} {x["share_cap"]:.4f}' for x in info['own_caps'])))
                    if keep:
                        S.log(f'{reg}: own-use caps dropped (negative EVOS {n1} with the caps, {n0} without)')
                        P, info, R, held_r = P0, info0, R0, set(held_own)
                        for x in own_hold_rows:
                            if x['region'] == reg:
                                x.update(refit_ok=False, refit_note='caps dropped (negative EVOS)')
        # Collect the region's report rows from info (taxes, subsidies, caps, power cells, smears, status, ledger notes).
        if info['placed'].get('pattern') is not None:
            pt_rows.append(dict(region=reg, **info['placed']['pattern']))
        for c, f in info['fuel'].items():
            if f.get('capped_musd'):
                sub_ix[(reg, c)].update(to_book_musd=sub_ix[(reg, c)]['to_book_musd'] - f['capped_musd'], capped_musd=f['capped_musd'],
                                        capped_fit_musd=f.get('capped_fit_musd', 0.0))
            sub_ix[(reg, c)].update(rho=f['rho'], basis=f['basis'], status=f['status'], booked_prior_musd=f['booked_prior'],
                                    money_held=bool(f.get('money_held')), mask=f.get('mask', sub_mask))
        power_rows += [dict(region=reg, **x) for x in info.get('power_cells', [])]
        if info.get('vat'):
            vat_rows.append(dict(region=reg, **info['vat']))
        user_rows += [dict(region=reg, **x) for x in info.get('energy_users', [])]
        cap_rows += [dict(region=reg, **x) for x in info['energy_caps']]
        own_cap_rows += [dict(region=reg, **x) for x in info['own_caps']]
        pse_item_rows += [dict(region=reg, input_row=c, listed_musd=float(pse_items.get(reg, {}).get(c, 0.0)), **f) for c, f in info['pse_items'].items()]
        pse_item_rows += [dict(region=reg, input_row=c, listed_musd=float(v), value_musd=0.0, rate=np.nan, basic_before=np.nan, basic_after=np.nan,
                               part='listed')
                          for c, v in pse_items.get(reg, {}).items() if c not in info['pse_items']]
        for col, k in info['placed']['capped']:
            placed_rows.append(dict(region=reg, column=col, how='energy part capped at the column TLS', factor=k, tls_musd=np.nan, total_musd=np.nan))
        for col, g_net, g in info['placed']['floored']:
            placed_rows.append(dict(region=reg, column=col, how=f'general rate {g_net:.6f} below min(IO rate, 0): set to {g:.6f}', factor=np.nan,
                                    tls_musd=np.nan, total_musd=np.nan))
        for col, t0, t1 in info['placed']['moved']:
            placed_rows.append(dict(region=reg, column=col, how='column product-tax total moved at the prior (energy rates held)', factor=np.nan,
                                    tls_musd=t0, total_musd=t1))
        # cells: every cell whose rate is not zero: (region, column, commodity, TLS rate, PSE input rate).
        for j, col in enumerate(list(sectors) + list(FD)):
            for i, c in enumerate(sectors):
                t, tt = info['tau_cell'][i, j], info['tau_tls_cell'][i, j]
                if t != 1.0 or tt != 1.0:
                    cells.append((reg, col, c, tt - 1.0, t - tt))
        for item, col, before, after, rule, flag in info['notes']:
            S.adjust(reg, f'{item} {col}', before, after, rule, CITE.get(rule, 'GTAP 12 ch.17A'), flag)
            if flag == 'NEG-VA-HELD':
                held_neg.add((reg, col))
            if flag == 'OWN-USE-CAP-NETTED' and item == 'dom_ely':
                own_netted[reg] = before - after         # beta v4 H2 report (S13-Relyhold), agents' prices
        for item, how, v in info['smears']:
            smears.append(dict(region=reg, item=item, how=how, value_musd=v))
            S.adjust(reg, f'{item} prior', 0.0, v, how, 'GTAP 12 ch.12 §12.4.1 (1/32 smear)', 'SMEAR')
        for c, st in info['status'].items():
            if st != 'prior':
                status_rows.append(dict(region=reg, sector=c, status=st))
                S.flag({'representative': 'REP-TABLE-COLUMN', 'zero_target': 'SHUT-ZERO-TARGET', 'none': 'SHUT-NO-OUTPUT'}[st], f'{reg} {c}',
                       {'representative': ('exports or an S11 target and no usable prior column: income-peer cost structure (ch.9D, overgrown_column_structure)'
                                           if c in (choice.get('peer_columns') or {}) else
                                           'exports or an S11 target and no prior column: S03 representative-table cost structure (ch.9D)'),
                        'zero_target': 'S11 output value 0: row and column shut',
                        'none': 'no prior output, no exports, no target: row and column shut'}[st],
                       rule=V['zero_output_column'] if st == 'representative' else V['shut_activity'])
        # The stock-change and government-revenue gap columns of io_s12 are removed (absorbed by the fit) and ledgered.
        for g in ('stock_gap', 'grev_gap'):
            s = float(r.loc[[f'dom_{c}' for c in sectors] + [f'imp_{c}' for c in sectors] + ['TLS'], g].sum())
            if s:
                S.adjust(reg, f'{g} column', s, 0.0, V['stock_change' if g == 'stock_gap' else 'grev_gap'],
                         'GTAP 12 ch.17A item 3 and footnote 2' if g == 'stock_gap' else 'S04 handoff §1.3; E40', 'GAP-REMOVED')
        bsum = info['basic0']['dom'].sum(axis=0) + info['basic0']['imp'].sum(axis=0)
        for j, col in enumerate(list(sectors) + list(FD)):
            rates.append(dict(region=reg, column=col, tls_rate=info['tau_tls'][j] - 1.0, pse_rate=info['tau'][j] - info['tau_tls'][j],
                              output_tax_rate=(info['pi'][j] - 1.0) if j < len(sectors) else 0.0, s12_basic_musd=bsum[j]))
        if info['bad_tau']:
            S.flag('TAX-POWER-NONPOSITIVE', reg, f'columns {info["bad_tau"]} have a net tax power at or below zero')
        # Factor not positive: no fit was attempted.
        if R is None:
            fit_rows.append(dict(region=reg, ok=False, resid=np.inf, iterations=0, information_musd=np.nan,
                                 worst=f'C, G and I targets negative (factor {mt.loc[reg, "factor"]:.3f})', t=0.0))
            continue
        if R['ok']:
            own_rows += K.own_use_rows(reg, P, R, sectors, held_r, tau_cell=info['tau_cell'])
        fit_rows.append(dict(region=reg, ok=R['ok'], resid=R['resid'], iterations=R['it'], information_musd=R['I'],
                             worst='; '.join(f'{n} {v:.3g}' for n, v in R['worst'][:5]), t=R['t']))
        if not R['ok']:
            S.log(f'{reg}: fit did not reach the targets (path t={R["t"]}); binding rows {R["worst"][:5]} {R["worst"][5:]}')
            continue
        # After the fit: one import share for every agent of an energy good (moves value between dom and imp only).
        if V['energy_import_shares'] != 'icio_agent_split':
            # fix-round B1: energy goods at the region's purchase-wide import share for every agent (s13_fit/energy.py)
            moved = EN.import_proportionality(R['dom'], R['imp'], {c: i for i, c in enumerate(sectors)})
            if moved > 0:
                S.adjust(reg, 'energy rows: domestic and imported split by agent (absolute value moved)', 0.0, moved,
                         'energy_import_shares', 'GTAP import proportionality for energy (IMPROVEMENTS_LOG S15-1; fix-round B1)', 'ENERGY-IMPORT-SHARE')
            esplit_moved += moved
        # GTAP 12 ch.17B (report, finding #12): very large net tax or subsidy rates on small basic flows
        extreme_rows += K.extreme_rates(reg, info['tau_cell'], info['basic0'], R['dom'] + R['imp'], sectors, list(sectors) + list(FD))
        evfp12_r = r.loc[[f'EVFP_{f}' for f in FACTORS], sectors].to_numpy(float)
        # The fitted table of the region in the io_s13 layout.
        tab, comp = M.region_table(reg, R, info, sectors, tr_r, evfp12_r, world_sh)
        if reg in own_lab:
            # stress test A15 (FA-05): the S12 own UN SNA labour total re-applied to the fitted factor payments
            b_, a_, k_ = M.own_labour_refit(tab, sectors, own_lab[reg])
            own_lab_rows.append(dict(region=reg, s12_share=own_lab[reg], fitted_before=b_, after=a_, factor=k_))
            if np.isfinite(b_) and abs(a_ - b_) > 1e-9:
                S.adjust(reg, 'labour share of factor income (fitted columns, one factor) back to the own UN SNA D1 total', b_, a_,
                         'own_labour_refit', 'S12 labour share of the region (own UN SNA D1 total with the self-employed uplift and ILO cap); our rule as in S12', 'LABOUR-OWN-TOTAL-REFIT')
        tables.append(tab)
        if info['fuel']:
            # B15: the subsidy in the fitted table, and the column TLS moving by exactly the booked subsidy
            bfit = R['dom'] + R['imp']
            rho_v = np.zeros(bfit.shape)
            for c, f in info['fuel'].items():
                if f['status'] == 'booked':
                    fm = f.get('mask', sub_mask)
                    rho_v[sectors.index(c), fm] = f['rho']
                    sub_ix[(reg, c)]['booked_fitted_musd'] = float(f['rho'] * bfit[sectors.index(c), fm].sum())
            tls_fit = tab.set_index('row').loc['TLS', list(sectors) + list(FD)].to_numpy(float)
            sub_tls_gap = max(sub_tls_gap, K.subsidy_tls_gap(bfit, info['tau_tls_nosub'], rho_v, sub_mask, tls_fit))
        comps[reg] = comp
        pinf = info['placed'].get('pattern') or {}
        if pt_src is not None and pinf.get('source_rates'):
            # deep QA bug 1: each Eurostat group at the prior and in the fit (general rates; households' column on its own)
            ptg, b0, b1 = info['ptax'], info['basic0']['dom'] + info['basic0']['imp'], R['dom'] + R['imp']
            jp_ = (list(sectors) + list(FD)).index('p')
            for x in pt_src[pt_src['region'] == reg].itertuples():
                rows_ = [sectors.index(c) for c in str(x.commodities).split() if c in sectors]
                if not rows_:
                    continue
                B0, B1 = float(b0[rows_, :].sum()), float(b1[rows_, :].sum())
                T0, T1 = float((ptg['general0'][rows_, :] * b0[rows_, :]).sum()), float((ptg['general'][rows_, :] * b1[rows_, :]).sum())
                h1 = float(b1[rows_, jp_].sum())
                pt_grp_rows.append(dict(region=reg, group=x.group, source_rate=x.rate, basis=x.basis, source_level=pinf['source_level'],
                                        prior_base_musd=B0, prior_rate=T0 / B0 if B0 > 0 else np.nan, fitted_base_musd=B1, fitted_musd=T1,
                                        fitted_rate=T1 / B1 if B1 > 0 else np.nan, source_x_fitted_base_musd=x.rate * B1,
                                        fitted_over_source=(T1 / B1) / x.rate if B1 > 0 and x.rate > 0 else np.nan,
                                        household_rate=float((ptg['general'][rows_, jp_] * b1[rows_, jp_]).sum()) / h1 if h1 > 0 else np.nan,
                                        household_rate_max=float(ptg['general'][rows_, jp_].max()), hh_ceiling=x.hh_ceiling,
                                        eurostat_tax_meur=x.tax_meur, eurostat_du_meur=x.du_meur, geo=x.geo, year=x.year))
        # round-3 QA item 3 (product_tax_totals): each column's product tax at the prior and in the fit, its general part
        # (held in money) and the scale on its general rates
        tls_fit = tab.set_index('row').loc['TLS', list(sectors) + list(FD)].to_numpy(float)
        pt = info['ptax']
        rep_pt = pt.get('report') or {}
        drop_r = float(rep_pt.get('dropped', 0.0)) if rep_pt else 0.0
        if drop_r:
            # round-3 final QA2 item 4: general product-tax money no column can carry within the 2x bound, dropped
            tgt_r = float(np.sum(pt['target']))
            S.adjust(reg, 'general product-tax money (all purchaser columns)', tgt_r, tgt_r - drop_r, 'product_tax_totals',
                     'GTAP 12 ch.8 Appendix A; S13 PTAX_SCALE_BOUND (round-3 final QA2 item 4)', 'PTAX-DROPPED')
        ptax_drop[reg] = drop_r
        if pt.get('source'):
            ps_ = pt['source']
            jp_ = (list(sectors) + list(FD)).index('p')
            bp_ = float(R['dom'][:, jp_].sum() + R['imp'][:, jp_].sum())
            ptax_src_rows.append(dict(region=reg, mode=ps_.get('mode'), g114_pct_gdp=ps_.get('g114_pct_gdp'), g114_musd=ps_.get('g114_musd'),
                                      cover=ps_.get('cover'), sectors=ps_.get('sectors'), members_missing=ps_.get('members_missing'),
                                      donors=ps_.get('donors'), energy_excise_musd=ps_.get('energy_excise_musd', np.nan),
                                      donor_general_musd=ps_.get('donor_general_musd', np.nan),
                                      general_target_musd=float(np.sum(pt['target'])) if ps_.get('mode') == 'g114' else np.nan,
                                      general_factor=ps_.get('factor', np.nan),
                                      general_fitted_musd=float(((R['dom'] + R['imp']) * pt['general']).sum()),
                                      dropped_musd=drop_r, unsourced_cells=ps_.get('unsourced_cells', 0),
                                      unsourced_musd=ps_.get('unsourced_musd', 0.0), negative_general_cells=int((pt['general'] < 0).sum()),
                                      household_general_rate=float(((R['dom'][:, jp_] + R['imp'][:, jp_]) * pt['general'][:, jp_]).sum() / bp_) if bp_ > 0 else np.nan,
                                      excise_cap_factor=ps_.get('excise_cap_factor', 1.0),
                                      energy_excise_before_cap_musd=ps_.get('energy_excise_before_cap_musd', np.nan),
                                      **PS.final_demand_rate_max(pt['general'], list(sectors), list(sectors) + list(FD)),
                                      note=ps_.get('note')))
        bfit = R['dom'] + R['imp']
        g_now = (bfit * pt['general']).sum(axis=0)
        g0 = np.abs(pt['general0']).sum(axis=0)
        for j, col in enumerate(list(sectors) + list(FD)):
            if pt['prior'][j] == 0 and tls_fit[j] == 0 and pt['target'][j] == 0:
                continue
            ptax_rows.append(dict(region=reg, column=col, prior_tls_musd=pt['prior'][j], general_target_musd=pt['target'][j],
                                  general_effective_musd=(rep_pt['effective'][j] if rep_pt else pt['target'][j]),
                                  general_free_fit_musd=(rep_pt['free_fit'][j] if rep_pt else g_now[j]), general_musd=g_now[j],
                                  general_scale=(np.abs(pt['general'][:, j]).sum() / g0[j]) if g0[j] > 0 else 1.0, tls_musd=tls_fit[j],
                                  held=pt['hold'], passes=rep_pt.get('passes', 0), unheld=rep_pt.get('unheld', {}).get(col, '')))
        idx_s = {c: i for i, c in enumerate(sectors)}
        if info.get('gold'):
            gold_rep[reg] = info['gold']
        # Structural-zero masks for S13-Hzeros (after cleaning and smears) and S13-Rsmearfill (before smears).
        prior_zero[reg] = EN.zero_mask({k: info['pv0'][k] <= 0 for k in ('dom', 'imp')}, idx_s)
        io12_gap.append(info['io12_gap'])
        presmear_zero[reg] = EN.zero_mask({k: info['pv_presmear'][k] <= 0 for k in ('dom', 'imp')}, idx_s)
        jc = sectors.index('crp')
        tb = tab.set_index('row')
        # PTAX on crp is the S12 output tax less the PSE output support (A3); the support's part keeps its base share
        # Farm support report: the part of PTAX on crp that is the PSE output support.
        ot, ps = float(info['otax0'][jc]), float(info['pse_out'])
        sup_part = ps / (ps - ot) if ps - ot > 0 else (1.0 if ot == 0 else 0.0)
        supp_rows.append(dict(region=reg, pse_input_s10_musd=info['pse_in'], pse_output_s10_musd=ps,
                              input_rate=-(info['tau'][jc] - info['tau_tls'][jc]), output_rate=ps / info['out0'][jc] if info['out0'][jc] > 0 else 0.0,
                              pse_input_booked_musd=-float(tb.loc['PSE_input', 'crp']), pse_output_booked_musd=-float(tb.loc['PTAX', 'crp']) * sup_part))
        for c, how in comp.items():
            if how == 'world':
                S.flag('FACTORS-WORLD-COMPOSITION', f'{reg} {c}', 'new activity: S12 world composition of the sector, region-average factor tax rates',
                       rule=V['new_activity_factors'])
    S.log(f'fitted {sum(x["ok"] for x in fit_rows)} of {len(regs)} regions')
    io13 = pd.concat(tables, ignore_index=True) if tables else pd.DataFrame(columns=['region', 'row'])
    fit = pd.DataFrame(fit_rows)
    fitted = sorted(io13['region'].unique()) if len(io13) else []
    rates = pd.DataFrame(rates)

    # S13-Rama (decision 11 Dec 2026, Decision: report-only screen, no global rebalancing): each region's fitted value-added
    # shares against UN national accounts (UN AMA, same year). 'Mining' here is mining plus utilities (coa oil gas ore min
    # ely wat) against AMA ISIC C-E less manufacturing; 'manufacturing' is msp to omf against AMA manufacturing. Value
    # added = the EVFP rows (factor payments). The S12 prior's shares are written beside the fitted ones, so a gap the
    # fit creates can be told from one the prior already had. Regions more than AMA_GRADE_PTS off are listed for the
    # data-weak grading (never headlined).
    ama_rows = []
    _ama_f = DATA + ('/unsd_ama/gva_gdp_current_usd.csv' if BASE_YEAR == 2022 else f'/unsd_ama/gva_gdp_current_usd_{BASE_YEAR}.csv')
    if len(io13) and os.path.exists(_ama_f):
        _ama = pd.read_csv(I(_ama_f, 'UN AMA value added by ISIC group (S13-Rama screen)'))
        _ama = _ama[_ama['year'] == BASE_YEAR].set_index('iso3')
        _mine = [c for c in ('coa', 'oil', 'gas', 'ore', 'min', 'ely', 'wat') if c in sectors]
        _mfg = sectors[sectors.index('msp'):sectors.index('omf') + 1] if 'msp' in sectors and 'omf' in sectors else []

        # va_by(t): value added by activity and region from the EVFP rows of a table t
        def va_by(t):
            return t[t['row'].astype(str).str.startswith('EVFP_')].groupby('region')[sectors].sum()
        _v13, _v12 = va_by(io13), va_by(io[io['region'].isin(fitted)])
        for reg_ in fitted:
            if reg_ not in _ama.index or reg_ not in _v13.index:
                continue
            a_ = _ama.loc[reg_]
            if not a_['gva_17_total'] > 0:
                continue
            row_ = dict(region=reg_, mining_ama_pct=100 * (a_['gva_11_ce'] - a_['gva_12_mfg']) / a_['gva_17_total'],
                        mfg_ama_pct=100 * a_['gva_12_mfg'] / a_['gva_17_total'])
            for tag_, v_ in (('s12', _v12), ('s13', _v13)):
                if reg_ in v_.index and v_.loc[reg_].sum() > 0:
                    t_ = v_.loc[reg_].sum()
                    row_[f'mining_{tag_}_pct'] = 100 * v_.loc[reg_, _mine].sum() / t_
                    row_[f'mfg_{tag_}_pct'] = 100 * v_.loc[reg_, _mfg].sum() / t_
            row_['mfg_gap_pts'] = row_.get('mfg_s13_pct', np.nan) - row_['mfg_ama_pct']
            row_['mining_gap_pts'] = row_.get('mining_s13_pct', np.nan) - row_['mining_ama_pct']
            # agent QA 12 Dec (Q2): the prior's own gap and the fit's jump, side by side (prior gap + jump = gap)
            row_['mfg_s12_gap_pts'] = row_.get('mfg_s12_pct', np.nan) - row_['mfg_ama_pct']
            row_['mfg_s13_jump_pts'] = row_.get('mfg_s13_pct', np.nan) - row_.get('mfg_s12_pct', np.nan)
            row_['mining_s12_gap_pts'] = row_.get('mining_s12_pct', np.nan) - row_['mining_ama_pct']
            row_['mining_s13_jump_pts'] = row_.get('mining_s13_pct', np.nan) - row_.get('mining_s12_pct', np.nan)
            ama_rows.append(row_)
    AMA_T = pd.DataFrame(ama_rows)
    if len(AMA_T):
        _off = AMA_T[(AMA_T['mfg_gap_pts'].abs() > C.AMA_GRADE_PTS) | (AMA_T['mining_gap_pts'].abs() > C.AMA_GRADE_PTS)]
        S.write('va_vs_national_accounts_s13.csv', AMA_T.round(6))
        S.check('S13-Rama', f'Fitted value-added shares against UN AMA {BASE_YEAR} (mining plus utilities, manufacturing): regions more than '
                f'{C.AMA_GRADE_PTS:g} points off, for the data-weak grading (decision 11 Dec 2026: report only; GTAP 12 ch.9A holds trade, '
                'output follows)', 'report', len(_off), 0, True, 'ama_screen',
                '; '.join(f'{x.region} mfg {x.mfg_s13_pct:.1f} vs {x.mfg_ama_pct:.1f} (prior {x.mfg_s12_pct:.1f}), mining {x.mining_s13_pct:.1f} vs {x.mining_ama_pct:.1f}'
                          for x in _off.sort_values('mfg_gap_pts', ascending=False).itertuples())[:2000])

    # ------------------------------------------------------------- 6. factors
    # factors_s13: the factor payments of io_s13 with factor taxes scaled with EVFP (or held in money).
    fac13 = M.factor_table(io13, fac12, sectors, hold_money=V['factor_tax_totals'] == 's12_money_held_by_region_and_factor')

    # Checks. 'hard' checks stop the stamp when they fail; 'report' checks are written for review.
    # ------------------------------------------------------------- checks
    n_c, det = K.converged(fit_rows)
    S.check('S13-Hfit', 'Every region reaches every held row (relative residual below 1e-9), with no slack or plug', 'hard',
            n_c, 0, n_c == 0, 'PLAN §3(i) no plugs; ch.17A', det)
    io_f = io13
    trade_f = trade[trade['region'].isin(fitted)]
    n, det = K.cost_identity(io_f, sectors)
    S.check('S13-Hcost', 'Zero profit: every activity\'s purchases, taxes, support, factor payments and output tax add up to its output', 'hard', n, 0, n == 0, 'PLAN §3(i) constraint 1', det)
    n, det = K.market_clearing(io_f, sectors)
    S.check('S13-Hmarket', 'Market clearing at basic prices: domestic purchases + exports + VST = output for every commodity', 'hard', n, 0, n == 0, 'PLAN §3(i) constraint 2', det)
    n, det = K.imports_identity(io_f, sectors)
    S.check('S13-Himports', 'Imported purchases add up to the held VMSB for every commodity', 'hard', n, 0, n == 0, 'PLAN §3(i) constraint 3', det)
    n, det = K.held_trade(io_f, trade_f, sectors)
    S.check('S13-Htrade', 'Exports, VST and imports in io_s13 equal the held S09, S10 and S11 values', 'hard', n, 0, n == 0, 'PLAN §3(i) constraint 4', det)
    n, det = K.final_demand(io_f, sectors, mt)
    S.check('S13-Hfd', 'C, G and I at purchasers\' prices equal S02 times the region factor', 'hard', n, 0, n == 0, 'PLAN §3(i) constraint 7; decision 2', det)
    n, det = K.gdp_identity(io_f, sectors, trade_f, mt['GDP_musd'].to_dict())
    S.check('S13-Hgdp', 'GDP from expenditure and from income both equal S02 GDP', 'hard', n, 0, n == 0, 'PLAN §3(i) constraint 6', det)
    n, det = K.energy_targets(io_f, {k: v for k, v in tout.items() if k[0] in fitted})
    S.check('S13-Henergy', 'Output equals the S11 value for every coal, oil, gas and petroleum target (and electricity, beta v4 P1, choice energy_targets)', 'hard', n, 0, n == 0, 'PLAN §3(i) constraint 5; E49', det)
    if V['crop_output_targets'] == C.CROP_APT:          # GTAP 12 ch.9A crop target (N2): fitted crop output and ISIC A value added
        for x in crop_rows:
            g_ = io_f[io_f['region'] == x['region']].set_index('row')
            if g_.empty:
                x.update(fitted_crp_out_musd=np.nan, fitted_ag_va_musd=np.nan)
                continue
            vr_ = [y for y in g_.index if str(y).startswith('EVFP_')]
            x.update(fitted_crp_out_musd=float(g_.at['OUT', 'crp']), fitted_ag_va_musd=float(g_.loc[vr_, ['crp', 'for', 'fsh']].to_numpy().sum()))
        bad_ = [x['region'] for x in crop_rows if np.isfinite(x['target_musd']) and (abs(x['fitted_crp_out_musd'] / x['target_musd'] - 1) > 1e-6
                or x['fitted_ag_va_musd'] > x['ama_isic_a_va_musd'])]
        S.write('crop_targets_s13.csv', pd.DataFrame(crop_rows))
        S.check('S13-Hcroptgt', 'Choice crop_output_targets (GTAP 12 ch.9A; N2): crop output equals the held FAO target in every listed region, and fitted crp + for + fsh value added is at most UN AMA ISIC A value added (guard-rail; a failure means the target needs a cap)',
                'hard', len(bad_), 0, not bad_, 'crop_output_targets', '; '.join(
                    f"{x['region']} out {x.get('fitted_crp_out_musd', np.nan):,.1f} target {x['target_musd']:,.1f} ({x['binding']}); ag VA {x.get('fitted_ag_va_musd', np.nan):,.1f} vs AMA {x['ama_isic_a_va_musd']:,.1f}" for x in crop_rows))
    # beta v6 review §33 (ngl_subs capped at the NGL share): what a user keeps of its prior pet is at least the non-NGL
    # part of that cell, on the rows' own scales (energy_users_s13), after the fit. Domestic plus imported (the fit puts one
    # import share on every agent's energy purchase, S13-Hesplit); a cell the hold freed or a fuel-share cap cut is the fit's
    ngl_low, ngl_n = [], 0
    fcap = {(x['region'], x['column']) for x in fuel_cap_rows if x.get('good') == 'pet'}
    imp_rows = {(x['region'], x['good']): x for x in user_rows if x.get('kind') == 'imp'}
    for x in user_rows:
        for col, d in (x.get('ngl_subs_num') or {}).items():
            if d['share'] is None or not np.isfinite(x.get('scale', np.nan)) or d['cut'] <= 0:
                continue
            xm = imp_rows.get((x['region'], x['good']), {})
            freed = set(str(x.get('free_columns') or '').split()) | set(str(xm.get('free_columns') or '').split())
            if col in freed or (x['region'], col) in fcap:
                continue
            blk = io13[(io13['region'] == x['region']) & (io13['row'].isin(['dom_pet', 'imp_pet']))]
            if blk.empty or col not in blk.columns:
                continue
            ngl_n += 1
            have = float(blk[col].sum())
            sm = float(xm.get('scale', 0.0)) if np.isfinite(xm.get('scale', np.nan)) else 0.0
            floor = d['prior'] * (1.0 - d['share']) * float(x['scale']) + (xm.get('ngl_imp_prior') or {}).get(col, 0.0) * sm
            if have < floor - 1e-6 * max(1.0, floor):
                ngl_low.append(f"{x['region']} {col} {have:.1f} < {floor:.1f}")
    S.check('S13-Hnglkeep', 'Beta v6 review §33: every NGL user whose pet cell the NGL cut keeps at least the non-NGL part of its prior pet '
            '(domestic prior x (1 - UNSD NGL share of its oil products) x the row scale, plus its imported prior x that row scale), after the '
            'fit (1e-6); cells the hold freed or a fuel-share cap cut are left out', 'hard', len(ngl_low), 0, not ngl_low, 'ngl_at_source',
            f'{ngl_n} cells checked; ' + '; '.join(ngl_low[:20]))
    # beta v4 P1 (s11 ely_output_value; s13 ely_floor_mode): which ely rows were held at the floor, fitted free, or held in the second pass
    outf = io_f[io_f['row'] == 'OUT'].set_index('region')['ely'] if 'ely' in io_f.columns else pd.Series(dtype=float)
    fl_f = [x for x in ely_fl if x[0] in fitted]
    sec_r = {x[0] for x in ely_second}
    free_f = [x for x in fl_f if x[0] in ely_free and x[0] not in sec_r]
    below = [x for x in fl_f if outf.get(x[0], 0.0) < x[3] * (1 - 1e-6)]
    big = sorted(fl_f, key=lambda x: -abs(outf.get(x[0], 0.0) - x[2]))[:12]
    S.check('S13-Relyfloor', 'Beta v4 P1 floor (s11 ely_output_value; s13 ely_floor_mode ' + V['ely_floor_mode'] + '): the floor, (energy inputs + own use '
            'at S11 prices) / 0.9 + pass-through and at least net exports, is a lower bound: ely held at the floor where it is above the prior '
            'io_s12 column, otherwise fitted free and held at the floor only where the free fit lands below it (USD bn); no fitted ely row below its floor',
            'report', len(below), 0, not below, 'ely_output_value',
            (f'{len([x for x in raised if x[0] in fitted])} held at the floor above the prior (+{sum(x[4] - x[2] for x in raised if x[0] in fitted) / 1e3:.1f} bn); {len(free_f)} free; '
             f'{len(ely_second)} held in the second pass ({", ".join(r_ for r_, _, _ in ely_second[:20])}); '
             f'below the floor: {", ".join(x[0] for x in below) or "none"}; largest moves from the prior: '
             + '; '.join(f'{x[0]} prior {x[2] / 1e3:.2f} floor {x[3] / 1e3:.2f} fitted {outf.get(x[0], 0.0) / 1e3:.2f}' for x in big)) if fl_f else 'no floor rows')
    # beta v4 H2 (s13 choice ely_hold_net_own_use): what set each held ely row, and the netted own use against the estimate
    h2_rows = []
    for reg_, v_, p_, f_, h_ in fl_f:
        if not np.isfinite(h_):
            continue
        net_ = ely_net.get(reg_, 0.0)
        cands = {'prior less netted own use': p_ - net_, 'floor': f_, 'S11 value (IEA subsidy)': v_ if reg_ in ely_smin else -np.inf}
        by_ = max(cands, key=cands.get)
        if ely_cap_m is not None and h_ < cands[by_] - 1e-6:
            by_ = f'cap (m {ely_cap_m:g})'
        h2_rows.append((reg_, p_, net_, h_, by_, outf.get(reg_, 0.0)))
    netted = {r_: v_ for r_, v_ in own_netted.items() if r_ in fitted}
    S.check('S13-Relyhold', 'Beta v4 H2 (s13 choices ely_hold_net_own_use ' + V['ely_hold_net_own_use'] + ', ely_hold_cap ' + V['ely_hold_cap'] + '; our rule, not in the GTAP text): '
            'the ely hold is max(prior less the domestic own use the own-use cap nets out, the P1 floor, net exports, and in the IEA '
            'electricity-subsidy regions the S11 value), at most the S11 value marked up by m on its domestic electricity sales (ely_hold_cap), '
            'never below the floor; which term set each held row, the estimated against the netted own use, '
            'and the fitted output (USD bn)', 'report', len(h2_rows) if (ely_h2 or ely_cap_m) else 0, '', True, 'ely_hold_net_own_use; ely_hold_cap',
            ('off' if not (ely_h2 or ely_cap_m) else
             f'{len(ely_net)} regions with netted own use ({sum(ely_net.values()) / 1e3:.1f} bn estimated on io_s12, {sum(netted.values()) / 1e3:.1f} bn netted in the '
             f'prior of {len(netted)} fitted regions); '
             f'{len(ely_smin)} IEA ely-subsidy regions; set by: '
             + ', '.join(f'{k_} {n_}' for k_, n_ in pd.Series([x[4] for x in h2_rows], dtype=object).value_counts().items())
             + '; capped: ' + (', '.join(x[0] for x in h2_rows if x[4].startswith('cap')) or 'none')
             + '; largest nettings: ' + '; '.join(f'{x[0]} prior {x[1] / 1e3:.1f} netted {x[2] / 1e3:.1f} held {x[3] / 1e3:.1f} ({x[4]}) fitted {x[5] / 1e3:.1f}'
                                               for x in sorted(h2_rows, key=lambda x: -x[2])[:12])))
    # beta v5 F, C and N1 reports (our rules, labelled; not in the GTAP text)
    FC = pd.DataFrame(fuel_cap_rows, columns=['region', 'pass_', 'good', 'column', 'prior_share', 'fitted_share', 'cap_share', 'fitted_musd', 'cap_musd'])
    fc_last = FC.sort_values('pass_').groupby(['region', 'good', 'column']).first().reset_index() if len(FC) else FC
    fc_left = K.fuel_share_over(io_f, io[io['region'].isin(fitted)], sectors, M.FUEL_CAP_GOODS, M.FUEL_CAP_FACTOR, M.FUEL_CAP_POINTS, M.FUEL_CAP_MIN_MUSD)
    S.check('S13-Rfuelcap', 'Beta v5 F (s13 choice fuel_share_cap ' + V['fuel_share_cap'] + '; our rule, not in the GTAP text): non-energy activities\' '
            'coal, crude, gas and product cells (domestic plus imported, basic) capped at max(2 x prior share, prior share + 5 points) of fitted output; '
            'cells set, the excess moved to the other held users (USD bn), and fitted cells still above the cap (fallback regions with free users, refits that failed)',
            'report', len(fc_left), 0, True, 'fuel_share_cap',
            (f'{len(fc_last)} cells in {fc_last["region"].nunique() if len(fc_last) else 0} regions capped, '
             f'{(fc_last["fitted_musd"] - fc_last["cap_musd"]).sum() / 1e3:.2f} bn over the cap at the first pass; largest: '
             + '; '.join(f'{x.region} {x.column} {x.good} {x.fitted_share:.1%}->{x.cap_share:.1%}' for x in fc_last.assign(e=fc_last['fitted_musd'] - fc_last['cap_musd']).sort_values('e', ascending=False).head(12).itertuples())
             + '. Still above after the fit: ' + ('; '.join(fc_left[:25]) or 'none')) if V['fuel_share_cap'] != 'off' else 'off: ' + f'{len(fc_left)} cells above the cap')
    S.write('fuel_share_caps_s13.csv', FC.round(9))
    cs = K.investment_con_share(io_f, io[io['region'].isin(fitted)])
    gdp_f = mt['GDP_musd']
    con_va = (io_f[io_f['row'].str.startswith('EVFP_')].groupby('region')['con'].sum() / gdp_f.reindex(fitted)) if 'con' in io_f.columns else pd.Series(dtype=float)
    low = sorted(con_va.index[con_va < 0.02])
    S.check('S13-Rconshare', 'Beta v5 C (s13 choice investment_con_share ' + V['investment_con_share'] + '; our rule, not in the GTAP text): construction\'s share of '
            'the investment column (domestic plus imported) against its io_s12 share, the regions fitted free (flag INV-CON-SHARE-FREE), '
            'and the regions with construction VA below 2% of GDP', 'report', len(low), '', True, 'investment_con_share',
            f'{len(con_dropped)} fitted free ({", ".join(con_dropped) or "none"}; energy-user fallbacks there as well: '
            + (', '.join(f'{r_} {" ".join(sorted({f["id"] for f in S.flags if f["subject"] == r_ and f["id"].startswith("ENERGY-USERS")})) or "none"}'
                         for r_ in con_dropped) or 'none') + '); largest share moves: '
            + '; '.join(f'{x.region} {x.prior:.3f}->{x.fitted:.3f}' for x in cs.assign(m=(cs['fitted'] - cs['prior']).abs()).sort_values('m', ascending=False).head(10).itertuples())
            + f'; construction VA below 2% of GDP: {len(low)} ({" ".join(low)})')
    S.write('investment_con_share_s13.csv', cs.round(9))
    ol = [(r_, c_, s_) for r_, d_ in own_listed.items() for c_, s_ in d_.items() if r_ in fitted]
    olr = []
    for r_, c_, s_ in ol:
        b_ = io_f[io_f['region'] == r_].set_index('row')
        o_ = float(b_.loc['OUT', c_])
        olr.append((r_, c_, s_, float(b_.loc[f'dom_{c_}', c_] + b_.loc[f'imp_{c_}', c_]) / o_ if o_ > 0 else np.nan, o_))
    S.check('S13-Rownlisted', 'Beta v5 N1 (s13 choice own_use_cap_listed ' + V['own_use_cap_listed'] + '; our rule, not in the GTAP text): the listed non-energy '
            'diagonals (config/s13/own_use_cap_listed.csv) after the fit, share of output against the listed cap', 'report', len(olr), '', True, 'own_use_cap_listed',
            '; '.join(f'{r_} {c_} {f_:.3f} (cap {s_:.3f}), output {o_ / 1e3:.1f} bn' for r_, c_, s_, f_, o_ in olr) or 'none listed or fitted')
    # beta v4 anchor B (s13 choice ely_output_anchor): the measured value against the prior, held and fitted output
    anc_f = sorted((r_ for r_ in ely_anchor if r_ in fitted), key=lambda r_: -ely_anchor[r_])
    prior_ = {x[0]: x[2] for x in ely_fl}
    S.check('S13-Relyanchor', 'Beta v4 anchor B (s13 choice ely_output_anchor ' + V['ely_output_anchor'] + '; GTAP 12 ch.12 §12.3.6-12.4.3, prices '
            'by use class times volumes): in the regions of ely_output_anchor_2022.csv the ely hold is the S11 domestic sales at the '
            'households\' share times the household price and the rest at the non-household price (2022, before taxes), plus exports, '
            'the gas and heat resold at cost and any 2022 price-shield payment (ely_price_shield_2022.csv, booked as a consumption '
            'subsidy), never below the floor or net exports (USD bn)', 'report', len(anc_f), '', True, 'ely_output_anchor',
            ('off' if not ely_anc_on else
             f'{len(anc_tab)} listed, {len(anc_f)} fitted; anchor {sum(ely_anchor[r_] for r_ in anc_f) / 1e3:.1f} bn against prior '
             f'{sum(prior_.get(r_, 0.0) for r_ in anc_f) / 1e3:.1f} bn; shield payments {sum(ely_shield.values()) / 1e3:.2f} bn '
             f'({len(shield_booked)} booked{"" if fuel_on else ", fuel_subsidies off: not booked"}); '
             + '; '.join(f'{r_} anchor {ely_anchor[r_] / 1e3:.1f} prior {prior_.get(r_, 0.0) / 1e3:.1f} fitted {outf.get(r_, 0.0) / 1e3:.1f}'
                         for r_ in anc_f[:15])))
    # beta v4 P1 and P15 (GTAP 12 ch.12 §12.4.3 p.28 re-checked on the fitted table): the refining and power columns' energy
    # inputs that S11's rule priced and S13 held stay within 90 percent of revenue; regions fitted with those cells free are reported
    pts = (evs[evs['commodity'] == 'ely'].set_index('region')['pass_through_value'].to_dict() if 'pass_through_value' in evs.columns else {})
    # dry run 3 (S16 2026-10-26): the energy-user fallbacks free the other users of the energy rows, not the power fuel cells,
    # which stay held unless the power column itself is dropped; so ely is exempt only where the power cells are free, and
    # pet (its crude, gas and own-product cells are user cells) wherever the users are free
    unfit = set(regs) - set(fitted)
    exempt90 = ({(r_, 'ely') for r_ in set(power_dropped) | unfit}
                | {(r_, 'pet') for r_ in set(free_users) | set(power_dropped) | {r_ for r_, _ in partial_users} | unfit})
    hard90 = (V['energy_user_cells'] == M.ENERGY_USER_CELLS and V['energy_user_pool_split'] == M.POOL_SPLIT
              and V['energy_targets'] == M.ENERGY_TARGETS_ELY and V['power_fuel_cells'] == M.POWER_FUEL_CELLS_ALL)
    # beta v4 dry run 3 (choice ninety_fit_price): the held inputs at purchaser prices, the fitted rho on the columns it covers
    cols_all = list(sectors) + list(FD)
    rho90 = ({(x['region'], x['commodity'], col): float(x['rho']) for x in sub_rows if x['status'] == 'booked'
              for col in ('ely', 'pet') if col in cols_all and x.get('mask', sub_mask)[cols_all.index(col)]}
             if V['ninety_fit_price'] == C.NINETY_FIT_PURCHASER else None)
    # beta v5 build (2026-10-27 17:24 UTC, check only): the fitted ratio may exceed 0.90 by at most 1e-4 (fit rounding;
    # CHE pet came out at 0.900029 after the v5 S13 fit, 0.1 USD m over)
    # stress test A1 (S11 choice pet_coal_products; GTAP 12 ch.12 §12.4.3 'the cost of energy inputs'): where S11 wrote the
    # refining column's coal and electricity cells, the rule and this check count every energy input of the refining column
    all90 = any(f'pet_coa_value_dom_musd' in (d_ or {}) for d_ in capd.values())
    held90 = dict(K.NINETY_HELD_ROWS, pet=K.ENERGY_ROWS) if all90 else K.NINETY_HELD_ROWS
    n, det, NF = K.ninety_fitted(io_f[io_f['region'].isin(fitted)], pass_through=pts, held_rows=held90, exempt=exempt90, rho=rho90,
                                 tol=H90FIT_ABS_TOL / K.NINETY)
    S.check('S13-H90fit', 'GTAP 12 ch.12 §12.4.3 on the fitted table (beta v4 P1, P15): in every region fitted with its power fuel cells and refining inputs held, '
            'the refining column\'s crude, gas and own-product purchases and the power column\'s coal, crude, gas and product purchases (at purchaser prices, '
            'basic x (1 - fitted fuel subsidy rate), with choice ninety_fit_price; less the gas and heat it '
            'resells at cost) are at most 90 percent of revenue (output less resale, plus any output subsidy); hard with energy_user_pool_split, energy_targets '
            'and power_fuel_cells on', 'hard' if hard90 else 'report', n, 0, n == 0, 'ninety_pct_ely; energy_user_pool_split',
            det or f'{len(NF)} columns; exempt (fitted with those cells free): {" ".join(f"{r_} {c_}" for r_, c_ in sorted(exempt90) if r_ in fitted) or "none"}')
    lo = NF[NF['va_share'] < K.VA_FORCE]
    band = NF[(NF['va_share'] >= K.VA_FORCE) & (NF['va_share'] < K.VA_FLAG)]
    S.check('S13-Rva', f'Refining and power value added below {K.VA_FORCE:.0%} of output, and in the {K.VA_FORCE:.0%}-{K.VA_FLAG:.0%} review band (beta v4 P5; '
            f'choice power_va_trigger = {V["power_va_trigger"]}); all energy inputs over revenue beside it', 'report', f'{len(lo)} below; {len(band)} in band', 0, True,
            'power_va_trigger', '; '.join(f'{x.region} {x.industry} VA {x.va_share:.2%} energy {x.ratio_all:.3f}' for x in pd.concat([lo, band]).itertuples())[:1500])
    S.check('S13-Rvatrigger', 'Beta v4 P5 (power_va_trigger): regions where a converged power VA below 3% fired the F-08 ladder (factor, VA before -> after; '
            'no factor: no level reached 3%)', 'report', len(va_trigger), 0, True, 'power_va_trigger',
            '; '.join(f'{r_} {l_:g} {a_:.2%} -> {b_:.2%}' for r_, l_, a_, b_ in va_trigger))
    S.write('ninety_fitted_s13.csv', NF.round(9))
    # beta v4 P14 (choice no_refinery_crude_use): no crude to households where there is no refinery
    n, det, chk = K.household_crude_no_refinery(io_f[io_f['region'].isin(fitted)])
    if V['crude_smear_users'] == M.CRUDE_SMEAR_USERS_NO_HH:
        # 8 Dec 2026 (deep QA bug 3): with households out of the crude users, every fitted region is held to it
        hh_bad = []
        for r_, g_ in io_f[io_f['region'].isin(fitted)].groupby('region'):
            b_ = g_.set_index('row')
            if 'p' in b_.columns:
                v_ = float(sum(b_.loc[k_, 'p'] for k_ in ('dom_oil', 'imp_oil') if k_ in b_.index))
                if v_ > 1.0:
                    hh_bad.append(f'{r_} {v_:.1f}')
        S.check('S13-Hcrudehhall', 'Deep QA bug 3 (GTAP 12 ch.12 §12.2.2-12.2.4; choice crude_smear_users no_households): households buy no crude '
                '(at most 1 USD m) in any fitted region; S15 seeds the CDE positivity', 'hard', len(hh_bad), 0, not hh_bad,
                'crude_smear_users', '; '.join(hh_bad[:20]))
    S.check('S13-Hcrudehh', 'Beta v4 P14 (GTAP 12 ch.12 §12.2.4; S11 sends a no-refinery producer\'s crude to exports): households buy no crude '
            '(at most 1 USD m) in a region with no refining output', 'hard' if V['no_refinery_crude_use'] == M.NO_REFINERY_CRUDE else 'report',
            n, 0, n == 0, 'no_refinery_crude_use', det or f'{len(chk)} regions without refining output checked')
    cells = pd.DataFrame(cells, columns=['region', 'column', 'commodity', 'tls_rate', 'pse_rate'])
    n, det = K.tax_rates(io_f, sectors, rates[rates['region'].isin(fitted)], cells[cells['region'].isin(fitted)])
    S.check('S13-Hrates', 'Every cell keeps its net product-tax rate (energy rows at the GTAP ad valorem energy rates plus the column\'s general part, the general part by commodity from the S10 VAT and excise layers (non_energy_rates) or one general rate; a representative column: the representative rate, ledgered), every column its farm input-support rate, and every activity its output-support rate: column TLS = sum of basic purchases x cell rate', 'hard', n, 0, n == 0, 'PLAN §3(i) constraint 8; ch.11A; fix list A1', det)
    # fix-round B15: fuel subsidies (GTAP's booking, Chepeliev et al. 2018 §3)
    if fuel_on:
        SB = [x for x in sub_rows if x['region'] in fitted]
        n1, det1 = K.fuel_subsidy_booked(SB)
        tls_ok = sub_tls_gap <= 1e-8
        S.check('S13-Hsubsidy', 'Fuel subsidies (fix-round B15): every S11 IEA subsidy row (price-gap and extension rows, net of the NEERS subsidy on the row) is booked as one '
                'negative rate on the good\'s purchases by firms, households and government, the prior purchasers\' values kept; the fitted table books '
                'it exactly for the S11 target goods (electricity: exactly in the prior, and in the fitted table when electricity_subsidy_money holds it), and every column TLS moves by exactly the booked subsidy (1e-8)', 'hard',
                n1 + (0 if tls_ok else 1), 0, n1 == 0 and tls_ok, 'fuel_subsidies',
                (det1 + ('' if tls_ok else f'; column TLS gap {sub_tls_gap:.2e}')) or
                f'{len([x for x in SB if x["status"] == "booked"])} rows; booked {bn(sum(x["booked_fitted_musd"] for x in SB if x["status"] == "booked")):.1f} bn at fitted '
                f'values of {bn(sum(x["to_book_musd"] for x in SB)):.1f} bn to book (S11 {bn(sum(x["s11_subsidy_musd"] for x in SB)):.1f} bn); TLS gap {sub_tls_gap:.1e}')
        net = V['fuel_subsidy_neer_overlap'] == 'iea_subsidy_net_of_the_neer_subsidy_on_the_row'
        n2, det2 = K.neer_overlap(SB, neer_src, neer_col or tls_energy is None) if net else (0, '')
        S.check('S13-Hsubneer' if net else 'S13-Rsubneer',
                'No double counting (fix-round B15): the IEA subsidy booked on an energy row is net of the NEERS subsidy S10 already placed '
                'on it (energy_tax_s10 neer_subsidy_rate)' + ('' if net else '; choice set to book in full, overlap reported only'),
                'hard' if net else 'report', n2, 0, n2 == 0, 'fuel_subsidy_neer_overlap',
                det2 or f'NEERS subsidies on IEA-gap rows {bn(-sum(x["neer_subsidy_musd"] for x in SB)):.1f} bn'
                + (', netted out' if net else ' (not netted)' + ('' if neer_col else '; S10 gives no neer_subsidy_rate, overlap unknown')))
        ely = [x for x in SB if x['kind'] == 'prior' and x['status'] == 'booked']
        S.check('S13-Rsubsidy', 'Fuel subsidies on electricity (not an S11 target): booked in the prior; ' + ('held in money through the fit (electricity_subsidy_money)' if V['electricity_subsidy_money'] == M.ELY_SUBSIDY_HOLD else 'the fit moves them with the purchases') + ' (bn, fitted vs prior)', 'report',
                f'{bn(sum(x["booked_fitted_musd"] for x in ely)):.1f} vs {bn(sum(x["booked_prior_musd"] for x in ely)):.1f}', '', True, 'fuel_subsidies',
                '; '.join(f'{x["region"]} {x["booked_fitted_musd"]:.0f}/{x["booked_prior_musd"]:.0f}' for x in ely)[:1500])
    # fix-round A10 and B1 (s13_fit/energy.py)
    agents_all = list(sectors) + list(FD)
    if V['energy_import_shares'] != 'icio_agent_split':
        n, det = EN.import_share_gap(io_f, sectors, agents_all)
        S.check('S13-Hesplit', 'Energy goods (coa, oil, gas, pet, ely): every agent\'s import share equals the region\'s purchase-wide import share (1e-6)', 'hard',
                n, 0, n == 0, 'energy_import_shares; GTAP import proportionality (fix-round B1)', det or f'{bn(esplit_moved):.1f} bn moved between domestic and imported cells')
    CR = pd.DataFrame(cap_rows, columns=['region', 'item', 'column', 'status', 'share_cap', 'share_prior'])
    S.check('S13-Rcaps', 'Prior cells capped at the S11 energy balance (fix-round A10): refinery crude at measured intake, gas own use at the UNSD share', 'report',
            '; '.join(f'{k} {v}' for k, v in CR.groupby('status').size().items()) or 'none', '', True, 'energy_use_caps',
            '; '.join(f'{x.region} {x.item} {x.share_prior:.2f}>{x.share_cap:.2f}' for x in CR.itertuples())[:1500])
    oc, og = EN.cap_report(io_f, ecaps)
    S.check('S13-Rcapfit', 'After the fit: refinery crude above the measured intake value, and gas own use above the UNSD share, by more than 1 percent and 0.1 bn', 'report',
            f'crude {len(oc)}; gas own use {len(og)}', '', True, 'energy_use_caps', '; '.join(oc + og)[:1500])
    # fix round wG (QA round 2 P5): energy diagonals capped at the UNSD own use + losses share of output
    OC = pd.DataFrame(own_cap_rows, columns=['region', 'item', 'column', 'status', 'share_cap', 'share_prior', 'prior_musd', 'cap_musd'])
    S.check('S13-Rowncap', 'Prior energy diagonals (dom + imp own good, basic) capped at the S11 UNSD own use + losses share of output '
            '(fix round wG; ely excess netted out, coa/oil/gas excess to the row\'s other buyers)', 'report',
            '; '.join(f'{k} {v}' for k, v in OC.groupby('status').size().items()) or 'none', '', True, 'own_use_cap',
            '; '.join(f'{x.region} {x.item} {x.share_prior:.3f}>{x.share_cap:.3f} ({(x.prior_musd - x.cap_musd) / 1e3:.1f} bn)'
                      for x in OC.sort_values('prior_musd', ascending=False).itertuples())[:1500])
    OH = pd.DataFrame(own_hold_rows, columns=['region', 'good', 'fitted_free', 'cap', 'refit_ok', 'refit_note'])
    OD = pd.DataFrame(own_drop_rows, columns=['region', 'negative_capped', 'negative_uncapped', 'caps_dropped', 'goods'])
    S.check('S13-Rowndrop', 'Own-use caps dropped: regions whose capped fit leaves a factor cell with negative operating surplus '
            '(factor taxes held as money) that the uncapped prior does not; there the caps are dropped and the uncapped fit stays (17B p.3 signs first)',
            'report', f'{int(OD["caps_dropped"].astype(bool).sum())} dropped of {len(OD)} with a negative EVOS', '', True, 'own_use_cap',
            '; '.join(f'{x.region}: capped [{x.negative_capped}] uncapped [{x.negative_uncapped}]{" dropped " + x.goods if x.caps_dropped else ""}'
                      for x in OD.itertuples())[:1500])
    S.check('S13-Rownhold', 'Own-use second pass: free fits whose energy diagonal ended above its UNSD share by more than 1 point, '
            'refitted with that share of the column held at its capped prior share (refit not converged or adding a negative EVOS: the free fit stays)', 'report',
            f'{int(OH["refit_ok"].sum())} held; {int((~OH["refit_ok"].astype(bool)).sum())} refit not kept', '', True, 'own_use_cap',
            '; '.join(f'{x.region} {x.good} {x.fitted_free:.3f}>{x.cap:.3f}{"" if x.refit_ok else f" (not kept: {x.refit_note})"}' for x in OH.itertuples())[:1500])
    caps_ou = {(x.region, x.commodity): float(x.own_use_share) for x in ou11.dropna(subset=['own_use_share']).itertuples()}
    caps_ou.update({(r_, c_): s_ for r_, d_ in own_listed.items() for c_, s_ in d_.items()})      # beta v5 N1
    ov = EN.own_use_cap_report(io_f, caps_ou) if V['own_use_cap'] != 'off' else []
    S.check('S13-Rowncapfit', 'After the fit: energy diagonals above the S11 UNSD own use + losses share of output by more than 1 point and 0.1 bn '
            '(the fit moves a capped cell with its column\'s priced rows; report: ch.17A holds no own-use target, the cap is applied to the prior; QA review E-04)', 'report', len(ov), '', True, 'own_use_cap', '; '.join(ov)[:1500])
    # round 3 final QA 2 item 3: the crude-burning power columns hold their S11 crude, gas and pet values (dom + imp, basic;
    # import proportionality moves value between domestic and imported, never the cell total)
    PC = pd.DataFrame(power_rows, columns=['region', 'good', 'kind', 's11_musd', 'held_musd', 'row_musd', 'status'])
    n_pc, d_pc, PCF = K.power_cells_held(io_f, PC, fitted)
    S.check('S13-Hpowercell', 'Power fuel cells (round 3, final QA 2 item 3; choice power_fuel_cells; GTAP 12 ch.12 §12.4, ch.17A): in every '
            'fitted region whose power column holds its S11 fuels (choice power_fuel_cells: every region from power_fuels_s11, QA review D-06; or the crude burners), the fitted coal, crude, gas and pet '
            'purchases of the power column (domestic plus imported, basic) equal the held S11 values (1e-6 relative)',
            'hard' if V['power_fuel_cells'] in (M.POWER_FUEL_CELLS, M.POWER_FUEL_CELLS_ALL) else 'report', n_pc, 0, n_pc == 0, 'power_fuel_cells',
            d_pc or '; '.join(f'{x.region} {x.good} {bn(x.fitted_musd):.2f} (S11 {bn(x.s11_musd):.2f})' for x in PCF.itertuples()))
    S.write('power_cells_s13.csv', PCF.round(9))
    S.check('S13-Rpowerscaled', 'QA review F-08 (power_cells_scaled; logged departure): regions whose power column holds the S11 crude, gas and pet fuel '
            'values at a factor below 1 (the S11 mix kept); the power column sits below the S11 energy balance by that factor', 'report',
            len(power_scaled), 0, True, 'power_cells_scaled', '; '.join(f'{r_} {f_:g}' for r_, f_ in sorted(power_scaled)))
    # fix round S16 (QA review C-01): the held energy rows by user; the report compares the share of each row the extraction
    # columns (coa, oil, gas) buy on the fitted table with the io_s12 prior share (the QA measure: LBY electricity 0.01 -> 0.82)
    EU = pd.DataFrame(user_rows, columns=['region', 'good', 'kind', 'row_musd', 'held_musd', 'pool_musd', 'cells', 'pool_prior_share', 'scale',
                                          'capped_column', 'capped_musd', 'free_columns', 'pool_held_musd', 'pool_held_columns', 'ngl_subs'])
    S.write('energy_users_s13.csv', EU.round(9))
    # QA review of the C-01 fix: by region, the share of the held energy rows' money that the fit leaves free (refining and
    # power pool, columns freed by HOLD_COLUMN_MAX or the fallbacks: their rows count as free), and the fuel subsidy money above the rate cap
    fr = []
    for r_ in fitted:
        e_ = EU[EU['region'] == r_]
        tot = float(e_['row_musd'].sum())
        free = 1.0 if r_ in free_users or not tot else 1.0 - float(e_['held_musd'].sum()) / tot
        fr.append((free, r_))
    fr.sort(reverse=True)
    S.check('S13-Rusersmoney', 'Held energy rows (coa, oil, gas, pet): share of their money the fit leaves free by region (the refining and power '
            'pool, freed columns; a region on the free fit counts 1), top 25 and the median; fuel subsidy money above the rate cap by region (bn)', 'report',
            f'median {np.median([f_ for f_, _ in fr]):.3f}' if fr else '', '', True, 'energy_user_cells',
            ('; '.join(f'{r_} {f_:.2f}' for f_, r_ in fr[:25]) + ' | capped subsidy: '
             + '; '.join(f'{x["region"]} {x["commodity"]} {bn(x["capped_musd"]):.2f}' for x in sub_rows if x.get('capped_musd')))[:1500])
    ext = [c for c in ('coa', 'oil', 'gas') if c in sectors]
    rise = []
    for g in ('coa', 'oil', 'gas', 'pet', 'ely'):
        rows_ = [f'dom_{g}', f'imp_{g}']
        cols_ = list(sectors) + list(FD)
        a = io[io['row'].isin(rows_)].groupby('region')[cols_].sum()
        b = io_f[io_f['row'].isin(rows_)].groupby('region')[cols_].sum()
        sa = a[ext].sum(axis=1) / a.sum(axis=1).where(a.sum(axis=1) > 0)
        sb = b[ext].sum(axis=1) / b.sum(axis=1).where(b.sum(axis=1) > 0)
        d = (sb - sa.reindex(sb.index)).dropna()
        rise += [(r_, g, float(sa.get(r_, np.nan)), float(sb[r_])) for r_ in d[d > 0.10].index]
    S.check('S13-Rusersfree', 'Regions whose fit could not carry the held energy user cells and keep the free fit (flag ENERGY-USERS-FREE; QA review: listed, not silent)',
            'report', len(free_users), 0, True, 'energy_user_cells', ', '.join(sorted(free_users)))
    S.check('S13-Rusersheld', 'Regions that hold the energy user cells except in the listed activities or goods (flags ENERGY-USERS-PARTIAL: their own market rows bound with the cells held; ENERGY-USERS-GOODS)',
            'report', len(partial_users), 0, True, 'energy_user_cells', '; '.join(f'{r_}: {c_}' for r_, c_ in sorted(partial_users)))
    S.check('S13-Rextraction', 'Energy rows (coa, oil, gas, pet, ely; domestic plus imported) whose share bought by the extraction columns (coa, oil, gas) '
            'rises by more than 0.10 over the io_s12 prior (QA review C-01; report)', 'report', len(rise), 0, True, 'energy_user_cells',
            '; '.join(f'{r_} {g} {a_:.2f} -> {b_:.2f}' for r_, g, a_, b_ in sorted(rise, key=lambda x: x[2] - x[3])[:40]))
    PI = pd.DataFrame(pse_item_rows, columns=['region', 'input_row', 'listed_musd', 'value_musd', 'rate', 'basic_before', 'basic_after', 'part', 'netted_musd'])
    n_pi, d_pi = K.pse_items_booked(PI, {r: supd.get(r, {}).get('input', 0.0) for r in set(pse_items) | set(pse_rem)}, pse_items, fitted,
                                    remainder=pse_rem)
    S.check('S13-Hpseitem', 'PSE B1 items (fix round wG, config/s13/pse_input_items_2022.csv): every listed item of a fitted region is booked on its '
            'crp row in full (or scaled to the PSE input total), with a purchase on the row; where config/s13/pse_input_remainder_2022.csv names the '
            'region\'s B1 rows (round-3 QA item 9), the whole PSE input total is booked on the item rows, none on the other inputs', 'hard', n_pi, 0, n_pi == 0, 'pse_input_items',
            d_pi or '; '.join(f'{x.region} {x.input_row} {x.value_musd / 1e3:.1f} bn, cell rate {x.rate:.3f}' for x in PI.itertuples()))
    # round-3 QA item 3 (product_tax_totals): the general part of every column's product tax held in money, and every
    # region's net product tax against its prior (io_s12 TLS with the A1 move, less the fuel subsidies booked)
    PX = pd.DataFrame(ptax_rows, columns=['region', 'column', 'prior_tls_musd', 'general_target_musd', 'general_effective_musd', 'general_free_fit_musd', 'general_musd',
                                          'general_scale', 'tls_musd', 'held', 'passes', 'unheld'])
    held_pt = V['product_tax_totals'] == M.PTAX_HOLD
    fuel_reg = {}
    for x in sub_rows:
        if x['status'] == 'booked' and x['region'] in fitted and np.isfinite(x['booked_fitted_musd']):
            fuel_reg[x['region']] = fuel_reg.get(x['region'], 0.0) + float(x['booked_fitted_musd'])
    PXR = K.product_tax_by_region(PX, fuel_reg)
    # v6.1 item 4 (s13 choice ely_output_national_accounts; review §43): the fitted power output and factor VA against the
    # 2022 national-accounts levels (share of GVA or GDP, as listed, times S02 GDP); hard when on: the held measure within
    # ELY_NA_TOL of NA (VA; output for the _output_ value where a row gives one). With the implied price per MWh of S11 domestic
    # sales and the booked ely subsidy against the S11 (IEA) amount
    na_rows = []
    if ely_na:
        na_tab = pd.read_csv(C.ELY_NA_PATH).set_index('region')
        e11 = evs[evs['commodity'] == 'ely'].set_index('region')
        for r_ in sorted(x for x in ely_na if x in fitted):
            b_ = io_f[io_f['region'] == r_].set_index('row')['ely']
            va_ = float(b_[[k for k in b_.index if k.startswith('EVFP_')]].sum())
            g_ = float(mt.loc[r_, 'GDP_musd'])
            o_ = float(outf.get(r_, 0.0))
            nv_ = float(na_tab.loc[r_, 'na_va_share']) * g_
            no_ = float(na_tab.loc[r_, 'na_output_share']) * g_ if pd.notna(na_tab.loc[r_, 'na_output_share']) else np.nan
            by_out = V['ely_output_national_accounts'] == C.ELY_NA_OUT and np.isfinite(no_)
            gap_ = (o_ / no_ - 1.0) if by_out else (va_ / nv_ - 1.0)
            twh_ = float(e11.loc[r_, 'domestic_sales']) if r_ in e11.index else np.nan
            sub_ = [x for x in sub_rows if x['region'] == r_ and x['commodity'] == 'ely' and x['status'] == 'booked']
            na_rows.append(dict(region=r_, target=ely_na[r_], out=o_, va=va_, na_va=nv_, na_out=no_, denom=na_tab.loc[r_, 'na_denominator'],
                                held='output' if by_out else 'va', gap=gap_, usd_mwh=o_ / twh_ if twh_ > 0 else np.nan,
                                booked=sum(float(x['booked_fitted_musd']) for x in sub_ if np.isfinite(x['booked_fitted_musd'])),
                                s11_sub=sum(float(x['s11_subsidy_musd']) for x in sub_)))
    n_na = sum(1 for x in na_rows if not abs(x['gap']) <= C.ELY_NA_TOL)
    S.check('S13-Hlyna', 'v6.1 item 4 (s13 choice ely_output_national_accounts ' + V['ely_output_national_accounts'] + '; our test, not in the '
            'GTAP text): in the regions of ely_national_accounts_2022.csv the ely hold is the output sized to the 2022 national-accounts '
            f'power VA (or output) share of GVA or GDP times S02 GDP; the held measure within {C.ELY_NA_TOL:.0%} of NA after the fit; '
            'output, factor VA, implied USD/MWh of S11 domestic sales, booked ely subsidy against the S11 (IEA) amount (USD bn)',
            'hard' if ely_na else 'report', n_na, 0, n_na == 0, 'ely_output_national_accounts',
            '; '.join(f'{x["region"]} ({x["held"]} held, NA share of {x["denom"]}) target {x["target"] / 1e3:.2f} fitted {x["out"] / 1e3:.2f} '
                      f'(NA {x["na_out"] / 1e3:.2f}), VA {x["va"] / 1e3:.2f} (NA {x["na_va"] / 1e3:.2f}), gap {x["gap"]:+.1%}, '
                      f'{x["usd_mwh"]:.0f} USD/MWh, ely subsidy booked {x["booked"] / 1e3:.2f} of {x["s11_sub"] / 1e3:.2f}'
                      for x in na_rows) or 'off')
    # round-3 final QA item 4: factor income above GDP only by the product subsidies booked from their sources
    # 7 Dec 2026: the IEA subsidy is booked net of the NEERS subsidy on its row (fuel_subsidy_neer_overlap), and that NEERS part sits in
    # the energy-tax cells (negative TLS), so it counts as a booked subsidy here too (io_s12 basis; TKM 2024: 1.1 bn from the KAZ fill)
    fuel_fac = dict(fuel_reg)
    if V['fuel_subsidy_neer_overlap'] == 'iea_subsidy_net_of_the_neer_subsidy_on_the_row':
        for x in sub_rows:
            if x['status'] == 'booked' and x['region'] in fitted and np.isfinite(x.get('neer_subsidy_musd', np.nan)):
                fuel_fac[x['region']] = fuel_fac.get(x['region'], 0.0) + max(-float(x['neer_subsidy_musd']), 0.0)
    # 8 Dec 2026: a region with no IEA row can still carry a net energy-tax subsidy in its energy-tax cells (the NEERS
    # subsidy or a pool fill, e.g. BTN ely -33% on 0.75 bn of domestic sales once the ely floor holds exports plus S11
    # domestic sales). That money is a booked product subsidy too (GTAP: GDP = factor income + net taxes), counted once:
    # the larger of the NEERS part already added and the net negative energy-tax money on the fitted flows
    for x in PXR.itertuples():
        if x.region in fitted and np.isfinite(x.energy_fitted_musd) and x.energy_fitted_musd < 0:
            base_ = fuel_reg.get(x.region, 0.0)
            fuel_fac[x.region] = base_ + max(fuel_fac.get(x.region, 0.0) - base_, -float(x.energy_fitted_musd))
    n_fg, d_fg, FG = K.factor_income_gdp(io_f, sectors, mt['GDP_musd'].to_dict(), fuel_fac)
    top_fg = FG.sort_values('factor_income_over_gdp', ascending=False).head(10)
    S.check('S13-Hfacgdp', 'Factor income above GDP only by the booked product subsidies (round-3 final QA item 4): in every region factor income '
            '(EVFP) less GDP is at most the fuel subsidies in the fitted table (B15) plus the PSE input support plus the output subsidies (negative '
            f'PTAX), within max({K.FACGDP_REL:g} of GDP, {K.FACGDP_MUSD:g} USD m)', 'hard', n_fg, 0, n_fg == 0, 'electricity_subsidy_money',
            d_fg or f'{len(FG)} regions; {int((FG["excess_musd"] > 0).sum())} with factor income above GDP; highest: '
            + '; '.join(f'{x.region} {x.factor_income_over_gdp:.3f} (excess {bn(x.excess_musd):.1f} bn, subsidies {bn(x.booked_subsidy_musd):.1f} bn)'
                        for x in top_fg.itertuples()))
    if held_pt:
        n_px, d_px = K.product_tax_held(PX)
        hp = PX[PX['held'].astype(bool) & (PX['general_target_musd'].abs() > 1.0)]
        sc = hp['general_scale']
        cl = PX[PX['unheld'].fillna('').astype(str) != '']
        S.check('S13-Hptaxheld', 'Product-tax money held by column (round-3 QA item 3, product_tax_totals; GTAP 12 ch.8 Appendix A, ch.15): in every '
                'purchaser column the general part of the product tax (cell rates less the energy-tax rates) on the fitted purchases equals its money on '
                f'the io_s12 flows, plus its share of what the region\'s columns at the scale bound ({M.PTAX_SCALE_BOUND:g}x) cannot carry (relative '
                f'{K.PTAX_COLUMN_TOL:g}); the cell pattern is kept and scaled by one factor per column', 'hard', n_px, 0, n_px == 0,
                'product_tax_totals', d_px or (f'{len(PX)} columns; general part {bn(PX["general_musd"].sum()):.1f} bn (free fit '
                                              f'{bn((PX["general_free_fit_musd"] - PX["general_target_musd"]).sum()):+.1f} bn off it); scale on the general '
                                              f'rates median {sc.median():.4f}, range {sc.min():.3f} to {sc.max():.3f}; passes up to {int(PX["passes"].max())}; '
                                              f'{len(cl)} columns at the bound, {bn((cl["general_target_musd"] - cl["general_musd"]).sum()):+.2f} bn carried by '
                                              'their regions\' other columns: ' + '; '.join(f'{x.region} {x.column} {x.general_target_musd:.0f}->{x.general_musd:.0f}'
                                                                                        for x in cl.reindex((cl['general_target_musd'] - cl['general_musd']).abs()
                                                                                                            .sort_values(ascending=False).index).head(12).itertuples())
                                              if len(PX) else 'no column'))
        n_pr, d_pr = K.product_tax_region(PX, dropped=ptax_drop)
        S.check('S13-Hptaxregion', 'Product-tax money held by region (round-3 QA item 3, product_tax_totals): every region\'s general product-tax money '
                f'(all purchaser columns, those at the scale bound included) on the fitted purchases equals its target (io_s12 money, or the G114 money of '
                f'product_tax_source) less what no column can carry within the {M.PTAX_SCALE_BOUND:g}x bound, the region fallback included (dropped and '
                f'ledgered as PTAX-DROPPED, round-3 final QA2 item 4; relative {K.PTAX_COLUMN_TOL:g})',
                'hard', n_pr, 0, n_pr == 0, 'product_tax_totals',
                d_pr or (f'{PXR["region"].nunique()} regions; general part {bn(PXR["general_fitted_musd"].sum()):.1f} bn of a target '
                         f'{bn(PXR["general_io12_musd"].sum()):.1f} bn; dropped {bn(sum(ptax_drop.values())):.2f} bn net, '
                         f'{bn(sum(abs(v) for v in ptax_drop.values())):.2f} bn gross in {sum(1 for v in ptax_drop.values() if v)} regions: '
                         + '; '.join(f'{r} {v:+.1f} m' for r, v in sorted(ptax_drop.items(), key=lambda kv: -abs(kv[1])) if v)))
    flag = PXR[PXR['gap_rel'].abs() > K.PTAX_QA_FLAG]
    top = PXR.reindex(PXR['gap_musd'].abs().sort_values(ascending=False).index).head(15)
    S.check('S13-Rptaxprior', 'Net product tax by region (TLS of firms, households, government and investment) against the round-3 QA prior: io_s12 TLS '
            'with the A1 energy move, less the fuel subsidies booked (USD bn; regions more than 5% off). With the general part held, the gap is the '
            'energy-tax part: the held GTAP ad valorem energy rates (ch.12 §12.4.4) on the fitted energy purchases (S11 values) instead of the io_s12 '
            'energy flows', 'report', f'{len(flag)} regions above 5%', '', True, 'product_tax_totals',
            f'world fitted {bn(PXR["fitted_musd"].sum()):.1f} bn vs prior {bn(PXR["prior_musd"].sum()):.1f} bn; energy part on io_s12 flows '
            f'{bn(PXR["energy_io12_musd"].sum()):.1f} bn, on fitted flows {bn(PXR["energy_fitted_musd"].sum()):.1f} bn; '
            + '; '.join(f'{x.region} {bn(x.gap_musd):+.2f} ({x.gap_rel:+.1%}; energy {bn(x.energy_io12_musd):.1f}->{bn(x.energy_fitted_musd):.1f})'
                        for x in top.itertuples()))
    PSX = pd.DataFrame(ptax_src_rows, columns=['region', 'mode', 'g114_pct_gdp', 'g114_musd', 'cover', 'sectors', 'members_missing', 'donors',
                                               'energy_excise_musd', 'donor_general_musd', 'general_target_musd', 'general_factor',
                                               'general_fitted_musd', 'dropped_musd', 'unsourced_cells', 'unsourced_musd', 'negative_general_cells',
                                               'household_general_rate', 'excise_cap_factor', 'energy_excise_before_cap_musd', 'p_rate_max',
                                               'g_rate_max', 'note'])
    # beta v4 G15 (QA review A6): where the energy excise on the io_s12 flows exceeds the region's G114 product-tax total, the
    # general product tax is set to 0 with no message (ptax_source.scale_general_to_total); listed here, and flagged
    ex_over = PSX[(PSX['mode'] == 'g114') & (PSX['energy_excise_musd'] > PSX['g114_musd'] + 1e-6)]
    for x in ex_over.itertuples():
        S.flag('PTAX-EXCISE-ABOVE-G114', x.region, f'energy excise {x.energy_excise_musd:.1f} USD m on the io_s12 flows exceeds G114 '
               f'{x.g114_musd:.1f} USD m: general product tax set to 0 (the S10 excise is a proxy fill; source or cap it: we)',
               rule='product_tax_source')
    S.check('S13-Rexcise', 'Beta v4 G15: representative-table regions whose energy excise exceeds their IMF GFS G114 product-tax total '
            '(their general product tax is set to 0)', 'report', len(ex_over), 0, True, 'product_tax_source',
            '; '.join(f'{x.region} excise {x.energy_excise_musd:.0f} vs G114 {x.g114_musd:.0f} USD m' for x in ex_over.itertuples()) or 'none')
    # beta v4 G15 (s13 choice excise_cap_g114): with the cap on, no representative-table region's energy excise exceeds G114
    cap_on = V.get('excise_cap_g114') == PS.EXCISE_CAP_G114
    capped = PSX[PSX['excise_cap_factor'].fillna(1.0) < 1.0] if len(PSX) else PSX
    for x in capped.itertuples():
        S.flag('PTAX-EXCISE-CAPPED', x.region, f'energy excise {x.energy_excise_before_cap_musd:.1f} USD m on the io_s12 flows scaled by '
               f'{x.excise_cap_factor:.3f} to the IMF GFS G114 total {x.g114_musd:.1f} USD m (beta v4 G15)', rule='excise_cap_g114')
    S.check('S13-Hexcise', 'Beta v4 G15 (excise_cap_g114): every representative-table region\'s energy excise on the io_s12 flows is at most its '
            'IMF GFS G114 product-tax total (hard when the cap is on)', 'hard' if cap_on else 'report', len(ex_over), 0,
            len(ex_over) == 0 or not cap_on, 'excise_cap_g114',
            '; '.join(f'{x.region} {x.energy_excise_before_cap_musd:.0f} -> {x.energy_excise_musd:.0f} USD m (x{x.excise_cap_factor:.3f})'
                      for x in capped.itertuples()) or 'none capped')
    # beta v4 G14: a representative-table region's non-energy household or government general rate above 100% is a donor artefact
    fd_hi = PSX[(PSX['p_rate_max'] > PS.FD_RATE_MAX) | (PSX['g_rate_max'] > PS.FD_RATE_MAX)] if len(PSX) else PSX
    S.check('S13-Hfdrate', f'Beta v4 G14: every representative-table region\'s general product-tax rate on households\' and government\'s '
            f'non-energy purchases (households\' fbt excise left out) is at most {PS.FD_RATE_MAX:.0%}', 'hard', len(fd_hi), 0, len(fd_hi) == 0,
            'vat_final_demand', '; '.join(f'{x.region} p {x.p_rate_max:.2f} g {x.g_rate_max:.2f}' for x in fd_hi.itertuples()) or
            f'max p {PSX["p_rate_max"].max():.3f}, g {PSX["g_rate_max"].max():.3f}' if len(PSX) else 'none')
    if PSRC is not None:
        n_ps, d_ps = K.product_tax_source(PSRC, PSX, fitted, money_held=held_pt)
        g = PSX[PSX['mode'] == 'g114']
        S.check('S13-Hptaxsource', 'Representative-table regions take their product-tax money from tax statistics (round-3 final QA2 item 1, '
                'product_tax_source; GTAP 12 ch.8 Appendix A, ch.9D, ch.15): every S05 donor region has a source; where the 2022 IMF GFS G114 '
                f'covers it (members with a value at least {PS.G114_COVER_MIN:.0%} of GDP) its general product-tax money '
                + ('on the fitted purchases equals G114 x S02 GDP less the energy excise on the io_s12 flows (less what the bound drops)' if held_pt else
                   'on the io_s12 flows (the prior) equals G114 x S02 GDP less the energy excise, and the fit holds the rates (product_tax_totals, ch.17A item 4)')
                + '; elsewhere its rates are held',
                'hard', n_ps, 0, n_ps == 0, 'product_tax_source',
                d_ps or (f'{len(PSRC)} donor regions: {len(g)} at G114, {int((PSRC["mode"] == "rates").sum())} rates held '
                         f'({" ".join(PSRC.loc[PSRC["mode"] == "rates", "region"])}); general money {bn(g["donor_general_musd"].sum()):.1f} bn '
                         f'(donor pattern) -> {bn(g["general_fitted_musd"].sum()):.1f} bn; '
                         + '; '.join(f'{x.region} {x.donor_general_musd:.0f}->{x.general_fitted_musd:.0f} m (G114 {x.g114_pct_gdp:.2f}% GDP)'
                                     for x in g.reindex((g['donor_general_musd'] - g['general_fitted_musd']).abs().sort_values(ascending=False).index).head(12).itertuples())))
        ng = PSX[PSX['negative_general_cells'] > 0]
        S.check('S13-Hdonorsub', 'No representative-table region keeps a donor subsidy: the negative general product-tax rates of the donor '
                'pattern have no source for the region and are set to 0 (ptax_source.zero_unsourced_general; GTAP 12 ch.11A, 11C: a subsidy '
                'from a cited source; the ch.12 energy-tax rates and the OECD PSE input support are booked apart)', 'hard', len(ng), 0, ng.empty,
                'product_tax_source', '; '.join(f'{x.region} {x.negative_general_cells}' for x in ng.itertuples())
                or (f'{int(PSX["unsourced_cells"].sum())} cells in {int((PSX["unsourced_cells"] > 0).sum())} regions set to 0 '
                    f'({bn(PSX["unsourced_musd"].sum()):.2f} bn of donor subsidies)'))
        nv = PSX[PSX['region'].isin(PS.NO_VAT_2022)]
        hi = nv[nv['household_general_rate'] > PS.NO_VAT_RATE_MAX]
        S.check('S13-Rnovat', f'Household general product-tax rate (general money over basic purchases) in the regions without a VAT or general sales '
                f'tax in 2022 ({" ".join(PS.NO_VAT_2022)}) below {PS.NO_VAT_RATE_MAX:.0%} (round-3 final QA2 item 1; report: a region without a '
                '2022 G114 keeps its donor rates)', 'report', len(hi), 0, True, 'product_tax_source',
                '; '.join(f'{x.region} {x.household_general_rate:.3f} ({x.mode})' for x in nv.itertuples()))
    if vatd and vat_rows:      # an analysis subset may hold no VAT state
        VT = pd.DataFrame(vat_rows)
        ne_ = [c for c in sectors if c not in PS.NON_ENERGY_EXCLUDED]
        hh = []
        for x in VT.itertuples():
            b = io13[io13['region'] == x.region].set_index('row')
            rt = cells[(cells['region'] == x.region) & (cells['column'] == 'p')].set_index('commodity')['tls_rate'].reindex(ne_).fillna(0.0)
            d = b.loc[[f'dom_{c}' for c in ne_], 'p'].to_numpy(float) if len(b) else np.zeros(len(ne_))
            hh.append(float(1.0 + (rt.to_numpy() * d).sum() / d.sum()) if d.sum() > 0 else np.nan)
        VT['household_non_energy_dom_power'] = hh
        S.write('vat_final_demand_s13.csv', VT.round(9))
        # beta v4 G14: the VAT rate on final demand is at most the statutory rate
        over = VT[(VT['p_rate_max'] > VT['statutory_rate'] + 1e-9) | (VT['g_rate_max'] > VT['statutory_rate'] + 1e-9)]
        S.check('S13-Hvatcap', 'Beta v4 G14: in every VAT state of vat_final_demand_2022.csv the general rate on households\' and government\'s '
                'non-energy purchases (households\' fbt excise left out) is at most the statutory VAT rate', 'hard', len(over), 0, len(over) == 0,
                'vat_final_demand', '; '.join(f'{x.region} p {x.p_rate_max:.3f} g {x.g_rate_max:.3f} vs {x.statutory_rate:.2f}' for x in
                                              (over if len(over) else VT).itertuples()))
        S.check('S13-Rvat', 'QA review C-09 (vat_final_demand): GCC VAT states\' VAT on households and government at the IMF GFS money (G114 less excises '
                'G1142, times S02 GDP, less the energy excise), firms deducting input VAT; the excises on households\' fbt (VAT rate; household '
                'non-energy power on domestic goods after the fit)', 'report', len(VT), '', True, 'vat_final_demand',
                '; '.join(f'{x.region} VAT {x.vat_musd / 1e3:.1f} bn at {x.vat_rate:.3f}, excise {x.excise_musd / 1e3:.2f} bn, firms {x.firms_general_musd / 1e3:+.1f} bn, '
                          f'household power {x.household_non_energy_dom_power:.3f}' for x in VT.itertuples()))
    # beta v4 G4 (QA review D N3): households as employers above 5% of household spending (the ZAF ICIO T column copied to donors)
    hhe_sh = []
    if len(io13):
        for reg_, b in io13.groupby('region'):
            b = b.set_index('row')
            hb = sum(float(b.loc[x, 'p']) for x in ('dom_hhe', 'imp_hhe') if x in b.index)
            tot = float(b.loc[[x for x in b.index if x.startswith(('dom_', 'imp_'))], 'p'].sum())
            if tot > 0 and hb / tot > K.HHE_SHARE_MAX:
                hhe_sh.append((reg_, hb / tot))
    S.check('S13-Rhhe', f'Beta v4 G4: regions whose households spend more than {K.HHE_SHARE_MAX:.0%} of their basic purchases on hhe (activities of '
            'households as employers)', 'report', len(hhe_sh), 0, True, 'household_employers_va (S03)',
            '; '.join(f'{r_} {v_:.1%}' for r_, v_ in sorted(hhe_sh, key=lambda t: -t[1])) or 'none')
    placed = pd.DataFrame(placed_rows, columns=['region', 'column', 'how', 'factor', 'tls_musd', 'total_musd'])
    if len(placed):
        nc = int(placed['how'].str.startswith('energy part capped').sum())
        nf = int(placed['how'].str.startswith('general rate').sum())
        S.flag('ENERGY-TAX-PLACED', 'TLS', f"{nc} columns had their energy rates scaled to fit the io_s12 column TLS; {nf} columns had the general rate "
               'set to min(IO rate, 0) because the energy excise exceeds the IO column tax (tax_cells_s13.csv.gz, energy_tax_placed_s13.csv).', rule=V['tax_rates'])
    mv = placed[placed['how'].str.startswith('column product-tax total moved')]
    mvr = (mv['total_musd'] - mv['tls_musd']).groupby(mv['region']).sum().sort_values(key=abs, ascending=False) if len(mv) else pd.Series(dtype=float)
    S.check('S13-Rtaxmove', 'Fix list A1: net product taxes at the prior less io_s12 TLS, by region (USD bn; the energy rates are held, so a column total '
            'moves where the excise exceeds the IO column tax; GDP is held by the C, G and I targets, so value added moves the other way in the fit, ch.17A)',
            'report', f'{bn(mvr.sum()):.2f} bn in {len(mvr)} regions', '', True, V['tax_rates'],
            '; '.join(f'{k} {bn(v):+.2f}' for k, v in mvr.head(40).items()))
    PT = pd.DataFrame(pt_rows, columns=['region', 'c_vat', 'excise_musd', 'excise_rate', 'energy_excise_musd', 'columns', 'capped_columns',
                                        'uniform_musd', 'ras_iter', 'ras_gap', 'controlled', 'source_rates', 'source_level', 'hh_capped', 'base_capped', 'base_scale',
                                        'hh_general_rate', 'hh_vat_seed_rate', 'hh_vat_ratio', 'excise_scale_p', 'firm_capped', 'firm_cap_dropped_musd'])
    # stress test A6 (TX-03): households' general rate on non-energy goods (fbt, rle left out) against the statutory VAT schedule
    low_ = PT[PT['hh_vat_ratio'] < M.HH_VAT_LOW].sort_values('hh_vat_ratio') if len(PT) else PT
    S.check('S13-Rhhvat', f'Stress test A6 (TX-03; GTAP 12 ch.8, VAT falls on final users): regions whose households\' general product-tax rate on '
            f'non-energy goods (fbt and rle left out) is below {M.HH_VAT_LOW:.0%} of the VAT seed rate the GRS VAT revenue implies on the S10 '
            'layer (report: after the A6 share rule a low ratio comes from an IO household TLS column below the GRS VAT, cause b of TX-03, '
            'which the FIT holds as GTAP holds the source table)', 'report', len(low_), 0, True,
            V.get('excise_vat_share', ''), '; '.join(f'{x.region} {x.hh_general_rate:.3f} vs {x.hh_vat_seed_rate:.3f} (excise x{x.excise_scale_p:.2f})'
                                                     for x in low_.head(30).itertuples()))
    if V['non_energy_rates'] != 'one_general_rate_per_column':
        hh = cells[cells['column'] == 'p'].set_index(['region', 'commodity'])['tls_rate']
        big = [r for r in ('USA', 'CHN', 'JPN', 'DEU', 'GBR', 'FRA', 'IND', 'ITA', 'BRA', 'CAN') if r in set(PT['region'])]
        S.check('S13-Rptpattern', 'QA round 2 P1 (non_energy_rates): columns whose general part is placed on the commodities by the S10 VAT and excise '
                'layers (column totals unchanged), the Eurostat RAS gap, and household rates on fbt, tal, rle and hea in the large economies', 'report',
                f"{int(PT['columns'].sum())} columns in {len(PT)} regions; {int(PT['controlled'].sum())} with a Eurostat control, largest RAS gap "
                f"{PT['ras_gap'].max() if len(PT) else 0:.2e}", '', True, V['non_energy_rates'],
                '; '.join(f"{r} " + ' '.join(f"{c} {hh.get((r, c), 0.0):.3f}" for c in ('fbt', 'tal', 'rle', 'hea')) for r in big))
    PG = pd.DataFrame(pt_grp_rows, columns=['region', 'group', 'source_rate', 'basis', 'source_level', 'prior_base_musd', 'prior_rate',
                                            'fitted_base_musd', 'fitted_musd', 'fitted_rate', 'source_x_fitted_base_musd', 'fitted_over_source',
                                            'household_rate', 'household_rate_max', 'hh_ceiling', 'eurostat_tax_meur', 'eurostat_du_meur', 'geo', 'year'])
    if V['non_energy_rates'] == C.NON_ENERGY_SOURCE_RATES:
        # deep QA bug 1: households' general rate in the Eurostat source-rate regions. Hard: no non-energy row other than fbt
        # (alcohol and tobacco excise) above 100%, i.e. a tax above the basic value (NLD tal was 156%). The source ceiling
        # D21X31 / P3_S14 (the rate households would pay if they bore the group's whole product tax) is reported next to it.
        src_regs = set(PT.loc[PT['source_rates'].fillna(False).astype(bool), 'region'])
        hx = cells[(cells['column'] == 'p') & cells['region'].isin(src_regs) & ~cells['commodity'].isin(PS.NON_ENERGY_EXCLUDED + (PS.VAT_EXCISE_ROW,))]
        hx = hx[hx['tls_rate'] > M.HH_RATE_MAX + 1e-6]
        S.check('S13-Hptaxhh', f'Deep QA bug 1 (non_energy_rates source rates): in every region placed at Eurostat source rates, households\' '
                f'product-tax rate on every non-energy row other than fbt (excise) is at most {M.HH_RATE_MAX:.0%} of the basic value',
                'hard', len(hx), 0, len(hx) == 0, V['non_energy_rates'],
                '; '.join(f'{x.region} {x.commodity} {x.tls_rate:.3f}' for x in hx.itertuples()) or
                f'{len(src_regs)} regions; max {cells[(cells["column"] == "p") & cells["region"].isin(src_regs) & ~cells["commodity"].isin(PS.NON_ENERGY_EXCLUDED + (PS.VAT_EXCISE_ROW,))]["tls_rate"].max():.3f}')
        srcp = PT.loc[PT['source_rates'].fillna(False).astype(bool)].set_index('region')
        nop = PG[(PG['prior_rate'].abs() < 1e-12) & (PG['source_rate'] > 0)]                 # VAT-exempt seed: the layers place nothing
        big_dev = PG[(PG['fitted_base_musd'] > 100.0) & (PG['prior_rate'].abs() >= 1e-12)
                     & ((PG['fitted_over_source'] / PG['source_level'] - 1.0).abs() > 0.25)]
        S.check('S13-Rptaxgroups', 'Deep QA bug 1: general rate of each Eurostat commodity group against its source rate r_g = D21X31 / '
                '(TS_BP - P6) (product_tax_groups_s13.csv). The column totals stay, so group rates are lambda x r_g at the prior with one '
                'level factor lambda per region (a group whose base in our table is above phi x its Eurostat domestic use, phi = our base / '
                'Eurostat\'s over the region, is taxed at r_g on phi x that use only); listed: lambda, the groups whose households were capped at min(100%, 1.1 x D21X31 / P3_S14) '
                '(their revenue below lambda x r_g x base), the groups the VAT layers cannot tax (exempt seed: rate 0, source rate > 0), and '
                'the groups whose fitted rate moved more than 25% from lambda x r_g in the fit (household/firm mix)', 'report',
                f'{len(srcp)} regions; lambda {srcp["source_level"].min():.2f}-{srcp["source_level"].max():.2f} (median '
                f'{srcp["source_level"].median():.2f}); {int(srcp["hh_capped"].fillna("").str.split().str.len().sum())} groups capped; '
                f'{len(nop)} not placed; {len(big_dev)} moved >25%' if len(srcp) else 'none', '', True, V['non_energy_rates'],
                ('lambda: ' + ' '.join(f'{r} {v:.2f}' for r, v in srcp['source_level'].items()) + ' | households capped: ' +
                 '; '.join(f'{r} {v}' for r, v in srcp['hh_capped'].fillna('').items() if v) + ' | base above phi x Eurostat use: ' +
                 '; '.join(f'{r} {v}' for r, v in srcp['base_capped'].fillna('').items() if v) + ' | not placed: ' +
                 '; '.join(f'{x.region} {x.group} {x.source_rate:.3f}' for x in nop.itertuples()) + ' | moved: ' +
                 '; '.join(f'{x.region} {x.group} {x.fitted_rate:.3f} vs {x.source_level * x.source_rate:.3f}' for x in big_dev.itertuples()))[:8000])
    if tls_energy is not None:
        S.check('S13-Renergyrates', 'Fix list A1 (GTAP 12 ch.12 §12.4.4): energy rates converted from the S10 specific rates at the S11 basic prices; '
                'cells with no S11 price or base, and rates at or below -100% set to zero as unknown (ch.12 §12.3.3)', 'report',
                f'{len(tls_energy)} cells; {len(energy_notes)} notes', '', True, V['tax_rates'], '; '.join(energy_notes)[:1500])
        for note in energy_notes:
            S.flag('ENERGY-RATE-NOTE', 'TLS', note, rule=V['tax_rates'])
        rv = K.energy_revenue_compare(tls_energy, spec10, fitted=io13 if len(io13) else None)
        rvc = rv.groupby('commodity')[['implied_musd', 'fitted_musd', 'source_musd']].sum()
        S.check('S13-Renergyrev', 'Fix list A1, QA review F-04: energy taxes of the held ad valorem rates on the io_s12 basic flows and on the fitted flows, '
                'against the S10 source revenue, source regions (USD bn: io_s12 / fitted vs source)', 'report',
                '; '.join(f'{c} {bn(x.implied_musd):.1f} / {bn(x.fitted_musd):.1f} vs {bn(x.source_musd):.1f}' for c, x in rvc.iterrows()), '', True, V['tax_rates'],
                '; '.join(f'{x.region} {x.commodity} {bn(x.implied_musd):.2f} / {bn(x.fitted_musd):.2f} vs {bn(x.source_musd):.2f}' for x in
                          rv.assign(d=(rv['fitted_musd'] - rv['source_musd']).abs()).sort_values('d', ascending=False).head(30).itertuples()))
        if erev is not None:
            S.write('energy_tax_revenue_s13.csv', erev.round(9))
            S.check('S13-Renergyscale', f'QA review F-04 (energy_tax_revenue): source regions\' energy-tax rates scaled by row to the S10 revenue on the S11-valued rows '
                    f'before the fit (GTAP 12 ch.8 Appendix A; factor within [1/{M.ENERGY_REVENUE_BOUND:g}, {M.ENERGY_REVENUE_BOUND:g}]); rows at the bound or kept', 'report',
                    f'{len(erev)} rows; median factor {erev["scale"].median():.3f}; {len(erev_notes)} noted', '', True, 'energy_tax_revenue',
                    '; '.join(erev_notes)[:1500])
            # beta v4 dry run 3 (S16 2026-10-26): the hard test is the pre-fit identity GTAP 12 ch.8 Appendix A sets, the scaled rates
            # times the S11-valued row = the S10 source money (the P34 base error, BFA ely, shows here); after the fit ch.17A holds
            # the rates and the money follows the fitted flows, so the fitted money against the source is reported
            n_ep, d_ep = K.energy_revenue_prefit(erev, M.output_targets(V['energy_targets']))
            S.check('S13-Henergyrev', 'Beta v4 P34: every source region\'s energy row whose rates were scaled freely (not at the bound, not kept) on a held row '
                    'books its S10 source money on the S11-valued row before the fit (1e-6 relative; GTAP 12 ch.8 Appendix A)', 'hard', n_ep, 0, n_ep == 0,
                    'energy_tax_revenue', d_ep)
            n_er, d_er, nc_er = K.energy_revenue_held(rv, erev, M.output_targets(V['energy_targets']))
            S.check('S13-Renergyrevfit', 'Beta v4 P34 after the fit: freely scaled rows on held rows whose money on the fitted flows is more than 5% from the S10 '
                    'source (ch.17A holds the rates, so the money follows the fitted users; report)', 'report', n_er, 0, True,
                    'energy_tax_revenue', d_er or (f'{len(erev) - len(nc_er)} rows checked; not checked (at the bound, kept or not held): '
                                                   + '; '.join(f'{x.region} {x.commodity}' for x in nc_er.head(40).itertuples())))
        lp = K.low_power_energy(cells)
        S.check('S13-Rlowpower', 'Beta v4 P34: energy cells with a price power (1 + net product-tax rate) below 0.5', 'report', len(lp), 0, True, V['tax_rates'],
                '; '.join(f'{x.region} {x.commodity}>{x.column} {1.0 + x.tls_rate:.3f}' for x in lp.head(40).itertuples()) or 'none')
    XR = pd.DataFrame(extreme_rows, columns=K.EXTREME_COLUMNS)
    xr = XR[XR['region'].isin(fitted)] if len(XR) else XR
    S.check('S13-Rextreme', f'GTAP 12 ch.17B (finding #12): cells whose net product-tax rate is at or above {K.EXTREME_TAX:.0%} or at or below {K.EXTREME_SUBSIDY:.0%}, and those on a fitted '
            f'basic flow below {K.SMALL_FLOW_MUSD} USD m. ch.17B adjusts firms\' purchases to remove very large subsidies on extremely small flows but states '
            'no threshold, so no trim is applied (report only; energy_tax_extremes_s13.csv)', 'report',
            f"{len(xr)} cells, {int((xr['basic_fit_musd'] < K.SMALL_FLOW_MUSD).sum()) if len(xr) else 0} on small flows", '', True, V['tax_rates'],
            '; '.join(f'{x.region} {x.row}>{x.column} {x.rate:+.2f} on {x.basic_fit_musd:.2f}' for x in xr.sort_values('rate', key=abs, ascending=False).head(40).itertuples())
            if len(xr) else 'none')
    e12 = fac12.groupby(['region', 'sector', 'factor'])['evfp'].sum().reset_index()
    e12['share'] = e12['evfp'] / e12.groupby(['region', 'sector'])['evfp'].transform('sum')
    keep = e12.groupby(['region', 'sector'])['evfp'].transform('sum') > 0
    n, det = K.factor_shares(io_f, sectors, e12[keep], world_sh,
                             refit=[d['region'] for d in own_lab_rows if np.isfinite(d['factor']) and d['factor'] != 1.0])
    S.check('S13-Hshares', 'Each factor\'s share of an activity\'s VA equals its S12 share (a new activity: the S12 world composition of its sector; in own_labour_refit regions land, natres, labour + capital and the labour mix)', 'hard', n, 0, n == 0, 'PLAN §3(i) constraint 9; eq. 17.27', det)
    n, det = K.signs(io_f, sectors, held_neg)
    S.check('S13-Hsign', 'Purchases, trade, output and factor payments are non-negative, except capital in held negative-VA cells (none while prior_without_va replaces them)', 'hard', n, 0, n == 0, 'PLAN §3(i) sign-preserving', det)
    n, det = K.structural_zeros(io_f, sectors, prior_zero)
    S.check('S13-Hzeros', 'No purchase is created where the prior (after cleaning and smears) is zero', 'hard', n, 0, n == 0, 'PLAN §3(i) structural zeros kept', det)
    n, det = K.no_plug_columns(io_f, sectors)
    S.check('S13-Hcolumns', 'io_s13 has the GTAP columns only: no stock, gap or slack column', 'hard', n, 0, n == 0, 'PLAN §3(i) no plugs', det)
    n, det = K.factors_match_io(fac13, io_f, sectors)
    S.check('S13-Hfactors', 'factors_s13 EVFP equals the io_s13 EVFP rows; EVFB = EVFP - ftax and EVOS = EVFB - itax', 'hard', n, 0, n == 0, 'ch.15', det)

    # report-only: fit report, ICIO gate, support, world consistency
    moves, gate = [], []
    agents = list(sectors) + list(FD)
    if V['gold_valuables'] == M.GOLD_VALUABLES:
        _gl = sorted(gold_rep.items(), key=lambda kv: -kv[1]['moved_musd'])
        _inv = {r_: float(mt.at[r_, 'I']) for r_ in gold_rep if r_ in mt.index}
        S.check('S13-Rgold', 'decided 9 Dec 2026 (option A; SNA P.53, GTAP 12 ch.8 T.7 valuables with changes in stocks): net gold '
                'imports (HS 7108) held in investment\'s imported nfm, at most the prior share of the import row on industries other '
                'than nfm; moved USD m and share of investment', 'report', len([1 for _r, g in _gl if g['moved_musd'] > 0]), 'n/a', True,
                'gold_valuables', f"{sum(g['moved_musd'] for _r, g in _gl) / 1e3:.1f} bn moved; " + '; '.join(
                    f"{r_} {g['moved_musd']:.0f} of {g['net_gold_musd']:.0f} ({g['moved_musd'] / _inv[r_]:.1%} of I)" if _inv.get(r_) else
                    f"{r_} {g['moved_musd']:.0f} of {g['net_gold_musd']:.0f}" for r_, g in _gl[:25]))
    if V['own_labour_refit'] == M.OWN_LABOUR_REFIT:
        OL = pd.DataFrame(own_lab_rows, columns=['region', 's12_share', 'fitted_before', 'after', 'factor'])
        S.write('own_labour_refit_s13.csv', OL.round(6))
        offl = OL[(OL['after'] - OL['s12_share']).abs() > 0.005]
        S.check('S13-Rownlabour', 'Stress test A15 (FA-05): in the regions whose S12 labour split meets their own UN SNA D1 total '
                '(donor_own_total), the fitted labour share of factor income is put back on the S12 labour share (own D1 total with the self-employed uplift and ILO cap) by one factor on every column\'s '
                'labour share, against capital (report: regions still more than 0.5 points off, where the columns hit the cap)', 'report',
                len(offl), 0, True, V['own_labour_refit'],
                '; '.join(f'{x.region} {x.fitted_before:.3f}->{x.after:.3f} (S12 {x.s12_share:.3f}, k {x.factor:.3f})'
                          for x in OL.reindex((OL['after'] - OL['fitted_before']).abs().sort_values(ascending=False).index).head(25).itertuples()))
    # Moves: cells that changed by more than MOVE_REL and are at least MOVE_MUSD. ICIO gate: for ICIO-measured regions,
    # total absolute change in intermediate cells over io_s12 intermediate use, split into the part from scaling each
    # column with its output and the part from changed cost shares.
    for reg in fitted:
        a = io[(io['region'] == reg)].set_index('row')
        b = io13[io13['region'] == reg].set_index('row')
        for prefix in ('dom', 'imp'):
            rows = [f'{prefix}_{c}' for c in sectors]
            A = a.loc[rows, agents].to_numpy(float)
            B = b.loc[rows, agents].to_numpy(float)
            for i, j in zip(*np.where((np.abs(B - A) > 0) & (np.maximum(np.abs(A), np.abs(B)) >= MOVE_MUSD))):
                rel = (B[i, j] - A[i, j]) / A[i, j] if A[i, j] != 0 else np.inf
                if abs(rel) > MOVE_REL:
                    moves.append(dict(region=reg, row=rows[i], column=agents[j], s12_musd=A[i, j], s13_musd=B[i, j], change_musd=B[i, j] - A[i, j], relative=rel))
        if R_.loc[reg, 'icio_measured'] == 'yes':
            rows = [f'dom_{c}' for c in sectors] + [f'imp_{c}' for c in sectors]
            A = a.loc[rows, sectors].to_numpy(float)
            B = b.loc[rows, sectors].to_numpy(float)
            o12, o13 = a.loc['OUT', sectors].to_numpy(float), b.loc['OUT', sectors].to_numpy(float)
            scale = np.where(o12 > 0, o13 / np.where(o12 > 0, o12, 1.0), 1.0)
            As = A * scale[None, :]            # the io_s12 cells scaled with their column's output
            gate.append(dict(region=reg, intermediate_s12_musd=A.sum(), abs_change_musd=np.abs(B - A).sum(), share=np.abs(B - A).sum() / A.sum(),
                             scale_part_musd=np.abs(As - A).sum(), composition_part_musd=np.abs(B - As).sum()))
    moves = pd.DataFrame(moves, columns=['region', 'row', 'column', 's12_musd', 's13_musd', 'change_musd', 'relative'])
    gate = pd.DataFrame(gate, columns=['region', 'intermediate_s12_musd', 'abs_change_musd', 'share', 'scale_part_musd', 'composition_part_musd'])
    over = gate[gate['share'] > ICIO_GATE].sort_values('share', ascending=False)
    S.check('S13-Ricio', f'ICIO economies: total absolute change in intermediate cells against io_s12, over io_s12 intermediate use (PLAN gate {ICIO_GATE:.0%}, report-only)',
            'report', f'{len(over)} of {len(gate)} above {ICIO_GATE:.0%}; median {gate["share"].median():.1%}' if len(gate) else 'no ICIO region fitted', 0, True,
            'icio_gate; PLAN §3(i) fit-report gates',
            (f'Of the total change {bn(gate["abs_change_musd"].sum()):.1f} bn, {bn(gate["scale_part_musd"].sum()):.1f} bn is the io_s12 cells scaled with '
             f'their column\'s output and {bn(gate["composition_part_musd"].sum()):.1f} bn the change in cost shares (the two parts need not add up). ' if len(gate) else '') +
            '; '.join(f'{x.region} {x.share:.1%}' for x in over.itertuples()))
    big = moves[moves['relative'].abs() > MOVE_REL]
    S.check('S13-Rmoves', f'Cells that moved more than {MOVE_REL:.0%} with a value of at least {MOVE_MUSD:.0f} USD million (fit report)', 'report',
            len(big), '', True, 'PLAN §3(i) outputs', f'total absolute change {bn(big["change_musd"].abs().sum()):.1f} bn')
    sr = pd.DataFrame(supp_rows)
    if len(sr):
        S.check('S13-Rsupport', 'Farm support booked as GTAP rates (USD bn at fitted values; S10 values in brackets)', 'report',
                f'input {bn(sr["pse_input_booked_musd"].sum()):.1f} ({bn(sr["pse_input_s10_musd"].sum()):.1f}); '
                f'output {bn(sr["pse_output_booked_musd"].sum()):.1f} ({bn(sr["pse_output_s10_musd"].sum()):.1f})', '', True, 'farm_support (decided 2026-10-23)',
                'Overlap with ICIO net product taxes on crp is not removed; see IMPROVEMENTS_LOG S13.')
    tw = trade.groupby('sector')[['XFOB', 'MCIF']].sum()
    S.check('S13-Rworld', 'World totals: exports FOB, imports CIF and VST (USD bn; FOB and CIF differ by margins)', 'report',
            f'FOB {bn(tw["XFOB"].sum()):.1f}; CIF {bn(tw["MCIF"].sum()):.1f}; VST {bn(trade["VST"].sum()):.1f}', '', True, 'PLAN §3(i) global pass')
    non_icio = mt.loc[[r for r in regs if R_.loc[r, 'icio_measured'] != 'yes'], 'GDP_musd'].sum()
    S.check('S13-Rrow', 'Non-ICIO regions: S02 GDP total (the ICIO ROW block is not imposed; GTAP has no ROW constraint)', 'report',
            f'{bn(non_icio):.1f} bn', '', True, 'row_block')
    S.check('S13-Rinfo', 'Total GTAP information I over fitted regions (USD million, eq. 17.4 unit weights)', 'report',
            f'{fit["information_musd"].sum():.1f}', '', True, 'objective')
    g12 = pd.DataFrame(io12_gap).sum() if io12_gap else pd.Series(dict(column=0.0, row=0.0))
    S.check('S13-Rio12gap', 'io_s12 is not exactly balanced: total absolute gap between output and column cost, and between output and row sales (absorbed by the fit; eq. 17.22 and 17.28)', 'report',
            f'columns {bn(g12["column"]):.1f} bn; rows {bn(g12["row"]):.1f} bn', '', True, 'S12 io_s12')
    # fix round wC (independent QA MEDIUM-3): own-use (diagonal) shares at agents' prices, prior against fit
    OU = pd.DataFrame(own_rows, columns=K.OWN_USE_COLUMNS)
    if held_own or own_hold_rows:
        n, det = K.own_use_held(own_rows)
        S.check('S13-Hownuse', f"Own-use shares (choice own_use_share = {V['own_use_share']}; own_use_cap second pass): in every held activity the own "
                'good\'s domestic plus imported purchases keep their prior share of the column at agents\' prices (1e-8; an analogue of GTAP\'s IEA '
                'energy use of the energy activities, ch.17A eq. 17.8-17.9)', 'hard', n, 0, n == 0, 'own_use_share; own_use_cap',
                det or f"{int(OU['held'].sum())} columns held; own use {bn(OU.loc[OU['held'], 'fitted_own_musd'].sum()):.1f} bn fitted, "
                       f"{bn(OU.loc[OU['held'], 'prior_own_musd'].sum()):.1f} bn prior (agents' prices)")
    om = K.own_use_moves(own_rows)
    S.check('S13-Rownuse', f'Own-use (diagonal) cells of {K.OWN_USE_REPORT_MUSD / 1000:.0f} bn or more whose share of the column moved by more than '
            f'{K.OWN_USE_REPORT_PP * 100:.0f} points, prior to fit at agents\' prices (GTAP\'s cross-entropy moves a diagonal only with '
            'the priced rows of its column; output is demand from others over 1 - diagonal coefficient; own_use_s13.csv; report)', 'report', len(om), '', True, 'own_use_share',
            '; '.join(f"{x['region']} {x['sector']} {x['prior_share']:.1%}>{x['fitted_share']:.1%} ({bn(x['prior_own_musd']):.1f}>{bn(x['fitted_own_musd']):.1f} bn)"
                      for x in om[:30]) or 'none')
    nf, vf = K.smear_fill(io_f, sectors, presmear_zero)
    S.check('S13-Rsmearfill', 'Purchase cells the smears create: cells that are zero in the prior before smearing and positive after the fit (count and USD bn)', 'report',
            f'{nf} cells; {bn(vf):.1f} bn', '', True, 'energy_smear')

    # Repository hygiene: no private file tracked in git, no key or password in the S13 code, config or outputs.
    tracked = subprocess.run(['git', '-C', BUILD, 'ls-files', '--full-name', ROOT.rsplit('/', 1)[0]], capture_output=True, text=True).stdout.split()
    priv = private_paths(tracked)
    S.check('S13-Hprivate', 'No private file (credentials, GTAP database values) is tracked in git (lib/private_files.py)', 'hard',
            len(priv), 0, not priv, 'repo_rules committed_data_rule', ' '.join(priv[:10]))
    sec = secret_scan([BUILD + '/s13_fit.py', BUILD + '/s13_fit', BUILD + '/screens/s13_suite.py', C.CONFIG_DIR, S.out])
    S.check('S13-Hsecret', 'Key and password scan of the S13 code, config and outputs (count only)', 'hard', sec, 0, sec == 0, 'never commit credentials')

    # Population screens (screens/s13_suite.py): outlier tests across regions; a material unexplained hit fails the stage.
    # S13_PREV_OUTPUT may point to an earlier io_s13 for comparison.
    # ------------------------------------------------------------- screens
    prev_out = os.environ.get('S13_PREV_OUTPUT')
    ctx = dict(io13=io13, io12=io, sectors=sectors, mt=mt, fit=fit, gate=gate, moves=moves, status=pd.DataFrame(status_rows),
               smears=pd.DataFrame(smears), comps=comps, held_neg=held_neg, tout=tout,
               fuel={(x['region'], x['commodity']): x['booked_fitted_musd'] for x in sub_rows if x['status'] == 'booked'}, trade=trade, rates=rates, fac13=fac13,
               prev=pd.read_csv(prev_out + '/io_s13.csv.gz') if prev_out else None)
    try:
        # an analysis run (S13_ANALYSIS_*) writes its screen report inside its own stage folder, never to dataset/reviews
        if an_choices or an_regions:
            os.makedirs(S.dir + '/screens', exist_ok=True)
        scr = SCR.run(ctx, log=S.log, **({'report_dir': S.dir + '/screens'} if (an_choices or an_regions) else {}), explained=('benchmark', 'outlier') if V['screen_outliers'] == 'explanation_row_required' else ('benchmark',))
        S.check('S13-Hscreens', 'Population screens (SCREENS.md seven questions): no material unexplained hit', 'hard',
                scr['material_unexplained'], 0, scr['material_unexplained'] == 0, 'screen_materiality', scr['summary'])
    except Exception as e:   # a screen that raises fails the stage
        S.check('S13-Hscreens', 'Population screens ran', 'hard', repr(e)[:200], 'no exception', False, 'screen_materiality')
        raise

    # Outputs. Money is rounded to 6 decimals (USD 1), rates to 12.
    # ------------------------------------------------------------- outputs
    def gzcsv(name, df):
        """gzip with mtime 0, so two runs give the same bytes (the S11 pattern)."""
        with gzip.GzipFile(f'{S.out}/{name}', 'wb', mtime=0) as fh:
            fh.write(df.to_csv(index=False).encode())
        S.log(f'output {name}: {len(df)} rows')

    num = [c for c in io13.columns if c not in ('region', 'row')]
    out13 = io13.copy()
    out13[num] = out13[num].round(6)
    gzcsv('io_s13.csv.gz', out13)
    f13 = fac13.copy()
    for c in ('evfp', 'ftax', 'itax', 'fbep'):
        f13[c] = f13[c].round(6)
    # EVFB and EVOS from the rounded EVFP and taxes, so the identities hold in the file itself (a cell of a few
    # USD 0.1 rounded its EVFP up to 1e-6 and its EVFB down to 0: SRB msp 2024, S14-Hfactors, 9 Dec 2026)
    f13['evfb'] = (f13['evfp'] - f13['ftax']).round(6)
    f13['evos'] = (f13['evfb'] - f13['itax']).round(6)
    gzcsv('factors_s13.csv.gz', f13.sort_values(['region', 'sector', 'factor']).reset_index(drop=True))
    gzcsv('trade_s13.csv.gz', trade.round(6))
    S.write('macro_s13.csv', mt.reset_index().round(6))
    S.write('fit_report_s13.csv', fit.round(12))
    top = moves.assign(a=moves['relative'].abs()).sort_values(['a', 'change_musd'], ascending=False).drop(columns='a')
    S.write('fit_moves_s13.csv', top.round(6))
    S.write('fit_top_moves_s13.csv', pd.concat([g.head(TOP_MOVES) for _, g in top.groupby('region', sort=True)]).round(6) if len(top) else top)
    S.write('icio_gate_s13.csv', gate.round(9))
    S.write('smears_s13.csv', pd.DataFrame(smears, columns=['region', 'item', 'how', 'value_musd']).round(6))
    S.write('activity_status_s13.csv', pd.DataFrame(status_rows, columns=['region', 'sector', 'status']))
    # the energy output targets this fit used (S11 targets after the beta v4 P1 ely floor and P38): S14 rebuilds the held
    # trade from them (S14-Htravel, S14-Hmerge); full precision, not rounded
    S.write('energy_targets_s13.csv', pd.DataFrame([(r, c, v) for (r, c), v in sorted(tout.items())],
                                                   columns=['region', 'commodity', 'output_value']))
    S.write('tax_rates_s13.csv', rates.round(12))
    gzcsv('tax_cells_s13.csv.gz', cells.round(12))
    S.write('energy_tax_placed_s13.csv', placed.round(12))
    if V['non_energy_rates'] != 'one_general_rate_per_column':
        S.write('product_tax_pattern_s13.csv', PT.round(12))
    if V['non_energy_rates'] == C.NON_ENERGY_SOURCE_RATES:
        S.write('product_tax_groups_s13.csv', PG.round(9))
        S.write('product_tax_source_rates_s13.csv', pt_src.round(9))
    if tls_energy is not None:
        S.write('energy_tax_rates_s13.csv', tls_energy.round(12))
    S.write('energy_tax_extremes_s13.csv', xr.round(9) if len(xr) else pd.DataFrame(columns=K.EXTREME_COLUMNS))
    S.write('fuel_subsidies_s13.csv', pd.DataFrame(sub_rows, columns=['region', 'commodity', 's11_subsidy_musd', 'neer_subsidy_musd', 'to_book_musd', 'kind',
                                                                       'rho', 'basis', 'status', 'booked_prior_musd', 'booked_fitted_musd', 'money_held', 'capped_musd', 'capped_fit_musd']).round(9))
    S.write('fuel_subsidy_columns_s13.csv', pd.DataFrame(K.fuel_subsidy_columns(io13, sub_rows, sectors, sub_mask) if len(io13) else [],
                                                        columns=['region', 'commodity', 'column', 'rate', 'basic_musd', 'subsidy_musd']).round(9))
    S.write('support_s13.csv', sr.round(6))
    S.write('own_use_s13.csv', OU.round(9))
    S.write('own_use_caps_s13.csv', OC.round(9))
    S.write('own_use_held_s13.csv', OH.round(9))
    S.write('own_use_dropped_s13.csv', OD)
    S.write('pse_input_items_s13.csv', PI.round(9))
    S.write('product_tax_s13.csv', PX.round(9))
    S.write('product_tax_regions_s13.csv', PXR.round(9))
    if PSRC is not None:
        S.write('product_tax_source_s13.csv', PSX.round(9))
    S.write('factor_income_gdp_s13.csv', FG.round(9))
    S.write('travel_dropped_s13.csv', dropped.rename(columns={'exporter': 'host', 'importer': 'visitor', 'v': 'musd'}).round(9))
    # Marker file: these outputs carry tariff wedges derived from licensed TRAINS data.
    with open(S.out + '/RESTRICTED_SOURCES.md', 'w') as f:
        f.write('# Restricted sources\n\nio_s13.csv.gz and factors_s13.csv.gz carry the S10 tariff wedge (TRAINS-derived) through io_s12. '
                'Keep them out of any public release, as for S10 to S12.\n')
    if BASE_YEAR != 2022:   # 2024 port: no 2022 config table in force at another base year
        for old_, want_ in C.CARRIED:
            S.flag('CARRIED-2022', want_, f'{want_} does not exist yet; {old_} (2022 values) is used, pending the {BASE_YEAR} values')
        S.check('S13-Hcarried', f'2024 port: config tables carried from 2022 (no <table>_{BASE_YEAR}.csv)', 'hard', len(C.CARRIED), 0,
                not C.CARRIED, 'year_rule', ' '.join(o for o, _ in C.CARRIED) or 'none')
    S.finish()


if __name__ == '__main__':
    main()
