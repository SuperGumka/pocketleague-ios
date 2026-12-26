#!/usr/bin/env bash
set -euo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$root"
mode=${1:-device}
bundle=${POCKET_BUNDLE_ID:-org.pocketleague.synthetic}
python=${POCKET_PYTHON:-python3}

case "$mode" in
    simulator)
        sdk=iphonesimulator
        bundle_platform=iPhoneSimulator
        flags=(-target arm64-apple-ios17.0-simulator)
        ;;
    device|ipa|sideload)
        sdk=iphoneos
        bundle_platform=iPhoneOS
        flags=(-target arm64-apple-ios17.0 -mcpu=apple-a15)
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
if [[ "${sdk_version%%.*}" -lt 17 ]]; then
    echo "The chosen iOS SDK must be version 17 or newer" >&2
    exit 1
fi
"$python" -m scripts.build prepare

out="out/ios/$mode"
mkdir -p "$out"
stage=$(mktemp -d "$out/.stage.XXXXXX")
trap 'rm -rf -- "$stage"' EXIT
app="$stage/Payload/PocketLeague.app"
mkdir -p "$app"
"$python" -m scripts.ios_plist "$app/Info.plist" "$bundle"
plutil -insert CFBundleSupportedPlatforms -json "[\"$bundle_platform\"]" "$app/Info.plist"

compiler=(xcrun --sdk "$sdk" clang "${flags[@]}" -isysroot "$sysroot" -O2 -Wall -Wextra)
"${compiler[@]}" -I PocketRuntime -c out/synthetic-v1/guest.c -o "$stage/guest.o"
"${compiler[@]}" -I PocketRuntime -c PocketRuntime/pocket_probe.c -o "$stage/probe.o"
"${compiler[@]}" -fobjc-arc -I PocketRuntime -I PocketGraphics \
    PocketLauncher/main.m PocketGraphics/metal_probe.m "$stage/guest.o" "$stage/probe.o" \
    -framework Foundation -framework UIKit -framework Metal -o "$app/PocketLeague"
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
    mv -f "$stage/PocketLeague.ipa" "$out/PocketLeague.ipa"
    echo "Packaged $out/PocketLeague.ipa"
else
    ditto "$app" "$out/PocketLeague.app"
    echo "Built $out/PocketLeague.app"
fi
