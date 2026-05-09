$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ScriptDir

Write-Host ""
Write-Host "========================================"
Write-Host " RosLander Tkinter EXE Build"
Write-Host "========================================"
Write-Host ""

python -m pip install --user -r requirements.txt
python -m pip install --user pyinstaller

$CommonArgs = @(
  "--clean",
  "--onefile",
  "--noconsole",
  "--add-data", "scripts;scripts",
  "--hidden-import", "bcrypt",
  "--hidden-import", "cryptography",
  "--hidden-import", "nacl",
  "--hidden-import", "paramiko"
)

python -m PyInstaller @CommonArgs --name "RosLander_collect_diagnostic" "roslander_collect_gui.py"
python -m PyInstaller @CommonArgs --name "RosLander_collect_baseline" "roslander_baseline_gui.py"
python -m PyInstaller --clean --onefile --noconsole --name "RosLander_analyze" "roslander_analyze_gui.py"

$Out = Join-Path $ScriptDir "exe_release"
New-Item -ItemType Directory -Force -Path $Out | Out-Null

Copy-Item -LiteralPath (Join-Path $ScriptDir "dist\RosLander_collect_diagnostic.exe") -Destination $Out -Force
Copy-Item -LiteralPath (Join-Path $ScriptDir "dist\RosLander_collect_baseline.exe") -Destination $Out -Force
Copy-Item -LiteralPath (Join-Path $ScriptDir "dist\RosLander_analyze.exe") -Destination $Out -Force
Copy-Item -LiteralPath (Join-Path $ScriptDir "README.txt") -Destination $Out -Force

Write-Host ""
Write-Host "Build complete:"
Get-ChildItem -LiteralPath $Out | Format-Table Name,Length,LastWriteTime
Write-Host ""
Start-Process explorer.exe $Out
