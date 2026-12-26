# ops/unified/stop_v2_shadow.ps1 — Answer V2 Stage C1 影子服务停止器（仅管理 127.0.0.1:8776）。
# 硬守卫：绝不触碰 127.0.0.1:8774 或 8772；停止前核验目标进程命令行确为 unified_v2_shadow_app.py。
$ErrorActionPreference = "Stop"
$Repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$RuntimeRoot = Join-Path $Repo "output\unified_v2_shadow\_runtime"
$PidFile = Join-Path $RuntimeRoot ".v2_shadow_8776.pid"

function Fail([string]$msg) {
    Write-Output (@{ ok = $false; error = $msg } | ConvertTo-Json -Compress)
    exit 1
}

$live8774Before = Get-NetTCPConnection -LocalPort 8774 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
$live8774PidBefore = if ($live8774Before) { [int]$live8774Before.OwningProcess } else { $null }
$live8772Before = Get-NetTCPConnection -LocalPort 8772 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
$live8772PidBefore = if ($live8772Before) { [int]$live8772Before.OwningProcess } else { $null }

$targetPid = $null
if (Test-Path $PidFile) {
    $raw = (Get-Content $PidFile -Raw -ErrorAction SilentlyContinue).Trim()
    if ($raw) { $targetPid = [int]$raw }
}
$listener = Get-NetTCPConnection -LocalPort 8776 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($listener) { $targetPid = [int]$listener.OwningProcess }

if (-not $targetPid) {
    if (Test-Path $PidFile) { Remove-Item $PidFile -Force -ErrorAction SilentlyContinue }
    Write-Output (@{
        ok = $true
        stopped = $false
        port_8776_free = $true
        live_8774_pid_before = $live8774PidBefore
        live_8774_untouched = $true
        note = "8776 未在监听（无需停止）"
    } | ConvertTo-Json -Compress)
    exit 0
}

# 硬守卫：绝不触碰 8774 或 8772 进程
if ($live8774PidBefore -and $targetPid -eq $live8774PidBefore) {
    Fail "GUARD: 目标 pid=$targetPid 与现网 8774 属主相同，拒绝停止"
}
if ($live8772PidBefore -and $targetPid -eq $live8772PidBefore) {
    Fail "GUARD: 目标 pid=$targetPid 与旧 8772 属主相同，拒绝停止"
}

$procObj = Get-CimInstance Win32_Process -Filter "ProcessId=$targetPid" -ErrorAction SilentlyContinue
if ($procObj -and $procObj.CommandLine -notmatch "unified_v2_shadow_app\.py") {
    Fail "GUARD: pid=$targetPid 不是 unified_v2_shadow_app.py 进程，拒绝停止"
}

# 若存在父启动器进程（venv python launcher），仅在命令行也匹配 unified_v2_shadow_app.py 时一并清理
$parentPid = if ($procObj) { [int]$procObj.ParentProcessId } else { $null }
Stop-Process -Id $targetPid -Force -ErrorAction SilentlyContinue
if ($parentPid -and $parentPid -ne $live8774PidBefore -and $parentPid -ne $live8772PidBefore) {
    $parentObj = Get-CimInstance Win32_Process -Filter "ProcessId=$parentPid" -ErrorAction SilentlyContinue
    if ($parentObj -and $parentObj.CommandLine -match "unified_v2_shadow_app\.py") {
        Stop-Process -Id $parentPid -Force -ErrorAction SilentlyContinue
    }
}

$deadline = (Get-Date).AddSeconds(20)
$portFree = $false
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Milliseconds 300
    if (-not (Get-NetTCPConnection -LocalPort 8776 -State Listen -ErrorAction SilentlyContinue)) {
        $portFree = $true
        break
    }
}
$procGone = -not (Get-Process -Id $targetPid -ErrorAction SilentlyContinue)
if (Test-Path $PidFile) { Remove-Item $PidFile -Force -ErrorAction SilentlyContinue }

$live8774After = Get-NetTCPConnection -LocalPort 8774 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
$live8774PidAfter = if ($live8774After) { [int]$live8774After.OwningProcess } else { $null }

$out = [ordered]@{
    ok = ($portFree -and $procGone)
    stopped = $true
    stopped_pid = $targetPid
    pid_gone = $procGone
    port_8776_free = $portFree
    live_8774_pid_before = $live8774PidBefore
    live_8774_pid_after = $live8774PidAfter
    live_8774_untouched = ($live8774PidBefore -eq $live8774PidAfter)
}
Write-Output ($out | ConvertTo-Json -Compress)
if (-not $out.ok) { exit 1 }
exit 0
