# File: dataset/build/s14_assembly/config.py (stage S14, final assembly: the choices file reader).
# What it does: lists the S14 choices and the values the code implements, and reads
# config/s14/s14_choices.csv (or its v5.6 variant file) strictly.
# Reads: config/s14/s14_choices.csv. Returns: {choice: row} to s14_final_assembly.py.
# Switches: each two-value choice below is a switch; the stage driver reads the chosen value.
"""S14 configuration, read strictly (the S11 and S13 pattern).

Every row of config/s14/s14_choices.csv must be a choice this code knows, with the value the code
implements, a decided_by and a decided_at; every choice the code knows must be in the file. A config
table that is missing, empty or lacks a column stops the build. There is no fallback copy of any file.
"""
import os as _os
import sys as _sys
# Put dataset/build/lib on the import path, so lib/decider.py can be imported by name.
_LIB = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
if _LIB not in _sys.path:
    _sys.path.append(_LIB)
import decider as D  # noqa: E402  lib/decider.py: config rows with or without a decider column
import csv
import os

# BUILD: the dataset/build folder; CONFIG_DIR: its config/s14 folder.
BUILD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(BUILD, 'config', 's14')
# lib.variant when run from dataset/build, plain variant when only lib/ is on the path.
try:
    from lib.variant import vfile as _vfile  # v5.6 variant: <stem>_v56.csv replaces the 2022 file (lib/variant.py)
except ImportError:
    from variant import vfile as _vfile

CHOICES_PATH = os.path.join(CONFIG_DIR, 's14_choices.csv')
# Use the v5.6 variant file in place of the 2022 file when that variant is selected.
CHOICES_PATH = _vfile(CHOICES_PATH)
# The columns the choices file must have; gtap_status must be one of GTAP_STATUS.
CHOICE_COLUMNS = ('choice', 'value', 'decided_by', 'decided_at', 'basis', 'gtap_status')
GTAP_STATUS = {'gtap', 'gtap_rule', 'not_in_gtap_text', 'departure_logged', 'n/a'}

# choice -> the values this code implements (the first is the default; a choice with two values is a switch)
CHOICES = {
    'layout': ('gtapv7_31_headers_long_csv_nonzero_rows',),
    'trade_merge': ('bilateral_s10_goods_s11_energy_s09_services_and_travel_as_held_in_s13',),
    'vtwr': ('s08_goods_s11_energy_by_route',),
    'capital': ('s02_vkb_vdep_pop',),
    'save': ('gtap_residual_income_less_c_less_g_net_of_depreciation',),
    'purchaser_split': ('s13_cell_rates_dom_and_imp_same_remainder_holds_column_tax', 'one_tax_power_per_column_dom_and_imp_from_s13'),
    'make_matrix': ('diagonal_makb_output_maks_output_less_output_tax',),
    'rebalance': ('rounding_only_cif_vst_imports_output_and_output_tax_bound_1e-3_musd',),
    'negative_save': ('report_only_gtap_residual', 'hard_save_positive'),
    'saving_share_gate': ('report_carry_save_to_aggregation_maps', 'hard_per_region'),
    'vdep_gate': ('report_only_carry_vdep',),
    'precision': ('csv_12_significant_digits',),
    'small_trade': ('zero_vxsb_routes_and_vtwr_cells_below_1e-6_musd', 'keep_all'),
    'one_sided_seed': ('seed_1e-4_of_imports_cost_from_supplying_columns', 'none'),
    'capital_floor': ('seed_at_least_1e-5_musd_and_capital_at_least_1e-6_musd_or_half_of_va', 'off'),
    'natres_final': ('gtap_ch12a_target_elasticity_on_s14_data_labour_capital_pro_rata', 'as_s13_s12_prior_shares'),
}


# A SystemExit subclass, so a bad config stops the build with its message.
class ConfigError(SystemExit):
    pass


def load_choices(path=CHOICES_PATH):
    """Return {choice: row}. Raise ConfigError on any missing, unknown, mis-valued or unattributed row."""
    if not os.path.exists(path):
        raise ConfigError(f'{path} is missing')
    with open(path, newline='') as fh:
        rd = csv.DictReader(fh)
        # header_ok: the header matches once the *_by columns are set aside, so a file without decided_by passes
        # (lib/decider.py).
        if not D.header_ok(rd.fieldnames, CHOICE_COLUMNS):
            raise ConfigError(f'{path}: columns {rd.fieldnames} are not {CHOICE_COLUMNS}')
        rows = list(rd)
    seen, bad = {}, []
    for r in rows:
        c = r['choice']
        if c in seen:
            bad.append(f'{c}: duplicate row')
        seen[c] = r
        if c not in CHOICES:
            bad.append(f'{c}: not a choice this code knows')
            continue
        if r['value'] not in CHOICES[c]:
            bad.append(f'{c}: value {r["value"]!r} is not one of the implemented {CHOICES[c]}')
        # D.blank: true only when the file has a decided_by column and this row leaves it blank.
        if D.blank(r) or not r['decided_at'].strip():
            bad.append(f'{c}: decided_by or decided_at is blank')
        if r['gtap_status'] not in GTAP_STATUS:
            bad.append(f'{c}: gtap_status {r["gtap_status"]!r}')
    # Every known choice must have a row; all problems are reported together.
    bad += [f'{c}: row missing' for c in CHOICES if c not in seen]
    if bad:
        raise ConfigError(f'{path}: ' + '; '.join(bad))
    return seen
