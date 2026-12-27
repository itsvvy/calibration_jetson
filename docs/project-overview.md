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
- DVS 前端：原始 RAW、H5、官方 E2VID lightweight 权重、实验 Notebook、正式重建 Notebook 和校验文件统一归档在 [`dvs_e2vid/`](../dvs_e2vid/README.md)，大文件由 Git LFS 管理。
- 重建方案参考 DSEC/e2calib：纯事件先用 E2VID 转成类灰度图，使棋盘格黑白块具有足够对比度供角点检测。试验中 5×4 内角的全量检出率为 master 91.4%、slave 85.6%，剔除少量角点顺序翻转后两路同帧仍有约 1500 帧。

## 当前阶段
- 已完成：早期 CSI 单目标定、USB 双目标定（内参 / 畸变 / 基线）、USB 立体校正与离线视差深度验证。
- 已完成：DVS 原始数据与 H5 归档、E2VID 兼容性适配、双目 25 Hz 重建、E2VID 棋盘格角点可检测性试验。
- 进行中：面向四路（2 × DVS + 2 × CIS）的棋盘格联合标定；需在共同时间基准下对齐 RGB 曝光中点与 DVS 重建时刻，再评估内参、畸变和相机间外参的重投影误差。
- 约束：当前没有可用硬件同步，试验阶段对同步作理想假设；该假设对最终外参的影响仍需单独验证。
