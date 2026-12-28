# 闪烁棋盘格小样：重建与 Kalibr 连通测试

## 结论

- **原始事件本身能清楚恢复棋盘格，E2VID/HyperE2VID 这条神经网络重建路线反而失败。**
- 采用“每个 CIS 目标区间内的绝对事件数累计 + log/分位归一化”后，DVS master/slave 的
  5×4 棋盘格都能被 `findChessboardCornersSB` 检出；25 个 CIS 点亮时刻四路共同检出。
- 正常事件积分图送入官方 Kalibr 时，Kalibr 自带角点检测器在 `dvs_master` 检出 0 帧并退出。
- 仅作诊断，用 SB 角点位置重绘干净棋盘后可让 Kalibr 数值上跑完；但 25 组是同一个固定姿态，
  优化退化，输出内参和某一相对旋转明显荒谬，**不能视为标定结果**。

## 小样与时间映射

- 原始包：`dvs_e2vid/experiments/Flash_Checkerboard_EventIntegration/source/2026-12-28_19-05-13.zip`
- 录制时长：约 4.9 s；CIS 共 136 帧（2560×720 stereo MKV，25 fps）。
- 公共同步窗口内：123 个目标时刻，即 CIS 第 14–136 帧。
- DVS：master 1,937,948 事件、slave 2,310,815 事件，320×320；manifest 记录使用默认 bias。
- H5 内部时间跨度约 5.42 s（相对微秒），通过 7 个 `clock_anchors.csv` 锚点对每路
  device→host 时钟线性拟合，再反算每个 CIS 时刻。拟合残差 RMS：
  master 1.26 ms、slave 1.44 ms。

## CIS 棋盘格检测

闪烁屏是偏品红的笔记本显示画面。普通 `BGR→GRAY` 会把高亮右侧压成近似白屏，因此最初
只能检出左 28 帧、右 3 帧。改用绿色通道作为单通道强度后：

| 检测方式 | 左目 | 右目 | 同时 |
|---|---:|---:|---:|
| 普通灰度 | 28/136 | 3/136 | 3/136 |
| 绿色通道 | 28/136 | 28/136 | 28/136 |

28 帧都位于屏幕真正显示完整棋盘的相位；其中 25 帧落在公共同步窗口。
这说明应先修正 CIS 灰度化/动态范围，不能把这个检出差异当成棋盘格不存在。

## DVS 重建对照

测试对象是共同窗口内 25 个“CIS 两路都完整显示棋盘”的时刻；标定检测统一为 5×4 内角。

| 重建方式 | master 检出 | slave 检出 | 备注 |
|---|---:|---:|---|
| 官方 E2VID u2，连续递推 | 0/25 | 0/25 | 图像几乎为平坦灰色；CLAHE/直方图均衡也无检出 |
| HyperE2VID 原版，连续递推 | 0/25 | 0/25 | raw、CLAHE、平滑、均衡后均 0/25 |
| 绝对事件数积分图 | **25/25** | **25/25** | 每 40 ms 目标区间，`log1p` 后按 1%–99% 分位归一化 |
| 有符号事件积分图 | 21/25 | 17/25 | 可用，但弱于绝对值积分 |

原始事件区间累计图中可肉眼看到高对比棋盘格；网络重建没有保留这种固定屏幕闪烁的强度结构。
因此本次素材上，合适的“重建”是事件积分，而不是 E2VID/HyperE2VID。
事件坐标在积分前显式转为整型，避免 `uint16 y × 320` 溢出；最终可视化覆盖完整 320×320 传感器。

同时检出 25 组中的 DVS 直接图像质量指标：

- SB 角点到理想 5×4 网格的单应残差：master 0.23–0.53 px、slave 0.20–0.97 px；
- 固定姿态下角点相对各自中位数的离散：master 0.37 px RMS、slave 0.53 px RMS。

这些是角点几何一致性和重复性，不是 Kalibr 标定重投影误差。

## Kalibr 实际尝试

### 1. 正常事件积分图：在取角阶段停止

封装了 25 组、四 topic、5×4/30 mm、四路 `pinhole-radtan` 的 ROS1 bag：

- bag：约 51.2 MB；
- 四个 topic 各 25 条 `sensor_msgs/Image`；
- CIS 和 DVS 均保存为 `mono8`，时间戳使用各组 CIS 的 `host_monotonic_ns`。

Colab 中运行 `stereolabs/kalibr:latest` 的 `kalibr_calibrate_cameras`：

1. `cis_left`、`cis_right` 分别读到 25 帧并继续初始化；
2. 到了 `dvs_master`，Kalibr 自带经典棋盘检测器处理 25 帧后报告
   `No corners could be extracted`；
3. 优化器尚未开始便退出，没有生成 camchain。

OpenCV-SB 能检出并不等于 Kalibr 自带检测器能检出。对事件积分图进一步做高斯、median、
闭运算、线性/对数拉伸后，本地经典 `findChessboardCorners` 仍为 0/25；其外观是带散粒噪声的
稀疏亮块，而不是 Kalibr 经典检测器期望的连续黑白棋盘。

### 2. 仅作诊断的角点重绘：数值跑完，但结果无效

为检查“若检测过关，后面能否优化”，用事件积分图上 SB 的实际角点位置反向透视绘制了干净
6×5 方格棋盘。这样四路各 25 帧均被 Kalibr 检出，Kalibr 数值跑完并写出 camchain/results/PDF。
但结果中的焦距、主点以及一组接近 180° 的相机间旋转明显不符合此前稳定标定的已知范围，
不能当作物理参数。

DVS 表面上的低重投影只是因为它重绘的棋盘把已检出角点又原样喂回去，属于循环验证。

**根本原因：25 帧虽然数量和重复性好，但都是相机和棋盘固定时的同一个姿态。**
单平面姿态无法把焦距、主点、畸变与相机外参唯一分离；增加同姿态重复帧不增加几何秩。

## 仓库归档与当时运行产物

仓库实验目录 `dvs_e2vid/experiments/Flash_Checkerboard_EventIntegration/`：

- `source/`：原始录制 zip、闪烁棋盘格播放视频及尺寸重测警告；
- `code/`：CIS 检测、时间映射、事件积分、分组、SB 预览、OpenCV 标定及 Kalibr 诊断脚本；
- `results/flash_event_integrated_25_groups.zip`：25 组四路 mono8 PNG、检测表、角点 NPZ；
- `results/sb_preview/`：事件积分原图、SB 角点叠加和 25 帧全量总览；
- `results/reconstruction_comparison/`：E2VID、HyperE2VID raw/CLAHE 失败对照图；
- `results/opencv_fixed_pose_attempt.json`：单固定姿态的 OpenCV 数值退化结果；
- `discussion/`：上一轮关于事件积分、OpenCV 多姿态联合标定方案的讨论截图。

当时 Colab 运行产物在 Drive：

- `DVS_CIS_Calibration/inputs/flash_smoke_upload.zip`：第一版分组与 bag；
- `DVS_CIS_Calibration/inputs/flash_forced_upload.zip`：诊断重绘版分组与 bag；
- `DVS_CIS_Calibration/inputs/flash_smoke_kalibr_output/`：正常版检测失败日志；
- `DVS_CIS_Calibration/inputs/flash_smoke_kalibr_output_forced/`：强制诊断版 camchain/results/PDF/日志。
  该目录中的参数仅供证明流程和退化现象，不能用于矫正。
- 临时 Colab 运行时已在结束后断开。

## 对下一步录制的要求

闪烁棋盘格这条采集方式值得继续，但必须满足两点：

1. **保持相机固定、让闪烁棋盘格在三维空间充分移动**，覆盖不同距离、偏航/俯仰/滚转、
   画面中心和四边；约 30–60 个几何上不同的姿态，而不是同一姿态重复 25 帧。
2. CIS 检测使用绿色/蓝色通道或合适的曝光/伽马，避免品红高亮造成灰度饱和。
   DVS 优先保留“极性感知的事件积分图”，并测试能否得到更好看、连续的黑白棋盘纹理；
   若仍不能通过 Kalibr 内置检测器，可用 OpenCV-SB 角点直接做 OpenCV 多视图标定，或使用
   经验证的自定义角点前端；用已知角点重绘整张棋盘只能作连通性诊断，不能作为独立精度证明。

## 补充：传统事件积分 + OpenCV 标定尝试

直接用决定标定的那套 SB 角点（不是重绘棋盘）调用 OpenCV 标定，小样只有 1 种固定几何姿态、
重复 25 次：

- `dvs_master` 默认 OpenCV 标定数值收敛，RMS 0.342 px，但返回
  `fx/fy=901.5/664.1`、`cx/cy=233.5/175.9`，畸变项含 `k2≈-129、k3≈1963`；
- `dvs_slave` RMS 0.489 px，却返回 `fx/fy=1666.6/1168.3`、`cx/cy=240.7/122.4`，
  畸变 `k2≈28`；
- 强制只保留四参数 radtan（固定 k3=0）仍不稳定：master `fx/fy≈398/370` 但
  `k2≈15.8`，slave `fx/fy≈1667/1169` 且 `k2≈28.4`；
- 联合 `stereoCalibrate` 也数值返回，但算出约 **1.285 m** 基线和 **23.1°** 相对旋转，
  与已知约 0.15 m、小角度关系明显冲突。

这些重投影残差并不大，恰好说明**“训练内残差低”不能证明单姿态标定可信**：不同内参/畸变
组合仍能把同一个单应矩阵拟合得很好。OpenCV 与 Kalibr 的结论一致——传统事件积分路线本身
可行，真正的阻塞是样本缺少不同姿态，而不是必须使用神经网络重建。
