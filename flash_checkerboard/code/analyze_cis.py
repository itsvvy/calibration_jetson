#!/usr/bin/env python3
"""Decode the flashing-board CIS recording and measure per-eye detection."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import cv2
import numpy as np


PATTERN = (5, 4)
FLAGS = (
    cv2.CALIB_CB_EXHAUSTIVE
    | cv2.CALIB_CB_ACCURACY
    | cv2.CALIB_CB_NORMALIZE_IMAGE
)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("session", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    rows = list(
        csv.DictReader((args.session / "cis" / "frames.csv").open(newline="", encoding="utf-8"))
    )
    cap = cv2.VideoCapture(str(args.session / "cis" / "stereo.mkv"))
    if not cap.isOpened():
        raise RuntimeError("cannot open CIS video")

    n = len(rows)
    ok = np.zeros((n, 2), dtype=bool)
    corners = np.full((n, 2, 20, 2), np.nan, dtype=np.float32)
    stats = np.zeros((n, 2, 3), dtype=np.float32)  # mean, std, p99-p01
    frames_for_sheet: dict[int, np.ndarray] = {}
    picks = set(np.linspace(0, n - 1, 20, dtype=int).tolist())
    decoded = 0

    while True:
        good, frame = cap.read()
        if not good:
            break
        if decoded >= n:
            raise RuntimeError("video has more frames than frames.csv")
        for eye, (x0, x1) in enumerate(((0, 1280), (1280, 2560))):
            roi = frame[:, x0:x1]
            gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
            # The magenta laptop display saturates the ordinary gray mix.
            # Its green channel keeps the dark squares separable on both eyes.
            detect_gray = roi[:, :, 1]
            stats[decoded, eye] = (
                float(gray.mean()),
                float(gray.std()),
                float(np.percentile(gray, 99) - np.percentile(gray, 1)),
            )
            found, pts = cv2.findChessboardCornersSB(detect_gray, PATTERN, FLAGS)
            if found and pts is not None:
                ok[decoded, eye] = True
                corners[decoded, eye] = pts.reshape(-1, 2).astype(np.float32)
        if decoded in picks:
            small = cv2.resize(frame, (1280, 360), interpolation=cv2.INTER_AREA)
            cv2.putText(
                small,
                f"frame {decoded + 1}  pts {int(rows[decoded]['pts_ns']) / 1e6:.2f} ms",
                (12, 26),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.72,
                (0, 0, 255),
                2,
                cv2.LINE_AA,
            )
            frames_for_sheet[decoded] = small
        decoded += 1
    cap.release()
    if decoded != n:
        raise RuntimeError(f"decoded {decoded} frames, expected {n}")

    np.savez_compressed(
        out / "cis_detection.npz",
        frame_index=np.array([int(r["frame_index"]) for r in rows], dtype=np.int32),
        pts_ns=np.array([int(r["pts_ns"]) for r in rows], dtype=np.int64),
        host_monotonic_ns=np.array([int(r["host_monotonic_ns"]) for r in rows], dtype=np.int64),
        ok=ok,
        corners=corners,
        stats=stats,
    )

    summary = {
        "decoded_frames": decoded,
        "pattern_inner_corners": list(PATTERN),
        "left_detected": int(ok[:, 0].sum()),
        "right_detected": int(ok[:, 1].sum()),
        "both_detected": int(np.all(ok, axis=1).sum()),
        "either_detected": int(np.any(ok, axis=1).sum()),
        "left_indices_1based": (np.flatnonzero(ok[:, 0]) + 1).tolist(),
        "right_indices_1based": (np.flatnonzero(ok[:, 1]) + 1).tolist(),
        "both_indices_1based": (np.flatnonzero(np.all(ok, axis=1)) + 1).tolist(),
        "brightness": {
            "left_mean_range": [float(stats[:, 0, 0].min()), float(stats[:, 0, 0].max())],
            "right_mean_range": [float(stats[:, 1, 0].min()), float(stats[:, 1, 0].max())],
        },
    }
    (out / "cis_detection_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with (out / "cis_frame_stats.csv").open("w", newline="", encoding="utf-8") as f:
        fields = [
            "frame_index", "pts_ns", "left_ok", "right_ok",
            "left_mean", "right_mean", "left_std", "right_std",
        ]
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for i, r in enumerate(rows):
            w.writerow(
                {
                    "frame_index": r["frame_index"],
                    "pts_ns": r["pts_ns"],
                    "left_ok": int(ok[i, 0]),
                    "right_ok": int(ok[i, 1]),
                    "left_mean": f"{stats[i, 0, 0]:.2f}",
                    "right_mean": f"{stats[i, 1, 0]:.2f}",
                    "left_std": f"{stats[i, 0, 1]:.2f}",
                    "right_std": f"{stats[i, 1, 1]:.2f}",
                }
            )

    # 5 columns x 4 rows contact sheet for a quick visual check of the flash phases.
    tile_w, tile_h, label_h = 640, 180, 24
    sheet = np.zeros((4 * (tile_h + label_h), 5 * tile_w, 3), np.uint8)
    for j, idx in enumerate(sorted(frames_for_sheet)):
        small = cv2.resize(frames_for_sheet[idx], (tile_w, tile_h), interpolation=cv2.INTER_AREA)
        rr, cc = divmod(j, 5)
        y = rr * (tile_h + label_h)
        x = cc * tile_w
        sheet[y + label_h:y + label_h + tile_h, x:x + tile_w] = small
        cv2.putText(
            sheet,
            f"{idx + 1} L{int(ok[idx, 0])} R{int(ok[idx, 1])}",
            (x + 6, y + 18),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.52,
            (0, 255, 255),
            1,
            cv2.LINE_AA,
        )
    cv2.imwrite(str(out / "cis_contact_sheet.jpg"), sheet, [cv2.IMWRITE_JPEG_QUALITY, 90])

    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
