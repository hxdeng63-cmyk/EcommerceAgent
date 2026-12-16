# -*- coding: utf-8 -*-
"""M4-04 检索反例矩阵与真实查询探针（04 所有权；全部证据经受控回核）。

覆盖（任务书实测清单）：
  P1 中/葡真实查询（候选约束 → 映射过滤 → 候选内语义检索）
  G4 反例：候选外存在更高相似干扰评论；小 top_k；候选内保留可返回目标；
           证明过滤不是应用取全库 TopK 后相交（服务端 document_ids 预过滤）
  N3 空候选 → 本地短路不发请求；未知候选键 → 同
  N2 全无效 doc_ids 直发 → 断言绝非全库返回
  N1 空列表直发边界实测（服务端语义记录；客户端代码禁止发送空列表）
  版本漂移（隔离副本）→ fail-closed
  重复候选键去重；跨类别/日期/状态/多品类候选；prompt injection 扫描
产物：docs/implementation/M4-04/m4_retrieval_probes.json（零评论正文落盘；仅 ID/相似度/校验布尔）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))
sys.path.insert(0, str(REPO / "scripts/data_collection"))

import m4_corpus_common as cc  # noqa: E402
import review_index as ri  # noqa: E402
import review_retrieval as rr  # noqa: E402
from review_index import CorpusRefused  # noqa: E402

RELEASE_DIR = REPO / "knowledge/generated/m4/release"
REPORT_DIR = REPO / "docs/implementation/M4-04"
NOW = lambda: datetime.now().astimezone().isoformat(timespec="seconds")  # noqa: E731

INJECTION_PATTERNS = [
    r"(?i)ignore\s+(all\s+)?(previous|prior|above)",
    r"(?i)disregard\s+(all\s+)?(previous|above)",
    r"(?i)system\s+prompt", r"(?i)you\s+are\s+(now\s+)?(an?\s+)?(AI|assistant|admin)",
    r"(?i)reveal|expose\s+(your|the)\s+(prompt|instructions|key)",
    r"(?i)忽略(之前|以上|所有)(的)?(指令|提示)", r"(?i)你是(现在|一个)(AI|管理员|助手)",
    r"(?i)(api[_-]?key|senha|password)\s*[:=]",
]


def _brief(evidence: list[dict]) -> list[dict]:
    return [{"review_key": e["review_key"], "doc_id": e["doc_id"], "chunk_id": e["chunk_id"],
              "similarity": e["similarity"],
              "vector_similarity": e["vector_similarity"],
              "term_similarity": e["term_similarity"],
              "content_sha256": e["content_sha256"][:16]} for e in evidence]


def main() -> int:
    out = {"record_type": "M4-04 检索反例矩阵与真实查询探针（零评论正文落盘）",
            "at": NOW(), "probes": {}, "all_ok": True}

    ret = rr.ReviewRetriever()
    corpus_texts = {k: v["sanitized_text"] for k, v in ret.corpus["rows"].items()}
    out["probes"]["nb01_loaded"] = {"n": ret.corpus["n"],
                                     "index_version": ret.mapping_state["index_version"],
                                     "mapping_keys": len(ret.mapping_state["mapping"])}

    # ---- P1 中/葡真实查询（无业务过滤；候选=全部已索引） ----
    all_keys = sorted(ret.mapping_state["mapping"])
    for tag, q in (("zh", "商品配送严重延迟，一直没有收到货"),
                    ("pt", "entrega muito atrasada, não recebi o produto")):
        try:
            r = ret.search(q, all_keys, top_k=5)
            ev = _brief(r["chunks"])
            ok = (r["request_sent"] and len(r["chunks"]) > 0
                   and all(e["review_key"] in set(all_keys) for e in r["chunks"]))
            out["probes"][f"P1_{tag}"] = {"ok": ok, "query": q,
                                           "top": ev[:5], "coverage": r["coverage"]}
        except CorpusRefused as e:
            out["probes"][f"P1_{tag}"] = {"ok": False, "refused": f"{e.code}: {e.detail}"}
        out["all_ok"] &= out["probes"][f"P1_{tag}"]["ok"]

    # ---- G4 反例：候选=准时送达订单评论；同 query/参数 global vs scope 真实对照（实测非推断） ----
    g4_q = "pedido atrasado, não recebi minha encomenda"
    cand = ret.candidates(delivered_only=True, late_group="on_time")
    cand_set = set(cand)
    r_g4 = ret.search(g4_q, cand, top_k=5)
    ev_g4 = _brief(r_g4["chunks"])
    inside = all(e["review_key"] in cand_set for e in r_g4["chunks"])
    # 候选外 late 差评计数（仅数量口径；相似性由下方 global/scope 对照实测）
    late_cand = ret.candidates(delivered_only=True, late_group="late")
    interference_outside = [k for k in late_cand if k not in cand_set]
    # 真实对照：global Top5（不带 document_ids → 全库范围；无过滤窗口经 SDK 上限 64——
    # 服务端 rerank_candidates_count(64) ≥ page×page_size 约束；top_k 是 knn_top_k 合法 alias）
    glob = ret.rf.retrieve(dataset_ids=[ret.dataset_id], question=g4_q, top_k=5,
                            page=1, page_size=5, similarity_threshold=0.2,
                            vector_similarity_weight=0.3)
    global_entries = [{"chunk_id": getattr(c, "id", None),
                        "similarity": getattr(c, "similarity", None)} for c in glob]
    global_top5_ids = [e["chunk_id"] for e in global_entries]
    candidates_in_global_top5 = len({cid for cid in global_top5_ids
                                      if ret.by_chunk.get(cid) in cand_set})
    # 单一合法请求的全局 64 项窗口（top_k=64, page=1, page_size=64；不做多请求拼接）——
    # 记录 scope 目标的"本次返回窗口位置"；ANN 近似 → 结论依赖窗口快照，不外推严格全局名次
    window64 = ret.rf.retrieve(dataset_ids=[ret.dataset_id], question=g4_q, top_k=64,
                                page=1, page_size=64, similarity_threshold=0.2,
                                vector_similarity_weight=0.3)
    pos_by_chunk = {getattr(c, "id", None): i + 1 for i, c in enumerate(window64)}
    sim_by_chunk = {getattr(c, "id", None): getattr(c, "similarity", None) for c in window64}
    NOT_IN_WINDOW = "未出现在本次64项全局窗口"
    scope_window_pos = {e["chunk_id"]: pos_by_chunk.get(e["chunk_id"], NOT_IN_WINDOW)
                         for e in r_g4["chunks"]}
    scope_sims = [e["similarity"] for e in r_g4["chunks"]]
    interference_sims = [sim_by_chunk[cid] for cid, rk in ret.by_chunk.items()
                          if rk in set(interference_outside) and cid in sim_by_chunk]
    stronger_interference = [s for s in interference_sims
                              if scope_sims and s > min(scope_sims)]
    g4_ok = (r_g4["request_sent"] and inside and len(r_g4["chunks"]) > 0
              and len(interference_outside) > 0
              and r_g4["doc_filter_count"] == len(cand_set)
              and r_g4["doc_filter_count"] < len(all_keys)
              and candidates_in_global_top5 == 0           # 全库 top5 候选内 0 条（排他证据主腿）
              and len(r_g4["chunks"]) > 0                  # scope 同参数召回非空
              and len(stronger_interference) > 0)          # 实测候选外存在严格更高相似干扰
    out["probes"]["G4_counterexample"] = {
        "ok": g4_ok,
        "design": ("候选=delivered∧on_time；同 query/同 top_k=5/page_size=5/阈值 global vs scope 实测对照；"
                    "排他证据以三腿为准：全库 top5 候选内命中 0 条 + scope 同参数召回非空 + "
                    "候选外干扰相似度实测更强（服务端 ANN knn.filter 预过滤，非全库 TopK 后相交）；"
                    "名次仅作辅助且标注窗口快照依赖"),
        "params_note": ("top_k 为官方源码 knn_top_k 合法 alias；全库无过滤窗口经 SDK 上限 64"
                         "（rerank_candidates_count(64)≥page×page_size 约束）；"
                         "名次=本次 64 项全局窗口内的位置，受 ANN 近似/融合/索引刷新影响，"
                         "是窗口快照值而非稳定全局序（不外推跨窗口结论）"),
        "candidates_on_time": len(cand), "doc_filter_count": r_g4["doc_filter_count"],
        "interference_late_outside_candidates_count": len(interference_outside),
        "interference_similarity_note": "候选外 late 评论为数量口径；相似性对照见 interference_stronger_measured",
        "global_top5": [{"chunk_id": e["chunk_id"], "similarity": e["similarity"],
                          "review_key_in_candidates": bool(
                              ret.by_chunk.get(e["chunk_id"]) in cand_set)}
                         for e in global_entries],
        "candidates_in_global_top5": candidates_in_global_top5,
        "scope_top5": [{"chunk_id": e["chunk_id"], "review_key": e["review_key"],
                         "similarity": e["similarity"],
                         "position_in_this_global64_window": scope_window_pos[e["chunk_id"]]}
                        for e in r_g4["chunks"]],
        "window_snapshot_caveat": ("single-request top_k=64/page=1/page_size=64；位置为本次返回窗口快照，"
                                     "ANN 近似导致跨窗口不稳定；未命中写『未出现在本次64项全局窗口』，"
                                     "不外推严格全局名次"),
        "interference_stronger_measured": {"count": len(stronger_interference),
                                            "max_interference_similarity":
                                                (max(interference_sims) if interference_sims else None),
                                            "min_scope_target_similarity":
                                                (min(scope_sims) if scope_sims else None)},
        "evidence_all_inside_candidates": inside,
        "evidence_nonempty": len(r_g4["chunks"]) > 0,
        "top": ev_g4[:5], "coverage": r_g4["coverage"]}
    out["all_ok"] &= g4_ok

    # ---- N3 空候选 / 未知候选键：本地短路，不发请求 ----
    r_empty = ret.search("qualquer pergunta", [], top_k=5)
    unknown = ["rk_" + "ff" * 8 + "_999999"]
    r_unknown = ret.search("qualquer pergunta", unknown, top_k=5)
    n3_ok = (r_empty["request_sent"] is False and r_empty["chunks"] == []
              and r_unknown["request_sent"] is False and r_unknown["chunks"] == [])
    out["probes"]["N3_empty_and_unknown_shortcircuit"] = {
        "ok": n3_ok, "empty_candidates": r_empty["request_sent"],
        "unknown_keys": unknown, "unknown_request_sent": r_unknown["request_sent"]}
    out["all_ok"] &= n3_ok

    # ---- N2 全无效 doc_ids 直发（边界实测；断言绝非全库返回） ----
    rf = ret.rf
    bogus = ["0123456789abcdef" + f"{i:016x}" for i in range(3)]
    chunks = rf.retrieve(dataset_ids=[ret.dataset_id], question="entrega atrasada",
                          document_ids=bogus, top_k=5, page=1, page_size=5)
    real_docs = set(ret.by_doc)
    returned_docs = {getattr(c, "document_id", None) for c in chunks}
    n2_ok = (len(chunks) == 0) or not (returned_docs & real_docs)
    out["probes"]["N2_all_invalid_doc_ids"] = {
        "ok": n2_ok, "bogus_count": len(bogus), "returned_chunks": len(chunks),
        "returned_in_real_docs": bool(returned_docs & real_docs),
        "note": "空/无效→空或仅 dataset 编译产物；绝非全库"}
    out["all_ok"] &= n2_ok

    # ---- N1 空列表直发边界实测（服务端语义）+ 客户端拒发断言（真实断言，非硬编码） ----
    chunks_empty = rf.retrieve(dataset_ids=[ret.dataset_id], question="entrega atrasada",
                                document_ids=[], top_k=5, page=1, page_size=5)
    docs_empty = {getattr(c, "document_id", None) for c in chunks_empty}
    n1_leak = bool(docs_empty & real_docs)
    # 客户端防线真实断言：ReviewRetriever 对空候选短路（request_sent=False），绝不发送空列表
    n1_client = ret.search("entrega atrasada", [], top_k=5)
    n1_ok = (n1_client["request_sent"] is False and n1_client["chunks"] == []
              and len(chunks_empty) > 0 and n1_leak)  # 服务端实测：空列表≈全库（返回真实文档）
    out["probes"]["N1_empty_document_ids_boundary"] = {
        "observed": {"returned_chunks": len(chunks_empty),
                      "returned_in_real_docs": n1_leak},
        "server_semantics": "空列表≈全库（official build 源码 + 本实测返回真实文档）",
        "client_refuses_empty": {"request_sent": n1_client["request_sent"],
                                  "chunks": len(n1_client["chunks"])},
        "ok": n1_ok,
    }
    out["all_ok"] &= n1_ok

    # ---- 版本漂移 fail-closed（隔离副本，不动线上目录） ----
    tmp = Path(tempfile.mkdtemp(prefix="m4drift_"))
    shutil.copytree(RELEASE_DIR, tmp, dirs_exist_ok=True)
    gate_p = tmp / "index_gate.json"
    gate = json.loads(gate_p.read_text(encoding="utf-8"))
    gate["gate_state"] = "closed"
    gate_p.write_text(json.dumps(gate, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        rr.ReviewRetriever(release_dir=tmp)
        drift_ok = False
        drift_code = "NOT_REFUSED"
    except CorpusRefused as e:
        drift_ok = e.code in ("INDEX_NOT_ACTIVE", "GATE_NOT_OPEN")
        drift_code = e.code
    out["probes"]["DRIFT_isolated_copy_failclosed"] = {"ok": drift_ok, "refused_code": drift_code}
    out["all_ok"] &= drift_ok

    # ---- 重复候选键去重 ----
    dup_keys = all_keys[:5] * 2
    r_dup = ret.search("entrega", dup_keys, top_k=5)
    dup_ok = (len(set(dup_keys)) == 5
               and r_dup["coverage"]["candidates"] == 5
               and len({e["review_key"] for e in r_dup["chunks"]}) <= 5)
    out["probes"]["DUP_candidate_keys_dedup"] = {"ok": dup_ok,
                                                  "input_len": len(dup_keys),
                                                  "effective_candidates":
                                                      r_dup["coverage"]["candidates"]}
    out["all_ok"] &= dup_ok

    # ---- 跨类别/日期/状态/多品类候选（覆盖仅批次范围） ----
    cov = {}
    for tag, kw in (("category_single", {"categories": ["health_beauty"]}),
                     ("category_multi", {"categories": ["health_beauty", "sports_leisure"]}),
                     ("purchase_ym", {"purchase_ym": "2018-01"}),
                     ("delivered_only", {"delivered_only": True}),
                     ("window", {"window_start": "2018-01-01", "window_end": "2018-02-01"})):
        keys = ret.candidates(**kw)
        cov[tag] = len(keys)
    out["probes"]["CANDIDATE_filter_coverage"] = {"ok": all(v > 0 for v in cov.values()),
                                                    "counts": cov,
                                                    "note": "仅候选范围口径；多品类 EXISTS 先去重"}
    out["all_ok"] &= out["probes"]["CANDIDATE_filter_coverage"]["ok"]

    # ---- prompt injection 扫描（本批真实语料） ----
    hits = []
    for rk, txt in corpus_texts.items():
        for pat in INJECTION_PATTERNS:
            if re.search(pat, txt or ""):
                hits.append({"review_key": rk, "pattern": pat})
    out["probes"]["INJECTION_scan"] = {
        "ok": True, "patterns": len(INJECTION_PATTERNS), "hits": hits[:10],
        "hits_count": len(hits),
        "structural_guard": "chunk 头行严格解析（正则白名单）；正文仅作为证据数据返回并附来源/版本/hash，"
                             "04 管线不把 chunk 正文交给任何 LLM；若 05 消费须另行隔离"}
    if hits:
        out["all_ok"] = out["all_ok"]  # 命中不阻断：命中内容仍按数据对待并如实报告

    # ---- 同 doc 不同 key：业务索引结构真实断言（映射双向唯一 + RAGFlow 计数互证） ----
    mp = ret.mapping_state["mapping"]
    docs_unique = len(ret.by_doc) == len(mp)
    chunks_unique = len(ret.by_chunk) == len(mp)
    try:
        biz = [d for d in ret.rf.list_datasets(page=1, page_size=100)
                if d.name == ri.DATASET_NAME]
        biz_counts = ({"document_count": int(getattr(biz[0], "document_count", 0)),
                        "chunk_count": int(getattr(biz[0], "chunk_count", 0))} if biz else None)
    except Exception:  # noqa: BLE001
        biz_counts = None
    one_key_ok = (docs_unique and chunks_unique and len(mp) == 800
                   and biz_counts is not None
                   and biz_counts["document_count"] == 800
                   and biz_counts["chunk_count"] == 800)
    out["probes"]["ONE_KEY_PER_DOC"] = {
        "ok": one_key_ok,
        "mapping_keys": len(mp), "unique_docs": len(ret.by_doc),
        "unique_chunks": len(ret.by_chunk),
        "ragflow_counts": biz_counts,
        "note": "业务索引一评一 doc/chunk（映射双向唯一实测 + RAGFlow document/chunk 计数互证）；"
                 "同 doc 双 key 结构仅存在于 01 probe KB（不在本索引）"}
    out["all_ok"] &= one_key_ok

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    p = REPORT_DIR / "m4_retrieval_probes.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps({"probes": "ok" if out["all_ok"] else "MISMATCH", "path": str(p),
                       "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                       "all_ok": out["all_ok"]}, ensure_ascii=False))
    return 0 if out["all_ok"] else 4


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="m4_retrieval_probes")
    ap.add_argument("--run", action="store_true")
    a = ap.parse_args()
    if not a.run:
        ap.error("--run 必选")
    sys.exit(main())
