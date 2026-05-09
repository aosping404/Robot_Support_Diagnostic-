$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ScriptDir

Write-Host ""
Write-Host "========================================"
Write-Host " RosLander Jetson 黄金基线采集工具"
Write-Host "========================================"
Write-Host ""
Write-Host "说明："
Write-Host "  1. 只在确认功能正常的工程机/样机上运行。"
Write-Host "  2. 本工具会通过 SSH 上传只读采集脚本到目标机器。"
Write-Host "  3. 生成的基线包会保存在本脚本目录下 baseline_packages 文件夹。"
Write-Host "  4. 不会修改系统，不会重启服务，不会控制机器人运动。"
Write-Host ""

$HostName = Read-Host "请输入黄金基线机器 IP"
if ([string]::IsNullOrWhiteSpace($HostName)) {
  Write-Host "未输入 IP，已退出。"
  exit 1
}

$User = Read-Host "请输入 SSH 账号 [默认 ubuntu]"
if ([string]::IsNullOrWhiteSpace($User)) { $User = "ubuntu" }

$Password = Read-Host "请输入 SSH 密码 [默认 ubuntu]"
if ([string]::IsNullOrWhiteSpace($Password)) { $Password = "ubuntu" }

$PortText = Read-Host "请输入 SSH 端口 [默认 22]"
if ([string]::IsNullOrWhiteSpace($PortText)) { $Port = 22 }
else { $Port = [int]$PortText }

Write-Host ""
Write-Host "如果目标是真实 RosLander 机器人，下面直接回车。"
Write-Host "如果目标是挂载了小车系统镜像的 Ubuntu 电脑，请输入挂载根目录。"
Write-Host "示例：/media/shigure/66181078-3393-4d65-bae1-8e21a434c5b5"
$Rootfs = Read-Host "离线 rootfs 路径 [默认空，真实机器人模式]"

$OutDir = Join-Path $ScriptDir "baseline_packages"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$Collector = Join-Path $ScriptDir "scripts\robot-support-roslander-collect.sh"
$Fetcher = Join-Path $ScriptDir "fetch_roslander_diagnostics.py"

if (-not (Test-Path -LiteralPath $Collector)) { throw "缺少采集脚本：$Collector" }
if (-not (Test-Path -LiteralPath $Fetcher)) { throw "缺少 SSH 拉取脚本：$Fetcher" }

Write-Host ""
Write-Host "开始采集黄金基线，请等待 1-5 分钟..."
Write-Host "目标: $User@$HostName"
if (-not [string]::IsNullOrWhiteSpace($Rootfs)) {
  Write-Host "模式: 离线镜像 rootfs"
  Write-Host "rootfs: $Rootfs"
} else {
  Write-Host "模式: 真实机器人运行状态"
}

try {
  $ArgsList = @(
    $Fetcher,
    "--host", $HostName,
    "--user", $User,
    "--password", $Password,
    "--port", "$Port",
    "--script", $Collector,
    "--out-dir", $OutDir
  )
  if (-not [string]::IsNullOrWhiteSpace($Rootfs)) { $ArgsList += @("--rootfs", $Rootfs) }

  python @ArgsList

  $Latest = Get-ChildItem -Path $OutDir -Filter "robot-support-roslander-*.tar.gz" |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1

  if (-not $Latest) { throw "采集命令执行完成，但未找到基线包。" }

  $Marker = Join-Path $OutDir "README_BASELINE.txt"
  @"
RosLander golden baseline package folder.

Only put packages collected from known-good robots here.
Do not mix customer/fault packages into this folder.

Latest baseline:
$($Latest.Name)
"@ | Set-Content -Path $Marker -Encoding UTF8

  Write-Host ""
  Write-Host "========================================"
  Write-Host " 黄金基线采集完成"
  Write-Host "========================================"
  Write-Host ""
  Write-Host "基线包路径："
  Write-Host $Latest.FullName
  Write-Host ""
  Write-Host "请保留这个 .tar.gz，用于后续和客户故障包对比。"
  Write-Host ""
  Start-Process explorer.exe "/select,`"$($Latest.FullName)`""
}
catch {
  Write-Host ""
  Write-Host "采集失败：$($_.Exception.Message)"
  Write-Host ""
  exit 1
}
Write-Host "按回车键退出..."
Read-Host | Out-Null
