#!/usr/bin/env bash
# Save the official fixture alongside smoke.py. Do not overwrite different files.
set -euo pipefail
cd -- "$(dirname -- "$0")"
base=https://raw.githubusercontent.com/airockchip/rknn-toolkit2/2c723177a94fac65cbc036d722907ddbc91980cf/rknn-toolkit-lite2/examples/resnet18
fetch_sample() {
  local name=$1 digest=$2 blob=$3 tmp
  if [[ ! -e $name ]]; then
    tmp=$(mktemp "./$name.XXXXXXXX")
    if ! curl -fsSL --connect-timeout 10 --max-time 90 -o "$tmp" "$base/$name"; then
      curl -fsSL --connect-timeout 10 --max-time 600 -H 'Accept: application/vnd.github.raw+json' \
        -o "$tmp" "https://api.github.com/repos/airockchip/rknn-toolkit2/git/blobs/$blob"
    fi
    printf '%s  %s\n' "$digest" "$tmp" | sha256sum -c -
    mv -n -- "$tmp" "$name"
  fi
  printf '%s  %s\n' "$digest" "$name" | sha256sum -c -
}
fetch_sample resnet18_for_rk3588.rknn f56ade1677a2081e4bd8dbc84541b6d5da64654244c4ecb04f59f8d5c13006bf c3ea1d0df24c3528ab1a362050542e57fa9d566c
fetch_sample space_shuttle_224.jpg a827cc9060d15cd34b1b5ac512f4d6d8366416a5874a2075951991cbacef78d4 97bbb2cc48fdcc19dca93bf574f50072cd2ab4b1
