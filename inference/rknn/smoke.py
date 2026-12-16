#!/usr/bin/env python3
"""One RK3588 NPU smoke test using Rockchip's official ResNet-18 sample."""
import hashlib
import json
from pathlib import Path
import sys
import time

import numpy as np
from rknnlite.api import RKNNLite

ROOT = Path(__file__).resolve().parent
REV = "2c723177a94fac65cbc036d722907ddbc91980cf"
MODEL = ROOT / "resnet18_for_rk3588.rknn"
SAMPLE = ROOT / "space_shuttle_224.jpg"


def data_file(path, expected):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != expected:
        raise RuntimeError(f"Unexpected SHA-256 for {path.name}")
    return digest


def read_rgb():
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf

    image = GdkPixbuf.Pixbuf.new_from_file(str(SAMPLE))
    if (image.get_width(), image.get_height(), image.get_n_channels()) != (224, 224, 3):
        raise ValueError("Expected the official 224x224 RGB sample")
    return np.ndarray((224, 224, 3), dtype=np.uint8, buffer=image.get_pixels(),
                      strides=(image.get_rowstride(), 3, 1))


def run():
    model_hash = data_file(MODEL, "f56ade1677a2081e4bd8dbc84541b6d5da64654244c4ecb04f59f8d5c13006bf")
    sample_hash = data_file(SAMPLE, "a827cc9060d15cd34b1b5ac512f4d6d8366416a5874a2075951991cbacef78d4")
    rgb = read_rgb()
    if rgb.shape != (224, 224, 3) or rgb.dtype != np.uint8:
        raise RuntimeError("Expected 224 x 224 RGB input")
    batch = np.ascontiguousarray(rgb[None, ...])
    network = RKNNLite()
    try:
        if network.load_rknn(str(MODEL)) != 0:
            raise RuntimeError("load_rknn failed")
        if network.init_runtime(core_mask=RKNNLite.NPU_CORE_0) != 0:
            raise RuntimeError("NPU core 0 initialization failed")
        start = time.perf_counter_ns()
        outputs = network.inference(inputs=[batch])
        elapsed = (time.perf_counter_ns() - start) / 1e6
        if outputs is None or len(outputs) != 1:
            raise RuntimeError("Missing classifier output")
        logits = np.asarray(outputs[0], dtype=np.float64).reshape(-1)
        if logits.size != 1000 or not np.isfinite(logits).all():
            raise RuntimeError("Unexpected ImageNet logits")
        exp = np.exp(logits - logits.max())
        scores = exp / exp.sum()
        label = int(scores.argmax())
        report = dict(source_commit=REV, model_sha256=model_hash, image_sha256=sample_hash,
                      core=0, top1=label, expected=812, score=round(float(scores[label]), 6),
                      first_call_ms=round(elapsed, 3), passed=(label == 812))
        print(json.dumps(report, sort_keys=True))
        return 0 if report["passed"] else 1
    finally:
        network.release()


if __name__ == "__main__":
    sys.exit(run())
