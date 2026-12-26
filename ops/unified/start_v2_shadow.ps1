# ops/unified/start_v2_shadow.ps1 — Answer V2 Stage C1 影子服务启动器（仅管理 127.0.0.1:8776）。
# 硬约束：
# 1. 仅绑定 127.0.0.1:8776（绝不触碰/重启 127.0.0.1:8774 或 8772）。
# 2. 状态目录严格隔离在 output/unified_v2_shadow/_runtime/v2_state/。
# 3. 显式传入 COMMERCE_DEFAULT_BUNDLE_POLICY（如未设置则默认指向仓内 runtime policy JSON）。
param(
    [string]$Model = "glm-5.4",
    [string]$AuthMode = "dev_demo_header",
    [string]$OpsAllowedCategories = "",
    [int]$WaitSeconds = 60
)
$ErrorActionPreference = "Stop"
$Repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Python = Join-Path $Repo ".venv\Scripts\python.exe"
$Entry = Join-Path $Repo "api\unified_v2_shadow_app.py"
$RuntimeRoot = Join-Path $Repo "output\unified_v2_shadow\_runtime"
$StateDir = Join-Path $RuntimeRoot "v2_state"
$PidFile = Join-Path $RuntimeRoot ".v2_shadow_8776.pid"
$StartupFile = Join-Path $RuntimeRoot "v2_shadow_8776_startup.json"
$LogFile = Join-Path $RuntimeRoot "v2_shadow_8776.log"

function Fail([string]$msg) {
    Write-Output (@{ ok = $false; error = $msg } | ConvertTo-Json -Compress)
    exit 1
}

if (-not (Test-Path $Python)) { Fail "venv python missing: $Python" }
if (-not (Test-Path $Entry)) { Fail "shadow entry missing: $Entry" }

# 确保只读默认 bundle policy 环境变量已设置（绝不修改既有 runtime JSON）
if (-not $env:COMMERCE_DEFAULT_BUNDLE_POLICY) {
    $DefaultPolicy = Join-Path $Repo "output\unified\_runtime\default_bundle_policy_v1.runtime.json"
    if (Test-Path $DefaultPolicy) {
        $env:COMMERCE_DEFAULT_BUNDLE_POLICY = $DefaultPolicy
    }
}
if ($OpsAllowedCategories -and $OpsAllowedCategories.Trim()) {
    $env:COMMERCE_V2_OPS_ALLOWED_CATEGORIES = $OpsAllowedCategories.Trim()
}

# 记录 8774 现网 PID（仅只读观察，绝不触碰）
$live8774 = Get-NetTCPConnection -LocalPort 8774 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
$live8774Pid = if ($live8774) { [int]$live8774.OwningProcess } else { $null }

# 检查 8776 端口空闲
$listener = Get-NetTCPConnection -LocalPort 8776 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($listener) {
    Fail "PORT_CONFLICT: 127.0.0.1:8776 already occupied by pid=$($listener.OwningProcess)（请先运行 stop_v2_shadow.ps1）"
}

foreach ($d in @($RuntimeRoot, $StateDir)) {
    if (-not (Test-Path $d)) { New-Item -ItemType Directory -Path $d -Force | Out-Null }
}

$argList = @(
    "-X", "utf8", "-B", $Entry,
    "--host", "127.0.0.1",
    "--port", "8776",
    "--state-dir", $StateDir,
    "--model", $Model.Trim(),
    "--auth-mode", $AuthMode.Trim()
)

$proc = Start-Process -FilePath $Python -ArgumentList $argList -WorkingDirectory $Repo `
    -WindowStyle Hidden -RedirectStandardOutput $LogFile -RedirectStandardError "$LogFile.err" `
    -PassThru
Set-Content -Path $PidFile -Value $proc.Id -Encoding ASCII

$deadline = (Get-Date).AddSeconds($WaitSeconds)
$health = $null
$realPid = $null
while ((Get-Date) -lt $deadline) {
    if ($proc.HasExited) {
        $errTail = (Get-Content "$LogFile.err" -Tail 10 -ErrorAction SilentlyContinue) -join " | "
        Fail "shadow server exited rc=$($proc.ExitCode); err=$errTail"
    }
    try {
        $health = Invoke-RestMethod -Uri "http://127.0.0.1:8776/healthz" -TimeoutSec 5
        $owner = (Get-NetTCPConnection -LocalPort 8776 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1).OwningProcess
        if ($health.pid -and $owner -eq [int]$health.pid) {
            $realPid = [int]$health.pid
            break
        }
    } catch { }
    Start-Sleep -Milliseconds 500
}

if (-not $realPid) {
    Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $StartupFile -Force -ErrorAction SilentlyContinue
    Fail "shadow 8776 healthz not ready in ${WaitSeconds}s"
}

Set-Content -Path $PidFile -Value $realPid -Encoding ASCII
$startupRecord = [ordered]@{
    pid = $realPid
    launcher_pid = [int]$proc.Id
    repo = $Repo
    entry = $Entry
    state_dir = $StateDir
    port = 8776
    started_at = (Get-Date).ToUniversalTime().ToString("o")
}
Set-Content -LiteralPath $StartupFile -Value ($startupRecord | ConvertTo-Json -Compress) -Encoding UTF8
$out = [ordered]@{
    ok = $true
    url = "http://127.0.0.1:8776"
    ui_url = "http://127.0.0.1:8776/v2"
    pid = $realPid
    launcher_pid = [int]$proc.Id
    pid_file = $PidFile
    startup_file = $StartupFile
    state_dir = $StateDir
    live_8774_pid_observed = $live8774Pid
    healthz = $health
}
Write-Output ($out | ConvertTo-Json -Compress -Depth 5)
exit 0
