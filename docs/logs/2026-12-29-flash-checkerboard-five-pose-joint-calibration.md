# 2026-12-29 闪烁棋盘格五姿态四路联合标定

## 输入与运行环境

- 原始上传：`cis_dvs.zip`，SHA-256
  `2df842ae21fec22bb9a762dfd89ed253f25b1f64e4f115d2aa967eb497d296a7`
- 设备：双目 GenX320 DVS（320×320）+ 双目 UVC CIS（左右各 1280×720）
- 标定靶：5×4 内角，本轮实际方块边长 **41 mm**
- 运行环境：本轮完整流程在**本地 macOS**执行（CPU）：Python 3.9、
  OpenCV 5.1、NumPy 2.0、h5py、SciPy、Pillow、PyYAML；没有运行 E2VID、
  HyperE2VID 或 Kalibr，也没有在 Colab 重跑。仓库新增 Colab Notebook 供复现。

## 素材筛选

原压缩包含 6 段同步录制，每段约 3.3–3.6 s、约 100 帧 CIS。每段都完成了时钟映射、
每 40 ms 绝对事件数积分、CIS/DVS OpenCV-SB 检测。

第 6 段 `2026-12-29_12-13-32` 保留原始来源但不参与标定，并从最终素材包剔除：

- 棋盘格贴近画面下缘，透视与镜头边缘畸变明显；
- CIS 右目有效检测的平面单应残差约 8 px；
- DVS master 重复帧角点波动约 2.57 px；
- CIS 与 DVS 的棋盘轴向不一致，纳入后 CIS 右目焦距漂至 1700 px 以上，
  联合重投影恶化到数像素。

前 5 段每段取 3 个四路同时检出的最好闪烁，按固定姿态求平均。这样得到
**5 个独立几何观测量**，而不是 15 个虚假视角。

5 段收录：

| 录制目录 | 选中公共窗口局部序号 | 对应 CIS 帧 |
|---|---|---|
| 2026-12-29_11-13-34 | 7, 32, 37 | 20, 45, 50 |
| 2026-12-29_11-14-37 | 37, 2, 52 | 50, 15, 65 |
| 2026-12-29_11-17-25 | 7, 77, 57 | 20, 90, 70 |
| 2026-12-29_11-18-40 | 41, 31, 61 | 53, 43, 73 |
| 2026-12-29_12-12-58 | 63, 1, 58 | 76, 14, 71 |

## 前端细节

- CIS 品红高亮屏在普通灰度下易饱和；最终检测采用绿色通道，并组合整帧与 ROI
  的 `findChessboardCornersSB` 结果。ROI 单应残差 >3 px 的检出拒绝。
- DVS 事件图按 CIS 目标时刻前的 40 ms 区间累计绝对事件数，再 `log1p`、
  1%–99% 分位归一化。原图 SB 失败时依次尝试轻微高斯模糊。
- 前 5 段 DVS-SB 的 20 个角点序号相对 CIS 恰好整体差 180°；
  联合物点前反转 DVS 角点顺序。两者单应行列式符号一致，没有镜像翻转。
- 单独用 `cv2.calibrateCameraExtended` 与 `cv2.stereoCalibrateExtended` 做对照，
  再运行自定义四相机联合光束法平差。

## 模型选择

对 DVS 同时试过四系数 `radtan(k1,k2,p1,p2)` 与单径向 `k1`：

- 四路无约束模型总体 RMS 0.337 px；
- 约束模型（DVS 仅 `k1`，CIS `k1,k2,p1,p2,k3=0`）总体 RMS 0.349 px；
- 两者只差 0.012 px，但 DVS 四系数模型让 master/slave 的 `k2` 变成约
  -0.40/+0.46，且留一重训时仍保持相反符号；
- 有效棋盘角点只覆盖归一化像半径约 0.40–0.45，高阶项在覆盖不足时存在明显权衡。

因此最终 YAML 采用更保守的约束模型。DVS `k1` 在 master/slave 上为
-0.0523/-0.0167，方向一致。

## 最终结果

四路联合（5 姿态）：

- 总体角点二维重投影 RMS：**0.3486 px**
- DVS master：平均 0.390 px，姿态范围 0.268–0.637 px
- DVS slave：平均 0.372 px，姿态范围 0.259–0.660 px
- CIS left：平均 0.285 px，姿态范围 0.217–0.394 px
- CIS right：平均 0.260 px，姿态范围 0.212–0.322 px

最终内参/畸变：

| 相机 | fx | fy | cx | cy | 畸变系数 |
|---|---:|---:|---:|---:|---|
| dvs_master | 345.64 | 342.18 | 157.62 | 144.48 | k1=-0.05229 |
| dvs_slave | 343.79 | 341.16 | 164.23 | 139.10 | k1=-0.01669 |
| cis_left | 858.20 | 859.54 | 627.69 | 344.72 | k1=0.10015, k2=-0.19884, p1=-0.00192, p2=0.00360 |
| cis_right | 855.90 | 857.11 | 613.46 | 396.44 | k1=0.07347, k2=-0.04357, p1=0.00868, p2=-0.00361 |

以 `dvs_master` 为参考，`X_dvs_master = R X_camera + t`：

- DVS slave：基线 138.01 mm，`t=[0.137858, 0.001084, 0.006380] m`
- CIS left：`t=[-0.000024, 0.022101, 0.001376] m`，距 DVS master 22.14 mm
- CIS right：`t=[0.136554, 0.022863, 0.009822] m`，距 DVS master 138.80 mm

独立双目对照：

- DVS stereo RMS 0.357 px，基线 138.42 mm；与联合约束模型的 138.01 mm 相差
  0.41 mm。
- CIS stereo RMS 0.271 px，基线 136.78 mm；与联合模型一致。

留一姿态验证：

- 留出姿态 RMS 分别为 1.702 / 0.515 / 0.618 / 0.580 / 0.425 px；
- 最差是最近距离的第 1 段，说明近距离端外推余量较小，但仍低于 3 px；
- 去掉第 1 段重训时，DVS 两路平移变化约 6.7–7.9 mm，旋转变化 <1°；
  其余折通常为亚毫米到数毫米。

## 验收判断

本轮相机模组本身不是高配，任务也不追求亚像素级计量标定。按实际验收线：
重投影没有 3 px 级错误、两对双目及 CIS/DVS 相对距离没有几十厘米级错误、
图像没有翻转或明显鼓包。结果满足这些条件，因此记为：

**通过：可用于当前任务的实验/工程实用标定。**

保留意见而非不合格项：

- 传感器四角无棋盘覆盖，边缘畸变属于外推；
- 仅 5 个几何姿态，未来提高精度要求时建议再补 5–10 个不同距离和大倾角姿态；
- 41 mm 只适用于当次显示与缩放，换屏幕必须重测。

## 可视化与仓库产物

- `flash_checkerboard/multipose_2026-12-29/source/cis_dvs_5pose_usable_2026-12-29.zip`
  - 仅保留 5 个合格姿态，包含原始 raw/h5/CIS/IMU/sync
  - SHA-256：`5e0b718dfb4225c3d42362c6ae207bb6d9d0dd8daf3a58d3000352aa0a1bd268`
  - Git LFS 管理
- `results/four_camera_joint.yaml`：四路内参、畸变、以 DVS master 为参考的外参
- `results/dvs_stereo.yaml`、`results/cis_stereo.yaml`：OpenCV stereoRectify 参数
- `results/joint_constrained_attempt.json`：约束模型、不确定度、留一验证
- `results/multipose_calibration_attempt.json`：独立模型/全 radtan 对照
- `results/curated_five_pose_inputs.npz`：最终四路角点
- `results/four_way_sb_and_rectification_overview.jpg`：4×2 四路参考图
  - 四列：CIS left、CIS right、DVS master、DVS slave
  - 上排：同同步区间原图 + OpenCV-SB + 横纵辅助线
  - 下排：矫正后 + OpenCV-SB + 横纵辅助线；四路矫正后仍均 20/20

## 复现验证

从仓库新 zip 在干净临时目录解压后，仅保留 5 个 session，执行
`code/run_pipeline.py` 完整重跑。输出：

- 5 段四路综合筛选成功；
- 联合 RMS 精确复现 `0.348605569... px`；
- 5 个留一姿态结果复现；
- 三份 YAML 和四路总览图重新生成；
- 原始图与矫正后四路 OpenCV-SB 均为 20/20；
- 临时结果与仓库归档结果一致。

Colab 入口：
`flash_checkerboard/multipose_2026-12-29/notebooks/Flash棋盘格_五姿态联合标定_Colab.ipynb`。
