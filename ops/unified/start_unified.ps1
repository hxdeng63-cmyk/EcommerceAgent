# ops/unified/start_unified.ps1 — U1-07 统一服务启动器（所有权：新文件）。
# 严格绑定 docs/implementation/U1-00/selected_binding.json（SHA 校验 fail-closed）：
#   host=127.0.0.1 port=8774 startup_form=single_process_single_worker；
# 入口=api/unified_ui_app.py（内部复刻 verify_binding + assert_port_free + uvicorn
# workers=1）；默认模型透传 None（--Model 可选，用户已授权 glm-5.4 用于真实测试）；
# 旧 127.0.0.1:8772 生产服务绝不触碰。历史启动命令不在此宣称迁移（见
# docs/implementation/U1-07/UNIFIED_LAUNCH_AND_ROLLBACK.md）。
param(
    [string]$Model = "",
    [string]$ConversationsRoot = "output/unified/conversations",
    [string]$RuntimeDir = "output/unified/_runtime",
    [int]$WaitSeconds = 150
)
$ErrorActionPreference = "Stop"
$Repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$BindingPath = Join-Path $Repo "docs\implementation\U1-00\selected_binding.json"
$BindingShaExpected = "a8a6c578a1043165c86727c4ed9f995f31d5661c2df63d4e8e5c99e93b55e65b"
$Python = Join-Path $Repo ".venv\Scripts\python.exe"
$Entry = Join-Path $Repo "api\unified_ui_app.py"
$StartupConfigPath = Join-Path $Repo "config\unified_startup.json"
$PidFile = Join-Path $PSScriptRoot ".unified_8774.pid"
$LogFile = Join-Path $PSScriptRoot "unified_8774.log"

function Fail([string]$msg) {
    Write-Output (@{ ok = $false; error = $msg } | ConvertTo-Json -Compress)
    exit 1
}

# ① 绑定 SHA 与内容 fail-closed 校验
if (-not (Test-Path $BindingPath)) { Fail "selected_binding.json missing: $BindingPath" }
$sha = (Get-FileHash -Algorithm SHA256 $BindingPath).Hash.ToLower()
if ($sha -ne $BindingShaExpected) {
    Fail "selected_binding.json SHA drift: $sha != $BindingShaExpected（回报告流程，不静默换绑定）"
}
$binding = Get-Content $BindingPath -Raw -Encoding UTF8 | ConvertFrom-Json
$fb = $binding.final_binding
if ($fb.host -ne "127.0.0.1" -or [int]$fb.port -ne 8774) { Fail "unexpected binding: $($fb.host):$($fb.port)" }
if ($binding.startup_form -ne "single_process_single_worker") { Fail "unexpected startup_form: $($binding.startup_form)" }

# ② 已运行检测（pid 文件 / 端口占用者）
if (Test-Path $PidFile) {
    $oldPid = (Get-Content $PidFile -Raw).Trim()
    if ($oldPid -and (Get-Process -Id $oldPid -ErrorAction SilentlyContinue)) {
        Fail "unified 8774 pid=$oldPid exists（先核对进程归属与 V1/V2 在途任务，按 README 安全排空，勿强制终止）"
    }
}
$listener = Get-NetTCPConnection -LocalPort 8774 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($listener) { Fail "PORT_CONFLICT: 127.0.0.1:8774 occupied pid=$($listener.OwningProcess)（fail-closed）" }
$legacyListener = Get-NetTCPConnection -LocalPort 8772 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
$legacyPid = if ($legacyListener) { [string]$legacyListener.OwningProcess } else { $null }

# Only the verified local 8774 launcher supplies a default. An explicit
# process setting wins even when the optional project file is broken.
$flag = [Environment]::GetEnvironmentVariable("COMMERCE_ENABLE_V2", "Process")
$startupDefault = $null
if ($null -ne $flag) {
    if ($flag.Trim() -notin @("0", "1")) { Fail "Invalid COMMERCE_ENABLE_V2 (expected 0 or 1)" }
} elseif (Test-Path -LiteralPath $StartupConfigPath) {
    # Accept exactly one JSON boolean. Reject duplicate keys, arrays and strings,
    # including values that ConvertFrom-Json or PowerShell would coerce to true.
    [string]$configText = Get-Content -LiteralPath $StartupConfigPath -Raw -Encoding UTF8
    # JSON allows only space, tab, CR and LF between tokens. Match the raw text.
    if ($configText -cnotmatch '\A[ \t\r\n]*\{[ \t\r\n]*"enable_v2"[ \t\r\n]*:[ \t\r\n]*(true|false)[ \t\r\n]*\}[ \t\r\n]*\z') {
        Fail "Invalid unified_startup.json (expected enable_v2 boolean)"
    }
    $startupDefault = if ($Matches[1] -eq "true") { "1" } else { "0" }
}

# ④ 启动（单进程单 worker；--conversations-root/--runtime-dir 绝不指向旧 8772 数据面）
foreach ($d in @((Join-Path $Repo $ConversationsRoot), (Join-Path $Repo $RuntimeDir))) {
    if (-not (Test-Path $d)) { New-Item -ItemType Directory -Path $d -Force | Out-Null }
}
$argList = @("-X", "utf8", $Entry,
    "--conversations-root", $ConversationsRoot,
    "--runtime-dir", $RuntimeDir,
    "--host", "127.0.0.1", "--port", [string]$fb.port)
if ($Model -and $Model.Trim()) { $argList += @("--model", $Model.Trim()) }
try {
    if ($null -ne $startupDefault) { $env:COMMERCE_ENABLE_V2 = $startupDefault }
    $proc = Start-Process -FilePath $Python -ArgumentList $argList -WorkingDirectory $Repo `
        -WindowStyle Hidden -RedirectStandardOutput $LogFile -RedirectStandardError "$LogFile.err" `
        -PassThru
} finally {
    if ($null -ne $startupDefault) { $env:COMMERCE_ENABLE_V2 = $null }
}
Set-Content -Path $PidFile -Value $proc.Id -Encoding ASCII

# ⑤ 健康等待（真实服务 pid = healthz.pid ∩ 8774 端口属主双重实核；
#    venv python.exe 启动器会派生基础解释器子进程，$proc.Id 为启动器 pid）
$deadline = (Get-Date).AddSeconds($WaitSeconds)
$health = $null
$realPid = $null
while ((Get-Date) -lt $deadline) {
    if ($proc.HasExited) {
        Fail "server exited rc=$($proc.ExitCode)；log=$(Get-Content $LogFile -Tail 5 -ErrorAction SilentlyContinue)"
    }
    try {
        $health = Invoke-RestMethod -Uri "http://127.0.0.1:8774/healthz" -TimeoutSec 5
        $owner = (Get-NetTCPConnection -LocalPort 8774 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1).OwningProcess
        if ($health.pid -and $owner -eq [int]$health.pid) { $realPid = [int]$health.pid; break }
    } catch { }
    Start-Sleep -Milliseconds 800
}
if (-not $realPid) {
    Fail "healthz not ready in ${WaitSeconds}s"
}
Set-Content -Path $PidFile -Value $realPid -Encoding ASCII
$out = [ordered]@{
    ok = $true
    binding = @{ host = "127.0.0.1"; port = 8774; startup_form = "single_process_single_worker"; sha256 = $sha }
    pid = $realPid
    launcher_pid = [int]$proc.Id
    process_count = 1
    workers = $health.workers
    active_business = $health.active_business
    model = $Model
    entry = "api/unified_ui_app.py"
    legacy_8772_pid = $legacyPid
    pid_file = $PidFile
    log = $LogFile
    healthz = $health
}
Write-Output ($out | ConvertTo-Json -Compress -Depth 4)
exit 0
