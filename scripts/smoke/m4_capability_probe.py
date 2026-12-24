"""M4-01 服务与检索能力核验探针（只读核验 + 自有 probe 小 KB；不改业务数据/旧KB/受保护文件）。

阶段（每次调用一个子命令，串行执行，避免进程重复）：
  env         P0 配置复现 + LLM 传输层诊断（urllib 注册表代理路径 vs 直连）
  llm         P1 LLM 真实意图请求（单条意图 JSON，请求计数可证）
  rfinventory P2 RAGFlow 只读盘点（datasets/chats/内部模型目录，不打印任何 token）
  rfcreate    P3 创建自有 probe dataset + 2 docs + 3 chunks（真实脱敏葡语评论）+ 文档级 meta
  rffilter    P4 检索过滤粒度正负探针（document_ids / metadata_condition）+ ES 实际向量维度 + reranker 可达性
  report      P5 汇总 probe_results.json / probe_manifest.json

边界：真实外部 API 超时 ≤30s、有界重试；本机 RAGFlow/ES 状态轮询单次 ≤5s、总量有界。
凭据零打印零落盘；所有输出经 mask；失败保留脱敏错误（类型/状态码/host/path）。
"""

from __future__ import annotations

import hashlib
import json
import os
import socket
import sys
import time
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))

import m4_llm_client as llmc  # noqa: E402

OUT_DIR = REPO / "docs" / "implementation" / "M4-01"
STEPS_DIR = OUT_DIR / "steps"
REVIEWS_JSONL = REPO / "data" / "processed" / "olist_reviews" / "reviews_context.jsonl"
SOURCE_CSV = REPO / "big_data" / "olist_order_reviews_dataset.csv"

PROBE_DS_BASENAME = "m4_01_capability_probe"
# 确定性评论选择（文件序首个匹配；2026-12-04 预扫描核对非敏感）
SELECT_RULE = {
    "A_delay_doc1": {"theme_any": ("atras", "demor", "ainda n"), "score_max": 2, "pick": 1},
    "B_ontime_doc1": {"theme_any": ("prazo", "r.pido", "antes do"), "score_min": 4, "pick": 1},
    "C_delay_doc2": {"theme_any": ("atras", "demor", "ainda n"), "score_max": 2, "pick": 2},
}


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_step(name: str, payload: dict) -> Path:
    STEPS_DIR.mkdir(parents=True, exist_ok=True)
    p = STEPS_DIR / f"{name}.json"
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"step": name, "path": str(p), "sha256": _sha256(p)}))
    return p


def _load_step(name: str) -> dict:
    p = STEPS_DIR / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _sanitize(obj):
    """严格白名单序列化（安全整改 v2）：
    - 已知 primitives（str/int/float/bool/None）放行，str 经注册表+补防线 mask；
    - dict 仅接受已知 string 键，敏感键整键删除；
    - list/tuple 逐项处理；
    - 其余未知对象一律固定类型占位，禁止 __dict__/vars/repr/str(未知对象)——
      不转存 client/session/auth 对象，SDK 所需字段由调用方逐字段提取为 primitives。
    """
    if obj is None or isinstance(obj, (bool, int, float)):
        return obj
    if isinstance(obj, str):
        return llmc.mask_secrets(obj)
    if isinstance(obj, dict):
        return {str(k): _sanitize(v) for k, v in obj.items() if isinstance(k, str) and not llmc.is_sensitive_key(k)}
    if isinstance(obj, (list, tuple)):
        return [_sanitize(v) for v in obj]
    # 未知对象：固定占位（type name 不触发用户代码，无泄漏通道）
    return f"«omitted-nonprimitive:{type(obj).__name__}»"


# ---------------------------------------------------------------- P0 env
def stage_env() -> int:
    cfg = llmc.resolve_config()
    proxy_env = {
        k: v for k, v in os.environ.items() if k.lower() in ("http_proxy", "https_proxy", "no_proxy", "all_proxy")
    }
    out = {
        "stage": "P0_env_and_transport",
        "at": _now(),
        "llm_config": cfg,
        "env_files_mtime_note": "键值不记录；仅键名。文件 mtime 见 execution_report 命令实录",
        "process_proxy_env_vars": {k: llmc.mask_secrets(v) for k, v in proxy_env.items()},
        "reachability_probe": llmc.reachability_probe(cfg["resolved_base_url"]),
        "d07_repro_note": (
            "monthly_query.run_nl_eval 仅读 deploy/doris/.env.local + .env；"
            "本阶段逐字复刻其解析逻辑。已实测 .env=32 行 bare-LF(0x0A×32, 0x0D×0)、13 个 kv 键"
            "（含 OPENAI_BASE_URL/LLM_QWEN_MAX/RAGFLOW_API_URL/TAVILY_API_KEY）；"
            "PowerShell5.1 Get-Content(ANSI 解码)只见 27 行/8 键——对 .env 的 PS 审计会漏键，"
            "Python(dotenv/splitlines)视图为准。冻结 nl_intent_eval.json(model_configured=true) 与此一致："
            "配置一直在，失败在传输层（注册表代理）"
        ),
    }
    _write_step("p0_env", _sanitize(out))
    return 0


# ---------------------------------------------------------------- P1 llm
INTENT_QUESTION = "compare_2018_06_07：比较 2018-06 与 2018-07 的月度经营表现（含环比）"
INTENT_CANDIDATES = [
    "compare_2018_06_07",
    "month_overview",
    "late_rate",
    "category_top10",
    "sparse_month",
    "missing_month_mom",
    "untranslated_unknown",
    "grain_orders_vs_logistics",
    "compare_2018_05_06",
    "why_2018_08_not_comparable",
    "category_totals_m11",
    "category_ranking_diagnostic",
]


def _pick_reviews() -> dict:
    picks = {k: [] for k in SELECT_RULE}
    with REVIEWS_JSONL.open(encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            t = r.get("text") or {}
            msg = (t.get("message") or "").strip()
            if not (t.get("has_message") and msg):
                continue
            flags = r.get("flags") or {}
            if flags.get("review_id_duplicated") or flags.get("full_duplicate_row"):
                continue
            if r.get("review_score_flag") != "valid":
                continue
            if any(ch in msg for ch in "@http"):
                continue
            if not (30 <= len(msg) <= 130):
                continue
            low = msg.lower()
            try:
                sc = int(r.get("review_score") or 0)
            except ValueError:
                continue
            for slot, rule in SELECT_RULE.items():
                if len(picks[slot]) >= rule["pick"]:
                    continue
                if (
                    any(seg in low for seg in rule["theme_any"])
                    and sc >= rule.get("score_min", -9)
                    and sc <= rule.get("score_max", 9)
                ):
                    picks[slot].append(
                        {
                            "review_key": r["review_key"],
                            "order_id": r["order_id"],
                            "review_id": r["review_id"],
                            "score": sc,
                            "message_pt": msg,
                        }
                    )
        # end for
    sel = {}
    for slot in ("A_delay_doc1", "B_ontime_doc1", "C_delay_doc2"):
        rule = SELECT_RULE[slot]
        arr = picks[slot]
        idx = rule["pick"] - 1  # A/B 取首个匹配；C(pick=2) 取文件序第二个延迟主题候选
        if len(arr) <= idx:
            raise RuntimeError(f"no review candidate for {slot} (found {len(arr)})")
        sel[slot] = arr[idx]
    return sel


def stage_llm() -> int:
    cfg = llmc.resolve_config()
    key = ""
    for envf in llmc.ENV_FILES:
        if envf.exists():
            for line in envf.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.strip().startswith("OPENAI_API_KEY="):
                    key = line.split("=", 1)[1].strip().strip('"').strip("'")
                    break
        if key:
            break
    if not key:
        out = {
            "stage": "P1_llm_intent",
            "at": _now(),
            "ok": False,
            "blocked": "OPENAI_API_KEY 不存在于既有 env 文件（不猜值）",
        }
        _write_step("p1_llm", _sanitize(out))
        return 4

    prompt = (
        "你是意图分类器。对下面这个问题从候选 intent 列表中选择唯一 intent，"
        '只输出 JSON：{"intent": "<候选之一>"}，不要输出其他文字。\n'
        f"候选 intent：{json.dumps(INTENT_CANDIDATES, ensure_ascii=False)}\n"
        f"问题：{INTENT_QUESTION}"
    )
    res = llmc.chat_completion(
        cfg["resolved_base_url"],
        cfg["resolved_model"],
        [{"role": "user", "content": prompt}],
        key,
        timeout_s=30.0,
        max_attempts=2,
        max_tokens=2000,
    )
    intent = None
    parsed = llmc.extract_json_object(res.get("content") or "")
    if isinstance(parsed, dict):
        intent = parsed.get("intent")
    out = {
        "stage": "P1_llm_intent",
        "at": _now(),
        "config_used": {
            "base_url_source": cfg["resolved_base_url_source"],
            "model_source": cfg["resolved_model_source"],
            "model": cfg["resolved_model"],
        },
        "request_count": res.get("request_count"),
        "ok": res.get("ok"),
        "attempts": res.get("attempts"),
        "intent_question": INTENT_QUESTION,
        "intent_expected": "compare_2018_06_07",
        "intent_parsed": intent,
        "intent_match": intent == "compare_2018_06_07",
        "usage": res.get("usage"),
        "latency_total_ms": sum(a.get("latency_ms") or 0 for a in res.get("attempts", [])),
        "model_connected": bool(res.get("ok")),
    }
    _write_step("p1_llm", _sanitize(out))
    return 0 if out["model_connected"] else 4


# ---------------------------------------------------------------- P2 rf inventory
def _rf_client():
    from ragflow_sdk import RAGFlow

    key, base = None, "http://127.0.0.1"
    env_url = None
    for envf in (REPO / "rawflow/.env", REPO / ".env"):
        if envf.exists():
            for line in envf.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.strip().startswith("RAGFLOW_API_KEY=") and not key:
                    key = line.split("=", 1)[1].strip().strip('"').strip("'")
                elif line.strip().startswith("RAGFLOW_API_URL="):
                    env_url = line.split("=", 1)[1].strip().strip('"').strip("'")
            if key:
                break
    if not key:
        raise RuntimeError("RAGFLOW_API_KEY not found in existing env files")
    base_used = (env_url or base).rstrip("/")
    match_note = {
        "env_ragflow_api_url_present": bool(env_url),
        "env_value_matches_probe_base": bool(env_url) and base_used.rstrip("/").lower() == "http://127.0.0.1",
        "note": "env 值不打印；仅记录与 probe 实际 base 的一致性",
    }
    os.environ.setdefault("NO_PROXY", "127.0.0.1,localhost")  # 本机服务不走系统代理（进程内生效，不改配置文件）
    socket.setdefaulttimeout(30)
    return RAGFlow(api_key=key, base_url=base_used), key, match_note


def stage_rfinventory() -> int:
    out: dict = {"stage": "P2_ragflow_inventory", "at": _now()}
    try:
        rf, _, match_note = _rf_client()
        base_probe = {"base_url": "http://127.0.0.1（实际可用）", "api_path": "/api/v1", **match_note}
        try:
            datasets = rf.list_datasets(page=1, page_size=100)
            out["list_datasets"] = {
                **base_probe,
                "ok": True,
                "count": len(datasets),
                "datasets": [
                    {
                        "id": d.id,
                        "name": d.name,
                        "embedding_model": d.embedding_model,
                        "chunk_method": d.chunk_method,
                        "doc_count": d.document_count,
                        "chunk_count": d.chunk_count,
                        "permission": d.permission,
                    }
                    for d in datasets
                ],
            }
        except Exception as e:  # noqa: BLE001
            out["list_datasets"] = {
                **base_probe,
                "ok": False,
                "error": llmc.mask_secrets(f"{type(e).__name__}: {e}")[:300],
            }
        try:
            chats = rf.list_chats(page=1, page_size=100)
            out["list_chats"] = {
                "ok": True,
                "count": len(chats),
                "chats": [
                    {
                        "id": c.id,
                        "name": c.name,
                        "llm_id": c.llm_id,
                        "dataset_ids": c.dataset_ids,
                    }
                    for c in chats
                ],
            }
        except Exception as e:  # noqa: BLE001
            out["list_chats"] = {"ok": False, "error": llmc.mask_secrets(f"{type(e).__name__}: {e}")[:300]}
    except Exception as e:  # noqa: BLE001
        out["client_error"] = llmc.mask_secrets(f"{type(e).__name__}: {e}")[:300]
    out["internal_model_catalog_note"] = (
        "RAGFlow 内部 MySQL rag_flow.tenant_llm 只读查询（仅选 llm_factory/llm_name/model_type 三列，"
        "不读 api_key/api_base）；由独立 docker exec 命令完成，实录见 execution_report"
    )
    _write_step("p2_inventory", _sanitize(out))
    return 0


# ---------------------------------------------------------------- P3 rf create
def stage_rfcreate() -> int:
    out: dict = {"stage": "P3_probe_kb_create", "at": _now()}
    inv = _load_step("p2_inventory")
    ds_list = (inv.get("list_datasets") or {}).get("datasets") or []
    # 复用既有可用 embedding 模型（优先旧 KB 在用模型；不换维度不升级服务）
    embd = None
    for d in ds_list:
        if d.get("embedding_model"):
            embd = d["embedding_model"]
            break
    out["embedding_model_chosen"] = {"value": embd, "source": "first existing dataset's embedding_model (read-only)"}

    sel = _pick_reviews()
    src_hash = _sha256(SOURCE_CSV)
    out["source_provenance"] = {
        "source_csv": "big_data/olist_order_reviews_dataset.csv",
        "source_csv_sha256_current_machine": src_hash,
        "review_key_prefix_is_source_hash_prefix": "012b61c7593e34f5",
        "processing_note": "reviews_context.jsonl 为 DS-02 已批规则脱敏版本（PII/url 已规则脱敏）",
        "reviews": {k: {**v, "source_ordinal_ref": "review_key_source_map.jsonl"} for k, v in sel.items()},
    }

    rf, rf_key, _ = _rf_client()
    # 幂等：同名 dataset 复用，否则创建（新命名空间，不触碰旧 KB）
    ds_name = PROBE_DS_BASENAME + "_" + datetime.now().strftime("%Y%m%d")
    existing = [d for d in rf.list_datasets(page=1, page_size=100) if d.name == ds_name]
    if existing:
        ds = existing[0]
        out["dataset"] = {"action": "reused", "id": ds.id, "name": ds.name}
    else:
        # SDK 0.26.0 create_dataset 强制携带 avatar，本 nightly 服务端拒绝
        # （extra inputs are not permitted: avatar/description）→ 最小 payload 渐进直连创建（≤4 次有界尝试）
        # probe 用途声明不入 dataset（服务端不接受 description），记录于 probe_manifest.json
        import requests as _rq

        payloads = [
            {
                **({"embedding_model": embd} if embd else {}),
                "name": ds_name,
                "parse_type": 1,
                "parser_id": "naive",
                "permission": "me",
            },
            {**({"embedding_model": embd} if embd else {}), "name": ds_name, "parse_type": 1, "parser_id": "naive"},
            {"name": ds_name, "parse_type": 1, "parser_id": "naive"},
        ]
        body, resp = None, None
        with _rq.Session() as _s:
            _s.trust_env = False
            for pi, payload in enumerate(payloads, 1):
                resp = _s.post(
                    "http://127.0.0.1/api/v1/datasets",
                    json=payload,
                    headers={"Authorization": f"Bearer {rf_key}"},
                    timeout=30,
                )
                body = resp.json()
                out[f"dataset_create_http_try{pi}"] = {
                    "http_status": resp.status_code,
                    "code": body.get("code"),
                    "payload_keys": sorted(payload.keys()),
                    "message": llmc.mask_secrets(str(body.get("message")), [rf_key])[:120],
                }
                if body.get("code") == 0:
                    break
        if not body or body.get("code") != 0:
            if body:
                out["dataset_create_http_error"] = llmc.mask_secrets(str(body.get("message")), [rf_key])[:200]
            _write_step("p3_create", _sanitize(out))
            return 4
        ds = rf.list_datasets(name=ds_name)[0]
        out["dataset"] = {
            "action": "created",
            "id": ds.id,
            "name": ds.name,
            "embedding_model": getattr(ds, "embedding_model", None),
            "chunk_method": getattr(ds, "chunk_method", None),
            "create_route": "direct POST /api/v1/datasets (SDK avatar incompat workaround)",
        }

    docs_spec = [
        (
            "m4_01_probe_doc1_two_keys.md",
            ["A_delay_doc1", "B_ontime_doc1"],
            {
                "review_key": sel["A_delay_doc1"]["review_key"],
                "review_keys_doc": [sel["A_delay_doc1"]["review_key"], sel["B_ontime_doc1"]["review_key"]],
                "probe_role": "two different review_keys in ONE document",
            },
        ),
        (
            "m4_01_probe_doc2_single.md",
            ["C_delay_doc2"],
            {
                "review_key": sel["C_delay_doc2"]["review_key"],
                "review_keys_doc": [sel["C_delay_doc2"]["review_key"]],
                "probe_role": "single review_key document (control)",
            },
        ),
    ]
    docs_out = []
    was_reused = out["dataset"]["action"] == "reused"
    for fname, slots, meta in docs_spec:
        existing_docs = []
        if was_reused:
            # 本 nightly list_documents(name=…) 服务端报 "you don't own the document"——
            # 改为整表拉取后本地按名过滤（只读、有界 page_size=100）
            try:
                all_docs = ds.list_documents(page=1, page_size=100)
                existing_docs = [d for d in all_docs if d.name == fname]
            except Exception:  # noqa: BLE001
                existing_docs = []
        if existing_docs:
            doc = existing_docs[0]
            action = "reused"
        else:
            blob = "\n".join(
                f"<!-- m4-01 probe; slot={s}; review_key={sel[s]['review_key']}; "
                f"order_id={sel[s]['order_id']} -->\n{sel[s]['message_pt']}\n"
                for s in slots
            )
            uploaded = ds.upload_documents([{"display_name": fname, "blob": blob.encode("utf-8")}])
            doc = uploaded[0]
            action = "created"
            # 先空解析（内容由 add_chunk 手工切片，规避 parser 合并短评）
            ds.async_parse_documents([doc.id])
            deadline = time.monotonic() + 60.0
            while time.monotonic() < deadline:
                dd = ds.list_documents(id=doc.id)
                d0 = dd[0] if dd else None
                run = getattr(d0, "run", None)
                prog = float(getattr(d0, "progress", 0) or 0)
                if (isinstance(run, str) and run.upper() in ("DONE", "FAIL", "CANCEL")) or prog >= 1.0:
                    break
                time.sleep(5.0)  # 单次等待 ≤5s，总量有界 ≤60s
        doc.update(
            {
                "meta_fields": {
                    k: (json.dumps(v, ensure_ascii=False) if isinstance(v, list) else v) for k, v in meta.items()
                }
            }
        )
        chunks = []
        if was_reused or True:
            # 清理 parser 自动产生的杂散 chunk，仅保留手工 probe chunk（content 以 review_key: 开头）
            try:
                for c in doc.list_chunks(page=1, page_size=100):
                    if not (c.content or "").startswith("review_key:"):
                        doc.delete_chunks(ids=[c.id])
            except Exception:  # noqa: BLE001
                pass
            try:
                chunks = [
                    {"chunk_id": c.id, "slot": None, "content_head": c.content[:80]}
                    for c in doc.list_chunks(page=1, page_size=100)
                ]
            except Exception:  # noqa: BLE001
                chunks = []
        if not chunks:
            chunks = []
            for s in slots:
                c = doc.add_chunk(
                    content=(
                        f"review_key: {sel[s]['review_key']} | order_id: {sel[s]['order_id']} | "
                        f"score: {sel[s]['score']}\n{sel[s]['message_pt']}"
                    ),
                    important_keywords=["m4probe", sel[s]["review_key"]],
                )
                chunks.append({"chunk_id": c.id, "slot": s, "content_head": c.content[:80]})
        docs_out.append(
            {"file": fname, "doc_action": action, "doc_id": doc.id, "meta_fields": meta, "chunks_added": chunks}
        )
    out["documents"] = docs_out
    ds_list2 = rf.list_datasets(id=out["dataset"]["id"])
    out["dataset_final"] = (
        {
            "id": ds_list2[0].id,
            "chunk_count": ds_list2[0].chunk_count,
            "document_count": ds_list2[0].document_count,
            "embedding_model": ds_list2[0].embedding_model,
        }
        if ds_list2
        else None
    )
    _write_step("p3_create", _sanitize(out))

    manifest = {
        "record_type": "M4-01 probe KB manifest（非审批；供 root 独立核验）",
        "generated_at": _now(),
        "purpose": (
            "验证 RAGFlow " + "v1.0.0-484-g70ed4c95d" + " 的 document_ids/metadata_condition "
            "过滤粒度（doc 级 vs chunk 级）与跨语言检索；不计入 500-1000 业务样本"
        ),
        "keep_rule": "保留供 root 复验；M4 结束前不得删除；删除须 root 批准",
        "namespace": "全新 dataset；未触碰旧「电商」KB/助手",
        "dataset": out.get("dataset"),
        "embedding_model": out.get("embedding_model_chosen"),
        "documents": [
            {"file": d["file"], "doc_id": d["doc_id"], "meta_fields": d["meta_fields"], "chunks": d["chunks_added"]}
            for d in docs_out
        ],
        "review_provenance": out["source_provenance"],
    }
    p = OUT_DIR / "probe_manifest.json"
    p.write_text(json.dumps(_sanitize(manifest), ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"manifest": str(p), "sha256": _sha256(p)}))
    return 0


# ---------------------------------------------------------------- P4 filter probes
def _chunks_brief(chunks) -> list:
    brief = []
    for c in chunks:
        head = (c.content or "")[:120]
        brief.append(
            {
                "chunk_id": c.id,
                "document_id": c.document_id,
                "similarity": getattr(c, "similarity", None),
                "vector_similarity": getattr(c, "vector_similarity", None),
                "term_similarity": getattr(c, "term_similarity", None),
                "content_head": head,
            }
        )
    return brief


def _retrieve(rf, ds_id, question, **kw) -> dict:
    t0 = time.monotonic()
    try:
        chunks = rf.retrieve(dataset_ids=[ds_id], question=question, page_size=10, **kw)
        return {
            "ok": True,
            "n": len(chunks),
            "chunks": _chunks_brief(chunks),
            "latency_ms": int((time.monotonic() - t0) * 1000),
            **{k: v for k, v in kw.items()},
        }
    except Exception as e:  # noqa: BLE001
        return {
            "ok": False,
            "error": llmc.mask_secrets(f"{type(e).__name__}: {e}")[:300],
            "latency_ms": int((time.monotonic() - t0) * 1000),
            **{k: v for k, v in kw.items()},
        }


def stage_rffilter() -> int:
    out: dict = {"stage": "P4_filter_granularity", "at": _now()}
    p3 = _load_step("p3_create")
    ds_id = (p3.get("dataset") or {}).get("id")
    docs = {d["file"]: d for d in p3.get("documents", [])}
    reviews = (p3.get("source_provenance") or {}).get("reviews") or {}
    keyA = reviews.get("A_delay_doc1", {}).get("review_key")
    keyB = reviews.get("B_ontime_doc1", {}).get("review_key")
    keyC = reviews.get("C_delay_doc2", {}).get("review_key")
    doc1 = docs.get("m4_01_probe_doc1_two_keys.md", {}).get("doc_id")
    doc2 = docs.get("m4_01_probe_doc2_single.md", {}).get("doc_id")
    if not (ds_id and doc1 and doc2 and keyA and keyB and keyC):
        out["blocked"] = "missing p3 ids"
        _write_step("p4_filter", out)
        return 4

    rf, _, _ = _rf_client()
    os.environ.setdefault("NO_PROXY", "127.0.0.1,localhost")
    socket.setdefaulttimeout(30)

    q_zh = "商品配送严重延迟，一直没有收到货"
    q_pt = "entrega muito atrasada, não recebi o produto"

    # T1 基线：无过滤（中文→葡语跨语言；0 命中则葡语回退一次）
    t1_zh = _retrieve(rf, ds_id, q_zh)
    t1 = t1_zh if (t1_zh.get("ok") and t1_zh.get("n", 0) > 0) else _retrieve(rf, ds_id, q_pt)
    out["T1_baseline_no_filter"] = {
        "query_zh": t1_zh,
        "query_pt_fallback": None if t1 is t1_zh else t1,
        "cross_language_zh_hit": bool(t1_zh.get("n")),
    }
    base_query = q_zh if t1 is t1_zh else q_pt

    # T2/T3 document_ids 文档级约束正负探针
    out["T2_doc_ids_positive_doc1"] = _retrieve(rf, ds_id, base_query, document_ids=[doc1])
    out["T3_doc_ids_negative_for_A_via_doc2"] = _retrieve(rf, ds_id, base_query, document_ids=[doc2])

    # T4 metadata_condition 粒度判定（有界尝试：文档级 meta 校验 + chunk 级 meta 注入）
    t4 = {
        "note": (
            "doc1.meta_fields.review_key=A（文档级）；先验证 meta 持久化，"
            "再注入 chunk 级 meta（chunkA=review_key）测试条件是否按 chunk 生效；"
            "负控制 B/C（无 meta）应 0 命中"
        ),
        "attempts": [],
    }

    def _cond(name, value):
        return {"conditions": [{"name": name, "op": "=", "value": value}], "logic": "and"}

    # 4.0 文档级 meta 持久化校验（轻量 SDK 包装：仅传 id，方法走 HTTP；逐字段白名单提取）
    try:
        from ragflow_sdk.modules.dataset import DataSet

        ds_obj = DataSet(rf, {"id": ds_id})
        d1 = [d for d in ds_obj.list_documents(page=1, page_size=100) if d.id == doc1]
        meta_raw = getattr(d1[0], "meta_fields", None) if d1 else None
        # meta_fields 在本 SDK 版本为 Base 对象（属性式存储，__str__ 会展开含 .rag 的完整对象——
        # 绝不 str/repr/__dict__）；仅按已知键名逐字段 getattr 提取 primitives
        if meta_raw is not None:
            extracted = {}
            for known in ("probe_role", "review_key", "review_keys_doc"):
                v = getattr(meta_raw, known, None)
                if v is None and isinstance(meta_raw, dict):
                    v = meta_raw.get(known)
                if isinstance(v, (str, int, float, list, tuple)) or v is None:
                    extracted[known] = v
            t4["doc1_meta_fields_after_update"] = extracted
        else:
            t4["doc1_meta_fields_after_update"] = "doc_not_found"
    except Exception as e:  # noqa: BLE001
        t4["doc1_meta_fields_after_update"] = llmc.mask_secrets(f"{type(e).__name__}: {e}")[:150]

    # 4.1 文档级 meta 条件（A vs 负控制 B）
    res_a_doc = _retrieve(rf, ds_id, base_query, metadata_condition=_cond("review_key", keyA))
    res_b_doc = _retrieve(rf, ds_id, base_query, metadata_condition=_cond("review_key", keyB))
    t4["attempts"].append({"kind": "doc_level_meta_only", "cond_keyA": res_a_doc, "cond_keyB_negative": res_b_doc})

    # 4.2 chunk 级 meta 注入（chunk.update meta_fields）后再测
    chunkmeta = {
        "chunkA_update": None,
        "chunkA_chunk_id": None,
        "cond_keyA_after": None,
        "cond_keyC_negative": None,
        "cond_keyB_negative": None,
    }
    try:
        from ragflow_sdk.modules.dataset import DataSet
        from ragflow_sdk.modules.document import Document

        doc1_obj = Document(rf, {"id": doc1, "dataset_id": ds_id})
        chunk_a = [
            c
            for c in doc1_obj.list_chunks(page=1, page_size=100)
            if (c.content or "").startswith(f"review_key: {keyA}")
        ]
        if chunk_a:
            chunkmeta["chunkA_chunk_id"] = chunk_a[0].id
            chunk_a[0].update({"meta_fields": {"review_key": keyA}})
            chunkmeta["chunkA_update"] = "ok"
            chunkmeta["cond_keyA_after"] = _retrieve(
                rf, ds_id, base_query, metadata_condition=_cond("review_key", keyA)
            )
            chunkmeta["cond_keyC_negative"] = _retrieve(
                rf, ds_id, base_query, metadata_condition=_cond("review_key", keyC)
            )
            chunkmeta["cond_keyB_negative"] = _retrieve(
                rf, ds_id, base_query, metadata_condition=_cond("review_key", keyB)
            )
        else:
            chunkmeta["chunkA_update"] = "chunkA_not_found"
    except Exception as e:  # noqa: BLE001
        chunkmeta["chunkA_update"] = llmc.mask_secrets(f"{type(e).__name__}: {e}")[:200]
    t4["attempts"].append({"kind": "chunk_level_meta", **chunkmeta})

    # 判定（基于真实结果集）
    def _ids(res):
        return sorted({c["chunk_id"] for c in (res.get("chunks") or [])})

    cka = chunkmeta.get("cond_keyA_after") or {}
    a_id = chunkmeta.get("chunkA_chunk_id")
    if (
        cka.get("ok")
        and cka.get("n", 0) == 1
        and a_id
        and _ids(cka) == [a_id]
        and not (chunkmeta.get("cond_keyC_negative") or {}).get("n")
        and not (chunkmeta.get("cond_keyB_negative") or {}).get("n")
    ):
        t4["verdict"] = "chunk_level_metadata_filter_works"
    elif cka.get("ok") and cka.get("n", 0) > 0:
        t4["verdict"] = "metadata_filter_active_but_granularity_inspect"
    elif res_a_doc.get("ok") and res_a_doc.get("n", 0) > 0:
        t4["verdict"] = "doc_level_metadata_filter"
    else:
        t4["verdict"] = (
            "metadata_condition_not_functional_for_review_level_hard_filter"
            "（schema 被接受但文档级正探针 0 命中；chunk 级 meta 注入结果见 attempts）"
        )
    out["T4_metadata_condition"] = t4

    # T5 ES 实际向量维度（只读 _mapping；ES 已启用鉴权——凭据从 ragflow 部署私有 .env 内存读取，零打印）
    try:
        import requests as _rq

        es_pwd = None
        for candf in (Path(r"E:\python\code\ragflow\docker\.env"),):
            if candf.exists():
                for line in candf.read_text(encoding="utf-8", errors="replace").splitlines():
                    if line.strip().startswith("ELASTIC_PASSWORD="):
                        es_pwd = line.split("=", 1)[1].strip().strip('"').strip("'")
                        break
            if es_pwd:
                break
        es_out = {
            "base": "http://127.0.0.1:1200 (docker es01 9200)",
            "auth_source": "ELASTIC_PASSWORD from ragflow deploy private config (in-memory only)"
            if es_pwd
            else "no ELASTIC_PASSWORD found in private config",
        }
        with _rq.Session() as s:
            s.trust_env = False
            auth = ("elastic", es_pwd) if es_pwd else None
            cat_resp = s.get("http://127.0.0.1:1200/_cat/indices?format=json", timeout=15, auth=auth)
            try:
                cat = cat_resp.json()
            except ValueError:
                cat = None
            if not isinstance(cat, list):
                es_out["cat_body_head"] = cat_resp.text[:150]
                cat = []
            cand = [
                i
                for i in cat
                if isinstance(i, dict)
                and (
                    doc1 in str(i.get("index", ""))
                    or doc2 in str(i.get("index", ""))
                    or ds_id in str(i.get("index", ""))
                )
            ]
            if not cand:
                # 命名不含 ids：记录小索引样本作证据，然后取 ragflow_ 前缀索引取 mapping
                small = sorted(
                    [i for i in cat if isinstance(i, dict)], key=lambda x: int(x.get("docs.count", "0") or 0)
                )[:40]
                es_out["index_names_sample_small_first"] = [
                    {"index": i.get("index"), "docs": i.get("docs.count"), "store": i.get("store.size")} for i in small
                ]
                cand = [i for i in cat if isinstance(i, dict) and str(i.get("index", "")).startswith("ragflow_")][:6]
            es_out["es_indices_matched"] = [i.get("index") for i in cand]
            dims = []
            for i in cand[:4]:
                mp_resp = s.get(f"http://127.0.0.1:1200/{i['index']}/_mapping", timeout=15, auth=auth)
                try:
                    mp = mp_resp.json()
                except ValueError:
                    dims.append({"index": i.get("index"), "error": mp_resp.text[:120]})
                    continue
                if not isinstance(mp, dict):
                    dims.append({"index": i.get("index"), "error": str(mp)[:120]})
                    continue
                idx = next(iter(mp))
                node = mp.get(idx) or {}
                props = (node.get("mappings") or {}).get("properties") or {}
                if not props:
                    dims.append(
                        {
                            "index": i.get("index"),
                            "error": "no properties in mapping",
                            "body_head": json.dumps(mp, ensure_ascii=False)[:150],
                        }
                    )
                for fname_, fdef in props.items():
                    if "dense_vector" in str(fdef.get("type", "")):
                        dims.append(
                            {
                                "index": idx,
                                "field": fname_,
                                "dim": fdef.get("dims"),
                                "similarity": fdef.get("similarity"),
                            }
                        )
            es_out["dense_vector_fields"] = dims
            out["T5_embedding_actual_dim"] = es_out

            # T5b 实际存储向量长度（三类证据升级：只输出 len，绝不 dump 向量本体）
            dense_idx = next((d["index"] for d in dims if isinstance(d, dict) and d.get("field")), None)
            dense_field = next((d["field"] for d in dims if isinstance(d, dict) and d.get("field")), None)
            cid = chunkmeta.get("chunkA_chunk_id")
            t5b = {
                "method": "ES _doc/_search _source 向量字段长度（只取 len）",
                "chunk_id": cid,
                "index": dense_idx,
                "field": dense_field,
            }
            if dense_idx and dense_field and cid:
                try:
                    got = None
                    r1 = s.get(
                        f"http://127.0.0.1:1200/{dense_idx}/_doc/{cid}",
                        params={"_source": dense_field},
                        timeout=15,
                        auth=auth,
                    )
                    if r1.status_code == 200:
                        got = (r1.json().get("_source") or {}).get(dense_field)
                    if got is None:
                        r2 = s.post(
                            f"http://127.0.0.1:1200/{dense_idx}/_search",
                            json={"size": 1, "query": {"term": {"id": cid}}, "_source": [dense_field]},
                            timeout=15,
                            auth=auth,
                        )
                        hits = ((r2.json() or {}).get("hits") or {}).get("hits") or []
                        if hits:
                            got = (hits[0].get("_source") or {}).get(dense_field)
                    if got is None:
                        t5b["actual_stored_vector_length"] = "not_located（_doc/_search 均未命中该 chunk）"
                    elif isinstance(got, list):
                        t5b["actual_stored_vector_length"] = len(got)
                        t5b["evidence_class"] = "actual_stored_vector_length"
                    else:
                        t5b["actual_stored_vector_length"] = f"«unexpected-type:{type(got).__name__}»"
                except Exception as e:  # noqa: BLE001
                    t5b["actual_stored_vector_length"] = "blocked"
                    t5b["error"] = llmc.mask_secrets(f"{type(e).__name__}: {e}")[:150]
            else:
                t5b["actual_stored_vector_length"] = "blocked（缺 chunk id/索引/字段定位）"
            t5b["dimension_evidence_classes"] = {
                "model_catalog_claim": "BAAI/bge-m3 官方声明 1024 维（目录级，非本机证据）",
                "observed_mapping_dim": next(
                    (d.get("dim") for d in dims if isinstance(d, dict) and d.get("field")), None
                ),
                "actual_stored_vector_length": t5b.get("actual_stored_vector_length"),
            }
            out["T5_embedding_actual_dim"]["T5b_stored_vector"] = t5b
    except Exception as e:  # noqa: BLE001
        out["T5_embedding_actual_dim"] = {"ok": False, "error": llmc.mask_secrets(f"{type(e).__name__}: {e}")[:200]}

    # T6 reranker 可达性（候选模型 ×1 次检索；失败脱敏记录）
    rerank_candidates = ["BAAI/bge-reranker-v2-m3", "BAAI/bge-reranker-large"]
    t6 = {"candidates": []}
    for rid in rerank_candidates:
        r = _retrieve(rf, ds_id, base_query, rerank_id=rid, top_k=24)
        r["rerank_id"] = rid
        t6["candidates"].append(r)
    out["T6_reranker_reachability"] = t6
    _write_step(f"p4_filter{TAG}", _sanitize(out))
    return 0


# ---------------------------------------------------------------- selftest（离线回归；无网络）
def stage_selftest() -> int:
    import base64
    import tempfile

    results: dict = {"stage": "selftest_offline_serialization_masking", "at": _now(), "network": "none（纯离线断言）"}
    # 假 canary（绝不使用真实 secret 作为 fixture）
    fake_noprefix = "Zx92vQ7fLmN4pR8tWsY1uH"
    fake_basic_b64 = base64.b64encode(b"probe_user:probe_pass").decode("ascii")
    fake_basic = "Basic " + fake_basic_b64
    fake_cookie_val = "sessionid=Zx92fakeSessionValue99x"

    checks = []

    # 1) 未知对象：repr/__str__ 若被调用即失败（raising spy）；占位输出且零调用
    class ReprSpy:
        called = {"repr": 0, "str": 0}

        def __repr__(self):
            ReprSpy.called["repr"] += 1
            raise AssertionError("repr(unknown object) must not be called by _sanitize")

        def __str__(self):
            ReprSpy.called["str"] += 1
            raise AssertionError("str(unknown object) must not be called by _sanitize")

    spy = ReprSpy()
    spy.secret_no_prefix = fake_noprefix  # 无前缀假 secret 不得外泄
    spy.nested_auth = {"password": "hunter2fake", "authorization": "Bearer faketoken123"}
    sanitized = _sanitize(spy)
    checks.append(
        {
            "check": "unknown_object_placeholder_no_repr_str",
            "passed": (
                isinstance(sanitized, str)
                and sanitized.startswith("«omitted-nonprimitive:")
                and ReprSpy.called == {"repr": 0, "str": 0}
            ),
            "sanitized": sanitized,
        }
    )

    # 2) 敏感 dict 键删除；必需字段保留
    sample = {
        "api_key": "fake12345678",
        "Authorization": "Bearer faketoken123",
        "nested": {"password": "fakepw12345", "model": "keepme"},
        "model": "glm-5.3-flash",
        "chunk_id": "abc123",
        "dim": 1024,
    }
    s2 = _sanitize(sample)
    checks.append(
        {
            "check": "sensitive_keys_removed_required_fields_kept",
            "passed": (
                "api_key" not in s2
                and "Authorization" not in s2
                and "password" not in s2.get("nested", {})
                and s2.get("nested", {}).get("model") == "keepme"
                and s2.get("model") == "glm-5.3-flash"
                and s2.get("chunk_id") == "abc123"
                and s2.get("dim") == 1024
            ),
        }
    )

    # 3) Basic / Cookie 补防线
    m_basic = llmc.mask_secrets("auth: " + fake_basic)
    m_cookie = llmc.mask_secrets("Set-Cookie: " + fake_cookie_val)
    checks.append(
        {
            "check": "basic_auth_backstop",
            "passed": fake_basic_b64 not in m_basic and "dHJvYmV" not in m_basic and "***MASKED***" in m_basic,
        }
    )
    checks.append(
        {"check": "cookie_backstop", "passed": fake_cookie_val not in m_cookie and "sessionid=Zx92" not in m_cookie}
    )

    # 4) 已注册精确值（主防线）
    llmc.register_secret(fake_noprefix)
    m_exact = llmc.mask_secrets(f"prefix {fake_noprefix} suffix")
    checks.append(
        {"check": "registered_exact_value_masked", "passed": fake_noprefix not in m_exact and "***MASKED***" in m_exact}
    )

    # 4b) NB-06 注册表精度：非凭据键（HOST/PORT/USER/URL/token限额模式/MAX_TOKENS）不注册，
    #     真实凭据词位（API_KEY/PASSWORD/ACCESS_TOKEN/SERVICE_TOKEN）假 canary 仍注册且可脱敏。
    #     fixture 全部为假值，不触碰任何真实配置。
    fixture = Path(tempfile.mkdtemp(prefix="m4_selftest_env_")) / "fake.env"
    fake_canaries = {
        "FAKE_API_KEY": "FakeCanaryKey91x",
        "FAKE_PASSWORD": "FakeCanaryPass77z",
        "ACCESS_TOKEN": "FakeAccessToken33q",
        "SERVICE_TOKEN": "FakeServiceToken55w",
    }
    noncred = {
        "DB_HOST": "host.example.invalid",
        "DB_PORT": "5432",
        "DB_USER": "fakeuser",
        "OPENAI_BASE_URL": "http://127.0.0.1",
        "RERANK_TOKEN_LIMIT_MODE": "modex123456",
        "MAX_TOKENS": "999999",
    }
    lines = [f"{k}={v}" for k, v in {**fake_canaries, **noncred}.items()]
    fixture.write_text("\n".join(lines), encoding="utf-8")
    reg = llmc.load_private_secrets_from_env(fixture)
    reg_true = sorted(k for k, v in reg.items() if v)
    reg_false = sorted(k for k, v in reg.items() if not v)
    nb06_pass = (
        reg_true == sorted(fake_canaries.keys())
        and reg_false == sorted(noncred.keys())
        and all(llmc.mask_secrets(v) != v for v in fake_canaries.values())
    )
    checks.append(
        {
            "check": "nb06_registry_precision_noncredential_excluded",
            "passed": nb06_pass,
            "registered_keys": reg_true,
            "excluded_keys": reg_false,
            "fixture_note": "全假值 fixture；注册后已从内存移除该批假值以外的干扰为零（假值仅测试期存在）",
        }
    )
    fixture.unlink(missing_ok=True)

    # 5) argv/stdout 只读计数：真实已注册凭据不得出现在命令行参数（stdout 由 secret 扫描覆盖）
    argv_joined = " ".join(sys.argv)
    argv_hits = sum(llmc.count_secret_occurrences(argv_joined, v) for v in _real_secrets())
    checks.append({"check": "argv_contains_no_registered_credential", "passed": argv_hits == 0, "count": argv_hits})

    # 6) 已有公开 artifact 只读计数（真实凭据零出现；值不输出）
    scan_dir = OUT_DIR
    art_hits = 0
    for p in scan_dir.rglob("*.json"):
        txt = p.read_text(encoding="utf-8", errors="replace")
        art_hits += sum(llmc.count_secret_occurrences(txt, v) for v in _real_secrets())
    checks.append({"check": "existing_public_artifacts_credential_count", "passed": art_hits == 0, "count": art_hits})

    results["registered_real_credentials_count"] = len(_real_secrets())
    results["checks"] = checks
    results["all_pass"] = all(c["passed"] for c in checks)
    _write_step("selftest", _sanitize(results))
    return 0 if results["all_pass"] else 4


def _real_secrets() -> list:
    """从内存注册表取真实私密值用于只读计数（不打印；模块级惰性初始化）。"""
    global _REAL_SECRETS_CACHE
    if _REAL_SECRETS_CACHE is None:
        _REAL_SECRETS_CACHE = list(llmc._REGISTERED_SECRETS)
    return _REAL_SECRETS_CACHE


_REAL_SECRETS_CACHE = None


# ---------------------------------------------------------------- P5 report aggregation
TAG = ""  # --out-tag：受序列化整改影响的 probe 重跑写入新 run 输出（如 p4_filter_run2.json）


def _preload_real_secrets() -> dict:
    """把既有私有配置的实际 secret 值注册进内存（主防线精确脱敏+只读计数用）；值零打印。
    快照在注册任何假 canary 之前完成，保证 _real_secrets 只含真实凭据。"""
    global _REAL_SECRETS_CACHE
    loaded = {}
    for label, path, keys in (
        ("repo_env", REPO / ".env", None),
        ("deploy_env_local", REPO / "deploy/doris/.env.local", None),
        ("ragflow_deploy_env", Path(r"E:\python\code\ragflow\docker\.env"), None),
    ):
        try:
            loaded[label] = llmc.load_private_secrets_from_env(path, keys)
        except Exception:  # noqa: BLE001
            loaded[label] = {"error": True}
    _REAL_SECRETS_CACHE = list(llmc._REGISTERED_SECRETS)
    return {k: sum(1 for v in m.values() if v is True) for k, m in loaded.items()}


def stage_report() -> int:
    agg = {"stage": "P5_aggregate", "at": _now()}
    names = ["p0_env", "p1_llm", "p2_inventory", "p3_create", f"p4_filter{TAG or ''}", "selftest"]
    for name in names:
        data = _load_step(name)
        agg[name.rsplit("_run", 1)[0] if name.startswith("p4_filter_run") else name] = data
    p = OUT_DIR / "probe_results.json"
    p.write_text(json.dumps(_sanitize(agg), ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"probe_results": str(p), "sha256": _sha256(p)}))
    return 0


def main(argv=None) -> int:
    global TAG
    ap = __import__("argparse").ArgumentParser(prog="m4_capability_probe")
    ap.add_argument(
        "--stage", required=True, choices=["env", "llm", "rfinventory", "rfcreate", "rffilter", "selftest", "report"]
    )
    ap.add_argument("--out-tag", default="", help="重跑输出后缀（如 _run2），不覆写旧 run 文件")
    a = ap.parse_args(argv)
    TAG = a.out_tag
    _preload_real_secrets()  # 内存注册实际私密值（主防线），零打印
    fn = {
        "env": stage_env,
        "llm": stage_llm,
        "rfinventory": stage_rfinventory,
        "rfcreate": stage_rfcreate,
        "rffilter": stage_rffilter,
        "selftest": stage_selftest,
        "report": stage_report,
    }[a.stage]
    return fn()


if __name__ == "__main__":
    sys.exit(main())
