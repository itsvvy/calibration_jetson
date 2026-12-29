# 闪烁棋盘格五姿态四路联合标定（2026-12-29）

本目录是主动闪烁棋盘格路线的完整正式归档：**5 个有效固定姿态 + 事件积分 +
OpenCV-SB + CIS/DVS 四路联合优化**。不依赖 E2VID 或 Kalibr，也不归入 `dvs_e2vid/`。

2026-12-29 这轮是在本地 macOS 上完成的（OpenCV 5.1 + SciPy，无需 GPU）；
仓库另附同流程 Colab Notebook，便于之后在云端复现或处理同类型素材。

## 验收结论

按本项目低配模组的实际验收线（不能出现 3 px 级重投影错误、几十厘米级基线错误、
明显翻转或过矫正），本结果 **通过，可用于当前任务**：

- 四路联合总体重投影 RMS：**0.349 px**
- DVS master/slave 平均 RMS：0.390 / 0.372 px；最差单姿态 0.637 / 0.660 px
- CIS left/right 平均 RMS：0.285 / 0.260 px；最差单姿态 0.394 / 0.322 px
- 留一姿态验证：0.425–1.702 px，最差仍低于 3 px
- DVS 双目基线：**138.0 mm**（独立 DVS stereo 对照为 138.4 mm）
- CIS 双目基线：约 **136.8 mm**（独立 CIS stereo 对照为 136.8 mm）
- DVS 模组相对 CIS 左目偏移：约 **22.1 mm**，四路几何关系自洽

这版只使用 5 个合格几何姿态；每段素材内 3 次闪烁求平均，只降低随机角点噪声，
不伪造成更多独立视角。由于棋盘格主要集中在画面中部，传感器四个角没有充分覆盖，
未观测边缘的畸变外推不应视为高置信度。当前任务按上述验收线判定为 OK。

## 素材包

- 文件：`source/cis_dvs_5pose_usable_2026-12-29.zip`
- SHA-256：`5e0b718dfb4225c3d42362c6ae207bb6d9d0dd8daf3a58d3000352aa0a1bd268`
- 仅包含 5 个有效目录：
  - `2026-12-29_11-13-34`
  - `2026-12-29_11-14-37`
  - `2026-12-29_11-17-25`
  - `2026-12-29_11-18-40`
  - `2026-12-29_12-12-58`
- 原六段中的 `2026-12-29_12-13-32` 已从本压缩包删除：棋盘格贴近画面下缘，
  CIS 右目单应残差约 8 px，DVS master 重复帧波动约 2.6 px，且模态间棋盘轴向不一致。

此压缩包约 180 MB，仓库中由 **Git LFS** 管理。克隆后若只有指针文件，执行：

```bash
git lfs pull --include="flash_checkerboard/multipose_2026-12-29/source/*.zip"
```

> **物理尺寸警告：** 本次参数只适用于 **5×4 内角、实测方块边长 41 mm** 的这次显示与
> 缩放。换显示器、投影、分辨率、窗口比例或播放器时必须重新实测；非等比拉伸时
> 行、列间距要分别测量，并相应修改 `code/calibrate_multipose.py` 中的 `SQUARE_M`。

## 方法

1. 用 `cis/frames.csv`、`sync/clock_anchors.csv` 与 H5 相对时间戳，把公共窗口 CIS
   目标时刻映射到两路 DVS 时钟。
2. 对每个 40 ms CIS 目标区间累计每像素**绝对事件数**，做 `log1p` 与 1%–99%
   分位归一化，得到 320×320 事件积分图。
3. DVS 用 OpenCV `findChessboardCornersSB` 检测 20 个内角；CIS 用整帧与 ROI
   两套 SB 结果互补，亮屏偏紫素材用绿色通道，并拒绝单应残差 >3 px 的误检。
4. 每段选 3 个四路同时检出且质量最好的闪烁；固定姿态内先求平均，再把 DVS 角点
   序号整体反转 180°，使四路物点编号对应同一物理棋盘格坐标系。
5. 先用 OpenCV `calibrateCameraExtended` / `stereoCalibrateExtended` 做独立对照，
   再用 SciPy `least_squares` 做四相机联合重投影优化：
   - DVS：pinhole + 径向 `k1`（5 个几何姿态不足以稳定支撑更高阶项）
   - CIS：pinhole-radtan `k1,k2,p1,p2`，`k3=0`
   - 同时优化四路内参、畸变、相机间外参和每个姿态的棋盘位姿

## 最终参数

参考相机为 `cis_left` 的联合优化结果；YAML 中另转换到
`dvs_master` 参考，并给出两组可直接送入 `cv2.stereoRectify` 的双目参数。

| 相机 | 图像尺寸 | fx | fy | cx | cy | 畸变 |
|---|---|---:|---:|---:|---:|---|
| dvs_master | 320×320 | 345.64 | 342.18 | 157.62 | 144.48 | k1=-0.05229 |
| dvs_slave | 320×320 | 343.79 | 341.16 | 164.23 | 139.10 | k1=-0.01669 |
| cis_left | 1280×720 | 858.20 | 859.54 | 627.69 | 344.72 | k1=0.10015, k2=-0.19884, p1=-0.00192, p2=0.00360 |
| cis_right | 1280×720 | 855.90 | 857.11 | 613.46 | 396.44 | k1=0.07347, k2=-0.04357, p1=0.00868, p2=-0.00361 |

以 `dvs_master` 为参考，`X_dvs_master = R X_camera + t`：

| 相机 | 相对平移范数 | 平移向量 (m) |
|---|---:|---|
| dvs_slave | 138.01 mm | [0.137858, 0.001084, 0.006380] |
| cis_left | 22.14 mm | [-0.000024, 0.022101, 0.001376] |
| cis_right | 138.80 mm | [0.136554, 0.022863, 0.009822] |

## YAML 产物

- `results/four_camera_joint.yaml`
  - 四路内参、畸变、以 `dvs_master` 为参考的外参
  - 约定：`X_dvs_master = R @ X_camera + t_m`
- `results/dvs_stereo.yaml`
  - DVS 双目 `K_left/K_right`、`D_left/D_right`、OpenCV `stereoRectify` 输入 `R/T`
  - 约定：`X_right = R @ X_left + T_m`
- `results/cis_stereo.yaml`
  - CIS 双目同样的 OpenCV stereoRectify 约定

`four_camera_joint.yaml` 是本次四路联合标定的总结果；两份 stereo YAML 是从该联合
结果直接导出的成对实用视图，不是另一次独立标定。

## 最终产物

- `results/four_camera_joint.yaml`：四路总标定
- `results/dvs_stereo.yaml`、`results/cis_stereo.yaml`：两组双目标定
- `results/joint_constrained_attempt.json`：约束联合优化、参数不确定度、留一姿态验证
- `results/multipose_calibration_attempt.json`：单目、独立立体与无约束模型对照
- `results/curated_five_pose_inputs.npz`：筛选并平均后的四路角点
- `results/four_way_sb_and_rectification_overview.jpg`：四路同屏总览

总览图为 **4 列 × 2 排**：CIS left、CIS right、DVS master、DVS slave。上排为原始
四路图 + OpenCV-SB 网格 + 辅助线；下排为同一同步区间矫正后 + OpenCV-SB + 辅助线。
只使用 OpenCV 画线、圆圈、多边形和简短标签，不含额外的大段文字。

![四路 OpenCV-SB 与矫正前后对比](results/four_way_sb_and_rectification_overview.jpg)

## 本地复现

```bash
python -m pip install -r flash_checkerboard/multipose_2026-12-29/code/requirements.txt

unzip flash_checkerboard/multipose_2026-12-29/source/cis_dvs_5pose_usable_2026-12-29.zip -d /tmp/flash5

python flash_checkerboard/multipose_2026-12-29/code/run_pipeline.py \
  --sessions-root /tmp/flash5/cis_dvs \
  --work-root /tmp/flash5_work \
  --results-dir /tmp/flash5_results
```

脚本还会从干净五姿态压缩包重新生成三份 YAML、两份 JSON、NPZ 和四路总览图。
期望联合 RMS 为 `0.3486 px`，五段四路及矫正后 SB 检测均为 20/20。

## Colab 复现

打开：

[`notebooks/Flash棋盘格_五姿态联合标定_Colab.ipynb`](notebooks/Flash棋盘格_五姿态联合标定_Colab.ipynb)

按顺序运行即可：Notebook 会克隆仓库、只拉取本次 zip 的 LFS 对象、校验 SHA-256、
解压五段素材、运行 `code/run_pipeline.py`、显示联合结果和总览图并打包输出。
默认结果写到 `/content/flash5_results`；需要 Drive 时把配置单元中的 `USE_DRIVE`
改为 `True`。

## 已知边界

- 只有 5 个独立几何姿态；不要把同姿态重复闪烁当成新增视角。
- 没有覆盖传感器四角，边缘外推可信度有限；若以后提高精度要求，再补 5–10 个
  不同距离/大倾角、覆盖四边四角的姿态。
- 完整实验记录见
  [`docs/logs/2026-12-29-flash-checkerboard-five-pose-joint-calibration.md`](../../docs/logs/2026-12-29-flash-checkerboard-five-pose-joint-calibration.md)。
