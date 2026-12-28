#!/usr/bin/env python3
"""Package event-integrated/CIS smoke groups as a four-topic ROS1 bag."""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import cv2
import numpy as np
from rosbags.rosbag1 import Writer
from rosbags.typesys import Stores, get_typestore


TOPICS = {
    "cis_left": "/cis_left/image_raw",
    "cis_right": "/cis_right/image_raw",
    "dvs_master": "/dvs_master/image_raw",
    "dvs_slave": "/dvs_slave/image_raw",
}
CAM_ORDER = ["cis_left", "cis_right", "dvs_master", "dvs_slave"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("groups_root", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--square-size-m", type=float, default=0.03,
        help="Measured physical square side on the actual display (m); remeasure for every screen.",
    )
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    rows = sorted(
        csv.DictReader((args.groups_root / "group_manifest.csv").open(newline="", encoding="utf-8")),
        key=lambda r: int(r["host_monotonic_ns"]),
    )
    target = args.out / "target.yaml"
    target.write_text(
        "target_type: checkerboard\n"
        "targetCols: 5\n"
        "targetRows: 4\n"
        f"rowSpacingMeters: {args.square_size_m}\n"
        f"colSpacingMeters: {args.square_size_m}\n",
        encoding="utf-8",
    )
    bag_path = args.out / "dvs_cis_flash_smoke.bag"
    if bag_path.exists():
        bag_path.unlink()
    typestore = get_typestore(Stores.ROS1_NOETIC)
    Image, Header, Time = (
        typestore.types[n]
        for n in ("sensor_msgs/msg/Image", "std_msgs/msg/Header", "builtin_interfaces/msg/Time")
    )
    written = {cam: 0 for cam in CAM_ORDER}
    t0 = int(rows[0]["host_monotonic_ns"])
    bag_rows = []
    with Writer(str(bag_path)) as writer:
        conns = {
            cam: writer.add_connection(TOPICS[cam], "sensor_msgs/msg/Image", typestore=typestore)
            for cam in CAM_ORDER
        }
        for row in rows:
            group = args.groups_root / "groups" / row["group"]
            t_ns = int(row["host_monotonic_ns"]) - t0
            stamp = Time(sec=t_ns // 1_000_000_000, nanosec=t_ns % 1_000_000_000)
            for cam in CAM_ORDER:
                filename = {
                    "cis_left": "rgb_left.png",
                    "cis_right": "rgb_right.png",
                    "dvs_master": "dvs_master.png",
                    "dvs_slave": "dvs_slave.png",
                }[cam]
                image = cv2.imread(str(group / filename), cv2.IMREAD_GRAYSCALE)
                if image is None:
                    raise RuntimeError(f"missing image {group / filename}")
                h, w = image.shape
                msg = Image(
                    header=Header(seq=written[cam], stamp=stamp, frame_id=cam),
                    height=h,
                    width=w,
                    encoding="mono8",
                    is_bigendian=0,
                    step=w,
                    data=np.ascontiguousarray(image).reshape(-1),
                )
                writer.write(conns[cam], t_ns, typestore.serialize_ros1(msg, "sensor_msgs/msg/Image"))
                written[cam] += 1
            bag_rows.append(
                {
                    "group": row["group"],
                    "cis_frame_index": row["cis_frame_index"],
                    "host_monotonic_ns": row["host_monotonic_ns"],
                    "bag_time_ns": t_ns,
                }
            )
    with (args.out / "bag_manifest.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(bag_rows[0]))
        writer.writeheader()
        writer.writerows(bag_rows)
    print("bag", bag_path, "size_MB", round(bag_path.stat().st_size / 1e6, 2), "messages", written)


if __name__ == "__main__":
    main()
