# ops/unified/stop_v2_shadow.ps1 — Answer V2 Stage C1 影子服务停止器（仅管理 127.0.0.1:8776）。
# 硬守卫：绝不触碰 127.0.0.1:8774 或 8772；停止前必须核验启动记录、仓根、入口、
# 状态目录、端口、启动时间、记录 PID、监听 PID 与 CIM 命令行全部一致。
$ErrorActionPreference = "Stop"
$Repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$RuntimeRoot = Join-Path $Repo "output\unified_v2_shadow\_runtime"
$PidFile = Join-Path $RuntimeRoot ".v2_shadow_8776.pid"
$StartupFile = Join-Path $RuntimeRoot "v2_shadow_8776_startup.json"
$ExpectedEntry = [IO.Path]::GetFullPath((Join-Path $Repo "api\unified_v2_shadow_app.py"))
$ExpectedStateDir = [IO.Path]::GetFullPath((Join-Path $RuntimeRoot "v2_state"))

function Fail([string]$msg) {
    Write-Output (@{ ok = $false; error = $msg } | ConvertTo-Json -Compress)
    exit 1
}

$live8774Before = Get-NetTCPConnection -LocalPort 8774 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
$live8774PidBefore = if ($live8774Before) { [int]$live8774Before.OwningProcess } else { $null }
$live8772Before = Get-NetTCPConnection -LocalPort 8772 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
$live8772PidBefore = if ($live8772Before) { [int]$live8772Before.OwningProcess } else { $null }

if (-not (Test-Path -LiteralPath $StartupFile -PathType Leaf)) {
    Fail "GUARD: 启动记录缺失，拒绝停止：$StartupFile"
}
try {
    $record = Get-Content -LiteralPath $StartupFile -Raw -Encoding UTF8 | ConvertFrom-Json
} catch {
    Fail "GUARD: 启动记录不可解析，拒绝停止：$StartupFile"
}

$required = @("pid", "repo", "entry", "state_dir", "port", "started_at")
foreach ($name in $required) {
    if ($null -eq $record.PSObject.Properties[$name] -or [string]::IsNullOrWhiteSpace([string]$record.$name)) {
        Fail "GUARD: 启动记录缺少字段 $name，拒绝停止"
    }
}

$recordPid = [int]$record.pid
$recordRepo = [IO.Path]::GetFullPath([string]$record.repo)
$recordEntry = [IO.Path]::GetFullPath([string]$record.entry)
$recordStateDir = [IO.Path]::GetFullPath([string]$record.state_dir)
if ($recordRepo -ne $Repo) { Fail "GUARD: 启动记录 repo=$recordRepo 与当前仓根=$Repo 不一致，拒绝停止" }
if ($recordEntry -ne $ExpectedEntry) { Fail "GUARD: 启动记录 entry=$recordEntry 与预期入口=$ExpectedEntry 不一致，拒绝停止" }
if ($recordStateDir -ne $ExpectedStateDir) { Fail "GUARD: 启动记录 state_dir=$recordStateDir 与预期状态目录=$ExpectedStateDir 不一致，拒绝停止" }
if ([int]$record.port -ne 8776) { Fail "GUARD: 启动记录 port=$($record.port) 不是 8776，拒绝停止" }

$listener = Get-NetTCPConnection -LocalPort 8776 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $listener) {
    Fail "GUARD: 8776 未监听，但启动记录存在；拒绝按记录 PID 停止任何进程"
}
$listenerPid = [int]$listener.OwningProcess
if ($listenerPid -ne $recordPid) {
    Fail "GUARD: 监听 PID=$listenerPid 与启动记录 PID=$recordPid 不一致，拒绝停止"
}

if ($live8774PidBefore -and $recordPid -eq $live8774PidBefore) {
    Fail "GUARD: 目标 pid=$recordPid 与现网 8774 属主相同，拒绝停止"
}
if ($live8772PidBefore -and $recordPid -eq $live8772PidBefore) {
    Fail "GUARD: 目标 pid=$recordPid 与旧 8772 属主相同，拒绝停止"
}

try {
    $procObj = Get-CimInstance Win32_Process -Filter "ProcessId=$recordPid" -ErrorAction Stop
} catch {
    Fail "GUARD: CIM 查询 pid=$recordPid 失败，拒绝停止"
}
if (-not $procObj) {
    Fail "GUARD: pid=$recordPid 不存在或 CIM 不可见，拒绝停止"
}
$cmdLine = [string]$procObj.CommandLine
if ($cmdLine -notmatch [regex]::Escape($ExpectedEntry)) {
    Fail "GUARD: pid=$recordPid 命令行不含预期入口，拒绝停止"
}
if ($cmdLine -notmatch [regex]::Escape($ExpectedStateDir)) {
    Fail "GUARD: pid=$recordPid 命令行不含预期状态目录，拒绝停止"
}
if ($cmdLine -notmatch "--port\s+8776") {
    Fail "GUARD: pid=$recordPid 命令行不含 --port 8776，拒绝停止"
}

$startedAt = [datetime]::Parse([string]$record.started_at).ToUniversalTime()
$procStarted = ([datetime]$procObj.CreationDate).ToUniversalTime()
$deltaSeconds = [math]::Abs(($procStarted - $startedAt).TotalSeconds)
if ($deltaSeconds -gt 120) {
    Fail ("GUARD: 进程启动时间 {0:o} 与记录 {1:o} 相差 {2:N1}s，拒绝停止" -f $procStarted, $startedAt, $deltaSeconds)
}

Stop-Process -Id $recordPid -Force -ErrorAction Stop

$deadline = (Get-Date).AddSeconds(20)
$portFree = $false
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Milliseconds 300
    if (-not (Get-NetTCPConnection -LocalPort 8776 -State Listen -ErrorAction SilentlyContinue)) {
        $portFree = $true
        break
    }
}
$procGone = -not (Get-Process -Id $recordPid -ErrorAction SilentlyContinue)
if ($procGone -and $portFree) {
    if (Test-Path -LiteralPath $PidFile) { Remove-Item -LiteralPath $PidFile -Force -ErrorAction SilentlyContinue }
    if (Test-Path -LiteralPath $StartupFile) { Remove-Item -LiteralPath $StartupFile -Force -ErrorAction SilentlyContinue }
}

$live8774After = Get-NetTCPConnection -LocalPort 8774 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
$live8774PidAfter = if ($live8774After) { [int]$live8774After.OwningProcess } else { $null }

$out = [ordered]@{
    ok = ($portFree -and $procGone)
    stopped = $true
    stopped_pid = $recordPid
    pid_gone = $procGone
    port_8776_free = $portFree
    live_8774_pid_before = $live8774PidBefore
    live_8774_pid_after = $live8774PidAfter
    live_8774_untouched = ($live8774PidBefore -eq $live8774PidAfter)
}
Write-Output ($out | ConvertTo-Json -Compress)
if (-not $out.ok) { exit 1 }
exit 0
