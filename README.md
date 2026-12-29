# FYP — Edge-Based Dual Stereo Sensing System (ASTRI)

融合 CIS（CMOS Image Sensor）与 DVS（Dynamic Vision Sensor）的双目边缘感知系统，用于实时障碍检测与跟踪。目标是在 NVIDIA Jetson Nano 等边缘设备上端到端运行，不依赖云端。

> **先看阶段总览**：[`docs/CURRENT_STAGE.md`](docs/CURRENT_STAGE.md)。Drive 中所有标定资料统一收在 `MyDrive/DVS_CIS_Calibration/`。

## 当前正式标定成果：闪烁棋盘格四路联合标定

**2026-12-29 已完成并通过当前任务验收。** 路线为：CIS/DVS 同步录制 → 40 ms
绝对事件积分 → OpenCV-SB 角点 → 四路内参、畸变与外参联合优化；不使用 E2VID 或
Kalibr。6 段素材保留 5 个有效固定姿态，第 6 段近距不合格录制已从正式 zip 删除。
每段选 3 个高质量闪烁并求平均，有效几何姿态数仍按 5 计。

### 核心指标

| 项目 | 正式结果 |
|---|---:|
| 棋盘格 / 物理尺寸 | 5×4 内角 / 41 mm（仅对应本次显示与缩放） |
| 四路联合总体 RMS | **0.349 px** |
| DVS master 平均 / 最差 | 0.390 / 0.637 px |
| DVS slave 平均 / 最差 | 0.372 / 0.660 px |
| CIS left 平均 / 最差 | 0.285 / 0.394 px |
| CIS right 平均 / 最差 | 0.260 / 0.322 px |
| 留一姿态验证 | 0.425–1.702 px |
| DVS 双目基线 | **138.0 mm**（独立对照 138.4 mm） |
| CIS 双目基线 | 约 **136.8 mm**（独立对照 136.8 mm） |
| DVS 模组相对 CIS 左目偏移 | 约 **22.1 mm** |

### 最终参数摘要

DVS 为 pinhole + 单径向 `k1`；CIS 为 pinhole-radtan `k1,k2,p1,p2`、`k3=0`。

| 相机 | fx | fy | cx | cy | 畸变 |
|---|---:|---:|---:|---:|---|
| dvs_master | 345.64 | 342.18 | 157.62 | 144.48 | k1=-0.05229 |
| dvs_slave | 343.79 | 341.16 | 164.23 | 139.10 | k1=-0.01669 |
| cis_left | 858.20 | 859.54 | 627.69 | 344.72 | k1=0.10015, k2=-0.19884, p1=-0.00192, p2=0.00360 |
| cis_right | 855.90 | 857.11 | 613.46 | 396.44 | k1=0.07347, k2=-0.04357, p1=0.00868, p2=-0.00361 |

完整外参旋转矩阵、两组 `stereoRectify` 参数和留一验证见
[`four_camera_joint.yaml`](flash_checkerboard/multipose_2026-12-29/results/four_camera_joint.yaml)、
[`dvs_stereo.yaml`](flash_checkerboard/multipose_2026-12-29/results/dvs_stereo.yaml)、
[`cis_stereo.yaml`](flash_checkerboard/multipose_2026-12-29/results/cis_stereo.yaml)。

### 四路标定效果

![正式五姿态四路 OpenCV-SB 与矫正前后对比](flash_checkerboard/multipose_2026-12-29/results/four_way_sb_and_rectification_overview.jpg)

上图为与上述参数对应的四路总览，四列依次是 **CIS left、CIS right、DVS master、
DVS slave**。上排为原始同步图的 OpenCV-SB 网格与辅助线；下排为联合参数矫正后的
OpenCV-SB 网格与同一组辅助线。四路原始与矫正后均检出 20/20 个内角，未见翻转、
局部鼓包或明显过矫正。

正式归档入口：[`flash_checkerboard/multipose_2026-12-29/`](flash_checkerboard/multipose_2026-12-29/README.md)；
本地源码与 Colab Notebook 均在同目录，新素材包为 Git LFS
`cis_dvs_5pose_usable_2026-12-29.zip`（SHA-256 `5e0b718d...0a1bd268`）。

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

被动 E2VID 路线历史预览：

![E2VID master contact sheet](dvs_e2vid/previews/master_e2vid_contact.jpg)

![E2VID checkerboard detection](dvs_e2vid/previews/e2vid_detection_demo.jpg)

### 独立路线：闪烁棋盘格（事件积分 / OpenCV）

这条路线与 `dvs_e2vid/` 的“被动移动棋盘 + E2VID + Kalibr”完全分开，统一放在顶层
[`flash_checkerboard/`](flash_checkerboard/README.md)。

**正式结果已完成。** 2026-12-29 五姿态素材使用 5×4 内角 / 41 mm，最终总体重投影
0.349 px、DVS 基线 138.0 mm、CIS 基线约 136.8 mm；详细参数表、四路总览图和验收
说明已放在本页顶部“当前正式标定成果”。正式源码、Colab Notebook、YAML/JSON/NPZ、
四路效果图及剔除第 6 段后的新素材 zip 统一位于
[`flash_checkerboard/multipose_2026-12-29/`](flash_checkerboard/multipose_2026-12-29/README.md)。

#### 历史验证：2026-12-28 单姿态小样

正式采集前曾归档一段 4.9 s 的单固定姿态小样（当时实测 30 mm），用于验证“绕过
E2VID”的路线。原始事件每 40 ms 累计绝对事件数后，OpenCV-SB 对两路 DVS 均为
**25/25**，而 E2VID/HyperE2VID 均 0/25；Kalibr 经典检测器和单姿态 OpenCV 标定
均不能给出可信参数。该小样只证明前端可行，不是正式标定。
记录见 [`docs/logs/2026-12-28-flash-checkerboard-event-integration-smoke.md`](docs/logs/2026-12-28-flash-checkerboard-event-integration-smoke.md)。

> **屏幕尺寸警告：** `output_video_60.avi` 只是显示图案，没有绝对物理尺寸。30 mm 只适用于这次实测的屏幕与窗口缩放；换显示器、投影、全屏比例或播放器后，必须重新实测方块边长，非等比拉伸时还要分别量行列间距。详见 [`flash_checkerboard/source/README_闪烁视频与尺寸.md`](flash_checkerboard/source/README_闪烁视频与尺寸.md)。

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
