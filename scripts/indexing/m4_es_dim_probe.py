"""M4-04 ES 实际向量维度复核探针（只读、有界；identity 中登记维度=1024 的 live 证据）。

凭据纪律：ES 凭据从部署自身配置（docker inspect 的容器 Env）进程内读取，零打印零 argv；
HTTP Authorization 仅白名单摘要（存在性/方案），值不入任何 artifact。
方法：宿主映射端口 :1200 → _cat/indices 定位租户索引 → _mapping 读 q_*_vec dims →
binding manifest 对应 chunk 的 _source 向量 len（仅输出长度，不落向量本体）。
不符 1024 → 中止语义（不激活降级）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))
sys.path.insert(0, str(REPO / "etl"))
sys.path.insert(0, str(REPO / "scripts/data_collection"))

import requests  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
RELEASE_DIR = REPO / "knowledge/generated/m4/release"
REPORT_DIR = REPO / "docs/implementation/M4-04"
NOW = lambda: datetime.now().astimezone().isoformat(timespec="seconds")  # noqa: E731
import os  # noqa: E402

os.environ.setdefault("NO_PROXY", "127.0.0.1,localhost")


def _run(cmd: list[str], timeout: int = 30) -> tuple[int, str]:
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def _es_auth() -> tuple[str, str] | None:
    """从部署自身容器 Env 内存读取 ES 凭据（user=elastic + ELASTIC_PASSWORD）；零打印。"""
    rc, txt = _run(["docker", "ps", "--format", "{{.Names}}\t{{.Image}}"])
    es_container = None
    for line in txt.splitlines():
        low = line.lower()
        if ("es" in low and "elasticsearch" in low) or "elasticsearch" in low:
            es_container = line.split("\t")[0]
            break
    if not es_container:
        return None
    rc, txt = _run(["docker", "inspect", "--format", "{{json .Config.Env}}", es_container])
    pwd = None
    for chunk in txt.splitlines():
        try:
            envs = json.loads(chunk)
        except Exception:
            continue
        if isinstance(envs, list):
            for kv in envs:
                if isinstance(kv, str) and kv.startswith("ELASTIC_PASSWORD="):
                    pwd = kv.split("=", 1)[1]
    if not pwd:
        return None
    return es_container, f"elastic:{pwd}"


def main() -> int:
    out = {"record_type": "M4-04 ES 实际向量维度复核（只读探针；仅输出长度不落向量本体）", "at": NOW(), "steps": {}}
    ok = True
    auth = _es_auth()
    if not auth:
        out["error"] = "es_container_or_credentials_not_found"
        ok = False
    else:
        es_container, userinfo = auth
        out["steps"]["es_container"] = es_container
        out["steps"]["auth_summary"] = {
            "present": True,
            "scheme": "Basic",
            "user": "elastic",
            "host": "127.0.0.1",
            "port": 1200,
        }

        def es(path: str):
            user, pwd = userinfo.split(":", 1)
            with requests.Session() as s:
                s.trust_env = False  # 本机服务不走系统代理（进程内生效）
                return s.get(f"http://127.0.0.1:1200{path}", auth=(user, pwd), timeout=30)

        try:
            r = es("/_cat/indices?h=index")
            idxs = sorted(
                {
                    line.strip()
                    for line in r.text.splitlines()
                    if line.strip().startswith("ragflow_") and "doc_meta" not in line
                }
            )
            out["steps"]["tenant_indices_head"] = idxs[:5]
            index = idxs[-1]
            out["steps"]["index_used"] = index
            r = es(f"/{index}/_mapping")
            props = list(r.json().values())[0]["mappings"]["properties"]
            vec = {
                k: {"dims": v.get("dims"), "similarity": v.get("similarity")}
                for k, v in props.items()
                if isinstance(v.get("dims"), int)
            }
            out["steps"]["vector_fields"] = vec
            # chunk_id 经 index_map（admin 内存直查一条）
            import d06_load_doris
            import mysql.connector

            cfg = d06_load_doris.cfg_read()
            conn = mysql.connector.connect(
                host=cfg["DORIS_HOST"],
                port=int(cfg["DORIS_QUERY_PORT"]),
                user="root",
                password=cfg.get("DORIS_ROOT_PASSWORD", ""),
                connection_timeout=20,
                read_timeout=30,
            )
            cur = conn.cursor()
            cur.execute("SELECT chunk_id FROM `commerce_dw`.`m4_review_index_map` LIMIT 1")
            row = cur.fetchone()
            conn.close()
            if not row:
                out["error"] = "index_map_empty"
                ok = False
            else:
                chunk_id = row[0]
                r = es(f"/{index}/_doc/{chunk_id}")
                src = r.json().get("_source", {})
                vec_field = next((k for k in src if k.endswith("_vec") and isinstance(src[k], list)), None)
                out["steps"]["chunk_id"] = chunk_id
                out["steps"]["vector_field"] = vec_field
                out["steps"]["vector_length"] = len(src[vec_field]) if vec_field else None
                out["steps"]["expected"] = 1024
                ok = vec_field is not None and out["steps"]["vector_length"] == 1024
        except Exception as e:  # noqa: BLE001
            out["error"] = f"{type(e).__name__}"
            ok = False
    out["all_ok"] = bool(ok)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    p = REPORT_DIR / "m4_es_dim_probe.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(
        json.dumps(
            {
                "es_dim_probe": "ok" if ok else "MISMATCH",
                "path": str(p),
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
            },
            ensure_ascii=False,
        )
    )
    return 0 if ok else 4


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="m4_es_dim_probe")
    ap.add_argument("--run", action="store_true")
    a = ap.parse_args()
    if not a.run:
        ap.error("--run 必选")
    sys.exit(main())
