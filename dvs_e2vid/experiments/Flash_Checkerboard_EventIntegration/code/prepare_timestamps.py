#!/usr/bin/env python3
"""Map common-window CIS timestamps to each DVS H5 clock and add E2VID warmup."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import h5py
import numpy as np


WARMUP_COUNT = 13
WARMUP_STEP_US = 40_000


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("session", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    out = args.out
    out.mkdir(parents=True, exist_ok=True)

    manifest = json.loads((args.session / "manifest.json").read_text(encoding="utf-8"))
    raw_frames = list(
        csv.DictReader((args.session / "cis" / "frames.csv").open(newline="", encoding="utf-8"))
    )
    anchors = list(
        csv.DictReader((args.session / "sync" / "clock_anchors.csv").open(newline="", encoding="utf-8"))
    )
    sync = manifest["synchronization"]
    common_start = int(sync["common_start_monotonic_ns"])
    common_end = int(sync["common_end_monotonic_ns"])
    frames = [
        r for r in raw_frames
        if common_start <= int(r["host_monotonic_ns"]) <= common_end
    ]
    host = np.array([int(r["host_monotonic_ns"]) for r in frames], dtype=np.float64)
    rows = [
        {
            "local_index": i,
            "cis_frame_index": int(r["frame_index"]),
            "pts_ns": int(r["pts_ns"]),
            "host_monotonic_ns": int(r["host_monotonic_ns"]),
        }
        for i, r in enumerate(frames)
    ]
    info = {
        "all_recorded_cis_frames": len(raw_frames),
        "common_window_target_frames": len(frames),
        "first_target_cis_frame": int(frames[0]["frame_index"]),
        "last_target_cis_frame": int(frames[-1]["frame_index"]),
        "streams": {},
    }

    for stream in ("master", "slave"):
        pairs = np.array(
            sorted(
                (int(a["device_timestamp_ns"]), int(a["host_monotonic_ns"]))
                for a in anchors
                if a["stream"] == "dvs_" + stream
            ),
            dtype=np.float64,
        )
        x = pairs[:, 0] - pairs[:, 0].mean()
        y = pairs[:, 1] - pairs[:, 1].mean()
        slope, intercept = np.polyfit(x, y, 1)
        predicted_host = slope * x + intercept + pairs[:, 1].mean()
        residual_ms = (pairs[:, 1] - predicted_host) / 1e6

        substream = manifest["streams"]["dvs"]["substreams"]["dvs_" + stream]
        h5_path = args.session / "dvs" / f"{stream}.h5"
        with h5py.File(h5_path, "r") as hf:
            t = hf["t"][:]
            h5_first, h5_last = int(t[0]), int(t[-1])
        # H5 timestamps are relative microseconds; align their last sample to
        # the device timestamp recorded in the manifest.
        device_offset_us = int(substream["last_device_t_us"]) - h5_last
        device_target_ns = pairs[:, 0].mean() + (
            host - pairs[:, 1].mean() - intercept
        ) / slope
        target_us = np.rint(
            (device_target_ns - device_offset_us * 1000.0) / 1000.0
        ).astype(np.int64)
        if not (
            np.all(np.diff(target_us) > 0)
            and target_us[0] > h5_first
            and target_us[-1] < h5_last
        ):
            raise RuntimeError(f"{stream}: mapped timestamps outside H5")

        warmup_us = np.arange(WARMUP_STEP_US, target_us[0], WARMUP_STEP_US, dtype=np.int64)[-WARMUP_COUNT:]
        all_us = np.r_[warmup_us, target_us]
        np.savetxt(out / f"{stream}_timestamps_us.txt", all_us, fmt="%d")

        event_cursor = np.searchsorted(t, target_us, side="left")
        interval_counts = np.diff(np.r_[0, event_cursor]).astype(np.int64)
        for row, target, count in zip(rows, target_us, interval_counts):
            row[f"{stream}_h5_timestamp_us"] = int(target)
            row[f"{stream}_events_since_previous_target"] = int(count)
        info["streams"][stream] = {
            "anchor_count": len(pairs),
            "clock_slope_host_ns_per_device_ns": float(slope),
            "clock_residual_rms_ms": float(np.sqrt(np.mean(residual_ms ** 2))),
            "clock_residual_max_ms": float(np.max(np.abs(residual_ms))),
            "h5_first_us": h5_first,
            "h5_last_us": h5_last,
            "first_target_us": int(target_us[0]),
            "last_target_us": int(target_us[-1]),
            "warmup_us": warmup_us.tolist(),
            "events_in_target_intervals": int(event_cursor[-1]),
            "events_per_target_interval_min_median_max": [
                int(np.min(interval_counts)),
                int(np.median(interval_counts)),
                int(np.max(interval_counts)),
            ],
        }

    with (out / "cis_dvs_timestamp_map.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    (out / "timestamp_mapping_summary.json").write_text(
        json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
