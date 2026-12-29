#!/usr/bin/env python3
"""Two-pass CIS checkerboard detection for the five accepted fixed-pose recordings.

Pass 1 finds one seed per eye. Pass 2 expands a deterministic ROI around that
seed and retries SB on the small region, which avoids the full-frame detector's
border/scale sensitivity on the closer, lower-contrast recordings.
"""
from __future__ import annotations

import argparse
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
FLAGS_FAST = cv2.CALIB_CB_NORMALIZE_IMAGE
TEMPLATE = np.array([(c, r) for r in range(4) for c in range(5)], np.float32)


def homography_rms(pts: np.ndarray) -> float:
    hmat, _ = cv2.findHomography(TEMPLATE, pts.astype(np.float32))
    if hmat is None:
        return float("inf")
    pred = cv2.perspectiveTransform(TEMPLATE.reshape(-1, 1, 2), hmat).reshape(-1, 2)
    return float(np.sqrt(np.mean(np.sum((pred - pts) ** 2, axis=1))))


def clahe(image: np.ndarray) -> np.ndarray:
    return cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8)).apply(image)


def seed_eye(video: Path, eye: int) -> tuple[int, np.ndarray, np.ndarray, str]:
    """Find one confident full-frame seed for the selected eye."""
    cap = cv2.VideoCapture(str(video))
    i = 0
    while True:
        good, frame = cap.read()
        if not good:
            break
        x0 = 0 if eye == 0 else 1280
        roi = frame[:, x0:x0 + 1280]
        green = roi[:, :, 1]
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)

        for name, image in (
            ("full_green", green),
            ("full_gray", gray),
            ("full_clahe_green", clahe(green)),
            ("full_clahe_gray", clahe(gray)),
        ):
            found, pts = cv2.findChessboardCornersSB(image, PATTERN, FLAGS)
            if found:
                cap.release()
                return i, pts.reshape(-1, 2).astype(np.float32), np.array([0, 0, 1280, 720]), name
        i += 1
    cap.release()
    raise RuntimeError(f"no seed for {video} eye {eye}")


def expanded_roi(points: np.ndarray) -> np.ndarray:
    lo = np.floor(points.min(axis=0)).astype(int)
    hi = np.ceil(points.max(axis=0)).astype(int)
    span = hi - lo
    # One inner-corner spacing is roughly span_x/4 and span_y/3. Keep about
    # 0.8 spacing of outer squares around the inner-corner grid.
    cell = max(span[0] / 4.0, span[1] / 3.0)
    margin = int(round(max(55.0, 0.8 * cell)))
    return np.array(
        [
            max(0, lo[0] - margin),
            max(0, lo[1] - margin),
            min(1280, hi[0] + margin),
            min(720, hi[1] + margin),
        ],
        dtype=int,
    )


def detect_roi(roi_bgr: np.ndarray) -> tuple[np.ndarray | None, str | None]:
    green = roi_bgr[:, :, 1]
    gray = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
    variants = (
        ("roi_green_fast", green, FLAGS_FAST),
        ("roi_gray_fast", gray, FLAGS_FAST),
        ("roi_green_exhaustive", green, FLAGS),
        ("roi_gray_exhaustive", gray, FLAGS),
        ("roi_clahe_green", clahe(green), FLAGS),
        ("roi_clahe_gray", clahe(gray), FLAGS),
        ("roi_gray_1p5", cv2.resize(gray, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC), FLAGS_FAST),
    )
    for name, image, flags in variants:
        found, pts = cv2.findChessboardCornersSB(image, PATTERN, flags)
        if not found:
            continue
        pts = pts.reshape(-1, 2).astype(np.float32)
        if name.endswith("1p5"):
            pts /= 1.5
        # Reject accidental partial grids on the five accepted mid-range poses.
        if homography_rms(pts) <= 3.0:
            return pts, name
    return None, None


def process_session(session: Path, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    video = session / "cis" / "stereo.mkv"
    seeds = {}
    rois: dict[int, np.ndarray] = {}
    for eye in (0, 1):
        idx, pts, _, method = seed_eye(video, eye)
        roi = expanded_roi(pts)
        seeds[eye] = {"frame_1based": idx + 1, "method": method, "points": pts}
        rois[eye] = roi

    cap = cv2.VideoCapture(str(video))
    ok = []
    corners = []
    methods = []
    rms = []
    i = 0
    while True:
        good, frame = cap.read()
        if not good:
            break
        row_ok, row_pts, row_method, row_rms = [], [], [], []
        for eye in (0, 1):
            x0 = 0 if eye == 0 else 1280
            x1, y1, x2, y2 = rois[eye]
            crop = frame[y1:y2, x0 + x1:x0 + x2]
            pts, method = detect_roi(crop)
            if pts is None:
                row_ok.append(False)
                row_pts.append(np.full((20, 2), np.nan, np.float32))
                row_method.append("fail")
                row_rms.append(float("nan"))
            else:
                pts = pts.copy()
                pts[:, 0] += x1
                pts[:, 1] += y1
                row_ok.append(True)
                row_pts.append(pts)
                row_method.append(method)
                row_rms.append(homography_rms(pts))
        ok.append(row_ok)
        corners.append(row_pts)
        methods.append(row_method)
        rms.append(row_rms)
        i += 1
    cap.release()
    ok_arr = np.asarray(ok, dtype=bool)
    corners_arr = np.asarray(corners, dtype=np.float32)
    rms_arr = np.asarray(rms, dtype=np.float32)
    np.savez_compressed(
        out / "cis_detection_roi.npz",
        ok=ok_arr,
        corners=corners_arr,
        homography_rms=rms_arr,
        roi=np.stack([rois[0], rois[1]]),
        method=np.asarray(methods),
    )
    summary = {
        "frames": i,
        "rois_xyxy": {str(e): rois[e].tolist() for e in (0, 1)},
        "seeds": {
            str(e): {"frame_1based": seeds[e]["frame_1based"], "method": seeds[e]["method"]}
            for e in (0, 1)
        },
        "left_detected": int(ok_arr[:, 0].sum()),
        "right_detected": int(ok_arr[:, 1].sum()),
        "both_detected": int(np.all(ok_arr, axis=1).sum()),
        "both_indices_1based": (np.flatnonzero(np.all(ok_arr, axis=1)) + 1).tolist(),
        "rms_px_range": {
            "left": [float(np.nanmin(rms_arr[:, 0])), float(np.nanmax(rms_arr[:, 0]))],
            "right": [float(np.nanmin(rms_arr[:, 1])), float(np.nanmax(rms_arr[:, 1]))],
        },
        "method_counts": {
            "left": {m: int(np.sum(np.asarray(methods)[:, 0] == m)) for m in sorted(set(np.asarray(methods)[:, 0].tolist()))},
            "right": {m: int(np.sum(np.asarray(methods)[:, 1] == m)) for m in sorted(set(np.asarray(methods)[:, 1].tolist()))},
        },
    }
    (out / "cis_detection_roi_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return summary


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("sessions_root", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--only", action="append", default=[])
    args = ap.parse_args()
    all_summary = {}
    for session in sorted(p for p in args.sessions_root.iterdir() if p.is_dir()):
        if args.only and session.name not in args.only:
            continue
        summary = process_session(session, args.out / session.name / "cis_roi")
        all_summary[session.name] = summary
        print(session.name, summary["both_detected"], "/", summary["frames"], flush=True)
    (args.out / "cis_roi_all_summary.json").write_text(
        json.dumps(all_summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
