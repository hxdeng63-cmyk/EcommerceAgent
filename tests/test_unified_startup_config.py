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
    New-Item -ItemType File -Path attempted.txt | Out-Null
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
        (None, ' \t{\r\n"enable_v2"\t:\r\ntrue \t}\n', "1"),
        pytest.param(None, '{\u00a0"enable_v2":true}', None, id="nbsp-after-open"),
        pytest.param(None, '{"enable_v2":true}\f', None, id="form-feed-after-close"),
        pytest.param(None, '\v{"enable_v2":true}', None, id="leading-vertical-tab"),
        pytest.param(None, '{"enable_v2"\u2003:true}', None, id="em-space-before-colon"),
        pytest.param(None, '{"enable_v2":\u0085true}', None, id="next-line-before-value"),
        pytest.param(None, '{"enable_v2":true\u2028}', None, id="line-separator-after-value"),
        ("0", "default", "0"),
        ("1", '{"enable_v2": false}', "1"),
        (None, '{"enable_v2": false}', "0"),
        (None, None, "unset"),
        ("0", "{", "0"),
        ("1", "{", "1"),
        ("invalid", "default", None),
        ("  ", "default", None),
        (None, '{"enable_v2": "false"}', None),
        (None, '{"enable_v2":1}', None),
        (None, '{"enable_v2":true,"other":false}', None),
        (None, '{"enable_v2":True}', None),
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
            (tmp_path / path).write_bytes(config.encode("utf-8-sig"))
    env = dict(os.environ, TEST_PYTHON=sys.executable)
    env.pop(FLAG, None)
    env.pop("ORIGINAL_FLAG", None)
    if flag is not None:
        env[FLAG] = env["ORIGINAL_FLAG"] = flag
    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", HARNESS],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        timeout=20,
    )
    child = tmp_path / "child.txt"
    if expected is None:
        assert proc.returncode == 1, proc
        assert not (tmp_path / "attempted.txt").exists()
        assert not child.exists()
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
