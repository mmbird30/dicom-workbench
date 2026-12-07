<div align="center">

<img src="dicom_workbench/assets/app@2x.png" width="96" alt="DICOM Workbench">

# DICOM Workbench

面向临床与科研人员的 **DICOM 影像处理工具集**：双击安装，拖入文件夹即可处理，无需 Python 或命令行。

![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D6)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![Qt](https://img.shields.io/badge/GUI-PySide6%20(Qt%206)-41CD52)
![DICOM](https://img.shields.io/badge/DICOM-pydicom%203-8300D8)

[功能](#功能) · [下载](#下载) · [使用](#使用) · [技术栈](#技术栈) · [开发](#开发) · [新增功能](#新增功能)

</div>

![首页](docs/screenshots/0_home.png)

## 功能

| 功能 | 说明 |
|---|---|
| [Mosaic 序列拆分](#mosaic-序列拆分) | 把 Siemens BOLD / DTI 的 Mosaic 拼图无损拆分为标准单层 DICOM，重算层面位置 |
| [重新生成 UID](#重新生成-uid) | 为整个检查生成新的 Study / Series / SOP UID，可作为新检查重新导入 PACS 或上传平台 |

所有功能共用同一套流程：**选择数据 → 确认 → 处理 → 完成**。原始数据只读，输出到新文件夹；每次处理都生成 `处理报告_*.html`、`UID对照表_*.csv`、`处理日志_*.txt`，可追溯、可存档。

## Mosaic 序列拆分

![确认序列](docs/screenshots/2_review.png)

### 为什么需要它

Siemens 的 BOLD、DTI 等 EPI 序列默认以 Mosaic 格式存储：**每个时间点只存一个 DICOM 文件，这个时间点的所有层面按网格拼在一张大图里**。一个 240 个时间点 × 33 层的 BOLD 序列，在阅片软件里只显示 240 张“拼图”，无法逐层浏览，也不能和 T1 等结构像做定位线联动。GE、Philips 等厂商则是每层一张，同样的数据会导出成 7,920 张单层图。

本工具把 Mosaic 还原成每层一张的标准 DICOM，并重新计算每一层的空间位置，拆分后的数据可以直接导入任意 PACS 或阅片软件。

### 特性

- **拖入即用**：把检查文件夹拖进窗口（或拖到 exe 图标上），自动递归扫描并识别其中的 Mosaic 序列
- **拆分前预览**：原始 Mosaic 与拆分后的单层并排显示，可拖动时间点和层面，当前层在拼图上高亮
- **像素无损**：直接切分原始像素矩阵，不做插值、不改像素值；支持 JPEG / JPEG 2000 压缩的输入
- **空间位置重算**：根据 Siemens CSA 私有头重算每层的 `ImagePositionPatient` 与 `SliceLocation`，定位线、MPR 联动都能对上
- **可追溯**：新 UID 由原 UID 确定性派生（重复处理结果一致），每张图通过 `SourceImageSequence` 引用原始 Mosaic；每次处理生成：
  - `处理报告_*.html`：处理参数、序列明细与错误，可打印存档
  - `UID对照表_*.csv`：逐张记录原 UID 与新 UID 的对应关系，Excel 可直接打开
  - `处理日志_*.txt`：完整运行记录
- **保持检查完整**：可选择把非 Mosaic 序列原样复制到输出目录，便于整体导入
- **安全**：原始数据只读；输出目录不能位于输入目录内；处理可随时取消，已完成部分保留
- **命令行模式**：支持无界面批处理，便于脚本集成

| 选择数据 | 拆分处理 | 完成 |
|:---:|:---:|:---:|
| ![](docs/screenshots/1_select.png) | ![](docs/screenshots/3_process.png) | ![](docs/screenshots/4_done.png) |

## 重新生成 UID

把同一份检查以「新检查」的身份重新导入 PACS 或上传平台时，需要换掉其中的 UID，否则会被当成重复数据合并或拒收。

- **层级关系不变**：同一个旧 UID 在整批文件中始终映射到同一个新 UID，同一检查、同一序列内的图像仍然归在一起
- **内部引用同步**：序列内嵌套的 `ReferencedSOPInstanceUID` 一并替换，文件头 `MediaStorageSOPInstanceUID` 与 `SOPInstanceUID` 保持一致
- **只改 UID**：像素、患者信息与其它字段不变；不依赖文件扩展名，没有后缀的 DICOM 也能识别
- **每次都是新检查**：新 UID 随机生成，同一份数据处理两次会得到两个不同的新检查
- **可选打包**：在输出文件夹旁生成同名 `.zip`，只含改写后的 DICOM，便于发送

输出保持原文件夹的目录结构，默认位置为 `<原文件夹>_newuid`。`FrameOfReferenceUID` 不变；DICOMDIR 引用的是旧 UID，不会复制到输出中。

| 确认 | 完成 |
|:---:|:---:|
| ![](docs/screenshots/6_uid_review.png) | ![](docs/screenshots/7_uid_done.png) |

## 下载

在 [Releases](https://github.com/mmbird30/dicom-workbench/releases) 页面下载，三种形式内容相同，按需选择：

| 形式 | 文件 | 说明 |
|---|---|---|
| 安装包（推荐） | `DicomWorkbench_Setup_<版本>.exe` | 约 30 MB。中文安装向导，可只为当前用户安装（无需管理员权限），带开始菜单、桌面快捷方式和卸载 |
| 便携版 | `DicomWorkbench_portable.exe` | 约 42 MB 单文件，免安装。每次启动需几秒解压到临时目录 |
| 目录版 | `DicomWorkbench/` 文件夹 | 解压后运行其中的 `DicomWorkbench.exe` |

系统要求：Windows 10 / 11，64 位。已安装 v1「Mosaic 序列拆分工具」的电脑，直接运行新安装包即可覆盖升级。

## 使用

### 图形界面

1. 打开程序，在首页选择要用的功能
2. 把一个检查的文件夹拖进窗口，或点击「选择文件夹」
3. 在「确认」页勾选要拆分的 Mosaic 序列，在右侧预览中确认拆分效果；输出位置默认为 `<原文件夹>_split`
4. 点击「开始拆分」，完成后可直接打开输出文件夹或查看处理报告

输出目录结构：

```
<输出目录>/
├─ <PatientID>/<检查日期>_<检查描述>/
│   ├─ S0010_ep2d_bold_moco_p2_UNMOSAIC/   ← 拆分后的序列
│   │   ├─ IM000001.dcm
│   │   └─ ...
│   └─ S0002_t1_mprage_sag_p2_iso/         ← 原样复制的其他序列（可选）
├─ 处理报告_20261119_214602.html
├─ UID对照表_20261119_214602.csv
└─ 处理日志_20261119_214602.txt
```

「高级」选项中可以设置：

| 选项 | 默认值 | 说明 |
|---|---|---|
| 图像编号方式 | 按时间点 | 按时间点：先排完第 1 个时间点的所有层，再排第 2 个；按层面：同一层的所有时间点连续 |
| 序列描述后缀 | `_UNMOSAIC` | 追加到新序列的 `SeriesDescription` 后，便于区分 |
| 序列号偏移 | 0 | 新序列号 = 原序列号 + 偏移，用于避免与原序列冲突 |

### 命令行（Mosaic 拆分）

```bash
DicomWorkbench.exe --cli <输入目录> [输出目录] [--order slice] [--no-copy]
```

| 参数 | 说明 |
|---|---|
| `输入目录` | 检查文件夹，递归扫描 |
| `输出目录` | 省略时为 `<输入目录>_split` |
| `--order slice` | 按层面编号（默认按时间点） |
| `--no-copy` | 不复制非 Mosaic 序列 |

退出码：`0` 成功，`1` 运行异常，`2` 参数错误，`3` 有错误或被取消。

## 工作原理

```
           一个时间点 = 一个 DICOM 文件                       拆分后
  ┌────┬────┬────┬────┬────┬────┐
  │ 1  │ 2  │ 3  │ 4  │ 5  │ 6  │                ┌────┐
  ├────┼────┼────┼────┼────┼────┤                │ 1  │ IM000001.dcm
  │ 7  │ 8  │ 9  │ …  │    │    │      ──▶       ├────┤
  ├────┼────┼────┼────┼────┼────┤                │ 2  │ IM000002.dcm
  │ …  │    │    │ 31 │ 32 │ 33 │                ├────┤
  ├────┼────┼────┼────┼────┼────┤                │ …  │
  │    │    │    │    │    │    │ ← 空格          └────┘
  └────┴────┴────┴────┴────┴────┘
     384×384 大图，6×6 网格，每格 64×64          每层一张，64×64
```

1. **识别**：`ImageType` 包含 `MOSAIC`。层数取自私有标签 `(0019,100A)`，没有时从 CSA 图像头 `(0029,1010)` 的 `NumberOfImagesInMosaic` 读取。
2. **切图**：网格边长 = ⌈√层数⌉，每块大小 = 大图尺寸 ÷ 网格边长。按行优先顺序取出前 N 块，末尾的空格丢弃。这一步只是 numpy 数组切片，像素值原样保留。
3. **空间位置**：Mosaic 头里的 `ImagePositionPatient` 指向整张大图的左上角，不是任何一层的真实位置。工具先把它平移到第 1 层的左上角：

   ```
   P₀ = P_mosaic + c·Δr·(R−r)/2 + r·Δc·(C−c)/2
   ```

   其中 `r`、`c` 为 `ImageOrientationPatient` 的行、列方向向量，`R×C` 与 `r×c` 分别为大图和单层的尺寸，`Δr`、`Δc` 为像素间距。之后沿层法向 `n` 推算第 k 层：`Pₖ = P₀ + n·SpacingBetweenSlices·k`。法向取自 CSA 头 `SliceNormalVector`（决定层面排列方向），缺失时用两个方向向量的叉积。CSA 头的解析兼容 CSA1 与 CSA2（SV10）两种格式。
4. **写出**：每层生成新的 SOP Instance UID 与 Series Instance UID，由原 UID、层号确定性派生；`ImageType` 首项改为 `DERIVED`、去掉 `MOSAIC`；删除 Mosaic 相关私有标签和已失效的像素统计值；补充 `InStackPositionNumber`、`TemporalPositionIdentifier` 等字段，以未压缩的 Explicit VR Little Endian 写出。

拆分前的预览使用同一套几何计算和切图逻辑，预览中看到的单层与最终输出的像素一致（预览图只为显示做了自动窗宽窗位）。

## 技术栈

| 层 | 技术 | 用途 |
|---|---|---|
| 语言 | Python 3.10+（发布版基于 3.12） | |
| DICOM 读写 | [pydicom](https://github.com/pydicom/pydicom) 3 | 读取、修改、写出 DICOM 数据集 |
| 压缩数据解码 | [pylibjpeg](https://github.com/pydicom/pylibjpeg) + libjpeg / openjpeg 插件 | 解码 JPEG、JPEG-LS、JPEG 2000 压缩的输入 |
| 像素处理 | [NumPy](https://numpy.org/) | 切图、几何计算、预览图灰度映射 |
| 图形界面 | [PySide6](https://doc.qt.io/qtforpython-6/)（Qt 6） | 四步向导界面；QSS 主题；QThread 后台扫描与处理，不阻塞界面 |
| 打包 | [PyInstaller](https://pyinstaller.org/) 6 | 生成目录版与单文件便携版 exe |
| 安装包 | [Inno Setup](https://jrsoftware.org/isinfo.php) 6 | 生成中文安装向导 |
| 图标 | [Pillow](https://python-pillow.org/) | 由脚本生成多尺寸 ICO / PNG |
| 测试 | [pytest](https://pytest.org/) | 用合成的 Siemens Mosaic 数据验证像素与空间位置 |

各功能的处理逻辑（`processor.py`）不依赖界面，可以单独作为库使用：

```python
from dicom_workbench.core import scan
from dicom_workbench.tools.mosaic.processor import Options, Processor

result = scan("D:/data/Subject_05S007_V11")
uids = [s.series_uid for s in result.mosaic_series]
Processor(result, uids, "D:/data/Subject_05S007_V11_split", Options()).run()
```

## 项目结构

```
dicom-workbench/
├─ main.py                    程序入口
├─ dicom_workbench/
│  ├─ core/                   公共的非界面逻辑
│  │  ├─ scanner.py             目录扫描与序列分组（含 Mosaic 识别）
│  │  ├─ job.py                 处理任务基类：进度、取消、日志、报告落盘
│  │  ├─ report.py              HTML 报告骨架与 CSV 对照表
│  │  ├─ csa.py                 Siemens CSA 私有头解析（CSA1 / CSA2）
│  │  └─ mosaic.py              Mosaic 识别、切图、层面几何
│  ├─ tools/                  各功能，互不依赖
│  │  ├─ mosaic/                Mosaic 序列拆分
│  │  │  ├─ processor.py          拆分 / 复制
│  │  │  ├─ report.py             报告内容
│  │  │  ├─ preview.py            预览图生成
│  │  │  └─ ui.py                 确认页 + TOOL 描述
│  │  └─ uid_remap/             重新生成 UID
│  │     ├─ processor.py
│  │     ├─ report.py
│  │     └─ ui.py
│  ├─ gui/                    公共界面
│  │  ├─ app.py                 启动、命令行模式
│  │  ├─ main_window.py         主窗口、顶栏、关于、流程跳转
│  │  ├─ pages.py               首页、选择数据、确认页骨架、处理、完成
│  │  ├─ registry.py            功能列表
│  │  ├─ tool.py                功能描述（Tool）
│  │  ├─ widgets.py             自绘控件（步骤条、图像视图等）
│  │  ├─ workers.py             后台线程
│  │  └─ theme.py               配色与样式表
│  └─ assets/                 图标（由 tools/make_icon.py 生成）
├─ tests/
│  ├─ synth.py                合成 Siemens Mosaic 数据生成器
│  ├─ test_mosaic.py
│  └─ test_uid_remap.py
├─ tools/
│  ├─ make_icon.py            生成图标
│  └─ screenshot.py           自动走完所有功能并截图（兼作界面冒烟测试）
├─ installer/                 安装向导语言文件
├─ installer.iss              Inno Setup 脚本
├─ DicomWorkbench.spec        PyInstaller 配置
└─ build.ps1                  一键构建脚本
```

## 开发

```bash
git clone https://github.com/mmbird30/dicom-workbench.git
cd dicom-workbench
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
```

```bash
.venv\Scripts\python main.py                                          # 运行
.venv\Scripts\python -m pytest -q tests                               # 测试
.venv\Scripts\python tests\synth.py demo_data 40                      # 生成演示数据（40 个时间点）
.venv\Scripts\python tools\screenshot.py docs\screenshots             # 自动走完流程并截图
```

没有真实的 Siemens 数据时，可以用 `tests/synth.py` 生成合成检查：包含 Mosaic 格式的 BOLD 序列（带真实的 CSA 头和斜切几何）以及普通序列，用于开发和演示。

### 构建

```bash
powershell -ExecutionPolicy Bypass -File build.ps1
```

依次执行：运行测试 → PyInstaller 打包目录版和便携版 → Inno Setup 生成安装包。产物在 `dist/` 下。

- 未安装 [Inno Setup 6](https://jrsoftware.org/isdl.php) 时跳过安装包，可用 `winget install JRSoftware.InnoSetup --scope user` 安装
- 安装向导的简体中文语言文件随项目放在 `installer/ChineseSimplified.isl`，不依赖本机 Inno Setup 是否自带
- 版本号在 `dicom_workbench/__init__.py` 的 `VERSION` 中修改，构建脚本和安装包会自动读取

### 新增功能

以「XXX」为例，三步即可在首页多一张卡片：

1. 新建 `dicom_workbench/tools/xxx/processor.py`：继承 `core.job.Job`，实现 `count_units`（进度总量）、`process`（逐个文件处理，调用 `self.tick()` / `self.check_cancel()` / `self.log()`）、`summary`、`write_reports`；结果类继承 `core.job.JobResult`，实现 `stat_cards`。这一层不依赖界面，先写测试（参考 `tests/test_uid_remap.py`）
2. 新建 `tools/xxx/ui.py`：继承 `gui.pages.ReviewBase` 做确认页（往 `self.body` 加内容、往 `self.opts_row` 加选项、实现 `job_factory`），并定义 `TOOL = Tool(...)`
3. 在 `gui/registry.py` 的 `TOOLS` 里加一行

扫描、后台线程、进度条、取消、完成页、报告骨架、日志都由公共层提供。

## 验证（Mosaic 拆分）

测试使用合成数据，逐像素比对拆分结果与已知的真值体积，并校验每层的 `ImagePositionPatient`。用于真实数据前，建议再做以下核对：

1. 拆分张数 = 时间点数 × 层数
2. 在阅片软件中与同一检查的 T1 结构像做定位线或 MPR 联动，层面位置应一致
3. 用 [dcm2niix](https://github.com/rordenlab/dcm2niix) 分别转换原始 Mosaic 序列和拆分后的序列，比较两者 NIfTI 的仿射矩阵和体素数据

## 限制（Mosaic 拆分）

- 仅支持经典 Mosaic 格式（Siemens VB / VD / VE 平台）。XA 平台导出的 Enhanced MR（多帧 DICOM）不是 Mosaic，不在本工具范围内
- 输出为未压缩格式，体积通常大于压缩的原始数据
- 处理速度约每秒 180 张（240 × 36 的 BOLD 约 1 分钟），主要耗时在写文件
- 目前只提供 Windows 版本；核心逻辑是纯 Python，可在其他平台上从源码运行

## 免责声明

本工具用于科研数据整理与阅片辅助，**不是医疗器械**，不应作为临床诊断的唯一依据。用于临床相关场景前，请按上文「验证」部分在你的数据上自行核对。

## 致谢

Mosaic 几何与 CSA 头的解析参考了 [NiBabel](https://github.com/nipy/nibabel) 与 [dcm2niix](https://github.com/rordenlab/dcm2niix) 的公开实现。

## 许可证

见 [LICENSE](LICENSE)。

---

<div align="center">由 <b>HOLAcare</b> 开发</div>
