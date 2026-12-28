#!/usr/bin/env bash
set -euo pipefail

source_dir=$(cd "$1" && pwd)
generated=$(cd "$2" && pwd)
reference=$(cd "$3" && pwd)
dxmt=$(cd "$4" && pwd)
out="$5"
bundle=org.pocketleague.graphicalscene
sdk=$(xcrun --sdk iphoneos --show-sdk-path)

cmake -G Ninja -S experiments/pe_runtime/process_core -B "$out/build" \
  -DCMAKE_SYSTEM_NAME=iOS -DCMAKE_OSX_ARCHITECTURES=arm64 \
  -DCMAKE_OSX_DEPLOYMENT_TARGET=18.0 -DCMAKE_OSX_SYSROOT="$sdk" \
  -DX86RECOMP_SOURCE="$source_dir" -DPOCKET_GENERATED="$generated" \
  -DPOCKET_SCENE_DXMT_DIR="$dxmt" -DCMAKE_BUILD_TYPE=Release
cmake --build "$out/build" --parallel 3 --target pocket_scene_ios

stage=$(mktemp -d "$out/.stage.XXXXXX")
trap 'rm -rf -- "$stage"' EXIT
app="$stage/Payload/PocketLeague.app"
mkdir -p "$app/Notices"
cp "$out/build/pocket_scene_ios.app/pocket_scene_ios" "$app/PocketLeague"
cp "$reference/fixture.exe" "$reference/reference.json" "$reference"/scene.* "$app/"
cp "$source_dir/LICENSE" "$app/Notices/X86RECOMP-LICENSE.txt"
cp "$out/build/_deps/softfloat-src/COPYING.txt" "$app/Notices/SOFTFLOAT-LICENSE.txt"
cp "$dxmt/Madeira/dxmt/"{LICENSE,LICENSE.OLD,LICENSE-MADEIRA.md,LICENSE-BCD.md,COPYING.GPL-3.0,COPYING.LIB} "$app/Notices/"
cp "$dxmt/Madeira/toolchains/llvm-project/llvm/LICENSE.TXT" "$app/Notices/LLVM-LICENSE.txt"
cp LICENSE THIRD_PARTY_NOTICES.md "$app/Notices/"
python -m scripts.ios_plist "$app/Info.plist" "$bundle"
plutil -insert CFBundleDisplayName -string 'PocketLeague Scene' "$app/Info.plist"
plutil -insert CFBundleSupportedPlatforms -json '["iPhoneOS"]' "$app/Info.plist"
plutil -replace MinimumOSVersion -string 18.0 "$app/Info.plist"
plutil -replace UIApplicationSceneManifest.UISceneConfigurations.UIWindowSceneSessionRoleApplication.0.UISceneDelegateClassName \
  -string PocketGraphicalScene "$app/Info.plist"
plutil -insert PocketSourceRevision -string "$(git rev-parse HEAD)" "$app/Info.plist"
plutil -insert PocketX86recompRevision -string "$(git -C "$source_dir" rev-parse HEAD)" "$app/Info.plist"
plutil -insert PocketDXMTRevision -string "$(git -C "$dxmt/Madeira/dxmt" rev-parse HEAD)" "$app/Info.plist"
python -m scripts.signed_aot verify executable "$app/PocketLeague" --symbol _macdrv_functions
ditto -c -k --keepParent "$stage/Payload" "$stage/PocketLeague-Graphical-PE.ipa"
python -m scripts.validate_ipa "$stage/PocketLeague-Graphical-PE.ipa" --bundle "$bundle" --for-sideloading
python - "$stage/PocketLeague-Graphical-PE.ipa" <<'PY'
from pathlib import Path
import sys

from scripts.check_graphical_first_frame import read_ipa

read_ipa(Path(sys.argv[1]))
PY
mv "$stage/PocketLeague-Graphical-PE.ipa" "$out/"
