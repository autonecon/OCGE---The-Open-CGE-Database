# File: prep_trade/common.py (shared helpers for the S07 trade prep).
# What it does: holds the paths, the base year, the MANIFEST hashes of the big
# trade inputs, a SHA-256 helper and the loaders for the S01 region map and the
# list of non-economy source codes.
# Reads: S01 outputs country_region_map.csv and regions.csv, and the S01 config
# files source_aliases.csv and non_country_codes.csv.
# Returns: plain Python dicts and sets; it writes nothing.
# How it fits: imported by the scripts in prep_trade/ (BACI re-exports, BaTIS
# aggregation, retained imports) and by s07_trade.py, which adds prep_trade/ to sys.path.
# Switches: GTAP_BASE_YEAR (default 2022), TRADE_PREP_CACHE, TRADE_PREP_ART.
"""Shared paths and the S01 region map for the trade prep.

This prep may read the fixed S01 region and sector sets and the HS6 tie-break
concordance. It does not read any later stage's output.
"""
import csv
import hashlib
import os

# Repo root: three levels up from dataset/build/prep_trade/.
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
DATA = os.path.join(REPO, 'dataset', 'data')
# Base year of the build (data-2024 step 6): 2022 reads the 2022 snapshots and files, as before.
YEAR = int(os.environ.get('GTAP_BASE_YEAR', '2022'))
# S01 snapshot folder. The 2022 build uses dataset/stages/; other base years use dataset/stages_<year>/.
S01 = os.path.join(REPO, 'dataset', 'stages' if YEAR == 2022 else f'stages_{YEAR}', 'S01_sets_registry', 'output')
# Config folder of the trade prep (dataset/build/prep_trade/config).
CFG = os.path.join(os.path.dirname(__file__), 'config')
# Cache of raw downloads (not committed). Override with TRADE_PREP_CACHE.
CACHE = os.environ.get('TRADE_PREP_CACHE', '/tmp/trade-prep')
# Folder for prep outputs and checks before they are copied into the repo. Override with TRADE_PREP_ART.
ART = os.environ.get('TRADE_PREP_ART', 'build_cache/trade-baci-batis')

# Manifest hashes the prep must check (dataset/data/MANIFEST.csv).
MANIFEST_SHA = {
    'baci/BACI_HS17_V202601.zip': '16aaa22d3b000cc87744c2c28ac97ce44394c3adf315ec259451d5bb4fcae609',
    'oecd_wto_batis/ebops2022.csv': 'f2a3987df63ef21d93177187718fcefa7689e9be3e1bdc4fc11f328e41fda803',
    'oecd_wto_batis/tot2022.csv': '9e1739b6ae1444391117ff1f27c9f7fa6a27b0a4cc7ce929785347e85f7e949f',
}
# Expected file sizes in bytes, a cheap check before the full SHA-256.
MANIFEST_BYTES = {
    'baci/BACI_HS17_V202601.zip': 794583540,
    'oecd_wto_batis/ebops2022.csv': 111824019,
    'oecd_wto_batis/tot2022.csv': 3591490,
}


# SHA-256 of a file, read in 4 MiB blocks (1 << 22 bytes) so large zips do not fill memory.
def sha256(path, buf=1 << 22):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            b = f.read(buf)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def load_region_map():
    """ISO3 -> region, using S01 country_region_map and source aliases.

    Returns (iso3_to_region, region_set, alias_note).
    A code with an empty region is not an economy assignment.
    """
    # Source aliases: a source-specific code (for example a UN numeric or an old code) mapped to its ISO3.
    alias = {}
    with open(os.path.join(REPO, 'dataset', 'build', 'config', 's01', 'source_aliases.csv')) as f:
        for r in csv.DictReader(f):
            alias[r['code']] = r['iso3']
    # PSE (State of Palestine) and XKX (Kosovo) are used by some sources; S01 keys them as PAL and KSV.
    # S01 also folds these in code even when the alias file is source-specific.
    alias.setdefault('PSE', 'PAL')
    alias.setdefault('XKX', 'KSV')
    iso3_to_region = {}
    with open(os.path.join(S01, 'country_region_map.csv')) as f:
        for r in csv.DictReader(f):
            # An empty region means the code is listed but not an economy of its own (an aggregate or a former code).
            if r['region']:
                iso3_to_region[r['code']] = r['region']
    regions = set()
    with open(os.path.join(S01, 'regions.csv')) as f:
        for r in csv.DictReader(f):
            regions.add(r['region'])
    # Aliases point at an ISO3 that itself has a region.
    for src, iso in list(alias.items()):
        # Look the alias target up directly, or follow one more alias step (alias of an alias).
        reg = iso3_to_region.get(iso) or iso3_to_region.get(alias.get(iso, ''), '')
        if reg:
            iso3_to_region[src] = reg
            iso3_to_region[iso] = reg
    # Guard: every S01 region must have at least one member country, or later shares would be missing.
    missing = sorted(regions - set(iso3_to_region.values()))
    if missing:
        raise SystemExit(f'S01 regions with no member in country_region_map: {missing}')
    return iso3_to_region, regions


def load_aggregates():
    """Source codes that are not economies (world, EU, OECD, ...)."""
    out = {}
    with open(os.path.join(REPO, 'dataset', 'build', 'config', 's01', 'non_country_codes.csv')) as f:
        for r in csv.DictReader(f):
            out.setdefault(r['source'], set()).add(r['code'])
    return out
