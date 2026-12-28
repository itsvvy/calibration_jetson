#!/usr/bin/env python3
"""Traditional event-integration + OpenCV calibration on the fixed-pose sample."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np


def summarize_matrix(mat: np.ndarray) -> list[list[float]]:
    return np.asarray(mat, dtype=float).tolist()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("corners", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--square-size-m", type=float, default=0.03,
        help="Measured physical square side on the actual display (m); remeasure for every screen.",
    )
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    data = np.load(args.corners)
    square_m = args.square_size_m
    cols, rows = 5, 4
    obj = np.zeros((rows * cols, 3), np.float32)
    obj[:, :2] = np.mgrid[0:cols, 0:rows].T.reshape(-1, 2) * square_m
    size = (320, 320)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 200, 1e-10)
    summary: dict = {"square_m": square_m, "pose_count_geometry": 1, "repetitions": 25, "cameras": {}}
    per_cam_corners = {}
    for cam in ("dvs_master", "dvs_slave"):
        keys = sorted(k for k in data.files if k.endswith("__" + cam))
        imgpoints = [data[k].astype(np.float32) for k in keys]
        objpoints = [obj.copy() for _ in keys]
        per_cam_corners[cam] = imgpoints
        entry = {"images": len(keys), "attempts": {}}
        for label, flags in (
            ("opencv_default_with_k3", 0),
            ("radtan_fix_k3", cv2.CALIB_FIX_K3),
        ):
            attempt = {}
            try:
                result = cv2.calibrateCameraExtended(
                    objpoints, imgpoints, size, None, None, criteria=criteria, flags=flags
                )
                rms, K, dist, rvecs, tvecs, std_intr, std_extr, per_view = result
                attempt.update(
                    {
                        "ok": True,
                        "rms_reprojection_px": float(rms),
                        "K": summarize_matrix(K),
                        "distortion": np.asarray(dist).reshape(-1).astype(float).tolist(),
                        "std_fx_fy_cx_cy": np.asarray(std_intr).reshape(-1)[:4].astype(float).tolist(),
                        "per_view_error_px_min_median_max": [
                            float(np.min(per_view)),
                            float(np.median(per_view)),
                            float(np.max(per_view)),
                        ],
                        "rvecs_from_first_deg_max": float(
                            max(np.linalg.norm(np.asarray(r).reshape(3) - np.asarray(rvecs[0]).reshape(3))
                                for r in rvecs) * 180.0 / np.pi
                        ),
                        "tvecs_from_first_m_max": float(
                            max(np.linalg.norm(np.asarray(t).reshape(3) - np.asarray(tvecs[0]).reshape(3))
                                for t in tvecs)
                        ),
                    }
                )
            except cv2.error as exc:
                attempt.update({"ok": False, "error": str(exc)})
            entry["attempts"][label] = attempt
        summary["cameras"][cam] = entry

    # Stereo DVS attempt: the two cameras observe the same fixed board pose 25 times.
    try:
        obj_s = [obj.copy() for _ in range(25)]
        left = per_cam_corners["dvs_master"]
        right = per_cam_corners["dvs_slave"]
        result = cv2.stereoCalibrateExtended(
            obj_s, left, right, None, None, None, None, size,
            R=np.eye(3, dtype=np.float64), T=np.zeros((3, 1), dtype=np.float64),
            criteria=criteria, flags=cv2.CALIB_FIX_K3,
        )
        rms, K1, D1, K2, D2, R, T, E, F, per_view = result[:10]
        rv = cv2.Rodrigues(R)[0].reshape(3)
        summary["stereo"] = {
            "ok": True,
            "rms_reprojection_px": float(rms),
            "K_master": summarize_matrix(K1),
            "D_master": np.asarray(D1).reshape(-1).astype(float).tolist(),
            "K_slave": summarize_matrix(K2),
            "D_slave": np.asarray(D2).reshape(-1).astype(float).tolist(),
            "R_master_from_slave": summarize_matrix(R),
            "T_master_from_slave_m": np.asarray(T).reshape(-1).astype(float).tolist(),
            "baseline_m": float(np.linalg.norm(T)),
            "relative_rotation_deg": float(np.linalg.norm(rv) * 180.0 / np.pi),
            "per_view_error_px_min_median_max": [
                float(np.min(per_view)),
                float(np.median(per_view)),
                float(np.max(per_view)),
            ],
        }
    except cv2.error as exc:
        summary["stereo"] = {"ok": False, "error": str(exc)}

    (args.out / "opencv_fixed_pose_attempt.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    cv2.setRNGSeed(0)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
