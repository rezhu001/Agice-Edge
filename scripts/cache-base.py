#!/usr/bin/env python3
"""Run as the board user. Prepare the signed file mirror for install-cached."""
import hashlib
import lzma
import os
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlparse

ROOT = Path.home() / "agice-edge/cache/bookworm"
MIRROR = ROOT / "mirror"
SITES = ("mirrors.aliyun.com", "mirrors.tuna.tsinghua.edu.cn", "deb.debian.org")
SUITES = (("debian", "bookworm"), ("debian-security", "bookworm-security"))
KEYRING = "/usr/share/keyrings/debian-archive-keyring.gpg"
PACKAGES = ("podman uidmap slirp4netns fuse-overlayfs openssl openssh-server openssh-client "
            "ca-certificates libssl3 curl libcurl4 libnghttp2-14 libexpat1 git").split()


def prepare_apt():
    for subdir in ("lists/partial", "archives/partial"):
        (ROOT / subdir).mkdir(parents=True, exist_ok=True)
    sources = ROOT / "cache-base.list"
    sources.write_text("".join(
        f"deb [arch=arm64 signed-by={KEYRING}] https://{SITES[0]}/{prefix} {suite} main\n"
        for prefix, suite in SUITES))
    options = [
        f"Dir::Etc::sourcelist={sources}", "Dir::Etc::sourceparts=-",
        f"Dir::State::lists={ROOT}/lists", f"Dir::Cache::archives={ROOT}/archives",
        "Dir::Cache::pkgcache=", "Dir::Cache::srcpkgcache=", "Acquire::Languages=none",
        "Acquire::ForceIPv4=true", "Acquire::Retries=2", "APT::Update::Error-Mode=any",
        "Acquire::IndexTargets::deb::DEP-11::DefaultEnabled=false",
        "Acquire::IndexTargets::deb::DEP-11-icons::DefaultEnabled=false",
        "Acquire::IndexTargets::deb::DEP-11-icons-small::DefaultEnabled=false",
    ]
    apt = ["apt-get", *[arg for option in options for arg in ("-o", option)]]
    subprocess.run([*apt, "update"], check=True)
    plan = subprocess.check_output([*apt, "-qq", "-y", "--no-install-recommends",
                                    "--no-remove", "--download-only", "--print-uris",
                                    "install", *PACKAGES], text=True)
    wanted = {}
    for url in re.findall(r"^'([^']+)'", plan, re.M):
        key = unquote(urlparse(url).path.removeprefix("/"))
        if not key.startswith(("debian/pool/", "debian-security/pool/")) or ".." in key.split("/"):
            raise ValueError(f"Unexpected package path: {key}")
        wanted[key] = None
    return wanted


def matches(path, digest):
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == digest


def fetch(key, digest, target):
    for path in {target, MIRROR / key}:
        if matches(path, digest):
            if path != target:
                shutil.copyfile(path, target)
            return
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".part")
    for site in SITES:
        cmd = ["curl", "-4", "-fsSL", "--proto", "=https", "--connect-timeout", "10",
               "--max-time", "180", "-o", str(tmp), f"https://{site}/{key}"]
        if subprocess.run(cmd).returncode == 0 and matches(tmp, digest):
            tmp.replace(target)
            print("checked", target.name, flush=True)
            return
    raise RuntimeError(f"Download or SHA256 verification failed: {key}")


def stage_index(stage, prefix, suite, wanted):
    # APT has verified this InRelease. Check both encodings against its SHA256 entries.
    base = f"{prefix}/dists/{suite}"
    index = "main/binary-arm64/Packages"
    release = stage / base / "InRelease"
    packages = stage / base / index
    packages.parent.mkdir(parents=True)
    shutil.copyfile(ROOT / "lists" / f"{SITES[0]}_{prefix}_dists_{suite}_InRelease", release)
    sums = {key: sha for sha, key in re.findall(
        r"^ +([a-f0-9]{64}) +\d+ +(\S+)$", release.read_text(), re.M)}
    compressed = packages.with_suffix(".xz")
    fetch(f"{base}/{index}.xz", sums[index + ".xz"], compressed)
    with lzma.open(compressed) as src, packages.open("wb") as dest:
        shutil.copyfileobj(src, dest)
    if not matches(packages, sums[index]):
        raise ValueError(f"Packages SHA256 mismatch: {suite}")
    with packages.open() as stream:
        key = digest = None
        for line in stream:
            if line == "\n":
                key = digest = None
            elif line.startswith("Filename: "):
                key = prefix + "/" + line.split()[1]
            elif line.startswith("SHA256: "):
                digest = line.split()[1]
            if digest and key in wanted:
                wanted[key] = digest


def main():
    os.umask(0o077)
    (Path.home() / "agice-edge/logs").mkdir(parents=True, exist_ok=True)
    wanted = prepare_apt()
    with TemporaryDirectory(dir=ROOT) as work:
        stage = Path(work)
        for prefix, suite in SUITES:
            stage_index(stage, prefix, suite, wanted)
        missing = [key for key, digest in wanted.items() if not digest]
        if missing:
            raise ValueError(f"No signed SHA256 for: {missing}")
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(lambda key: fetch(key, wanted[key], MIRROR / key), wanted))
        for path in stage.rglob("*"):
            if path.is_file():
                dest = MIRROR / path.relative_to(stage)
                dest.parent.mkdir(parents=True, exist_ok=True)
                path.replace(dest)
    print("Verified both signed indexes and", len(wanted), "package downloads")


if __name__ == "__main__":
    main()
