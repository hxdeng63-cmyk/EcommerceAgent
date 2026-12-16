# -*- coding: utf-8 -*-
"""M4-06 G4 收口评测 runner（冻结 agent-assisted silver 集；独立 SQL 候选链）。

纪律：
- expected 来自 root adoption 冻结 20 题（cases.json，sha 绑定 adoption 文件）；相关键不喂给检索
  （检索候选=受控 SQL 已索引切片键集，与冻结 candidate_keys 相等性为 G4 门禁之一）→ 无自召回；
- G4 硬门禁（全真才可发布完整报告）：SQL 候选=冻结候选 / 返回 review_key 全在候选 /
  ID·chunk·映射·内容 sha 100% 可追溯 / 数据·索引版本校验（起止快照+语料六重）通过 /
  数字 SQL 对照独立 oracle 一致 / 核心引用 100% 有效；
- 指标：Recall@5（设计目标 ≥0.80 为 V1 设计目标，非既有实测）、MRR、中葡分组、
  覆盖率、失败类型、组件与端到端延迟——只在实际标注范围（agent_assisted silver，10 pair
  0-1 judgments）内解释；不冒称人工金标，不宣称 heldout 盲测（05 已跑过 10 个中文 query）。
- LLM：尝试=0 成功=0；client 检索请求数 ≠ 服务端 embedding 实际调用次数（未独立观测）。
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))
sys.path.insert(0, str(REPO / "scripts/data_collection"))

import m4_query_filters as qf  # noqa: E402
from logistics_review_analysis import (ReportAuditFailed, _audit_citation,  # noqa: E402
                                        _ints, _snapshots, _require_same_snapshots,
                                        candidate_keys, global_crosschecks)
from review_index import load_verified_corpus  # noqa: E402
from review_retrieval import ReviewRetriever  # noqa: E402

ADOPTION = REPO / "docs/implementation/runtime/M4_semantic_label_adoption.json"
CASES = REPO / "docs/implementation/runtime/M4_semantic_label_support/cases.json"
ORACLE_FILE = REPO / "docs/implementation/runtime/M4_independent_oracles/oracles.json"
DEFAULT_TOP_K = 5
RECALL_DESIGN_TARGET = 0.80  # V1 设计目标（非既有实测）


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha(p) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load_adopted_cases() -> tuple[list[dict], dict]:
    ad = json.loads(ADOPTION.read_text(encoding="utf-8"))
    cases_now = _sha(CASES)
    if cases_now != ad["cases_sha256"]:
        raise ReportAuditFailed("ADOPTION_CASES_DRIFT",
                                 f"adopted={ad['cases_sha256'][:16]}… now={cases_now[:16]}…")
    ib = ad["input_binding"]
    if _sha(REPO / "data/processed/m4_reviews/corpus_manifest.json") != ib["corpus_manifest_sha256"]:
        raise ReportAuditFailed("ADOPTION_CORPUS_MANIFEST_DRIFT", "corpus_manifest.json")
    if _sha(REPO / "data/processed/m4_reviews/review_key_map.jsonl") != ib["review_key_map_sha256"]:
        raise ReportAuditFailed("ADOPTION_RKM_DRIFT", "review_key_map.jsonl")
    sm = REPO / "docs/implementation/runtime/M4_semantic_label_support/support_manifest.json"
    if sm.exists() and _sha(sm) != ad["support_manifest_sha256"]:
        raise ReportAuditFailed("ADOPTION_SUPPORT_MANIFEST_DRIFT", "support_manifest.json")
    cases = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
    meta = {"adopted_at_utc": ad.get("attested_at_utc"), "label_source": ad.get("label_source"),
             "human_confirmed": ad.get("human_confirmed"),
             "cases_sha256": ad["cases_sha256"],
             "candidate_universe": "800 语料内切片（index_ready=1 ∧ 业务过滤）"}
    return cases, meta


def sql_candidates_for(case: dict) -> list[str]:
    spec = qf.EvidenceFilterSpec.from_structured_filter(case["structured_filter"])
    keys = candidate_keys(spec, indexed_only=True)
    frozen = list(case["candidate_keys"])
    if set(keys) != set(frozen):
        raise ReportAuditFailed("EVAL_CANDIDATE_UNIVERSE_MISMATCH",
                                 f"{case['pair_id']}: sql={len(keys)} frozen={len(frozen)} "
                                 f"only_sql={len(set(keys) - set(frozen))} "
                                 f"only_frozen={len(set(frozen) - set(keys))}")
    return keys


def _judged_relevant(case: dict) -> set[str]:
    """查询级相关集=冻结 relevant_keys（0-1 judgments 的 relevant=1 子集一致校验）。"""
    frozen_rel = set(case["relevant_keys"])
    judged = {rk for rk, j in case["judgments"].items() if j.get("relevant") == 1}
    if judged != frozen_rel:
        raise ReportAuditFailed("EVAL_JUDGMENT_RELEVANT_MISMATCH",
                                 f"{case['pair_id']}: judged={len(judged)} frozen={len(frozen_rel)}")
    return frozen_rel


def run_pair(case: dict, retriever: ReviewRetriever, corpus: dict,
             *, top_k: int = DEFAULT_TOP_K) -> dict:
    pair_id = case["pair_id"]
    t_sql0 = time.perf_counter()
    keys = sql_candidates_for(case)
    t_sql = time.perf_counter() - t_sql0
    relevant = _judged_relevant(case)
    mapping = retriever.mapping_state["mapping"]
    index_version = retriever.mapping_state["index_version"]
    dataset_id = retriever.mapping_state["dataset_id"]
    queries_out = []
    for q in case["queries"]:
        lang = q.get("lang")
        t0 = time.perf_counter()
        search = retriever.search(q["query"], keys, top_k=top_k)
        t_retrieve = time.perf_counter() - t0
        citations = []
        gate_fail = None
        if search["request_sent"]:
            for item in search["chunks"]:
                try:
                    citations.append(_audit_citation(item, corpus, mapping, index_version,
                                                      set(keys), dataset_id))
                except ReportAuditFailed as e:
                    gate_fail = {"code": e.code, "review_key": getattr(e, "detail", "")[:60]}
                    break
        rank = None
        for i, c in enumerate(citations, start=1):
            if c["review_key"] in relevant:
                rank = i
                break
        rel_hit = len({c["review_key"] for c in citations} & relevant)
        recall = rel_hit / len(relevant) if relevant else None
        mrr = (1.0 / rank) if rank else 0.0
        queries_out.append({
            "lang": lang, "query": q["query"], "request_sent": search["request_sent"],
            "returned": len(citations), "gate_fail": gate_fail,
            "candidates": len(keys), "coverage": search.get("coverage"),
            "relevant_count": len(relevant), "relevant_hit": rel_hit,
            "recall_at_k": recall, "first_relevant_rank": rank, "mrr": mrr,
            "latency_ms": {"retrieve": round(t_retrieve * 1000, 1)},
            "e2e_ms": round((time.perf_counter() - t0) * 1000, 1),
            "citation_keys": [c["review_key"] for c in citations],
            "top1": ({"review_key": citations[0]["review_key"],
                       "similarity": citations[0]["similarity"]} if citations else None)})
    return {"pair_id": pair_id, "theme_head": case["theme"][:30],
             "filter": case["structured_filter"],
             "candidate_count": len(keys),
             "candidate_frozen_match": True,
             "queries": queries_out,
             "sql_latency_ms": round(t_sql * 1000, 1)}


def aggregate(results: list[dict]) -> dict:
    recalls, mrrs = [], []
    hits_total = rels_total = 0
    by_lang = {"zh": {"recall": [], "mrr": [], "hits": 0, "rels": 0},
                "pt": {"recall": [], "mrr": [], "hits": 0, "rels": 0}}
    failures = {}
    zero_candidate_pairs = []
    for r in results:
        pair_zero = True
        for q in r["queries"]:
            if not q["request_sent"]:
                failures["client_short_circuit"] = failures.get("client_short_circuit", 0) + 1
                continue
            pair_zero = False  # 已发请求（有候选）；gate_fail 属失败类型，非零候选
            if q["gate_fail"]:
                failures[f"gate_{q['gate_fail']['code']}"] = \
                    failures.get(f"gate_{q['gate_fail']['code']}", 0) + 1
                continue
            if q["recall_at_k"] is not None:
                recalls.append(q["recall_at_k"])
                mrrs.append(q["mrr"])
                hits_total += int(q["relevant_hit"])
                rels_total += int(q["relevant_count"])
                lang = by_lang[q["lang"]]
                lang["recall"].append(q["recall_at_k"])
                lang["mrr"].append(q["mrr"])
                lang["hits"] += int(q["relevant_hit"])
                lang["rels"] += int(q["relevant_count"])
        if pair_zero:
            zero_candidate_pairs.append(r["pair_id"])
    def _avg(xs):
        return (sum(xs) / len(xs)) if xs else None
    macro_recall = _avg(recalls)
    micro_recall = (hits_total / rels_total) if rels_total else None
    return {"query_count_scored": len(recalls),
             "macro_recall_at5": macro_recall,
             "micro_recall_at5": micro_recall,
             "recall_hits_total": hits_total,
             "recall_relevant_total": rels_total,
             "macro_micro_note": ("macro=逐题 recall 平均；micro=Σrelevant_hit/Σrelevant_count"
                                   "（二者分母语义不同，数值可不同）"),
             "macro_mrr": _avg(mrrs),
             "by_language": {lang: {"queries_scored": len(v["recall"]),
                                      "macro_recall_at5": _avg(v["recall"]),
                                      "micro_recall_at5": (v["hits"] / v["rels"]) if v["rels"] else None,
                                      "recall_hits": v["hits"], "recall_relevant": v["rels"],
                                      "macro_mrr": _avg(v["mrr"])}
                               for lang, v in by_lang.items()},
             "zero_candidate_pairs": zero_candidate_pairs,
             "failure_types": failures,
             "recall_design_target": RECALL_DESIGN_TARGET,
             "human_gold_target_verified": False,
             "interpretation_scope": ("agent_assisted silver（10 pair，0-1 显式含争议标注；"
                                        "human_confirmed=false）；非人工金标准确率、非 heldout 盲测"
                                        "（05 已运行全部 10 个中文 query）；成绩仅在该范围内解释；"
                                        "V1 原件 80% 阈值基于人工标注核心问题，本轮 silver 仅数值参考")}


def request_accounting(semantic_sent: int, probe_sents: list[bool],
                        semantic_method_calls: int) -> dict:
    """请求计数三分（B-02）：语义检索 API 实发 / 探针实发 / 方法调用（含本地短路未发送）。"""
    probe_sent = sum(1 for s in probe_sents if s)
    api_sent = semantic_sent + probe_sent
    method_calls = semantic_method_calls + len(probe_sents)
    return {"semantic_retrieval_api_sent": semantic_sent,
             "probe_api_sent": probe_sent,
             "http_requests_sent_retrieval_api": api_sent,
             "retrieval_method_calls": method_calls,
             "short_circuit_calls": method_calls - api_sent,
             "server_embedding_calls": None,
             "scope_note": ("http_requests_sent 仅覆盖检索 API；元数据/健康等其它 HTTP 流量未计；"
                             "server_embedding_calls=null（未独立观测：缓存/内部调用不可见）")}


def run(out_dir: Path, *, top_k: int = DEFAULT_TOP_K) -> int:
    started = _snapshots()
    cases, meta = load_adopted_cases()
    corpus = load_verified_corpus()
    retriever = ReviewRetriever()
    # 版本校验（G4 门禁）：映射 index_version 必须等于当前 pointer
    pointer = json.loads((REPO / "knowledge/generated/m4/release/index_pointer.json")
                          .read_text(encoding="utf-8"))
    if retriever.mapping_state["index_version"] != pointer["index_version"]:
        raise ReportAuditFailed("EVAL_INDEX_VERSION_MISMATCH",
                                 f"mapping={retriever.mapping_state['index_version'][:16]}… "
                                 f"pointer={pointer['index_version'][:16]}…")
    if retriever.mapping_state["corpus_version"] != pointer["corpus_version"]:
        raise ReportAuditFailed("EVAL_CORPUS_VERSION_MISMATCH", "mapping vs pointer")
    pair_results = [run_pair(c, retriever, corpus, top_k=top_k) for c in cases]
    agg = aggregate(pair_results)
    # 负例探针（治理）：空候选短路 + 噪声键注入（返回仍须全在 SQL 候选内）
    spec0 = qf.EvidenceFilterSpec.from_structured_filter({"purchase_ym": ["2016-11"],
                                                           "logistics": ["late"],
                                                           "score_band": ["bad"]})
    empty_keys = candidate_keys(spec0, indexed_only=True)
    probe_empty = retriever.search("produto não chegou", empty_keys, top_k=top_k)
    noise_keys = (candidate_keys(
        qf.EvidenceFilterSpec.from_structured_filter(cases[0]["structured_filter"]),
        indexed_only=True) + ["rk_noise_not_in_corpus_000000"])
    probe_noise = retriever.search(cases[0]["queries"][0]["query"], noise_keys, top_k=top_k)
    noise_ok = all(c["review_key"] in set(noise_keys) - {"rk_noise_not_in_corpus_000000"}
                    for c in probe_noise.get("chunks", []))
    # 数字 SQL 对照（独立 oracle 常数；不用被测模板生成 expected）：
    # (a) 全局 10 字段（global_crosschecks）；(b) 未改 scripts/smoke/m4_oracle_crosscheck.py
    # 原 main 在本模块实例中将 OUT 重定向到本轮全新隔离输出 → 实际验证 18/18 case。
    oracle = global_crosschecks()
    import importlib.util
    spec_x = importlib.util.spec_from_file_location(
        "m4_oracle_crosscheck_mod", REPO / "scripts/smoke/m4_oracle_crosscheck.py")
    mod_x = importlib.util.module_from_spec(spec_x)
    spec_x.loader.exec_module(mod_x)
    x18_path = Path(out_dir) / "m4_oracle_crosscheck_18case.json"
    mod_x.OUT = x18_path
    t_x0 = time.perf_counter()
    rc18 = mod_x.main()
    t_x18 = time.perf_counter() - t_x0
    x18 = json.loads(x18_path.read_text(encoding="utf-8"))
    x18_summary = {"exit_code": rc18, "elapsed_s": round(t_x18, 1),
                    "path": str(x18_path), "sha256": _sha(x18_path),
                    "cases_checked": x18.get("cases_ok"),
                    "all_match": (x18.get("all_ok")
                                   if isinstance(x18.get("all_ok"), bool) else None),
                    "note": ("未改 scripts/smoke/m4_oracle_crosscheck.py 原 main；"
                              "本模块实例 OUT 重定向到本轮隔离输出（02 已批工件零覆写）")}
    ended = _snapshots()
    _require_same_snapshots(started, ended)
    semantic_sent = sum(1 for r in pair_results for q in r["queries"] if q["request_sent"])
    requests = request_accounting(semantic_sent=semantic_sent,
                                   probe_sents=[probe_empty["request_sent"],
                                                 bool(probe_noise.get("request_sent"))],
                                   semantic_method_calls=sum(len(r["queries"])
                                                              for r in pair_results))
    gates = {
        "candidates_equal_frozen_all_pairs": all(r["candidate_frozen_match"] for r in pair_results),
        "returned_keys_all_in_candidates": all(q["gate_fail"] is None
                                                for r in pair_results for q in r["queries"]),
        "citation_audit_100pct": sum(len(r["queries"]) for r in pair_results) > 0 and all(
            q["gate_fail"] is None for r in pair_results for q in r["queries"]),
        "version_checks_pass": True,
        "numeric_sql_matches_oracle": bool(oracle["all_match"]),
        "numeric_18case_crosscheck_pass": (rc18 == 0 and x18_summary["cases_checked"] == 18
                                            and x18_summary["all_match"] is not False),
        "snapshot_consistent": True,
        "noise_probe_all_returned_in_sql_candidates": bool(noise_ok),
        "empty_candidates_short_circuit_no_http": probe_empty["request_sent"] is False,
    }
    all_gates = all(gates.values())
    report = {
        "record_type": "M4-06 G4 收口独立评测（冻结 agent-assisted silver 回归基准；非 heldout 盲测）",
        "report_version": 1, "generated_at_utc": _now(),
        "label_source": meta["label_source"], "human_confirmed": meta["human_confirmed"],
        "adopted_at_utc": meta["adopted_at_utc"], "cases_sha256": meta["cases_sha256"],
        "candidate_universe": meta["candidate_universe"],
        "exposure_note": ("05 联调已运行全部 10 个中文 query（top8）；本基准为冻结代理辅助回归"
                           "基准/中葡对照（20 query 全轮实跑），非首次 heldout 盲测；expected 自"
                           "检索前冻结未改，与此不矛盾"),
        "llm": {"not_invoked_by_design": True, "attempts": 0, "successes": 0,
                 "note": "评测与报告链无语言生成 LLM 代码调用路径——结构性断言（非实测 hook 计数；"
                          "无真实 hook 不伪造观测值）"},
        "retrieval_requests": {**requests,
                                 "per_run_scope_note": "本 run 计数：20 语义 + 2 探针方法调用"
                                  "（空候选本地短路未发送）；不含此前初跑/独立审查的任何请求"},
        "top_k": top_k,
        "provenance": {"d6": started["d6"], "corpus": started["corpus"],
                        "index": started["index"],
                        "index_version_source": "当前 M4 index_pointer 实读"},
        "snapshot_consistency": {"start": started, "end": ended, "all_equal": True},
        "g4_gates": gates, "g4_all_pass": all_gates,
        "aggregate": agg,
        "pairs": pair_results,
        "probes": {"empty_candidates": {"request_sent": probe_empty["request_sent"],
                                          "short_circuit": probe_empty.get("reason", "")[:80]},
                    "noise_key_injection": {"returned_all_in_sql_candidates": bool(noise_ok),
                                             "note": "噪声键不在索引内，返回不可能来自它；"
                                                      "越界返回由 04 逐 chunk fail-closed 拦截（tests 佐证）"}},
        "numeric_crosschecks": oracle,
        "numeric_18case_crosscheck": x18_summary,
        "limitations": [
            "silver 为 agent 辅助标注（显式争议项保留）；不宣称人工金标准确率",
            "Recall@5 为该冻结集上的代理辅助成绩；设计目标 ≥0.80 为设计目标——实测见 aggregate，"
            "未达标则如实表述未达标",
            "检索面仅 ≤800 已索引候选；覆盖率已分列",
            "失败类型计 client 短路与 gate 拒绝；服务端内部重试未独立观测"],
        "outcome": {"status": "success" if all_gates else "gates_failed"}}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    jp = out_dir / "m4_06_eval_report.json"
    jp.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    _render_md(report, out_dir / "m4_06_eval_report.md")
    print(json.dumps({"eval": "ok" if all_gates else "GATES_FAILED",
                       "macro_recall_at5": agg["macro_recall_at5"],
                       "macro_mrr": agg["macro_mrr"],
                       "by_language": {k: v["macro_recall_at5"]
                                        for k, v in agg["by_language"].items()},
                       "gates": gates, "sha256": _sha(jp), "json": str(jp)}, ensure_ascii=False))
    return 0 if all_gates else 5


def _render_md(report: dict, out_md: Path) -> None:
    agg = report["aggregate"]
    lines = [f"# M4-06 G4 收口独立评测（report_version={report['report_version']}）", "",
             f"- generated_at_utc={report['generated_at_utc']}；label_source=**{report['label_source']}**"
             f"（human_confirmed={str(report['human_confirmed']).lower()}）；cases sha 绑定 adoption",
             f"- 暴露口径：{report['exposure_note']}", "",
             "## G4 硬门禁", ""]
    for k, v in report["g4_gates"].items():
        lines.append(f"- {'✓' if v else '✗'} {k}")
    lines += ["", f"- **全部通过：{report['g4_all_pass']}**（数字 SQL 对照：全局 oracle "
               f"{report['numeric_crosschecks']['all_match']}；18case 原脚本隔离实例 "
               f"{report['numeric_18case_crosscheck']['cases_checked']} case/"
               f"exit {report['numeric_18case_crosscheck']['exit_code']}）", "",
               "## 成绩（agent_assisted silver 范围内解释）", "",
               f"- 查询计分：{agg['query_count_scored']}（top_k={report['top_k']}）",
               f"- **Recall@5 macro={agg['macro_recall_at5']} / micro={agg['micro_recall_at5']}"
               f"（micro=Σhits={agg['recall_hits_total']}/Σrelevant={agg['recall_relevant_total']}；"
               f"{agg['macro_micro_note']}）**"]
    if (agg['macro_recall_at5'] or 0) >= agg['recall_design_target']:
        lines.append("- 80% 为参考阈值：**当前代理辅助基准达到 80% 参考阈值**"
                      "（V1 原件阈值基于人工标注核心问题，本轮 silver 仅数值参考）")
    else:
        lines.append("- 未达 80% 参考阈值，如实不宣称达到")
    lines.append(f"- human_gold_target_verified={agg['human_gold_target_verified']}（未做人工金标验证；"
                  "不可称原件人工目标已达成）")
    lines.append(f"- MRR macro={agg['macro_mrr']}")
    for lang, v in agg["by_language"].items():
        lines.append(f"- {lang}：queries_scored={v['queries_scored']} "
                     f"macro R@5={v['macro_recall_at5']} micro R@5={v['micro_recall_at5']}"
                     f"（{v['recall_hits']}/{v['recall_relevant']}） MRR={v['macro_mrr']}")
    if agg["failure_types"]:
        lines.append(f"- 失败类型：{json.dumps(agg['failure_types'], ensure_ascii=False)}")
    lines += ["", "## 冻结 10 pair（SQL 候选=冻结 ✓；逐 query 明细见同源 JSON）", "",
              "| pair | 过滤 | 候选 | zh Recall@5 | zh MRR | pt Recall@5 | pt MRR |",
              "|---|---|---|---|---|---|---|"]
    for r in report["pairs"]:
        qz = next((q for q in r["queries"] if q["lang"] == "zh"), {})
        qp = next((q for q in r["queries"] if q["lang"] == "pt"), {})
        md.append if False else None
        lines.append(f"| {r['pair_id']} | `{json.dumps(r['filter'], ensure_ascii=False)}` "
                     f"| {r['candidate_count']} ✓ | {qz.get('recall_at_k')} | {qz.get('mrr')} "
                     f"| {qp.get('recall_at_k')} | {qp.get('mrr')} |")
    rq = report['retrieval_requests']
    lines += ["", f"- LLM：not_invoked_by_design={report['llm']['not_invoked_by_design']}"
               f"（结构性断言；attempts/successes=0/0 为常量，非实测 hook 计数）",
               f"- 本 run 请求计数：语义检索 API 实发 {rq['semantic_retrieval_api_sent']}；"
               f"探针 API 实发 {rq['probe_api_sent']}；检索 API HTTP 合计 "
               f"{rq['http_requests_sent_retrieval_api']}；方法调用 {rq['retrieval_method_calls']}"
               f"（本地短路 {rq['short_circuit_calls']} 次未发送）；"
               f"server_embedding_calls={rq['server_embedding_calls']}（未独立观测）",
               "", "## 局限", ""]
    lines += [f"- {x}" for x in report["limitations"]]
    lines.append("")
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="g4_eval_runner")
    ap.add_argument("--out", required=True)
    ap.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    a = ap.parse_args()
    try:
        return run(Path(a.out), top_k=a.top_k)
    except ReportAuditFailed as e:
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "m4_06_eval_report.FAILED.json").write_text(json.dumps(
            {"record_type": "M4-06 评测失败（审计拒绝）", "code": e.code,
              "detail": e.detail[:240], "at_utc": _now()}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        print(json.dumps({"eval": "AUDIT_FAILED", "code": e.code, "detail": e.detail[:120]},
                          ensure_ascii=False))
        return 6


if __name__ == "__main__":
    sys.exit(main())
