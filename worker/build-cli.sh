#!/bin/sh
set -eu
cd /src
# Clang 22 tries to deduce the template argument from Eigen's lazy cast
# as well as the line. Supply the same line type explicitly at these calls.
sed -i 's/line_alg::distance_to_squared(line, origin/line_alg::distance_to_squared<LineType>(line, origin/' src/libslic3r/AABBTreeLines.hpp
sed -i -e 's/distance_to_infinite_squared(axis_at_0_0/distance_to_infinite_squared<Linef>(axis_at_0_0/' \
       -e 's/line_alg::distance_to(Linef(centroid/line_alg::distance_to<Linef>(Linef(centroid/' src/libslic3r/SupportSpotsGenerator.cpp
cat >> src/CMakeLists.txt <<'CMAKE'

find_package(NanoSVG REQUIRED)
target_link_libraries(PrusaSlicer PRIVATE NanoSVG::nanosvg NanoSVG::nanosvgrast)
CMAKE
CC=clang-22 CXX=clang++-22 cmake -G Ninja -S . -B /build \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr \
    -DCMAKE_POLICY_VERSION_MINIMUM=3.10 \
    -DCMAKE_CXX_FLAGS_RELEASE="-O1 -D_LARGEFILE64_SOURCE -DNDEBUG -fstack-protector-strong -D_FORTIFY_SOURCE=2 -ffp-contract=off" \
    -DCMAKE_EXE_LINKER_FLAGS="-Wl,-z,stack-size=8388608,--as-needed,-z,relro,-z,now" \
    -DOPENVDB_FIND_MODULE_PATH="/usr/lib/cmake/OpenVDB" \
    -DSLIC3R_GUI=OFF -DSLIC3R_FHS=ON -DSLIC3R_ENABLE_FORMAT_STEP=OFF \
    -DSLIC3R_BUILD_TESTS=OFF -DBUILD_TESTING=OFF
cmake --build /build --target PrusaSlicer --parallel "$BUILD_JOBS" -- -k 0
install -D -s /build/src/prusa-slicer /out/prusa-slicer
install -m 644 LICENSE debian/copyright /out/
ldd /out/prusa-slicer
/out/prusa-slicer --help | head -n 1
