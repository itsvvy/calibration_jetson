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
- 被动移动棋盘素材：5×4 内角、40 mm 方块
- 主动闪烁显示素材：5×4 内角；2026-12-28 单姿态小样在当时屏幕实测为 30 mm，
  2026-12-29 五姿态正式素材实测为 41 mm。**换屏幕/缩放后必须重新测量物理边长**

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
├── dvs_e2vid/                      # 被动移动棋盘：原始数据、H5、E2VID 重建、Kalibr
│   ├── README.md
│   ├── checksums.sha256
│   ├── data/{raw,h5}/               # Git LFS
│   ├── models/                      # Git LFS
│   ├── notebooks/{experimental,production}/
│   ├── previews/
│   └── experiments/HyperE2VID_calibration/
└── flash_checkerboard/             # 独立路线：主动闪烁 + 事件积分 + OpenCV
    ├── README.md
    ├── notebooks/                  # 事件积分 / OpenCV-SB 连通测试
    ├── code/                       # 事件积分、SB、OpenCV、诊断脚本
    ├── source/                     # 原始包、闪烁播放视频、尺寸重测说明
    ├── results/                    # SB 可视化、角点、OpenCV 退化检查
    ├── discussion/                 # 多姿态联合标定方案讨论截图
    └── multipose_2026-12-29/       # 五姿态正式四路联合标定
        ├── source/                 # 仅 5 个有效姿态；新 zip（Git LFS）+ SHA256
        ├── code/                   # 本地可复现源码 + Colab 一键入口
        ├── notebooks/              # 五姿态联合标定 Colab Notebook
        └── results/                # YAML/JSON/NPZ + 四路 SB/矫正总览图
```

## 标定结果速览
- 单目（CSI IMX219，1920×1080）：RMS 1.06 px，fx≈2722。详见 `calibration/mono/`。
- USB 双目（PayCam C4008，每目 1280×960）：基线 5.34 cm，左右 RMS 0.55 / 0.50 px，双目 RMS 0.69 px。详见 `calibration/stereo/` 与 `docs/logs/`。
- DVS/CIS 四路前端：已按 CIS 时间戳重采样两路 E2VID，并完成两侧 CIS 解码与四路 5×4 内角检测。1878 个公共窗口时刻中，四路同帧且角点顺序稳定的候选为 **532 组**，按倾角/尺度/位置多样性选出的推荐集为 **80 组**。详见 [`dvs_e2vid/README.md`](dvs_e2vid/README.md)。
- **主动闪烁棋盘格五姿态四路联合标定（2026-12-29，当前任务验收通过）**：
  6 段录制保留 5 个有效姿态，第 6 段近距不合格素材已从最终 zip 删除。总体重投影
  **0.349 px**；DVS master/slave 平均 0.390/0.372 px，CIS left/right 平均
  0.285/0.260 px。DVS 双目基线 **138.0 mm**，CIS 双目基线约 **136.8 mm**，
  DVS 模组相对 CIS 左目偏移约 **22.1 mm**。详见
  [`flash_checkerboard/multipose_2026-12-29/README.md`](flash_checkerboard/multipose_2026-12-29/README.md)。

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

### 独立路线：闪烁棋盘格（事件积分 / OpenCV）

这条路线与 `dvs_e2vid/` 的“被动移动棋盘 + E2VID + Kalibr”完全分开，统一放在顶层
[`flash_checkerboard/`](flash_checkerboard/README.md)。

另录了一段 4.9 s 的固定姿态闪烁棋盘格小样，用于验证“绕过 E2VID”的路线。原始事件每 40 ms 区间按像素累计绝对事件数后，OpenCV `findChessboardCornersSB` 对两路 DVS 均为 **25/25** 检出 20 个内角；同一批时刻上 E2VID/HyperE2VID 连续重建均为 0/25。官方 Kalibr 内置经典检测器未能识别该事件积分图；强制用 SB 角点重绘棋盘可以让 Kalibr 数值跑完，但同姿态退化且属于循环验证。OpenCV 单/双 DVS 也因只有一个姿态而得到不合理的内参、畸变和基线。

该小样证明了闪烁模式下“**事件积分 + SB 角点**”前端可行，但**不是完整标定**；当时计划下一轮采集多个不同姿态，每段重复闪烁 3–5 次只算重复观测，不能充当独立姿态。归档包含原始录制包、闪烁棋盘格播放视频 `output_video_60.avi`、讨论截图、代码、Notebook 和全部 SB 可视化。
记录见 [`docs/logs/2026-12-28-flash-checkerboard-event-integration-smoke.md`](docs/logs/2026-12-28-flash-checkerboard-event-integration-smoke.md)。

#### 五姿态正式联合标定（2026-12-29）

本轮在本地 CPU 完成，棋盘格为 5×4 内角、41 mm；每段 3 个高质量闪烁只作重复观测，
求平均后得到 5 个独立几何姿态。OpenCV-SB 同时处理 CIS 绿色通道与 DVS 事件积分图，
随后用 SciPy/OpenCV 对四路内参、畸变和相机间外参做联合重投影优化。

- 最终 zip：`flash_checkerboard/multipose_2026-12-29/source/cis_dvs_5pose_usable_2026-12-29.zip`
  （Git LFS，SHA-256 `5e0b718d...0a1bd268`），仅含 5 个合格录制目录。
- 最终结果：`results/four_camera_joint.yaml`、`dvs_stereo.yaml`、`cis_stereo.yaml`，
  以及完整 JSON/NPZ。
- 四路参考图：`results/four_way_sb_and_rectification_overview.jpg`，4 列 × 2 排，
  包含 CIS/DVS 四路原始与矫正后的 OpenCV-SB、辅助线。
- 记录见 [`docs/logs/2026-12-29-flash-checkerboard-five-pose-joint-calibration.md`](docs/logs/2026-12-29-flash-checkerboard-five-pose-joint-calibration.md)。

按当前低配模组与任务需求（无 3 px 级错误、无几十厘米级基线错误、无翻转/明显鼓包），
该结果判定为**通过、可用于当前任务**；仅 5 姿态、传感器四角覆盖不足作为后续提升
精度时的余量提示，不构成本次验收不合格。

> **屏幕尺寸警告：** `output_video_60.avi` 只是显示图案，没有绝对物理尺寸。30 mm 只适用于这次实测的屏幕与窗口缩放；换显示器、投影、全屏比例或播放器后，必须重新实测方块边长，非等比拉伸时还要分别量行列间距。详见 [`flash_checkerboard/source/README_闪烁视频与尺寸.md`](flash_checkerboard/source/README_闪烁视频与尺寸.md)。

![E2VID master contact sheet](dvs_e2vid/previews/master_e2vid_contact.jpg)

![E2VID checkerboard detection](dvs_e2vid/previews/e2vid_detection_demo.jpg)

## 复现
- 早期 CIS / USB stereo：见各 `calibration/` 代码与 `docs/logs/`。
- DVS 重建：见 [`dvs_e2vid/README.md`](dvs_e2vid/README.md) 和 `dvs_e2vid/notebooks/production/E2VID_DVS_正式处理.ipynb`。
- HyperE2VID 独立试验：见 `dvs_e2vid/notebooks/experimental/HyperE2VID_DVS重建试验.ipynb`。
- HyperE2VID 四路联合标定：见 `dvs_e2vid/notebooks/experimental/HyperE2VID_四路联合标定.ipynb` 与 `docs/logs/2026-12-28-hypere2vid-kalibr-40.md`。
- E2VID 自身质量前 40 标定：见 `docs/logs/2026-12-28-e2vid-quality40-kalibr.md`。
- 四路联合标定：见 `dvs_e2vid/notebooks/calibration/Kalibr_四路联合标定.ipynb` 与 `docs/logs/2026-12-27-kalibr-joint-calibration-attempt.md`。
- 闪烁棋盘格事件积分/OpenCV：见 [`flash_checkerboard/notebooks/Flash棋盘格_事件积分OpenCV连通测试.ipynb`](flash_checkerboard/notebooks/Flash棋盘格_事件积分OpenCV连通测试.ipynb) 与 [`flash_checkerboard/README.md`](flash_checkerboard/README.md)。
- 闪烁棋盘格五姿态四路联合标定（本地源码 + Colab）：
  见 [`flash_checkerboard/multipose_2026-12-29/README.md`](flash_checkerboard/multipose_2026-12-29/README.md)
  和 [`Flash棋盘格_五姿态联合标定_Colab.ipynb`](flash_checkerboard/multipose_2026-12-29/notebooks/Flash棋盘格_五姿态联合标定_Colab.ipynb)。
