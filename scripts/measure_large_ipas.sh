#!/usr/bin/env bash
set -euo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$root"
output=out/large-ios
POCKET_LARGE_COUNT=0 POCKET_IOS_OUTPUT_DIR="$output/baseline" bash scripts/build_ios.sh sideload
for count in 4 12 24; do
    for opt in O0 O2; do
        POCKET_LARGE_COUNT="$count" POCKET_LARGE_OPT="$opt" POCKET_IOS_OUTPUT_DIR="$output/$count-$opt" \
            bash scripts/build_ios.sh sideload
    done
done
"${POCKET_PYTHON:-python3}" - "$output" <<'PY'
import json
from pathlib import Path
import sys
import zipfile

base = Path(sys.argv[1])
baseline = (base / "baseline" / "PocketLeague.ipa").stat().st_size
results = []
for count in (4, 12, 24):
    for opt in ("O0", "O2"):
        path = base / f"{count}-{opt}"
        item = json.loads((path / "large-aot-metrics.json").read_text())
        ipa = path / "PocketLeague.ipa"
        with zipfile.ZipFile(ipa) as archive:
            item["app_executable_bytes"] = archive.getinfo("Payload/PocketLeague.app/PocketLeague").file_size
        item.update(opt=opt, ipa_bytes=ipa.stat().st_size, ipa_delta_bytes=ipa.stat().st_size - baseline)
        results.append(item)
report = {"baseline_ipa_bytes": baseline, "runs": results}
(base / "metrics.json").write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))
PY
