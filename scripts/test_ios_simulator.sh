#!/usr/bin/env bash
set -euo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$root"
bundle=${POCKET_BUNDLE_ID:-org.pocketleague.synthetic}
python=${POCKET_PYTHON:-python3}

device=$(xcrun simctl list devices available -j | "$python" -c '
import json
import sys

devices = json.load(sys.stdin)["devices"]
for runtime in sorted(devices, reverse=True):
    for candidate in devices[runtime]:
        if ".iOS-" in runtime and candidate["name"].startswith("iPhone"):
            print(candidate["udid"])
            sys.exit(0)
sys.exit("No available iPhone Simulator for the selected Xcode")
')
xcrun simctl boot "$device" 2>/dev/null || true
xcrun simctl bootstatus "$device" -b
xcrun simctl install "$device" out/ios/simulator/PocketLeague.app
container=$(xcrun simctl get_app_container "$device" "$bundle" data)
result="pocket-selftest-$(uuidgen).txt"
xcrun simctl terminate "$device" "$bundle" 2>/dev/null || true
SIMCTL_CHILD_POCKET_SIMULATOR_RESULT="$result" xcrun simctl launch "$device" "$bundle"

for (( attempt=0; attempt<30; attempt++ )); do
    if [[ -f "$container/tmp/$result" ]]; then
        cat "$container/tmp/$result"
        printf '\n'
        [[ $(cat "$container/tmp/$result") == "ARM64 AOT passed 125 cases" ]]
        "$python" -m scripts.check_signed_aot_report --platform simulator "$container/tmp/$result.signed.json"
        "$python" -m scripts.check_indirect_aot_report --platform simulator \
            --manifest out/ios/simulator/PocketLeague.app/Info.plist "$container/tmp/$result.indirect.json"
        "$python" -m scripts.check_abi_gap_report --platform simulator \
            --manifest out/ios/simulator/PocketLeague.app/Info.plist "$container/tmp/$result.gaps.json"
        "$python" -m scripts.check_process_report --platform simulator \
            --manifest out/ios/simulator/PocketLeague.app/Info.plist "$container/tmp/$result.process.json"
        "$python" -m scripts.check_large_aot_report --platform simulator "$container/tmp/$result.large.json"
        exit
    fi
    sleep 1
done
echo "No visible diagnostic result received from the iOS Simulator" >&2
exit 1
