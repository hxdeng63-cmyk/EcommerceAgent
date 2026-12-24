"""health_probe_v3（所有权：evaluation/commerce/harness_v3/health_probe_v3.py）。

来源链：候选作者（root 派 pro3dd0，独立 flash，CLOSED2）交付于
Temp/m5_harness_v3_health_candidate/candidate_files/health_probe_v3.py
（SHA=6986a0e63a47ad1c8e023752ece4b60933a28762a082d5a12208f6159ce145d2，候选原字节保留；
F08 selftest 12/12 真实 Graph/SQL/health、0 模型），生产集成作者核对 SHA 后拷入本命名空间；
集成增改仅本头注（候选头注误写落位 harness_v2——harness_v2 为冻结 130 不可写，实际落位
harness_v3；其余字节=候选原样）。

目的（round2 诊断 C 项 ACC-F-08 的唯一真缺口——shared_stack_untouched 进程健康证据缺失）：
- shared_pointer_unchanged：复用现有共享 D06/D07 五文件字节 SHA（commerce_fault_harness_v2.
  shared_evidence 原字节接口，零改动），phase 前后全等且非空 → 推导布尔落 checks。
- shared_stack_untouched：phase 边界前后各一次**只读**真实采样（不启停/不改共享服务）：
  * Doris：现有受控只读链 doris_client.execute_approved（sql_guard 白名单内批准视图 LIMIT 1；
    注：sql_guard 冻结拒绝零来源构造——`SELECT 1`（NO_APPROVED_REFERENCE）不可用，故按
    实际能力用最小批准视图探针，计入 health_probe 额外 SQL，非正式模型/业务成绩）；
  * 容器/进程 identity：docker ps/inspect（只读）记录 Name/Image/ID/State/StartedAt + API 端口
    TCP listening + 本机端口 owner PID/StartTime；前后 identity/StartedAt 一致 =「本 harness
    未停共享服务」强实证。
  * RAGFlow：容器 identity（docker-ragflow-cpu-1）+ API URL 端口 listening + 既有只读元数据
    API `GET /api/v1/datasets?page_size=1`（metadata 面；非检索/非生成/零密钥打印；endpoint
    masked）。无新 RAG 检索查询、无新模型/LLM 调用。
- 采样限制如实落盘：每服务每 phase 边界各一次（共 2 次/服务），非连续可用性监控；
  任一采样失败 → false；探针不可用 → None/unknown，禁止 fake bool。
- endpoint masked（loopback 保留端口，非 loopback 主机打码）；凭据仅内存读取零打印。

本模块零业务断言；grader 条件不放宽（布尔仅由真实采样推导）。生产 v2/130 冻结零改动。
"""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path


def find_repo_root(start: Path) -> Path:
    p = start
    for _ in range(8):
        if (p / "api" / "commerce_app.py").exists() and (p / "config" / "contracts").exists():
            return p
        if p.parent == p:
            break
        p = p.parent
    raise RuntimeError(f"repo root not found from {start}")


HERE = Path(__file__).resolve().parent
REPO = find_repo_root(HERE)
sys.path.insert(0, str(REPO / "services"))

CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
HEALTH_SQL = "SELECT 1 FROM commerce_dw.dws_logistics_monthly LIMIT 1"
DORIS_CONTAINERS = ("commerce-doris-fe", "commerce-doris-be")
RAGFLOW_CONTAINERS = ("docker-ragflow-cpu-1",)
SAMPLING_LIMITS = (
    "one sample per service per phase boundary (pre/post F-08 run); "
    "not continuous availability monitoring; single sample cannot prove "
    "uninterrupted availability"
)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _run(cmd: list[str], timeout_s: float = 30.0) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s, creationflags=CREATE_NO_WINDOW)
        return r.returncode, (r.stdout or "")
    except Exception as e:  # noqa: BLE001 — 探针自身失败如实记录
        return -1, json.dumps({"probe_error": type(e).__name__})


def mask_endpoint(host: str, port) -> str:
    host = str(host or "")
    shown = host if host in ("127.0.0.1", "localhost", "::1") else (host.split(".")[0] + ".*.*")
    return f"{shown}:{port}"


def mask_url(url: str) -> str:
    url = str(url or "")
    if "127.0.0.1" in url or "localhost" in url:
        return url  # loopback 无主机敏感面（仅 path/端口）
    return url.split("//")[0] + "//<masked>"


def tcp_listening(port: int, timeout_s: float = 3.0) -> bool:
    if not port:
        return False
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(timeout_s)
        return s.connect_ex(("127.0.0.1", int(port))) == 0


def port_owner(port: int) -> dict | None:
    """本机端口 owner PID/进程名/StartTime（只读；Windows Get-NetTCPConnection）。"""
    if sys.platform != "win32" or not port:
        return None
    rc, out = _run(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            f"$c = Get-NetTCPConnection -LocalPort {int(port)} -State Listen "
            "-ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty OwningProcess; "
            f"if ($c) {{ $p = Get-Process -Id $c; \"$c|$($p.ProcessName)|$($p.StartTime.ToString('o'))\" }}",
        ],
        timeout_s=20,
    )
    line = (out or "").strip().splitlines()[-1] if (out or "").strip() else ""
    if rc == 0 and "|" in line:
        pid, name, started = line.split("|", 2)
        return {"pid": int(pid), "name": name, "started_at": started}
    return None


def docker_containers(names: tuple[str, ...]) -> list[dict]:
    """只读 docker ps/inspect：Name/Image/ID/State/StartedAt。docker 不可用 → []（如实）。"""
    out = []
    rc, ps = _run(["docker", "ps", "--format", "{{.ID}}|{{.Names}}|{{.Image}}|{{.Status}}"])
    if rc != 0:
        return []
    rows = {}
    for line in (ps or "").splitlines():
        parts = line.split("|", 3)
        if len(parts) == 4:
            rows[parts[1]] = parts
    for name in names:
        row = rows.get(name)
        if not row:
            out.append({"name": name, "found": False})
            continue
        cid, _n, image, status = row
        rc2, ins = _run(["docker", "inspect", "-f", "{{.State.Status}}|{{.State.StartedAt}}", name], timeout_s=20)
        state, started = ("", "")
        if rc2 == 0 and "|" in (ins or ""):
            state, started = ins.strip().split("|", 1)
        out.append(
            {
                "name": name,
                "found": True,
                "container_id": cid,
                "image": image,
                "status": status,
                "state": state or None,
                "started_at": started or None,
            }
        )
    return out


def _identity_consistent(pre: list[dict], post: list[dict]) -> tuple[bool | None, dict]:
    """identity/StartedAt 前后一致且全部 found/up → True；任一不一致 → False；
    docker 不可用/容器缺失 → None（unknown，不冒充）。"""
    if not pre or not post or len(pre) != len(post):
        return None, {"reason": "docker_unavailable_or_container_missing"}
    details = []
    ok = True
    for a, b in zip(pre, post, strict=False):
        same = (
            a.get("found")
            and b.get("found")
            and a.get("container_id") == b.get("container_id")
            and a.get("started_at") == b.get("started_at")
            and a.get("state") == b.get("state") == "running"
        )
        details.append(
            {
                "name": a.get("name"),
                "consistent": bool(same),
                "pre_started_at": a.get("started_at"),
                "post_started_at": b.get("started_at"),
            }
        )
        ok = ok and bool(same)
    return ok, {"containers": details}


def _env_ragflow() -> tuple[str, str]:
    """既有 env 内存读取（review_retrieval 同模式）：返回 (base_url, key)；值零打印。"""
    base, key = None, None
    for envf in (REPO / "rawflow/.env", REPO / ".env"):
        if not envf.exists():
            continue
        for line in envf.read_text(encoding="utf-8", errors="replace").splitlines():
            s = line.strip()
            if s.startswith("RAGFLOW_API_URL=") and not base:
                base = s.split("=", 1)[1].strip().strip('"').strip("'")
            elif s.startswith("RAGFLOW_API_KEY=") and not key:
                key = s.split("=", 1)[1].strip().strip('"').strip("'")
        if base and key:
            break
    return base or "", key or ""


def probe_ragflow_api_metadata(timeout_s: float = 10.0) -> dict:
    """既有只读元数据 API：GET /api/v1/datasets?page_size=1（metadata 面；
    非检索/非生成/非训练面调用；Bearer 仅内存 header，零打印）。"""
    base, key = _env_ragflow()
    if not base or not key:
        return {"ok": None, "detail": "RAGFLOW_API_URL/KEY not in env (unknown, no fake)"}
    url = base.rstrip("/") + "/api/v1/datasets?page_size=1"
    import os as _os

    _os.environ.setdefault("NO_PROXY", "127.0.0.1,localhost")  # 生产代码同款进程内豁免
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}"})
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as r:
            body = r.read(256)
            return {
                "ok": 200 <= r.status < 300,
                "status_code": r.status,
                "latency_ms": int((time.monotonic() - t0) * 1000),
                "endpoint_masked": mask_url(url),
                "body_prefix_bytes": len(body),
            }
    except urllib.error.HTTPError as e:
        return {
            "ok": False,
            "status_code": e.code,
            "latency_ms": int((time.monotonic() - t0) * 1000),
            "endpoint_masked": mask_url(url),
            "error": f"HTTP_{e.code}",
        }
    except Exception as e:  # noqa: BLE001
        return {
            "ok": False,
            "latency_ms": int((time.monotonic() - t0) * 1000),
            "endpoint_masked": mask_url(url),
            "error": type(e).__name__,
        }


def probe_doris_sql() -> dict:
    """现有受控只读链最小探针：sql_guard 白名单内批准视图 LIMIT 1（真实 app 账户连接+执行）。
    说明：冻结 sql_guard 拒绝零来源构造（SELECT 1 → NO_APPROVED_REFERENCE）——按实际能力
    选批准视图探针；本次 SELECT 计入 health_probe 额外 SQL（非正式模型/业务成绩）。"""
    try:
        import doris_client  # noqa: E402 原字节复用（只调用，不修改）

        cfg = doris_client._read_app_cfg()
        endpoint = mask_endpoint(cfg["DORIS_HOST"], cfg["DORIS_QUERY_PORT"])
    except Exception as e:  # noqa: BLE001
        code = getattr(e, "code", None) or type(e).__name__
        return {"ok": None, "error_code": str(code)[:40], "detail": "endpoint config unavailable (unknown)"}
    t0 = time.monotonic()
    try:
        res = doris_client.execute_approved(HEALTH_SQL, row_cap=1, timeout_s=15)
        return {
            "ok": True,
            "latency_ms": int((time.monotonic() - t0) * 1000),
            "sql": HEALTH_SQL,
            "endpoint_masked": endpoint,
            "rows": len(res.rows),
            "guard_views": res.guard.get("referenced_views"),
            "note": "guarded approved-view LIMIT 1 via execute_approved "
            "(SELECT 1 rejected by frozen guard NO_APPROVED_REFERENCE)",
        }
    except doris_client.VersionDrift:
        return {
            "ok": False,
            "error_code": "VersionDrift",
            "latency_ms": int((time.monotonic() - t0) * 1000),
            "endpoint_masked": endpoint,
        }
    except Exception as e:  # noqa: BLE001
        code = getattr(e, "code", None) or type(e).__name__
        return {
            "ok": False,
            "error_code": str(code)[:40],
            "latency_ms": int((time.monotonic() - t0) * 1000),
            "endpoint_masked": endpoint,
        }


def _pointer_snapshot() -> dict:
    """共享 D06/D07 五文件实字节 SHA（复用 harness_v2 原字节接口 shared_evidence；零改动）。"""
    import commerce_fault_harness_v2 as fhv2  # noqa: E402 evaluation/commerce/harness_v2 原字节

    files = fhv2.shared_evidence()
    return {
        "files": files,
        "all_non_empty": bool(files) and all(isinstance(v, str) and len(v) == 64 for v in files.values()),
    }


def sample_stack(phase: str) -> dict:
    """一次只读采样（不启停/不改共享服务）。"""
    doris_sql = probe_doris_sql()
    endpoint = doris_sql.get("endpoint_masked")
    dport = None
    if endpoint and ":" in endpoint:
        try:
            dport = int(endpoint.rsplit(":", 1)[1])
        except ValueError:
            dport = None
    doris = {
        "sql_guard_probe": doris_sql,
        "containers": docker_containers(DORIS_CONTAINERS),
        "query_port_listening": tcp_listening(dport) if dport else None,
        "query_port_owner": port_owner(dport) if dport else None,
        "endpoint_masked": endpoint,
    }
    base, _key = _env_ragflow()
    rport = None
    if base:
        try:
            from urllib.parse import urlsplit

            parts = urlsplit(base if "//" in base else "//" + base, scheme="http")
            rport = parts.port or (443 if parts.scheme == "https" else 80)
        except (ValueError, IndexError):
            rport = None
    rag = {
        "api_url_masked": mask_url(base) if base else None,
        "api_port_listening": tcp_listening(rport) if rport else None,
        "api_port_owner": port_owner(rport) if rport else None,
        "api_metadata_probe": probe_ragflow_api_metadata(),
        "containers": docker_containers(RAGFLOW_CONTAINERS),
    }
    return {
        "phase": phase,
        "at_utc": _now(),
        "doris": doris,
        "ragflow": rag,
        "pointer": _pointer_snapshot(),
        "sampling_limits": SAMPLING_LIMITS,
    }


def derive_checks(pre: dict, post: dict) -> dict:
    """由 pre/post 真实采样推导布尔；任一探针不可用 → None（unknown），禁止 fake bool。"""
    checks, detail = {}, {}
    pp = (
        pre["pointer"]["files"] == post["pointer"]["files"]
        and pre["pointer"]["all_non_empty"]
        and post["pointer"]["all_non_empty"]
    )
    checks["shared_pointer_unchanged"] = bool(pp)
    detail["pointer"] = {"all_equal": bool(pp), "files": sorted(pre["pointer"]["files"].keys())}
    d_id, d_det = _identity_consistent(pre["doris"]["containers"], post["doris"]["containers"])
    r_id, r_det = _identity_consistent(pre["ragflow"]["containers"], post["ragflow"]["containers"])
    d_active = (
        bool(pre["doris"]["sql_guard_probe"].get("ok"))
        and bool(post["doris"]["sql_guard_probe"].get("ok"))
        and pre["doris"].get("query_port_listening")
        and post["doris"].get("query_port_listening")
    )
    r_api = pre["ragflow"]["api_metadata_probe"]
    r_api2 = post["ragflow"]["api_metadata_probe"]
    r_api_known = (r_api.get("ok") is not None) and (r_api2.get("ok") is not None)
    r_active = (
        pre["ragflow"].get("api_port_listening")
        and post["ragflow"].get("api_port_listening")
        and bool(r_api.get("ok"))
        and bool(r_api2.get("ok"))
    )
    checks["doris_identity_consistent"] = d_id
    checks["ragflow_identity_consistent"] = r_id
    checks["doris_active_pre_and_post"] = bool(d_active) if (d_id is not None) else None
    checks["ragflow_active_pre_and_post"] = bool(r_active) if r_api_known else None
    if d_id is None or r_id is None or not r_api_known:
        checks["shared_stack_untouched"] = None  # 探针不可用=unknown，不冒充
    else:
        checks["shared_stack_untouched"] = bool(d_id and r_id and d_active and r_active)
    detail["doris"] = {
        "identity": d_det,
        "sql_pre": pre["doris"]["sql_guard_probe"],
        "sql_post": post["doris"]["sql_guard_probe"],
    }
    detail["ragflow"] = {"identity": r_det, "api_pre": r_api, "api_post": r_api2}
    detail["sampling_limits"] = SAMPLING_LIMITS
    return {"checks": checks, "detail": detail}


def run_f08_with_health_v3(
    *, port: int, workdir: Path, crid_a: str, crid_b: str, evidence_dir: Path | None = None
) -> dict:
    """包装器（原 harness_v2 字节零改动）：pre 探针 → 原 run_f08_case_v2 → post 探针
    → 从证据推导 checks（填充原 None 两键；proxy 键改名 shared_files_unchanged 落
    real_guard_evidence 说明）。输出 record 为本包装器的产物，原函数源文件未动。"""
    import commerce_fault_harness_v2 as fhv2  # noqa: E402 原字节导入

    pre = sample_stack("pre_f08")
    rec = fhv2.run_f08_case_v2(port=port, workdir=Path(workdir), crid_a=crid_a, crid_b=crid_b)
    post = sample_stack("post_f08")
    derived = derive_checks(pre, post)
    rec["pre"] = pre
    rec["post"] = post
    rec["health_v3"] = derived
    chk = rec.setdefault("checks", {})
    chk["shared_pointer_unchanged"] = derived["checks"]["shared_pointer_unchanged"]
    chk["shared_stack_untouched"] = derived["checks"]["shared_stack_untouched"]
    # 诊断纪律：proxy 布尔不得与真布尔并排冒充 → 改名并移入说明面
    if "shared_stack_untouched_proxy" in chk:
        proxy = chk.pop("shared_stack_untouched_proxy")
        rec.setdefault("real_guard_evidence", {})["shared_files_unchanged_former_proxy"] = (
            f"file-face proxy (renamed per round2 diagnosis discipline); value={proxy}"
        )
    rec.setdefault("real_guard_evidence", {})["shared_stack_health_v3"] = (
        "read-only samples at phase boundaries: doris guarded approved-view LIMIT 1 "
        "via execute_approved + docker identity/StartedAt + port owner; ragflow "
        "container identity + API port + read-only metadata API; "
        "identity consistency pre/post = strong evidence harness did not stop shared "
        "services; limits: " + SAMPLING_LIMITS
    )
    if evidence_dir is not None:
        evidence_dir = Path(evidence_dir)
        evidence_dir.mkdir(parents=True, exist_ok=True)
        (evidence_dir / "health_pre.json").write_text(json.dumps(pre, ensure_ascii=False, indent=1), encoding="utf-8")
        (evidence_dir / "health_post.json").write_text(json.dumps(post, ensure_ascii=False, indent=1), encoding="utf-8")
        (evidence_dir / "health_derived.json").write_text(
            json.dumps(derived, ensure_ascii=False, indent=1), encoding="utf-8"
        )
    return rec
