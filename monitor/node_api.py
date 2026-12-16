"""Read-only local monitor for Agice Edge. No shell commands or outbound requests."""
import asyncio
from contextlib import asynccontextmanager, closing, suppress
from http.client import HTTPConnection, HTTPException
import json
import logging
import os
from pathlib import Path
import shutil
import sqlite3
import time

from fastapi import FastAPI, HTTPException as APIError, Query
from fastapi.responses import HTMLResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

INTERVAL = 30
KEEP = 2880
DB = Path(os.environ.get("AGICE_DB", "~/.local/state/agice/metrics.sqlite3")).expanduser()
HTML = Path(__file__).with_name("dashboard.html")
LOG = logging.getLogger("uvicorn.error")


def text(path):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return ""


def cpu_ticks():
    # First eight columns exclude guest time, already accounted for in user/nice.
    first = text("/proc/stat").partition("\n")[0].split()
    if not first or first[0] != "cpu" or len(first) < 9:
        return None
    values = list(map(int, first[1:9]))
    return sum(values), values[3] + values[4]


def cpu_usage(before, after):
    if before and after and after[0] > before[0]:
        fraction = 1 - (after[1] - before[1]) / (after[0] - before[0])
        return round(100 * max(0, min(1, fraction)), 1)
    return None


def model_health(port=8080):
    # Fixed loopback target. No proxy, redirect, prompt, or model inference.
    conn = HTTPConnection("127.0.0.1", port, timeout=1.5)
    try:
        conn.request("GET", "/health")
        with conn.getresponse() as response:
            return "ok" if response.status == 200 else "unavailable"
    except (OSError, HTTPException):
        return "unavailable"
    finally:
        conn.close()


def collect(previous):
    current = cpu_ticks()
    memory = {}
    for line in text("/proc/meminfo").splitlines():
        field, _, value = line.partition(":")
        if field in ("MemTotal", "MemAvailable"):
            memory[field] = int(value.split()[0])
    total = memory["MemTotal"]
    used = total - memory["MemAvailable"]
    disk = shutil.disk_usage("/")
    temperatures = {}
    for zone in Path("/sys/class/thermal").glob("thermal_zone*"):
        name = text(zone / "type")
        if name in ("soc-thermal", "npu-thermal"):
            with suppress(ValueError):
                temperatures[name] = round(int(text(zone / "temp")) / 1000, 1)
    return {
        "timestamp": int(time.time()),
        "uptime_s": int(float(text("/proc/uptime").split()[0])),
        "cpu_pct": cpu_usage(previous, current),
        "mem_pct": round(100 * used / total, 1),
        "mem_total_gib": round(total / 2**20, 2),
        "mem_used_gib": round(used / 2**20, 2),
        "root_free_gib": round(disk.free / 2**30, 2),
        "root_total_gib": round(disk.total / 2**30, 2),
        "soc_c": temperatures.get("soc-thermal"),
        "npu_c": temperatures.get("npu-thermal"),
        "rknpu_driver": text("/sys/module/rknpu/version") or None,
        "model": model_health(),  # 2B handles read-only tool selection.
        "model_4b": model_health(8084),
    }, current


def save(sample):
    DB.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB, timeout=2)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS samples (id INTEGER PRIMARY KEY, data TEXT NOT NULL)")
        db.execute("INSERT INTO samples(data) VALUES (?)", (json.dumps(sample),))
        db.execute("DELETE FROM samples WHERE id <= "
                   "(SELECT id FROM samples ORDER BY id DESC LIMIT 1 OFFSET ?)", (KEEP,))


def history(limit):
    # Read-only mode avoids creating a database if the initial write failed.
    with closing(sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        rows = db.execute("SELECT data FROM samples ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [json.loads(row[0]) for row in reversed(rows)]


async def refresh(app):
    try:
        sample, app.state.previous = await asyncio.to_thread(collect, app.state.previous)
        app.state.sample = sample
        await asyncio.to_thread(save, sample)
        app.state.stored = True
    except Exception:
        app.state.stored = False
        LOG.exception("Node sampling or SQLite write failed")


async def poll(app):
    while True:
        await asyncio.sleep(INTERVAL)
        await refresh(app)


@asynccontextmanager
async def lifespan(app):
    app.state.previous = cpu_ticks()
    app.state.sample = None
    app.state.stored = False
    await asyncio.sleep(0.25)
    await refresh(app)
    task = asyncio.create_task(poll(app))
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


@app.get("/healthz")
def health():
    sample = app.state.sample
    healthy = (app.state.stored and sample and
               0 <= time.time() - sample["timestamp"] < 3 * INTERVAL)
    # A stopped inference process should not trigger a monitor restart.
    return JSONResponse({"status": "ok" if healthy else "degraded",
                         "model": sample["model"] if sample else "unknown",
                         "model_4b": sample["model_4b"] if sample else "unknown"},
                        status_code=200 if healthy else 503)


@app.get("/v1/status")
def status():
    if app.state.sample is None:
        raise APIError(503, "No sample available")
    return app.state.sample


@app.get("/v1/history")
def past(limit: int = Query(default=60, ge=1, le=KEEP)):
    try:
        return {"samples": history(limit)}
    except (sqlite3.Error, OSError, ValueError) as exc:
        raise APIError(503, "History unavailable") from exc


@app.get("/", response_class=HTMLResponse)
def dashboard():
    return HTMLResponse(HTML.read_text(), headers={
        "Cache-Control": "no-store",
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
                                   "script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'",
    })


if __name__ == "__main__":
    import uvicorn
    os.umask(0o077)
    uvicorn.run(app, host="127.0.0.1", port=8787, proxy_headers=False, access_log=False)
