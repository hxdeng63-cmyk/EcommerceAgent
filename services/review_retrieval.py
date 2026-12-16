# -*- coding: utf-8 -*-
"""M4-04 受控评论检索（04 所有权）。

检索协议（任务书：候选约束先行，禁止全库 TopK 后相交）：
1. 候选：02 受控 SQL 面（services/m4_doris_client.execute_m4，白名单 3 视图）按业务过滤
   （品类 EXISTS 去重 / 州 / 购买月 / 时间窗 / delivered）得出候选 review_keys；
   参数逐项正则白名单校验（同 render_template 纪律），守卫仍全链生效。
2. 映射过滤：候选 review_keys → doc_ids（仅当前 index pointer 激活代的可信 v2 映射）。
   空候选 / 零映射 → 本地短路返回空，绝不下发请求（document_ids=[] 会被服务端解释为全库——
   official build 源码边界 + 04 实测；客户端禁止发送空列表）。
3. 候选范围内语义检索：RAGFlow retrieve（route A：document_ids doc 级硬过滤——01 已验证正反探针；
   官方 commit 70ed4c95d 源码证明 doc_id terms 进 knn.filter 与文本 bool filter——过滤范围内
   ANN/融合，不冒称严格精确最近邻；reranker 未配置，不伪称重排）。
4. 逐 chunk 回核（证据必须可回原真实文本）：document_id/chunk_id 必须在可信映射；
   chunk 头行解析 review_key/order_id 与映射一致；正文 sha == 已批 corpus manifest；
   review_key ∈ 候选集（越界证据 = 过滤失败 → 整体 fail-closed，不静默丢弃）。
5. 版本：检索前后 D6 + M4 corpus + M4 index 三方快照全等才提交；stale/switching/corrupt
   fail-closed。返回正文仅作为证据数据（来源/版本/校验随附），不承载任何指令语义。

覆盖率口径：仅报候选∩已索引范围的实际覆盖率；结论只称『已索引候选范围 TopK』。
"""
from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "services"))
sys.path.insert(0, str(REPO / "scripts/data_collection"))

import m4_release  # noqa: E402
import review_index  # noqa: E402
from review_index import CorpusRefused  # noqa: E402,F401

RELEASE_DIR = REPO / "knowledge/generated/m4/release"

# 候选参数白名单（与 services/m4_doris_client.render_template 同纪律）
_RE_CATEGORY = re.compile(r"^[a-z0-9_]{1,64}$")
_RE_STATE = re.compile(r"^[A-Z]{2}$")
_RE_YM = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_RE_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MAX_CATEGORIES = 8
MAX_STATES = 10
MAX_CANDIDATES = 1500

_RAGFLOW_ENV_FILES = (REPO / "rawflow/.env", REPO / ".env")


def _rf_client():
    """RAGFlow 客户端（实例级有界传输适配）：key/base 只从既有 env 内存读取；值零打印。

    有界性由 services/m4_ragflow_transport.py 实例级显式 per-request timeout 保证
    （root 反例证明 socket.setdefaulttimeout 对 requests 无约束力——不再依赖/不再设置）。"""
    from m4_ragflow_transport import make_bounded_ragflow
    key, env_url = None, None
    for envf in _RAGFLOW_ENV_FILES:
        if envf.exists():
            for line in envf.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.strip().startswith("RAGFLOW_API_KEY=") and not key:
                    key = line.split("=", 1)[1].strip().strip('"').strip("'")
                elif line.strip().startswith("RAGFLOW_API_URL="):
                    env_url = line.split("=", 1)[1].strip().strip('"').strip("'")
            if key:
                break
    if not key:
        raise CorpusRefused("RAGFLOW_KEY_MISSING", "RAGFLOW_API_KEY 不在既有 env（拒绝）")
    os.environ.setdefault("NO_PROXY", "127.0.0.1,localhost")  # 进程内代理豁免（非超时机制）
    return make_bounded_ragflow(api_key=key, base_url=(env_url or "http://127.0.0.1").rstrip("/"))


def build_candidates_sql(*, categories=None, states=None, purchase_ym=None,
                         window_start=None, window_end=None, delivered_only=False,
                         late_group=None, limit: int = MAX_CANDIDATES) -> str:
    """候选 SQL（02 白名单视图；字面量逐项校验；守卫层仍全链生效）。"""
    clauses = ["e.text_ready = 1", "e.review_score BETWEEN 1 AND 5"]
    if categories is not None:
        if not categories or len(categories) > MAX_CATEGORIES:
            raise CorpusRefused("BAD_PARAM", f"categories={len(categories or [])}")
        for c in categories:
            if not _RE_CATEGORY.match(c):
                raise CorpusRefused("BAD_PARAM", f"category={c[:12]}…")
        inlist = ", ".join("'" + c + "'" for c in categories)
        clauses.append(
            "EXISTS (SELECT 1 FROM commerce_dw.m4_v_category_member m "
            f"WHERE m.order_id = o.order_id AND m.category IN ({inlist}))")
    if states:
        if len(states) > MAX_STATES:
            raise CorpusRefused("BAD_PARAM", f"states={len(states)}")
        for s in states:
            if not _RE_STATE.match(s):
                raise CorpusRefused("BAD_PARAM", f"state={s[:12]}…")
        clauses.append("o.customer_state IN (" + ", ".join("'" + s + "'" for s in states) + ")")
    if purchase_ym:
        if not _RE_YM.match(purchase_ym):
            raise CorpusRefused("BAD_PARAM", f"purchase_ym={purchase_ym[:12]}…")
        clauses.append(f"o.purchase_ym = '{purchase_ym}'")
    if window_start:
        if not _RE_DATE.match(window_start):
            raise CorpusRefused("BAD_PARAM", f"window_start={window_start[:12]}…")
        clauses.append(f"o.purchase_ts >= '{window_start} 00:00:00'")
    if window_end:
        if not _RE_DATE.match(window_end):
            raise CorpusRefused("BAD_PARAM", f"window_end={window_end[:12]}…")
        clauses.append(f"o.purchase_ts < '{window_end} 00:00:00'")
    if delivered_only:
        clauses.append("o.m13_eligible = 1")
    if late_group:
        if late_group not in ("late", "on_time"):
            raise CorpusRefused("BAD_PARAM", f"late_group={late_group}")
        clauses.append(f"o.late_group = '{late_group}'")
    if not (1 <= int(limit) <= MAX_CANDIDATES):
        raise CorpusRefused("BAD_PARAM", f"limit={limit}")
    return ("SELECT DISTINCT e.review_key "
            "FROM commerce_dw.m4_v_review_evidence e "
            "JOIN commerce_dw.m4_v_order_scope o ON o.order_id = e.order_id "
            "WHERE " + " AND ".join(clauses) + f" LIMIT {int(limit)}")


class ReviewRetriever:
    """已批语料 + 当前激活索引之上的候选内语义检索（NB01 判据内建）。"""

    def __init__(self, row_cap: int = 2000, release_dir: Path | None = None):
        rd = Path(release_dir) if release_dir else RELEASE_DIR
        self.release_dir = rd
        self.corpus = review_index.load_verified_corpus(row_cap=row_cap, release_dir=rd)
        self.mapping_state = review_index.load_index_mapping(row_cap=row_cap, release_dir=rd)
        if not self.mapping_state.get("active"):
            raise CorpusRefused("INDEX_NOT_ACTIVE",
                                 f"reason={self.mapping_state.get('reason')}")
        mp = self.mapping_state["mapping"]
        self.by_doc: dict[str, str] = {}
        self.by_chunk: dict[str, str] = {}
        for rk, m in mp.items():
            if m["doc_id"] in self.by_doc:
                raise CorpusRefused("MAPPING_FANOUT", f"doc_id 复用: {m['doc_id']}")
            self.by_doc[m["doc_id"]] = rk
            self.by_chunk[m["chunk_id"]] = rk
        self.dataset_id = self.mapping_state["dataset_id"]
        self.rf = None  # 延迟连接（离线单测不触发）

    def _snapshot(self) -> dict:
        from doris_client import snapshot_versions
        d6 = snapshot_versions()
        return {"d6": {"pointer": d6.pointer_sha256, "gate": d6.gate_sha256,
                        "dv": d6.active_data_version},
                "corpus": m4_release.corpus_snapshot(RELEASE_DIR),
                "index": m4_release.index_snapshot(RELEASE_DIR)}

    @staticmethod
    def _assert_same(before: dict, after: dict) -> None:
        for face in ("d6", "corpus", "index"):
            b, a = before[face], after[face]
            for k in b:
                if b[k] != a.get(k):
                    raise CorpusRefused("STATE_DRIFT", f"{face}.{k} 检索期间漂移（结果丢弃）")

    def candidates(self, **filters) -> list[str]:
        from m4_doris_client import execute_m4
        sql = build_candidates_sql(**filters)
        res = execute_m4(sql, row_cap=MAX_CANDIDATES, timeout_s=120)
        cols = res["columns"]
        keys = [r[0] for r in res["rows"]] if cols == ["review_key"] else []
        seen, out = set(), []
        for k in keys:
            if k not in seen:
                seen.add(k)
                out.append(k)
        return out

    def search(self, question: str, candidate_keys: list[str], *, top_k: int = 5,
               similarity_threshold: float = 0.2,
               vector_similarity_weight: float = 0.3) -> dict:
        """候选范围内语义检索 + 逐 chunk 回核。空候选/零映射 → 本地短路（不发请求）。"""
        if not question or not question.strip():
            raise CorpusRefused("EMPTY_QUESTION", "question 为空")
        if not (1 <= int(top_k) <= 2048):
            raise CorpusRefused("BAD_PARAM", f"top_k={top_k}")
        before = self._snapshot()
        seen: set[str] = set()
        uniq = [k for k in candidate_keys if not (k in seen or seen.add(k))]
        indexed = [k for k in uniq if k in self.mapping_state["mapping"]]
        coverage = {"candidates": len(uniq), "candidates_indexed": len(indexed),
                     "coverage_ratio": (len(indexed) / len(uniq)) if uniq else None,
                     "scope_statement": "已索引候选范围 TopK（非全库 TopK 相交）"}
        if not indexed:
            return {"ok": True, "request_sent": False, "chunks": [], "coverage": coverage,
                     "question_chars": len(question),
                     "reason": "候选为空或候选均未索引——本地短路，不发送请求（禁止空 document_ids）",
                     "provenance": {"dataset_id": self.dataset_id,
                                     "index_version": self.mapping_state["index_version"],
                                     "corpus_version": self.corpus["corpus_version"],
                                     "reranker": "not_configured_not_used",
                                     "filter_route": "route_A_document_ids"}}
        doc_ids = [self.mapping_state["mapping"][k]["doc_id"] for k in indexed]
        doc_set = set(doc_ids)
        cand_set = set(indexed)
        if self.rf is None:
            self.rf = _rf_client()
        t0 = time.monotonic()
        chunks = self.rf.retrieve(dataset_ids=[self.dataset_id], question=question,
                                   document_ids=doc_ids, top_k=int(top_k), page=1,
                                   page_size=int(top_k),
                                   similarity_threshold=float(similarity_threshold),
                                   vector_similarity_weight=float(vector_similarity_weight))
        latency_ms = int((time.monotonic() - t0) * 1000)
        evidence, violations = [], []
        for c in chunks:
            doc_id = getattr(c, "document_id", None)
            cid = getattr(c, "id", None)
            content = getattr(c, "content", "") or ""
            rk_doc = self.by_doc.get(doc_id)
            rk_chunk = self.by_chunk.get(cid)
            if rk_doc is None:
                violations.append({"kind": "unknown_document", "chunk_id": cid})
                continue
            if rk_chunk is None or rk_chunk != rk_doc:
                violations.append({"kind": "chunk_mapping_mismatch", "chunk_id": cid,
                                    "doc_id": doc_id})
                continue
            try:
                rk, oid, score, body = review_index.parse_chunk_content(content)
            except CorpusRefused:
                violations.append({"kind": "chunk_header_invalid", "chunk_id": cid})
                continue
            rec = self.corpus["records"].get(rk)
            body_sha = review_index.chunk_body_sha256(content)
            if rec is None or rk != rk_doc or oid != rec["order_id"] \
                    or body_sha != rec["sanitized_text_sha256"]:
                violations.append({"kind": "content_hash_or_key_mismatch", "chunk_id": cid,
                                    "review_key": rk})
                continue
            if rk not in cand_set:
                violations.append({"kind": "evidence_outside_candidates", "chunk_id": cid,
                                    "review_key": rk})
                continue
            evidence.append({
                "review_key": rk, "order_id": rec["order_id"],
                "raw_review_score": int(rec["review_score"]),
                "doc_id": doc_id, "chunk_id": cid,
                "content_sha256": body_sha,
                "similarity": getattr(c, "similarity", None),
                "vector_similarity": getattr(c, "vector_similarity", None),
                "term_similarity": getattr(c, "term_similarity", None),
            })
        if violations:
            raise CorpusRefused("RETRIEVAL_EVIDENCE_FAILCLOSED",
                                 f"{len(violations)} violations, first={violations[0]}")
        after = self._snapshot()
        self._assert_same(before, after)
        return {"ok": True, "request_sent": True, "chunks": evidence, "coverage": coverage,
                 "latency_ms": latency_ms, "question_chars": len(question),
                 "doc_filter_count": len(doc_set),
                 "provenance": {"dataset_id": self.dataset_id,
                                 "index_version": self.mapping_state["index_version"],
                                 "corpus_version": self.corpus["corpus_version"],
                                 "reranker": "not_configured_not_used",
                                 "filter_route": "route_A_document_ids",
                                 "snapshots_equal": True}}
