#!/usr/bin/env python3
"""Integrate raw DVS events between mapped CIS target timestamps."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import h5py
import numpy as np


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("session", type=Path)
    ap.add_argument("timestamps_dir", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader((args.timestamps_dir / "cis_dvs_timestamp_map.csv").open()))
    frames = [int(r["cis_frame_index"]) for r in rows]
    summary = {"targets": len(frames), "streams": {}}

    for stream in ("master", "slave"):
        targets = np.array([int(r[f"{stream}_h5_timestamp_us"]) for r in rows], dtype=np.int64)
        lower = np.r_[0, targets[:-1]]
        with h5py.File(args.session / "dvs" / f"{stream}.h5", "r") as hf:
            t = hf["t"][:]
            x = hf["x"][:]
            y = hf["y"][:]
            p = hf["p"][:]
        signed = np.zeros((len(targets), 320 * 320), dtype=np.int32)
        absolute = np.zeros_like(signed)
        for i, (left_us, right_us) in enumerate(zip(lower, targets)):
            left = int(np.searchsorted(t, left_us, side="left"))
            right = int(np.searchsorted(t, right_us, side="left"))
            index = y[left:right].astype(np.int64) * 320 + x[left:right]
            polarity = np.where(p[left:right] > 0, 1, -1).astype(np.int32)
            signed[i] = np.bincount(index, weights=polarity, minlength=320 * 320)
            absolute[i] = np.bincount(index, minlength=320 * 320)
        np.savez_compressed(
            args.out / f"{stream}_interval_maps.npz",
            cis_frame_index=np.array(frames, dtype=np.int32),
            signed=signed.reshape(len(targets), 320, 320),
            absolute=absolute.reshape(len(targets), 320, 320),
        )
        summary["streams"][stream] = {
            "events_total_in_intervals": int(absolute.sum()),
            "absolute_max_per_frame_median": float(np.median(absolute.max(axis=1))),
            "signed_nonzero_per_frame_median": float(np.median(np.count_nonzero(signed, axis=1))),
        }
    (args.out / "integration_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
