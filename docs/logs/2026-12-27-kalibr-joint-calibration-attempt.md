# 2026-12-27 Kalibr 四路联合标定首轮尝试

## 目标与边界

重建与标定分离。本轮只消费重建阶段导出的 80 组四路 PNG 与时间清单，不运行 E2VID、不读取 H5/RAW。

输入：

- `selected_80_four_way_groups.zip`：80 组 × `rgb_left/rgb_right/dvs_master/dvs_slave`
- `selected_80_groups.csv`：含每组 `host_monotonic_ns`
- 棋盘完整内角 5×4，方格边长 0.04 m
- 模型：四路均为 `pinhole-radtan`

独立 Notebook：`dvs_e2vid/notebooks/calibration/Kalibr_四路联合标定.ipynb`。

## 封装

- 四路使用同一个组时间戳：`host_monotonic_ns - t0`，归一化为 ROS bag 纳秒时间。
- Topic：`/cis_left/image_raw`、`/cis_right/image_raw`、`/dvs_master/image_raw`、`/dvs_slave/image_raw`。
- ROS1 bag 由 `rosbags` 写入，约 **458.8 MB**，四个 topic 各 **80** 条 `sensor_msgs/Image`。
- CIS 图以 `bgr8` 写入，E2VID 图以 `mono8` 写入；本轮没有用合成棋盘替换 E2VID。

## Kalibr 运行

- 容器：`stereolabs/kalibr:latest`，Colab root 下通过普通用户 `kalibruser` + `udocker/proot` 运行。
- 关闭 proot 下会阻塞的并行取角；设置 `QT_QPA_PLATFORM=offscreen`。
- Kalibr 直接处理了这版 E2VID 图并生成 camchain、文本结果与 PDF 报告，计算约 1 分钟。
- 旧容器在报告完成后退出码为 `KALIBR_EXIT=1`（无显示环境），但三类结果完整，`calibration_summary.json` 标记 `kalibr_completed=true`。

## 结果

| 相机 | fx | fy | cx | cy | 相对链上一相机平移 | 重投影 σx / σy |
|---|---:|---:|---:|---:|---:|---:|
| CIS left | 855.998 | 856.275 | 624.610 | 343.008 | — | 0.671 / 0.783 px |
| CIS right | 850.910 | 851.070 | 602.128 | 367.268 | 0.14365 m | 0.808 / 0.822 px |
| DVS master | 327.281 | 328.331 | 173.420 | 161.123 | 0.13335 m | 2.830 / 3.181 px |
| DVS slave | 351.473 | 349.912 | 196.267 | 104.484 | 0.15456 m | 3.084 / 3.418 px |

畸变参数（Kalibr radtan 顺序）：

- CIS left：`[0.11639, -0.20936, -0.00198, 0.00016]`
- CIS right：`[0.11174, -0.21802, -0.00439, -0.00710]`
- DVS master：`[-0.30997, 2.20308, 0.02261, 0.00424]`
- DVS slave：`[0.14175, -0.22664, -0.01488, 0.01602]`

## 判断

**流程成功，但参数属于初步结果，不能直接当最终标定值。**

积极信号：

- 四路 Rosbag 格式正确，Kalibr 能直接使用真实 E2VID 图，不必依赖旧方案的事件图重绘。
- CIS 重投影较小，左右目参数接近；相对平移量级合理。
- 四路联合系统能完整优化并输出协方差与报告。

风险：

- DVS 两路重投影约 3 px，明显差于 CIS 的 0.7–0.8 px。
- 两路同型号 GenX320 的畸变参数明显不一致：master `k1=-0.310, k2=2.203`，slave `k1=+0.142, k2=-0.227`。这不支持“已经获得可靠 DVS 内参”的结论。
- E2VID 是生成式重建，Kalibr 内置角点与 OpenCV SB 角点可能存在系统偏差；当前初轮直接把生成图当普通相机图使用。
- 80 组虽覆盖倾角，但 DVS 高畸变区域、棋盘四角/边缘覆盖可能仍不足；时间戳是宿主记录的近似参考而非厂家曝光中点。
- 单轮结果没有重复性或留出验证。

## 下一步建议

1. 固定 CIS 已有内参，只优化外参与 DVS 内参/畸变，降低 CIS 自由度对弱约束 DVS 的影响。
2. 从 532 个合格候选中补充更多大倾角、棋盘靠边/角落、不同尺度的组，尤其提高 DVS 径向/切向畸变约束。
3. 对比 Kalibr 内置检测角点与 OpenCV SB 角点；若偏差大，走 OpenCV `calibrateMultiviewExtended` 使用 SB 角点并固定 CIS 内参。
4. 做分组交叉验证/剔除异常视角，报告中位数与离散度，而非只报一次运行。
5. 检查 DVS master/slave 的物理对称先验是否可作为弱约束，但不要强行让两者相同而掩盖标定问题。

## 产物

Google Drive `Kalibr_Results/20261227_153212/`：

- `dvs_cis_four_way.bag`（458.84 MB）
- `target.yaml`、`bag_manifest.csv`、`selected_groups.csv`
- `camchain-*.yaml`、`results-*.txt`、`report-*.pdf`
- `kalibr.log`、`calibration_summary.json`
