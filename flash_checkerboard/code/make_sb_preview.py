#!/usr/bin/env python3
"""Render the actual event-integrated inputs and OpenCV-SB corner checks."""
from __future__ import annotations

import argparse
import csv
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


def overlay(gray: np.ndarray, corners: np.ndarray, scale: int, labels: bool) -> np.ndarray:
    color = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    image = cv2.resize(color, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
    pts = np.rint(corners * scale).astype(np.int32).reshape(-1, 1, 2)
    # Draw the 5x4 lattice, not one continuous zig-zag path across rows.
    for row in range(4):
        cv2.polylines(image, [pts[row * 5:(row + 1) * 5]], False, (255, 160, 0), 2, cv2.LINE_AA)
    for col in range(5):
        cv2.polylines(image, [pts[[row * 5 + col for row in range(4)]]], False, (255, 160, 0), 2, cv2.LINE_AA)
    for i, (x, y) in enumerate(pts.reshape(-1, 2)):
        cv2.circle(image, (int(x), int(y)), 5, (0, 255, 0), 1, cv2.LINE_AA)
        cv2.circle(image, (int(x), int(y)), 1, (0, 0, 255), -1, cv2.LINE_AA)
        if labels:
            cv2.putText(
                image, str(i), (int(x) + 5, int(y) - 5),
                cv2.FONT_HERSHEY_SIMPLEX, 0.38, (0, 255, 255), 1, cv2.LINE_AA,
            )
    return image


def titled(image: np.ndarray, title: str) -> np.ndarray:
    bar = 42
    out = np.full((image.shape[0] + bar, image.shape[1], 3), 24, dtype=np.uint8)
    out[bar:] = image
    cv2.putText(
        out, title, (12, 29), cv2.FONT_HERSHEY_SIMPLEX, 0.72,
        (245, 245, 245), 2, cv2.LINE_AA,
    )
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("groups_root", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--featured-index", type=int, default=5)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader((args.groups_root / "group_manifest.csv").open(newline="", encoding="utf-8")))
    results = {"pattern_inner_corners": list(PATTERN), "streams": {}}
    detections: dict[str, list[tuple[bool, np.ndarray | None]]] = {"master": [], "slave": []}

    for row in rows:
        for stream in ("master", "slave"):
            path = args.groups_root / "groups" / row["group"] / f"dvs_{stream}.png"
            gray = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
            if gray is None:
                raise RuntimeError(path)
            found, corners = cv2.findChessboardCornersSB(gray, PATTERN, FLAGS)
            pts = None if not found or corners is None else corners.reshape(-1, 2).astype(np.float32)
            detections[stream].append((bool(found), pts))

    for stream in ("master", "slave"):
        found_count = sum(found for found, _ in detections[stream])
        results["streams"][stream] = {
            "detected": found_count,
            "total": len(rows),
            "all_return_20_corners": all(pts is not None and pts.shape == (20, 2) for _, pts in detections[stream]),
        }

        # Full 25-frame check sheet for each DVS stream.
        tile, bar = 224, 26
        sheet = np.full((5 * (tile + bar), 5 * tile, 3), 18, dtype=np.uint8)
        for i, ((found, pts), row) in enumerate(zip(detections[stream], rows)):
            rr, cc = divmod(i, 5)
            path = args.groups_root / "groups" / row["group"] / f"dvs_{stream}.png"
            gray = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
            im = cv2.cvtColor(cv2.resize(gray, (tile, tile), interpolation=cv2.INTER_AREA), cv2.COLOR_GRAY2BGR)
            if pts is not None:
                p = np.rint(pts * tile / 320).astype(np.int32).reshape(-1, 1, 2)
                for rr2 in range(4):
                    cv2.polylines(im, [p[rr2 * 5:(rr2 + 1) * 5]], False, (255, 160, 0), 1, cv2.LINE_AA)
                for col in range(5):
                    cv2.polylines(im, [p[[row2 * 5 + col for row2 in range(4)]]], False, (255, 160, 0), 1, cv2.LINE_AA)
                for x, y in p.reshape(-1, 2):
                    cv2.circle(im, (int(x), int(y)), 2, (0, 255, 0), 1, cv2.LINE_AA)
            y = rr * (tile + bar)
            x = cc * tile
            sheet[y:y + bar, x:x + tile] = 24
            sheet[y + bar:y + bar + tile, x:x + tile] = im
            label = f"{row['group'].split('_')[-1]} {stream}  SB={'OK' if found else 'FAIL'}"
            cv2.putText(
                sheet, label, (x + 5, y + 19), cv2.FONT_HERSHEY_SIMPLEX,
                0.48, (0, 255, 0) if found else (0, 0, 255), 1, cv2.LINE_AA,
            )
        cv2.imwrite(str(args.out / f"sb_all25_{stream}.jpg"), sheet, [cv2.IMWRITE_JPEG_QUALITY, 95])

    row = rows[args.featured_index]
    raw = {}
    overlays = {}
    for stream in ("master", "slave"):
        path = args.groups_root / "groups" / row["group"] / f"dvs_{stream}.png"
        gray = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        found, corners = detections[stream][args.featured_index]
        pts = corners.astype(np.float32).reshape(-1, 2)
        raw[stream] = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
        highres = overlay(gray, pts, 3, labels=True)
        overlays[stream] = overlay(gray, pts, 2, labels=True)
        cv2.imwrite(str(args.out / f"{row['group']}_{stream}_sb_overlay.png"), highres)
        # Dump first and last corners for a concrete coordinate-level check.
        results["streams"][stream]["featured_group"] = row["group"]
        results["streams"][stream]["featured_ok"] = bool(found)
        results["streams"][stream]["corner_0_px"] = [float(x) for x in pts[0]]
        results["streams"][stream]["corner_19_px"] = [float(x) for x in pts[-1]]

    # Native-shaped raw pair, 2x nearest for visible square/corner geometry.
    raw_pair = np.hstack([
        titled(cv2.resize(raw["master"], None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST),
               "DVS master | absolute event-count integration"),
        titled(cv2.resize(raw["slave"], None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST),
               "DVS slave | absolute event-count integration"),
    ])
    cv2.imwrite(str(args.out / "featured_integrated_pair.jpg"), raw_pair, [cv2.IMWRITE_JPEG_QUALITY, 96])

    # Annotated checks: 2x panels are large enough to inspect while fitting in a reply.
    ov_pair = np.hstack([
        titled(
            overlays["master"],
            "master | OpenCV-SB: FOUND | 20/20 corners",
        ),
        titled(
            overlays["slave"],
            "slave | OpenCV-SB: FOUND | 20/20 corners",
        ),
    ])
    cv2.imwrite(str(args.out / "featured_sb_overlay_pair.jpg"), ov_pair, [cv2.IMWRITE_JPEG_QUALITY, 96])
    (args.out / "sb_preview_summary.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
