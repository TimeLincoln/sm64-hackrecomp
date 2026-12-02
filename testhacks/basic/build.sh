#!/bin/bash
# build.sh <vanilla.z64> <outdir> [profile-id] : build the 'basic' test hack on a HackerSM64 release (needs HACKPACK_MIPS_GCC12)
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=$(cd "$HERE/../.." && pwd)
VAN=$(realpath "$1"); OUT=$(realpath -m "$2"); PROF=${3:-hackersm64-2.3.0}
COMMIT=$(python3 -c "import tomllib;print(tomllib.load(open('$ROOT/profiles/$PROF.toml','rb'))['commit'])")
W=$ROOT/.cache/testhack-basic-$PROF; SRC=${HACKPACK_SOURCE:-https://github.com/HackerN64/HackerSM64.git}
rm -rf "$W"; git clone -q "$SRC" "$W"; git -C "$W" checkout -q --force "$COMMIT"
ln -s "$VAN" "$W/baserom.us.z64"
python3 "$HERE/apply.py" "$W"
make -C "$W/tools" -j"$(nproc)" "CFLAGS=-I. -O2 -s -std=gnu17 -include stdint.h" \
     "armips_CFLAGS=-std=gnu++11 -fno-exceptions -fno-rtti -pipe" >/dev/null
cd "$W"; python3 extract_assets.py us >/dev/null
python3 "$HERE/recolor.py" actors/coin/coin_front.ia8.png
PATH="$HACKPACK_MIPS_GCC12:$PATH" make -j"$(nproc)" >/dev/null
mkdir -p "$OUT"; cp build/us_n64/sm64.z64 "$OUT/basic-$PROF.z64"; cp build/us_n64/sm64.elf "$OUT/basic-$PROF.elf"
echo "built $OUT/basic-$PROF.z64"
