"""Read-only ARM Linux inventory. Run locally, or send to python3 -B - over SSH."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess


def read(path):
    try:
        return Path(path).read_text().rstrip("\0\n")
    except OSError:
        return None


def run(*command):
    try:
        return subprocess.check_output(command, text=True, stderr=subprocess.DEVNULL,
                                       timeout=12).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def module_states(root, names):
    # Some vendor images ship root-only modules.dep.bin. Don't infer absence from modprobe.
    files = {p.name.split(".ko", 1)[0].replace("-", "_")
             for p in root.glob("**/*.ko*") if p.is_file()}
    return {name: ("active" if Path("/sys/module", name).is_dir() else
                   "file_present" if name in files else "not_confirmed")
            for name in names}


def check_url(url):
    # HTTP 401 on /v2/ indicates the registry replied and requested authentication.
    result = run("curl", "-4", "-sS", "--connect-timeout", "5", "--max-time", "8",
                 "-o", "/dev/null", "-w", "%{http_code} %{local_ip}", url)
    return url, result or "request_failed"


def collect(online):
    k = platform.release()
    memory = {line.split(":")[0]: int(line.split()[1])
              for line in read("/proc/meminfo").splitlines()
              if line.startswith(("MemTotal:", "MemAvailable:"))}
    disk = shutil.disk_usage("/")
    packages = {}
    for pkg in ("rknpu2-rk3588", "python3-rknnlite2", "openssh-server", "podman", "openssl", "curl", "git"):
        packages[pkg] = run("dpkg-query", "-W", "-f=${Version}", pkg)
    data = {
        "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "hostname": platform.node(), "board": read("/proc/device-tree/model"),
        "debian": read("/etc/debian_version"), "kernel": k, "arch": platform.machine(),
        "cpus": os.cpu_count(), "memory_KiB": memory,
        "root": run("findmnt", "-n", "-o", "SOURCE,FSTYPE", "/"),
        "root_GiB": {field: round(getattr(disk, field) / 2**30, 2) for field in ("total", "free")},
        "kernel_dpkg_owner": run("dpkg-query", "-S", "/boot/vmlinuz-" + k),
        "ntp_synced": run("timedatectl", "show", "-p", "NTPSynchronized", "--value"),
        "system_state": run("systemctl", "show", "-p", "SystemState", "--value"),
        "ipv4": (run("ip", "-br", "-4", "address") or "").splitlines(),
        "routes": (run("ip", "-4", "route") or "").splitlines(),
        "ipv4_forward": read("/proc/sys/net/ipv4/ip_forward"),
        "cgroup_v2": read("/sys/fs/cgroup/cgroup.controllers"),
        "modules": module_states(Path("/lib/modules") / k,
                                 ("overlay", "bridge", "br_netfilter", "vxlan", "veth", "nf_nat", "nf_conntrack")),
        "services": {s: run("systemctl", "show", s + ".service", "-p", "LoadState",
                            "-p", "ActiveState", "--value") for s in ("ssh", "docker", "containerd", "k3s", "k3s-agent")},
        "user_linger": run("loginctl", "show-user", str(os.getuid()), "-p", "Linger", "--value"),
        "agice_services": {
            name: dict(line.split("=", 1) for line in
                       (run("systemctl", "--user", "show", name + ".service", "-p", "ActiveState",
                            "-p", "UnitFileState") or "").splitlines() if "=" in line)
            for name in ("agice-monitor", "agice-llama", "agice-4b", "agice-webui")
        },
        "rknpu_driver": read("/sys/module/rknpu/version"),
        "npu_render": [str(p.resolve()) for p in Path("/dev/dri/by-path").glob("*npu-render")],
        "packages": packages,
    }
    if online:
        urls = ("https://deb.debian.org/debian/dists/bookworm/InRelease",
                "https://deb.debian.org/debian-security/dists/bookworm-security/InRelease",
                "https://get.k3s.io/", "https://registry-1.docker.io/v2/", "https://ghcr.io/v2/")
        with ThreadPoolExecutor(max_workers=4) as pool:
            data["http_ipv4"] = dict(pool.map(check_url, urls))
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--online", action="store_true", help="Also check HTTPS endpoints over IPv4")
    print(json.dumps(collect(parser.parse_args().online), ensure_ascii=False, indent=2))
