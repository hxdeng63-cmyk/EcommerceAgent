"""Exercise the signed 8774 launcher in a fresh shell without binding a port."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
CONFIG = Path("config/unified_startup.json")
START = Path("ops/unified/start_unified.ps1")
BINDING = Path("docs/implementation/U1-00/selected_binding.json")
FLAG = "COMMERCE_ENABLE_V2"


def test_project_default():
    assert json.loads((REPO / CONFIG).read_text(encoding="utf-8-sig")) == {"enable_v2": True}


# Intercept OS probes and launch a child interpreter to see what it inherits.
# Never call a live service, even when the real 8774 is occupied.
HARNESS = r"""
$ErrorActionPreference = 'Stop'
function Get-NetTCPConnection {
    if ($global:started) { [pscustomobject]@{OwningProcess=1234} }
}
function Start-Process {
    param($FilePath, $ArgumentList)
    if (($ArgumentList -join ' ') -notlike '*--host 127.0.0.1 --port 8774 --model glm-5.4') { throw 'bad binding' }
    & $env:TEST_PYTHON -c "import os; print(os.getenv('COMMERCE_ENABLE_V2', 'unset'))" |
        Set-Content -Path child.txt -Encoding Ascii
    $global:started = $true
    [pscustomobject]@{Id=1234;HasExited=$false}
}
function Invoke-RestMethod { [pscustomobject]@{pid=1234; workers=1} }
& .\ops\unified\start_unified.ps1 -Model glm-5.4 -WaitSeconds 2
$result = $LASTEXITCODE
if ($env:COMMERCE_ENABLE_V2 -cne $env:ORIGINAL_FLAG) { exit 90 }
exit $result
"""


@pytest.mark.skipif(not shutil.which("powershell.exe"), reason="Windows PowerShell launcher")
@pytest.mark.parametrize(
    ("flag", "config", "expected"),
    [
        (None, "default", "1"),
        ("0", "default", "0"),
        ("1", '{"enable_v2": false}', "1"),
        (None, '{"enable_v2": false}', "0"),
        (None, None, "unset"),
        ("0", "{", "0"),
        ("invalid", "default", None),
        ("  ", "default", None),
        (None, '{"enable_v2": "false"}', None),
        (None, '{"enable_v2":false,"enable_v2":true}', None),
        (None, "", None),
    ],
)
def test_launcher(tmp_path, flag, config, expected):
    for path in (START, BINDING, CONFIG):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        if path != CONFIG or config == "default":
            shutil.copyfile(REPO / path, tmp_path / path)
        elif config is not None:
            (tmp_path / path).write_text(config, encoding="utf-8-sig")
    env = dict(os.environ, TEST_PYTHON=sys.executable)
    env.pop(FLAG, None)
    env.pop("ORIGINAL_FLAG", None)
    if flag is not None:
        env[FLAG] = env["ORIGINAL_FLAG"] = flag
    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", HARNESS],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        timeout=20,
    )
    child = tmp_path / "child.txt"
    if expected is None:
        assert proc.returncode == 1 and not child.exists(), proc
        assert b"Invalid" in proc.stdout
    else:
        assert proc.returncode == 0, proc
        assert child.read_text(encoding="ascii").strip() == expected


def test_other_port_refused_before_startup(tmp_path):
    proc = subprocess.run(
        [
            sys.executable,
            str(REPO / "api/unified_ui_app.py"),
            "--port",
            "8776",
            "--runtime-dir",
            "runtime",
            "--conversations-root",
            "conversations",
        ],
        cwd=tmp_path,
        env={k: v for k, v in os.environ.items() if k != FLAG},
        capture_output=True,
        timeout=30,
    )
    assert proc.returncode != 0 and b"must match selected_binding" in proc.stderr
    assert not (tmp_path / "runtime").exists()
