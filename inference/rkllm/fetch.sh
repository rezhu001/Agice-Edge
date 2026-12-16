#!/bin/sh
# Run from an isolated work directory. Existing verified files can be reused.
set -eu
cd "$(dirname "$0")"
sdk=https://raw.githubusercontent.com/airockchip/rknn-llm/f7390530443bf84f0394255a449d7cbe81e69d1c/rkllm-runtime/Linux/librkllm_api
model=https://huggingface.co/HanzoHuang/Qwen3.5-0.8B-RKLLM/resolve/0bbd649860996d8d84424a3df1dd2f9c5c59f537/v1.3.1-8k/RK3588/Qwen3.5-0.8B_RK3588_w8a8.rkllm
fetch_file() {
    url=$1
    file=$2
    digest=$3
    if [ -e "$file" ]; then
        printf '%s  %s\n' "$digest" "$file" | sha256sum -c -
        return
    fi
    curl -fL --proto '=https' --proto-redir '=https' -C - --retry 3 --connect-timeout 20 \
        --speed-time 45 --speed-limit 4096 --output "$file.part" "$url"
    printf '%s  %s\n' "$digest" "$file.part" | sha256sum -c -
    mv "$file.part" "$file"
}
fetch_file "$sdk/aarch64/librkllmrt.so" librkllmrt.so f25e9b099db08aaacd0a3ac62b4697d3951d6ae61ae41ea09f6702cfa89eb32c
fetch_file "$sdk/include/rkllm.h" rkllm.h 4ad19442de58df1b7d1ed0884ed75b8d4b5107cc4e75b7e44900b1f95a32c57c
fetch_file "$model" qwen-0.8b.rkllm b1df1ce4875d5ebaab103acbf1745801c9c9d4ec9a98b6d4de8932b3c6ca03f2
