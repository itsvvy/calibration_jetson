#!/usr/bin/env python3
"""Curate the five accepted flashing-board recordings and run OpenCV stereo/joint calibration."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation


PATTERN = (5, 4)
COLS, ROWS = 5, 4
SQUARE_M = 0.041
CAMERAS = ["dvs_master", "dvs_slave", "cis_left", "cis_right"]
SIZES = {"dvs_master": (320, 320), "dvs_slave": (320, 320), "cis_left": (1280, 720), "cis_right": (1280, 720)}
TEMPLATE = np.array([(c, r) for r in range(ROWS) for c in range(COLS)], np.float32)


def homography_rms(points: np.ndarray) -> float:
    h, _ = cv2.findHomography(TEMPLATE, points.astype(np.float32))
    pred = cv2.perspectiveTransform(TEMPLATE.reshape(-1, 1, 2), h).reshape(-1, 2)
    return float(np.sqrt(np.mean(np.sum((pred - points) ** 2, axis=1))))


def load_curated(root: Path) -> tuple[list[str], dict]:
    results = {}
    for session in sorted(p for p in root.iterdir() if p.is_dir() and p.name.startswith("2026-")):
        name = session.name
        roi = np.load(session / "cis_roi" / "cis_detection_roi.npz")
        full = np.load(session / "cis_full" / "cis_detection_full.npz")
        cis_ok = roi["ok"] | full["ok"]
        cis_corners = np.where(roi["ok"][..., None, None], roi["corners"], full["corners"])
        dvs = {
            s: np.load(session / "dvs_detection" / f"{s}_detection.npz")
            for s in ("master", "slave")
        }
        rows = list(csv.DictReader((session / "timestamps" / "cis_dvs_timestamp_map.csv").open()))
        candidates = []
        for i, row in enumerate(rows):
            frame_idx = int(row["cis_frame_index"]) - 1
            if not (cis_ok[frame_idx].all() and dvs["master"]["ok"][i] and dvs["slave"]["ok"][i]):
                continue
            # Same order as CAMERAS: dvs_master, dvs_slave, cis_left, cis_right.
            points = [
                dvs["master"]["corners"][i],
                dvs["slave"]["corners"][i],
                cis_corners[frame_idx, 0],
                cis_corners[frame_idx, 1],
            ]
            errors = [homography_rms(p) for p in points]
            candidates.append((sum(errors), i, frame_idx, points, errors))

        candidates.sort(key=lambda x: x[0])
        selected = candidates[: min(3, len(candidates))]
        if not selected:
            results[name] = {"usable": False, "reason": "no four-way group"}
            continue
        # Average repeated flashes of the same fixed pose. This keeps one
        # independent geometric observation per pose instead of pretending that
        # repeats add new viewpoints.
        averaged = {
            cam: np.mean([item[3][j] for item in selected], axis=0).astype(np.float32)
            for j, cam in enumerate(CAMERAS)
        }
        # CIS and DVS detectors choose opposite (180 deg) board starting corners
        # on poses 1-5. Reverse the DVS indexing so all four share object axes.
        averaged["dvs_master"] = averaged["dvs_master"][::-1].copy()
        averaged["dvs_slave"] = averaged["dvs_slave"][::-1].copy()
        results[name] = {
            "usable": True,
            "selected_local_indices_1based": [x[1] + 1 for x in selected],
            "selected_cis_frame_indices_1based": [x[2] + 1 for x in selected],
            "per_flash_homography_rms_px": [x[4] for x in selected],
            "averaged_corners": averaged,
            "repeat_spread_px": {
                cam: float(np.sqrt(np.mean(np.var([item[3][j] for item in selected], axis=0).sum(axis=1))))
                for j, cam in enumerate(CAMERAS)
            },
        }
    pose_names = [name for name, item in results.items() if item.get("usable")]
    return pose_names, results


def object_points() -> np.ndarray:
    obj = np.zeros((ROWS * COLS, 3), np.float32)
    obj[:, :2] = TEMPLATE * SQUARE_M
    return obj


def calibrate_mono(points_by_pose: list[np.ndarray], size: tuple[int, int]) -> dict:
    obj = object_points()
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 500, 1e-12)
    result = cv2.calibrateCameraExtended(
        [obj.copy() for _ in points_by_pose],
        [p.astype(np.float32).copy() for p in points_by_pose],
        size,
        None,
        None,
        criteria=criteria,
        flags=cv2.CALIB_FIX_K3,
    )
    rms, K, dist, rvecs, tvecs, std_in, std_ex, per_view = result
    return {
        "rms_px": float(rms),
        "K": np.asarray(K, float),
        "dist": np.asarray(dist, float).reshape(-1),
        "rvecs": np.asarray(rvecs, float).reshape(-1, 3),
        "tvecs": np.asarray(tvecs, float).reshape(-1, 3),
        "per_view_px": np.asarray(per_view, float).reshape(-1),
    }


def calibrate_stereo(left: list[np.ndarray], right: list[np.ndarray], size: tuple[int, int], flags: int) -> dict:
    obj = object_points()
    obs = [obj.copy() for _ in left]
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 500, 1e-12)
    z = cv2.stereoCalibrateExtended(
        obs,
        [p.astype(np.float32).copy() for p in left],
        [p.astype(np.float32).copy() for p in right],
        None,
        None,
        None,
        None,
        size,
        np.eye(3, dtype=np.float64),
        np.zeros((3, 1), dtype=np.float64),
        criteria=criteria,
        flags=flags,
    )
    rms, K1, D1, K2, D2, R, T = z[:7]
    rv = Rotation.from_matrix(R).as_rotvec() * 180.0 / np.pi
    return {
        "rms_px": float(rms),
        "K1": np.asarray(K1, float),
        "D1": np.asarray(D1, float).reshape(-1),
        "K2": np.asarray(K2, float),
        "D2": np.asarray(D2, float).reshape(-1),
        "R_left_from_right": np.asarray(R, float),
        "T_left_from_right_m": np.asarray(T, float).reshape(3),
        "baseline_m": float(np.linalg.norm(T)),
        "relative_rotation_deg": (rv.tolist()),
        "flags": int(flags),
    }


def matrix_to_vec(R: np.ndarray, t: np.ndarray) -> np.ndarray:
    return np.r_[Rotation.from_matrix(R).as_rotvec(), np.asarray(t).reshape(3)]


def mean_pose(rotations: list[np.ndarray], translations: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    Rmean = Rotation.from_matrix(rotations).mean().as_matrix()
    return Rmean, np.median(np.asarray(translations), axis=0)


def initial_extrinsic(ref: dict, cam: dict) -> tuple[np.ndarray, np.ndarray]:
    rotations, translations = [], []
    for Rr, tr, Rc, tc in zip(ref["rotations"], ref["translations"], cam["rotations"], cam["translations"]):
        R_rc = Rr @ Rc.T
        t_rc = tr - R_rc @ tc
        rotations.append(R_rc)
        translations.append(t_rc)
    return mean_pose(rotations, translations)


def pack_params(monos: dict, ref_name: str, intrinsics_fixed: bool) -> tuple[np.ndarray, dict]:
    # Parameter layout: each camera 8 intrinsics (fx,fy,cx,cy,k1,k2,p1,p2);
    # non-reference cameras 6 extrinsics; each pose 6 board-pose parameters.
    layout = {"intrinsics": {}, "extrinsics": {}, "poses": {}}
    pieces = []
    cursor = 0
    for cam in CAMERAS:
        if not intrinsics_fixed:
            layout["intrinsics"][cam] = [cursor, cursor + 8]
            K, d = monos[cam]["K"], monos[cam]["dist"].reshape(-1)
            p = np.r_[K[0, 0], K[1, 1], K[0, 2], K[1, 2], d[:4]]
            pieces.append(p.astype(float))
            cursor += 8
    ref = monos[ref_name]
    # poses are initialized in the reference camera frame from its mono fit
    ref_rotations = ref["rotations"]
    ref_translations = ref["translations"]
    for cam in CAMERAS:
        if cam == ref_name:
            continue
        layout["extrinsics"][cam] = [cursor, cursor + 6]
        R, t = initial_extrinsic(ref, monos[cam])
        pieces.append(matrix_to_vec(R, t))
        cursor += 6
    for pidx in range(len(ref_rotations)):
        layout["poses"][pidx] = [cursor, cursor + 6]
        pieces.append(matrix_to_vec(ref_rotations[pidx], ref_translations[pidx]))
        cursor += 6
    return np.concatenate(pieces), layout


def unpack_intrinsics(x: np.ndarray, monos: dict, layout: dict, fixed: bool) -> dict:
    out = {}
    for cam in CAMERAS:
        if fixed:
            K, d = monos[cam]["K"], monos[cam]["dist"]
            out[cam] = np.array([K[0, 0], K[1, 1], K[0, 2], K[1, 2], d[0], d[1], d[2], d[3]], float)
        else:
            a, b = layout["intrinsics"][cam]
            out[cam] = x[a:b]
    return out


def unpack_rig(x: np.ndarray, monos: dict, layout: dict, fixed: bool, ref_name: str, n_poses: int) -> dict:
    intr = unpack_intrinsics(x, monos, layout, fixed)
    extr = {ref_name: (np.eye(3), np.zeros(3))}
    for cam in CAMERAS:
        if cam == ref_name:
            continue
        a, b = layout["extrinsics"][cam]
        rv, tv = x[a:a + 3], x[a + 3:b]
        extr[cam] = (Rotation.from_rotvec(rv).as_matrix(), tv)
    poses = []
    for pidx in range(n_poses):
        a, b = layout["poses"][pidx]
        poses.append((Rotation.from_rotvec(x[a:a + 3]).as_matrix(), x[a + 3:b]))
    return {"intrinsics": intr, "extrinsics": extr, "poses": poses}


def warm_start_non_intrinsics(x: np.ndarray, layout: dict, rig: dict, ref_name: str) -> np.ndarray:
    """Copy optimized extrinsics and board poses into another parameter vector."""
    y = x.copy()
    for cam in CAMERAS:
        if cam == ref_name:
            continue
        a, b = layout["extrinsics"][cam]
        R, t = rig["extrinsics"][cam]
        y[a:b] = matrix_to_vec(R, t)
    for pidx, (R, t) in enumerate(rig["poses"]):
        a, b = layout["poses"][pidx]
        y[a:b] = matrix_to_vec(R, t)
    return y


def project(points_obj: np.ndarray, intr: np.ndarray, R: np.ndarray, t: np.ndarray) -> np.ndarray:
    xyz = points_obj @ R.T + t
    xn = xyz[:, 0] / xyz[:, 2]
    yn = xyz[:, 1] / xyz[:, 2]
    r2 = xn * xn + yn * yn
    fx, fy, cx, cy, k1, k2, p1, p2 = intr
    radial = 1.0 + k1 * r2 + k2 * r2 * r2
    xd = xn * radial + 2.0 * p1 * xn * yn + p2 * (r2 + 2.0 * xn * xn)
    yd = yn * radial + p1 * (r2 + 2.0 * yn * yn) + 2.0 * p2 * xn * yn
    return np.column_stack((fx * xd + cx, fy * yd + cy))


def residual_vector(x: np.ndarray, observations: np.ndarray, monos: dict, layout: dict, fixed: bool, ref_name: str) -> np.ndarray:
    n_poses = observations.shape[0]
    rig = unpack_rig(x, monos, layout, fixed, ref_name, n_poses)
    obj = object_points()
    residuals = []
    R_ref_inv = np.eye(3)
    for pidx in range(n_poses):
        R_rp, t_rp = rig["poses"][pidx]
        for cidx, cam in enumerate(CAMERAS):
            R_rc, t_rc = rig["extrinsics"][cam]
            # X_ref = R_rp X_obj + t_rp; X_cam = R_rc.T (X_ref - t_rc)
            R_cp = R_rc.T @ R_rp
            t_cp = R_rc.T @ (t_rp - t_rc)
            pred = project(obj, rig["intrinsics"][cam], R_cp, t_cp)
            residuals.append((pred - observations[pidx, cidx]).reshape(-1))
    return np.concatenate(residuals)


def reprojection_stats(rig: dict, observations: np.ndarray, names: list[str]) -> dict:
    obj = object_points()
    per_cam = {c: [] for c in CAMERAS}
    per_pose = []
    for pidx in range(observations.shape[0]):
        R_rp, t_rp = rig["poses"][pidx]
        pose_cam = {}
        for cidx, cam in enumerate(CAMERAS):
            R_rc, t_rc = rig["extrinsics"][cam]
            pred = project(obj, rig["intrinsics"][cam], R_rc.T @ R_rp, R_rc.T @ (t_rp - t_rc))
            err = np.linalg.norm(pred - observations[pidx, cidx], axis=1)
            per_cam[cam].append(float(np.sqrt(np.mean(err ** 2))))
            pose_cam[cam] = float(np.sqrt(np.mean(err ** 2)))
        per_pose.append({"pose": names[pidx], "rms_px": pose_cam, "mean_px": float(np.mean(list(pose_cam.values())))})
    return {
        "overall_rms_px": float(np.sqrt(np.mean([v * v for vals in per_cam.values() for v in vals]))),
        "per_camera_rms_px": per_cam,
        "per_pose": per_pose,
    }


def serialize_rig(rig: dict, ref_name: str) -> dict:
    return {
        "reference_camera": ref_name,
        "intrinsics": {c: {k: float(v) for k, v in zip(["fx", "fy", "cx", "cy", "k1", "k2", "p1", "p2"], rig["intrinsics"][c])} for c in CAMERAS},
        "T_reference_from_camera": {
            c: {"rvec": Rotation.from_matrix(R).as_rotvec().tolist(), "t_m": t.tolist()}
            for c, (R, t) in rig["extrinsics"].items()
        },
        "pose_board_in_reference": [
            {"rvec": Rotation.from_matrix(R).as_rotvec().tolist(), "t_m": t.tolist()}
            for R, t in rig["poses"]
        ],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("work_root", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    names, curated = load_curated(args.work_root)
    assert len(names) == 5, names
    obs = np.asarray([[curated[n]["averaged_corners"][c] for c in CAMERAS] for n in names], np.float32)
    np.savez_compressed(
        args.out / "curated_five_pose_inputs.npz",
        pose_names=np.asarray(names),
        cameras=np.asarray(CAMERAS),
        corners_px=obs,
        square_m=np.array(SQUARE_M),
    )

    summary: dict = {
        "square_size_m": SQUARE_M,
        "pattern_inner_corners_cols_rows": list(PATTERN),
        "curated_recordings": curated,
        "used_pose_names": names,
        "effective_geometric_pose_count": len(names),
    }

    monos = {}
    mono_rig = {"intrinsics": {}, "extrinsics": {}, "poses": []}
    for cam in CAMERAS:
        pts = [obs[p, CAMERAS.index(cam)] for p in range(len(names))]
        monos[cam] = calibrate_mono(pts, SIZES[cam])
        Rlist = [Rotation.from_rotvec(r).as_matrix() for r in monos[cam]["rvecs"]]
        tlist = [monos[cam]["tvecs"][i] for i in range(len(names))]
        monos[cam]["rotations"] = Rlist
        monos[cam]["translations"] = tlist
        mono_rig["intrinsics"][cam] = np.r_[
            monos[cam]["K"][0, 0], monos[cam]["K"][1, 1],
            monos[cam]["K"][0, 2], monos[cam]["K"][1, 2],
            monos[cam]["dist"].reshape(-1)[:4],
        ]
        summary.setdefault("monocular_fix_k3", {})[cam] = {
            "rms_px": monos[cam]["rms_px"],
            "K": monos[cam]["K"].tolist(),
            "dist": monos[cam]["dist"].tolist(),
            "per_view_rms_px": monos[cam]["per_view_px"].tolist(),
            "rvec_deg": (monos[cam]["rvecs"] * 180 / np.pi).tolist(),
            "tvec_m": monos[cam]["tvecs"].tolist(),
        }

    summary["stereo_attempts"] = {}
    for label, c1, c2, size in (
        ("dvs_stereo", "dvs_master", "dvs_slave", (320, 320)),
        ("cis_stereo", "cis_left", "cis_right", (1280, 720)),
    ):
        L = [obs[p, CAMERAS.index(c1)] for p in range(len(names))]
        R = [obs[p, CAMERAS.index(c2)] for p in range(len(names))]
        summary["stereo_attempts"][label] = {}
        for mod, flags in (("fix_k3", cv2.CALIB_FIX_K3), ("full_radtan", 0)):
            try:
                result = calibrate_stereo(L, R, size, flags)
                summary["stereo_attempts"][label][mod] = {
                    k: (v.tolist() if isinstance(v, np.ndarray) else v)
                    for k, v in result.items()
                }
            except cv2.error as exc:
                summary["stereo_attempts"][label][mod] = {"error": str(exc)}

    ref_name = "cis_left"  # stable, low-residual reference for the mixed four-camera rig
    # Also report relative to dvs_master after optimization by rigid composition.
    joint = {}
    x_fixed, layout_fixed = pack_params(monos, ref_name, intrinsics_fixed=True)
    r_fixed = residual_vector(x_fixed, obs, monos, layout_fixed, True, ref_name)
    opt_fixed = least_squares(
        residual_vector, x_fixed, args=(obs, monos, layout_fixed, True, ref_name),
        method="trf", loss="linear", x_scale="jac", max_nfev=300, verbose=0,
    )
    rig_fixed = unpack_rig(opt_fixed.x, monos, layout_fixed, True, ref_name, len(names))
    joint["fixed_intrinsics_extrinsic_ba"] = {
        "success": bool(opt_fixed.success),
        "message": opt_fixed.message,
        "initial_rms_px": float(np.sqrt(np.mean(r_fixed ** 2) * 2)),  # 2 coords per residual entry
        "stats": reprojection_stats(rig_fixed, obs, names),
        "parameters": serialize_rig(rig_fixed, ref_name),
        "jacobian_rank": int(np.linalg.matrix_rank(opt_fixed.jac)),
        "jacobian_columns": int(opt_fixed.jac.shape[1]),
    }

    x_full, layout_full = pack_params(monos, ref_name, intrinsics_fixed=False)
    x_full = warm_start_non_intrinsics(x_full, layout_full, rig_fixed, ref_name)
    opt_full = least_squares(
        residual_vector, x_full, args=(obs, monos, layout_full, False, ref_name),
        method="trf", loss="linear", x_scale="jac", max_nfev=500, verbose=0,
    )
    rig_full = unpack_rig(opt_full.x, monos, layout_full, False, ref_name, len(names))
    # Parameter standard deviations from J^T J (pixel covariance assumed from fit).
    dof = max(1, opt_full.fun.size - opt_full.x.size)
    sigma2 = float(np.sum(opt_full.fun ** 2)) / dof
    # SVD of J avoids squaring the very large condition number of J^T J.
    _, singular_values, vt = np.linalg.svd(opt_full.jac, full_matrices=False)
    inv_s2 = np.zeros_like(singular_values)
    keep = singular_values > singular_values[0] * 1e-12
    inv_s2[keep] = 1.0 / singular_values[keep] ** 2
    param_var = np.sum((vt.T ** 2) * inv_s2[None, :], axis=1) * sigma2
    std = np.sqrt(np.maximum(param_var, 0.0))
    joint["full_joint_refine"] = {
        "success": bool(opt_full.success),
        "message": opt_full.message,
        "stats": reprojection_stats(rig_full, obs, names),
        "parameters": serialize_rig(rig_full, ref_name),
        "parameter_std": {
            c: {k: float(v) for k, v in zip(["fx", "fy", "cx", "cy", "k1", "k2", "p1", "p2"], std[slice(*layout_full["intrinsics"][c])])}
            for c in CAMERAS
        },
        "extrinsic_std": {
            c: {"rvec_std": std[a:a + 3].tolist(), "t_std_m": std[a + 3:b].tolist()}
            for c in CAMERAS if c != ref_name
            for a, b in [layout_full["extrinsics"][c]]
        },
        "jacobian_rank": int(np.linalg.matrix_rank(opt_full.jac)),
        "jacobian_columns": int(opt_full.jac.shape[1]),
        "condition_number": float(singular_values[0] / singular_values[-1]),
    }
    summary["joint_attempts"] = joint
    # Express full joint extrinsics relative to dvs_master too.
    params = rig_full
    # X_ref = R_ref_d (X_master) + t_ref_d  (ref <- master)
    R_ref_d, t_ref_d = params["extrinsics"]["dvs_master"]
    rel = {}
    for c in CAMERAS:
        R_ref_c, t_ref_c = params["extrinsics"][c]
        R_d_c = R_ref_d.T @ R_ref_c
        t_d_c = R_ref_d.T @ (t_ref_c - t_ref_d)
        rel[c] = {"rvec": Rotation.from_matrix(R_d_c).as_rotvec().tolist(), "t_m": t_d_c.tolist(), "baseline_m": float(np.linalg.norm(t_d_c))}
    summary["joint_attempts"]["full_joint_refine"]["T_dvs_master_from_camera"] = rel

    # Leave-one-pose-out validation of the full joint model. Four poses are
    # used to refit all intrinsics/extrinsics; the held-out pose gets a new
    # common board pose and is scored without touching any rig parameter.
    lopos = []
    fold_intrinsics = []
    for heldout in range(len(names)):
        train_idx = [i for i in range(len(names)) if i != heldout]
        train_obs = obs[train_idx]
        fold_monos = {}
        for cam in CAMERAS:
            pts = [train_obs[p, CAMERAS.index(cam)] for p in range(len(train_idx))]
            fold_monos[cam] = calibrate_mono(pts, SIZES[cam])
            fold_monos[cam]["rotations"] = [Rotation.from_rotvec(r).as_matrix() for r in fold_monos[cam]["rvecs"]]
            fold_monos[cam]["translations"] = list(fold_monos[cam]["tvecs"])
        xf, lf = pack_params(fold_monos, ref_name, intrinsics_fixed=True)
        of = least_squares(
            residual_vector, xf, args=(train_obs, fold_monos, lf, True, ref_name),
            method="trf", loss="linear", x_scale="jac", max_nfev=300,
        )
        rigf = unpack_rig(of.x, fold_monos, lf, True, ref_name, len(train_idx))
        xg, lg = pack_params(fold_monos, ref_name, intrinsics_fixed=False)
        xg = warm_start_non_intrinsics(xg, lg, rigf, ref_name)
        og = least_squares(
            residual_vector, xg, args=(train_obs, fold_monos, lg, False, ref_name),
            method="trf", loss="linear", x_scale="jac", max_nfev=500,
        )
        rigg = unpack_rig(og.x, fold_monos, lg, False, ref_name, len(train_idx))
        fold_intrinsics.append({
            cam: np.asarray(rigg["intrinsics"][cam], float) for cam in CAMERAS
        })

        # Initialize the held-out common board pose from the reference camera.
        intr_ref = rigg["intrinsics"][ref_name]
        Kinit = np.array([[intr_ref[0], 0, intr_ref[2]], [0, intr_ref[1], intr_ref[3]], [0, 0, 1.0]])
        Dinit = np.array([intr_ref[4], intr_ref[5], intr_ref[6], intr_ref[7], 0.0])
        okp, rvec0, tvec0 = cv2.solvePnP(
            object_points(), obs[heldout, CAMERAS.index(ref_name)].astype(np.float32),
            Kinit, Dinit, flags=cv2.SOLVEPNP_ITERATIVE,
        )
        q0 = np.r_[rvec0.reshape(3), tvec0.reshape(3)]

        def heldout_res(q: np.ndarray) -> np.ndarray:
            R_rp = Rotation.from_rotvec(q[:3]).as_matrix()
            t_rp = q[3:6]
            res = []
            for cidx, cam in enumerate(CAMERAS):
                R_rc, t_rc = rigg["extrinsics"][cam]
                pred = project(object_points(), rigg["intrinsics"][cam], R_rc.T @ R_rp, R_rc.T @ (t_rp - t_rc))
                res.append((pred - obs[heldout, cidx]).reshape(-1))
            return np.concatenate(res)

        oq = least_squares(heldout_res, q0, method="trf", loss="linear", x_scale="jac", max_nfev=300)
        Rq = Rotation.from_rotvec(oq.x[:3]).as_matrix()
        tq = oq.x[3:6]
        per_cam_rms = {}
        for cidx, cam in enumerate(CAMERAS):
            R_rc, t_rc = rigg["extrinsics"][cam]
            pred = project(object_points(), rigg["intrinsics"][cam], R_rc.T @ Rq, R_rc.T @ (tq - t_rc))
            per_cam_rms[cam] = float(np.sqrt(np.mean(np.sum((pred - obs[heldout, cidx]) ** 2, axis=1))))

        # Compare fold extrinsics with the all-five-pose fit.
        extrinsic_delta = {}
        for cam in CAMERAS:
            if cam == ref_name:
                continue
            R_fold, t_fold = rigg["extrinsics"][cam]
            R_all, t_all = rig_full["extrinsics"][cam]
            dR = Rotation.from_matrix(R_fold.T @ R_all).magnitude() * 180.0 / np.pi
            dt = float(np.linalg.norm(t_fold - t_all))
            extrinsic_delta[cam] = {"rotation_deg": float(dR), "translation_m": dt}
        lopos.append({
            "heldout_pose": names[heldout],
            "heldout_reprojection_rms_px": {
                "overall": float(np.sqrt(np.mean([v * v for v in per_cam_rms.values()]))),
                "per_camera": per_cam_rms,
            },
            "fold_extrinsics_vs_all5": extrinsic_delta,
            "fold_training_rms_px": float(np.sqrt(np.mean((og.fun * 1.0) ** 2) * 2.0)),
        })
    summary["joint_attempts"]["full_joint_refine"]["leave_one_pose_out"] = lopos
    summary["joint_attempts"]["full_joint_refine"]["lopo_intrinsic_stability"] = {
        cam: {
            name: {
                "mean": float(np.mean([fold[cam][i] for fold in fold_intrinsics])),
                "std": float(np.std([fold[cam][i] for fold in fold_intrinsics])),
                "min": float(np.min([fold[cam][i] for fold in fold_intrinsics])),
                "max": float(np.max([fold[cam][i] for fold in fold_intrinsics])),
            }
            for i, name in enumerate(["fx", "fy", "cx", "cy", "k1", "k2", "p1", "p2"])
        }
        for cam in CAMERAS
    }

    # Save a readable JSON with NumPy values converted.
    def clean(o):
        if isinstance(o, dict):
            return {k: clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [clean(v) for v in o]
        if isinstance(o, np.ndarray):
            return o.tolist()
        if isinstance(o, (np.floating, np.integer)):
            return o.item()
        return o

    (args.out / "multipose_calibration_attempt.json").write_text(
        json.dumps(clean(summary), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    # Console digest
    print("used poses:", names)
    for cam in CAMERAS:
        m = summary["monocular_fix_k3"][cam]
        print("mono", cam, "rms", round(m["rms_px"], 3), "fx,fy", np.round([m["K"][0][0], m["K"][1][1]], 1).tolist(), "dist", np.round(m["dist"], 3).tolist())
    for lab in ("dvs_stereo", "cis_stereo"):
        s = summary["stereo_attempts"][lab]["fix_k3"]
        print(lab, "rms", round(s["rms_px"], 3), "baseline", round(s["baseline_m"], 4), "rot_deg", np.round(s["relative_rotation_deg"], 2).tolist(), "D1", np.round(s["D1"], 3).tolist(), "D2", np.round(s["D2"], 3).tolist())
    for lab in ("fixed_intrinsics_extrinsic_ba", "full_joint_refine"):
        j = joint[lab]
        print(lab, "rms", round(j["stats"]["overall_rms_px"], 3), "rank", j["jacobian_rank"], "/", j["jacobian_columns"])
        if "parameter_std" in j:
            for cam in CAMERAS:
                print("  std", cam, {k: round(v, 5) for k, v in j["parameter_std"][cam].items()})
        if "leave_one_pose_out" in j:
            for row in j["leave_one_pose_out"]:
                print("  LOPO", row["heldout_pose"], "heldout rms", round(row["heldout_reprojection_rms_px"]["overall"], 3))


if __name__ == "__main__":
    main()
