#!/bin/sh
set -eu
cd "$(dirname "$0")"
sha256sum -c sdk.sha256
echo 'b1df1ce4875d5ebaab103acbf1745801c9c9d4ec9a98b6d4de8932b3c6ca03f2  qwen-0.8b.rkllm' | sha256sum -c -
exec timeout 75 ./rkllm_cli ./qwen-0.8b.rkllm '请只用数字回答，17加25等于多少？'
