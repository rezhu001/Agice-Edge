#!/usr/bin/env python3
"""Cache the verified upstream Linux ARM64 Open WebUI slim image as an OCI archive."""
import concurrent.futures
import hashlib
from http.client import IncompleteRead
import json
from pathlib import Path
import shutil
import tarfile
import time
from urllib.request import Request, urlopen

REPO = "open-webui/open-webui"
TAG = "v0.14.0-slim"
DIGEST = "sha256:10b3cbb0e6c293e56c9c1c5c701bd7e8ea3c6d7eeea9dd8fd27652c386801ccc"
cache = Path(".local/cache/webui")
blobs = cache / "blobs/sha256"


def fetch(digest, kind="blobs", size=None):
    algo, sha = digest.split(":")
    if algo != "sha256" or len(sha) != 64 or not sha.isalnum():
        raise ValueError("Invalid OCI digest")
    path = blobs / sha
    tmp = path.with_suffix(".part")
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == sha:
        return path
    for attempt in range(4):
        try:
            # The network may truncate a layer at 50 MiB. Resume only with a valid range.
            while True:
                start = tmp.stat().st_size if size and tmp.exists() else 0
                if size and start == size:
                    break
                if size and start > size:
                    start = 0
                request = Request(f"https://ghcr.io/v2/{REPO}/{kind}/{digest}")
                request.add_unredirected_header("Authorization", "Bearer " + token)
                request.add_header("Accept", "application/vnd.oci.image.manifest.v1+json" if kind == "manifests" else "*/*")
                if size and (start or size > 32 * 2**20):
                    end = min(start + 32 * 2**20, size) - 1
                    request.add_header("Range", f"bytes={start}-{end}")
                with urlopen(request, timeout=75) as source:
                    if source.status == 206:
                        if not source.headers.get("Content-Range", "").startswith(f"bytes {start}-"):
                            raise ValueError("Unexpected OCI byte range")
                    elif start:
                        raise ValueError("OCI registry ignored range request")
                    with tmp.open("ab" if start else "wb") as dest:
                        shutil.copyfileobj(source, dest, 256 * 1024)
                if size is None or tmp.stat().st_size == size:
                    break
                if not start < tmp.stat().st_size < size:
                    raise ValueError("Unexpected OCI layer size")
            if hashlib.sha256(tmp.read_bytes()).hexdigest() != sha:
                raise ValueError("OCI digest mismatch")
            tmp.replace(path)
            print("verified", sha[:12], path.stat().st_size, flush=True)
            return path
        except (OSError, IncompleteRead, ValueError) as error:
            if isinstance(error, ValueError) and tmp.exists():
                tmp.replace(path.with_suffix(".invalid"))
            if attempt == 3:
                raise
            time.sleep(2**attempt)


def fetch_layer(layer):
    return fetch(layer["digest"], size=layer["size"])


if __name__ == "__main__":
    blobs.mkdir(parents=True, exist_ok=True)
    with urlopen(f"https://ghcr.io/token?service=ghcr.io&scope=repository:{REPO}:pull", timeout=30) as res:
        token=json.load(res)["token"]
    manifest=fetch(DIGEST,"manifests")
    info=json.loads(manifest.read_bytes())
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        layers = {layer["digest"]: layer for layer in info["layers"] + [info["config"]]}
        files = list(pool.map(fetch_layer, layers.values()))
    platform=json.loads(fetch(info["config"]["digest"]).read_bytes())
    if platform["architecture"] != "arm64" or platform["os"] != "linux":
        raise ValueError("Wrong platform")
    ref={"mediaType":info["mediaType"],"digest":DIGEST,"size":manifest.stat().st_size,
         "annotations":{"org.opencontainers.image.ref.name":f"ghcr.io/{REPO}:{TAG}"}}
    (cache/"index.json").write_text(json.dumps({"schemaVersion":2,"manifests":[ref]}))
    (cache/"oci-layout").write_text(json.dumps({"imageLayoutVersion":"1.0.0"}))
    archive=cache.parent/"open-webui-arm64.tar"
    with tarfile.open(archive,"w") as tar:
        for file in files+[manifest,cache/"index.json",cache/"oci-layout"]:
            tar.add(file,arcname=str(file.relative_to(cache)))
    print(archive,archive.stat().st_size)
