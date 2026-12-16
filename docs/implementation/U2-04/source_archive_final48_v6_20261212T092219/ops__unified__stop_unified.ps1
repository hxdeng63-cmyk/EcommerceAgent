# ops/unified/stop_unified.ps1 — U1-07 统一服务停止/回退辅助（所有权：新文件）。
# 只停止 127.0.0.1:8774（统一服务）：先核 /healthz active_business==0（无在途业务，
# 干净停止语义），校验目标进程确为本服务（命令行含 unified_ui_app.py），再终止并
# 实核端口释放；全程绝不触碰旧 127.0.0.1:8772（显式守卫：目标 pid==8772 属主即拒绝）。
param(
    [switch]$Force
)
$ErrorActionPreference = "Stop"
$Repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$PidFile = Join-Path $PSScriptRoot ".unified_8774.pid"

function Fail([string]$msg) {
    Write-Output (@{ ok = $false; error = $msg } | ConvertTo-Json -Compress)
    exit 1
}

$targetPid = $null
if (Test-Path $PidFile) {
    $targetPid = (Get-Content $PidFile -Raw).Trim()
}
$listener = Get-NetTCPConnection -LocalPort 8774 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($listener) { $targetPid = [string]$listener.OwningProcess }
if (-not $targetPid) {
    Write-Output (@{ ok = $true; stopped = $false; note = "8774 未在监听（无需停止）"; port_free = $true } | ConvertTo-Json -Compress)
    exit 0
}

# 守卫：绝不触碰 8772
$legacyListener = Get-NetTCPConnection -LocalPort 8772 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
$legacyPid = if ($legacyListener) { [string]$legacyListener.OwningProcess } else { $null }
if ($legacyPid -eq $targetPid) { Fail "GUARD: 目标 pid 与旧 8772 属主相同，拒绝停止" }

# 目标进程身份核验（命令行须含 unified_ui_app.py）
$procObj = Get-CimInstance Win32_Process -Filter "ProcessId=$targetPid" -ErrorAction SilentlyContinue
if ($procObj -and $procObj.CommandLine -notmatch "unified_ui_app\.py") {
    Fail "GUARD: pid=$targetPid 不是 unified_ui_app 进程（CommandLine 不匹配），拒绝停止"
}

# 干净停止前置：无在途业务（除非 -Force）
$active = $null
try {
    $h = Invoke-RestMethod -Uri "http://127.0.0.1:8774/healthz" -TimeoutSec 5
    $active = $h.active_business
} catch { }
if (-not $Force -and $active -ne $null -and [int]$active -gt 0) {
    Fail "active_business=$active > 0（有在途业务；干净停止要求为 0，可 -Force 强制）"
}

$before = @{ pid = [int]$targetPid; active_business = $active }
Stop-Process -Id $targetPid -Force -ErrorAction SilentlyContinue
$deadline = (Get-Date).AddSeconds(30)
$portFree = $false
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Milliseconds 400
    if (-not (Get-NetTCPConnection -LocalPort 8774 -State Listen -ErrorAction SilentlyContinue)) { $portFree = $true; break }
}
$procGone = -not (Get-Process -Id $targetPid -ErrorAction SilentlyContinue)
if (Test-Path $PidFile) { Remove-Item $PidFile -Force }
$legacyAfter = if ($legacyListener) {
    $l2 = Get-NetTCPConnection -LocalPort 8772 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($l2) { [string]$l2.OwningProcess } else { $null }
} else { $null }
$out = [ordered]@{
    ok = ($portFree -and $procGone)
    stopped = $true
    before = $before
    pid_gone = $procGone
    port_8774_free = $portFree
    legacy_8772_pid_before = $legacyPid
    legacy_8772_pid_after = $legacyAfter
    legacy_8772_untouched = ($legacyPid -eq $legacyAfter)
}
Write-Output ($out | ConvertTo-Json -Compress)
if (-not $out.ok) { exit 1 }
exit 0
