#!/usr/bin/env python3
"""Build four-way smoke-test groups from CIS and absolute event integration."""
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


def normalize_log_counts(counts: np.ndarray) -> np.ndarray:
    x = np.log1p(np.maximum(counts.astype(np.float32), 0))
    lo, hi = np.percentile(x, [1, 99])
    return np.clip((x - lo) / (hi - lo + 1e-9) * 255.0, 0, 255).astype(np.uint8)


def homography_rms(corners: np.ndarray) -> float:
    template = np.array(
        [(c, r) for r in range(PATTERN[1]) for c in range(PATTERN[0])],
        dtype=np.float32,
    )
    hmat, _ = cv2.findHomography(template, corners.astype(np.float32))
    pred = cv2.perspectiveTransform(template.reshape(-1, 1, 2), hmat).reshape(-1, 2)
    return float(np.sqrt(np.mean(np.sum((pred - corners) ** 2, axis=1))))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("session", type=Path)
    ap.add_argument("events_dir", type=Path)
    ap.add_argument("cis_dir", type=Path)
    ap.add_argument("timestamp_dir", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--square-size-m", type=float, default=0.03,
        help="Measured physical square side on the actual display (m); remeasure for every screen.",
    )
    args = ap.parse_args()
    out = args.out
    groups_dir = out / "groups"
    groups_dir.mkdir(parents=True, exist_ok=True)
    (out / "previews").mkdir(parents=True, exist_ok=True)

    rows = list(csv.DictReader((args.timestamp_dir / "cis_dvs_timestamp_map.csv").open()))
    cis_npz = np.load(args.cis_dir / "cis_detection.npz")
    cis_ok = cis_npz["ok"]
    cis_corners_all = cis_npz["corners"]
    event_data = {
        s: np.load(args.events_dir / f"{s}_interval_maps.npz")
        for s in ("master", "slave")
    }
    raw_corners = {s: np.full((len(rows), 20, 2), np.nan, np.float32) for s in ("master", "slave")}
    raw_ok = {s: np.zeros(len(rows), bool) for s in ("master", "slave")}
    for s in ("master", "slave"):
        absolute = event_data[s]["absolute"]
        for i in range(len(rows)):
            image = normalize_log_counts(absolute[i])
            found, pts = cv2.findChessboardCornersSB(image, PATTERN, FLAGS)
            if found and pts is not None:
                raw_ok[s][i] = True
                raw_corners[s][i] = pts.reshape(-1, 2).astype(np.float32)

    selected: list[dict] = []
    for i, row in enumerate(rows):
        frame = int(row["cis_frame_index"])
        cis_row = cis_npz["frame_index"] == frame
        cis_index = int(np.flatnonzero(cis_row)[0])
        cis_pair_ok = bool(np.all(cis_ok[cis_index]))
        dvs_pair_ok = bool(raw_ok["master"][i] and raw_ok["slave"][i])
        if cis_pair_ok and dvs_pair_ok:
            selected.append(
                {
                    "local_index": i,
                    "cis_npz_index": cis_index,
                    "row": row,
                    "cis_frame_index": frame,
                    "group": f"group_{len(selected):03d}_cis_frame_{frame:04d}",
                }
            )

    cap = cv2.VideoCapture(str(args.session / "cis" / "stereo.mkv"))
    if not cap.isOpened():
        raise RuntimeError("cannot decode CIS video")
    selected_by_frame = {item["cis_frame_index"]: item for item in selected}
    decoded = 0
    while True:
        good, stereo = cap.read()
        if not good:
            break
        decoded += 1
        item = selected_by_frame.get(decoded)
        if item is None:
            continue
        group_dir = groups_dir / item["group"]
        group_dir.mkdir(parents=True, exist_ok=True)
        i = item["local_index"]
        # Green channel avoids the clipped magenta display's grayscale collapse.
        cv2.imwrite(str(group_dir / "rgb_left.png"), stereo[:, 0:1280, 1])
        cv2.imwrite(str(group_dir / "rgb_right.png"), stereo[:, 1280:2560, 1])
        for stream in ("master", "slave"):
            image = normalize_log_counts(event_data[stream]["absolute"][i])
            cv2.imwrite(str(group_dir / f"dvs_{stream}.png"), image)
        cv2.imwrite(str(out / "previews" / f"{item['group']}_cis_stereo.jpg"), stereo)
    cap.release()
    if decoded != len(cis_npz["frame_index"]):
        raise RuntimeError("CIS frame count mismatch")

    manifest = []
    corner_arrays = {}
    for item in selected:
        i, ci, frame = item["local_index"], item["cis_npz_index"], item["cis_frame_index"]
        entry = {
            **item["row"],
            "group": item["group"],
            "cis_left_ok": True,
            "cis_right_ok": True,
            "dvs_master_ok": True,
            "dvs_slave_ok": True,
        }
        for cam, corners in (
            ("cis_left", cis_corners_all[ci, 0]),
            ("cis_right", cis_corners_all[ci, 1]),
            ("dvs_master", raw_corners["master"][i]),
            ("dvs_slave", raw_corners["slave"][i]),
        ):
            entry[f"{cam}_homography_rms_px"] = round(homography_rms(corners), 4)
            corner_arrays[f"{item['group']}__{cam}"] = corners
        manifest.append(entry)

    with (out / "group_manifest.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(manifest[0]))
        writer.writeheader()
        writer.writerows(manifest)
    np.savez_compressed(out / "corners.npz", **corner_arrays)

    # Static-scene repeatability: deviation from each camera's median corner set.
    stability = {}
    for cam in ("cis_left", "cis_right", "dvs_master", "dvs_slave"):
        values = np.stack([corner_arrays[f"{m['group']}__{cam}"] for m in manifest])
        median = np.median(values, axis=0)
        deviation = np.linalg.norm(values - median, axis=2)
        stability[cam] = {
            "corner_deviation_from_median_rms_px": float(np.sqrt(np.mean(deviation ** 2))),
            "corner_deviation_p95_px": float(np.percentile(deviation, 95)),
            "corner_spatial_std_px": np.std(values, axis=0).mean(axis=0).round(4).tolist(),
        }
    summary = {
        "square_size_m_recorded_for_reference_only": float(args.square_size_m),
        "common_window_candidates": len(rows),
        "cis_both_on_every_on_phase": int(np.all(cis_ok, axis=1).sum()),
        "event_integrated_master_detected": int(raw_ok["master"].sum()),
        "event_integrated_slave_detected": int(raw_ok["slave"].sum()),
        "four_way_simultaneous_groups": len(selected),
        "selected_cis_frames": [m["cis_frame_index"] for m in manifest],
        "homography_rms_px_range": {
            cam: [
                min(m[f"{cam}_homography_rms_px"] for m in manifest),
                max(m[f"{cam}_homography_rms_px"] for m in manifest),
            ]
            for cam in ("cis_left", "cis_right", "dvs_master", "dvs_slave")
        },
        "static_view_stability": stability,
        "note": "All selected CIS frames are the same fixed pose; this is enough to test image packaging and corner consistency, not rank-identifiable calibration.",
    }
    (out / "group_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
