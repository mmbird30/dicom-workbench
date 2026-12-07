# 一键构建：测试 -> 打包 exe -> （如已安装 Inno Setup）生成安装包
# 用法：powershell -ExecutionPolicy Bypass -File build.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    python -m venv .venv
    & $py -m pip install -r requirements-dev.txt
}

$version = (Select-String -Path "dicom_workbench\__init__.py" -Pattern 'VERSION = "([^"]+)"').Matches[0].Groups[1].Value
Write-Host "== DICOM Workbench v$version ==" -ForegroundColor Cyan

Write-Host "[1/3] 运行测试" -ForegroundColor Cyan
& $py -m pytest -q tests
if ($LASTEXITCODE -ne 0) { throw "测试未通过" }
# 界面冒烟测试：无窗口走完所有功能
$smoke = Join-Path $env:TEMP "dicom_workbench_smoke"
& $py tools\screenshot.py $smoke --offscreen
if ($LASTEXITCODE -ne 0) { throw "界面冒烟测试未通过" }
Remove-Item $smoke -Recurse -Force -ErrorAction SilentlyContinue

Write-Host "[2/3] 打包 exe" -ForegroundColor Cyan
if (Test-Path dist) { Remove-Item dist -Recurse -Force }
& $py -m PyInstaller --noconfirm --clean DicomWorkbench.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 失败" }

Write-Host "[3/3] 生成安装包" -ForegroundColor Cyan
$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
          "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($iscc) {
    & $iscc "/DAppVersion=$version" installer.iss
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup 编译失败" }
} else {
    Write-Host "未检测到 Inno Setup 6，跳过安装包（便携版与目录版已生成）" -ForegroundColor Yellow
}
Write-Host "完成，产物在 dist\" -ForegroundColor Green
Get-ChildItem dist
