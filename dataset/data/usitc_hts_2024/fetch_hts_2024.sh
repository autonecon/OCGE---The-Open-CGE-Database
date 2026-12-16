#!/usr/bin/env bash
# HTS 2024 Revision 10, the highest 2024 revision USITC publishes as JSON (revisions 11-30 return 404, checked 3 Dec 2026).
set -euo pipefail
cd "$(dirname "$0")"
curl -sfS -m 600 -o hts_2024_revision_10_json.json "https://www.usitc.gov/sites/default/files/tata/hts/hts_2024_revision_10_json.json"
sha256sum hts_2024_revision_10_json.json
