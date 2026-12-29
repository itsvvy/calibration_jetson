#!/usr/bin/env python3
"""Four-camera joint refinement with a parsimonious DVS distortion model.

DVS uses radial k1 only (tangential/k2/k3 fixed to zero); CIS uses
pinhole-radtan k1,k2,p1,p2. The five-pose DVS data do not support the larger
model without severe k1/k2 trade-off.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

import calibrate_multipose as base


CAMERAS = base.CAMERAS
REF = "cis_left"
INTR_NAMES = {
    "dvs_master": ["fx", "fy", "cx", "cy", "k1"],
    "dvs_slave": ["fx", "fy", "cx", "cy", "k1"],
    "cis_left": ["fx", "fy", "cx", "cy", "k1", "k2", "p1", "p2"],
    "cis_right": ["fx", "fy", "cx", "cy", "k1", "k2", "p1", "p2"],
}


def project_cam(points_obj: np.ndarray, intr: np.ndarray, R: np.ndarray, t: np.ndarray) -> np.ndarray:
    xyz = points_obj @ R.T + t
    xn, yn = xyz[:, 0] / xyz[:, 2], xyz[:, 1] / xyz[:, 2]
    r2 = xn * xn + yn * yn
    fx, fy, cx, cy, k1 = intr[:5]
    if len(intr) == 5:
        k2 = p1 = p2 = 0.0
    else:
        k2, p1, p2 = intr[5:8]
    radial = 1.0 + k1 * r2 + k2 * r2 * r2
    xd = xn * radial + 2.0 * p1 * xn * yn + p2 * (r2 + 2.0 * xn * xn)
    yd = yn * radial + p1 * (r2 + 2.0 * yn * yn) + 2.0 * p2 * xn * yn
    return np.column_stack((fx * xd + cx, fy * yd + cy))


def pack(initial_intr: dict, mono_poses: dict, fixed: bool) -> tuple[np.ndarray, dict]:
    lay = {"intr": {}, "extr": {}, "poses": {}}
    pieces, cursor = [], 0
    for cam in CAMERAS:
        if not fixed:
            lay["intr"][cam] = [cursor, cursor + len(INTR_NAMES[cam])]
            pieces.append(initial_intr[cam])
            cursor += len(INTR_NAMES[cam])
    ref = mono_poses[REF]
    for cam in CAMERAS:
        if cam == REF:
            continue
        lay["extr"][cam] = [cursor, cursor + 6]
        Rr, tr = ref  # placeholders replaced below
        cursor += 6
        pieces.append(np.zeros(6))
    n_pose = len(mono_poses[REF][0])
    for p in range(n_pose):
        lay["poses"][p] = [cursor, cursor + 6]
        pieces.append(np.zeros(6))
        cursor += 6
    return np.concatenate(pieces), lay


def populate_init(x: np.ndarray, lay: dict, mono: dict, fixed: bool) -> np.ndarray:
    y = x.copy()
    for cam in CAMERAS:
        if not fixed:
            a, b = lay["intr"][cam]
            y[a:b] = mono[cam]["init_intr"]
    ref = mono[REF]
    ref_R = [Rotation.from_rotvec(r).as_matrix() for r in ref["rvecs"]]
    ref_t = [np.asarray(t).reshape(3) for t in ref["tvecs"]]
    for cam in CAMERAS:
        if cam == REF:
            continue
        Rc = [Rotation.from_rotvec(r).as_matrix() for r in mono[cam]["rvecs"]]
        tc = [np.asarray(t).reshape(3) for t in mono[cam]["tvecs"]]
        Rs, ts = [], []
        for Rr, tr, Rci, tci in zip(ref_R, ref_t, Rc, tc):
            R_rc = Rr @ Rci.T
            Rs.append(R_rc)
            ts.append(tr - R_rc @ tci)
        Rm = Rotation.from_matrix(Rs).mean().as_matrix()
        tm = np.median(ts, axis=0)
        a, b = lay["extr"][cam]
        y[a:b] = np.r_[Rotation.from_matrix(Rm).as_rotvec(), tm]
    for p in range(len(ref_R)):
        a, b = lay["poses"][p]
        y[a:b] = np.r_[Rotation.from_matrix(ref_R[p]).as_rotvec(), ref_t[p]]
    return y


def unpack(x: np.ndarray, initial_intr: dict, lay: dict, fixed: bool, n_pose: int) -> dict:
    intr = {}
    for cam in CAMERAS:
        if fixed:
            intr[cam] = initial_intr[cam].copy()
        else:
            a, b = lay["intr"][cam]
            intr[cam] = x[a:b].copy()
    extr = {REF: (np.eye(3), np.zeros(3))}
    for cam in CAMERAS:
        if cam == REF:
            continue
        a, b = lay["extr"][cam]
        extr[cam] = (Rotation.from_rotvec(x[a:a + 3]).as_matrix(), x[a + 3:b].copy())
    poses = []
    for p in range(n_pose):
        a, b = lay["poses"][p]
        poses.append((Rotation.from_rotvec(x[a:a + 3]).as_matrix(), x[a + 3:b].copy()))
    return {"intr": intr, "extr": extr, "poses": poses}


def residual(x: np.ndarray, obs: np.ndarray, initial_intr: dict, lay: dict, fixed: bool) -> np.ndarray:
    rig = unpack(x, initial_intr, lay, fixed, obs.shape[0])
    obj = base.object_points()
    out = []
    for p, (R_rp, t_rp) in enumerate(rig["poses"]):
        for ci, cam in enumerate(CAMERAS):
            R_rc, t_rc = rig["extr"][cam]
            pred = project_cam(obj, rig["intr"][cam], R_rc.T @ R_rp, R_rc.T @ (t_rp - t_rc))
            out.append((pred - obs[p, ci]).reshape(-1))
    return np.concatenate(out)


def stats(rig: dict, obs: np.ndarray, names: list[str]) -> dict:
    obj = base.object_points()
    per_cam = {c: [] for c in CAMERAS}
    per_pose = []
    for p in range(obs.shape[0]):
        R_rp, t_rp = rig["poses"][p]
        vals = {}
        for ci, cam in enumerate(CAMERAS):
            R_rc, t_rc = rig["extr"][cam]
            pred = project_cam(obj, rig["intr"][cam], R_rc.T @ R_rp, R_rc.T @ (t_rp - t_rc))
            err = np.linalg.norm(pred - obs[p, ci], axis=1)
            val = float(np.sqrt(np.mean(err ** 2)))
            vals[cam] = val
            per_cam[cam].append(val)
        per_pose.append({"pose": names[p], "rms_px": vals, "mean_px": float(np.mean(list(vals.values())))})
    return {
        "overall_rms_px": float(np.sqrt(np.mean([v * v for vs in per_cam.values() for v in vs]))),
        "per_camera_rms_px": per_cam,
        "per_pose": per_pose,
    }


def serial_params(rig: dict) -> dict:
    return {
        "intrinsics": {
            c: {k: float(v) for k, v in zip(INTR_NAMES[c], rig["intr"][c])}
            for c in CAMERAS
        },
        "T_cis_left_from_camera": {
            c: {"rvec": Rotation.from_matrix(R).as_rotvec().tolist(), "t_m": t.tolist()}
            for c, (R, t) in rig["extr"].items()
        },
        "pose_board_in_cis_left": [
            {"rvec": Rotation.from_matrix(R).as_rotvec().tolist(), "t_m": t.tolist()}
            for R, t in rig["poses"]
        ],
    }


def relative_extrinsics(rig: dict, ref_name: str) -> dict:
    Rr, tr = rig["extr"][ref_name]
    out = {}
    for cam in CAMERAS:
        Rc, tc = rig["extr"][cam]
        R = Rr.T @ Rc
        t = Rr.T @ (tc - tr)
        out[cam] = {
            "rvec": Rotation.from_matrix(R).as_rotvec().tolist(),
            "t_m": t.tolist(),
            "baseline_m": float(np.linalg.norm(t)),
        }
    return out


def init_models(obs: np.ndarray, train_idx: list[int]) -> dict:
    out = {}
    # Start each mono pose from independent per-camera calibration.
    for cam in CAMERAS:
        pts = [obs[p, CAMERAS.index(cam)] for p in train_idx]
        out[cam] = base.calibrate_mono(pts, base.SIZES[cam])
    # Use stereo constraints for lower-dimensional distortion models.
    dvs_indices = [CAMERAS.index(c) for c in ("dvs_master", "dvs_slave")]
    cis_indices = [CAMERAS.index(c) for c in ("cis_left", "cis_right")]
    dflags = cv2.CALIB_FIX_K2 | cv2.CALIB_FIX_K3 | cv2.CALIB_ZERO_TANGENT_DIST
    d = base.calibrate_stereo(
        [obs[p, dvs_indices[0]] for p in train_idx],
        [obs[p, dvs_indices[1]] for p in train_idx],
        (320, 320), dflags,
    )
    c = base.calibrate_stereo(
        [obs[p, cis_indices[0]] for p in train_idx],
        [obs[p, cis_indices[1]] for p in train_idx],
        (1280, 720), cv2.CALIB_FIX_K3,
    )
    out["dvs_master"]["init_intr"] = np.r_[d["K1"][0, 0], d["K1"][1, 1], d["K1"][0, 2], d["K1"][1, 2], d["D1"][0]]
    out["dvs_slave"]["init_intr"] = np.r_[d["K2"][0, 0], d["K2"][1, 1], d["K2"][0, 2], d["K2"][1, 2], d["D2"][0]]
    out["cis_left"]["init_intr"] = np.r_[c["K1"][0, 0], c["K1"][1, 1], c["K1"][0, 2], c["K1"][1, 2], c["D1"][:4]]
    out["cis_right"]["init_intr"] = np.r_[c["K2"][0, 0], c["K2"][1, 1], c["K2"][0, 2], c["K2"][1, 2], c["D2"][:4]]
    return out


def fit(obs: np.ndarray, train_idx: list[int]) -> tuple[dict, dict, float]:
    mono = init_models(obs, train_idx)
    train_obs = obs[train_idx]
    initial_intr = {c: mono[c]["init_intr"] for c in CAMERAS}
    n_pose = len(train_idx)
    xf, lf = pack(initial_intr, {c: (mono[c]["rvecs"], mono[c]["tvecs"]) for c in CAMERAS}, fixed=True)
    xf = populate_init(xf, lf, mono, fixed=True)
    of = least_squares(
        residual, xf, args=(train_obs, initial_intr, lf, True),
        method="trf", loss="linear", x_scale="jac", max_nfev=400,
    )
    rigf = unpack(of.x, initial_intr, lf, True, n_pose)
    xg, lg = pack(initial_intr, {c: (mono[c]["rvecs"], mono[c]["tvecs"]) for c in CAMERAS}, fixed=False)
    xg = populate_init(xg, lg, mono, fixed=False)
    # warm start extrinsics/poses from fixed-intrinsics BA
    for cam in CAMERAS:
        if cam == REF:
            continue
        a, b = lg["extr"][cam]
        R, t = rigf["extr"][cam]
        xg[a:b] = np.r_[Rotation.from_matrix(R).as_rotvec(), t]
    for p, (R, t) in enumerate(rigf["poses"]):
        a, b = lg["poses"][p]
        xg[a:b] = np.r_[Rotation.from_matrix(R).as_rotvec(), t]
    og = least_squares(
        residual, xg, args=(train_obs, initial_intr, lg, False),
        method="trf", loss="linear", x_scale="jac", max_nfev=700,
    )
    rms_train = float(np.sqrt(np.mean(og.fun ** 2) * 2.0))
    return unpack(og.x, initial_intr, lg, False, n_pose), {
        "x": og, "layout": lg, "initial_intr": initial_intr, "rig_fixed": rigf, "of": of,
    }, rms_train


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("work_root", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    names, curated = base.load_curated(args.work_root)
    obs = np.asarray([[curated[n]["averaged_corners"][c] for c in CAMERAS] for n in names], np.float32)
    rig, fit_info, train_rms = fit(obs, list(range(len(names))))
    og, lg = fit_info["x"], fit_info["layout"]
    # Standard errors from SVD of J.
    svals = np.linalg.svd(og.jac, compute_uv=False)
    _, sv, vt = np.linalg.svd(og.jac, full_matrices=False)
    dof = max(1, og.fun.size - og.x.size)
    sigma2 = float(np.sum(og.fun ** 2)) / dof
    inv_s2 = np.zeros_like(sv)
    keep = sv > sv[0] * 1e-12
    inv_s2[keep] = 1.0 / sv[keep] ** 2
    pstd = np.sqrt(np.maximum(np.sum((vt.T ** 2) * inv_s2[None, :], axis=1) * sigma2, 0.0))
    std_out = {}
    for cam in CAMERAS:
        a, b = lg["intr"][cam]
        std_out[cam] = {k: float(v) for k, v in zip(INTR_NAMES[cam], pstd[a:b])}
    summary = {
        "model": {"DVS": "pinhole-radtan k1 only", "CIS": "pinhole-radtan k1,k2,p1,p2; k3=0"},
        "square_size_m": base.SQUARE_M,
        "used_pose_names": names,
        "fixed_intrinsics_stage": {
            "rms_px": float(np.sqrt(np.mean(fit_info["of"].fun ** 2) * 2.0)),
            "rank": int(np.linalg.matrix_rank(fit_info["of"].jac)),
            "columns": int(fit_info["of"].jac.shape[1]),
        },
        "full_constrained_joint": {
            "rms_px": train_rms,
            "stats": stats(rig, obs, names),
            "parameters": serial_params(rig),
            "parameter_std_from_hessian": std_out,
            "jacobian_rank": int(np.linalg.matrix_rank(og.jac)),
            "jacobian_columns": int(og.jac.shape[1]),
            "condition_number": float(sv[0] / sv[-1]),
            "T_cis_left_from_camera": serial_params(rig)["T_cis_left_from_camera"],
            "T_dvs_master_from_camera": relative_extrinsics(rig, "dvs_master"),
        },
        "leave_one_pose_out": [],
    }
    for ho in range(len(names)):
        train_idx = [i for i in range(len(names)) if i != ho]
        fold_rig, _, fold_rms = fit(obs, train_idx)
        # Solve a new common board pose for held-out observations.
        intr_ref = fold_rig["intr"][REF]
        K = np.array([[intr_ref[0], 0, intr_ref[2]], [0, intr_ref[1], intr_ref[3]], [0, 0, 1.0]])
        D = np.array([intr_ref[4], 0, 0, 0, 0.0]) if len(intr_ref) == 5 else np.r_[intr_ref[4:8], 0.0]
        okp, rv0, tv0 = cv2.solvePnP(
            base.object_points(), obs[ho, CAMERAS.index(REF)].astype(np.float32),
            K, D, flags=cv2.SOLVEPNP_ITERATIVE,
        )
        q0 = np.r_[rv0.reshape(3), tv0.reshape(3)]
        def one_pose_res(q: np.ndarray) -> np.ndarray:
            R_rp = Rotation.from_rotvec(q[:3]).as_matrix()
            t_rp = q[3:6]
            rr = []
            for ci, cam in enumerate(CAMERAS):
                R_rc, t_rc = fold_rig["extr"][cam]
                pred = project_cam(base.object_points(), fold_rig["intr"][cam], R_rc.T @ R_rp, R_rc.T @ (t_rp - t_rc))
                rr.append((pred - obs[ho, ci]).reshape(-1))
            return np.concatenate(rr)
        oq = least_squares(one_pose_res, q0, method="trf", loss="linear", x_scale="jac", max_nfev=300)
        Rq = Rotation.from_rotvec(oq.x[:3]).as_matrix()
        tq = oq.x[3:6]
        per_cam = {}
        for ci, cam in enumerate(CAMERAS):
            R_rc, t_rc = fold_rig["extr"][cam]
            pred = project_cam(base.object_points(), fold_rig["intr"][cam], R_rc.T @ Rq, R_rc.T @ (tq - t_rc))
            per_cam[cam] = float(np.sqrt(np.mean(np.sum((pred - obs[ho, ci]) ** 2, axis=1))))
        edelta = {}
        for cam in CAMERAS:
            if cam == REF:
                continue
            Rf, tf = fold_rig["extr"][cam]
            Ra, ta = rig["extr"][cam]
            edelta[cam] = {
                "rotation_deg": float(Rotation.from_matrix(Rf.T @ Ra).magnitude() * 180 / np.pi),
                "translation_m": float(np.linalg.norm(tf - ta)),
            }
        summary["leave_one_pose_out"].append({
            "heldout_pose": names[ho],
            "fold_training_rms_px": fold_rms,
            "heldout_overall_rms_px": float(np.sqrt(np.mean([v * v for v in per_cam.values()]))),
            "heldout_per_camera_rms_px": per_cam,
            "fold_extrinsics_vs_all5": edelta,
        })
    (args.out / "joint_constrained_attempt.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("constrained joint RMS", round(train_rms, 4), "rank", summary["full_constrained_joint"]["jacobian_rank"], "/", summary["full_constrained_joint"]["jacobian_columns"])
    for cam in CAMERAS:
        print(cam, summary["full_constrained_joint"]["parameters"]["intrinsics"][cam], "std", {k: round(v, 4) for k, v in std_out[cam].items()})
    print("relative dvs_master", summary["full_constrained_joint"]["T_dvs_master_from_camera"])
    for row in summary["leave_one_pose_out"]:
        print("LOPO", row["heldout_pose"], round(row["heldout_overall_rms_px"], 3), {k: round(v["translation_m"] * 1000, 2) for k, v in row["fold_extrinsics_vs_all5"].items()})


if __name__ == "__main__":
    main()
