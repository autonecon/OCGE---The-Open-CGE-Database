"""S16 configuration, read strictly (the S15 pattern).

Every row of config/s16/s16_choices.csv must be a choice this code knows, with the value the code implements,
a decided_by and a decided_at; every choice the code knows must be in the file. The map suite
(config/s16/maps.csv), the sector schemes (config/s16/sector_schemes.csv) and the ledger rule list
(config/s16/ledger_rules.csv: every rule a stage ledger may carry, kind method or absorbed) must exist with their columns.
"""
# File overview: strict loader for the S16 configuration (config/s16/), the same pattern as s15_har/config.py.
# Returns the choices and the config tables to s16_final_checks.py; writes nothing. Any problem stops the stage.
#
# Put the shared lib/ folder on the path so lib/decider.py can be imported by its plain module name.
import os as _os
import sys as _sys
_LIB = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
if _LIB not in _sys.path:
    _sys.path.append(_LIB)
import decider as D  # noqa: E402  lib/decider.py: config rows with or without a decider column
import csv
import os

# BUILD is dataset/build; CONFIG_DIR its config/s16 folder.
BUILD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(BUILD, 'config', 's16')
# Variant helper (e.g. <stem>_v56.csv replaces the 2022 file); two import routes as in s15_har/config.py.
try:
    from lib.variant import vfile as _vfile  # v5.6 variant: <stem>_v56.csv replaces the 2022 file (lib/variant.py)
except ImportError:
    from variant import vfile as _vfile

CHOICES_PATH = os.path.join(CONFIG_DIR, 's16_choices.csv')
CHOICES_PATH = _vfile(CHOICES_PATH)
CHOICE_COLUMNS = ('choice', 'value', 'decided_by', 'decided_at', 'basis', 'gtap_status')
GTAP_STATUS = {'gtap', 'gtap_rule', 'not_in_gtap_text', 'departure_logged', 'n/a'}
# Config tables: key -> (file name in config/s16, required columns). maps.csv lists the map suite;
# sector_schemes.csv gives each sector's group under each scheme (one column per scheme); the exception and
# solver tables carry who decided each row and when.
TABLES = {
    'maps': ('maps.csv', ('map', 'kind', 'regions', 'schemes', 'tariff_shock', 'purpose')),
    'schemes': ('sector_schemes.csv', ('sector', 's7_smoke', 's6', 's4', 's7_nocrude', 's24')),
    'route_blocks': ('route_blocks.csv', ('good', 'src', 'dst', 'decided_by', 'decided_at', 'basis')),
    'ledger_rules': ('ledger_rules.csv', ('stage', 'rule', 'kind', 'note')),
    'gate_exceptions': ('map_gate_exceptions.csv', ('map', 'group', 'measure', 'limit', 'decided_by', 'decided_at', 'basis')),
    'map_exceptions': ('map_failure_exceptions.csv', ('map', 'error', 'decided_by', 'decided_at', 'basis')),
    'map_solver': ('map_solver.csv', ('map', 'solver', 'decided_by', 'decided_at', 'basis')),
}

# Choice values that switch on the release gates (beta v5 RG) and the beta v5 report checks (TC).
RELEASE_GATES = 'builder_explanations_before_2026_10_26_void_stale_waivers_fail_release_run_recorded_hard_at_release'
SCREEN_CUTOFF = '2026-10-26'      # beta v5 RG: explanations written before beta v3 and v4 (most on 23 Oct, before beta v2) are void
BETAV5_REPORTS = 'macro_bn_goods_services_sector_size_ama_power_price_energy_wedge_metal_exports_filled_and_blocked_routes_version_diff'
# Every choice the code implements and the values it accepts; the value in use is the one in s16_choices.csv.
CHOICES = {
    'check_table': ('plan_3k_full_table_on_s15_har',),
    'data_read': ('harpy_float32_read_back',),
    'stage_rollup': ('every_stamp_bound_chained_no_hard_fail',),
    'map_suite': ('closure_maps_isolating_maps_and_large_20', 'closure_maps_and_isolating_maps', 'smoke_and_isolating_maps'),
    'one_sided_pairs': ('scheme_ladder_pool_primary_fuels', 'upstream_fix_first'),
    'model_run_prep': ('in_memory_armington_swap',),
    'homogeneity': ('numeraire_x1.1_psave_against_package_e_psave',),
    'saving_share_maps': ('hard_on_each_map',),
    'neg_save': ('report_only',),
    'vdep_vs_i': ('report_only_carry_vdep',),
    'customs_collected': ('report_only_with_cause',),
    'gtap_benchmark': ('gtap10_shares_outside_git', 'not_run'),
    # beta v5 RG (decided 2026-10-27, package v2): at release (GTAP_RELEASE=1) builder screen explanations dated before the
    # cutoff are void, stale waivers fail, and S16-Hrelease records the release run; tools/release_gate.py reads them
    'release_gates': (RELEASE_GATES, 'off'),
    # beta v5 TC (decided 2026-10-27, package v2): the report checks of s16_final/betav5.py
    'betav5_report_checks': (BETAV5_REPORTS, 'off'),
}


# Subclass of SystemExit: a config error stops the stage with its message.
class ConfigError(SystemExit):
    pass


def load_choices(path=CHOICES_PATH):
    """Return {choice: row}. Raise ConfigError on any missing, unknown, mis-valued or unattributed row."""
    if not os.path.exists(path):
        raise ConfigError(f'{path} is missing')
    with open(path, newline='') as fh:
        rd = csv.DictReader(fh)
        if not D.header_ok(rd.fieldnames, CHOICE_COLUMNS):
            raise ConfigError(f'{path}: columns {rd.fieldnames} are not {CHOICE_COLUMNS}')
        rows = list(rd)
    # Collect every problem first and raise once, so the message lists all of them.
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
        if D.blank(r) or not r['decided_at'].strip():
            bad.append(f'{c}: decided_by or decided_at is blank')
        if r['gtap_status'] not in GTAP_STATUS:
            bad.append(f'{c}: gtap_status {r["gtap_status"]!r}')
    bad += [f'{c}: row missing' for c in CHOICES if c not in seen]
    if bad:
        raise ConfigError(f'{path}: ' + '; '.join(bad))
    return seen


# The map waivers are by base year (9 Dec 2026): a map that fails in one build only (AFG alone, 2024) is excepted in
# that build's <stem>_<year>.csv, so the same row does not go stale (S16-Hwaivers) in the builds where the map passes.
YEAR_TABLES = ('map_exceptions', 'gate_exceptions')


# Path of a config table; for the year tables a <stem>_<GTAP_BASE_YEAR>.csv file is used when it exists.
def table_path(key):
    p = os.path.join(CONFIG_DIR, TABLES[key][0])
    if key in YEAR_TABLES:
        stem, ext = os.path.splitext(p)
        yp = f"{stem}_{os.environ.get('GTAP_BASE_YEAR', '2022')}{ext}"
        if os.path.exists(yp):
            return yp
    return p


# Loads one config table (keep_default_na=False keeps blanks and 'NA' as text); missing, wrong columns or empty stops.
def load_table(key):
    import pandas as pd
    p = table_path(key)
    if not os.path.exists(p):
        raise ConfigError(f'{p} is missing')
    df = pd.read_csv(p, keep_default_na=False)
    if not D.header_ok(df.columns, TABLES[key][1]):
        raise ConfigError(f'{p}: columns {tuple(df.columns)} are not {TABLES[key][1]}')
    if df.empty:
        raise ConfigError(f'{p} is empty')
    return df
