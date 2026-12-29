# 项目概览

## 题目
Edge-Based Dual Stereo Sensing System: Fusion of CIS and DVS Cameras for Real-Time Obstacle Detection and Tracking (ASTRI)

## 背景
传统视觉系统在运动模糊、数据吞吐和动态范围方面存在局限；事件相机 DVS 擅长高速运动与稀疏数据，CIS 提供纹理与色彩。本项目在边缘设备上融合双目 CIS 与双目 DVS，做实时障碍检测 / 手势识别 / 深度感知跟踪等，不依赖云端。

## 预期产出
- 边缘感知系统（双目 CIS + 双目 DVS 集成）
- 传感器融合算法（CIS 纹理/深度 + DVS 运动事件）
- 实时应用 Demo
- 性能评估（延迟、功耗、检测精度对比）
- （可选）可视化 / 告警 UI

## 标定数据与重建

- 早期 CIS：CSI IMX219 单目与 USB 双目（PayCam C4008）的内参、畸变、双目基线已完成，见 `calibration/`、`stereo_depth/` 和 `docs/logs/`。
- 当前四路系统：双目 DVS 为 2 × Prophesee GenX320（320 × 320）；双目 CIS 为 UVC stereo（2560 × 720 MJPEG @ 25 fps，左右各 1280 × 720）。
- DVS 前端：原始 RAW、H5、官方 E2VID lightweight 权重、实验 Notebook、正式端到端 Notebook 和校验文件统一归档在 [`dvs_e2vid/`](../dvs_e2vid/README.md)，大文件由 Git LFS 管理。
- 重建方案参考 DSEC/e2calib：纯事件先用 E2VID 转成类灰度图；正式流程再从原始录制的 `manifest.json / cis/frames.csv / sync/clock_anchors.csv` 建立 CIS→DVS 时间映射，在两路 CIS 参考时刻分别重建，并解码左右目。
- 四路筛选：示例录制 1878 个公共同步时刻中，四路同帧且角点顺序稳定 532 组；按面外倾角、面内滚转、表观尺度、画面位置做最远点采样，选出 80 组四路成组图及角点。
- 独立闪烁棋盘格路线（顶层 [`flash_checkerboard/`](../flash_checkerboard/README.md)，不归入 `dvs_e2vid/`）：固定姿态小样验证“绝对事件数积分 → OpenCV-SB”两路均 25/25，而 E2VID/HyperE2VID 均 0/25；随后完成 2026-12-29 五姿态四路联合标定，总体重投影 0.349 px，DVS 基线 138.0 mm、CIS 基线约 136.8 mm。换显示屏幕后必须重新测量方块边长，视频像素不携带绝对物理尺度。

## 当前阶段
- 已完成：早期 CSI 单目标定、USB 双目标定（内参 / 畸变 / 基线）、USB 立体校正与离线视差深度验证。
- 已完成：DVS 原始数据与 H5 归档、E2VID 兼容性适配、固定 25 Hz 基线、按 CIS 时间戳重采样、四路逐帧检测、顺序/边距过滤和角度多样性选组。
- 已完成首轮尝试：独立 Kalibr Notebook 将 80 组封装成四路同步 Rosbag（四个 topic 各 80 帧），并完成 `pinhole-radtan` 四路联合优化。CIS 重投影约 0.7–0.8 px；E2VID 两路约 2.8–3.4 px，且两路 DVS 的畸变参数不一致，所以当前结果仅属于流程验证。
- 进行中：扩充/优化 DVS 的视角与大倾角覆盖，比较 Kalibr 检测角点与 OpenCV SB 角点，做异常组剔除、固定 CIS 内参和重复性分析，评估最终内外参可信度。
- 已完成：主动闪烁路线的 2026-12-29 五姿态标定。从 6 段中移除 1 段近距不合格素材；
  5 段各取 3 个闪烁后按姿态平均，完成 5×4 内角 / 41 mm 的四路联合优化，得到四相机
  YAML、双目 stereo YAML、JSON/NPZ 和 4×2 OpenCV-SB/矫正总览图。按本项目低配模组
  验收线判为通过，可用于当前任务；Colab Notebook 与本地源码均已归档。
- 约束：两路 DVS 之间是硬件主从同步，DVS/CIS/IMU 整体为混合软硬件时间对齐；`frames.csv` 是宿主记录时间，并非厂家曝光中点字段。当前按同步理想、固定曝光/读出延迟可忽略处理，该假设对最终外参的影响仍需评估。
