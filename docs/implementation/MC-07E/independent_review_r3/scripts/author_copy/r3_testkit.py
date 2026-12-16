# -*- coding: utf-8 -*-
"""MC-07E/revision3 测试公共件（本批 Temp；由两个授权测试文件按路径加载）——零 HTTP：
- 传输隔离+计数：agent.unified.model.bounded_post_chat 与 BoundedChargedCommerceModel._call_once 两路径均替换为本地有界 stub 并计数；
  未预期的传输 → 记录并使测试失败；不读 env key、不发请求。
- 忠实 RF transport stub（复用已签 KB514B 测试替身）。
- 真实 turn 断言：rt.ask(knowledge) 的 user-facing 结果/kb_result/provenance 与同 bundle；CommerceKnowledge.query / V2.query 计数。
"""
import json
import os
import sys
import tempfile
import threading
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
for _p in (str(REPO), str(REPO / "services"), str(REPO / "api")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
BATCH = Path(r'C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_pro_review_r3\out\author')

LOCK = threading.Lock()
COUNTS = {"bounded_post_chat": 0, "charged_call_once": 0, "legacy_query": 0, "v2_query": 0, "unexpected_transport": []}
ALLOW = {"bounded_post_chat": False, "charged_call_once": False}
TK_ROUTE = {"enabled": False, "description": "解释 M01 口径", "query": "解释 M01 口径"}

import agent.unified.model as M  # noqa: E402
import commerce_knowledge as CK  # noqa: E402
import services.commerce_knowledge_v2 as K2  # noqa: E402

_ORIG = {"bpc": M.bounded_post_chat, "once": M.BoundedChargedCommerceModel._call_once, "lq": None, "v2q": None}
import builtins as _bi  # noqa: E402
if not hasattr(_bi, "_R3_ORIG"):
    # 首次加载：此刻类方法尚未被本 testkit 包装（若已被其它进程残留包装则无法判定；测试以冷进程运行为准）
    _bi._R3_ORIG = {"bpc": M.bounded_post_chat, "once": M.BoundedChargedCommerceModel._call_once,
                    "lq": CK.CommerceKnowledge.query, "v2q": K2.CommerceKnowledgeV2.query}
_ORIG = dict(_bi._R3_ORIG)


def reset_counts(allow_knowledge_model=False, allow_planner_model=False):
    with LOCK:
        COUNTS.update({"bounded_post_chat": 0, "charged_call_once": 0, "legacy_query": 0, "v2_query": 0, "unexpected_transport": []})
        ALLOW["bounded_post_chat"] = allow_knowledge_model
        ALLOW["charged_call_once"] = allow_planner_model


def _bpc(base_url, model, messages, api_key, *a, **k):
    with LOCK:
        COUNTS["bounded_post_chat"] += 1
        if not ALLOW["bounded_post_chat"]:
            COUNTS["unexpected_transport"].append("bounded_post_chat")
        n = COUNTS["bounded_post_chat"]
    rec = {"url_path": "/chat/completions", "host": "local-stub", "request_summary": {"model": model, "messages_count": len(messages), "messages_total_chars": 0,
            "headers_whitelist": {"Authorization": "stub"}, "tools_bound": 0, "transport": "LOCAL STUB (zero HTTP)"},
            "attempts": [{"attempt": 1, "http_status": 200, "latency_ms": 0, "finish_reason": "stop", "usage": {"prompt_tokens": 1, "completion_tokens": 1}, "model_returned": "local-stub"}],
            "request_count": 1, "ok": True, "content": "【本地有界 stub 汇总】基于 knowledge_explain 结构化结果；无网络。", "usage": {"prompt_tokens": 1, "completion_tokens": 1}, "model_returned": "local-stub"}
    # 路由 stub（显式开启）：首个 supervisor 父调用返回 task(business_knowledge_agent) tool_call（真实模型的路由协议），之后返回纯文本
    if TK_ROUTE["enabled"] and n == 1:
        rec["content"] = ""
        rec["tool_calls_raw"] = [{"id": "call_r3_route", "type": "function",
                                  "function": {"name": "task", "arguments": json.dumps({"subagent_type": "business_knowledge_agent", "description": TK_ROUTE["description"], "query": TK_ROUTE["query"]}, ensure_ascii=False)}}]
    return rec


def _once(self, messages, *, temperature, max_tokens):
    with LOCK:
        COUNTS["charged_call_once"] += 1
        if not ALLOW["charged_call_once"]:
            COUNTS["unexpected_transport"].append("charged_call_once")
    return {"ok": True, "content": json.dumps({"plan": {"contract": "commerce_m5/query_plan@1", "chain": "unsupported", "intent": "unsupported"}}),
            "usage": {"prompt_tokens": 1, "completion_tokens": 1}, "model": "local-stub", "status_code": 200}


def install_stubs():
    M.bounded_post_chat = _bpc
    M.BoundedChargedCommerceModel._call_once = _once
    def _lq(self, *a, **k):
        with LOCK:
            COUNTS["legacy_query"] += 1
        return _ORIG["lq"](self, *a, **k)
    def _v2q(self, *a, **k):
        with LOCK:
            COUNTS["v2_query"] += 1
        return _ORIG["v2q"](self, *a, **k)
    _lq._r3_stub = True; _v2q._r3_stub = True
    CK.CommerceKnowledge.query = _lq
    K2.CommerceKnowledgeV2.query = _v2q
    # RF transport stub：在已签接缝 commerce_knowledge_release.make_client 注入忠实 retrieve stub（零 RF HTTP）。
    # 表按 dataset_id 分区：legacy 表由**真实** legacy KB（已签 manifest entries + bindings + format_chunk_content）构造，
    # 使 legacy 检索返回通过全部已签核验（header/version/content_sha256）的真实条目；kb514 表由 Temp released 样例提供。
    import commerce_knowledge_release as _CKR
    def _make_client():
        return _RfStub(TK_RF_TABLE)
    _make_client._r3_stub = True
    if not hasattr(_bi, "_R3_ORIG_MAKE_CLIENT"):
        _bi._R3_ORIG_MAKE_CLIENT = _CKR.make_client
    _CKR.make_client = _make_client


TK_RF_TABLE: dict = {"by_dataset": {}}


def build_legacy_rf_table() -> dict:
    """由真实 legacy CommerceKnowledge（manifest entries + bindings）构造 dataset→doc_id→chunk 表（format_chunk_content 已签构造）。"""
    import commerce_knowledge as _CK
    import commerce_knowledge_release as _CKR
    from types import SimpleNamespace as _NS
    k = _CK.CommerceKnowledge()
    entries = {e["entry_id"]: e for e in k.manifest["entries"]}
    table = {}
    for eid, b in k._bindings().items():
        e = entries[eid]
        content = _CKR.format_chunk_content(e)
        table[b["doc_id"]] = _NS(id=b["chunk_id"], document_id=b["doc_id"], content=content, similarity=0.9)
    return {k.pointer["dataset_id"]: table}


class _RfStub:
    """忠实 RF 公开 retrieve 签名的本地替身（零 HTTP）；按 dataset_id 分区；记录调用并计入 COUNTS（检索成功/次数的可靠证据）。"""
    def __init__(self, table):
        self.table = table; self.calls = []
    def retrieve(self, *, dataset_ids, question, document_ids, top_k, page, page_size, similarity_threshold, vector_similarity_weight):
        self.calls.append({"dataset_ids": list(dataset_ids), "document_ids": list(document_ids), "top_k": top_k, "question": question})
        with LOCK:
            COUNTS["rf_retrieve"] = COUNTS.get("rf_retrieve", 0) + 1
        out = []
        for ds in dataset_ids:
            tbl = (self.table.get("by_dataset") or {}).get(ds) or {}
            out += [c for c in tbl.values() if getattr(c, "document_id", None) in document_ids]
        with LOCK:
            if out:
                COUNTS["rf_chunks_returned"] = COUNTS.get("rf_chunks_returned", 0) + len(out)
        return out[:top_k]


def uninstall_stubs():
    M.bounded_post_chat = _ORIG["bpc"]
    M.BoundedChargedCommerceModel._call_once = _ORIG["once"]
    CK.CommerceKnowledge.query = _ORIG["lq"]
    K2.CommerceKnowledgeV2.query = _ORIG["v2q"]
    import commerce_knowledge_release as _CKR
    _CKR.make_client = _bi._R3_ORIG_MAKE_CLIENT


def counts():
    with LOCK:
        return json.loads(json.dumps(COUNTS))


def assert_no_unexpected_transport(testcase):
    c = counts()
    testcase.assertEqual(c["unexpected_transport"], [], f"未预期模型传输: {c['unexpected_transport']}")


def temp_root(prefix):
    return Path(tempfile.mkdtemp(prefix=prefix, dir=str(BATCH)))


def write_counts(name, extra=None):
    c = counts(); c.update(extra or {})
    (BATCH / f"counts_{name}.json").write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")
    return c
