#!/usr/bin/env python3
"""Diagnostic only: redraw clean boards at SB corners extracted from event maps.

This bypasses Kalibr's classic detector and is not an independent intensity
reconstruction. Its only purpose is to see whether Kalibr can proceed past
corner extraction on this fixed-pose smoke sample.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil

import cv2
import numpy as np


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src_groups", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if args.out.exists():
        shutil.rmtree(args.out)
    shutil.copytree(args.src_groups, args.out)
    corners = np.load(args.src_groups / "corners.npz")
    sq = 30
    obj = np.array(
        [[(c + 1) * sq, (r + 1) * sq] for r in range(4) for c in range(5)],
        dtype=np.float32,
    )
    source = np.zeros((5 * sq, 6 * sq), dtype=np.uint8)
    for r in range(5):
        for c in range(6):
            source[r * sq:(r + 1) * sq, c * sq:(c + 1) * sq] = 255 if (r + c) % 2 == 0 else 0
    written = 0
    for key in sorted(corners.files):
        if not key.endswith(("__dvs_master", "__dvs_slave")):
            continue
        group, cam = key.rsplit("__", 1)
        hmat, _ = cv2.findHomography(obj, corners[key].astype(np.float32))
        image = cv2.warpPerspective(
            source, hmat, (320, 320), flags=cv2.INTER_LINEAR, borderValue=128
        )
        cv2.imwrite(str(args.out / "groups" / group / f"{cam}.png"), image)
        written += 1
    print("diagnostic DVS boards written", written)


if __name__ == "__main__":
    main()
