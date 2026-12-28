# DVS/CIS 标定阶段入口（2026-12-28）

## 当前结论

- CIS 两路稳定：重投影约 0.7–0.8 px。
- E2VID u2/u1 在 80 组上的 DVS 重投影约 **单轴 3 px、二维合量 4.2–4.6 px**。
- HyperE2VID 的 40 个较有角度的高质量视角把 DVS 降到：
  - raw：master `2.11/2.57`、slave `2.44/3.47` px（二维合量 3.32/4.24）。
  - CLAHE：master `2.26/2.71`、slave `2.41/3.37` px（二维合量 3.53/4.14）。
- E2VID 自己再挑单图最整齐的 40 组没有改善，二维合量仍为 4.18/4.40 px，且畸变/基线更不稳。
- **阶段判断**：HyperE2VID 有明确但有限的改善；DVS 仍未达到生产级，瓶颈更像重建角点几何误差、视角覆盖与 `radtan` 高阶项可辨识性，不是简单“组数不够”。
- 新增闪烁棋盘格单姿态小样：确定性事件积分 + OpenCV-SB 两路均 25/25，E2VID/HyperE2VID 均为 0/25；证明主动闪烁应优先考虑事件积分路线，但单姿态不能完成标定。

## 唯一推荐入口

仓库 notebook：

| 顺序 | 用途 | 路径 |
|---:|---|---|
| 1 | E2VID 正式重建、CIS 解码、四路筛选 | `dvs_e2vid/notebooks/production/E2VID_DVS_正式处理.ipynb` |
| 2 | HyperE2VID 小样本重建试验 | `dvs_e2vid/notebooks/experimental/HyperE2VID_DVS重建试验.ipynb` |
| 3 | 通用 E2VID 四路 Kalibr | `dvs_e2vid/notebooks/calibration/Kalibr_四路联合标定.ipynb` |
| 4 | HyperE2VID raw/CLAHE vs E2VID 同视角对照 | `dvs_e2vid/notebooks/experimental/HyperE2VID_四路联合标定.ipynb` |
| 5 | 闪烁棋盘格事件积分 + OpenCV-SB 单姿态连通测试 | `dvs_e2vid/notebooks/experimental/Flash棋盘格_事件积分OpenCV连通测试.ipynb` |

更早的实验记录和固定 25 Hz 试跑只放在 `dvs_e2vid/notebooks/experimental/` 与 `archive/`，不作为日常入口。
第 5 项是主动闪烁采集的分支试验，不替换前四项的被动移动棋盘 E2VID 流程；其归档、播放视频、讨论截图和复现材料在 `dvs_e2vid/experiments/Flash_Checkerboard_EventIntegration/`。

## Google Drive 统一布局

所有本阶段文件收在 `MyDrive/DVS_CIS_Calibration/`：

```text
DVS_CIS_Calibration/
├── README.md
├── notebooks/                     # 与仓库同步的干净 Notebook
├── inputs/
│   ├── E2VID_Input/
│   ├── Kalibr_Input_u1/           # selected_80_four_way_groups.zip + csv
│   └── source_archives/           # 原录制/容器/权重等上传归档
├── reconstruction/
│   ├── E2VID_Output/
│   └── HyperE2VID_Output/         # 新运行产生
├── calibration_results/
│   ├── E2VID_u2_80_20261227_153212/
│   ├── E2VID_u1_80_20261228_025754/
│   ├── HyperE2VID_40_20261228_091338/
│   └── E2VID_quality40_20261228_094515/
└── archive/
    ├── legacy_notebooks/
    ├── reconstruction_v1_E2VID_DVS_results/
    └── kalibr_v2_results/
```

正式结果看 `calibration_results/`；`archive/` 只作追溯，不再作为输入。

## 实验记录

- `docs/logs/2026-12-27-kalibr-joint-calibration-attempt.md`：首轮 E2VID u2、80 组。
- `docs/logs/2026-12-28-hypere2vid-test.md`：HyperE2VID 24 帧重建快筛。
- `docs/logs/2026-12-28-hypere2vid-kalibr-40.md`：Hyper raw/CLAHE/同视角 E2VID 三组。
- `docs/logs/2026-12-28-e2vid-quality40-kalibr.md`：E2VID 自身质量前 40 组。
- `docs/logs/2026-12-28-flash-checkerboard-event-integration-smoke.md`：闪烁棋盘格事件积分、OpenCV-SB、Kalibr/OpenCV 退化检查与多姿态采集方案。

## 下一步优先级

1. 不再增加“更整齐但低倾角”的帧；优先补大倾角、四角/边缘和大尺度变化。
2. 用留出视角评估，不把 Kalibr 训练集内重投影当最终精度。
3. 对比 HyperE2VID 连续递推与逐目标独立热身，并尝试不同畸变模型或固定 CIS 外参先验。
4. 主动闪烁路线按“每个素材一个静止姿态、闪 3–5 次取重复观测”的方式采集约 10–20+ 个几何上不同的姿态，再用事件积分 + SB + OpenCV 多视图联合标定；新屏幕先重测实际方块边长。
