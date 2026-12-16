# File: lib/variant.py. Sets the build variant from environment variables; imported by stagekit.py and stage configs.
# Switches: GTAP_VARIANT (e.g. v56 or v62; blank = the plain base-year build) and GTAP_BASE_YEAR (default 2022).
# Returns constants VARIANT, FIXES_ON, BUILD_KEY, TWINS and helpers vfile(), vname() and pin(). Reads no data.
"""Build variant (decided 7 Dec 2026: v5.6 = the 2022 base year with every fix found since v5.5 switched on).

GTAP_VARIANT=v56 with GTAP_BASE_YEAR=2022 writes the snapshots to dataset/stages_2022_v56/, so the frozen v5.5 snapshots
in dataset/stages/ are never touched. A config file <stem>_v56.csv, where it exists, is read in place of the 2022 file
<stem>.csv (the fix values of the variant); every other file is the 2022 one. Fix-only code gates that were written as
`base year != 2022` (to keep v5.5 byte-identical) read FIXES_ON instead, which is true at any other base year and in a
variant build. No dependencies, so the config modules of each stage can import it."""
import os

VARIANT = os.environ.get('GTAP_VARIANT', '').strip()
_YEAR = int(os.environ.get('GTAP_BASE_YEAR', '2022'))
# FIXES_ON: code paths that correct problems found after v5.5 run when the base year is not 2022 or a variant is set.
# At plain 2022 they stay off so the frozen 2022 snapshots stay byte-identical.
FIXES_ON = _YEAR != 2022 or bool(VARIANT)
BUILD_KEY = _YEAR if not VARIANT else f'{_YEAR}_{VARIANT}'   # key of the per-build pins (S08/S09/S10 upstream bindings)
# A variant is only defined on top of the 2022 base year; stop early on any other combination.
# 12 Dec 2026 (China trade-gap twins, we 11 Dec 16:37Z): GTAP_VARIANT=c at base year 2024 builds the China twin 2024c into
# stages_2024_c/, and GTAP_VARIANT=v56c at 2022 builds v5.6c into stages_2022_v56c/; each reads its own choice twins.
if VARIANT and _YEAR != 2022 and not (VARIANT == 'c' and _YEAR == 2024):
    raise SystemExit(f'GTAP_VARIANT={VARIANT} is defined for base year 2022 only, or c at 2024 (got {_YEAR})')


# Twin suffixes each variant reads, first found wins (7 Dec 2026: the 2022 stages are beta v6.1, with the African SAMs):
#   v62 = v6.1 plus every fix: the fix twins (<stem>_v56).
#   v56 = v5.5 line plus every fix: the SAM-off twins (<stem>_v56nosam) first, then the fix twins.
# Any other non-blank variant name reads twins with its own suffix; no variant reads no twins.
# 16 Dec 2026 (we 12:15Z, SAM build as release v0.7.1): v62c = v6.2 (SAMs on) with the China and Taiwan twins: the
# v56c twins (S07 trade, S09 services; none of them touches the SAMs) first, then the fix twins.
TWINS = {'v62': ('v56',), 'v56': ('v56nosam', 'v56'), 'v56c': ('v56c', 'v56nosam', 'v56'), 'v62c': ('v56c', 'v56')}.get(VARIANT, (VARIANT,) if VARIANT else ())
# A China twin with no pin of its own reads the pins of the build it is a twin of (its S01-S06 are copies of that build's).
PIN_PARENT = {'v56c': '2022_v56', 'v62c': '2022_v62'}.get(VARIANT)


# vfile(path): config/<stem>.csv -> config/<stem>_<suffix>.csv when that twin exists, trying suffixes in TWINS order.
def vfile(path):
    """path, or its first <stem>_<suffix><ext> twin of the variant's TWINS that exists."""
    stem, ext = os.path.splitext(path)
    for suf in TWINS:
        twin = f'{stem}_{suf}{ext}'
        if os.path.exists(twin):
            return twin
    return path


def vname(directory, name):
    """File name form of vfile: name, or its twin's name in directory."""
    return os.path.basename(vfile(os.path.join(directory, name)))


# pin(by_build): by_build is a dict keyed by BUILD_KEY (e.g. 2022 or '2022_v56') holding upstream hashes or commits.
def pin(by_build):
    """A per-build pin: the entry of this build (e.g. '2022_v56'), else the base year's. A variant with no pin of its own
    yet gets the base year's, which its binding checks then fail on (the upstream hashes differ) until it is rebound."""
    if BUILD_KEY in by_build:
        return by_build[BUILD_KEY]
    if PIN_PARENT and PIN_PARENT in by_build:
        return by_build[PIN_PARENT]
    return by_build[_YEAR]
