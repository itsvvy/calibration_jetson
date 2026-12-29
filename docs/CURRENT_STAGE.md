# DVS/CIS 标定阶段入口（2026-12-29）

## 当前结论

- CIS 两路稳定：重投影约 0.7–0.8 px。
- E2VID u2/u1 在 80 组上的 DVS 重投影约 **单轴 3 px、二维合量 4.2–4.6 px**。
- HyperE2VID 的 40 个较有角度的高质量视角把 DVS 降到：
  - raw：master `2.11/2.57`、slave `2.44/3.47` px（二维合量 3.32/4.24）。
  - CLAHE：master `2.26/2.71`、slave `2.41/3.37` px（二维合量 3.53/4.14）。
- E2VID 自己再挑单图最整齐的 40 组没有改善，二维合量仍为 4.18/4.40 px，且畸变/基线更不稳。
- **阶段判断**：HyperE2VID 有明确但有限的改善；DVS 仍未达到生产级，瓶颈更像重建角点几何误差、视角覆盖与 `radtan` 高阶项可辨识性，不是简单“组数不够”。
- 新增闪烁棋盘格单姿态小样：确定性事件积分 + OpenCV-SB 两路均 25/25，E2VID/HyperE2VID 均为 0/25；证明主动闪烁应优先考虑事件积分路线，但单姿态不能完成标定。
- **2026-12-29 五姿态闪烁棋盘格标定通过当前任务验收**：换成 5×4 内角 / 41 mm，
  从 6 段中保留 5 个有效姿态。事件积分 + OpenCV-SB + CIS/DVS 四路联合优化总体
  重投影 **0.349 px**，DVS 基线 **138.0 mm**、CIS 基线约 **136.8 mm**、
  DVS 模组相对 CIS 左目约 **22.1 mm**。第 6 段近距不合格素材已从新 zip 删除。
  该结果按本项目低配模组验收线判为通过；此前 passive E2VID/Kalibr 的结论仅用于
  那条被动路线，不再作为当前主动闪烁路线阻塞项。

## 唯一推荐入口

仓库 notebook：

| 顺序 | 用途 | 路径 |
|---:|---|---|
| 1 | E2VID 正式重建、CIS 解码、四路筛选 | `dvs_e2vid/notebooks/production/E2VID_DVS_正式处理.ipynb` |
| 2 | HyperE2VID 小样本重建试验 | `dvs_e2vid/notebooks/experimental/HyperE2VID_DVS重建试验.ipynb` |
| 3 | 通用 E2VID 四路 Kalibr | `dvs_e2vid/notebooks/calibration/Kalibr_四路联合标定.ipynb` |
| 4 | HyperE2VID raw/CLAHE vs E2VID 同视角对照 | `dvs_e2vid/notebooks/experimental/HyperE2VID_四路联合标定.ipynb` |
| 5 | 闪烁棋盘格事件积分 + OpenCV-SB 单姿态连通测试 | `flash_checkerboard/notebooks/Flash棋盘格_事件积分OpenCV连通测试.ipynb` |
| 6 | 闪烁棋盘格五姿态四路联合标定（当前正式结果，Colab 版） | `flash_checkerboard/multipose_2026-12-29/notebooks/Flash棋盘格_五姿态联合标定_Colab.ipynb` |

更早的实验记录和固定 25 Hz 试跑只放在 `dvs_e2vid/notebooks/experimental/` 与 `archive/`，不作为日常入口。
第 5–6 项属于**独立顶层路线** `flash_checkerboard/`：主动闪烁采集 + 事件积分 +
OpenCV，不依赖 E2VID/Kalibr，也不归在 `dvs_e2vid/` 下。第 5 项保留为单姿态路线
验证；第 6 项是当前正式五姿态结果，源码在
`flash_checkerboard/multipose_2026-12-29/code/`，本地重跑后与仓库 YAML/JSON/总览图一致。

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
- `docs/logs/2026-12-29-flash-checkerboard-five-pose-joint-calibration.md`：五姿态筛选、四路联合模型、YAML 产物、留一验证与验收结论。

## 下一步优先级

1. 不再增加“更整齐但低倾角”的帧；优先补大倾角、四角/边缘和大尺度变化。
2. 用留出视角评估，不把 Kalibr 训练集内重投影当最终精度。
3. 对比 HyperE2VID 连续递推与逐目标独立热身，并尝试不同畸变模型或固定 CIS 外参先验。
4. 主动闪烁路线当前 5 姿态已通过本项目任务验收；若未来提高精度要求，再用同样采集
   方式新增 5–10 个覆盖四边、四角和大倾角的姿态。新屏幕/缩放后先重测实际方块边长。
