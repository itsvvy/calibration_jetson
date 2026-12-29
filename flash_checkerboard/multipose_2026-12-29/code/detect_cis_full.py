#!/usr/bin/env python3
"""Full-frame ensemble detector for the CIS eyes; complements detect_cis_roi.py."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from detect_cis_roi import FLAGS, PATTERN, clahe, homography_rms


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("sessions_root", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    all_summary = {}
    for session in sorted(p for p in args.sessions_root.iterdir() if p.is_dir()):
        out = args.out / session.name / "cis_full"
        out.mkdir(parents=True, exist_ok=True)
        cap = cv2.VideoCapture(str(session / "cis" / "stereo.mkv"))
        ok_rows, corner_rows, method_rows, rms_rows = [], [], [], []
        while True:
            good, frame = cap.read()
            if not good:
                break
            row_ok, row_pts, row_method, row_rms = [], [], [], []
            for eye, (x0, x1) in enumerate(((0, 1280), (1280, 2560))):
                roi = frame[:, x0:x1]
                green = roi[:, :, 1]
                gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
                found_pts = None
                found_method = "fail"
                for name, image in (
                    ("full_green", green),
                    ("full_gray", gray),
                    ("full_clahe_green", clahe(green)),
                    ("full_clahe_gray", clahe(gray)),
                ):
                    found, pts = cv2.findChessboardCornersSB(image, PATTERN, FLAGS)
                    if found:
                        found_pts = pts.reshape(-1, 2).astype(np.float32)
                        found_method = name
                        break
                if found_pts is None:
                    row_ok.append(False)
                    row_pts.append(np.full((20, 2), np.nan, np.float32))
                    row_method.append("fail")
                    row_rms.append(float("nan"))
                else:
                    row_ok.append(True)
                    row_pts.append(found_pts)
                    row_method.append(found_method)
                    row_rms.append(homography_rms(found_pts))
            ok_rows.append(row_ok)
            corner_rows.append(row_pts)
            method_rows.append(row_method)
            rms_rows.append(row_rms)
        cap.release()
        ok_arr = np.asarray(ok_rows, bool)
        corners_arr = np.asarray(corner_rows, np.float32)
        rms_arr = np.asarray(rms_rows, np.float32)
        np.savez_compressed(
            out / "cis_detection_full.npz",
            ok=ok_arr,
            corners=corners_arr,
            homography_rms=rms_arr,
            method=np.asarray(method_rows),
        )
        summary = {
            "frames": len(ok_rows),
            "left_detected": int(ok_arr[:, 0].sum()),
            "right_detected": int(ok_arr[:, 1].sum()),
            "both_detected": int(np.all(ok_arr, axis=1).sum()),
            "both_indices_1based": (np.flatnonzero(np.all(ok_arr, axis=1)) + 1).tolist(),
            "rms_px_range": {
                "left": [float(np.nanmin(rms_arr[:, 0])), float(np.nanmax(rms_arr[:, 0]))],
                "right": [float(np.nanmin(rms_arr[:, 1])), float(np.nanmax(rms_arr[:, 1]))],
            },
        }
        (out / "cis_detection_full_summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        all_summary[session.name] = summary
        print(session.name, summary["both_detected"], "/", summary["frames"], flush=True)
    (args.out / "cis_full_all_summary.json").write_text(
        json.dumps(all_summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
