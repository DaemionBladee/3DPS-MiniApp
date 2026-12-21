#!/bin/sh
# Build only libstdc++ from Alpine's GCC source, with its musl locale patch
# and five upstream security fixes. No downloads during compilation.
set -eu
cd /gcc
test "$(g++ -dumpfullversion)" = 15.2.0
tar -xJf gcc-15.2.0.tar.xz
cd gcc-15.2.0
patch --batch --fuzz=0 -p1 < ../0031-libstdc-do-not-throw-exceptions-for-non-C-locales-on.patch
for patchfile in ../1*.patch; do
    # Only apply the library hunk. The subsequent files are GCC's own tests.
    awk '/^diff --git / { if (++n > 1) exit } n == 1' "$patchfile" > ../change.diff
    patch --batch --fuzz=0 -p1 < ../change.diff
done
mkdir -p /fixed/headers/bits /fixed/headers/parallel /fixed/licenses
cp libstdc++-v3/include/bits/stl_bvector.h libstdc++-v3/include/bits/fstream.tcc /fixed/headers/bits/
cp libstdc++-v3/include/std/bitset /fixed/headers/
cp libstdc++-v3/include/parallel/search.h /fixed/headers/parallel/
cp COPYING3 COPYING.RUNTIME ../gcc.lock /fixed/licenses/
mkdir build
cd build
CXXFLAGS="-O2 -fstack-protector-strong -D_FORTIFY_SOURCE=2" \
LDFLAGS="-Wl,-z,relro,-z,now" ../libstdc++-v3/configure \
    --prefix=/usr --libdir=/usr/lib --disable-multilib --disable-nls \
    --disable-libstdcxx-pch --disable-werror --disable-symvers --enable-tls \
    --enable-threads=posix --enable-shared --disable-static --enable-__cxa_atexit
make -j"$BUILD_JOBS" > /gcc/build.log || { tail -30 /gcc/build.log; exit 1; }
cp -L src/.libs/libstdc++.so.6 /fixed/libstdc++.so.6
strip --strip-unneeded /fixed/libstdc++.so.6
readelf -d /fixed/libstdc++.so.6 | grep -F 'Library soname: [libstdc++.so.6]'
cd /fixed
sha256sum libstdc++.so.6 > licenses/library.sha256
