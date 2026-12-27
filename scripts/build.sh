#!/usr/bin/env bash
# Builds ffmpeg.exe and ffprobe.exe from src/ into out/. Runs inside the container.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD
. scripts/config.sh
PREFIX=$ROOT/work/prefix
HOST=x86_64-w64-mingw32
export PKG_CONFIG_LIBDIR=$PREFIX/lib/pkgconfig PKG_CONFIG_PATH=
export SOURCE_DATE_EPOCH=1762300800
# Without a git folder of its own, a project would find this repository's.
export GIT_DIR=/nonexistent
FLAGS="-O2 -ffile-prefix-map=$ROOT=. -I$PREFIX/include"
VERSION=$(python3 -c "import json;print(json.load(open('manifest.json'))['version'])")
rm -rf "$PREFIX" work/deps && mkdir -p "$PREFIX/lib/pkgconfig" "$PREFIX/include" work/deps out

step() { echo "::group::$1"; }
endstep() { echo "::endgroup::"; }

cat > work/cross.cmake <<EOF
set(CMAKE_SYSTEM_NAME Windows)
set(CMAKE_SYSTEM_PROCESSOR x86_64)
set(CMAKE_C_COMPILER $HOST-clang)
set(CMAKE_CXX_COMPILER $HOST-clang++)
set(CMAKE_RC_COMPILER $HOST-windres)
set(CMAKE_ASM_NASM_COMPILER nasm)
set(CMAKE_FIND_ROOT_PATH $PREFIX)
set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
EOF

# with_cmake <build folder> <source folder> <cmake options>
with_cmake() {
  local name=$1 source=$2; shift 2
  step "$name"
  cmake -GNinja -S "src/$source" -B "work/$name" -DCMAKE_TOOLCHAIN_FILE="$ROOT/work/cross.cmake" \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PREFIX" -DCMAKE_INSTALL_LIBDIR=lib \
    -DBUILD_SHARED_LIBS=OFF -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DCMAKE_EXPORT_COMPILE_COMMANDS=ON \
    -DCMAKE_C_FLAGS="$FLAGS" -DCMAKE_CXX_FLAGS="$FLAGS" "$@" >"work/$name.cfg.log" 2>&1 \
    || { tail -40 "work/$name.cfg.log"; exit 1; }
  ninja -C "work/$name" >"work/$name.log" 2>&1 || { tail -60 "work/$name.log"; exit 1; }
  # The files it was compiled from, headers included. The C and C++ compilers
  # reported them to ninja; for assembler files ninja has nothing, so NASM is asked.
  { ninja -C "work/$name" -t deps | sed -n 's/^    //p'; python3 scripts/asm_deps.py "work/$name"; } \
    | sort -u > "work/deps/$name.txt"
  endstep
}
install() { ninja -C "work/$1" install >>"work/$1.log" 2>&1 || { tail -40 "work/$1.log"; exit 1; }; }

# Of the objects that make built: every file each was made from.
record_make() { find "work/$1" -name '*.d' -exec cat {} + | tr ' \\' '\n\n' | grep -vE ':$|^$' | sort -u > "work/deps/$1.txt"; }

with_cmake zlib zlib -DZLIB_BUILD_SHARED=OFF -DZLIB_BUILD_TESTING=OFF
install zlib
# zlib calls its static library libzs on Windows; everybody else asks for libz.
cp "$PREFIX/lib/libzs.a" "$PREFIX/lib/libz.a"

with_cmake libvpl libvpl -DBUILD_TOOLS=OFF -DBUILD_EXAMPLES=OFF -DBUILD_TESTS=OFF -DINSTALL_EXAMPLES=OFF
install libvpl
# It is C++, and its file for pkg-config doesn't say so.
sed -i 's/^Libs: \(.*-lvpl\) .*/Libs: \1 -lole32 -lgdi32 -luuid -lc++ -lunwind/' "$PREFIX/lib/pkgconfig/vpl.pc"

# Headers only. They are checked through the list of the FFmpeg files that use them.
make -C src/nv-codec-headers PREFIX="$PREFIX" DESTDIR= install >/dev/null
cp -r src/amf/amf/public/include "$PREFIX/include/AMF"

step x264
mkdir -p work/x264
( cd work/x264
  [ -f config.mak ] || CC=$HOST-clang ../../src/x264/configure --host=$HOST --cross-prefix=$HOST- --prefix="$PREFIX" \
    --enable-static --disable-cli --disable-opencl --enable-pic --extra-cflags="-ffile-prefix-map=$ROOT=." > configure.log 2>&1 \
    || { tail -30 configure.log config.log; exit 1; }
  # x264 itself asks for -MMD, which leaves out the system's headers.
  make -j"$(nproc)" DEPFLAGS='-MD -MF $(@:.o=.d)' install > make.log 2>&1 || { tail -60 make.log; exit 1; }
)
record_make x264
endstep

# 10 bits is a build of its own, and the 8-bit one hands 10-bit pictures to it.
X265=(-DENABLE_SHARED=OFF -DENABLE_CLI=OFF)
with_cmake x265-10bit x265/source "${X265[@]}" -DHIGH_BIT_DEPTH=ON -DEXPORT_C_API=OFF
with_cmake x265 x265/source "${X265[@]}" -DLINKED_10BIT=ON -DEXTRA_LIB=x265-10bit.a -DEXTRA_LINK_FLAGS="-L$PREFIX/lib"
install x265
$HOST-ar -M <<EOF
CREATE $PREFIX/lib/libx265.a
ADDLIB work/x265/libx265.a
ADDLIB work/x265-10bit/libx265.a
SAVE
END
EOF

# program <name> <configure options>
program() {
  local name=$1; shift
  step "$name"
  mkdir -p "work/$name"
  ( cd "work/$name"
    [ -f config.h ] || ../../src/ffmpeg/configure --arch=x86_64 --target-os=mingw64 \
      --enable-cross-compile --cross-prefix=$HOST- --cc=$HOST-clang --cxx=$HOST-clang++ \
      --pkg-config=pkg-config --pkg-config-flags=--static --extra-version="anime-dl-${VERSION##*-}" \
      --extra-cflags="$FLAGS" --extra-ldflags="-static -L$PREFIX/lib -Wl,--no-insert-timestamp,-Map,$name.map" \
      "${BOTH[@]}" "$@" > configure.log 2>&1 || { tail -n 30 configure.log; tail -n 30 ffbuild/config.log; exit 1; }
    # A name that FFmpeg doesn't know is only a warning there.
    if grep -E 'WARNING|did not match' configure.log; then exit 1; fi
    make -j"$(nproc)" "$name.exe" > make.log 2>&1 || { grep -E 'error|undefined' make.log | head -40; exit 1; }
  )
  record_make "$name"
  cp "work/$name/$name.exe" out/
  $HOST-strip "out/$name.exe"
  endstep
}
program ffmpeg "${FFMPEG_ONLY[@]}"
program ffprobe "${FFPROBE_ONLY[@]}"

HOST=$HOST python3 scripts/check_programs.py
