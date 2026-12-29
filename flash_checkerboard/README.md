# 闪烁棋盘格四路标定（2026-12-29 正式结果）

本目录是主动闪烁棋盘格路线的正式归档。当前正式结果来自
[`multipose_2026-12-29/`](multipose_2026-12-29/README.md)：不使用 E2VID、不使用
Kalibr，以 **CIS/DVS 同步采集 → 40 ms 绝对事件积分 → OpenCV-SB → 四路联合优化**
完成内参、畸变和相机间外参标定。

> **当前状态：正式完成，按本项目低配模组与任务验收线判定通过。**
> 6 段原始素材保留 5 个有效姿态，第 6 段近距不合格录制已从最终素材包删除。
> 本轮完整流程在本地 CPU 执行，无 GPU；仓库同时保留本地源码与 Colab Notebook。

## 正式结果与指标

- 棋盘格：**5×4 内角 / 41 mm**；41 mm 只适用于 2026-12-29 这次显示与缩放。
- 有效几何姿态：**5 个**。每段内选 3 个高质量闪烁并求平均，重复闪烁不冒充独立姿态。
- 四路联合总体重投影 RMS：**0.349 px**。
- 留一姿态验证：**0.425–1.702 px**，最差仍低于 3 px。
- DVS 双目基线：**138.0 mm**（独立 DVS stereo 对照 138.4 mm）。
- CIS 双目基线：约 **136.8 mm**（独立 CIS stereo 对照 136.8 mm）。
- DVS 模组相对 CIS 左目偏移：约 **22.1 mm**。

| 相机 | 平均 RMS | 最差单姿态 RMS | 相对参考平移范数 |
|---|---:|---:|---:|
| dvs_master | 0.390 px | 0.637 px | 参考相机 |
| dvs_slave | 0.372 px | 0.660 px | 138.01 mm |
| cis_left | 0.285 px | 0.394 px | 22.14 mm（相对 dvs_master） |
| cis_right | 0.260 px | 0.322 px | 138.80 mm（相对 dvs_master） |

### 最终内参与畸变

DVS 采用 pinhole + 单径向 `k1`；CIS 采用 pinhole-radtan
`k1,k2,p1,p2`、`k3=0` / 固定。

| 相机 | 图像尺寸 | fx | fy | cx | cy | 畸变参数 |
|---|---|---:|---:|---:|---:|---|
| dvs_master | 320×320 | 345.64 | 342.18 | 157.62 | 144.48 | k1=-0.05229 |
| dvs_slave | 320×320 | 343.79 | 341.16 | 164.23 | 139.10 | k1=-0.01669 |
| cis_left | 1280×720 | 858.20 | 859.54 | 627.69 | 344.72 | k1=0.10015, k2=-0.19884, p1=-0.00192, p2=0.00360 |
| cis_right | 1280×720 | 855.90 | 857.11 | 613.46 | 396.44 | k1=0.07347, k2=-0.04357, p1=0.00868, p2=-0.00361 |

### 相对外参

以 `dvs_master` 为参考，约定 `X_dvs_master = R X_camera + t`：

| 相机 | 平移向量 `t` (m) | 备注 |
|---|---|---|
| dvs_slave | [0.137858, 0.001084, 0.006380] | DVS 双目基线 138.01 mm |
| cis_left | [-0.000024, 0.022101, 0.001376] | 距 DVS master 22.14 mm |
| cis_right | [0.136554, 0.022863, 0.009822] | CIS 双目与 DVS 模组几何自洽 |

完整旋转矩阵、两组 stereoRectify 参数和留一验证在
[`multipose_2026-12-29/results/`](multipose_2026-12-29/results) 中。

## 四路效果图

![四路 OpenCV-SB 与矫正前后对比](multipose_2026-12-29/results/four_way_sb_and_rectification_overview.jpg)

上图与本次正式参数对应，四列依次为 **CIS left、CIS right、DVS master、DVS slave**：

- 上排：同一同步时刻的原始四路图，叠加 OpenCV-SB 检测的 20 个内角网格和固定辅助线；
- 下排：使用上面的联合约束模型完成去畸变/双目立体校正后的四路图，再叠加 OpenCV-SB
  网格和同一组横纵辅助线；
- 四路原始图与矫正后均检出 20/20 个内角；下排棋盘格没有翻转、局部鼓包或明显过矫正。

## 正式产物

- 新素材包：[`source/cis_dvs_5pose_usable_2026-12-29.zip`](multipose_2026-12-29/source/cis_dvs_5pose_usable_2026-12-29.zip)
  - 仅含 5 个有效录制目录，第 6 段 `2026-12-29_12-13-32` 已删除；
  - Git LFS 管理，SHA-256
    `5e0b718dfb4225c3d42362c6ae207bb6d9d0dd8daf3a58d3000352aa0a1bd268`。
- 四路总结果：[`four_camera_joint.yaml`](multipose_2026-12-29/results/four_camera_joint.yaml)
- DVS 双目：[`dvs_stereo.yaml`](multipose_2026-12-29/results/dvs_stereo.yaml)
- CIS 双目：[`cis_stereo.yaml`](multipose_2026-12-29/results/cis_stereo.yaml)
- 优化与验证 JSON：
  [`joint_constrained_attempt.json`](multipose_2026-12-29/results/joint_constrained_attempt.json)、
  [`multipose_calibration_attempt.json`](multipose_2026-12-29/results/multipose_calibration_attempt.json)
- 四路角点：[`curated_five_pose_inputs.npz`](multipose_2026-12-29/results/curated_five_pose_inputs.npz)
- 本地源码：[`multipose_2026-12-29/code/`](multipose_2026-12-29/code)
- Colab：
  [`Flash棋盘格_五姿态联合标定_Colab.ipynb`](multipose_2026-12-29/notebooks/Flash棋盘格_五姿态联合标定_Colab.ipynb)
- 完整实验记录：
  [`docs/logs/2026-12-29-flash-checkerboard-five-pose-joint-calibration.md`](../docs/logs/2026-12-29-flash-checkerboard-five-pose-joint-calibration.md)

本地复核入口：

```bash
python -m pip install -r flash_checkerboard/multipose_2026-12-29/code/requirements.txt
unzip flash_checkerboard/multipose_2026-12-29/source/cis_dvs_5pose_usable_2026-12-29.zip -d /tmp/flash5
python flash_checkerboard/multipose_2026-12-29/code/run_pipeline.py \
  --sessions-root /tmp/flash5/cis_dvs \
  --work-root /tmp/flash5_work \
  --results-dir /tmp/flash5_results
```

从干净五姿态压缩包重跑，联合 RMS 精确复现 `0.348605569... px`，三份 YAML、JSON、
NPZ 与四路总览图均会重新生成。

## 验收与边界

按当前任务验收线（无 3 px 级重投影错误、无几十厘米级基线错误、无明显翻转或过矫正），
该结果**通过且可用于当前任务**。

保留说明而非不合格项：

- 只有 5 个独立姿态，棋盘格主要覆盖画面中部；
- 传感器四角未观测，边缘畸变外推不应作为高置信度高阶参数；
- DVS 高阶 `k2/tangential` 在 5 姿态下不稳定，因此正式 YAML 采用更稳的单径向 `k1`；
- 若未来提高任务精度要求，再补 5–10 个覆盖四边、四角与更大倾角的姿态即可。

> **换屏幕尺寸警告：** 视频/压缩包不携带绝对物理尺寸。本次正式结果只对应
> **41 mm**；2026-12-28 历史小样只对应当时的 **30 mm**。换显示器、投影、缩放或
> 播放器后必须重测方块边长，非等比拉伸时还要分别测量行列间距。

---

## 历史记录：2026-12-28 单姿态连通性小样

以下内容是路线验证阶段，不是正式标定结果。它证明了“事件积分 + OpenCV-SB”前端
在主动闪烁模式下可行，并解释了为什么后续切换到多姿态四路联合标定。

### 历史阶段结论

- 2026-12-28 素材为 4.9 s、136 帧 CIS，单固定姿态，当时屏幕实测方块边长 30 mm。
- 每 40 ms 累计绝对事件数并做 `log1p` + 1%–99% 归一化后，DVS master/slave
  均可 25/25 检出 20 个内角；同批时刻 E2VID/HyperE2VID 连续重建均 0/25。
- 官方 Kalibr 内置经典检测器在该事件积分图上是 0 帧；按 SB 角点重绘棋盘虽可数值运行，
  但属于循环验证且只有单姿态，内参/畸变/1.285 m 基线明显失真。
- 因此该小样只能证明前端与流程可行性，不能用于标定；它直接推动了后来
  2026-12-29 五姿态正式采集。

历史实验记录：
[`docs/logs/2026-12-28-flash-checkerboard-event-integration-smoke.md`](../docs/logs/2026-12-28-flash-checkerboard-event-integration-smoke.md)。
历史 Notebook：
[`Flash棋盘格_事件积分OpenCV连通测试.ipynb`](notebooks/Flash棋盘格_事件积分OpenCV连通测试.ipynb)。

### 历史小样预览

2026-12-28 单姿态的实际事件积分图：

![历史单姿态 DVS 绝对事件数积分图](results/sb_preview/featured_integrated_pair.jpg)

对应的历史 OpenCV-SB 角点结果：

![历史单姿态 OpenCV-SB 角点叠加](results/sb_preview/featured_sb_overlay_pair.jpg)

历史全量检查与重建对照：

- [master 25 帧 SB 检查](results/sb_preview/sb_all25_master.jpg)
- [slave 25 帧 SB 检查](results/sb_preview/sb_all25_slave.jpg)
- [E2VID on-phase](results/reconstruction_comparison/master_e2vid_onphase.jpg)
- [HyperE2VID raw](results/reconstruction_comparison/master_hyper_raw_onphase.jpg)
- [HyperE2VID CLAHE](results/reconstruction_comparison/master_hyper_clahe_onphase.jpg)

历史目录中的 `source/2026-12-28_19-05-13.zip`、`output_video_60.avi`、旧代码与
诊断结果继续保留，只用于追溯，不是当前正式输入。
