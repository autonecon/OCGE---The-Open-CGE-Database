#!/usr/bin/env bash
# Run build stages with the base year and the input-output table year set together, so a stage cannot be run
# against the wrong snapshot folder by accident (2024 plan; the independent review, step 1 review point 6).
# Usage: bash dataset/build/tools/run_stage.sh <base year> <io year> s01_sets_registry.py [s02_macro.py ...]
#   e.g. bash dataset/build/tools/run_stage.sh 2024 2022 s01_sets_registry.py s02_macro.py
# Snapshots go to dataset/stages (2022/2022), dataset/stages_<base> (io = base) or dataset/stages_<base>_io<io>.
# The script refuses a GTAP_STAGES_DIR override and stops at the first stage that exits non-zero.
# (Lines 2-7 above are printed as the usage text by the sed call below; keep new comments out of them.)
# The years are checked first: both four digits from 2000 to 2099, the I-O year not after the base year, and no
# GTAP_STAGES_DIR override. Each stage then runs from dataset/build with GTAP_BASE_YEAR and GTAP_IO_YEAR set.
set -euo pipefail
[ $# -ge 3 ] || { sed -n 2,7p "$0"; exit 2; }
B=$1; IO=$2; shift 2
[[ $B =~ ^20[0-9][0-9]$ && $IO =~ ^20[0-9][0-9]$ ]] || { echo "years must be 4 digits" >&2; exit 2; }
[ "$IO" -le "$B" ] || { echo "io year $IO is after base year $B" >&2; exit 2; }
[ -z "${GTAP_STAGES_DIR:-}" ] || { echo "GTAP_STAGES_DIR is set ($GTAP_STAGES_DIR): unset it for a real build" >&2; exit 2; }
cd "$(dirname "$0")/.."
export GTAP_BASE_YEAR=$B GTAP_IO_YEAR=$IO
for s in "$@"; do
  echo "== $s (base $B, io $IO)"
  python3 "$s"
done
