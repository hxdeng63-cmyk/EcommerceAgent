"""D02 冒烟：Doris FE/BE 健康、账户/GRANT、Stream Load（ETL runner 内网）、只读拒写、重启持久化。

用法：.venv-commerce/Scripts/python.exe scripts/smoke/doris_smoke.py [--phase all]
纪律：凭据仅运行时读 deploy/doris/.env.local，绝不打印/落盘；失败留证据退出非 0。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import mysql.connector

REPO = Path(__file__).resolve().parents[2]
OUTD = REPO / "docs" / "implementation" / "D02"
ART = OUTD / "artifacts"
ENV_LOCAL = REPO / "deploy" / "doris" / ".env.local"
COMPOSE = REPO / "deploy" / "doris" / "docker-compose.yml"
PROJECT = "commerce-doris"


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sh(cmd: list[str], timeout: int = 600, input_text: str | None = None):
    r = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        input=input_text if input_text is not None else None,
    )
    return r.returncode, r.stdout, r.stderr


def load_env_local() -> dict:
    env = {}
    for line in ENV_LOCAL.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def save_env_local(env: dict) -> None:
    keys = [
        "DORIS_HOST",
        "DORIS_QUERY_PORT",
        "DORIS_HTTP_PORT",
        "DORIS_BE_HTTP_PORT",
        "DORIS_PROJECT",
        "DORIS_ROOT_PASSWORD",
        "DORIS_ETL_USER",
        "DORIS_ETL_PASSWORD",
        "DORIS_APP_USER",
        "DORIS_APP_PASSWORD",
    ]
    ENV_LOCAL.write_text(
        "# D02 本机真实凭据（不入库）\n" + "\n".join(f"{k}={env.get(k, '')}" for k in keys) + "\n", encoding="utf-8"
    )


def ensure_passwords(env: dict) -> dict:
    changed = False
    for k in ("DORIS_ETL_PASSWORD", "DORIS_APP_PASSWORD"):
        if not env.get(k):
            env[k] = secrets.token_hex(12)
            changed = True
    if changed:
        save_env_local(env)
    return env


def conn(user, password, db=None):
    return mysql.connector.connect(
        host=ENV["DORIS_HOST"],
        port=int(ENV["DORIS_QUERY_PORT"]),
        user=user,
        password=password,
        database=db,
        connection_timeout=15,
    )


def q(cur, sql, args=None):
    cur.execute(sql, args or ())
    cols = [d[0] for d in cur.description] if cur.description else []
    return cols, [dict(zip(cols, r, strict=False)) for r in cur.fetchall()]


EV = {"started_at": now(), "phases": {}}
EXPECTED_PROBE_ROWS = 5


def phase(name):
    def deco(fn):
        def wrapped(*a, **k):
            t0 = time.time()
            print(f"[phase] {name} …", flush=True)
            try:
                out = fn(*a, **k)
                extra = out if isinstance(out, dict) else {"result": str(out)[:200]}
                EV["phases"][name] = {"status": "pass", "seconds": round(time.time() - t0, 1), **extra}
                print(f"[phase] {name}: pass", flush=True)
            except Exception as exc:
                EV["phases"][name] = {
                    "status": "fail",
                    "seconds": round(time.time() - t0, 1),
                    "error": f"{type(exc).__name__}: {str(exc)[:400]}",
                }
                print(f"[phase] {name}: FAIL {type(exc).__name__}: {str(exc)[:200]}", flush=True)
                raise

        return wrapped

    return deco


def docker(args: list, timeout=600, input_text: str | None = None):
    return sh(["docker", *args], timeout=timeout, input_text=input_text)


def compose(args: list, timeout=600, input_text: str | None = None):
    return sh(["docker", "compose", "-p", PROJECT, "-f", str(COMPOSE), *args], timeout=timeout, input_text=input_text)


@phase("precheck")
def phase_precheck():
    code, out, err = compose(["config", "--quiet"])
    assert code == 0, f"compose config 失败: {err[:200]}"
    code, out, _ = docker(["images", "apache/doris", "--format", "{{.Tag}} {{.ID}}"])
    imgs = out.splitlines()
    assert any(t.startswith("fe-4.1.5") for t in imgs) and any(t.startswith("be-4.1.5") for t in imgs), (
        f"镜像未就绪: {imgs}"
    )
    return {"compose_config": "ok", "images": imgs}


@phase("up")
def phase_up():
    code, out, err = compose(["up", "-d"])
    assert code == 0, f"compose up 失败: {err[:300]}\n{out[:300]}"
    # 等 FE 查询端口可连（≤120s）
    deadline = time.time() + 120
    last = None
    while time.time() < deadline:
        try:
            c = conn("root", ENV.get("DORIS_ROOT_PASSWORD", ""))
            c.close()
            return {"compose_up": "ok", "fe_query_ready_seconds": round(120 - (deadline - time.time()), 0)}
        except Exception as e:
            last = str(e)[:120]
            time.sleep(5)
    raise AssertionError(f"FE 未就绪: {last}")


@phase("cluster_health")
def phase_cluster_health():
    c = conn("root", ENV.get("DORIS_ROOT_PASSWORD", ""))
    cur = c.cursor()
    _, rows = q(cur, "SELECT VERSION() AS v")
    version = rows[0]["v"]
    _, fe = q(cur, "SHOW FRONTENDS")
    _, be = q(cur, "SHOW BACKENDS")
    fe_alive = sum(1 for r in fe if str(r.get("Alive")) in ("1", "true", "True"))
    be_alive = sum(1 for r in be if str(r.get("Alive")) in ("1", "true", "True"))
    c.close()
    assert fe_alive >= 1 and be_alive >= 1, f"FE/BE 存活不足 fe={fe_alive} be={be_alive}"
    return {"version": version, "frontends": fe, "backends": be, "fe_alive": fe_alive, "be_alive": be_alive}


@phase("bootstrap_accounts")
def phase_bootstrap_accounts():
    pw_etl, pw_app = ENV["DORIS_ETL_PASSWORD"], ENV["DORIS_APP_PASSWORD"]
    c = conn("root", ENV.get("DORIS_ROOT_PASSWORD", ""))
    cur = c.cursor()
    q(cur, "CREATE DATABASE IF NOT EXISTS commerce_dw")
    q(cur, "CREATE USER IF NOT EXISTS 'commerce_etl'@'%' IDENTIFIED BY %s", [pw_etl])
    q(cur, "GRANT SELECT_PRIV, LOAD_PRIV ON commerce_dw.* TO 'commerce_etl'@'%'")
    q(cur, "CREATE USER IF NOT EXISTS 'commerce_app'@'%' IDENTIFIED BY %s", [pw_app])
    q(cur, "GRANT SELECT_PRIV ON commerce_dw.* TO 'commerce_app'@'%'")
    _, grants_etl = q(cur, "SHOW GRANTS FOR 'commerce_etl'@'%'")
    _, grants_app = q(cur, "SHOW GRANTS FOR 'commerce_app'@'%'")
    # B-05：每轮重建自有验收探针表（仅此表；不动其它对象），使重复运行行数断言稳定
    q(cur, "DROP TABLE IF EXISTS commerce_dw.d02_acceptance_probe")
    q(
        cur,
        "CREATE TABLE commerce_dw.d02_acceptance_probe ("
        "id INT NOT NULL, label VARCHAR(64) NOT NULL, val DOUBLE, dt DATETIME) "
        "DUPLICATE KEY(id) DISTRIBUTED BY HASH(id) BUCKETS 3 "
        "PROPERTIES('replication_num'='1')",
    )
    c.close()
    return {"grants_etl": grants_etl, "grants_app": grants_app, "probe_table": "commerce_dw.d02_acceptance_probe"}


@phase("etl_streamload")
def phase_etl_streamload():
    import base64
    from urllib.parse import urlparse

    sample = ART / "d02_sample.csv"
    ART.mkdir(parents=True, exist_ok=True)
    if not sample.exists():
        sample.write_text(
            "101,acceptance-alpha,3.5,2018-01-05 10:00:00\n"
            "102,acceptance-beta,7.25,2018-02-06 11:30:00\n"
            "103,acceptance-gamma,1.0,2018-03-07 12:45:00\n"
            "104,acceptance-delta,9.75,2018-04-08 13:15:00\n"
            "105,acceptance-epsilon,4.5,2018-05-09 14:20:00\n",
            encoding="ascii",
        )
    sent_label = f"d02_smoke2_{datetime.now().strftime('%H%M%S')}{secrets.token_hex(2)}"
    b64 = base64.b64encode(f"{ENV['DORIS_ETL_USER']}:{ENV['DORIS_ETL_PASSWORD']}".encode()).decode()

    def redact_url(s):
        return re.sub(r"https?://\S+", "[URL-REDACTED]", s)

    def sanitize(text: str) -> str:
        return redact_url(text or "")

    EXPECTED_BE = {
        "scheme": "http",
        "host": "172.20.0.3",
        "port": 8040,
        "path": "/api/commerce_dw/d02_acceptance_probe/_stream_load",
    }

    # ---- 步骤①：FE 真实 stream load 形态探测（Authorization 经 stdin + 显式 Expect: 100-continue）----
    # 实测结论（review-2 B-07 已证）：无 Expect → 200 + FAILED 错误信封（拒绝，非代理）；
    # 带 Expect: 100-continue → 307 + Location（自有 BE，Location 可携带服务端生成的 userinfo）
    probe_label = f"d02_probe_{datetime.now().strftime('%H%M%S')}{secrets.token_hex(2)}"
    cfg_probe = (
        'header = "Authorization: Basic ' + b64 + '"\n'
        'header = "label: ' + probe_label + '"\n'
        'header = "Expect: 100-continue"\n'
        'request = "PUT"\n'
        'url = "http://fe:8030' + EXPECTED_BE["path"] + '"\n'
        "dump-header = /tmp/probe_h.txt\n"
        "output = /tmp/probe_b.txt\n"
        "silent\nshow-error\n"
    )
    code, out, err = docker(
        [
            "run",
            "--rm",
            "-i",
            "--network",
            f"{PROJECT}_net",
            "--entrypoint",
            "sh",
            "curlimages/curl:8.10.1",
            "-c",
            "curl --config -; echo CURL_EXIT=$?; echo ---HDRS---; cat /tmp/probe_h.txt; "
            "echo ---BODYLEN---; wc -c < /tmp/probe_b.txt",
        ],
        timeout=300,
        input_text=cfg_probe,
    )
    assert code == 0, "FE 探测 curl 进程失败: " + sanitize(err)
    hdrs = out.split("---HDRS---", 1)[1].split("---BODYLEN---", 1)[0]
    status_line = next((line for line in hdrs.splitlines() if line.upper().startswith("HTTP/")), "")
    fe_status = int(status_line.split()[1]) if status_line else 0
    loc_raw = next(
        (line.split(":", 1)[1].strip() for line in hdrs.splitlines() if line.lower().startswith("location:")), None
    )
    out.split("---BODYLEN---", 1)[1].strip()
    # 必须实测 307（B-07）：非 307 = FE 行为不符合已知契约，判定失败
    assert fe_status == 307 and loc_raw, (
        f"FE 探测未得 307（status={fe_status}, location_present={bool(loc_raw)}）——FE stream load 契约不符"
    )
    print(f"[fe-probe] status={fe_status} location_present={bool(loc_raw)}", flush=True)

    # ---- 步骤②：Location 内存校验（userinfo 为服务端行为，允许存在，不得因此拒绝）----
    u = urlparse(loc_raw)
    checks = {
        "scheme_ok": u.scheme == EXPECTED_BE["scheme"],
        "host_ok": u.hostname == EXPECTED_BE["host"],  # u.hostname 自动剥离 userinfo
        "port_ok": int(u.port or 8040) == EXPECTED_BE["port"],
        "path_ok": (u.path or "") == EXPECTED_BE["path"],
        "query_empty": (u.query or "") == "",
        "fragment_empty": (u.fragment or "") == "",
    }
    assert all(checks.values()), "307 Location 校验失败（拒绝该目标）: " + json.dumps(checks)
    # 剥离 userinfo，重建不含任何认证信息的 BE 地址（raw loc 不落盘）
    be_url = f"{u.scheme}://{u.hostname}:{u.port}{EXPECTED_BE['path']}"
    userinfo_present = "@" in (u.netloc or "")
    route = "via_fe_307（Location 六项校验通过；userinfo 服务端行为已剥离；重建无认证 BE URL 后直连加载）"
    loc_record = {
        "validated": checks,
        "userinfo_present": userinfo_present,
        "raw_location_persisted": False,
        "raw_length_chars": len(loc_raw),
    }
    ev_probe = {
        "fe_probe_status": fe_status,
        "location_present": True,
        "expect_sent": "100-continue",
        "fe_behavior_conclusion": (
            "带 Expect: 100-continue → 307 跳转自有 BE；"
            "无 Expect → 200 FAILED 错误信封（拒绝，非代理）——review-2 B-07 订正"
        ),
        "probe_note": "探测请求无上传体 → 不产生数据加载",
        "route": route,
        "be_url_rebuilt": be_url,
        "location_record": loc_record,
    }

    # 归档探测头：剥除 Location 的 userinfo（不落盘原始值）
    def _scrub_location(line: str) -> str:
        if line.lower().startswith("location:"):
            lu = urlparse(line.split(":", 1)[1].strip())
            if "@" in (lu.netloc or ""):
                return "Location: " + f"{lu.scheme}://{lu.hostname}:{lu.port}{lu.path}"
        return line

    hdrs_scrubbed = "\n".join(_scrub_location(line) for line in hdrs.splitlines())
    (ART / "d02_fe_probe_headers.txt").write_text(hdrs_scrubbed, encoding="utf-8")

    # ---- 步骤③：真正加载（config upload-file 上传；实际发送 sent_label；校验服务端 Label）----
    cfg_load = (
        'header = "Authorization: Basic ' + b64 + '"\n'
        'header = "label: ' + sent_label + '"\n'
        'header = "column_separator: ,"\n'
        'header = "Expect:"\n'
        'request = "PUT"\n'
        f'upload-file = "/sample.csv"\n'
        f'url = "{be_url}"\n'
        "silent\nshow-error\n"
    )
    code, out, err = docker(
        [
            "run",
            "--rm",
            "-i",
            "--network",
            f"{PROJECT}_net",
            "-v",
            f"{sample}:/sample.csv:ro",
            "--entrypoint",
            "sh",
            "curlimages/curl:8.10.1",
            "-c",
            "curl --config -",
        ],
        timeout=300,
        input_text=cfg_load,
    )
    assert code == 0, "加载 curl 进程失败: " + sanitize(err)
    try:
        j = json.loads(out)
    except Exception as err:
        raise AssertionError("BE 响应非 JSON: " + sanitize(out)[:200] + " err=" + sanitize(err)[:120]) from err
    assert j.get("Status") == "Success", "Stream Load 未成功: " + sanitize(json.dumps(j, ensure_ascii=False))[:300]
    server_label = j.get("Label")
    assert server_label == sent_label, f"服务端 Label 与发送不一致: sent={sent_label} server={server_label}"
    assert int(j.get("NumberLoadedRows", 0)) == 5, f"加载数不符: {j.get('NumberLoadedRows')}"

    resp_path = ART / "d02_streamload_resp_be_direct.json"
    resp_path.write_text(json.dumps(j, indent=1, ensure_ascii=False), encoding="utf-8")
    # 探测头已在步骤②以 userinfo 脱敏版归档（此处不再写原始头）

    global EXPECTED_PROBE_ROWS
    EXPECTED_PROBE_ROWS = 5
    ev = {
        "sent_label": sent_label,
        "server_label": server_label,
        "label_match": True,
        "fe_probe": ev_probe,
        "route": route,
        "backend_address_used": (
            f"{EXPECTED_BE['scheme']}://{EXPECTED_BE['host']}:{EXPECTED_BE['port']}"
            " → 容器 172.20.0.3（commerce-doris-be）"
        ),
        "path": route,
        "fe_to_be_reachability": {
            "conclusion": (
                "FE→BE Stream Load 可达性成立：FE(Expect:100-continue) → 307 Location → "
                "host=172.20.0.3 port=8040 path 精确匹配（六项校验全过）→ 以重建 URL 真实载入 "
                "5 行成功（本相位步骤③，同一 label 回显）"
            ),
            "evidence": "phases.etl_streamload.fe_probe + 本次加载响应（Status=Success, NumberLoadedRows=5）",
        },
        "fe_behavior_conclusion": (
            "FE 无 Expect → 200 + FAILED 错误信封（拒绝，非代理转发）；"
            "FE 带 Expect: 100-continue → 307 跳转自有 BE（review-2 B-07 订正；"
            "早期『200 代理』表述作废）"
        ),
        "response_archived": str(resp_path.relative_to(REPO)),
        "response_sha256": hashlib.sha256(resp_path.read_bytes()).hexdigest(),
        "number_loaded_rows": j.get("NumberLoadedRows"),
        "number_total_rows": j.get("NumberTotalRows"),
        "number_filtered_rows": j.get("NumberFilteredRows"),
        "number_unselected_rows": j.get("NumberUnselectedRows"),
        "txn_id": j.get("TxnId"),
        "expected_probe_rows_after_load": EXPECTED_PROBE_ROWS,
        "runner": "curlimages/curl:8.10.1（同网络 ETL runner；auth 经 curl --config stdin，无 argv 凭据）",
        "error_sanitization": "所有错误/日志经 URL 脱敏；原始 Location/头/异常/配置不落盘（归档头已剥 userinfo）",
    }
    return ev


@phase("app_verify")
def phase_app_verify():
    c = conn(ENV["DORIS_APP_USER"], ENV["DORIS_APP_PASSWORD"], db="commerce_dw")
    cur = c.cursor()
    _, rows = q(cur, "SELECT COUNT(*) AS n FROM d02_acceptance_probe")
    n = int(rows[0]["n"])
    _, detail = q(cur, "SELECT id,label,val FROM d02_acceptance_probe ORDER BY id")
    c.close()
    assert n == EXPECTED_PROBE_ROWS, f"行数不符 {n}（期望 {EXPECTED_PROBE_ROWS}）"
    return {"app_query_rows": n, "detail": detail}


@phase("readonly_deny")
def phase_readonly_deny():
    c = conn(ENV["DORIS_APP_USER"], ENV["DORIS_APP_PASSWORD"], db="commerce_dw")
    cur = c.cursor()
    denied = None
    try:
        cur.execute("INSERT INTO d02_acceptance_probe (id,label,val,dt) VALUES (999,'deny',1,NOW())")
        denied = "NOT-DENIED(!!)"
    except Exception as exc:
        denied = f"{type(exc).__name__}: {str(exc)[:200]}"
    c.close()
    assert "NOT-DENIED" not in denied, "只读账户竟能写入（验收失败）"
    return {"readonly_insert_denied": denied}


@phase("restart_persist")
def phase_restart_persist():
    compose(["restart", "fe", "be"], timeout=600)
    deadline = time.time() + 180
    last = None
    while time.time() < deadline:
        try:
            c = conn(ENV["DORIS_APP_USER"], ENV["DORIS_APP_PASSWORD"], db="commerce_dw")
            cur = c.cursor()
            _, rows = q(cur, "SELECT COUNT(*) AS n FROM d02_acceptance_probe")
            n = int(rows[0]["n"])
            c.close()
            assert n == EXPECTED_PROBE_ROWS, f"重启后行数不符 {n}（期望 {EXPECTED_PROBE_ROWS}）"
            c2 = conn("root", ENV.get("DORIS_ROOT_PASSWORD", ""))
            cur2 = c2.cursor()
            _, be = q(cur2, "SHOW BACKENDS")
            alive = sum(1 for r in be if str(r.get("Alive")) in ("1", "true", "True"))
            c2.close()
            assert alive >= 1
            return {"after_restart_rows": n, "backends_alive": alive}
        except AssertionError:
            raise
        except Exception as e:
            last = str(e)[:120]
            time.sleep(5)
    raise AssertionError(f"重启后未恢复: {last}")


def main():
    global ENV
    ENV = load_env_local()
    ENV = ensure_passwords(ENV)
    os.makedirs(ART, exist_ok=True)
    try:
        phase_precheck()
        phase_up()
        phase_cluster_health()
        phase_bootstrap_accounts()
        phase_etl_streamload()
        phase_app_verify()
        phase_readonly_deny()
        phase_restart_persist()
        EV["overall"] = "pass"
    except Exception as exc:
        EV["overall"] = "fail"
        EV["fatal"] = f"{type(exc).__name__}: {str(exc)[:300]}"
    EV["finished_at"] = now()
    evp = OUTD / "doris_smoke_evidence.json"
    prev = json.loads(evp.read_text(encoding="utf-8")) if evp.exists() else None
    if prev:
        (OUTD / "doris_smoke_evidence.prev.json").write_text(
            json.dumps(prev, indent=1, ensure_ascii=False), encoding="utf-8"
        )
    evp.write_text(json.dumps(EV, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    print("OVERALL:", EV["overall"])
    return 0 if EV["overall"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
