#!/bin/sh
set -eu
cd "$(dirname "$0")"
# The C API header uses the C++ spelling of stdint.h. The .c file includes its C equivalents.
sha256sum -c sdk.sha256
sed '/^#include <cstdint>$/d' rkllm.h > rkllm_c.h
gcc -Wall -Wextra -O2 -std=c11 -o rkllm_cli rkllm_cli.c -L. -lrkllmrt -Wl,-rpath,'$ORIGIN'
