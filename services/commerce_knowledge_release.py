# -*- coding: utf-8 -*-
"""commerce_m5 知识 KB 发布器（M5-01 所有权；独立 manifest/current/gate/journal，不复用 M4 路径写入）。

远端 = RAGFlow 专用 dataset（唯一名 commerce_m5_knowledge_v1，每条目一 doc 一 chunk）；
传输 = 实例级有界 m4_ragflow_transport（只读复用，不 patch 全局 SDK/不改 model/provider）。

安全语义（任务书硬约束）：
- 变更型请求不自动重试：TransportUnknownOutcome → 只读回读 reconcile，唯一确证对象才复用，
  否则 fail-closed（绝不盲重发）。
- 同内容重发布幂等：doc/chunk 已存在且四重判据（entry_id/ktype/kb_version/content_sha+body sha）
  全等 → 复用，不重复创建；stray（同 doc 下判据不符 chunk）按明确 id 删除后回读复核。
- 旧 KB/M4 dataset 零写触碰：只创建/写本批专用 dataset；发布前后取 dataset 公开清单比对基线。
- 凭据只在内存从既有 env 读取；错误只留安全类型/状态/脱敏路径。
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

KB_DIR = REPO / "knowledge/generated/commerce_m5"
RELEASE_DIR = KB_DIR / "release"
MANIFEST_PATH = KB_DIR / "kb_manifest.json"
GATE_PATH = RELEASE_DIR / "gate.json"
CURRENT_PATH = RELEASE_DIR / "current.json"
JOURNAL_PATH = RELEASE_DIR / "journal.jsonl"
PRE_PUBLISH_BASELINE = KB_DIR / "release" / "pre_publish_datasets.json"

DATASET_NAME = "commerce_m5_knowledge_v1"
KB_VERSION = "commerce-m5-kb-v1"
POINTER_VERSION = "commerce-m5-kb-pointer-v1"
HEADER_TAG = "[commerce_m5_kb]"

M4_DATASET_ID = "162c16d3d4de4b49b5b2ac6491170773"


class KnowledgeReleaseError(Exception):
    """发布失败（code + 脱敏 detail）。fail-closed 语义：调用方不得继续对外提供知识。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


# ---------- 小工具（本前缀私有实现；零字节改动既有模块） ----------

def sha256_text(t: str) -> str:
    import hashlib
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def atomic_write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    # 显式 LF 字节写盘：避免 Windows write_text 的 \n→\r\n 翻译破坏字节确定性
    tmp.write_bytes((json.dumps(obj, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    os.replace(tmp, path)


def append_journal(record: dict) -> None:
    JOURNAL_PATH.parent.mkdir(parents=True, exist_ok=True)
    with JOURNAL_PATH.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


# ---------- chunk 头行（唯一确证判据的载体） ----------

def format_chunk_content(entry: dict) -> str:
    """manifest entry → chunk 全文（头行 + 正文）。正文由 entry.body_lines 确定性渲染。"""
    body = "\n".join(entry["body_lines"])
    header = (f"{HEADER_TAG} entry_id={entry['entry_id']} | ktype={entry['ktype']}"
              f" | kb_version={KB_VERSION} | content_sha256={entry['content_sha256']}")
    return header + "\n" + body


def parse_chunk_header(content: str) -> dict | None:
    """头行 → {entry_id,ktype,kb_version,content_sha256}；非本 KB 格式返回 None。"""
    first = content.split("\n", 1)[0].strip()
    if not first.startswith(HEADER_TAG):
        return None
    out = {}
    for part in first[len(HEADER_TAG):].split("|"):
        if "=" not in part:
            return None
        k, v = part.strip().split("=", 1)
        out[k.strip()] = v.strip()
    for k in ("entry_id", "ktype", "kb_version", "content_sha256"):
        if k not in out:
            return None
    return out


def classify_chunks(chunks: list, entry: dict) -> tuple[list, list]:
    """四重判据分拣 good/stray：entry_id/ktype/kb_version 全等 且 body sha==content_sha256。"""
    good, stray = [], []
    for ch in chunks:
        content = getattr(ch, "content", None) if not isinstance(ch, dict) else ch.get("content")
        cid = getattr(ch, "id", None) if not isinstance(ch, dict) else ch.get("id")
        head = parse_chunk_header(content or "")
        body = (content or "").split("\n", 1)[1] if "\n" in (content or "") else ""
        ok = (head is not None
              and head["entry_id"] == entry["entry_id"]
              and head["ktype"] == entry["ktype"]
              and head["kb_version"] == KB_VERSION
              and head["content_sha256"] == entry["content_sha256"]
              and sha256_text(body) == entry["content_sha256"])
        (good if ok else stray).append({"id": cid, "content": content})
    return good, stray


# ---------- 有界 RAGFlow 只读客户端（复用已验证实例级 transport） ----------

def _load_env_creds():
    key, url = None, None
    for envf in (REPO / "rawflow/.env", REPO / ".env"):
        if envf.exists():
            for line in envf.read_text(encoding="utf-8", errors="replace").splitlines():
                s = line.strip()
                if s.startswith("RAGFLOW_API_KEY=") and not key:
                    key = s.split("=", 1)[1].strip().strip('"').strip("'")
                elif s.startswith("RAGFLOW_API_URL="):
                    url = s.split("=", 1)[1].strip().strip('"').strip("'")
            if key:
                break
    if not key:
        raise KnowledgeReleaseError("RAGFLOW_KEY_MISSING", "RAGFLOW_API_KEY 不在既有 env")
    return key, (url or "http://127.0.0.1").rstrip("/")


def make_client():
    from m4_ragflow_transport import make_bounded_ragflow, TransportPolicy
    key, url = _load_env_creds()
    pol = TransportPolicy(connect_timeout_s=5.0, read_timeout_s=30.0,
                           get_max_attempts=3, get_total_budget_s=45.0)
    return make_bounded_ragflow(api_key=key, base_url=url, policy=pol)


# ---------- 只读 GET 面 ----------

def list_datasets_public(rf) -> list[dict]:
    res = rf.get("/datasets", params={"page": 1, "page_size": 100})
    body = res.json()
    if body.get("code") != 0:
        raise KnowledgeReleaseError("DATASET_LIST_FAILED", f"code={body.get('code')}")
    data = body.get("data") or []
    out = []
    for d in data:
        out.append({"id": d.get("id"), "name": d.get("name"),
                     "document_count": d.get("document_count"), "chunk_count": d.get("chunk_count")})
    if len(data) >= 100:  # 单页上限：如实标 partial（本批对象远小于 100）
        raise KnowledgeReleaseError("DATASET_LIST_PARTIAL", ">=100 datasets，需分页扩展后再发布")
    return out


def list_documents(rf, dataset_id: str) -> list[dict]:
    res = rf.get(f"/datasets/{dataset_id}/documents", params={"page": 1, "page_size": 100})
    body = res.json()
    if body.get("code") != 0:
        raise KnowledgeReleaseError("DOC_LIST_FAILED", f"code={body.get('code')}")
    data = body.get("data")
    docs = data.get("docs") if isinstance(data, dict) else data
    docs = docs or []
    if len(docs) >= 100:
        raise KnowledgeReleaseError("DOC_LIST_PARTIAL", ">=100 docs")
    return [{"id": d.get("id"), "name": d.get("name")} for d in docs]


def list_chunks(rf, dataset_id: str, doc_id: str) -> list[dict]:
    res = rf.get(f"/datasets/{dataset_id}/documents/{doc_id}/chunks",
                  params={"page": 1, "page_size": 50})
    body = res.json()
    if body.get("code") != 0:
        raise KnowledgeReleaseError("CHUNK_LIST_FAILED", f"code={body.get('code')}")
    data = body.get("data")
    chunks = data.get("chunks") if isinstance(data, dict) else data
    chunks = chunks or []
    if len(chunks) >= 50:
        raise KnowledgeReleaseError("CHUNK_LIST_PARTIAL", ">=50 chunks")
    return [{"id": c.get("id"), "content": c.get("content")} for c in chunks]


# ---------- ensure（create-or-lookup，未知 outcome 只读回读） ----------

def ensure_dataset(rf, name: str) -> str:
    """唯一名确证 dataset id；不存在则创建；创建结果未知 → 回读唯一确证或 fail-closed。

    payload = M4-01 已证最小面 {name, parse_type:1, parser_id:'naive', permission:'me'}
    （avatar/description/chunk_method 会被拒 code=101——本回合实测再证）。"""
    sets = list_datasets_public(rf)
    hits = [d for d in sets if d["name"] == name]
    if len(hits) == 1:
        return hits[0]["id"]
    if len(hits) > 1:
        raise KnowledgeReleaseError("DATASET_NAME_DUP", f"{len(hits)} 同名 dataset")
    try:
        res = rf.post("/datasets", json={"name": name, "parse_type": 1,
                                          "parser_id": "naive", "permission": "me"})
        body = res.json() if hasattr(res, "json") else {}
    except Exception as e:  # TransportUnknownOutcome/TransportError → 只读回读
        code = getattr(e, "code", type(e).__name__)
        sets2 = list_datasets_public(rf)
        hits2 = [d for d in sets2 if d["name"] == name]
        if len(hits2) == 1:
            return hits2[0]["id"]  # 唯一确证：服务端已提交
        raise KnowledgeReleaseError(
            "DATASET_CREATE_UNKNOWN",
            f"{code} 且回读 hits={len(hits2)}——fail-closed 不盲重发") from None
    if body.get("code") != 0:
        raise KnowledgeReleaseError("DATASET_CREATE_FAILED", f"code={body.get('code')}")
    ds_id = (body.get("data") or {}).get("id")
    if not ds_id:
        raise KnowledgeReleaseError("DATASET_CREATE_NO_ID", "回执无 id")
    sets3 = list_datasets_public(rf)
    hits3 = [d for d in sets3 if d["id"] == ds_id and d["name"] == name]
    if len(hits3) != 1:
        raise KnowledgeReleaseError("DATASET_CREATE_READBACK_MISMATCH", f"hits={len(hits3)}")
    return ds_id


def ensure_doc(rf, dataset_id: str, doc_name: str, blob: bytes, stats: dict) -> str:
    """doc 只能经 multipart 上传创建（SDK/HTTP API 无空 doc 端点）；不触发 parse，
    正文 chunk 由 add_chunk 原子添加（M4 已证该类 chunk 真实可检索）。
    未知 outcome → 按唯一 doc 名回读确证或 fail-closed。"""
    docs = list_documents(rf, dataset_id)
    hits = [d for d in docs if d["name"] == doc_name]
    if len(hits) == 1:
        return hits[0]["id"]
    if len(hits) > 1:
        raise KnowledgeReleaseError("DOC_NAME_DUP", f"{len(hits)} 同名 doc: {doc_name[:24]}…")
    try:
        res = rf.post(f"/datasets/{dataset_id}/documents", json=None,
                       files=[("file", (doc_name, blob))])
        body = res.json() if hasattr(res, "json") else {}
    except Exception as e:
        code = getattr(e, "code", type(e).__name__)
        docs2 = list_documents(rf, dataset_id)
        hits2 = [d for d in docs2 if d["name"] == doc_name]
        if len(hits2) == 1:
            stats["committed_unconfirmed_resolved"] += 1
            return hits2[0]["id"]
        raise KnowledgeReleaseError(
            "DOC_CREATE_UNKNOWN",
            f"{code} 且回读 hits={len(hits2)}——fail-closed 不盲重发") from None
    if body.get("code") != 0:
        raise KnowledgeReleaseError("DOC_CREATE_FAILED",
                                     f"code={body.get('code')} doc={doc_name[:24]}…")
    payload = body.get("data")
    doc_list = payload if isinstance(payload, list) else (payload or {}).get("list") or []
    doc_id = doc_list[0].get("id") if doc_list else None
    if not doc_id:
        raise KnowledgeReleaseError("DOC_CREATE_NO_ID", doc_name[:24] + "…")
    stats["docs_created"] = stats.get("docs_created", 0) + 1
    return doc_id


def ensure_chunk(rf, dataset_id: str, doc_id: str, entry: dict, stats: dict) -> str:
    """四重判据 reconcile：恰一 good 且 0 stray → 复用；0/0 → 创建；未知 → 回读；异常形态 fail-closed。"""
    chunks = list_chunks(rf, dataset_id, doc_id)
    good, stray = classify_chunks(chunks, entry)
    if stray:
        ids = [s["id"] for s in stray if s["id"]]
        try:
            # 服务端契约：DELETE body 为 {"chunk_ids":[…]}（SDK delete_chunks 同形；裸列表会静默不删）
            rf.delete(f"/datasets/{dataset_id}/documents/{doc_id}/chunks",
                       {"chunk_ids": ids, "delete_all": False})
        except Exception as e:
            code = getattr(e, "code", type(e).__name__)
            chunks2 = list_chunks(rf, dataset_id, doc_id)
            good2, stray2 = classify_chunks(chunks2, entry)
            if not stray2:
                good, stray = good2, stray2  # 删除已生效（含未知 outcome 后确证）
            else:
                raise KnowledgeReleaseError(
                    "STRAY_DELETE_UNKNOWN", f"{code} 且回读 stray={len(stray2)}") from None
        else:
            chunks3 = list_chunks(rf, dataset_id, doc_id)
            good, stray = classify_chunks(chunks3, entry)
            stats["stray_deleted"] += len(ids)
    if len(good) == 1 and not stray:
        return good[0]["id"]  # 幂等复用
    if good or stray:
        raise KnowledgeReleaseError(
            "CHUNK_RECONCILE_FAILED",
            f"entry={entry['entry_id']} good={len(good)} stray={len(stray)}")
    content = format_chunk_content(entry)
    try:
        res = rf.post(f"/datasets/{dataset_id}/documents/{doc_id}/chunks",
                       json={"content": content, "important_keywords": ["commerce_m5_kb",
                                                                         entry["ktype"]]})
        body = res.json() if hasattr(res, "json") else {}
    except Exception as e:
        code = getattr(e, "code", type(e).__name__)
        chunks2 = list_chunks(rf, dataset_id, doc_id)
        good2, stray2 = classify_chunks(chunks2, entry)
        if len(good2) == 1 and not stray2:
            stats["committed_unconfirmed_resolved"] += 1
            return good2[0]["id"]  # 提交态未知但回读唯一确证
        raise KnowledgeReleaseError(
            "CHUNK_ADD_UNKNOWN_OUTCOME",
            f"{code} 且回读 good={len(good2)} stray={stray2}——fail-closed 不盲重发") from None
    if body.get("code") != 0:
        raise KnowledgeReleaseError("CHUNK_ADD_FAILED",
                                     f"code={body.get('code')} entry={entry['entry_id']}")
    stats["chunks_added"] += 1
    chunks4 = list_chunks(rf, dataset_id, doc_id)
    good4, stray4 = classify_chunks(chunks4, entry)
    if len(good4) == 1 and not stray4:
        return good4[0]["id"]
    raise KnowledgeReleaseError("CHUNK_ADD_READBACK_MISMATCH",
                                 f"good={len(good4)} stray={len(stray4)}")


# ---------- 状态读/写 ----------

def read_gate() -> dict | None:
    return read_json(GATE_PATH) if GATE_PATH.exists() else None


def read_current() -> dict | None:
    return read_json(CURRENT_PATH) if CURRENT_PATH.exists() else None


def load_manifest() -> dict:
    if not MANIFEST_PATH.exists():
        raise KnowledgeReleaseError("MANIFEST_MISSING", str(MANIFEST_PATH.name))
    return read_json(MANIFEST_PATH)


def manifest_file_sha256() -> str:
    import hashlib
    return hashlib.sha256(MANIFEST_PATH.read_bytes()).hexdigest()


def _capture_dataset_baseline(rf, tag: str) -> None:
    sets = list_datasets_public(rf)
    atomic_write_json(PRE_PUBLISH_BASELINE if tag == "pre" else
                       RELEASE_DIR / "post_publish_datasets.json",
                       {"tag": tag, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "capture_semantics":
                            "本次调用（publish/rebind/repair）前采样；非首次发布前基线。"
                            "首次发布前基线=Temp/m5_knowledge_live_inventory/live_inventory.json"
                            "（turn21 只读清单，5 旧 dataset）；v1 首发布采样字节见归档 archive_v1。",
                        "datasets": sets})


def assert_old_kbs_unchanged(baseline: dict, live: list[dict]) -> None:
    """旧 KB/M4 dataset（本批 dataset 以外全部）公开 id/计数必须与发布前完全一致。"""
    by_id = {d["id"]: d for d in live}
    for d in baseline["datasets"]:
        if d["id"] == M4_DATASET_ID or d["name"] == DATASET_NAME:
            continue  # M4 计数也核对；本批 dataset 排除
        live_d = by_id.get(d["id"])
        if not live_d or live_d["name"] != d["name"] \
                or live_d["document_count"] != d["document_count"] \
                or live_d["chunk_count"] != d["chunk_count"]:
            raise KnowledgeReleaseError("OLD_KB_DRIFT", f"id={d['id'][:8]}…")
    m4_live = by_id.get(M4_DATASET_ID)
    m4_base = next((x for x in baseline["datasets"] if x["id"] == M4_DATASET_ID), None)
    if m4_base and (not m4_live or m4_live["document_count"] != m4_base["document_count"]
                     or m4_live["chunk_count"] != m4_base["chunk_count"]):
        raise KnowledgeReleaseError("M4_DATASET_DRIFT", "800/800 基线漂移")


# ---------- 发布主流程 ----------

def publish(rf=None, *, allow_create: bool = True, force_new_seq: bool = False) -> dict:
    """staged manifest → 专用 dataset 全量条目 ensure → 原子激活 current/gate/journal。

    幂等：current 已指向同一内容绑定时直接 already_current（零远端变更、零 seq 递增）；
    force_new_seq=True（机制演练用）同内容也产出新 seq——全部条目复用已确证对象，零远端新增。"""
    manifest = load_manifest()
    entries = manifest["entries"]
    m_sha = manifest_file_sha256()
    rf = rf or make_client()
    _capture_dataset_baseline(rf, "pre")
    baseline = read_json(PRE_PUBLISH_BASELINE)
    assert_old_kbs_unchanged(baseline, baseline["datasets"])  # 发布前基线自检

    cur = read_current()
    binding_content = sha256_text(json.dumps(
        [{"eid": e["entry_id"], "csha": e["content_sha256"]} for e in entries],
        ensure_ascii=False, sort_keys=True))
    if not force_new_seq and cur and cur.get("state") == "released" \
            and cur.get("gate") == "open" \
            and cur.get("content_binding_sha256") == binding_content \
            and cur.get("manifest_sha256") == m_sha:
        _capture_dataset_baseline(rf, "post")
        return {"status": "already_current", "release_seq": cur["release_seq"],
                 "kb_version": cur["kb_version"], "remote_mutations": 0}

    stats = {"chunks_added": 0, "stray_deleted": 0, "committed_unconfirmed_resolved": 0,
              "docs_created": 0, "dataset_created": 0}
    dataset_id = ensure_dataset(rf, DATASET_NAME)
    pre_ids = {d["id"] for d in baseline["datasets"]}
    if dataset_id not in pre_ids:
        stats["dataset_created"] = 1
    docs_before = {d["id"] for d in list_documents(rf, dataset_id)}
    bindings = {}
    stats["docs_created"] = 0
    for entry in entries:
        doc_name = f"m5kb_{entry['entry_id'].replace(':', '__')}.md"
        blob = format_chunk_content(entry).encode("utf-8")
        doc_id = ensure_doc(rf, dataset_id, doc_name, blob, stats)
        chunk_id = ensure_chunk(rf, dataset_id, doc_id, entry, stats)
        bindings[entry["entry_id"]] = {"doc_id": doc_id, "doc_name": doc_name,
                                        "chunk_id": chunk_id,
                                        "content_sha256": entry["content_sha256"],
                                        "ktype": entry["ktype"]}
    stats["docs_created"] = sum(1 for b in bindings.values() if b["doc_id"] not in docs_before)
    # 激活（原子：current 最后写；gate 先 closed 再 open 由同一 current 原子提交承载）
    prev_seq = (cur or {}).get("release_seq", 0)
    seq = prev_seq + 1
    now_utc = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    pointer = {"pointer_version": POINTER_VERSION, "release_seq": seq, "kind": "commerce_m5_knowledge",
                "kb_version": KB_VERSION, "manifest_version": manifest["manifest_version"],
                "manifest_sha256": m_sha, "dataset_id": dataset_id, "dataset_name": DATASET_NAME,
                "content_binding_sha256": binding_content,
                "entry_count": len(entries),
                "bindings": bindings,
                "data_version": manifest.get("data_version"),
                "state": "released", "gate": "open",
                "published_at": now_utc, "journal": "journal.jsonl",
                "mechanism_drill": False}
    atomic_write_json(CURRENT_PATH, pointer)
    gate = {"gate_version": "commerce-m5-kb-gate-v1", "state": "open", "release_seq": seq,
             "reason": "publish", "at": now_utc}
    atomic_write_json(GATE_PATH, gate)
    append_journal({"seq": seq, "action": ("republish_rebind" if not stats["chunks_added"]
                     and not stats["dataset_created"] else "publish"),
                     "at": now_utc, "kb_version": KB_VERSION, "manifest_sha256": m_sha,
                     "content_binding_sha256": binding_content, "dataset_id": dataset_id,
                     "stats": stats})
    _capture_dataset_baseline(rf, "post")
    post = read_json(RELEASE_DIR / "post_publish_datasets.json")
    assert_old_kbs_unchanged(baseline, post["datasets"])
    return {"status": "published", "release_seq": seq, "kb_version": KB_VERSION,
             "dataset_id": dataset_id, "stats": stats, "entry_count": len(entries),
             "content_binding_sha256": binding_content}


def rollback_drill(rf=None) -> dict:
    """机制演练：current 新 seq 指向上一 binding（同已核内容）；远端零变更。明示 drill。"""
    cur = read_current()
    if not cur or cur.get("state") != "released":
        raise KnowledgeReleaseError("NOTHING_TO_ROLLBACK", "无 released current")
    prev_seq = cur["release_seq"]
    target_seq = prev_seq - 1
    journal = [json.loads(x) for x in
                JOURNAL_PATH.read_text(encoding="utf-8").splitlines() if x.strip()]
    prior = next((j for j in journal if j.get("seq") == target_seq
                   and j.get("content_binding_sha256")), None)
    if not prior:
        raise KnowledgeReleaseError("NO_PRIOR_BINDING", f"journal 无 seq={target_seq}")
    if prior["content_binding_sha256"] != cur.get("content_binding_sha256"):
        # 绑定（doc/chunk 映射）随 current 保存；仅同内容回指可保证映射有效——异内容回退需重新 publish
        raise KnowledgeReleaseError("ROLLBACK_REQUIRES_SAME_CONTENT",
                                     "安全回退仅支持同内容 binding 回指；异内容请重新 publish")
    seq = prev_seq + 1
    now_utc = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    pointer = dict(cur)
    pointer.update({"release_seq": seq, "content_binding_sha256": prior["content_binding_sha256"],
                     "manifest_sha256": prior["manifest_sha256"],
                     "kb_version": prior["kb_version"],
                     "state": "released", "gate": "open", "published_at": now_utc,
                     "mechanism_drill": True, "drill_note":
                     "机制演练：binding=已核历史内容回指；非新增业务数据；远端零变更"})
    atomic_write_json(CURRENT_PATH, pointer)
    atomic_write_json(GATE_PATH, {"gate_version": "commerce-m5-kb-gate-v1", "state": "open",
                                    "release_seq": seq, "reason": "rollback_drill", "at": now_utc})
    append_journal({"seq": seq, "action": "rollback_drill", "at": now_utc,
                     "kb_version": prior["kb_version"],
                     "manifest_sha256": prior["manifest_sha256"],
                     "content_binding_sha256": prior["content_binding_sha256"],
                     "dataset_id": cur["dataset_id"], "stats": {"remote_mutations": 0}})
    return {"status": "rollback_drill_done", "release_seq": seq,
             "bound_to_content_seq": target_seq, "remote_mutations": 0}


def status() -> dict:
    cur, gate = read_current(), read_gate()
    m = load_manifest() if MANIFEST_PATH.exists() else None
    return {"current": cur, "gate": gate,
             "manifest": {"kb_version": (m or {}).get("kb_version"),
                           "entry_count": len((m or {}).get("entries", [])),
                           "manifest_sha256": manifest_file_sha256() if m else None}}
