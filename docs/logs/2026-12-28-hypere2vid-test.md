# HyperE2VID 小样本重建对照

## 目的

在不动正式 E2VID / Kalibr 流程的前提下，用 `2026-12-27_13-25-36` 的双目 DVS H5 检查 HyperE2VID 是否值得进入全量重建试验。

## 输入与配置

- 数据：`master.h5` 41,370,295 事件，`slave.h5` 46,671,104 事件；GenX320 320×320。
- 时间：沿用原 `manifest.json + clock_anchors.csv` 映射；不改变 CIS→DVS 窗口。
- 抽样：原 E2VID 80 组中均匀取 24 个 CIS 帧。
- 模型：官方 EVREAL HyperE2VID，commit `398f03551b7f5d150ae10aa89e4e731557fce240`；`model.pth` SHA-256 `7875ce88e3f312b2abde4b98948475461cf1f6e67c6613a4d15e17fa7ea6af6b`。
- 输入：相邻 CIS 采样时刻间的事件，5-bin、正负极性双线性原始体素；不标准化事件张量。
- 递推：每个目标独立 reset，再用紧邻的 13 个真实采样窗口热身，输出目标窗口。
- 输出：raw 仅截断 `[0,1]` 后写 uint8 PNG。另在内存中测试 1%–99% 拉伸和 CLAHE(2.0, 8×8)，不覆盖 raw PNG。
- 解码/检测：`findChessboardCornersSB((5,4), EXHAUSTIVE|ACCURACY|NORMALIZE_IMAGE)`。

## 结果（24 帧 × 2 路）

| 输入 | master | slave | 合计 |
|---|---:|---:|---:|
| HyperE2VID raw | 19/24 | 21/24 | 40/48 |
| HyperE2VID + p1–p99 | 21/24 | 23/24 | 44/48 |
| HyperE2VID + CLAHE | 22/24 | 24/24 | 46/48 |
| E2VID 对照 | 24/24 | 24/24 | 48/48 |

HyperE2VID raw 的全局灰度标准差约 30–47、平均梯度约 27–64；旧 E2VID 同帧约 26–39、平均梯度约 25–37。前者黑白块填充和边缘更强，但 raw 输出亮度中心整体偏低，且后半段外围/阴影呈明显暗梯度。CLAHE 主要改善下游显示与检测，不能修复 master 的重影/局部失真。

## 结论与边界

- H5 足够，不需要 RAW/CIS/IMU 来生成这次事件重建输入。
- HyperE2VID 在这批数据上“观感更接近高对比黑白照片”，但官方 raw 直接替换 E2VID 时角点检出反而下降。
- 轻量 CLAHE 可将 48 次检测从 40 提到 46，仍略低于 E2VID 的 48；因此暂不建议仅凭画质直接全量替换。
- 24 帧只做重建质量筛查，没有重新做四路同时检出/角度筛选，也没有用 HyperE2VID 重标定；若继续，应先跑全 80 组并比较四路合格率，再决定是否进 Kalibr。
