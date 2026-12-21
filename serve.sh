#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.local"
umask 077
export LD_LIBRARY_PATH="$PWD/llama.cpp/build/bin:$PWD/cuda/nvidia/cublas/lib:$PWD/cuda/nvidia/cuda_runtime/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec llama.cpp/build/bin/llama-server \
    -m Muse-Glimmer-1.5-30B-UD-Q4_K_XL.gguf \
    --mmproj mmproj-Muse-Glimmer-1.5-30B-Q8_0.gguf \
    --host 127.0.0.1 --port 18930 --alias muse-glimmer \
    -ngl 99 -c 65536 -np 1 --jinja --reasoning-effort low 2> >(tee -a server.log >&2)
