#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
mkdir -p .local
cd .local
export PATH="/usr/local/cuda/bin:$PATH"
for tool in git cmake nvcc uv curl sha256sum; do
    command -v "$tool" >/dev/null || { echo "Missing: $tool" >&2; exit 1; }
done

checkout() {
    local repo=$1 rev=$2 dir=${1##*/}
    if [[ ! -d "$dir/.git" ]]; then
        git init -q "$dir"
        git -C "$dir" remote add origin "https://github.com/$repo.git"
    fi
    if [[ $(git -C "$dir" rev-parse HEAD 2>/dev/null || true) != "$rev" ]]; then
        git -C "$dir" fetch --depth 1 origin "$rev"
        git -C "$dir" checkout --detach "$rev"
    fi
}
checkout NVIDIA/NOCA ccf20b80fa8633a611d3690a40a612aca763dc09
checkout ggml-org/llama.cpp 6a72ead8115d17ffe8d37bd32d49cd1135548f96
(cd NOCA/agent && uv sync --locked --no-dev)
cmake -S llama.cpp -B llama.cpp/build -DGGML_CUDA=ON \
    -DCMAKE_CUDA_ARCHITECTURES="${CUDA_ARCH:-native}" \
    -DLLAMA_BUILD_UI=OFF -DLLAMA_BUILD_TESTS=OFF -DCMAKE_BUILD_TYPE=Release
cmake --build llama.cpp/build -j "${JOBS:-8}" --target llama-server

fetch() {
    local file=$1 hash=$2
    if [[ ! -f "$file" ]]; then
        curl -fL --retry 4 -C - -o "$file.part" \
            "https://huggingface.co/unsloth/Muse-Glimmer-1.5-30B-GGUF/resolve/3fd47b689ebdc2e160b537717cae869a85e1811a/$file"
        echo "$hash  $file.part" | sha256sum -c -
        mv "$file.part" "$file"
    else
        echo "$hash  $file" | sha256sum -c -
    fi
}
fetch Muse-Glimmer-1.5-30B-UD-Q4_K_XL.gguf 638bff03d01a73b9a6efb869f8044e629f42664e947d1fc41956cdc192d584fa
fetch mmproj-Muse-Glimmer-1.5-30B-Q8_0.gguf c4710bf65bd1434e801932207a8912944b0b00153c748949fd76b266f7e5eb48
