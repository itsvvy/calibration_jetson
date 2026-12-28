# DVS 事件数据、E2VID 重建与四路筛选

本目录归档 ASTRI 双目 DVS（2 × Prophesee GenX320 / EVT21）的原始录制、H5、官方 E2VID 权重、实验/正式 Notebook，以及从 CIS 时间戳重采样到四路棋盘格筛选的完整前端流程。2026-12-28 起另保留一个独立的 HyperE2VID 小样本重建试验 Notebook，不替换 E2VID 正式链路；同日还归档了主动闪烁棋盘格小样，它改为确定性事件积分 + OpenCV-SB，不走 E2VID。

> 当前唯一入口与完整 Drive 目录见 [`docs/CURRENT_STAGE.md`](../docs/CURRENT_STAGE.md)。

## 标定总体流程（DSEC 参考）

> 参考DSEC 标定流程：\
> 使用棋盘格和 Kalibr；\
> RGB 直接检测棋盘格角点；\
> 纯事件流先用 E2VID 从事件重建出“图像”；\
> 在 RGB 每帧曝光中点对应的时刻重建 DVS 图像；\
> 把 RGB 图像和重建图像一起送入 Kalibr，估计内参、畸变和相机间外参。

核心思想是：**RGB 直接提供角点；DVS 先用 E2VID 转成具有黑白填充的类灰度图；两路 DVS 在 CIS 每帧参考时刻重建，使四路图像对应同一运动瞬间；筛出四路同时清晰且角度多样的组，再送标定估计器。**

### 当前落地范围

| 环节 | 状态 |
|---|---|
| CIS 双目原有标定 | 已完成，见仓库上层 `calibration/`、`stereo_depth/` |
| 双目 RAW、H5、官方权重归档 | 已完成，Git LFS |
| 固定 25 Hz E2VID 重建 | 第一轮试验完成，原始记录保留 |
| 按原始录制的 CIS 时间戳重采样两路 E2VID | 已完成并在正式 Notebook 固化 |
| 解码 CIS side-by-side、拆左右目、四路 SB 检测 | 已完成 |
| 四路同帧、角点顺序稳定、边距质量筛选 | 532 组合格候选 |
| 面外倾角/滚转/尺度/位置多样性选组 | 已选 80 组，可调目标组数 |
| 四路内参、畸变、相机间外参联合优化 | 已用 80 组完成首轮 Kalibr `pinhole-radtan` 联合运行；结果仍偏初步，DVS 参数尚不能视为最终值 |
| HyperE2VID 小样本重建试验 | 已跑 80 候选；精选同一批 40 高质量视角完成 Kalibr 三组对照，DVS 重投影有改善但尚未生产可信 |
| 闪烁棋盘格主动采集小样 | 单固定姿态；事件积分 SB 两路 25/25，E2VID/Hyper 0/25；验证角点前端可行，尚非完整标定 |

> OpenCV/Kalibr 是后续参数估计器的选择；E2VID 和本目录解决的是四路观测生成、时间对应和质量筛选。

## 硬件、录制格式与同步

- 双目 DVS：Prophesee GenX320（EVT21），单目 320 × 320
- 双目 CIS：UVC side-by-side，2560 × 720 MJPEG @ 25 fps，左右目各 1280 × 720；原始录制中编码为 H.264 MKV
- 棋盘格：完整内角 **5 × 4**；此前移动实体板的方格边长为 **40 mm**；2026-12-28 闪烁显示小样在当时屏幕实测为 **30 mm**，换屏幕/缩放必须重测
- 示例原始录制：`2026-12-27_13-25-36.zip`

原始录制 zip 中与前端相关的文件：

- `manifest.json`：录制状态、流配置、共同时钟窗口
- `dvs/master.raw`、`dvs/slave.raw`：两路 RAW，归档和追溯用
- `cis/stereo.mkv`：原始双目视频；本轮实际解码出 1891 帧（容器元数据写 1888 帧，不可信）
- `cis/frames.csv`：每帧 `pts_ns`、`host_monotonic_ns`、`host_unix_ns`
- `sync/clock_anchors.csv`：device timestamp → host monotonic 锚点
- `sync/window.json`：公共同步窗口与覆盖检查

同步细节：

- 两路 DVS 之间是硬件 master/slave 同步（manifest `dvs_hardware_sync: true`）
- 整体是 `mixed_hardware_software`、`hardware_trigger: false`；CIS/IMU 通过宿主机时钟与录制公共窗口对齐
- 本轮公共同步窗口为 CIS 第 **14–1891 帧，共 1878 帧、约 74.99 s**
- `frames.csv` 的宿主时间戳是录制程序的 capture/decode 时间，并非相机直接给出的曝光中点。正式流程遵循“同步理想、固定曝光/读出延迟可忽略”的假设，把它作为 CIS 参考时刻。

## 归档数据

大文件由 Git LFS 管理，约 1.4 GB。

| 文件 | 内容 |
|---|---|
| `data/raw/master.raw` | master DVS 原始 RAW，约 352 MB |
| `data/raw/slave.raw` | slave DVS 原始 RAW，约 392 MB |
| `data/h5/master.h5` | 约 41,370,295 个事件，约 303 MB |
| `data/h5/slave.h5` | 约 46,671,104 个事件，约 339 MB |
| `models/E2VID_lightweight.pth.tar` | UZH-RPG 官方 E2VID lightweight 权重，约 41 MB |
| `checksums.sha256` | 五个大文件的 SHA-256，全部验证通过 |

H5：`x/y uint16`（0–319）、`p uint8`（0/1，e2calib 内部转 ±1）、`t int64` µs；master `t=0…75,529,993 µs`，slave `t=0…75,535,820 µs`。

## 目录

```text
dvs_e2vid/
├── README.md
├── checksums.sha256
├── data/{raw,h5}/                        # Git LFS
├── models/E2VID_lightweight.pth.tar      # Git LFS
├── notebooks/
│   ├── experimental/
│   │   ├── E2VID_DVS_棋盘格重建_实验记录.ipynb
│   │   ├── HyperE2VID_DVS重建试验.ipynb
│   │   └── archive/
│   │       └── E2VID_DVS_棋盘格重建_首轮固定25Hz记录.ipynb
│   ├── calibration/
│   │   └── Kalibr_四路联合标定.ipynb
│   └── production/
│       └── E2VID_DVS_正式处理.ipynb
└── previews/
    ├── master_e2vid_contact.jpg
    ├── e2vid_detection_demo.jpg
    └── hypere2vid_vs_e2vid_24frames.jpg
```

## Notebooks

### 1. 实验记录

`notebooks/experimental/E2VID_DVS_棋盘格重建_实验记录.ipynb`

保留实际 Colab 诊断、失败尝试、成功输出和首轮固定 25 Hz 结果；尾部追加第二轮实验：

- 从 `manifest.json + frames.csv + clock_anchors.csv` 建立 CIS→DVS 时间映射
- 用 `e2calib --timestamps_file` 在两路 DVS 的 CIS 时刻重建
- 校验 1891 张/路（13 预热 + 1878 目标）
- 两路 E2VID、两路 CIS 的 SB 检测
- 四路稳定掩码、姿态特征和 80 组最远点筛选
- 80 组四路 PNG/角点导出

原始首轮文件原样保存在 `notebooks/experimental/archive/`。

### 2. 正式重建 Notebook

`notebooks/production/E2VID_DVS_正式处理.ipynb`

面向以后同类型录制，共 9 个单元（1 段说明 + 8 个代码单元）：

1. **常用参数**：`TARGET_GROUPS`、分辨率、`UPSAMPLE_RATE`、HDR/伽马/对比度/亮度、棋盘内角、预热数、时间间隔和边距阈值
2. **输入准备**：从 `E2VID_Input/` 找原始录制 zip、两路 H5、权重；只提取同步元数据、CIS 视频、H5 和权重；安装官方 e2calib
3. **建立时间映射**：公共窗口、clock anchors 线性拟合、反算 H5 相对时间、预热帧、输出映射 CSV
4. **E2VID 重建**：每路在映射时间重建 13 预热 + 全部 CIS 目标帧
5. **CIS 检测**：解码 side-by-side、拆左右目、逐帧 `findChessboardCornersSB`
6. **四路筛选**：检查两路 E2VID 角点；移除顺序翻转/大跳变；四路同帧、边距、姿态特征、最远点角度筛选
7. **倒数第二格 — 预览**：导出推荐组四路 PNG，显示时间总览与一张四路角点叠加示例
8. **最后一格 — 保存**：打包并保存到 Drive

正式版参数默认：

| 参数 | 默认 |
|---|---:|
| 推荐组数 | 80 |
| E2VID 分辨率 | 320 × 320 |
| upsample_rate | 2 |
| auto_hdr / gamma / contrast / brightness | True / 1.5 / 1.0 / 0.0 |
| 棋盘内角 | (5, 4) |
| 预热 | 13 帧 × 40 ms |
| 推荐组最小时间间隔 | 5 帧（0.2 s） |
| 最小边距/半格距 | 0.55 |

### 以后如何运行正式版

1. Google Drive 新建 `E2VID_Input/`。
2. 上传一份新的原始录制 zip（结构类似 `2026-12-27_13-25-36.zip`）、`master.h5`、`slave.h5`、`E2VID_lightweight.pth.tar`；H5 也可放在 zip 中。RAW 在原始 zip 内即可，不必单独解压。
3. 在 Colab 打开正式 Notebook，选择 T4 GPU，从上到下运行。
4. 结果在 `MyDrive/DVS_CIS_Calibration/reconstruction/E2VID_Output/<运行时间戳>/`：

- `selected_four_way_groups.zip`：推荐组 × 4 路 PNG（`rgb_left.png`, `rgb_right.png`, `dvs_master.png`, `dvs_slave.png`）
- `selected_groups.csv`：推荐组的时间戳/姿态特征
- `four_way_candidates.csv`：公共窗口所有帧的检出/稳定/eligible/selected 标记
- `selected_groups_corners.npz`：四路 20 点角点、CIS 帧号、时间戳
- `four_way_selection_summary.json/npz`、`cis_dvs_timestamp_map.csv`
- `selected_overview_rgb_left.jpg`、`selected_example_four_views.jpg`
- `run_info.json`、`master/slave_e2vid.log`、重建时间戳文件

整套流程在本次 Colab T4 上 E2VID 约 6–7 分钟，CIS 1280×720 双目的 `EXHAUSTIVE` 检测约 12 分钟，属于预期耗时。

### 3. 独立标定 Notebook

`notebooks/calibration/Kalibr_四路联合标定.ipynb`

标定与重建分离，只读取重建阶段导出的四路成组 PNG 和 `selected_groups.csv`；

- 默认从 `reconstruction/E2VID_Output/.../four_way_selection/` 自动找最新 `selected*four_way_groups.zip`，也可把产物放到 `inputs/Kalibr_Input_u1/`
- 为 5×4、40 mm 棋盘写 `target.yaml`
- 把同一组四张图以同一个归一化宿主时间戳写成 ROS1 bag，共四个 `sensor_msgs/Image` topic
- 通过 udocker/proot 运行官方 `stereolabs/kalibr:latest`
- 将 bag、camchain、results、report、summary 保存到 `calibration_results/<run>/`

本次 80 组直接使用原始 E2VID 图和 CIS 解码图，没有在标定前重绘合成棋盘。

### 4. HyperE2VID 小样本重建试验

`notebooks/experimental/HyperE2VID_DVS重建试验.ipynb`

- 沿用 `MyDrive/DVS_CIS_Calibration/inputs/E2VID_Input/` 的原录制 zip、两路 H5；不需要新增上传 RAW 或 E2VID 权重
- 从官方 EVREAL 仓库固定 commit `398f03551b7f5d150ae10aa89e4e731557fce240` 下载 HyperE2VID `model.pth` 与最小推理代码；权重 SHA-256 固定校验
- 用与 E2VID 正式流程相同的 `manifest + clock_anchors` 映射，默认从已有 80 组均匀抽 24 帧
- 每个目标独立重置网络，先喂入紧邻的 13 个真实 CIS 采样窗口，再输出目标帧
- 输入为相邻 CIS 参考时刻之间的 5-bin 原始事件体素；按官方配置不做事件张量标准化、不做 auto-HDR；保存的 `raw_png` 只把网络输出截断到 `[0,1]`
- 在同一批图上比较 HyperE2VID raw、1%–99% 线性拉伸、CLAHE(2.0, 8×8)，并自动配旧 E2VID 成组 zip 的同帧图；倒数第二格预览，最后一格保存 `reconstruction/HyperE2VID_Output/HyperE2VID_test_<时间>/`

## 本轮实际结果

示例：`2026-12-27_13-25-36`，UZH `e2calib` commit `f35317a47809688ad140a67d50a23654c98612ea`，Colab T4 / Python 3.13 / PyTorch 2.14 / OpenCV 4.14，FP32。

### 第一轮：固定 25 Hz

- 每路 1888 帧：0.04–75.52 s，40 ms 间隔
- SB `(5,4)`：master 1726/1888（91.4%），slave 1616/1888（85.6%）
- 两路同帧顺序稳定约 1502 帧
- 证据：旧 `master_e2vid_contact.jpg`、`e2vid_detection_demo.jpg`

### 第二轮：按 CIS 时间戳重采样

时间映射：

- 公共同步窗口 CIS 第 14–1891 帧：1878 个目标时刻
- host 时钟线性拟合残差 RMS：master 1.30 ms、slave 1.59 ms
- 两路映射到各自 H5 的时刻差：中位 0.166 ms，范围约 −0.212～+0.546 ms
- 每路保存 1891 张：13 预热 + 1878 目标；全部 320×320 uint8 可读，文件名与时间戳逐项一致

四路 SB 检测：

| 流 | 原始检出 | 检出率 | 顺序稳定 |
|---|---:|---:|---:|
| DVS master E2VID | 1733 / 1878 | 92.28% | 1723 |
| DVS slave E2VID | 1615 / 1878 | 86.00% | 1559 |
| CIS left | 1157 / 1878 | 61.61% | 1103 |
| CIS right | 1069 / 1878 | 56.92% | 1033 |

- CIS 左右原始同时检出 737；四路同帧原始检出 **587**
- 去除各流角点顺序翻转/异常边界后：四路同帧顺序稳定 **532**
- 四路方向叉积全部为正，角点方向约定一致
- 532 组均通过边距检查

角度筛选：

- 每视图用 20 个角点拟合仿射方格，得到面外倾角、面内滚转、表观尺度、中心位置与边距
- 综合倾角（RGB 高分辨率权重大）候选池 6.3°–49.8°，10%–90% 为 13.2°–44.3°
- 最远点角度采样选 **80 组**：7.4°–49.2°，10%–90% 为 11.4°–43.0°
- 推荐集覆盖候选池的表观尺度与画面位置范围；本录制面内旋转整体接近竖直，推荐集覆盖了实际存在的全部变化

第二轮实际产物保存在 Google Drive：

`MyDrive/DVS_CIS_Calibration/reconstruction/E2VID_Output/CIS_resampled_2026-12-27_13-25-36/`

及其 `four_way_selection/` 子目录（80 组完整四路 PNG、532 组候选清单、角点 NPZ、预览）。

### 第三轮：首轮 Kalibr 四路联合尝试

输入：80 组四路 PNG；Rosbag 458.8 MB，四个 topic 各 80 条消息；棋盘 5×4 内角、边长 0.04 m；四路均为 `pinhole-radtan`。Kalibr 在约 1 分钟内完成并写出 camchain、results、PDF 报告。

| 相机 | fx | fy | cx | cy | 相对链上一相机平移 (m) | 重投影 σx/σy (px) |
|---|---:|---:|---:|---:|---:|---:|
| CIS left | 855.998 | 856.275 | 624.610 | 343.008 | — | 0.671 / 0.783 |
| CIS right | 850.910 | 851.070 | 602.128 | 367.268 | 0.14365 | 0.808 / 0.822 |
| DVS master | 327.281 | 328.331 | 173.420 | 161.123 | 0.13335 | 2.830 / 3.181 |
| DVS slave | 351.473 | 349.912 | 196.267 | 104.484 | 0.15456 | 3.084 / 3.418 |

畸变（Kalibr radtan）：

- CIS left `[0.11639, -0.20936, -0.00198, 0.00016]`
- CIS right `[0.11174, -0.21802, -0.00439, -0.00710]`
- DVS master `[-0.30997, 2.20308, 0.02261, 0.00424]`
- DVS slave `[0.14175, -0.22664, -0.01488, 0.01602]`

**结论：Kalibr 能直接处理这版 E2VID 图，封装与联合优化流程跑通；但初轮参数不可直接当作最终结果。** CIS 两路重投影较小且畸变接近；两路同型号 DVS 的 `k1/k2` 明显不一致，重投影约 3 px。可能来自 E2VID 纹理导致的 Kalibr 角点偏差、DVS 视角/边缘区域覆盖不足或理想同步近似。下一步应扩充大倾角/边缘覆盖组、对比 SB 角点与 Kalibr 检测角点，并做剔除/稳健性分析。

实际产物位于 `MyDrive/DVS_CIS_Calibration/calibration_results/E2VID_u2_80_20261227_153212/`。

### 补充：HyperE2VID 24 帧小样本对照（2026-12-28）

从原 E2VID 80 组中均匀取 24 个 CIS 帧，两路各重建 24 张，统一用 OpenCV `findChessboardCornersSB` 检测 `(5,4)`：

| 同帧输入 | master | slave | 合计 |
|---|---:|---:|---:|
| HyperE2VID 官方 raw 输出（仅截断 `[0,1]`） | 19/24 | 21/24 | 40/48 |
| HyperE2VID + 1%–99% 线性拉伸 | 21/24 | 23/24 | 44/48 |
| HyperE2VID + CLAHE(2.0, 8×8) | 22/24 | 24/24 | 46/48 |
| 现用 E2VID 对照图 | 24/24 | 24/24 | 48/48 |

HyperE2VID 的棋盘黑白填充和高频边缘更强，很多帧观感更像高对比黑白照片；但官方 raw 输出整体偏暗、背景有较大暗梯度，直接 SB 检出率并不更高。轻量 CLAHE 能救回多数失败帧，master 仍有两帧较差。该结果只说明“这个权重按官方 raw 管线直接替换 E2VID，不会自动提升角点检出”；尚未做完整 80 组重选与 Kalibr 重投影，不能据此判断 HyperE2VID 的标定几何上限。

本地对照预览：[`previews/hypere2vid_vs_e2vid_24frames.jpg`](previews/hypere2vid_vs_e2vid_24frames.jpg)。每列同一 CIS 帧，从上到下依次为 E2VID、HyperE2VID raw、HyperE2VID CLAHE；绿框为 SB 检出，红框为未检出。

### 补充二：HyperE2VID 40 高质量视角 Kalibr 对照（2026-12-28）

80 个候选中，Hyper raw 双路共同检出 59 组、CLAHE 72 组。取两者交集 56 组，再按四张图最差棋盘单应残差只保留 40 个相同 CIS 帧；三组使用完全相同的 CIS 与视角。DVS 重投影每轴标准差：

| 重建（同 40 视角） | master σx/σy (px) | slave σx/σy (px) |
|---|---:|---:|
| 现有 E2VID | 2.946 / 3.070 | 2.874 / 3.287 |
| HyperE2VID raw | **2.107 / 2.567** | 2.439 / 3.470 |
| HyperE2VID raw + CLAHE | 2.258 / 2.713 | **2.412 / 3.369** |

HyperE2VID 使 master 二维重投影合量下降约 17%–22%，slave 仅下降约 3%–5%；仍有 3.3–4.2 px，远高于 CIS 的 0.6–0.8 px。raw 数值稍好但 master `k2=1.90±0.73`，高阶畸变仍不稳；CLAHE 的两路 `k1` 同为正、`k2` 同为负，方向更一致，但幅度仍不一致。结论是“方向性改善”，可用于继续筛选更好素材，尚不能产出生产级 DVS 参数。详见 [`docs/logs/2026-12-28-hypere2vid-kalibr-40.md`](../docs/logs/2026-12-28-hypere2vid-kalibr-40.md)。

随后又对现有 E2VID u1 的 80 组单独做质量排序，取单应残差最整齐的 40 组重标：DVS master σ=3.058/2.856 px、slave=3.181/3.040 px，二维合量约 4.18/4.40 px，与上一轮同视角 E2VID 基本持平且 slave 略差；master 出现 `k2=2.7`、基线漂到 0.1575 m。纯按单图质量筛会偏向低倾角正面视角、损失标定所需多样性，不能解决重投影。详见 [`docs/logs/2026-12-28-e2vid-quality40-kalibr.md`](../docs/logs/2026-12-28-e2vid-quality40-kalibr.md)。

### 补充三：闪烁棋盘格事件积分 / OpenCV 小样（2026-12-28）

主动闪烁让固定棋盘也能持续产生事件。小样为 4.9 s、136 帧 CIS、两路 320×320 DVS：

- CIS 发光画面偏品红，普通灰度化只能检出左 28、右 3；改用绿色通道后左右各 28，其中公共同步窗口 25 帧完整显示棋盘；
- 在每个 40 ms 目标区间对两路事件做绝对事件数积分，再 `log1p` 与 1%–99% 分位归一化；OpenCV-SB 对 master/slave 均 **25/25** 检出 20 个内角；
- 同一批时刻，E2VID 和 HyperE2VID 连续重建均 **0/25**；该主动闪烁模式下，事件积分明显更直接；
- 官方 Kalibr 内置经典检测器未识别这种稀疏事件积分图，且仅作诊断的“按 SB 角点重绘棋盘”属于循环验证并因单姿态退化；OpenCV 单/双 DVS 数值返回的内参、畸变和 1.285 m 基线也不可信。

结论：**闪烁模式适合事件积分 + OpenCV-SB，但本小样只是一个固定姿态。** 后续需要约 10–20+ 个不同姿态；每段连续闪 3–5 次只用于重复性/异常剔除，不能算多个独立姿态。全部原始数据、视频、讨论截图、代码、Notebook、SB 叠加和退化标定结果见 [`experiments/Flash_Checkerboard_EventIntegration/`](experiments/Flash_Checkerboard_EventIntegration/README.md)，日志见 [`docs/logs/2026-12-28-flash-checkerboard-event-integration-smoke.md`](../docs/logs/2026-12-28-flash-checkerboard-event-integration-smoke.md)。

> 闪烁播放视频 `output_video_60.avi` 的像素没有绝对物理尺度。30 mm 只针对本次测试屏幕；更换显示设备、分辨率、缩放或投影后，必须重新实测方块边长。详见 [`experiments/Flash_Checkerboard_EventIntegration/source/README_闪烁视频与尺寸.md`](experiments/Flash_Checkerboard_EventIntegration/source/README_闪烁视频与尺寸.md)。

## 注意事项

- E2VID 重建依赖旧接口。Colab NumPy 2.x/Python 3.13 下正式版自动把 `astype(np.int)` 改为 `int`，并用 FP32；`--use_fp16` 在当前 PyTorch 会报类型不一致。
- 本次旧代码写完 PNG 后退出阶段出现 `SIGSEGV(-11)`。正式版只有返回码为 0 或 −11 **且全部帧数/时间戳严格匹配**时才接受结果。
- SB 偶发 180° 角点顺序翻转。正式版分别计算各流顺序稳定掩码，并确认四路方向一致；角点 NPZ 可直接供 OpenCV 多相机优化，若送 Kalibr，则应把成组 PNG 打成带时间戳的 Rosbag，让 Kalibr 重新检测。
- 以上是标定前端质量，不等于最终内参/畸变/外参精度；仍需后续联合优化与重投影误差评估。

## 获取大文件与校验

```bash
git lfs install
git lfs pull
cd dvs_e2vid
shasum -a 256 -c checksums.sha256       # macOS；Linux 可用 sha256sum -c
```

## 参考

- [uzh-rpg/e2calib](https://github.com/uzh-rpg/e2calib)
- [uzh-rpg/rpg_e2vid](https://github.com/uzh-rpg/rpg_e2vid)
- [ercanburak/HyperE2VID](https://github.com/ercanburak/HyperE2VID)
- [ercanburak/EVREAL](https://github.com/ercanburak/EVREAL)
- DSEC: *How to Calibrate Your Event Camera*
