#!/usr/bin/env python3
"""Detect SB corners on the 40 ms absolute event-integration maps."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from detect_cis_roi import FLAGS, FLAGS_FAST, PATTERN, homography_rms


def normalize(counts: np.ndarray) -> np.ndarray:
    x = np.log1p(np.maximum(counts.astype(np.float32), 0))
    lo, hi = np.percentile(x, [1, 99])
    return np.clip((x - lo) / (hi - lo + 1e-9) * 255.0, 0, 255).astype(np.uint8)


def detect(image: np.ndarray) -> tuple[np.ndarray | None, str | None, float]:
    variants = (
        ("raw", image, FLAGS),
        ("blur3", cv2.GaussianBlur(image, (3, 3), 0), FLAGS),
        ("blur3_fast", cv2.GaussianBlur(image, (3, 3), 0), FLAGS_FAST),
        ("blur5", cv2.GaussianBlur(image, (5, 5), 0), FLAGS),
    )
    for name, test, flags in variants:
        found, pts = cv2.findChessboardCornersSB(test, PATTERN, flags)
        if found:
            pts = pts.reshape(-1, 2).astype(np.float32)
            return pts, name, homography_rms(pts)
    return None, None, float("nan")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("work_root", type=Path)
    args = ap.parse_args()
    all_summary = {}
    for sd in sorted(p for p in args.work_root.iterdir() if p.is_dir() and p.name.startswith("2026-")):
        out = sd / "dvs_detection"
        out.mkdir(parents=True, exist_ok=True)
        summary = {"streams": {}}
        for stream in ("master", "slave"):
            counts = np.load(sd / "event_accum" / f"{stream}_interval_maps.npz")["absolute"]
            ok, corners, methods, rms = [], [], [], []
            for frame in counts:
                pts, method, error = detect(normalize(frame))
                if pts is None:
                    ok.append(False)
                    corners.append(np.full((20, 2), np.nan, np.float32))
                    methods.append("fail")
                    rms.append(float("nan"))
                else:
                    ok.append(True)
                    corners.append(pts)
                    methods.append(method)
                    rms.append(error)
            ok_a = np.asarray(ok, bool)
            corners_a = np.asarray(corners, np.float32)
            rms_a = np.asarray(rms, np.float32)
            np.savez_compressed(
                out / f"{stream}_detection.npz",
                ok=ok_a,
                corners=corners_a,
                homography_rms=rms_a,
                method=np.asarray(methods),
            )
            summary["streams"][stream] = {
                "frames": len(ok),
                "detected": int(ok_a.sum()),
                "indices_1based": (np.flatnonzero(ok_a) + 1).tolist(),
                "rms_px_range": [float(np.nanmin(rms_a)), float(np.nanmax(rms_a))],
                "method_counts": {m: methods.count(m) for m in sorted(set(methods))},
            }
        (out / "dvs_detection_summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        all_summary[sd.name] = summary
        print(
            sd.name,
            summary["streams"]["master"]["detected"],
            summary["streams"]["slave"]["detected"],
            flush=True,
        )
    (args.work_root / "dvs_all_summary.json").write_text(
        json.dumps(all_summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
