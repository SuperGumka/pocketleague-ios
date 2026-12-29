#!/usr/bin/env bash
set -euo pipefail

source_dir=$(cd "$1" && pwd)
generated=$(cd "$2" && pwd)
reference=$(cd "$3" && pwd)
out="$4"
bundle=org.pocketleague.fullprocess
sdk=$(xcrun --sdk iphoneos --show-sdk-path)

cmake -G Ninja -S experiments/pe_runtime/process_core -B "$out/build" \
  -DCMAKE_SYSTEM_NAME=iOS -DCMAKE_OSX_ARCHITECTURES=arm64 \
  -DCMAKE_OSX_DEPLOYMENT_TARGET=17.0 -DCMAKE_OSX_SYSROOT="$sdk" \
  -DX86RECOMP_SOURCE="$source_dir" -DPOCKET_GENERATED="$generated" -DCMAKE_BUILD_TYPE=Release
cmake --build "$out/build" --parallel 3 --target pocket_process_ios

stage=$(mktemp -d "$out/.stage.XXXXXX")
trap 'rm -rf -- "$stage"' EXIT
app="$stage/Payload/PocketLeague.app"
mkdir -p "$app"
cp "$out/build/pocket_process_ios.app/pocket_process_ios" "$app/PocketLeague"
cp "$reference/"{fixture.exe,fixture.dll,evaluation.json} "$app/"
python -m scripts.runtime_manifest "$app" "$generated/table.cpp" --main fixture.exe \
  --image fixture.exe=0x02000000 --image fixture.dll=0x04000000
cp "$source_dir/LICENSE" "$app/X86RECOMP-LICENSE.txt"
cp "$out/build/_deps/softfloat-src/COPYING.txt" "$app/SOFTFLOAT-LICENSE.txt"
python -m scripts.ios_plist "$app/Info.plist" "$bundle"
plutil -insert CFBundleDisplayName -string 'PocketLeague Process' "$app/Info.plist"
plutil -insert CFBundleSupportedPlatforms -json '["iPhoneOS"]' "$app/Info.plist"
plutil -replace UIApplicationSceneManifest.UISceneConfigurations.UIWindowSceneSessionRoleApplication.0.UISceneDelegateClassName \
  -string PocketProcessScene "$app/Info.plist"
plutil -insert PocketSourceRevision -string "$(git rev-parse HEAD)" "$app/Info.plist"
plutil -insert PocketX86recompRevision -string "$(git -C "$source_dir" rev-parse HEAD)" "$app/Info.plist"
entries=$(grep -Ec '^[[:space:]]*\{0x[[:xdigit:]]+u, &gen::f_[[:xdigit:]]+\},$' "$generated/table.cpp")
plutil -insert PocketRecoveredEntryCount -integer "$entries" "$app/Info.plist"
entry_symbol=$(python - "$reference/fixture.exe" "$generated/table.cpp" <<'PY'
from pathlib import Path
import re
import sys

from PocketRecompiler.pe import Image
from scripts.evaluate_pe_runtime import COMPACT_BASES

image = Image(Path(sys.argv[1]).read_bytes())
address = COMPACT_BASES["fixture.exe"] + image.entry
table = Path(sys.argv[2]).read_text()
match = re.search(rf"0x{address:08x}u, &gen::(f_[0-9a-f]+)", table, re.IGNORECASE)
if not match:
    raise SystemExit("the generated table lacks the original executable entry")
print(match[1])
PY
)
python -m scripts.signed_aot verify executable "$app/PocketLeague" --symbol _main
xcrun nm -gU "$app/PocketLeague" > "$stage/linked-symbols.txt"
grep -qE "gen[0-9]+$entry_symbol"'E' "$stage/linked-symbols.txt"
ditto -c -k --keepParent "$stage/Payload" "$stage/PocketLeague-Full-Process.ipa"
python -m scripts.validate_ipa "$stage/PocketLeague-Full-Process.ipa" --bundle "$bundle" --for-sideloading
mv "$stage/PocketLeague-Full-Process.ipa" "$out/"
