param(
    [string]$PythonPath = "",
    [switch]$SkipInstall
)
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
if (-not $PythonPath) {
    $PythonPath = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $PythonPath)) {
        & py -3.12 -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw "Install Python 3.12 and retry." }
    }
}
if (-not $SkipInstall) {
    & $PythonPath -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }
}
if (Get-Process -Name SmartMouse -ErrorAction SilentlyContinue) {
    throw "Close SmartMouse before rebuilding."
}
& $PythonPath -m PyInstaller --noconfirm SmartMouse.spec
if ($LASTEXITCODE -ne 0) { throw "Build failed with exit code $LASTEXITCODE." }
$target = Join-Path $PSScriptRoot "dist\SmartMouse.exe"
if (-not (Test-Path -LiteralPath $target)) { throw "Build did not produce SmartMouse.exe." }
Get-Item -LiteralPath $target | Select-Object FullName, Length, LastWriteTime
