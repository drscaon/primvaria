#!/usr/bin/env bash
# Builds the CPU part of the open-source PhysX SDK from NVIDIA's source, and runner.cpp with it.
#
#   scripts/physx_sdk/build.sh FOLDER     # writes FOLDER/runner; about 5 minutes on two cores
#
# Needs git, CMake, Ninja and a C++17 compiler (Linux, x86_64). Nothing here uses CUDA or a GPU. A
# second run only compiles runner.cpp: it finds the SDK in FOLDER/sdk (21 MB, all that CI keeps).
set -euo pipefail
COMMIT=f87feb8a733d81fe168e427656bdcc11be104187 # PhysX 5.13.0
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$1"
cd "$1"
if [ ! -f sdk/commit ] || [ "$(cat sdk/commit)" != "$COMMIT" ]; then
  rm -rf source build sdk
  git init -q source
  git -C source remote add origin https://github.com/NVIDIA-Omniverse/PhysX
  git -C source sparse-checkout set physx # the SDK alone, without the importer and the samples' data
  git -C source fetch -q --depth 1 --filter=blob:none origin "$COMMIT"
  git -C source checkout -q FETCH_HEAD
  cmake -S source/physx -B build -G Ninja -DPHYSX_PRESET=linux-gcc-cpu-only -DCMAKE_BUILD_TYPE=release \
    -DPX_BUILDSNIPPETS=OFF -DPX_BUILDPVDRUNTIME=OFF -DPX_GENERATE_STATIC_LIBRARIES=ON > cmake.log
  ninja -C build > ninja.log
  mkdir sdk
  cp -r source/physx/include source/physx/lib/bin/linux.x86_64/release/*.a source/LICENSE.md sdk/
  echo "$COMMIT" > sdk/commit
fi
g++ -O2 -std=c++17 -DNDEBUG -DPX_PHYSX_STATIC_LIB "$here/runner.cpp" -Isdk/include -o runner -Lsdk \
  -Wl,--start-group -lPhysXExtensions_static_64 -lPhysX_static_64 -lPhysXPvdSDK_static_64 \
  -lPhysXCommon_static_64 -lPhysXFoundation_static_64 -Wl,--end-group -lpthread -ldl
echo "$1/runner"
