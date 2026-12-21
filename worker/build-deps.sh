#!/bin/sh
set -eu
cd /deps
for name in heatshrink nanosvg libbgcode; do
    (
        cd "$name"
        while read -r patchfile; do
            patch --batch --fuzz=0 -p1 < "debian/patches/$patchfile"
        done < debian/patches/series
        cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release \
            -DCMAKE_POLICY_VERSION_MINIMUM=3.10 -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
            -DBUILD_SHARED_LIBS=OFF -DBUILD_TESTING=OFF -DLibBGCode_BUILD_TESTS=OFF \
            -DLibBGCode_BUILD_CMD_TOOL=OFF
        cmake --build build --parallel "$BUILD_JOBS"
        cmake --install build
        mkdir -p "/out/licenses/$name"
        cp LICENSE* debian/copyright "/out/licenses/$name/"
    )
done
