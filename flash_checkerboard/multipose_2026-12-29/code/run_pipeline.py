#!/usr/bin/env python3
"""Run the complete five-pose flashing-checkerboard calibration from extracted sessions."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


CODE = Path(__file__).resolve().parent


def run(cmd: list[str]) -> None:
    print("+", " ".join(str(x) for x in cmd), flush=True)
    subprocess.run(cmd, cwd=CODE, check=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sessions-root", type=Path, required=True, help="extracted cis_dvs directory containing five session folders")
    ap.add_argument("--work-root", type=Path, required=True)
    ap.add_argument("--results-dir", type=Path, required=True)
    args = ap.parse_args()
    sessions_root = args.sessions_root.resolve()
    work_root = args.work_root.resolve()
    results_dir = args.results_dir.resolve()
    sessions = sorted(p for p in sessions_root.iterdir() if p.is_dir() and p.name.startswith("2026-"))
    if len(sessions) != 5:
        raise RuntimeError(f"expected exactly 5 usable sessions, found {len(sessions)}: {[p.name for p in sessions]}")
    work_root.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)
    py = sys.executable

    for session in sessions:
        name = session.name
        run([py, "prepare_timestamps.py", str(session), "--out", str(work_root / name / "timestamps")])
        run([py, "integrate_events.py", str(session), str(work_root / name / "timestamps"), "--out", str(work_root / name / "event_accum")])

    run([py, "detect_cis_roi.py", str(sessions_root), "--out", str(work_root)])
    run([py, "detect_cis_full.py", str(sessions_root), "--out", str(work_root)])
    run([py, "detect_dvs_ensemble.py", str(work_root)])
    run([py, "calibrate_multipose.py", str(work_root), "--out", str(results_dir)])
    run([py, "calibrate_joint_constrained.py", str(work_root), "--out", str(results_dir)])
    run([py, "export_calibration_yaml.py", str(results_dir / "joint_constrained_attempt.json"), "--out", str(results_dir)])
    run([
        py, "make_four_way_reference.py",
        "--sessions-root", str(sessions_root),
        "--work-root", str(work_root),
        "--out-dir", str(results_dir),
    ])
    print("done:", results_dir, flush=True)


if __name__ == "__main__":
    main()
