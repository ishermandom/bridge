#!/bin/bash
# Copyright 2026 Ilya Sherman (ishermandom@)
# SPDX-License-Identifier: MIT

# Builds Bo Haglund's double-dummy solver (DDS 3, Apache-2.0) as a
# single-threaded WebAssembly module for the browser.
#
# Single-threaded on purpose: the upstream WebAssembly build uses threads, which
# need `SharedArrayBuffer` and so cross-origin isolation headers that free
# static hosts such as GitHub Pages cannot send. The app gets its parallelism by
# running one copy of this module per Web Worker instead.
#
# Requires `em++` on `PATH` (for example, after `source emsdk_env.sh`). Fetches
# the solver source at a pinned commit into a git-ignored cache, then writes
# `dds.mjs` and `dds.wasm` into the git-ignored `src/generated/dds/`.
#
# `build.sh native` instead builds a native shared library with the system C++
# compiler, `dds/.cache/libdds.dylib` (or `.so`), for the Python tools in
# `tools/` to call through `ctypes`.

script_dir=$(cd "$(dirname "$0")" && pwd)
scratch_dir=$(dirname "$script_dir")

dds_commit=9c41963489595c7bad4fc0e6adf2213e73fa9910
dds_url="https://github.com/dds-bridge/dds/archive/$dds_commit.tar.gz"
source_dir="$script_dir/.cache/dds-$dds_commit"
output_dir="$scratch_dir/src/generated/dds"

# `${1:-wasm}`: the first argument, or `wasm` when none is given.
mode="${1:-wasm}"
if [ "$mode" != wasm ] && [ "$mode" != native ]; then
  echo "build.sh: unknown mode '$mode'; expected 'wasm' or 'native'" >&2
  exit 2
fi
if [ "$mode" = wasm ] && ! command -v em++ > /dev/null; then
  echo "build.sh: em++ not found on PATH; activate emsdk first" >&2
  exit 1
fi

if [ ! -d "$source_dir" ]; then
  mkdir -p "$script_dir/.cache"
  archive="$script_dir/.cache/dds-$dds_commit.tar.gz"
  if ! curl -sSfL "$dds_url" -o "$archive"; then
    echo "build.sh: failed to download $dds_url" >&2
    exit 1
  fi
  # The archive unpacks to `dds-<commit>/`, which is exactly `source_dir`.
  if ! tar xzf "$archive" -C "$script_dir/.cache"; then
    echo "build.sh: failed to unpack $archive" >&2
    exit 1
  fi
  rm "$archive"
fi

library_dir="$source_dir/library/src"

# Every library source except the solver's own tests. `find -print0` with
# `read -d ''` keeps each path whole even if it contained spaces.
sources=()
while IFS= read -r -d '' source; do
  sources+=("$source")
done < <(find "$library_dir" -name '*.cpp' -not -path '*/tests/*' -print0)

if [ "$mode" = native ]; then
  library_suffix=so
  if [ "$(uname)" = Darwin ]; then
    library_suffix=dylib
  fi
  native_library="$script_dir/.cache/libdds.$library_suffix"
  c++ -O3 -std=c++20 -shared -fPIC \
    -I"$library_dir" -I"$library_dir/api" \
    "${sources[@]}" \
    -o "$native_library"
  native_status=$?
  if [ "$native_status" -ne 0 ]; then
    echo "build.sh: c++ failed with status $native_status" >&2
    exit "$native_status"
  fi
  echo "build.sh: wrote $native_library"
  exit 0
fi

# The solver's C interface, plus the allocator for passing structs in.
exported_functions="['_dds_c_create_solvercontext','_dds_c_solve_board'"
exported_functions+=",'_dds_c_calc_dd_table','_malloc','_free']"

mkdir -p "$output_dir"
# `STACK_SIZE`: the table computation keeps batch structures of about 70 KB on
# the stack, past Emscripten's 64 KB default.
em++ -O3 -std=c++20 \
  -I"$library_dir" -I"$library_dir/api" \
  "${sources[@]}" \
  -sMODULARIZE=1 -sEXPORT_ES6=1 -sEXPORT_NAME=createDdsModule \
  -sENVIRONMENT=web,worker,node \
  -sALLOW_MEMORY_GROWTH=1 -sSTACK_SIZE=4MB \
  "-sEXPORTED_FUNCTIONS=$exported_functions" \
  "-sEXPORTED_RUNTIME_METHODS=['HEAP32','HEAPU32']" \
  -o "$output_dir/dds.mjs"
build_status=$?

if [ "$build_status" -ne 0 ]; then
  echo "build.sh: em++ failed with status $build_status" >&2
  exit "$build_status"
fi

# The site links the solver's license, as Apache-2.0 asks of redistributions.
cp "$source_dir/LICENSE" "$output_dir/LICENSE.txt"

# TypeScript needs a declaration beside the glue; the wrapper in
# `src/solver/doubleDummy.ts` supplies the detailed types.
cat > "$output_dir/dds.d.mts" << 'EOF'
export default function createDdsModule(options?: object): Promise<unknown>;
EOF

echo "build.sh: wrote dds.mjs, dds.wasm, and dds.d.mts to $output_dir"
