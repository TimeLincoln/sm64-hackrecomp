#!/usr/bin/env bash
# Builds the MIPS cross-compiler the reference ROM builds need: mips-linux-gnu GCC 12.3.0 with binutils 2.42, the
# configuration the profiles' reference hashes were recorded with. The result is relocatable (it finds its own
# assembler and linker next to itself), so it can be bundled in a release.
#
#   tools/build_mips_gcc.sh <prefix> [jobs]
#
# Needs a host C/C++ compiler, make, and the GMP, MPFR and MPC development packages.
set -euo pipefail
PREFIX=$(realpath -m "${1:?usage: build_mips_gcc.sh <prefix> [jobs]}")
JOBS=${2:-$(nproc)}
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

BINUTILS=binutils-2.42
BINUTILS_SHA256=f6e4d41fd5fc778b06b7891457b3620da5ecea1006c6a4a41ae998109f85a800
GCC=gcc-12.3.0
GCC_SHA256=949a5d4f99e786421a93b532b22ffab5578de7321369975b91aec97adfda8c3b
MIRROR=${GNU_MIRROR:-https://ftpmirror.gnu.org/gnu}

cd "$WORK"
curl -fsSL -o $BINUTILS.tar.xz "$MIRROR/binutils/$BINUTILS.tar.xz"
curl -fsSL -o $GCC.tar.xz "$MIRROR/gcc/$GCC/$GCC.tar.xz"
echo "$BINUTILS_SHA256  $BINUTILS.tar.xz" | sha256sum -c -
echo "$GCC_SHA256  $GCC.tar.xz" | sha256sum -c -
tar xf $BINUTILS.tar.xz
tar xf $GCC.tar.xz

mkdir build-binutils && cd build-binutils
../$BINUTILS/configure --prefix="$PREFIX" --target=mips-linux-gnu --disable-nls --disable-werror \
    --disable-gdb --disable-gprofng --disable-sim
make -j"$JOBS"
make install
cd ..

mkdir build-gcc && cd build-gcc
../$GCC/configure --prefix="$PREFIX" --target=mips-linux-gnu --enable-languages=c --without-headers --with-newlib \
    --disable-nls --disable-shared --disable-threads --disable-multilib --disable-libssp --disable-libquadmath \
    --disable-libgomp --disable-libatomic --disable-decimal-float --disable-werror \
    --with-arch-32=mips32r2 --with-fp-32=xx --with-lxc1-sxc1=no --with-madd4=no
make -j"$JOBS" all-gcc
make install-strip-gcc
cd ..

# keep only what a build uses
rm -rf "$PREFIX/share/man" "$PREFIX/share/info"
"$PREFIX/bin/mips-linux-gnu-gcc" --version | head -1
