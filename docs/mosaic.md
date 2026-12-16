# Mosaic 序列拆分

把 Siemens MR 以 **Mosaic 拼图**格式存储的 BOLD / DTI 序列，无损拆分为标准的**单层 DICOM**。

![确认序列](screenshots/2_review.png)

## 为什么需要

Siemens 的 BOLD、DTI 等 EPI 序列默认以 Mosaic 格式存储：每个时间点只存一个 DICOM 文件，该时间点的所有层面按网格拼在一张大图里。一个 240 个时间点 × 33 层的 BOLD 序列，在阅片软件里只显示 240 张“拼图”，无法逐层浏览，也不能与 T1 等结构像做定位线联动。

本功能把 Mosaic 还原成每层一张的标准 DICOM，并重算每一层的空间位置，结果可直接导入任意 PACS 或阅片软件。

## 特性

- **拆分前预览**：原始 Mosaic 与拆分后的单层并排显示，可拖动时间点和层面
- **像素无损**：直接切分原始像素矩阵，不插值、不改像素值；支持 JPEG / JPEG 2000 压缩的输入
- **空间位置重算**：依据 CSA 私有头重算每层 `ImagePositionPatient` 与 `SliceLocation`
- **可追溯**：新 UID 由原 UID 确定性派生（重复处理结果一致），并通过 `SourceImageSequence` 引用原图
- **保持检查完整**：可选把非 Mosaic 序列原样复制到输出目录

## 输出

默认输出到 `<原文件夹>_split`（导入压缩包时为 `<压缩包名>_split`）：

```
<输出目录>/
├─ <PatientID>/<检查日期>_<检查描述>/
│   ├─ S0010_ep2d_bold_moco_p2_UNMOSAIC/   ← 拆分后的序列
│   └─ S0002_t1_mprage_sag_p2_iso/         ← 原样复制的其他序列（可选）
├─ 处理报告_<时间>.html
├─ UID对照表_<时间>.csv
└─ 处理日志_<时间>.txt
```

「高级」选项：

| 选项 | 默认值 | 说明 |
|---|---|---|
| 图像编号方式 | 按时间点 | 按时间点：先排完第 1 个时间点的所有层；按层面：同一层的所有时间点连续 |
| 序列描述后缀 | `_UNMOSAIC` | 追加到新序列的 `SeriesDescription` 后 |
| 序列号偏移 | 0 | 新序列号 = 原序列号 + 偏移 |

## 命令行

```bash
DicomWorkbench.exe --cli <输入目录> [输出目录] [--order slice] [--no-copy]
```

输出目录省略时为 `<输入目录>_split`。退出码：`0` 成功，`1` 运行异常，`2` 参数错误，`3` 有错误或被取消。

## 工作原理

1. **识别**：`ImageType` 含 `MOSAIC`。层数取自私有标签 `(0019,100A)`，缺失时从 CSA 图像头 `(0029,1010)` 的 `NumberOfImagesInMosaic` 读取。
2. **切图**：网格边长 = ⌈√层数⌉，每块大小 = 大图尺寸 ÷ 网格边长，按行优先取前 N 块。
3. **空间位置**：Mosaic 的 `ImagePositionPatient` 指向整张大图左上角。先平移到第 1 层：

   ```
   P₀ = P_mosaic + c·Δr·(R−r)/2 + r·Δc·(C−c)/2
   ```

   `r`、`c` 为行、列方向向量，`R×C`、`r×c` 为大图与单层尺寸，`Δr`、`Δc` 为像素间距。第 k 层 `Pₖ = P₀ + n·SpacingBetweenSlices·k`，法向 `n` 取自 CSA 头 `SliceNormalVector`，缺失时用方向向量叉积。兼容 CSA1 与 CSA2（SV10）。
4. **写出**：生成新的 Series / SOP UID；`ImageType` 首项改为 `DERIVED` 并去掉 `MOSAIC`；删除 Mosaic 私有标签与失效的像素统计值；以 Explicit VR Little Endian 未压缩写出。

预览与输出使用同一套几何与切图逻辑。

## 验证

测试用合成数据逐像素比对拆分结果，并校验每层 `ImagePositionPatient`。用于真实数据前建议：

1. 核对拆分张数 = 时间点数 × 层数
2. 在阅片软件中与同检查的 T1 做定位线或 MPR 联动，层面位置应一致
3. 用 [dcm2niix](https://github.com/rordenlab/dcm2niix) 分别转换原始与拆分后的序列，比较 NIfTI 仿射矩阵与体素数据

## 限制

- 仅支持经典 Mosaic（Siemens VB / VD / VE）；XA 平台的 Enhanced MR 多帧 DICOM 不在范围内
- 输出为未压缩格式，体积通常大于原始数据
- 速度约每秒 180 张，主要耗时在写文件

Mosaic 几何与 CSA 头解析参考了 [NiBabel](https://github.com/nipy/nibabel) 与 [dcm2niix](https://github.com/rordenlab/dcm2niix) 的公开实现。
