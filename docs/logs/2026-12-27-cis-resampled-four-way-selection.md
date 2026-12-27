# 2026-12-27 CIS 时间戳重采样与四路棋盘格筛选

## 目标

把首轮固定 25 Hz E2VID 试验推进到标定前端的正式形态：以 CIS 每帧时刻为共同参考，重建两路 DVS；解码左右 CIS；只保留四路同时清晰、角点顺序稳定的组；再按姿态多样性选出一批可直接送标定估计器的观测。

## 输入

- 原始录制 `2026-12-27_13-25-36.zip`：`manifest.json`、`cis/frames.csv`、`cis/stereo.mkv`、`sync/clock_anchors.csv`、`sync/window.json`、两路 RAW、IMU 等
- 两路已转换 H5：`master.h5`、`slave.h5`
- UZH-RPG `E2VID_lightweight.pth.tar`

原始 RAW 与仓库 LFS 文件 SHA-256 一致；H5 事件数与 manifest 一致。

## 时间同步与重建

- manifest 公共同步窗口：CIS 第 14–1891 帧，共 **1878 帧、约 74.99 s**。
- 同步模式：两路 DVS 硬件 master/slave；整体为 mixed hardware/software，无统一硬件触发；`frames.csv` 是宿主记录时间戳，不是直接曝光中点元数据。
- 对每路 DVS 的 `device_timestamp_ns → host_monotonic_ns` 锚点做线性拟合后反算 CIS 时刻；拟合宿主残差 RMS：master 1.30 ms、slave 1.59 ms。
- 对每路先加入 13 个 40 ms 预热时刻，再用 `e2calib --timestamps_file` 生成 **13 + 1878 = 1891 张** 320×320 PNG。
- master/slave 映射至各自 H5 的目标时间差：中位 0.166 ms，范围约 −0.212～+0.546 ms。
- 所有帧可读，文件名与映射时间戳逐项一致。

## 四路检测

`findChessboardCornersSB((5,4), EXHAUSTIVE | ACCURACY | NORMALIZE_IMAGE)`：

| 流 | 原始检出 | 检出率 | 顺序稳定 |
|---|---:|---:|---:|
| DVS master E2VID | 1733 / 1878 | 92.28% | 1723 |
| DVS slave E2VID | 1615 / 1878 | 86.00% | 1559 |
| CIS left | 1157 / 1878 | 61.61% | 1103 |
| CIS right | 1069 / 1878 | 56.92% | 1033 |

- 原始 CIS 视频完整解码 1891 帧（容器元数据写 1888，实际以解码和 CSV 的 1891 为准）。
- CIS 左右同时检出 737；四路同帧原始都检出 **587**。
- 去掉各流 SB 偶发 180° 顺序翻转和异常跳变边界后，四路同帧稳定 **532**。
- 四个视角的角点方向叉积全部为正；532 组均通过边距质量阈值。

## 角度特征与选组

每个视图用 20 个角点对规则 5×4 方格做仿射拟合，提取：

- 面外倾角（由两个奇异值比值）
- 面内滚转（行方向）
- 表观尺度
- 画面中心位置
- 棋盘边距

综合四个视图构建姿态特征，采用带最小 0.2 s 时间间隔的最远点采样：

- 候选池综合倾角 6.3°–49.8°，10%–90% 为 13.2°–44.3°
- 选出 **80 组**：倾角 7.4°–49.2°，10%–90% 为 11.4°–43.0°
- 推荐集覆盖候选池的表观尺度与位置范围；本录制面内旋转整体接近竖直，推荐集覆盖数据中全部滚转变化

## 产物

Google Drive `E2VID_Output/CIS_resampled_2026-12-27_13-25-36/`：

- `master/slave` 重采样帧、映射 CSV、预览、日志和质量检查
- `four_way_selection/selected_80_four_way_groups.zip`：80 × 4 = 320 张 PNG
- `selected_80_groups.csv`、`selected_80_corners.npz`
- `four_way_candidates.csv`、`four_way_selection_summary.json/npz`
- 总览和四路角点叠加示例

## Notebook 与仓库更新

- 正式 `dvs_e2vid/notebooks/production/E2VID_DVS_正式处理.ipynb`：升级为从原始录制 zip + H5 + 权重到时间映射、E2VID、CIS 解码、四路检测、角度筛选、预览和导出的端到端流程。
- 实验 `dvs_e2vid/notebooks/experimental/E2VID_DVS_棋盘格重建_实验记录.ipynb`：保留首轮记录并在尾部追加本轮实际脚本、输出摘要和结果；首轮文件另原样归档。

## 下一步

- 将 80 组四路图/角点送入 OpenCV 多相机或 Kalibr（先完成 Rosbag/目标 YAML 封装）。
- 比较固定内参/联合重估内参策略，检查各相机重投影误差、stereo/跨模态相对位姿一致性。
- 把选定标定结果回投影验证四路图像，并评估时间偏差/同步理想假设的影响。

> 后续：已完成独立 Kalibr Notebook、Rosbag/目标 YAML 封装和首轮四路联合尝试，见 `2026-12-27-kalibr-joint-calibration-attempt.md`。
