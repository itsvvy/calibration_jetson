# 2026-12-27 双目 DVS 标定素材与 E2VID 重建

## 目标

为四路标定准备可用的 DVS “类灰度图”，解决 OpenEB `EventsIntegrationAlgorithm` 输出主要呈轮廓/浮雕、OpenCV 棋盘格内角检出困难的问题。

标定总体方法参考 DSEC 流程：RGB 直接检测棋盘格；纯事件用 E2VID 重建；后续在 RGB 每帧曝光中点对应的 DVS 时刻取图，再联合估计相机内参、畸变和相机间外参。本阶段只验证 DVS 重建与棋盘格可检测性，不把角点检出率等同于最终标定精度。

## 数据

- 硬件：2 × Prophesee GenX320（EVT21），单目 320 × 320。
- 原始文件：`master.raw`（约 352 MB）、`slave.raw`（约 392 MB）。
- H5：`master.h5`（41,370,295 个事件）、`slave.h5`（46,671,104 个事件），数组为 `x/y uint16, p uint8 {0,1}, t int64 µs`，约 75.5 s。
- 权重：UZH-RPG 官方 `E2VID_lightweight.pth.tar`（SHA-256 `4cfeb2c8…`）。
- 以上文件及 SHA-256 清单已归档到 `dvs_e2vid/`，使用 Git LFS。

## 处理流程

1. 使用官方 `uzh-rpg/e2calib`（commit `f35317a47809688ad140a67d50a23654c98612ea`）读取 H5。
2. 本次 Colab 环境为 Python 3.13 / PyTorch 2.14。旧代码使用的 `np.int` 已移除，做最小替换 `astype(np.int) → astype(int)`。
3. 通过本地已校验的官方权重运行离线重建，参数：`320×320`、`25 Hz`、`upsample_rate=2`、`auto_hdr`、T4、FP32。
4. 当前 PyTorch 下官方 `--use_fp16` 报 Half/Float 类型不一致，正式处理改用 FP32；官方脚本写完输出后在新版 PyTorch 退出阶段出现 `SIGSEGV(-11)`，因此正式 Notebook 不只看返回码，还核对全部 PNG 可读、数量和 40 ms 时间戳连续。
5. 输出每路 1888 帧，对应 0.04–75.52 s，间隔 40 ms。

## 角点检测

使用 `cv2.findChessboardCornersSB((5,4), CALIB_CB_EXHAUSTIVE | CALIB_CB_ACCURACY | CALIB_CB_NORMALIZE_IMAGE)` 对全部帧检测完整 20 个内角：

| 流 | 原始检出 | 检出率 | 最长连续漏检 | 顺序稳定筛选后 |
|---|---:|---:|---:|---:|
| master | 1726 / 1888 | 91.4% | 21 帧 | 1713 |
| slave | 1616 / 1888 | 85.6% | 42 帧 | 1582 |
| 同一时刻两路均有效 | 1542 / 1888 | 81.7% | — | 1502 |

- 视觉上 E2VID 输出已有清晰的棋盘格黑白填充块，明显优于只有轮廓的积分图。
- SB 存在少量 180° 角点顺序翻转：master 6 个相邻边界、slave 17 个。送入标定前需要按连续性剔除或规范化顺序；否则错误对应会污染标定。
- 两路顺序稳定共同可用约 1502 帧（约 60 s），说明**数据量和可检测性足够进入后续联合标定试验**，但仍需用最终重投影误差验证参数质量。

## 归档产出

- `dvs_e2vid/data/raw/`、`dvs_e2vid/data/h5/`、`dvs_e2vid/models/`：大文件（Git LFS）
- `dvs_e2vid/notebooks/experimental/E2VID_DVS_棋盘格重建_实验记录.ipynb`：带完整诊断和输出的实际试验记录
- `dvs_e2vid/notebooks/production/E2VID_DVS_正式处理.ipynb`：首轮 5 格固定频率流程（后续已升级为 CIS 同步端到端版）
- `dvs_e2vid/previews/`：联系表与角点叠加示例
- `dvs_e2vid/README.md`：参数、数据格式、复现与限制说明

## 尚未完成

- 把 RGB 每帧曝光中点换算到 DVS 时间基准，并用该时间列表驱动 E2VID 重建。
- 四路内参、畸变和相机间外参联合优化及精度评估。
- 无硬件同步条件下，时间偏差对联合标定的敏感性分析。

> 续篇见 `2026-12-27-cis-resampled-four-way-selection.md`：已用录制同步元数据完成 CIS→DVS 时间映射、两路重采样、四路检测和 80 组角度多样性筛选。本文件保留首轮固定 25 Hz 试验背景。
