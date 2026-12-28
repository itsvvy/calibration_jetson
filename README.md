# FYP — Edge-Based Dual Stereo Sensing System (ASTRI)

融合 CIS（CMOS Image Sensor）与 DVS（Dynamic Vision Sensor）的双目边缘感知系统，用于实时障碍检测与跟踪。目标是在 NVIDIA Jetson Nano 等边缘设备上端到端运行，不依赖云端。

> **先看阶段总览**：[`docs/CURRENT_STAGE.md`](docs/CURRENT_STAGE.md)。Drive 中所有标定资料统一收在 `MyDrive/DVS_CIS_Calibration/`。

## 硬件
- NVIDIA Jetson Nano (B01, 4GB)
- CSI 单镜头相机 (IMX219)
- USB 双目相机（PayCam C4008，side-by-side 输出）
- 双目 DVS：2 × Prophesee GenX320（EVT21），单目 320 × 320
- 双目 CIS（新采集）：UVC stereo，2560 × 720 MJPEG @ 25 fps，左右目各 1280 × 720
- 早期 CIS 标定棋盘格：10×7 方格（内角点 9×6），方格边长 25 mm
- 当前 DVS 标定素材：5×4 内角棋盘格

## 目录结构
```text
calibration_jetson/
├── README.md
├── .gitignore
├── docs/
│   ├── project-overview.md
│   └── logs/                       # 工作日志（一日期一文件）
├── calibration/
│   ├── mono/                       # CSI 单目相机标定
│   └── stereo/                     # USB 双目相机标定
├── stereo_depth/                   # 双目相机深度图
├── assets/
│   └── chessboard9x6.pdf
└── dvs_e2vid/                      # DVS 原始数据、H5、E2VID 权重与重建
    ├── README.md
    ├── checksums.sha256
    ├── data/{raw,h5}/               # Git LFS
    ├── models/                      # Git LFS
    ├── notebooks/{experimental,production}/
    └── previews/
```

## 标定结果速览
- 单目（CSI IMX219，1920×1080）：RMS 1.06 px，fx≈2722。详见 `calibration/mono/`。
- USB 双目（PayCam C4008，每目 1280×960）：基线 5.34 cm，左右 RMS 0.55 / 0.50 px，双目 RMS 0.69 px。详见 `calibration/stereo/` 与 `docs/logs/`。
- DVS/CIS 四路前端：已按 CIS 时间戳重采样两路 E2VID，并完成两侧 CIS 解码与四路 5×4 内角检测。1878 个公共窗口时刻中，四路同帧且角点顺序稳定的候选为 **532 组**，按倾角/尺度/位置多样性选出的推荐集为 **80 组**。详见 [`dvs_e2vid/README.md`](dvs_e2vid/README.md)。

## DVS 标定路线（DSEC 参考）

> 参考DSEC 标定流程：\
> 使用棋盘格和 Kalibr；\
> RGB 直接检测棋盘格角点；\
> 纯事件流先用 E2VID 从事件重建出“图像”；\
> 在 RGB 每帧曝光中点对应的时刻重建 DVS 图像；\
> 把 RGB 图像和重建图像一起送入 Kalibr，估计内参、畸变和相机间外参。

本仓库已归档这套流程中的 DVS 前端资料：双目 RAW、可直接给 `e2calib` 使用的 H5、官方 E2VID lightweight 权重、带完整输出的试验 Notebook，以及面向未来同类型录制的一体化正式 Notebook。大文件由 **Git LFS** 管理，克隆后执行 `git lfs pull`。

正式重建 Notebook 会读取原始录制中的 manifest、CIS 时间和时钟锚点，先在两路 CIS 的参考时刻重建 DVS，再解码左右目、检查四路边距/顺序稳定性并按姿态多样性选组。当前仍以录制宿主时间戳作为 CIS 参考时刻（非厂家曝光中点字段）。

独立标定 Notebook 已把 80 组封装成四路同步 Rosbag，并完成首轮 Kalibr `pinhole-radtan` 联合运行。流程已跑通，但 CIS 重投影约 0.7–0.8 px，E2VID 两路约 2.8–3.4 px，且两路 DVS 畸变不一致；因此这些参数目前只能作为初步结果，需继续做视角覆盖与角点稳健性验证。

另有一个独立的 HyperE2VID 试验链路（不替换正式 E2VID）：24 帧快筛中 raw 的 SB 检出不占优；扩大到 80 候选后，精选同一批 40 个高质量视角做四路 Kalibr。HyperE2VID 把 DVS master 重投影合量从 4.25 px 降到 3.32–3.53 px，把 slave 从 4.37 px 降到 4.14–4.24 px，属于明确但有限的改善；DVS 仍远差于 CIS，高阶畸变也未稳定，不能视为生产级。详见 [`docs/logs/2026-12-28-hypere2vid-kalibr-40.md`](docs/logs/2026-12-28-hypere2vid-kalibr-40.md)。

又把 E2VID u1 自己的质量前 40 组送入同一标定：DVS 合量约 4.18/4.40 px，基本没有改善且畸变/基线更不稳。说明仅按单图棋盘工整度筛选不够，视角多样性比“把 80 组硬凑满”更关键；当前仍以 HyperE2VID 的 3.3–4.2 px 为较好结果，但未达到生产需求。见 [`docs/logs/2026-12-28-e2vid-quality40-kalibr.md`](docs/logs/2026-12-28-e2vid-quality40-kalibr.md)。

![E2VID master contact sheet](dvs_e2vid/previews/master_e2vid_contact.jpg)

![E2VID checkerboard detection](dvs_e2vid/previews/e2vid_detection_demo.jpg)

## 复现
- 早期 CIS / USB stereo：见各 `calibration/` 代码与 `docs/logs/`。
- DVS 重建：见 [`dvs_e2vid/README.md`](dvs_e2vid/README.md) 和 `dvs_e2vid/notebooks/production/E2VID_DVS_正式处理.ipynb`。
- HyperE2VID 独立试验：见 `dvs_e2vid/notebooks/experimental/HyperE2VID_DVS重建试验.ipynb`。
- HyperE2VID 四路联合标定：见 `dvs_e2vid/notebooks/experimental/HyperE2VID_四路联合标定.ipynb` 与 `docs/logs/2026-12-28-hypere2vid-kalibr-40.md`。
- E2VID 自身质量前 40 标定：见 `docs/logs/2026-12-28-e2vid-quality40-kalibr.md`。
- 四路联合标定：见 `dvs_e2vid/notebooks/calibration/Kalibr_四路联合标定.ipynb` 与 `docs/logs/2026-12-27-kalibr-joint-calibration-attempt.md`。
