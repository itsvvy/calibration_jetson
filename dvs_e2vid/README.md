# DVS 事件数据与 E2VID 重建

本目录归档 ASTRI 双目 DVS（2 × Prophesee GenX320 / EVT21）的棋盘格标定原始数据、H5、E2VID 权重，以及实验和正式处理 Notebook。

## 标定总体流程（DSEC 参考）

> 参考DSEC 标定流程：\
> 使用棋盘格和 Kalibr；\
> RGB 直接检测棋盘格角点；\
> 纯事件流先用 E2VID 从事件重建出“图像”；\
> 在 RGB 每帧曝光中点对应的时刻重建 DVS 图像；\
> 把 RGB 图像和重建图像一起送入 Kalibr，估计内参、畸变和相机间外参。

这条流程的核心是：**RGB 提供稳定的强度图像和角点；DVS 先用 E2VID 转成“类灰度图”，再在共同时间基准上把四路观测送入多相机标定。**

### 本仓库目前落地到哪里

| 环节 | 当前状态 |
|---|---|
| CIS 双目原有标定 | 已完成，见仓库上层 `calibration/` 与 `stereo_depth/` |
| DVS RAW → H5 | 已归档 H5，可直接送 `e2calib` |
| DVS 纯事件 → E2VID 类灰度图 | 已跑通并归档试验记录、正式 Notebook |
| DVS 棋盘格角点检测 | 试验中已验证 SB 对 E2VID 图有效 |
| 按 RGB 每帧曝光中点取 DVS 重建帧 | 方法已明确；当前正式 Notebook 先按固定 25 Hz 重建，尚未接入 RGB 曝光时间戳文件 |
| 四路内参、畸变、相机间外参联合优化 | 尚未在本目录完成；本目录不把“能检出角点”表述成“联合标定已经完成” |

> 2026-12 的本地试验另外评估过 OpenCV 5 `cv2.calibrateMultiviewExtended` 与 `findChessboardCornersSB`。OpenCV/Kalibr 是后续估计器的选择问题；E2VID 只负责解决纯事件图难以稳定检出棋盘格的前端问题。

## 硬件与数据

- 双目 DVS：Prophesee GenX320（EVT21），单目 320 × 320
- 双目 CIS：UVC side-by-side，2560 × 720 MJPEG @ 25 fps，左右目各 1280 × 720
- 当前事件录制目标：棋盘格完整内角 **5 × 4**
- 同步条件：没有硬件同步；试验阶段对同步作理想假设，后续需单独验证时间偏差

归档数据约 **1.4 GB**，全部由 Git LFS 管理。

| 文件 | 内容 |
|---|---|
| `data/raw/master.raw` | master DVS 原始 RAW，320 × 320，约 352 MB |
| `data/raw/slave.raw` | slave DVS 原始 RAW，320 × 320，约 392 MB |
| `data/h5/master.h5` | `e2calib` 直接读取的 master 事件，约 41,370,295 个事件，约 303 MB |
| `data/h5/slave.h5` | `e2calib` 直接读取的 slave 事件，约 46,671,104 个事件，约 339 MB |
| `models/E2VID_lightweight.pth.tar` | UZH-RPG 官方 E2VID lightweight 权重，约 41 MB |
| `checksums.sha256` | 上述五个大文件的 SHA-256 |

H5 数组格式：

- `x`：`uint16`，范围 0–319
- `y`：`uint16`，范围 0–319
- `p`：`uint8`，值为 0/1（`e2calib` 内部把 0 转成 −1）
- `t`：`int64`，单位 µs，单调递增
- master：`t = 0 … 75,529,993 µs`
- slave：`t = 0 … 75,535,820 µs`

权重来源：`uzh-rpg/e2calib` / `uzh-rpg/rpg_e2vid` 官方发布的 `E2VID_lightweight.pth.tar`。

## 目录

```text
dvs_e2vid/
├── README.md
├── checksums.sha256
├── data/
│   ├── raw/
│   │   ├── master.raw
│   │   └── slave.raw
│   └── h5/
│       ├── master.h5
│       └── slave.h5
├── models/
│   └── E2VID_lightweight.pth.tar
├── notebooks/
│   ├── experimental/
│   │   └── E2VID_DVS_棋盘格重建_实验记录.ipynb
│   └── production/
│       └── E2VID_DVS_正式处理.ipynb
└── previews/
    ├── master_e2vid_contact.jpg
    └── e2vid_detection_demo.jpg
```

## Notebook 说明

### 1. 试验性 Notebook

`notebooks/experimental/E2VID_DVS_棋盘格重建_实验记录.ipynb`

这是实际在 Colab T4 上运行的原始实验记录，包含环境兼容诊断、失败尝试、成功重建、角点检测和可视化输出。它用于追溯和复现实验，不应当作为日常生产入口；其中出现过的 `--use_fp16` 类型错误、权重未上传完整时的断言等都是已定位的中间过程。

### 2. 正式处理 Notebook

`notebooks/production/E2VID_DVS_正式处理.ipynb`

这是整理后的正式入口，只保留 5 个顺序代码单元：

1. **常用参数**：`WIDTH/HEIGHT`、`FREQ_HZ`、`UPSAMPLE_RATE`、`AUTO_HDR`、`GAMMA`、`CONTRAST`、`BRIGHTNESS`，每项有简短注释
2. **准备环境**：挂载 Drive、读取输入、克隆并安装 `e2calib`、校验官方权重
3. **批量重建**：每个 H5 独立运行官方 `offline_reconstruction.py`
4. **倒数第二格 — 预览**：生成并内嵌显示每路 12 帧联系表
5. **最后一格 — 保存**：打包完整帧、预览、日志和 `run_info.json` 到 Google Drive

### 在 Colab 运行正式版

1. 在 Google Drive 根目录建 `E2VID_Input/`。
2. 上传 `master.h5`、`slave.h5`、`E2VID_lightweight.pth.tar`。也可以上传包含 H5 的原始 zip；`.raw` 不需要上传，正式 Notebook 会自动跳过。
3. 在 Colab 打开 `E2VID_DVS_正式处理.ipynb`，选择 **T4 GPU**。
4. 从上到下运行，或直接“全部运行”。
5. 结果位于 `My Drive/E2VID_Output/<运行时间戳>/`：
   - `master_e2vid_frames.zip`、`slave_e2vid_frames.zip`：全部 320 × 320 PNG
   - `*_e2vid_preview.jpg`：联系表
   - `*.log`：每次官方重建的日志
   - `run_info.json`：超参数、帧数、首末时间戳、事件数、运行时间

默认正式参数：`320 × 320`、`25 Hz`、`upsample_rate=2`、`auto_hdr=True`、`gamma=1.5`、`contrast=1.0`、`brightness=0.0`、FP32。

## 本次重建与检测结果

运行环境为 Colab T4（实际环境 Python 3.13 / PyTorch 2.14），使用官方 `uzh-rpg/e2calib` commit `f35317a47809688ad140a67d50a23654c98612ea`。

- 每路输出 1888 帧，文件名时间戳为 0.04 s 至 75.52 s，间隔 40 ms，连续无缺帧
- E2VID 图已有明显的黑白块填充，不再只是 OpenEB 事件积分图的轮廓

`findChessboardCornersSB((5, 4), EXHAUSTIVE | ACCURACY | NORMALIZE_IMAGE)` 全量检查：

| 流 | 原始检出 | 检出率 | 最长连续漏检 | 剔除顺序翻转/跳变后 |
|---|---:|---:|---:|---:|
| master | 1726 / 1888 | 91.4% | 21 帧 | 1713 |
| slave | 1616 / 1888 | 85.6% | 42 帧 | 1582 |
| 两路同帧 | 1542 / 1888 | 81.7% | — | 1502（约 60 s） |

注意：

- SB 偶发把 180° 对应的角点编号顺序翻转；试验记录里 master 有 6 个相邻翻转边界、slave 有 17 个。正式送入标定前应按连续性筛选或规范化角点顺序。
- 上面的数字说明 **E2VID 已明显改善 DVS 棋盘格可检测性**；它们不是最终标定精度，也不替代四路联合标定的重投影误差评估。
- 本次环境复现了官方旧代码在退出时触发 `SIGSEGV(-11)` 的兼容问题。正式 Notebook 只有在返回码为 0 或 −11、且全部 PNG 数量/时间戳连续性校验通过时才接受结果。
- 当前正式参数是固定频率重建。若后续严格按照 DSEC 流程对齐 RGB，应把 RGB 每帧 `曝光中点` 换算到事件时间基准，再向 `e2calib` 提供对应时间戳列表进行重建；该时间戳对齐与联合优化尚未纳入本目录的正式流水线。

预览：

- `previews/master_e2vid_contact.jpg`：master 多个时刻的 E2VID 重建联系表
- `previews/e2vid_detection_demo.jpg`：48.04 s 左右两路同时检出的 20 个内角（5 × 4）

## 获取大文件与校验

仓库使用 Git LFS，普通克隆后执行：

```bash
git lfs install
git lfs pull
```

在本目录校验：

```bash
cd dvs_e2vid
shasum -a 256 -c checksums.sha256       # macOS
# Linux: sha256sum -c checksums.sha256
```

## 参考

- [uzh-rpg/e2calib](https://github.com/uzh-rpg/e2calib)
- [uzh-rpg/rpg_e2vid](https://github.com/uzh-rpg/rpg_e2vid)
- DSEC: *How to Calibrate Your Event Camera* / e2calib 标定流程
