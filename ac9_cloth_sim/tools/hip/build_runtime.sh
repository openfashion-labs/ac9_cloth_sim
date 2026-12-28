#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Build the Fedora ROCm 7.2 worker independently of Blender's Python.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
if [[ "${1:-}" != --work-dir || $# != 2 ]]; then
    echo 'Usage: bash tools/hip/build_runtime.sh --work-dir /absolute/new-empty-worker' >&2
    exit 2
fi
root="$2"
if [[ "$root" != /* || -L "$root" || ( -e "$root" && ! -d "$root" ) ]]; then
    echo 'Use an absolute, unlinked, new empty work directory.' >&2
    exit 2
fi
if [[ -d "$root" && -n "$(find "$root" -mindepth 1 -maxdepth 1 -print -quit)" ]]; then
    echo 'Existing work directories and environments are never overwritten.' >&2
    exit 2
fi
for variable in $(compgen -e); do
    case "$variable" in
        HIP_VISIBLE_DEVICES) ;;
        PYTHON*|PIP_*|GIT_*|AC9_*|NEWTON_*|WP_*|WARP_*|PM_*|UV_*|HIP_PATH|ROCM_*) unset "$variable" ;;
    esac
done
export UV_PYTHON_DOWNLOADS=never PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
export PIP_CONFIG_FILE=/dev/null
mkdir -p "$root/tmp"
root="$(cd "$root" && pwd)"
cd "$root"
export TEMP="$root/tmp" TMP="$root/tmp" TMPDIR="$root/tmp"
export XDG_CACHE_HOME="$root/xdg-cache" CUDA_CACHE_PATH="$root/cuda-cache"
build="$root/.venv/hip-build"
python="$root/.venv/hip/bin/python"
arch="${HIP_ARCH:-}"
if [[ -z "$arch" ]]; then
    mapfile -t devices < <(rocm_agent_enumerator | sed -n '/^gfx000$/d; /^gfx[[:alnum:]]*$/p' | sort -u)
    if (( ${#devices[@]} != 1 )); then
        echo "Set HIP_ARCH to the target AMD architecture (for example gfx1030)." >&2
        exit 1
    fi
    arch="${devices[0]}"
fi
version="$(rpm -q --qf '%{VERSION}' rocm-hip-devel)"
if [[ "$version" != 7.2.* ]]; then
    echo "This Fedora build uses ROCm 7.2 headers. Found rocm-hip-devel $version." >&2
    exit 1
fi
mkdir -p "$build"
export UV_CACHE_DIR="$build/uv-cache" CCACHE_DIR="$build/ccache"
export PM_PACKAGES_ROOT="$build/packman" WARP_CACHE_PATH="$build/kernel-cache"
uv venv --python 3.12 "$root/.venv/hip"
uv pip install --python "$python" numpy==2.5.5 setuptools==84.2.1 wheel==0.48.0

checkout() {
    local name="$1" url="$2" rev="$3" dir="$build/$1"
    if [[ ! -d "$dir/.git" ]]; then
        git init -q "$dir"
    fi
    if ! git -C "$dir" rev-parse --verify HEAD >/dev/null 2>&1; then
        git -C "$dir" fetch --depth 1 "$url" "$rev"
        git -C "$dir" checkout -q --detach "$rev"
    fi
    if [[ "$(git -C "$dir" rev-parse HEAD)" != "$rev" ]]; then
        echo "$name in $dir has a different revision. Expected $rev." >&2
        return 1
    fi
}
checkout warp https://github.com/AMD-Ecosystem/warp.git a4494aa94ab680de712111c5786c7695e14ff5a2
checkout hipcub https://github.com/ROCm/hipCUB.git 51e547450af548d1e8d9354505687b67b04f2d7c
checkout rocprim https://github.com/ROCm/rocPRIM.git a272f74a01fa2160763122f85ade1b411f407924
checkout rocthrust https://github.com/ROCm/rocThrust.git ed551d53d9bac8fd55b2a7fc62683946e33060a0
for patch in "$here/fedora-link.patch" "$here/hip-zero-memset.patch"; do
    if ! git -C "$build/warp" apply --reverse --check "$patch" 2>/dev/null; then
        git -C "$build/warp" apply "$patch"
    fi
done

# Instantiate the version headers from the pinned 4.2.0 header-only libraries.
for template in "$build/rocprim/rocprim/include/rocprim/rocprim_version.hpp.in" \
                "$build/hipcub/hipcub/include/hipcub/hipcub_version.hpp.in" \
                "$build/rocthrust/thrust/rocthrust_version.hpp.in"; do
    sed -E 's/@[a-z]+_VERSION_NUMBER@/400200/g; s/@[a-z]+_VERSION_MAJOR@/4/g;
            s/@[a-z]+_VERSION_MINOR@/2/g; s/@[a-z]+_VERSION_PATCH@/0/g' \
        "$template" > "${template%.in}"
done
export CPLUS_INCLUDE_PATH="$build/rocprim/rocprim/include:$build/hipcub/hipcub/include:$build/rocthrust"

# Warp expects headers, libraries and the ROCm compiler under one root.
sdk="$build/rocm"
mkdir -p "$sdk/.info"
for layout in 'include /usr/include' 'lib /usr/lib64' 'llvm /usr/lib64/rocm/llvm'; do
    read -r name path <<< "$layout"
    [[ -e "$sdk/$name" ]] || ln -s "$path" "$sdk/$name"
done
printf '%s\n' "$version" > "$sdk/.info/version"
"$python" "$build/warp/build_lib.py" --rocm-path "$sdk" --hip-arch "$arch" \
    --no-use-libmathdx -j "${BUILD_JOBS:-6}"
# Use the compiled system-SDK runtime in place. Its marker locates the Fedora HIP libraries.
uv pip install --python "$python" --no-deps --no-build-isolation \
    --config-settings editable_mode=compat --editable "$build/warp"
uv pip install --python "$python" --no-deps newton==1.6.0
"$python" - "$root" "$python" "$sdk" "$arch" "$build/warp" <<'PY'
import json,sys
from pathlib import Path
root,python,sdk,arch,warp=sys.argv[1:]
(Path(root)/'build_report.json').write_text(json.dumps(dict(worker_python=python,sdk=sdk,arch=arch,
    warp_root=warp,built=True,gpu_tested=False),indent=2)+'\n',encoding='utf-8')
PY
"$python" "$here/check_gpu.py" --worker "$root" --output-dir "$root/gpu-check"
printf 'Newton Python: %s\n' "$python"
