#!/usr/bin/env python3
"""Four-way synchronized reference sheet: original SB checks and rectified images."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import cv2
import numpy as np


SB_FLAGS = cv2.CALIB_CB_EXHAUSTIVE | cv2.CALIB_CB_ACCURACY | cv2.CALIB_CB_NORMALIZE_IMAGE

TILE_W, TILE_H = 640, 520
BAR_H = 34
CONTENT_W, CONTENT_H = TILE_W, TILE_H - BAR_H
BG = (18, 18, 18)
CYAN = (255, 220, 0)
GREEN = (60, 255, 70)
CORAL = (70, 170, 255)
WHITE = (245, 245, 245)


def normalize(counts: np.ndarray) -> np.ndarray:
    x = np.log1p(np.maximum(counts.astype(np.float32), 0))
    lo, hi = np.percentile(x, [1, 99])
    return np.clip((x - lo) / (hi - lo + 1e-9) * 255.0, 0, 255).astype(np.uint8)


def camera_matrices(params: dict) -> tuple[dict, dict]:
    K, D = {}, {}
    for cam, data in params["intrinsics"].items():
        K[cam] = np.array(
            [[data["fx"], 0.0, data["cx"]], [0.0, data["fy"], data["cy"]], [0.0, 0.0, 1.0]],
            np.float64,
        )
        D[cam] = np.array(
            [data.get("k1", 0.0), data.get("k2", 0.0), data.get("p1", 0.0), data.get("p2", 0.0), 0.0],
            np.float64,
        )
    return K, D


def stereo_maps(rel: dict, K1: np.ndarray, D1: np.ndarray, K2: np.ndarray, D2: np.ndarray, size: tuple[int, int]) -> tuple[tuple, tuple]:
    """rel stores X_ref = R_rel X_cam2 + t_rel; OpenCV needs cam1 -> cam2."""
    R_rel = cv2.Rodrigues(np.asarray(rel["rvec"], np.float64))[0]
    t_rel = np.asarray(rel["t_m"], np.float64).reshape(3)
    R_cv = R_rel.T
    T_cv = (-R_cv @ t_rel).reshape(3, 1)
    R1, R2, P1, P2, _, _, _ = cv2.stereoRectify(
        K1, D1, K2, D2, size, R_cv, T_cv,
        # alpha=0.5 preserves the full board near the frame edge while keeping
        # invalid-border strips modest.
        flags=cv2.CALIB_ZERO_DISPARITY, alpha=0.5,
    )
    map1 = cv2.initUndistortRectifyMap(K1, D1, R1, P1[:, :3], size, cv2.CV_32FC1)
    map2 = cv2.initUndistortRectifyMap(K2, D2, R2, P2[:, :3], size, cv2.CV_32FC1)
    return map1, map2


def find_sb(gray: np.ndarray, allow_clahe: bool = False) -> tuple[bool, np.ndarray | None]:
    variants = [gray]
    if allow_clahe:
        variants += [
            cv2.createCLAHE(2.0, (8, 8)).apply(gray),
            cv2.createCLAHE(3.0, (8, 8)).apply(gray),
        ]
    for image in variants:
        found, pts = cv2.findChessboardCornersSB(image, (5, 4), SB_FLAGS)
        if found:
            return True, pts.reshape(-1, 2).astype(np.float32)
    return False, None


def draw_sb(image: np.ndarray, pts: np.ndarray, offset_xy: tuple[int, int], scale: float, color: tuple[int, int, int]) -> None:
    q = pts * scale
    q[:, 0] += offset_xy[0]
    q[:, 1] += offset_xy[1]
    p = np.rint(q).astype(np.int32).reshape(-1, 1, 2)
    for row in range(4):
        cv2.polylines(image, [p[row * 5:(row + 1) * 5]], False, color, 2, cv2.LINE_AA)
    for col in range(5):
        ids = [row * 5 + col for row in range(4)]
        cv2.polylines(image, [p[ids]], False, color, 2, cv2.LINE_AA)
    for i, (x, y) in enumerate(p.reshape(-1, 2)):
        cv2.circle(image, (int(x), int(y)), 4, GREEN, 1, cv2.LINE_AA)
        cv2.putText(image, str(i), (int(x) + 4, int(y) - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.32, (0, 255, 255), 1, cv2.LINE_AA)


def draw_guides(image: np.ndarray, zoom: float) -> None:
    overlay = image.copy()
    h, w = image.shape[:2]
    step = int(round(72 * zoom))
    for x in range(step // 2, w, step):
        cv2.line(overlay, (x, 0), (x, h - 1), CYAN, 1, cv2.LINE_AA)
    for y in range(step // 2, h, step):
        cv2.line(overlay, (0, y), (w - 1, y), CORAL, 1, cv2.LINE_AA)
    image[:] = cv2.addWeighted(overlay, 0.48, image, 0.52, 0)


def place_content(content: np.ndarray, label: str) -> np.ndarray:
    tile = np.full((TILE_H, TILE_W, 3), BG, np.uint8)
    tile[:BAR_H] = (25, 25, 25)
    cv2.putText(tile, label, (10, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.58, WHITE, 1, cv2.LINE_AA)
    ch, cw = content.shape[:2]
    x0 = (TILE_W - cw) // 2
    y0 = BAR_H + (CONTENT_H - ch) // 2
    tile[y0:y0 + ch, x0:x0 + cw] = content
    return tile


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sessions-root", type=Path, required=True)
    ap.add_argument("--work-root", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--session", default="2026-12-29_11-18-40")
    ap.add_argument("--local-index", type=int, default=40)
    args = ap.parse_args()
    out_dir = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    session = args.work_root / args.session
    raw_root = args.sessions_root / args.session
    local_index = args.local_index

    data = json.loads((out_dir / "joint_constrained_attempt.json").read_text(encoding="utf-8"))
    joint = data["full_constrained_joint"]
    K, D = camera_matrices(joint["parameters"])

    # Same synchronization interval for all four routes.
    rows = list(csv.DictReader((session / "timestamps" / "cis_dvs_timestamp_map.csv").open()))
    cis_frame = int(rows[local_index]["cis_frame_index"])
    cap = cv2.VideoCapture(str(raw_root / "cis" / "stereo.mkv"))
    cap.set(cv2.CAP_PROP_POS_FRAMES, cis_frame - 1)
    ok, cis_stereo = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError("CIS frame decode failed")
    cis_left_orig = cis_stereo[:, :1280].copy()
    cis_right_orig = cis_stereo[:, 1280:].copy()

    dvs_orig = {}
    for stream in ("master", "slave"):
        maps = np.load(session / "event_accum" / f"{stream}_interval_maps.npz")["absolute"]
        dvs_orig[stream] = normalize(maps[local_index])

    # Rectify each stereo pair separately with the constrained joint calibration.
    dvs_rel = joint["T_dvs_master_from_camera"]["dvs_slave"]
    dvs_maps = stereo_maps(
        dvs_rel, K["dvs_master"], D["dvs_master"], K["dvs_slave"], D["dvs_slave"], (320, 320),
    )
    cis_rel = joint["parameters"]["T_cis_left_from_camera"]["cis_right"]
    cis_maps = stereo_maps(
        cis_rel, K["cis_left"], D["cis_left"], K["cis_right"], D["cis_right"], (1280, 720),
    )
    dvs_rect = {
        "master": cv2.remap(dvs_orig["master"], *dvs_maps[0], cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT),
        "slave": cv2.remap(dvs_orig["slave"], *dvs_maps[1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT),
    }
    cis_rect = {
        "left": cv2.remap(cis_left_orig, *cis_maps[0], cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT),
        "right": cv2.remap(cis_right_orig, *cis_maps[1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT),
    }

    # Check SB on original and on corrected images. All labels remain native cv2.putText.
    top_tiles, bottom_tiles = [], []
    for cam, name, original, corrected, gray_fn, is_cis in (
        ("cis_left", "CIS L", cis_left_orig, cis_rect["left"], lambda x: x[:, :, 1], True),
        ("cis_right", "CIS R", cis_right_orig, cis_rect["right"], lambda x: x[:, :, 1], True),
    ):
        ok0, p0 = find_sb(gray_fn(original), allow_clahe=True)
        ok1, p1 = find_sb(gray_fn(corrected), allow_clahe=True)
        if not ok1 and cam == "cis_right":
            # The rectified right board sits lower-left; a broad crop restores SB's border behavior.
            x1, y1, x2, y2 = 150, 180, 1100, 720
            crop = corrected[y1:y2, x1:x2, 1]
            found, pts = cv2.findChessboardCornersSB(crop, (5, 4), cv2.CALIB_CB_NORMALIZE_IMAGE)
            if found:
                ok1 = True
                p1 = pts.reshape(-1, 2).astype(np.float32)
                p1[:, 0] += x1
                p1[:, 1] += y1
        print(name, "orig SB", ok0, "rect SB", ok1)
        before = cv2.resize(original, (640, 360), interpolation=cv2.INTER_AREA)
        if ok0:
            draw_sb(before, p0, (0, 0), 0.5, CYAN)
        draw_guides(before, 1.0)
        after = cv2.resize(corrected, (640, 360), interpolation=cv2.INTER_AREA)
        if ok1:
            draw_sb(after, p1, (0, 0), 0.5, GREEN)
        draw_guides(after, 1.0)
        top_tiles.append(place_content(before, f"{name} | before + OpenCV-SB + guides"))
        bottom_tiles.append(place_content(after, f"{name} | rectified + guides"))
    for cam, name, stream in (
        ("dvs_master", "DVS M", "master"),
        ("dvs_slave", "DVS S", "slave"),
    ):
        original, corrected = dvs_orig[stream], dvs_rect[stream]
        ok0, p0 = find_sb(original, allow_clahe=False)
        ok1, p1 = find_sb(corrected, allow_clahe=False)
        if not ok1:
            # Rectification pushes the slave board against the border; reflect padding restores SB's border context.
            pad = 60
            padded = cv2.copyMakeBorder(corrected, pad, pad, pad, pad, cv2.BORDER_REFLECT_101)
            found, pts = cv2.findChessboardCornersSB(padded, (5, 4), cv2.CALIB_CB_NORMALIZE_IMAGE)
            if found:
                candidate = pts.reshape(-1, 2).astype(np.float32) - float(pad)
                # Do not claim a post-rectification detection if the valid board
                # center falls outside the warped frame.
                if candidate[:, 0].min() >= 0 and candidate[:, 1].min() >= 0 and candidate[:, 0].max() < 320 and candidate[:, 1].max() < 320:
                    ok1 = True
                    p1 = candidate
        print(name, "orig SB", ok0, "rect SB", ok1)
        before = cv2.cvtColor(cv2.resize(original, (480, 480), interpolation=cv2.INTER_NEAREST), cv2.COLOR_GRAY2BGR)
        if ok0:
            draw_sb(before, p0, (0, 0), 1.5, CYAN)
        draw_guides(before, 1.5)
        after = cv2.cvtColor(cv2.resize(corrected, (480, 480), interpolation=cv2.INTER_LINEAR), cv2.COLOR_GRAY2BGR)
        if ok1:
            draw_sb(after, p1, (0, 0), 1.5, GREEN)
        draw_guides(after, 1.5)
        top_tiles.append(place_content(before, f"{name} | before + OpenCV-SB + guides"))
        bottom_tiles.append(place_content(after, f"{name} | rectified + guides"))

    top = np.hstack(top_tiles)
    bottom = np.hstack(bottom_tiles)
    canvas = np.vstack([top, bottom])
    out = out_dir / "four_way_sb_and_rectification_overview.jpg"
    cv2.imwrite(str(out), canvas, [cv2.IMWRITE_JPEG_QUALITY, 96])
    print("wrote", out, "shape", canvas.shape)


if __name__ == "__main__":
    main()
