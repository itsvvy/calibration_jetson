#!/usr/bin/env python3
"""Export accepted constrained joint calibration to OpenCV-oriented YAML files."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
import yaml


CAMERAS = ("dvs_master", "dvs_slave", "cis_left", "cis_right")
SIZES = {
    "dvs_master": [320, 320],
    "dvs_slave": [320, 320],
    "cis_left": [1280, 720],
    "cis_right": [1280, 720],
}


def mat_list(a: np.ndarray) -> list[list[float]]:
    return np.asarray(a, dtype=float).tolist()


def distortion_vector(data: dict) -> list[float]:
    return [
        float(data.get("k1", 0.0)),
        float(data.get("k2", 0.0)),
        float(data.get("p1", 0.0)),
        float(data.get("p2", 0.0)),
        float(data.get("k3", 0.0)),
    ]


def camera_matrix(data: dict) -> np.ndarray:
    return np.array(
        [[data["fx"], 0.0, data["cx"]], [0.0, data["fy"], data["cy"]], [0.0, 0.0, 1.0]],
        dtype=np.float64,
    )


def stereo_opencv_transform(rel_ref_from_cam2: dict) -> tuple[np.ndarray, np.ndarray]:
    """Convert X_ref = R_rel X_cam2 + t_rel to OpenCV X_cam2 = R X_ref + T."""
    R_rel = cv2.Rodrigues(np.asarray(rel_ref_from_cam2["rvec"], dtype=np.float64))[0]
    t_rel = np.asarray(rel_ref_from_cam2["t_m"], dtype=np.float64).reshape(3)
    R = R_rel.T
    T = -R @ t_rel
    return R, T


def dump_yaml(path: Path, header: str, data: dict) -> None:
    text = header.rstrip() + "\n" + yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
    path.write_text(text, encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("joint_json", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    source = json.loads(args.joint_json.read_text(encoding="utf-8"))
    joint = source["full_constrained_joint"]
    params = joint["parameters"]
    intr = params["intrinsics"]
    ref_transforms = joint["T_dvs_master_from_camera"]

    # 1) All-four-camera joint calibration, reference = dvs_master.
    cameras = {}
    for cam in CAMERAS:
        data = intr[cam]
        dist = distortion_vector(data)
        cameras[cam] = {
            "image_size_wh": SIZES[cam],
            "camera_model": "pinhole",
            "distortion_model": "radtan_k1_only" if cam.startswith("dvs_") else "radtan_k1_k2_p1_p2_k3_zero",
            "camera_matrix": mat_list(camera_matrix(data)),
            "distortion_coefficients_k1_k2_p1_p2_k3": dist,
            "T_reference_from_camera": {
                "R": mat_list(cv2.Rodrigues(np.asarray(ref_transforms[cam]["rvec"], dtype=np.float64))[0]),
                "t_m": np.asarray(ref_transforms[cam]["t_m"], dtype=np.float64).tolist(),
            },
        }
    fixed = None
    docs = {
        "schema": "opencv-flash-checkerboard-joint-v1",
        "calibration_id": "flash_checkerboard_2026-12-29_five_pose",
        "status": "accepted_for_current_low_spec_task",
        "square_size_m": 0.041,
        "target_inner_corners_cols_rows": [5, 4],
        "used_pose_count": 5,
        "used_recordings": source["used_pose_names"],
        "reference_camera": "dvs_master",
        "transform_convention": (
            "X_dvs_master = R @ X_camera + t_m for every camera entry. "
            "Intrinsics/distortion follow OpenCV pinhole-radtan; k3 is omitted/fixed to zero."
        ),
        "reprojection_rms_px": {
            "overall": float(joint["rms_px"]),
            "per_camera": {cam: float(np.mean(vals)) for cam, vals in joint["stats"]["per_camera_rms_px"].items()},
            "per_camera_max_over_used_poses": {cam: float(np.max(vals)) for cam, vals in joint["stats"]["per_camera_rms_px"].items()},
        },
        "cameras": cameras,
    }
    dump_yaml(
        args.out / "four_camera_joint.yaml",
        "# Accepted five-pose flashing-checkerboard calibration (OpenCV/SciPy, local run).\n"
        "# Intrinsics/distortion are in pixels for the listed image sizes; translations are metres.\n"
        "# Extrinsics: X_dvs_master = R @ X_camera + t_m.",
        docs,
    )

    # 2) Practical stereo pair YAMLs using the familiar OpenCV stereoRectify input convention.
    for filename, left, right, rel in (
        (
            "dvs_stereo.yaml",
            "dvs_master",
            "dvs_slave",
            ref_transforms["dvs_slave"],
        ),
        (
            "cis_stereo.yaml",
            "cis_left",
            "cis_right",
            params["T_cis_left_from_camera"]["cis_right"],
        ),
    ):
        R, T = stereo_opencv_transform(rel)
        pair = {
            "schema": "opencv-stereo-rectify-v1",
            "calibration_id": f"{left}_{right}_flash_checkerboard_2026-12-29",
            "source_model": "five-pose constrained four-camera joint calibration",
            "left_camera": left,
            "right_camera": right,
            "image_size_wh": SIZES[left],
            "camera_model": "pinhole",
            "distortion_model": "radtan_k1_only" if left.startswith("dvs_") else "radtan_k1_k2_p1_p2_k3_zero",
            "K_left": mat_list(camera_matrix(intr[left])),
            "D_left": distortion_vector(intr[left]),
            "K_right": mat_list(camera_matrix(intr[right])),
            "D_right": distortion_vector(intr[right]),
            "stereo": {
                "convention": "OpenCV stereoRectify input: X_right = R @ X_left + T_m",
                "R_right_from_left": mat_list(R),
                "T_m_right_from_left": np.asarray(T, dtype=np.float64).tolist(),
                "baseline_m": float(np.linalg.norm(T)),
            },
        }
        dump_yaml(
            args.out / filename,
            "# OpenCV stereoRectify input convention: X_right = R @ X_left + T_m.\n"
            "# K/D are the accepted constrained joint estimate; translations are metres.",
            pair,
        )

    print("wrote", args.out / "four_camera_joint.yaml")
    print("wrote", args.out / "dvs_stereo.yaml")
    print("wrote", args.out / "cis_stereo.yaml")


if __name__ == "__main__":
    main()
