; Inno Setup 6 安装包脚本。先运行 build.ps1 生成 dist\DicomWorkbench，再用 ISCC 编译本文件。
#define AppName "DICOM Workbench"
#define AppExe "DicomWorkbench.exe"
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
; AppId 沿用 Mosaic 序列拆分工具 v1 的值：新安装包会直接覆盖升级旧版，用户电脑上不会出现两个程序
AppId={{6F1C2A7E-4B7D-4C55-9E0A-3D2B8F5C9A11}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
DefaultDirName={autopf}\DicomWorkbench
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=dist
OutputBaseFilename=DicomWorkbench_Setup_{#AppVersion}
SetupIconFile=dicom_workbench\assets\app.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequiredOverridesAllowed=dialog
VersionInfoVersion={#AppVersion}
VersionInfoProductName={#AppName}

[Languages]
; 简体中文语言文件随项目提供（来自 Inno Setup 官方仓库 Files/Languages），不依赖本机安装是否带中文
Name: "chs"; MessagesFile: "installer\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\DicomWorkbench\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; 从 v1「Mosaic 序列拆分工具」升级时清掉旧程序和旧快捷方式
Type: files; Name: "{app}\MosaicSplitter.exe"
Type: filesandordirs; Name: "{autoprograms}\Mosaic 序列拆分工具"
Type: files; Name: "{autodesktop}\Mosaic 序列拆分工具.lnk"

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
