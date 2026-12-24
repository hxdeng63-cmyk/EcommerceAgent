"""Doris Stream Load 安全传输模块（纯逻辑，可 mock 单测；不触网不落盘）。

安全契约（D06 hold 修复 round2，对应 D06-security-review-1 B1/B2/NB-01/02）：
- 认证仅经 stdin（curl --config -，docker -i）；本模块不写任何含 auth 的宿主文件。
- FE 响应头写入容器内专用有界 tmpfs（--tmpfs /tmp:rw,noexec,nosuid,size=1m），
  cat 进 stdout 后立即 rm；容器 --rm + 失败时按精确容器名 docker rm -f 回收。
  scratch 为容器临时层（--rm 即毁），非宿主持久证据。
- curl 有硬超时：--connect-timeout/--max-time（< 宿主 TimeoutExpired），孤儿窗口有界。
- 值级脱敏大小写不敏感 + 递归 dict/list；ErrorURL 剥 query/fragment/userinfo（保留 host/path）。
- 永久证据只存白名单字段与无 userinfo 重建 URL；错误对象仅布尔/允许值，不含恶意 host/path 原文。
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import uuid
from urllib.parse import urlparse

ALLOWED_BE_HOST = "172.20.0.3"
ALLOWED_BE_PORT = 8040
ALLOWED_SCHEME = "http"
CURL_CONNECT_TIMEOUT = 10
CURL_MAX_TIME = 1740  # < 宿主 subprocess timeout=1800
ERROR_KEYS = {"Status", "note", "reason", "stage", "redirect_checks", "error_key"}

RESPONSE_ALLOW = (
    "Status",
    "TxnId",
    "Label",
    "Message",
    "NumberTotalRows",
    "NumberLoadedRows",
    "NumberFilteredRows",
    "NumberUnselectedRows",
    "LoadBytes",
    "LoadTimeMs",
    "ErrorURL",
    "TwoPhaseCommit",
    "Comment",
)

# 大小写不敏感子串标记（lower 形态；B1）
SENSITIVE_MARKERS_LOWER = (
    "token",
    "sessionid",
    "session_id",
    "cookie",
    "accesskey",
    "access_key",
    "apikey",
    "api_key",
    "signature",
    "sig=",
    "secret",
    "password",
    "passwd",
    "credential",
    "authorization",
    "bearer ",
    "authz",
    "private_key",
    "auth=",
    "pwd=",
)


def build_stdin_config(user: str, password: str, label: str, table: str, url: str) -> str:
    """构造 curl --config 内容（仅内存；调用方经 subprocess input 传入）。"""
    auth = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()
    return (
        f'header = "Authorization: {auth}"\n'
        f'header = "label: {label}"\n'
        'header = "Expect: 100-continue"\n'
        'header = "column_separator: ,"\n'
        'header = "enclose: \\""\n'
        'header = "escape: \\\\"\n'
        'header = "max_filter_ratio: 0"\n'
        'request = "PUT"\n'
        'upload-file = "/chunk.csv"\n'
        f'url = "{url}"\n'
        "silent\nshow-error\n"
    )


def parse_fe_redirect(stdout: str) -> tuple[int, str | None]:
    """从容器 stdout（curl -D 进内存的响应头）解析 (fe_status, location)。"""
    if "CURL_EXIT=0" not in stdout:
        return 0, None
    hdrs = stdout.split("CURL_EXIT=0", 1)[1]
    status_line = next((line for line in hdrs.splitlines() if line.strip().upper().startswith("HTTP/")), "")
    fe_status = int(status_line.split()[1]) if status_line else 0
    loc = next(
        (line.split(":", 1)[1].strip() for line in hdrs.splitlines() if line.lower().startswith("location:")), None
    )
    return fe_status, loc


def validate_redirect(location: str, table: str, db: str = "commerce_dw") -> dict:
    """白名单校验（显式端口必须）+ 剥 userinfo 重建。

    拒绝对象仅含布尔/允许值 checks 与枚举 reason——不含恶意 host/path/scheme 原文/原始 location。
    """
    expected_path = f"/api/{db}/{table}/_stream_load"
    checks = {
        "scheme": ALLOWED_SCHEME,
        "host": ALLOWED_BE_HOST,
        "port": ALLOWED_BE_PORT,
        "explicit_port": False,
        "scheme_ok": False,
        "host_ok": False,
        "port_ok": False,
        "path_ok": False,
        "no_query": False,
        "no_fragment": False,
        "had_userinfo": False,
    }
    if not isinstance(location, str):
        return {"ok": False, "reason": "url_parse_error", "checks": checks, "be_url": None}
    try:
        u = urlparse(location)
    except Exception:
        return {"ok": False, "reason": "url_parse_error", "checks": checks, "be_url": None}
    try:
        port_val = u.port  # 非数字端口在此抛 ValueError
    except ValueError:
        return {"ok": False, "reason": "port_not_whitelisted", "checks": checks, "be_url": None}
    netloc = u.netloc or ""
    host_part = netloc.rsplit("@", 1)[-1]
    explicit_port = (":" in host_part.rsplit("]", 1)[-1]) if host_part else False
    checks["explicit_port"] = explicit_port
    checks["had_userinfo"] = bool(u.username or u.password)
    checks["scheme_ok"] = u.scheme == ALLOWED_SCHEME
    checks["host_ok"] = u.hostname == ALLOWED_BE_HOST
    checks["port_ok"] = explicit_port and port_val == ALLOWED_BE_PORT  # NB-01：缺省端口不臆作 8040
    checks["path_ok"] = (u.path or "") == expected_path
    checks["no_query"] = not u.query
    checks["no_fragment"] = not u.fragment
    if not all(
        (
            checks["scheme_ok"],
            checks["host_ok"],
            checks["port_ok"],
            checks["path_ok"],
            checks["no_query"],
            checks["no_fragment"],
        )
    ):
        reason = (
            "scheme_not_http"
            if not checks["scheme_ok"]
            else "host_not_whitelisted"
            if not checks["host_ok"]
            else "port_not_whitelisted"
            if not checks["port_ok"]
            else "path_mismatch"
            if not checks["path_ok"]
            else "query_present"
            if not checks["no_query"]
            else "fragment_present"
        )
        return {"ok": False, "reason": reason, "checks": checks, "be_url": None}
    be_url = f"{ALLOWED_SCHEME}://{ALLOWED_BE_HOST}:{ALLOWED_BE_PORT}{u.path}"  # userinfo 剥除
    return {"ok": True, "reason": None, "checks": checks, "be_url": be_url}


def new_container_name(label: str) -> str:
    """每次调用的独立安全容器名（失败回收按精确名）。"""
    suffix = uuid.uuid4().hex[:8]
    safe = re.sub(r"[^A-Za-z0-9_.-]", "-", label)[:40]
    return f"d06sl-{safe}-{suffix}"


def docker_cmds(csv_path: str, container_name: str, network: str = "commerce-doris_net") -> tuple[list, list]:
    """两步 docker 命令（B2）：
    - 认证全部经 stdin（-i + curl --config -）；
    - 头文件写容器内专用有界 tmpfs（--tmpfs /tmp:rw,noexec,nosuid,size=1m）；
    - curl 硬超时 --connect-timeout/--max-time（< 宿主 timeout）；
    - 独立容器名（失败按精确名 docker rm -f 回收）。"""
    step1_tail = (
        f"curl --connect-timeout {CURL_CONNECT_TIMEOUT} --max-time {CURL_MAX_TIME} "
        "--config - -D /tmp/h.txt -o /dev/null; echo CURL_EXIT=$?; "
        "cat /tmp/h.txt; rm -f /tmp/h.txt"
    )
    step2_tail = f"curl --connect-timeout {CURL_CONNECT_TIMEOUT} --max-time {CURL_MAX_TIME} --config -"
    common = [
        "docker",
        "run",
        "--rm",
        "-i",
        "--name",
        container_name,
        "--network",
        network,
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=1m",
        "-v",
        f"{csv_path}:/chunk.csv:ro",
        "--entrypoint",
        "sh",
        "curlimages/curl:8.10.1",
        "-c",
    ]
    return common + [step1_tail], common + [step2_tail]


def cleanup_container(container_name: str) -> dict:
    """按精确容器名回收（结构化返回；不打印 docker stdout/stderr 原文）。"""
    import subprocess

    r = subprocess.run(["docker", "rm", "-f", container_name], capture_output=True, text=True, timeout=120)
    return {"cleanup_container": container_name, "exit_code": r.returncode, "recovered": r.returncode == 0}


def _scrub_str(v: str) -> str:
    low = v.lower()
    if any(m in low for m in SENSITIVE_MARKERS_LOWER):
        return "<redacted:sensitive-marker>"
    if v.startswith(("http://", "https://")) and ("@" in (urlparse(v).netloc or "")):
        return "<redacted:userinfo-url>"
    return v


def _scrub_value(v):
    """递归脱敏（B1）：dict/list 逐值处理；命中整值替换。"""
    if isinstance(v, dict):
        return {k: _scrub_value(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_scrub_value(x) for x in v]
    if isinstance(v, str):
        return _scrub_str(v)
    return v


def strip_url_parts(v: str) -> str:
    """URL 类白名单字段：剥 query/fragment/userinfo（保留 scheme/host/path）。NB-03 从严取舍。"""
    try:
        u = urlparse(v)
        if u.scheme and u.netloc:
            return f"{u.scheme}://{u.hostname}" + (f":{u.port}" if u.port else "") + (u.path or "")
    except Exception:
        pass
    return v


def sanitize_load_response(raw_stdout: str) -> dict:
    """白名单字段 + 值级脱敏 + original_bytes_sha256（脱敏件≠原始，明确标记）。
    业务状态/计数保留有意义值；ErrorURL 剥 query/fragment/userinfo。"""
    orig_bytes = raw_stdout.encode("utf-8", errors="replace")
    orig_sha = hashlib.sha256(orig_bytes).hexdigest()
    try:
        i = raw_stdout.find("{")
        j = json.loads(raw_stdout[i:])
    except Exception:
        return {"Status": "BE_RESPONSE_UNPARSEABLE", "original_bytes_sha256": orig_sha, "sanitized": True}
    if not isinstance(j, dict):
        return {"Status": "BE_RESPONSE_UNPARSEABLE", "original_bytes_sha256": orig_sha, "sanitized": True}
    out = {}
    for k in RESPONSE_ALLOW:
        if k not in j:
            continue
        v = j[k]
        if k == "ErrorURL" and isinstance(v, str):
            v = strip_url_parts(v)
            if any(m in v.lower() for m in SENSITIVE_MARKERS_LOWER):
                v = "<redacted:sensitive-marker>"
            out[k] = v
            continue
        out[k] = _scrub_value(v)
    out["original_bytes_sha256"] = orig_sha
    out["sanitized"] = True
    return out


def error_result(status: str, **allowed) -> dict:
    """结构化错误构造：仅白名单键；禁 stdout_tail/headers_tail/query/fragment/原始 location。"""
    base = {"Status": status}
    for k, v in allowed.items():
        if k in ERROR_KEYS:
            base[k] = v
    return base
