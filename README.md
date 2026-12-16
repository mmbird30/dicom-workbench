<div align="center">

<img src="dicom_workbench/assets/app@2x.png" width="96" alt="DICOM Workbench">

# DICOM Workbench

面向临床与科研人员的 DICOM 影像处理工具集。双击安装，拖入文件夹或 .zip 压缩包即可处理，无需 Python 或命令行。

![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D6)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)
![Qt](https://img.shields.io/badge/GUI-PySide6-41CD52)
![DICOM](https://img.shields.io/badge/DICOM-pydicom%203-8300D8)

</div>

![选择数据](docs/screenshots/0_home.png)

## 功能

| 功能 | 说明 |
|---|---|
| [重新生成 UID](docs/uid-remap.md) | 为整个检查生成新的 Study / Series / SOP UID，可作为新检查重新导入 PACS |
| [Mosaic 序列拆分](docs/mosaic.md)（已隐藏） | 把 Siemens BOLD / DTI 的 Mosaic 拼图无损拆分为标准单层 DICOM；代码与测试保留，在 `gui/registry.py` 加回 `TOOLS` 即可恢复 |

流程：**选择数据 → 确认 → 处理 → 完成**。只启用一个功能时，启动直接进入该功能，不显示功能选择首页。

- 本机处理，原始数据只读，结果写入新文件夹
- 处理结果与错误直接显示在完成页
- 后台处理，可随时取消，已完成部分保留

## 下载

在 [Releases](https://github.com/mmbird30/dicom-workbench/releases) 下载，系统要求 Windows 10 / 11（64 位）：

| 形式 | 文件 | 说明 |
|---|---|---|
| 安装包（推荐） | `DicomWorkbench_Setup_<版本>.exe` | 中文安装向导，无需管理员权限；可直接覆盖升级 v1「Mosaic 序列拆分工具」 |
| 便携版 | `DicomWorkbench_portable.exe` | 单文件，免安装 |

## 使用

1. 打开程序（启用多个功能时先在首页选择功能）
2. 把检查文件夹或 .zip 压缩包拖进窗口，或点击「选择文件夹」/「选择压缩包」
3. 在确认页核对内容和输出位置，点击开始
4. 完成后打开输出文件夹

各功能的详细说明见 [docs/mosaic.md](docs/mosaic.md)、[docs/uid-remap.md](docs/uid-remap.md)。

## 开发

```bash
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt

.venv\Scripts\python main.py                              # 运行
.venv\Scripts\python -m pytest -q tests                   # 测试
.venv\Scripts\python tests\synth.py demo_data 40          # 生成合成演示数据
.venv\Scripts\python tools\screenshot.py docs\screenshots # 走完所有功能并截图（界面冒烟测试）
powershell -ExecutionPolicy Bypass -File build.ps1        # 测试 → 界面冒烟测试 → 打包 exe → 生成安装包（需 Inno Setup 6）
```

版本号在 `dicom_workbench/__init__.py` 中修改，构建脚本与安装包自动读取。

### 项目结构

```
dicom_workbench/
├─ core/      公共逻辑：目录扫描、Job 基类（进度 / 取消 / 日志）、DICOM 解析
├─ tools/     各功能，互不依赖；每个功能含 processor.py（处理逻辑）与 ui.py（确认页 + 功能描述）
│  ├─ mosaic/
│  └─ uid_remap/
├─ gui/       公共界面：主窗口、首页、通用页面、后台线程、主题、功能注册表
└─ assets/
tests/        pytest 测试与合成数据生成器
tools/        图标生成、截图脚本
```

### 新增功能

1. `tools/<名称>/processor.py`：继承 `core.job.Job`，实现 `count_units`、`process`、`summary`、`write_reports`；结果类继承 `JobResult` 并实现 `stat_cards`。该层不依赖界面，需配套测试
2. `tools/<名称>/ui.py`：继承 `gui.pages.ReviewBase` 实现确认页与 `job_factory`，并定义 `TOOL = Tool(...)`
3. 在 `gui/registry.py` 的 `TOOLS` 中登记（两个及以上功能时自动出现首页）

## 免责声明

本工具用于科研数据整理与阅片辅助，**不是医疗器械**，不应作为临床诊断的唯一依据。

---

<div align="center">由 <b>HOLAcare</b> 开发</div>
