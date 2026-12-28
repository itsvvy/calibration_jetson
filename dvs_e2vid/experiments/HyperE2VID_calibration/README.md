# HyperE2VID 40 视角标定输入包

`hyper_dvs_variants.zip` 约 11 MB，是 `HyperE2VID_四路联合标定.ipynb` 的固定输入：

- `raw/groups/`：HyperE2VID 官方 raw 输出；
- `clahe/groups/`：同一批 raw 经 CLAHE(2.0, 8×8)；
- `hyper80_detection.csv`：80 个候选的 SB 检出；
- `quality_metrics.csv`：单应残差、ROI 梯度、对比度、边距；
- `selected_40_quality_groups.csv`：三组标定共用的 40 个视角；
- `group_manifest.csv`：CIS 帧号、宿主时间戳与 H5 时间。

CIS 左右目不在此包中，Notebook 会从 Drive 的 `inputs/Kalibr_Input_u1/selected_80_four_way_groups.zip` 取未变化的 CIS 图。
