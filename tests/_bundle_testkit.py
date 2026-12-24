"""正式测试 helper（MC-07F；所有权 tests/_bundle_testkit.py）——零 HTTP 测试隔离，替代被忽略的 Temp r3 testkit。

- 两路径模型传输隔离+计数：agent.unified.model.bounded_post_chat（知识汇总/supervisor 子层）与
  BoundedChargedCommerceModel._call_once（planner）替换为本地有界 stub 并计数；未显式允许 → 计入 unexpected（测试据此失败）；
  不读 env key、不发请求。stub 返回与真实契约同形（attempts/request_count/ok/content/usage）。
- RF transport stub：经已签 commerce_knowledge_release.make_client 接缝注入忠实 retrieve（按 dataset_id 分区）；
  legacy 表由**真实** legacy KB（已签 manifest entries + bindings + format_chunk_content）构造 → 通过全部已签核验。
- 路由 stub：显式开启时首个 supervisor 父调用返回 task(business_knowledge_agent) tool_call（真实路由协议）。
- 冷进程：关键正向以 `python -B <testfile> R3CASE <name> <out>` 自调用，PYTHONDONTWRITEBYTECODE=1 / PYTHONUTF8=1 继承。
"""

from __future__ import annotations

import builtins as _bi
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services"), str(REPO / "api")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

LOCK = threading.Lock()
COUNTS: dict = {
    "bounded_post_chat": 0,
    "charged_call_once": 0,
    "rf_retrieve": 0,
    "rf_chunks_returned": 0,
    "unexpected_transport": [],
}
ALLOW = {"bounded_post_chat": False, "charged_call_once": False}
ROUTE = {"enabled": False, "description": "", "query": ""}
RF_TABLE: dict = {"by_dataset": {}}
TK_ROUTE = ROUTE  # 兼容别名（r3 测试文件沿用该名）
TK_RF_TABLE = RF_TABLE  # 兼容别名
_APPROVED_C_ROOT = Path(
    "C:/Users/Administrator/.codex/visualizations/2026/12/02/01a234d9-68b8-72f3-9b26-3458367cb12e/mc07f_pro_review_r2"
)
_DEFAULT_BATCH = REPO / "Temp/mc_author/MC-07F/revision3"  # revision3 默认（revision2/implementation 现为冻结原件）


def resolve_batch_dir() -> Path:
    """F-N2：受信输出目录/临时根——仅 (a) repo Temp/mc_author/** 下，或 (b) scope 批准的独立 C 工作根下；
    由 MC07F_BATCH_DIR 选择；其它路径一律回落默认（干净，不抛未捕获 ValueError）。冷输出绝不写已冻结的 E 原件目录。"""
    v = os.environ.get("MC07F_BATCH_DIR")
    p = Path(v).resolve() if v else _DEFAULT_BATCH
    for base in (REPO / "Temp/mc_author", _APPROVED_C_ROOT):
        try:
            p.relative_to(base.resolve())
            if "MC-07E" in p.parts or p.name in (
                "implementation",
                "revision2",
                "revision2_source",
                "revision3_source",
                "MC-07F_source_before",
            ):
                break  # 冻结原件/归档目录一律拒（revision2 自 revision3 起冻结）
            p.mkdir(parents=True, exist_ok=True)
            return p
        except ValueError:
            continue
    _DEFAULT_BATCH.mkdir(parents=True, exist_ok=True)
    return _DEFAULT_BATCH


BATCH_DIR = resolve_batch_dir()

import commerce_knowledge as CK  # noqa: E402
import commerce_knowledge_release as CKR  # noqa: E402

import agent.unified.model as M  # noqa: E402
import services.commerce_knowledge_v2 as K2  # noqa: E402

if not hasattr(_bi, "_MC07F_ORIG"):
    _bi._MC07F_ORIG = {
        "bpc": M.bounded_post_chat,
        "once": M.BoundedChargedCommerceModel._call_once,
        "lq": CK.CommerceKnowledge.query,
        "v2q": K2.CommerceKnowledgeV2.query,
        "make_client": CKR.make_client,
    }
_ORIG = _bi._MC07F_ORIG


def reset_counts(allow_knowledge_model=False, allow_planner_model=False):
    with LOCK:
        COUNTS.update(
            {
                "bounded_post_chat": 0,
                "charged_call_once": 0,
                "rf_retrieve": 0,
                "rf_chunks_returned": 0,
                "unexpected_transport": [],
            }
        )
        ALLOW["bounded_post_chat"] = allow_knowledge_model
        ALLOW["charged_call_once"] = allow_planner_model


def counts():
    with LOCK:
        return json.loads(json.dumps(COUNTS))


def assert_no_unexpected_transport(testcase):
    c = counts()
    testcase.assertEqual(c["unexpected_transport"], [], f"未预期模型传输: {c['unexpected_transport']}")


def _bpc(base_url, model, messages, api_key, *a, **k):
    with LOCK:
        COUNTS["bounded_post_chat"] += 1
        if not ALLOW["bounded_post_chat"]:
            COUNTS["unexpected_transport"].append("bounded_post_chat")
        n = COUNTS["bounded_post_chat"]
    rec = {
        "url_path": "/chat/completions",
        "host": "local-stub",
        "request_summary": {
            "model": model,
            "messages_count": len(messages),
            "messages_total_chars": 0,
            "headers_whitelist": {"Authorization": "stub"},
            "tools_bound": 0,
            "transport": "LOCAL STUB (zero HTTP)",
        },
        "attempts": [
            {
                "attempt": 1,
                "http_status": 200,
                "latency_ms": 0,
                "finish_reason": "stop",
                "usage": {"prompt_tokens": 1, "completion_tokens": 1},
                "model_returned": "local-stub",
            }
        ],
        "request_count": 1,
        "ok": True,
        "content": "【本地有界 stub 汇总】基于 knowledge_explain 结构化结果；无网络。",
        "usage": {"prompt_tokens": 1, "completion_tokens": 1},
        "model_returned": "local-stub",
    }
    if ROUTE["enabled"] and n == 1:
        rec["content"] = ""
        rec["tool_calls_raw"] = [
            {
                "id": "call_f_route",
                "type": "function",
                "function": {
                    "name": "task",
                    "arguments": json.dumps(
                        {
                            "subagent_type": "business_knowledge_agent",
                            "description": ROUTE["description"],
                            "query": ROUTE["query"],
                        },
                        ensure_ascii=False,
                    ),
                },
            }
        ]
    return rec


def _once(self, messages, *, temperature, max_tokens):
    with LOCK:
        COUNTS["charged_call_once"] += 1
        if not ALLOW["charged_call_once"]:
            COUNTS["unexpected_transport"].append("charged_call_once")
    return {
        "ok": True,
        "content": json.dumps(
            {"plan": {"contract": "commerce_m5/query_plan@1", "chain": "unsupported", "intent": "unsupported"}}
        ),
        "usage": {"prompt_tokens": 1, "completion_tokens": 1},
        "model": "local-stub",
        "status_code": 200,
    }


class RfStub:
    """忠实 RF 公开 retrieve 签名的本地替身（零 HTTP）。"""

    def __init__(self, table):
        self.table = table
        self.calls: list = []

    def retrieve(
        self,
        *,
        dataset_ids,
        question,
        document_ids,
        top_k,
        page,
        page_size,
        similarity_threshold,
        vector_similarity_weight,
    ):
        self.calls.append(
            {"dataset_ids": list(dataset_ids), "document_ids": list(document_ids), "top_k": top_k, "question": question}
        )
        with LOCK:
            COUNTS["rf_retrieve"] += 1
        out = []
        for ds in dataset_ids:
            tbl = (self.table.get("by_dataset") or {}).get(ds) or {}
            out += [c for c in tbl.values() if getattr(c, "document_id", None) in document_ids]
        with LOCK:
            COUNTS["rf_chunks_returned"] += len(out)
        return out[:top_k]


def _make_client():
    return RfStub(RF_TABLE)


def build_legacy_rf_table() -> dict:
    """由真实 legacy CommerceKnowledge 构造 dataset→doc_id→chunk（format_chunk_content 已签构造）。"""
    k = CK.CommerceKnowledge()
    entries = {e["entry_id"]: e for e in k.manifest["entries"]}
    table = {}
    for eid, b in k._bindings().items():
        e = entries[eid]
        content = CKR.format_chunk_content(e)
        table[b["doc_id"]] = SimpleNamespace(id=b["chunk_id"], document_id=b["doc_id"], content=content, similarity=0.9)
    return {k.pointer["dataset_id"]: table}


def install_stubs():
    M.bounded_post_chat = _bpc
    M.BoundedChargedCommerceModel._call_once = _once

    def _lq(self, *a, **k):
        return _ORIG["lq"](self, *a, **k)

    def _v2q(self, *a, **k):
        return _ORIG["v2q"](self, *a, **k)

    CK.CommerceKnowledge.query = _lq
    K2.CommerceKnowledgeV2.query = _v2q
    CKR.make_client = _make_client


def uninstall_stubs():
    M.bounded_post_chat = _ORIG["bpc"]
    M.BoundedChargedCommerceModel._call_once = _ORIG["once"]
    CK.CommerceKnowledge.query = _ORIG["lq"]
    K2.CommerceKnowledgeV2.query = _ORIG["v2q"]
    CKR.make_client = _ORIG["make_client"]


def temp_root(prefix: str) -> Path:
    BATCH_DIR.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=prefix, dir=str(BATCH_DIR)))


def run_cold(test_file: str, name: str, out_path: Path, timeout=600) -> dict:
    """独立冷进程执行 `<test_file> R3CASE <name> <out>`，返回 out JSON。"""
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", MC07F_BATCH_DIR=str(BATCH_DIR))
    py = str(REPO / ".venv/Scripts/python.exe")
    r = subprocess.run(
        [py, "-B", test_file, "R3CASE", name, str(out_path)],
        cwd=str(REPO),
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if r.returncode != 0:
        raise AssertionError(f"cold case {name} rc={r.returncode}\n{r.stderr[-1500:]}")
    return json.loads(Path(out_path).read_text(encoding="utf-8"))


def rmtree(p: Path):
    shutil.rmtree(p, ignore_errors=True)
