#!/usr/bin/env bash
set -euo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$root"
export POCKET_SYNTHETIC_BUILD_DIR="$root/out/synthetic-v1"
mode=${1:-device}
bundle=${POCKET_BUNDLE_ID:-org.pocketleague.synthetic}
python=${POCKET_PYTHON:-python3}
dxmt=${POCKET_DXMT_DIR:-}
minimum_ios=17.0
if [[ -n "$dxmt" ]]; then
    minimum_ios=18.0
    : "${POCKET_DXBC_DIR:?Set the path to the exported triangle DXBC files}"
fi

case "$mode" in
    simulator)
        [[ -z "$dxmt" ]] || { echo "DXMT diagnostic targets iPhoneOS" >&2; exit 2; }
        sdk=iphonesimulator
        bundle_platform=iPhoneSimulator
        flags=(-target arm64-apple-ios17.0-simulator)
        ;;
    device|ipa|sideload)
        sdk=iphoneos
        bundle_platform=iPhoneOS
        flags=(-target "arm64-apple-ios$minimum_ios" -mcpu=apple-a15)
        ;;
    *)
        echo "Usage: bash scripts/build_ios.sh [device|simulator|ipa|sideload]" >&2
        exit 2
        ;;
esac
if [[ "$mode" == ipa ]]; then
    : "${POCKET_BUNDLE_ID:?Set the bundle ID from the local provisioning profile}"
    : "${POCKET_SIGN_IDENTITY:?Set the local Apple signing identity}"
    : "${POCKET_PROVISION_PROFILE:?Set the path to the local provisioning profile}"
fi

xcodebuild -version
sysroot=$(xcrun --sdk "$sdk" --show-sdk-path)
sdk_version=$(xcrun --sdk "$sdk" --show-sdk-version)
echo "Building for $sdk $sdk_version"
if [[ "${sdk_version%%.*}" -lt "${minimum_ios%%.*}" ]]; then
    echo "The chosen iOS SDK must be version $minimum_ios or newer" >&2
    exit 1
fi
"$python" -m scripts.build prepare
signed_identity=$("$python" -m scripts.signed_aot prepare)

out="${POCKET_IOS_OUTPUT_DIR:-out/ios/$mode}"
mkdir -p "$out"
stage=$(mktemp -d "$out/.stage.XXXXXX")
trap 'rm -rf -- "$stage"' EXIT
app="$stage/Payload/PocketLeague.app"
mkdir -p "$app"
"$python" -m scripts.ios_plist "$app/Info.plist" "$bundle"
plutil -insert CFBundleSupportedPlatforms -json "[\"$bundle_platform\"]" "$app/Info.plist"
plutil -replace MinimumOSVersion -string "$minimum_ios" "$app/Info.plist"
plutil -insert PocketSignedAOTIdentity -string "$signed_identity" "$app/Info.plist"
plutil -insert PocketSignedAOTSDK -string "$sdk $sdk_version" "$app/Info.plist"
plutil -insert PocketSignedAOTSource -string "$(git rev-parse HEAD)" "$app/Info.plist"

device_identity=$(shasum -a 256 PocketLauncher/device_diagnostics.m | cut -d ' ' -f 1)
plutil -insert PocketDeviceDiagnosticIdentity -string "$device_identity" "$app/Info.plist"
link_flags=(-framework Foundation -framework UIKit -framework Metal -framework AVFoundation -framework GameController)
launcher_sources=(PocketLauncher/main.m PocketLauncher/device_diagnostics.m PocketGraphics/metal_probe.m)
if [[ -n "$dxmt" ]]; then
    for shader in triangle.vs.dxbc triangle.ps.dxbc; do
        cp "$POCKET_DXBC_DIR/$shader" "$app/$shader"
    done
    revision=$(git rev-parse HEAD)
    plutil -insert PocketSourceRevision -string "$revision" "$app/Info.plist"
    plutil -insert PocketAOTGuestSHA256 -string "$(shasum -a 256 out/synthetic-v1/dxmt-guest.c | cut -d ' ' -f 1)" "$app/Info.plist"
    plutil -insert PocketAOTPESHA256 -string "$(shasum -a 256 out/synthetic-v1/dxmt-guest.exe | cut -d ' ' -f 1)" "$app/Info.plist"
    presentation_identity=$("$python" -m scripts.prepare_dxgi)
    plutil -insert PocketDXGIIdentity -string "$presentation_identity" "$app/Info.plist"
    plutil -insert PocketDXMTRevision -string "$(git -C "$dxmt/Madeira/dxmt" rev-parse HEAD)" "$app/Info.plist"
    launcher_sources+=(PocketLauncher/metal_surface.m PocketLauncher/presentation.m)
    mkdir "$app/DXMT-Licenses"
    cp "$dxmt/Madeira/dxmt/"{LICENSE,LICENSE.OLD,LICENSE-MADEIRA.md,LICENSE-BCD.md,COPYING.GPL-3.0,COPYING.LIB} "$app/DXMT-Licenses/"
    cp "$dxmt/Madeira/toolchains/llvm-project/llvm/LICENSE.TXT" "$app/DXMT-Licenses/LLVM-LICENSE.txt"
    cp LICENSE THIRD_PARTY_NOTICES.md "$app/DXMT-Licenses/"
    link_flags+=(-DPOCKET_DXMT=1 "$dxmt/frontend/libPocketDXMT.a"
        "$dxmt/Madeira/app/Madeira/libdxmt_combined.a" -Wl,-dead_strip
        -lc++ -lsqlite3 -lz -framework MetalFX -framework QuartzCore
        -framework IOSurface -framework CoreGraphics)
fi

compiler=(xcrun --sdk "$sdk" clang "${flags[@]}" -isysroot "$sysroot" -O2 -Wall -Wextra)
"${compiler[@]}" -I PocketRuntime -c out/synthetic-v1/guest.c -o "$stage/guest.o"
guest_objects=("$stage/guest.o")
large_count=${POCKET_LARGE_COUNT:-12}
large_opt=${POCKET_LARGE_OPT:-O2}
case "$large_opt" in O0|O2) ;; *) echo 'Large fixture optimization must be O0 or O2' >&2; exit 2 ;; esac
if [[ "$large_count" != 0 ]]; then
    large_identity=$("$python" -m scripts.large_aot apple-objects "$large_count" "$stage/large" \
        "${compiler[@]}" "-$large_opt")
    guest_objects+=("$stage"/large/lifted-*.o)
    link_flags+=(-DPOCKET_LARGE_AOT=1)
    plutil -insert PocketLargeAOTIdentity -string "$large_identity" "$app/Info.plist"
fi
if [[ -n "$dxmt" ]]; then
    "${compiler[@]}" -I PocketRuntime -c out/synthetic-v1/dxmt-guest.c -o "$stage/dxmt-guest.o"
    "${compiler[@]}" -I PocketRuntime -c out/synthetic-v1/dxgi-guest.c -o "$stage/dxgi-guest.o"
    guest_objects+=("$stage/dxmt-guest.o" "$stage/dxgi-guest.o")
fi
"${compiler[@]}" -I PocketRuntime -c PocketRuntime/pocket_probe.c -o "$stage/probe.o"
"${compiler[@]}" -I fixtures -c out/synthetic-v1/signed-ios/signed.c -o "$stage/signed-guest.o"
"$python" -m scripts.signed_aot verify object "$stage/signed-guest.o"
"${compiler[@]}" -I fixtures -c PocketRuntime/signed_probe.c -o "$stage/signed-probe.o"
indirect_symbols=()
for form in rip base; do
    identity=$("$python" -m scripts.signed_aot prepare-indirect "$form")
    plutil -insert "PocketIndirectIdentity-$form" -string "$identity" "$app/Info.plist"
    "${compiler[@]}" -I fixtures -c "out/synthetic-v1/indirect-ios/$form/linked.c" -o "$stage/indirect-$form.o"
    symbols=(--symbol "_pocket_indirect_${form}_entry" --symbol "_pocket_indirect_${form}_identity")
    "$python" -m scripts.signed_aot verify object "$stage/indirect-$form.o" "${symbols[@]}"
    indirect_symbols+=("${symbols[@]}")
    guest_objects+=("$stage/indirect-$form.o")
done
"${compiler[@]}" -I fixtures -c PocketRuntime/indirect_probe.c -o "$stage/indirect-probe.o"
gap_symbols=()
for form in fp callback unwind; do
    identity=$("$python" -m scripts.check_abi_gap --prepare "$form")
    plutil -insert "PocketGapIdentity-$form" -string "$identity" "$app/Info.plist"
    "${compiler[@]}" -I PocketRuntime -funwind-tables -fno-optimize-sibling-calls \
        -c "out/synthetic-v1/abi-gaps/$form/lifted.c" -o "$stage/gap-$form.o"
    symbols=(--symbol "_pocket_gap_${form}_entry" --symbol "_pocket_gap_${form}_identity")
    if [[ "$form" == callback ]]; then symbols+=(--symbol _pocket_gap_guest_entry); fi
    "$python" -m scripts.signed_aot verify object "$stage/gap-$form.o" "${symbols[@]}"
    gap_symbols+=("${symbols[@]}")
    guest_objects+=("$stage/gap-$form.o")
done
"${compiler[@]}" -DPOCKET_GAP_APPLE_WALK=1 -ffp-contract=off -funwind-tables \
    -fno-optimize-sibling-calls -c PocketRuntime/gap_probe.c -o "$stage/gap-probe.o"
process_source=$("$python" -m scripts.check_process --prepare)
process_identity=$(shasum -a 256 "${process_source%/*}/process.exe" | cut -d ' ' -f 1)
plutil -insert PocketProcessIdentity -string "$process_identity" "$app/Info.plist"
plutil -insert PocketProcessReportVersion -integer 2 "$app/Info.plist"
"${compiler[@]}" -I PocketRuntime -c "$process_source" -o "$stage/process-entry.o"
"${compiler[@]}" -I PocketRuntime -c PocketRuntime/process_probe.c -o "$stage/process-probe.o"
process_symbols=(--symbol _pocket_process_entry --symbol _pocket_process_identity)
"$python" -m scripts.signed_aot verify object "$stage/process-entry.o" "${process_symbols[@]}"
peripheral_source=$("$python" -m scripts.check_peripheral --prepare)
peripheral_identity=$(shasum -a 256 "${peripheral_source%/*}/guest.exe" | cut -d ' ' -f 1)
plutil -insert PocketPeripheralIdentity -string "$peripheral_identity" "$app/Info.plist"
"${compiler[@]}" -I PocketRuntime -c "$peripheral_source" -o "$stage/peripheral-entry.o"
"${compiler[@]}" -I PocketRuntime -c PocketRuntime/peripheral.c -o "$stage/peripheral.o"
peripheral_symbols=(--symbol _pocket_peripheral_execute --symbol _pocket_peripheral_identity)
"$python" -m scripts.signed_aot verify object "$stage/peripheral-entry.o" "${peripheral_symbols[@]}"
if [[ -n "$dxmt" ]]; then
    # Export the native layer binding for WineMetal's dlsym plus the entries
    # verified below. Unrelated Windows API exports stay outside this app.
    for symbol in _macdrv_functions _pocket_abi_lifted _pocket_signed_aot_identity \
        _pocket_execute_dxgi _pocket_dxgi_identity \
        "${indirect_symbols[@]}" "${gap_symbols[@]}" "${process_symbols[@]}" "${peripheral_symbols[@]}"; do
        if [[ "$symbol" != --symbol ]]; then printf '%s\n' "$symbol"; fi
    done > "$stage/exports.txt"
    link_flags+=("-Wl,-exported_symbols_list,$stage/exports.txt")
fi
"$python" -m scripts.large_aot apple-link "$stage/large/metrics.json" \
    "${compiler[@]}" -fobjc-arc -I PocketRuntime -I PocketGraphics -I fixtures \
    "${launcher_sources[@]}" "${guest_objects[@]}" "$stage/probe.o" \
    "$stage/signed-guest.o" "$stage/signed-probe.o" "$stage/indirect-probe.o" "$stage/gap-probe.o" \
    "$stage/process-entry.o" "$stage/process-probe.o" \
    "$stage/peripheral-entry.o" "$stage/peripheral.o" \
    "${link_flags[@]}" -o "$app/PocketLeague"
"$python" -m scripts.signed_aot verify executable "$app/PocketLeague"
"$python" -m scripts.signed_aot verify executable "$app/PocketLeague" "${indirect_symbols[@]}"
"$python" -m scripts.signed_aot verify executable "$app/PocketLeague" "${gap_symbols[@]}"
"$python" -m scripts.signed_aot verify executable "$app/PocketLeague" "${process_symbols[@]}"
"$python" -m scripts.signed_aot verify executable "$app/PocketLeague" "${peripheral_symbols[@]}"
if [[ -n "$dxmt" ]]; then
    "$python" -m scripts.signed_aot verify executable "$app/PocketLeague" \
        --symbol _pocket_execute_dxgi --symbol _pocket_dxgi_identity --symbol _macdrv_functions
fi
xcrun vtool -show-build "$app/PocketLeague"

if [[ "$mode" == ipa ]]; then
    security cms -D -i "$POCKET_PROVISION_PROFILE" > "$stage/profile.plist"
    "$python" -m scripts.ios_plist "$stage/entitlements.plist" "$bundle" --profile "$stage/profile.plist"
    cp "$POCKET_PROVISION_PROFILE" "$app/embedded.mobileprovision"
    codesign --force --sign "$POCKET_SIGN_IDENTITY" --entitlements "$stage/entitlements.plist" "$app"
    codesign --verify --strict "$app"
elif [[ "$mode" == simulator ]]; then
    codesign --force --sign - "$app"
fi

if [[ "$mode" == ipa || "$mode" == sideload ]]; then
    validation_args=(--bundle "$bundle")
    if [[ "$mode" == sideload ]]; then
        validation_args+=(--for-sideloading)
    fi
    ditto -c -k --keepParent "$stage/Payload" "$stage/PocketLeague.ipa"
    "$python" -m scripts.validate_ipa "$stage/PocketLeague.ipa" "${validation_args[@]}"
    if [[ -f "$stage/large/metrics.json" ]]; then
        cp "$stage/large/metrics.json" "$out/large-aot-metrics.json"
    fi
    mv -f "$stage/PocketLeague.ipa" "$out/PocketLeague.ipa"
    echo "Packaged $out/PocketLeague.ipa"
else
    ditto "$app" "$out/PocketLeague.app"
    echo "Built $out/PocketLeague.app"
fi
