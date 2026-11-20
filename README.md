# Mosaic 序列拆分工具

把 Siemens MR 设备以 **Mosaic 拼图**方式导出的 BOLD / DTI 等序列，无损拆分为标准的**单层 DICOM**，便于在任意阅片软件中逐层浏览。

Siemens 的 BOLD 序列每个时间点只存一张 DICOM，大图里按网格拼着这个时间点的全部层面。比如 240 个时间点 × 36 层，只显示 240 张。拆分后变成 8640 张单层图，和 GE 等厂商的导出形式一致。

![确认序列](docs/screenshots/2_review.png)

## 功能

- **拖入即用**：把检查文件夹拖进窗口（或拖到 exe 图标上），自动递归扫描并识别 Mosaic 序列
- **拆分前预览**：并排显示原始 Mosaic 和拆分后的单层，可拖动时间点和层面，当前层在拼图上高亮
- **无损拆分**：像素数据原样保留，不做插值；支持 JPEG / JPEG2000 压缩的原始数据
- **空间位置重算**：基于 CSA 头 `SliceNormalVector` 重新计算每层的 `ImagePositionPatient` 和 `SliceLocation`，定位线和多序列联动都能对上
- **可追溯**：新 UID 由原 UID 确定性派生（重复处理结果一致），每张图通过 `SourceImageSequence` 引用原始 Mosaic；每次处理生成：
  - `处理报告_*.html`：处理参数、序列明细、错误，可打印存档
  - `UID对照表_*.csv`：逐张的原 UID 与新 UID 对应关系，Excel 可直接打开
  - `处理日志_*.txt`：完整运行记录
- **保持检查完整**：可选择把非 Mosaic 序列原样复制到输出目录，方便整体导入阅片软件
- **安全**：原始数据只读；输出目录不能放在输入目录里面；处理过程可随时取消，已完成的部分会保留

| 选择数据 | 拆分处理 | 完成 |
|---|---|---|
| ![](docs/screenshots/1_select.png) | ![](docs/screenshots/3_process.png) | ![](docs/screenshots/4_done.png) |

## 使用（数据管理员）

提供三种交付形式，产物都在 `dist/` 下：

| 形式 | 文件 | 说明 |
|---|---|---|
| 安装包 | `MosaicSplitter_Setup_1.0.0.exe` | 推荐。带开始菜单、桌面快捷方式和卸载（需本机装 Inno Setup 后构建） |
| 便携版 | `MosaicSplitter_portable.exe` | 单文件约 41MB，免安装，双击即用；首次启动需几秒解压 |
| 目录版 | `MosaicSplitter/` | 整个文件夹拷走，运行其中的 `MosaicSplitter.exe` |

操作步骤：
1. 打开程序，把一个检查的文件夹拖进窗口
2. 在「确认序列」页勾选要拆分的 Mosaic 序列，右侧预览确认效果；输出位置默认为 `<原文件夹>_split`
3. 点击「开始拆分」，完成后可直接打开输出文件夹或查看处理报告

无界面批处理（适合脚本调用）：

```bash
MosaicSplitter.exe --cli <输入目录> [输出目录] [--order slice] [--no-copy]
```

退出码：0 成功，3 有错误或被取消。

## 开发

```bash
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python main.py                  # 运行
.venv\Scripts\python -m pytest -q tests       # 测试
.venv\Scripts\python tests\synth.py demo_data 40   # 生成演示数据（合成 Siemens Mosaic）
.venv\Scripts\python tools\screenshot.py docs\screenshots --offscreen   # 自动走完流程并截图
```

构建（测试 → PyInstaller → Inno Setup 安装包）：

```bash
powershell -ExecutionPolicy Bypass -File build.ps1
```

未安装 [Inno Setup 6](https://jrsoftware.org/isdl.php) 时会跳过安装包，只生成便携版和目录版（可用 `winget install JRSoftware.InnoSetup --scope user` 安装）。安装向导的简体中文语言文件随项目放在 `installer/ChineseSimplified.isl`，不依赖本机的 Inno Setup 是否自带中文。修改版本号只需改 `mosaic_splitter/__init__.py` 中的 `VERSION`；`ORG_NAME` 设置后会显示在「关于」窗口和处理报告中。

### 目录结构

```
mosaic_splitter/
  core/        与界面无关的处理逻辑（可单独复用）
    csa.py       Siemens CSA 私有头解析
    mosaic.py    Mosaic 识别、切图、层面几何
    scanner.py   目录扫描、序列分组
    processor.py 拆分/复制，进度回调与取消
    report.py    HTML 报告与 UID 对照表
    preview.py   预览图生成
  gui/         PySide6 界面（深色主题、四步向导）
  assets/      图标（由 tools/make_icon.py 生成）
tests/         合成数据生成器与核心测试
tools/         图标生成、自动截图
```

## 技术说明与限制

- 识别依据：`ImageType` 含 `MOSAIC`，层数取自 `(0019,100A)` 或 CSA 头 `NumberOfImagesInMosaic`
- Mosaic 头里的 `ImagePositionPatient` 指向整张大图，工具先平移到第 1 层的左上角，再沿层法向按 `SpacingBetweenSlices` 推算其余各层
- 输出为未压缩的 Explicit VR Little Endian；删除 Mosaic 相关私有标签和失效的像素统计值，`ImageType` 首项改为 `DERIVED`
- 仅处理经典 Mosaic 格式。Siemens XA 平台的 Enhanced DICOM（多帧）不是 Mosaic，不在本工具范围内
- 处理速度约每秒 180 张（240 × 36 的 BOLD 约 1 分钟），主要耗时在写文件

## 交付前请用真实数据核对

1. 拆分张数 = 时间点数 × 层数
2. 在阅片软件中与同一检查的 T1 做定位线或 MPR 联动，层面位置应一致
3. 可选：用 `dcm2niix` 分别转换原始序列和拆分序列，比较 NIfTI 的仿射矩阵与体素数据
