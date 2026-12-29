# 闪烁棋盘格小样：事件积分 + OpenCV-SB / OpenCV 标定连通测试

本目录归档 2026-12-28 测试用闪烁棋盘格小样、播放视频、讨论截图、可复现代码、Notebook 和结果。
这是一个**单固定姿态的连通性小样**，不是可用的内参/畸变/双目外参标定结果。

> **2026-12-29 更新：五姿态正式联合标定已完成并通过当前任务验收。**
> 该轮换了 5×4 内角 / **41 mm** 录制，最终从 6 段中保留 5 个有效姿态，完成事件积分、
> 四路 OpenCV-SB 和 CIS+DVS 四路联合优化：总体重投影 **0.349 px**，DVS 基线
> **138.0 mm**，CIS 基线约 **136.8 mm**。第 6 段近距不合格录制已从新素材包剔除。
> 完整素材、源码、Colab Notebook、YAML 结果和四路参考图见
> [`multipose_2026-12-29/`](multipose_2026-12-29/README.md)。
> 本页下半部分仍保留 2026-12-28 的单姿态小样，作为路线可行性记录。

> [!IMPORTANT]
> **不同屏幕必须重新测量实际方块边长。**
>
> - 本次录制时，小样所用显示画面按 **5×4 内角、方块边长 30 mm** 记录；这个数值只对当时那块屏幕、窗口大小、缩放和视角成立。
> - `source/output_video_60.avi` 是显示用的棋盘格视频，不携带绝对物理尺寸。换显示器、投影仪、窗口缩放、全屏比例或播放器时，屏幕像素间距与缩放会改变实际边长。
> - 新屏幕标定前要用尺或游标卡尺测量实际相邻角点中心距/方块边长，单位换算为米后更新 `target.yaml` 或 OpenCV 物点阵。
> - 保持视频原始宽高比；若屏幕非等比拉伸，行、列间距可能不同，应分别测量，不能仍假设 `rowSpacing = colSpacing = 0.03 m`。

## 关键结论

- 该录制是 4.9 s、136 帧 CIS；共同窗口含 123 个目标时刻。CIS 品红高亮在普通灰度下会把右目压成白屏：
  `BGR2GRAY` 只能检出左 28、右 3；改用绿色通道后左右都能检出 28，其中共同窗口 25 帧。
- 对每个 40 ms 目标区间累计**绝对事件数**，再做 `log1p` 和 1%–99% 分位归一化：
  `findChessboardCornersSB` 对 DVS master、slave 均检出 **25/25**，每次返回 20 个内角。
- 同批点亮时刻上，E2VID 与 HyperE2VID 连续重建均 **0/25**；直接事件积分明显更适合本次主动闪烁采集。
- 官方 Kalibr 的正常流程在 `dvs_master` 内置经典角点检测器处退出（0 帧）。
  用 SB 角点重绘干净棋盘可以让 Kalibr 数值跑完，但这是循环验证且同姿态优化退化，不能算标定。
- 直接用真实事件积分图的 SB 角点调用 OpenCV 单目/双目标定也会“数值返回”，但焦距、畸变与
  1.285 m 基线明显失真。重复 25 次仍只是 **1 个固定几何姿态**。
- 下一步若继续：每个不同相对姿态拍一段闪烁素材，每段取 3–5 个重复观测；
  约 10–20 个几何上不同的姿态只能做初步验证，20–30+ 个覆盖中心/四边及大倾角更稳妥。
  重复闪烁次数不能当作独立姿态数。

完整实验记录见
[`docs/logs/2026-12-28-flash-checkerboard-event-integration-smoke.md`](../docs/logs/2026-12-28-flash-checkerboard-event-integration-smoke.md)，
可运行 Notebook 见
[`Flash棋盘格_事件积分OpenCV连通测试.ipynb`](notebooks/Flash棋盘格_事件积分OpenCV连通测试.ipynb)。

五姿态正式标定的记录见
[`docs/logs/2026-12-29-flash-checkerboard-five-pose-joint-calibration.md`](../docs/logs/2026-12-29-flash-checkerboard-five-pose-joint-calibration.md)。

## 结果预览

实际事件积分图（不是按角点重绘）：

![DVS master/slave 绝对事件数积分图](results/sb_preview/featured_integrated_pair.jpg)

OpenCV-SB 角点结果；绿圈为角点，黄字为 `0–19` 序号，蓝线为 5×4 内角网格：

![OpenCV-SB 角点叠加](results/sb_preview/featured_sb_overlay_pair.jpg)

25 个点亮时刻全量检查：

- [master 25 帧](results/sb_preview/sb_all25_master.jpg)
- [slave 25 帧](results/sb_preview/sb_all25_slave.jpg)

E2VID/HyperE2VID 对照：

- [E2VID](results/reconstruction_comparison/master_e2vid_onphase.jpg)
- [HyperE2VID raw](results/reconstruction_comparison/master_hyper_raw_onphase.jpg)
- [HyperE2VID CLAHE](results/reconstruction_comparison/master_hyper_clahe_onphase.jpg)

## 目录

```text
flash_checkerboard/
├── README.md
├── source/
│   ├── README_闪烁视频与尺寸.md
│   ├── output_video_60.avi              # 闪烁棋盘格播放视频
│   ├── 2026-12-28_19-05-13.zip          # 原始录制包
│   └── SHA256SUMS
├── discussion/
│   └── 2026-12-28_flash_event_integration_opencv_idea.png
├── code/
│   ├── analyze_cis.py                   # CIS 解码、普通灰度 vs 绿色通道 SB
│   ├── prepare_timestamps.py            # clock anchors 映射与预热时刻
│   ├── integrate_events.py              # 绝对/有符号事件积分
│   ├── build_event_groups.py            # 四路筛选、mono8 成组图、角点
│   ├── make_sb_preview.py               # 积分图与 SB 叠加可视化
│   ├── try_opencv_flash.py              # 单目/双 DVS OpenCV 退化检查
│   ├── build_bag.py                     # 可选：ROS1 bag
│   └── render_diagnostic_boards.py      # 仅诊断：按 SB 角点重绘棋盘
└── results/
    ├── cis_detection_summary.json
    ├── timestamp_mapping_summary.json
    ├── integration_summary.json
    ├── group_manifest.csv / group_summary.json / corners.npz
    ├── flash_event_integrated_25_groups.zip
    ├── opencv_fixed_pose_attempt.json
    ├── reference_group/
    ├── sb_preview/
    ├── reconstruction_comparison/
    └── source_pattern_checkerboard_frame.jpg
```

## 代码入口

Notebook 会克隆本仓库并从 `source/2026-12-28_19-05-13.zip` 重跑主流程。脚本也可以独立调用：

```bash
SESSION=/path/to/extracted/2026-12-28_19-05-13
OUT=/path/to/flash_smoke_work

python code/analyze_cis.py "$SESSION" --out "$OUT/cis_green"
python code/prepare_timestamps.py "$SESSION" --out "$OUT/timestamps"
python code/integrate_events.py "$SESSION" "$OUT/timestamps" --out "$OUT/event_accum"
python code/build_event_groups.py "$SESSION" "$OUT/event_accum" "$OUT/cis_green" \
  "$OUT/timestamps" --out "$OUT/groups"
python code/make_sb_preview.py "$OUT/groups" --out "$OUT/sb_preview" --featured-index 5
python code/try_opencv_flash.py "$OUT/groups/corners.npz" --out "$OUT/opencv"
```

依赖：Python 3、NumPy、OpenCV、h5py；`build_bag.py` 另外需要 `rosbags`。默认棋盘参数为
5×4 内角、0.03 m；新屏幕必须先按 `source/README_闪烁视频与尺寸.md` 重测并修改该常量。

## 讨论截图

[`discussion/2026-12-28_flash_event_integration_opencv_idea.png`](discussion/2026-12-28_flash_event_integration_opencv_idea.png)
保存了上一轮讨论中的采集/标定设想：

- 闪烁模式下 DVS 可直接做事件积分，不必依赖 E2VID；
- 先做 DVS 内参与 DVS–DVS 外参，之后再与 CIS 做四路 OpenCV 联合标定是可行路线；
- 每段素材的多次闪烁只提供重复观测，有效姿态数按不同素材/相对角度计；
- 该想法当时仍是待多姿态数据验证的方案，本仓库的小样只验证了单姿态角点前端。
