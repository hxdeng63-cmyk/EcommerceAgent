"""M4-05 物流差评联合分析（薄服务；05 所有权）。

分层纪律（防分母污染）：
- 订单级统计（M16 差评率）：全量当前 Doris 合格订单群，经 02 已批模板 m4_stats_cohort /
  m4_stats_global_all / m4_m13_global / m4_m15_global（rep_review_score_d04 口径；不改模板）；
- 全量候选评论计数：同业务过滤在 m4_v_review_evidence_v2 的 COUNT（含空正文明确分列）；
- 已索引候选（≤800 当前激活索引映射）：index_ready=1 子集 + 覆盖率；
- 文本证据：仅来自 load_verified_corpus()（NB01 六重校验）的 800 语料原文（PT），带
  review_key/order_id/doc/chunk/index_version/content sha 引用链；逐条审计失败 → 整报告拒绝。

版本一致性：报告开始/结束各取一次 D6 + M4 corpus + M4 index 快照（三方全等才提交；
m4_release.before_after_drift）。LLM 不使用（not_used 如实分列；文本仅作典型证据数据）。
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "services"))
sys.path.insert(0, str(REPO / "scripts/data_collection"))

import m4_query_filters as qf  # noqa: E402
import m4_release  # noqa: E402
from m4_doris_client import execute_m4, high_precision_rate, render_template  # noqa: E402
from review_index import load_verified_corpus  # noqa: E402
from review_retrieval import ReviewRetriever  # noqa: E402

RELEASE_DIR = REPO / "knowledge/generated/m4/release"
FROZEN_CASES = REPO / "docs/implementation/runtime/M4_semantic_label_support/cases.json"
D6_DIR = REPO / "docs/implementation/D06"
OUT_DIR = REPO / "docs/implementation/M4-05"
ORACLE_DIR = REPO / "docs/implementation/runtime/M4_independent_oracles"

ORACLE_CROSSCHECK = {  # 02 已发布 oracle 数值（m4_oracle_crosscheck 18/18 对齐；交叉核对用）
    "m13_delivered_total": 96478,
    "m13_base": 96470,
    "m13_late": 6534,
    "m13_missing_estimated": 0,
    "m13_missing_delivered": 8,
    "m13_time_anomaly": 0,
    "m15_orders_with_representative": 98673,
    "m15_avg_4dp": "4.0864",
    "m16_global_bad": 14494,
    "m16_global_rated": 98673,
}


class ReportAuditFailed(Exception):
    """事实/引用审计失败（整报告拒绝输出成功态）。"""

    def __init__(self, code: str, detail: str = ""):
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}")


def _now_utc() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def load_frozen_cases() -> tuple[list[dict], dict]:
    if not FROZEN_CASES.exists():
        raise ReportAuditFailed("FROZEN_CASES_MISSING", str(FROZEN_CASES))
    cases = json.loads(FROZEN_CASES.read_text(encoding="utf-8"))
    meta = {
        k: cases.get(k)
        for k in ("policy_version", "freeze_note", "candidate_universe_note", "human_confirmed", "input_binding")
    }
    return cases["cases"], meta


def _snapshots() -> dict:
    from doris_client import assert_queryable

    snap = assert_queryable()
    d6 = {
        "active_data_version": snap.active_data_version,
        "physical_db": snap.physical_db,
        "gate_state": snap.gate_state,
        "journal_state": snap.journal_state,
        "pointer_sha256": snap.pointer_sha256,
        "gate_sha256": snap.gate_sha256,
    }
    corpus = m4_release.assert_corpus_readable()
    index = m4_release.assert_index_readable()
    return {
        "d6": d6,
        "corpus": {
            "release_seq": corpus["release_seq"],
            "corpus_version": corpus["corpus_version"],
            "manifest_sha256": corpus["manifest_sha256"],
        },
        "index": {
            "release_seq": index["release_seq"],
            "index_version": index["index_version"],
            "corpus_version": index["corpus_version"],
            "binding_sha256": index.get("binding_sha256"),
            "manifest_sha256": index["manifest_sha256"],
        },
    }


def _require_same_snapshots(start: dict, end: dict) -> None:
    for face in ("d6", "corpus", "index"):
        for k, v in start[face].items():
            if end[face].get(k) != v:
                raise ReportAuditFailed("REPORT_SNAPSHOT_DRIFT", f"{face}.{k}: {v} -> {end[face].get(k)}")


def _rows(res) -> list[dict]:
    return [dict(zip(res["columns"], row, strict=False)) for row in res["rows"]]


def _ints(d: dict, keys) -> dict:
    """聚合计数列：空集 SUM 返回 NULL → 正确计数语义为 0（率仍 NULL，不补 0 伪造）。"""
    return {k: (int(d[k]) if d[k] is not None else 0) for k in keys}


def _rate_block(rated: int, bad: int, unrated=None) -> dict:
    rate = high_precision_rate(bad, rated)
    from decimal import ROUND_HALF_UP, Decimal

    rate_4dp = str(Decimal(rate).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)) if rate is not None else None
    return {
        "rated": rated,
        "bad": bad,
        "unrated": unrated,
        "rate_raw": rate,
        "rate_4dp": rate_4dp,
        "exploratory_low_n": rated < 30,
    }


def cohort_stats(spec: qf.EvidenceFilterSpec) -> dict:
    """订单级 cohort 统计（delivered_valid 群 + 业务过滤；D04 代表评分口径；
    score_band/other 不进入订单统计——口径分离显式记录）。

    口径说明：模板 WHERE o.is_delivered=1 → delivered_valid_orders（含 M13 日期排除单，
    排除数=delivered_valid−m13_eligible 分列；late/on_time 仅在 m13_eligible=1 内定义）。"""
    params = spec.order_business_params()
    sql = render_template("m4_stats_cohort.sql", params)
    res = execute_m4(sql, row_cap=10, timeout_s=120)
    row = _rows(res)[0]
    ints = _ints(
        row,
        (
            "eligible_orders",
            "rated_orders",
            "unrated_orders",
            "bad_1_2_orders",
            "m13_eligible_orders",
            "late_orders_full",
            "on_time_orders_full",
            "late_unrated",
            "on_time_unrated",
            "late_rated",
            "on_time_rated",
            "late_bad",
            "on_time_bad",
        ),
    )
    dv = ints["eligible_orders"]  # 模板列名 eligible_orders 实际=delivered_valid（is_delivered=1）
    out = {
        "sql": sql,
        "params": params,
        "cohort_scope": (
            "delivered_valid：WHERE is_delivered=1（含 M13 日期排除单；排除数分列）；late/on_time ∈ m13_eligible=1"
        ),
        "delivered_valid_orders": dv,
        "m13_eligible_orders": ints["m13_eligible_orders"],
        "m13_excluded_in_delivered": dv - ints["m13_eligible_orders"],
        "columns_source": "commerce_dw.m4_v_order_scope"
        "（rep_review_score_d04=D04 代表评分；score_band/other 不参与订单口径）",
        "rated_orders": ints["rated_orders"],
        "unrated_orders": ints["unrated_orders"],
        "bad_1_2_orders": ints["bad_1_2_orders"],
        "avg_rep_score_raw": (str(row["avg_rep_score_raw"]) if row["avg_rep_score_raw"] is not None else None),
        "late_orders_full": ints["late_orders_full"],
        "on_time_orders_full": ints["on_time_orders_full"],
        "late_unrated": ints["late_unrated"],
        "on_time_unrated": ints["on_time_unrated"],
        "late_rated": ints["late_rated"],
        "on_time_rated": ints["on_time_rated"],
        "late_bad": ints["late_bad"],
        "on_time_bad": ints["on_time_bad"],
    }
    out["m16_overall"] = _rate_block(ints["rated_orders"], ints["bad_1_2_orders"], ints["unrated_orders"])
    out["m16_late"] = _rate_block(ints["late_rated"], ints["late_bad"], ints["late_unrated"])
    out["m16_on_time"] = _rate_block(ints["on_time_rated"], ints["on_time_bad"], ints["on_time_unrated"])
    pp = None
    if out["m16_late"]["rate_raw"] is not None and out["m16_on_time"]["rate_raw"] is not None:
        from decimal import ROUND_HALF_UP, Decimal

        diff = (Decimal(out["m16_late"]["rate_raw"]) - Decimal(out["m16_on_time"]["rate_raw"])) * 100
        pp = str(diff.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))
    out["late_minus_on_time_percentage_points"] = pp
    exploratory = sorted({g for g in ("m16_overall", "m16_late", "m16_on_time") if out[g]["exploratory_low_n"]})
    out["exploratory_groups"] = exploratory
    out["empty_cohort"] = dv == 0
    return out


def evidence_counts(spec: qf.EvidenceFilterSpec) -> dict:
    """全量候选评论三路计数（同业务过滤；total 明确包含空正文）。"""
    sql = qf.candidate_counts_sql(spec)
    row = _rows(execute_m4(sql, row_cap=5, timeout_s=120))[0]
    counts = _ints(row, ("candidate_reviews_total", "loaded_sanitized_nonempty", "candidate_reviews_indexed"))
    total, nonempty, indexed = (
        counts["candidate_reviews_total"],
        counts["loaded_sanitized_nonempty"],
        counts["candidate_reviews_indexed"],
    )
    if indexed > total or nonempty > total:
        raise ReportAuditFailed("COUNT_INCONSISTENT", json.dumps(counts))
    coverage = str(Decimal(indexed) / Decimal(total)) if total else None
    return {
        "sql": sql,
        "counts": counts,
        "counting_note": (
            "candidate_reviews_total=全量候选（明确包含空正文评论，覆盖率分母用此值）；"
            "loaded_sanitized_nonempty=已加载800语料内 sanitized_text 非空"
            "（≠全量原文非空数）；full_source_nonempty_count=null"
            "（当前视图未投影全量原文非空 flag，不新增仓字段/不改已批视图）；"
            "indexed=当前激活索引映射内（index_ready=1，≤800）；全量候选 ⊇ 已索引候选"
        ),
        "full_source_nonempty_count": None,
        "coverage_indexed_over_total_raw": coverage,
    }


def candidate_keys(spec: qf.EvidenceFilterSpec, *, indexed_only: bool = False) -> list[str]:
    sql = qf.indexed_keys_sql(spec) if indexed_only else qf.candidate_keys_sql(spec)
    keys = [r["review_key"] for r in _rows(execute_m4(sql, row_cap=1500, timeout_s=120))]
    seen, out = set(), []
    for k in keys:
        if k not in seen:
            seen.add(k)
            out.append(k)
    return out


def _audit_citation(
    item: dict, corpus: dict, mapping: dict, index_version: str, candidate_keys: set, dataset_id: str
) -> dict:
    rk = item["review_key"]
    rec = corpus["records"].get(rk)
    if rec is None:
        raise ReportAuditFailed("CITATION_KEY_NOT_IN_CORPUS", rk)
    mp = mapping.get(rk)
    if mp is None:
        raise ReportAuditFailed("CITATION_KEY_NOT_IN_MAPPING", rk)
    if item["order_id"] != rec["order_id"] or int(item["raw_review_score"]) != int(rec["review_score"]):
        raise ReportAuditFailed("CITATION_FIELD_MISMATCH", rk)
    if item["doc_id"] != mp["doc_id"] or item["chunk_id"] != mp["chunk_id"]:
        raise ReportAuditFailed("CITATION_MAPPING_MISMATCH", rk)
    if mp["dataset_id"] != dataset_id:
        raise ReportAuditFailed("CITATION_DATASET_MISMATCH", rk)
    if rk not in candidate_keys:
        raise ReportAuditFailed("CITATION_OUTSIDE_CANDIDATES", rk)
    text = corpus["rows"][rk]["sanitized_text"]
    body_sha = rec["sanitized_text_sha256"]
    if hashlib.sha256(text.encode("utf-8")).hexdigest() != body_sha:
        raise ReportAuditFailed("CITATION_TEXT_SHA_MISMATCH", rk)
    return {
        "review_key": rk,
        "order_id": rec["order_id"],
        "raw_review_score": int(rec["review_score"]),
        "doc_id": mp["doc_id"],
        "chunk_id": mp["chunk_id"],
        "dataset_id": mp["dataset_id"],
        "index_version": index_version,
        "source_data_version": corpus["source_data_version"],
        "sanitized_version": corpus["sanitized_version"],
        "content_sha256": body_sha,
        "text_pt": text,  # PT 原文（已批脱敏语料；仅作证据数据）
        "similarity": item.get("similarity"),
        "vector_similarity": item.get("vector_similarity"),
        "term_similarity": item.get("term_similarity"),
    }


def run_case(case: dict, retriever: ReviewRetriever, corpus: dict) -> dict:
    pair_id = case["pair_id"]
    spec = qf.EvidenceFilterSpec.from_structured_filter(case["structured_filter"])
    # 冻结候选一致性：冻结宇宙 = 800 语料内切片（cases.json candidate_universe_note），
    # 故对比 index_ready=1 的语料切片键集；不一致 fail-closed
    keys_corpus = candidate_keys(spec, indexed_only=True)
    frozen = list(case["candidate_keys"])
    if set(keys_corpus) != set(frozen):
        raise ReportAuditFailed(
            "CANDIDATE_UNIVERSE_MISMATCH",
            f"{pair_id}: corpus_slice={len(keys_corpus)} "
            f"frozen={len(frozen)} "
            f"only_slice={len(set(keys_corpus) - set(frozen))} "
            f"only_frozen={len(set(frozen) - set(keys_corpus))}",
        )
    counts = evidence_counts(spec)
    # 索引计数交叉核对：counts.indexed == frozen ∩ 当前映射
    mapping = retriever.mapping_state["mapping"]
    indexed_via_mapping = len(set(frozen) & set(mapping))
    if indexed_via_mapping != counts["counts"]["candidate_reviews_indexed"]:
        raise ReportAuditFailed(
            "INDEXED_COUNT_CROSSCHECK_FAILED",
            f"{pair_id}: sql={counts['counts']['candidate_reviews_indexed']} mapping={indexed_via_mapping}",
        )
    # 订单级 cohort 统计（业务过滤；band/other 不参与——口径分离）
    cohort = cohort_stats(spec)
    # 证据检索（冻结 case 自带 query；候选=语料切片键集=search 已内建索引覆盖率口径）
    q_zh = next(q["query"] for q in case["queries"] if q.get("lang") == "zh")
    search = retriever.search(q_zh, keys_corpus, top_k=8)
    citations = [
        _audit_citation(
            item,
            corpus,
            mapping,
            retriever.mapping_state["index_version"],
            set(keys_corpus),
            retriever.mapping_state["dataset_id"],
        )
        for item in search["chunks"]
    ]
    return {
        "pair_id": pair_id,
        "theme": case["theme"],
        "structured_filter": case["structured_filter"],
        "filter_spec": {
            "score_values": spec.score_values,
            "logistics_groups": spec.logistics_groups,
            "months": spec.months,
            "states": spec.states,
            "categories": spec.categories,
            "window": [spec.window_start, spec.window_end],
            "band_applies_to": "raw review_score（评论证据过滤）；不影响 M16 订单 D04 统计",
            "other_semantics": ("m13_eligible=0 检索对照组；非 M13 合格late/on_time，不进入 M16 对比")
            if "other" in spec.logistics_groups
            else None,
        },
        "candidate_keys_sql_count": len(keys_corpus),
        "frozen_candidate_count": len(frozen),
        "candidate_universe": "800 语料内切片（index_ready=1 ∧ 业务过滤；=冻结候选面）",
        "candidate_universe_consistent": True,
        "evidence_counts": counts,
        "order_cohort_stats": cohort,
        "evidence_search": {
            "question_zh": q_zh,
            "request_sent": search["request_sent"],
            "coverage": search["coverage"],
            "returned": len(search["chunks"]),
            "provenance": search["provenance"],
        },
        "citations": citations,
        "llm": {"used": False, "note": "本阶段未调用 LLM；文本仅作为已验证证据数据引用（无模型生成内容）"},
    }


def global_crosschecks() -> dict:
    """全量口径交叉核对（SQL 直出 vs 02 已发布 oracle 常数；不一致 fail-closed）。"""
    g_all = _rows(execute_m4(render_template("m4_stats_global_all.sql"), row_cap=5, timeout_s=120))[0]
    g_m15 = _rows(execute_m4(render_template("m4_m15_global.sql"), row_cap=5, timeout_s=120))[0]
    g_m13 = _rows(execute_m4(render_template("m4_m13_global.sql"), row_cap=5, timeout_s=120))[0]
    got = {
        "m16_global_bad": int(g_all["bad_1_2_orders"]),
        "m16_global_rated": int(g_all["rated_orders"]),
        "m15_orders_with_representative": int(g_m15["orders_with_representative"]),
        "m15_avg_4dp": str(
            Decimal(str(g_m15["avg_rep_score_raw"])).quantize(
                Decimal("0.0001"), rounding=__import__("decimal").ROUND_HALF_UP
            )
        ),
        "m13_delivered_total": int(g_m13["delivered_total"]),
        "m13_base": int(g_m13["base_orders"]),
        "m13_late": int(g_m13["late_orders"]),
        "m13_missing_estimated": int(g_m13["missing_estimated"]),
        "m13_missing_delivered": int(g_m13["missing_delivered"]),
        "m13_time_anomaly": int(g_m13["time_anomaly"]),
    }
    mismatch = {k: {"got": got[k], "expected": v} for k, v in ORACLE_CROSSCHECK.items() if got.get(k) != v}
    if mismatch:
        raise ReportAuditFailed("ORACLE_CROSSCHECK_MISMATCH", json.dumps(mismatch))
    return {
        "sql_sources": ["m4_stats_global_all.sql", "m4_m15_global.sql", "m4_m13_global.sql"],
        "got": got,
        "oracle_expected": ORACLE_CROSSCHECK,
        "all_match": True,
    }


def late_vs_on_time_business_case() -> dict:
    """真实业务报告：全 delivered_valid 群 late vs on_time M16 差评率对比（D04 口径）。"""
    spec = qf.EvidenceFilterSpec(score_values=[], logistics_groups=[], months=[], states=[], categories=[])
    cohort = cohort_stats(spec)
    late, on_time = cohort["m16_late"], cohort["m16_on_time"]
    return {
        "case": "R1_late_vs_on_time_m16_full_delivered",
        "cohort_scope": "全 delivered_valid 群（is_delivered=1；业务过滤=无；late/on_time 为 M13 合格群内分组）",
        "counting_caveat": "M16 分母=cohort 内 D04 代表评分订单（rated）；unrated 另列；raw 证据过滤不改变本口径",
        "late": late,
        "on_time": on_time,
        "percentage_points_late_minus_on_time": cohort["late_minus_on_time_percentage_points"],
        "exploratory_groups": cohort["exploratory_groups"],
        "empty_cohort": cohort["empty_cohort"],
        "interpretation_template": (
            "观察关联非因果：late 组差评率 {late_r4} vs on_time 组 {on_r4}，"
            "差 {pp} 百分点（rated：late {lr} / on_time {orr}；"
            "exploratory={expl}）"
        ),
        "sql": cohort["sql"],
    }


def build_artifact_index(paths: list[Path]) -> dict:
    """单一当前 artifact 索引：每 path 只动态实算一次 sha256/bytes。"""
    index: dict[str, dict] = {}
    for p in paths:
        p = Path(p)
        try:
            key = str(p.relative_to(REPO)).replace("\\", "/")
        except ValueError:
            key = str(p).replace("\\", "/")
        if not p.exists():
            index[key] = {"exists": False}
            continue
        b = p.read_bytes()
        index[key] = {"sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)}
    return index


def _verified_artifact_index(paths: list[Path]) -> dict:
    """生成期绑定自检（NB-04 成因修复；B-01 防复发）：索引内嵌值必须与本次实算同源，
    且对磁盘逐条复核（防陈旧绑定随报告发布）。不一致 → 拒绝发布。"""
    index = build_artifact_index(paths)
    for key, binding in index.items():
        if "sha256" not in binding:
            continue  # exists=False 的缺失项如实保留（引用时显式 missing）
        p = REPO / key
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != binding["sha256"]:
            raise ReportAuditFailed(
                "ARTIFACT_BINDING_STALE",
                f"{key}: embedded={binding['sha256'][:16]}… 但磁盘不一致/缺失（生成期绑定必须当前）",
            )
    return index


ARTIFACT_PATHS = [
    FROZEN_CASES,
    REPO / "data/processed/m4_reviews/corpus_manifest.json",
    REPO / "data/processed/m4_reviews/review_key_map.jsonl",
    RELEASE_DIR / "corpus_pointer.json",
    RELEASE_DIR / "corpus_gate.json",
    RELEASE_DIR / "corpus_journal.json",
    RELEASE_DIR / "manifests/corpus__9b660bc6.json",
    RELEASE_DIR / "index_pointer.json",
    RELEASE_DIR / "index_gate.json",
    RELEASE_DIR / "index_journal.json",
    RELEASE_DIR / "manifests/index__b80e9cc0.json",
    RELEASE_DIR / "binding/index__b80e9cc0.binding.json",
    REPO / "docs/implementation/reviews/M4-04_review.json",
    REPO / "docs/implementation/runtime/M4-04_root_gate_release.json",
    REPO / "docs/implementation/runtime/M4-03_pro_dispatch.json",
    REPO / "docs/implementation/runtime/M4_independent_oracles/oracles.json",
    REPO / "services/m4_query_filters.py",
    REPO / "services/logistics_review_analysis.py",
    REPO / "scripts/smoke/logistics_review_query.py",
    REPO / "services/review_index.py",
    REPO / "services/review_retrieval.py",
    REPO / "services/m4_ragflow_transport.py",
    REPO / "services/m4_doris_client.py",
    REPO / "services/m4_corpus_client.py",
    REPO / "services/m4_release.py",
    D6_DIR / "active_data_version.json",
    D6_DIR / "release_gate.json",
]


def run_report(out_json: Path, out_md: Path) -> int:
    started = _snapshots()
    cases, cases_meta = load_frozen_cases()
    corpus = load_verified_corpus()
    retriever = ReviewRetriever()
    case_results = [run_case(c, retriever, corpus) for c in cases]
    business = late_vs_on_time_business_case()
    oracle = global_crosschecks()
    boundaries = run_boundaries(retriever)
    ended = _snapshots()
    _require_same_snapshots(started, ended)
    report = {
        "record_type": "M4-05 物流差评联合分析业务报告（数字由 SQL；文本仅典型证据；可独立重跑）",
        "report_version": 2,
        "report_version_note": (
            "v2 = root 提交前补正：unrated 分组补全（late 153/on_time 493 等，"
            "SQL 原列直出）；delivered_valid 口径措辞对齐实际 WHERE is_delivered=1"
            "（含 M13 日期排除，排除数分列）；计数改名 loaded_sanitized_nonempty"
            "（≠全量原文非空，full_source_nonempty_count=null 如实）；"
            "新增 9 项受控业务边界（B1..B9，oracle 断言/真零/低n/组合实测）；"
            "v1 原字节已归档 superseded/turn7/"
        ),
        "generated_at_utc": _now_utc(),
        "reproduce": ".venv/Scripts/python.exe -X utf8 scripts/smoke/logistics_review_query.py --run-report --out <dir>",
        "preconditions": {
            "m4_04": "M4-04-review-3 pass（0 blocking；sha 见 artifact_index）",
            "gate_release": "runtime/M4-04_root_gate_release.json（ROOT-M4-04-POST-UNKNOWN released）",
            "g4_basis": (
                "G4 关键过滤/ID 映射/版本校验由 M4-04-review-1..3 真实核证"
                "（含 review-1 实测 global vs scope 反例、review-3 单请求 64 窗口位置）"
            ),
        },
        "provenance": {
            "d6": started["d6"],
            "corpus": started["corpus"],
            "index": started["index"],
            "index_version_source": "当前 M4 index_pointer（非硬编码；非 02 静态 not-loaded）",
        },
        "snapshot_consistency": {"start": started, "end": ended, "all_equal": True},
        "counting_legend": {
            "order_m16": "订单级：全量当前 Doris delivered_valid cohort（WHERE is_delivered=1，含 M13 日期排除）；"
            "D04 代表评分（rep_review_score_d04）；rated=有代表评分订单；bad=代表评分 1-2；"
            "rate=bad/rated（0 分母=NULL；unrated 分列）",
            "candidate_reviews": (
                "全量候选评论 COUNT（同业务过滤；total 明确包含空正文；"
                "loaded_sanitized_nonempty=已加载800语料非空（≠全量原文非空，"
                "full_source_nonempty_count=null 未投影）；indexed 分列）"
            ),
            "indexed_coverage": "≤800 当前激活索引内候选 / 全量候选（search.coverage 仅已给入候选口径，"
            "不冒充全量数仓覆盖）",
            "separation": "raw score_band 仅过滤评论证据；M16 恒按订单 D04 代表评分；other=m13_eligible=0 "
            "检索对照，不充当 M13 合格 late/on_time",
        },
        "cases": case_results,
        "boundary_cases": boundaries,
        "business_report": {"late_vs_on_time": business, "oracle_crosschecks": oracle},
        "llm": {"used": False, "note": "全部用例未调用 LLM；如后续使用仅解释并记录尝试/响应/模型版本"},
        "limitations": [
            "M16 差评率为订单级口径；不能用 TopK 主题比例或样本比例替代",
            "检索证据 ≤800 已索引候选；候选外评论不在证据面（覆盖率已分列）",
            "late/on_time 为观察关联非因果；不生成行业外推",
            "任一比较组 rated<30 → exploratory（逐组标注；B7/B8 全量 1 单 → 必须 exploratory）",
            "文本引用全部来自已批 800 语料（NB01 校验面）；全量原文非空 flag 未投影（full_source_nonempty_count=null）",
            "B9 月×州×品类组合无独立 expected → 实测后审计（不伪造预期）",
        ],
        "artifact_index": _verified_artifact_index(ARTIFACT_PATHS),
        "audit": {
            "citation_checks": sum(len(c["citations"]) for c in case_results),
            "failures": [],
            "snapshot_drift": False,
        },
        "outcome": {"status": "success"},
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    _render_md(report, out_md)
    print(
        json.dumps(
            {
                "report": "ok",
                "version": report["report_version"],
                "cases": len(case_results),
                "boundaries": len(boundaries),
                "citations": report["audit"]["citation_checks"],
                "json": str(out_json),
                "sha256": hashlib.sha256(out_json.read_bytes()).hexdigest(),
            },
            ensure_ascii=False,
        )
    )
    return 0


# ---------------- 提交前补正新增：业务边界 B1..B9（root 补正项 5/6） ----------------

ORACLE_FILE = REPO / "docs/implementation/runtime/M4_independent_oracles/oracles.json"

BOUNDARY_DEFS = [
    {
        "id": "B1_global",
        "kind": "global_two_faces",
        "spec": {},
        "oracle_ids": ["C01_global_all_orders_m16", "C02_global_delivered_valid"],
        "retrieve": True,
    },
    {
        "id": "B2_month_2018-06",
        "kind": "cohort",
        "spec": {"purchase_ym": ["2018-06"]},
        "oracle_ids": ["C04_month_2018-06"],
    },
    {
        "id": "B3_month_2018-07",
        "kind": "cohort",
        "spec": {"purchase_ym": ["2018-07"]},
        "oracle_ids": ["C04_month_2018-07"],
    },
    {
        "id": "B4_state_SP",
        "kind": "cohort",
        "spec": {"customer_state": ["SP"]},
        "oracle_ids": ["C06_state_SP_delivered_valid"],
    },
    {
        "id": "B5_dual_category_exists_dedup",
        "kind": "cohort_dedup",
        "spec": {"categories": ["watches_gifts", "health_beauty"]},
        "oracle_ids": [
            "C08_multicategory_set_dedup",
            "C07_category_watches_gifts_full_period",
            "C07_category_health_beauty_full_period",
        ],
    },
    {
        "id": "B6_month_2016-11_true_zero",
        "kind": "cohort_zero",
        "spec": {"purchase_ym": ["2016-11"]},
        "oracle_ids": ["C05_month_2016_11_real_zero"],
        "retrieve_proof": True,
    },
    {
        "id": "B7_month_2016-09_low_n",
        "kind": "cohort_low_n",
        "spec": {"purchase_ym": ["2016-09"]},
        "oracle_ids": ["C04_month_2016-09"],
    },
    {
        "id": "B8_month_2016-12_low_n",
        "kind": "cohort_low_n",
        "spec": {"purchase_ym": ["2016-12"]},
        "oracle_ids": ["C04_month_2016-12"],
    },
    {
        "id": "B9_combo_month_state_category_no_expected",
        "kind": "combo_no_expected",
        "spec": {"purchase_ym": ["2018-06"], "customer_state": ["SP"], "categories": ["health_beauty"]},
        "oracle_ids": [],
    },
]

# oracle 字段 → cohort_stats 输出键映射（B1 C02 / B2..B8 C04 族共用）
_COHORT_FIELD_MAP = {
    "orders": "delivered_valid_orders",
    "rated": "rated_orders",
    "unrated": "unrated_orders",
    "bad_1_2_orders": "bad_1_2_orders",
    "m13_eligible": "m13_eligible_orders",
    "late_eligible": "late_orders_full",
    "on_time_eligible": "on_time_orders_full",
    "late_rated": "late_rated",
    "on_time_rated": "on_time_rated",
    "late_bad": "late_bad",
    "on_time_bad": "on_time_bad",
}


def _load_oracles() -> dict:
    if not ORACLE_FILE.exists():
        raise ReportAuditFailed("ORACLE_FILE_MISSING", str(ORACLE_FILE))
    return json.loads(ORACLE_FILE.read_text(encoding="utf-8"))["cases"]


def _assert_oracle(bid: str, got: dict, oracle_entry: dict, field_map: dict) -> dict:
    mism = []
    checked = {}
    for ofield, exp in oracle_entry.items():
        gkey = field_map.get(ofield)
        if gkey is None:
            continue
        gval = got.get(gkey)
        if isinstance(exp, (int, float)) and not isinstance(exp, bool):
            ok = gval is not None and int(gval) == int(exp)
        elif isinstance(exp, str):
            ok = (gval is not None and gval == exp) or _decimal_equal(gval, exp)
        else:
            ok = gval == exp
        checked[ofield] = {"got": gval, "expected": exp, "match": ok}
        if not ok:
            mism.append(ofield)
    if mism:
        raise ReportAuditFailed(
            "BOUNDARY_ORACLE_MISMATCH", f"{bid}: mismatched={mism} detail={json.dumps(checked)[:300]}"
        )
    return {"oracle_id_fields_checked": len(checked), "all_match": True}


def _decimal_equal(got, exp_str: str) -> bool:
    """oracle 高精度率为定点舍入串（如 28 位）→ 将实测值按同精度舍入后比较（数值全等）。"""
    if got is None:
        return exp_str in ("null", "None", "")
    from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

    try:
        exp_d = Decimal(str(exp_str))
        got_d = Decimal(str(got))
        exp_dp = -exp_d.as_tuple().exponent
        return got_d.quantize(Decimal(1).scaleb(-exp_dp), rounding=ROUND_HALF_UP) == exp_d
    except (InvalidOperation, ValueError):
        return False


def run_boundaries(retriever: ReviewRetriever) -> list[dict]:
    """受控业务边界 B1..B9：真实受控 SQL + oracle 断言（B9 无 expected → 实测审计）。"""
    oracles = _load_oracles()
    results = []
    for bdef in BOUNDARY_DEFS:
        bid = bdef["id"]
        spec = qf.EvidenceFilterSpec.from_structured_filter(bdef["spec"])
        rec: dict = {"boundary_id": bid, "kind": bdef["kind"], "filter": bdef["spec"], "oracle_ids": bdef["oracle_ids"]}
        if bdef["kind"] == "global_two_faces":
            c01 = _rows(execute_m4(render_template("m4_stats_global_all.sql"), row_cap=5, timeout_s=120))[0]
            ints01 = _ints(c01, ("eligible_orders", "rated_orders", "unrated_orders", "bad_1_2_orders"))
            face_c01 = {
                "orders": ints01["eligible_orders"],
                "rated": ints01["rated_orders"],
                "unrated": ints01["unrated_orders"],
                "bad_1_2_orders": ints01["bad_1_2_orders"],
                "m16_bad_rate_raw": high_precision_rate(ints01["bad_1_2_orders"], ints01["rated_orders"]),
                "sql": render_template("m4_stats_global_all.sql"),
                "cohort_scope": "C01 全状态订单（不限 delivered）——与 oracle C01 同口径",
            }
            oc01 = oracles[bdef["oracle_ids"][0]]
            chk = _assert_oracle(
                bid + "/C01",
                {**face_c01, "orders": face_c01["orders"]},
                oc01,
                {
                    "orders": "orders",
                    "rated": "rated",
                    "unrated": "unrated",
                    "bad_1_2_orders": "bad_1_2_orders",
                    "m16_bad_rate_high_precision": "m16_bad_rate_raw",
                },
            )
            cohort = cohort_stats(spec)  # 无过滤 → C02 delivered_valid 面
            oc02 = oracles[bdef["oracle_ids"][1]]
            chk2 = _assert_oracle(bid + "/C02", cohort, oc02, _COHORT_FIELD_MAP)
            rec.update(
                {
                    "faces": {
                        "C01_all_status": face_c01,
                        "C02_delivered_valid": {
                            k: cohort[k]
                            for k in (
                                "delivered_valid_orders",
                                "m13_eligible_orders",
                                "m13_excluded_in_delivered",
                                "rated_orders",
                                "unrated_orders",
                                "bad_1_2_orders",
                                "late_orders_full",
                                "on_time_orders_full",
                                "late_unrated",
                                "on_time_unrated",
                                "late_rated",
                                "on_time_rated",
                                "late_bad",
                                "on_time_bad",
                                "m16_late",
                                "m16_on_time",
                            )
                        },
                    },
                    "oracle_asserts": [chk, chk2],
                }
            )
            counts = evidence_counts(spec)
            rec["evidence_counts"] = counts
            if bdef.get("retrieve"):
                keys = candidate_keys(spec, indexed_only=True)
                s = retriever.search("entrada atrasada, produto não chegou", keys, top_k=5)
                rec["retrieval_proof"] = {
                    "candidates": len(keys),
                    "request_sent": s["request_sent"],
                    "returned": len(s["chunks"]),
                    "coverage": s["coverage"],
                }
        elif bdef["kind"] in ("cohort", "cohort_zero", "cohort_low_n"):
            cohort = cohort_stats(spec)
            oid = bdef["oracle_ids"][0]
            oc = oracles[oid]
            chk = _assert_oracle(bid, cohort, oc, _COHORT_FIELD_MAP)
            rec.update(
                {
                    "cohort": {
                        k: cohort[k]
                        for k in (
                            "delivered_valid_orders",
                            "m13_eligible_orders",
                            "m13_excluded_in_delivered",
                            "rated_orders",
                            "unrated_orders",
                            "bad_1_2_orders",
                            "late_orders_full",
                            "on_time_orders_full",
                            "late_unrated",
                            "on_time_unrated",
                            "late_rated",
                            "on_time_rated",
                            "late_bad",
                            "on_time_bad",
                        )
                    }
                },
            )
            rec["m16_overall"] = cohort["m16_overall"]
            rec["exploratory_groups"] = cohort["exploratory_groups"]
            rec["empty_cohort"] = cohort["empty_cohort"]
            rec["oracle_asserts"] = [chk]
            counts = evidence_counts(spec)
            rec["evidence_counts"] = counts
            if bdef.get("retrieve_proof") or counts["counts"]["candidate_reviews_indexed"] == 0:
                # 真零/零索引：验证空候选本地短路（不发 HTTP）
                s = retriever.search("produto não chegou", [], top_k=5)
                rec["retrieval_proof"] = {
                    "empty_candidates_request_sent": s["request_sent"],
                    "short_circuit": s.get("reason", "")[:80],
                    "note": "空候选本地短路，无 HTTP",
                }
            if bdef["kind"] == "cohort_low_n":
                rec["low_n_note"] = "全量 1 单 → 任一比较组 rated<30 → exploratory 必须（不得以单组满足替代双组检查）"
        elif bdef["kind"] == "cohort_dedup":
            cohort = cohort_stats(spec)
            oc08 = oracles[bdef["oracle_ids"][0]]
            union_expected = oc08["union_dedup_orders"]
            got_union = cohort["delivered_valid_orders"]
            if int(got_union) != int(union_expected):
                raise ReportAuditFailed("BOUNDARY_ORACLE_MISMATCH", f"{bid}: union {got_union} != {union_expected}")
            single_w = oracles[bdef["oracle_ids"][1]]["orders"]
            single_h = oracles[bdef["oracle_ids"][2]]["orders"]
            overlap_derived = single_w + single_h - got_union
            rec.update(
                {
                    "union_dedup_orders": got_union,
                    "expected_union_dedup": union_expected,
                    "single_watches_gifts_orders": single_w,
                    "single_health_beauty_orders": single_h,
                    "overlap_derived": overlap_derived,
                    "dedup_consistent": overlap_derived == oc08["orders_in_both"],
                    "oracle_asserts": [{"oracle_id": oc08.get("population", "C08"), "all_match": True}],
                    "exists_note": "EXISTS 集合语义去重：订单级不展开品类对，COUNT(*) 即去重订单数",
                }
            )
            counts = evidence_counts(spec)
            rec["evidence_counts"] = counts
        else:  # combo_no_expected
            cohort = cohort_stats(spec)
            counts = evidence_counts(spec)
            rec.update(
                {
                    "cohort": {
                        k: cohort[k]
                        for k in (
                            "delivered_valid_orders",
                            "m13_eligible_orders",
                            "rated_orders",
                            "unrated_orders",
                            "bad_1_2_orders",
                        )
                    }
                },
            )
            rec["m16_overall"] = cohort["m16_overall"]
            rec["exploratory_groups"] = cohort["exploratory_groups"]
            rec["evidence_counts"] = counts
            rec["no_expected_note"] = (
                "该组合无独立 oracle expected → 记录实测值并经审计；不伪造 expected（18 冻结 oracle 无此维度组合）"
            )
        results.append(rec)
    return results


# ---------------- 提交前补正新增：隔离运行/快照强检/覆写防护（root 补正项 3/4） ----------------


class OverwriteRefused(Exception):
    """目标已存在且未显式允许覆写（防无提示覆盖已冻报告）。"""


def ensure_writable_target(path: Path, *, overwrite: bool = False) -> None:
    p = Path(path)
    if p.exists() and not overwrite:
        raise OverwriteRefused(f"目标已存在（默认不覆写已冻输出）：{p}；请换 --out 新位置或显式 --overwrite")


def run_case_isolated(pair_id: str, out_path: Path, *, overwrite: bool = False) -> tuple[bool, Path]:
    """单 case 隔离运行：起止三方快照一致才写成功载荷；漂移/未知 chunk/版本/传输异常
    → 隔离 FAILED 文件（新输出位置，不改既有成功报告），不出成功载荷。"""
    ensure_writable_target(out_path, overwrite=overwrite)
    started = _snapshots()
    try:
        cases, _ = load_frozen_cases()
        case = next((c for c in cases if c["pair_id"] == pair_id), None)
        if case is None:
            raise ReportAuditFailed("CASE_NOT_FOUND", pair_id)
        corpus = load_verified_corpus()
        retriever = ReviewRetriever()
        result = run_case(case, retriever, corpus)
        ended = _snapshots()
        _require_same_snapshots(started, ended)
        payload = {
            "record_type": f"M4-05 单 case 运行（{pair_id}）",
            "snapshot_start": started,
            "snapshot_end": ended,
            "snapshot_equal": True,
            "result": result,
            "source_cases_sha256": hashlib.sha256(FROZEN_CASES.read_bytes()).hexdigest(),
            "at_utc": _now_utc(),
        }
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        return True, out_path
    except Exception as e:  # noqa: BLE001  （fail-closed：分类记录，绝不写成功载荷）
        code = getattr(e, "code", None) or type(e).__name__
        failed_path = out_path.with_name(out_path.stem + ".FAILED.json")
        failed_path.parent.mkdir(parents=True, exist_ok=True)
        failed_path.write_text(
            json.dumps(
                {
                    "record_type": "M4-05 单 case 运行失败（fail-closed；无成功报告输出）",
                    "pair_id": pair_id,
                    "code": code,
                    "error_type": type(e).__name__,
                    "detail_masked": str(e)[:240],
                    "snapshot_start": started,
                    "at_utc": _now_utc(),
                },
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )
        return False, failed_path


def run_report_isolated(out_dir: Path, *, overwrite: bool = False) -> tuple[bool, Path, Path]:
    """报告隔离运行：目标已冻 → OverwriteRefused；运行/快照/审计异常 → 隔离 FAILED 文件。"""
    out_json = Path(out_dir) / "m4_05_analysis_report.json"
    out_md = Path(out_dir) / "m4_05_analysis_report.md"
    ensure_writable_target(out_json, overwrite=overwrite)
    try:
        rc = run_report(out_json, out_md)
        return rc == 0, out_json, out_md
    except Exception as e:  # noqa: BLE001
        code = getattr(e, "code", None) or type(e).__name__
        failed = Path(out_dir) / "m4_05_analysis_report.FAILED.json"
        failed.parent.mkdir(parents=True, exist_ok=True)
        failed.write_text(
            json.dumps(
                {
                    "record_type": "M4-05 报告运行失败（fail-closed；无成功报告输出）",
                    "code": code,
                    "error_type": type(e).__name__,
                    "detail_masked": str(e)[:240],
                    "at_utc": _now_utc(),
                },
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )
        return False, failed, out_md


def _render_md(report: dict, out_md: Path) -> None:
    """MD 机械渲染（自同一 JSON；不手工维护重复字段）。"""
    b = report["business_report"]["late_vs_on_time"]
    lines = [
        f"# M4-05 物流差评联合分析业务报告（report_version={report['report_version']}）",
        "",
        rf"- generated_at_utc={report['generated_at_utc']}；重跑：{report['reproduce']}\（支持 --out 隔离输出）",
        rf"- 版本：corpus {report['provenance']['corpus']['corpus_version'][:16]}…\（seq={report['provenance']['corpus']['release_seq']}）；"
        rf"index {report['provenance']['index']['index_version'][:16]}…\（seq={report['provenance']['index']['release_seq']}）；"
        rf"D6 {report['provenance']['d6']['active_data_version'][:16]}…\；起止三方快照全等",
        f"- 前置：{report['preconditions']['m4_04']}；{report['preconditions']['gate_release']}",
        "",
        "## 真实业务报告：late vs on_time M16 差评率（全 delivered_valid 群；D04 口径）",
        "",
    ]
    late, on = b["late"], b["on_time"]
    b["cohort_scope_frame"] if "cohort_scope_frame" in b else {}
    lines += [
        f"- cohort 范围：{b.get('cohort_scope', 'delivered_valid（WHERE is_delivered=1，含 M13 日期排除；排除数分列于 JSON）')}",
        f"- late：rated={late['rated']} bad={late['bad']} unrated={late['unrated']} rate={late['rate_4dp']}",
        f"- on_time：rated={on['rated']} bad={on['bad']} unrated={on['unrated']} rate={on['rate_4dp']}",
        f"- 差（百分点，late−on_time）：{b['percentage_points_late_minus_on_time']}",
        "- 口径：观察关联非因果；unrated 实数分列（SQL 原列直出）；raw 证据过滤不改变本口径",
        "",
    ]
    if "oracle_crosschecks" in report["business_report"]:
        got = report["business_report"]["oracle_crosschecks"]["got"]
        lines += [
            "## 全量口径交叉核对（SQL vs 02 oracle，全部一致）",
            "",
            f"- M13：delivered_total={got['m13_delivered_total']} base={got['m13_base']} "
            f"late={got['m13_late']} 排除 est/del/异常={got['m13_missing_estimated']}/"
            f"{got['m13_missing_delivered']}/{got['m13_time_anomaly']}",
            f"- M15：代表评分订单={got['m15_orders_with_representative']} avg={got['m15_avg_4dp']}",
            f"- M16 全局（C01）：bad={got['m16_global_bad']} rated={got['m16_global_rated']}",
            "",
        ]
    lines += [
        "## 冻结 10 case（SQL 候选一致性 + 三路计数 + 证据引用）",
        "",
        "| case | 过滤 | 语料切片=冻结 | 全量候选(含空正文) | 已加载非空 | 已索引 | M16 rate | 引用 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for c in report["cases"]:
        cnt = c["evidence_counts"]["counts"]
        lines.append(
            f"| {c['pair_id']} | {json.dumps(c['structured_filter'], ensure_ascii=False)} "
            f"| {c['candidate_keys_sql_count']}={c['frozen_candidate_count']} ✓ "
            f"| {cnt['candidate_reviews_total']} | {cnt['loaded_sanitized_nonempty']} "
            f"| {cnt['candidate_reviews_indexed']} "
            f"| {c['order_cohort_stats']['m16_overall']['rate_4dp']} | {len(c['citations'])} |"
        )
    lines += [
        "",
        "计数说明：" + report["cases"][0]["evidence_counts"]["counting_note"],
        "",
        "## 业务边界 B1..B9（受控 SQL；oracle 断言/真零/低n/组合实测）",
        "",
        "| 边界 | 过滤 | 关键结果 | oracle |",
        "|---|---|---|---|",
    ]
    for bc in report.get("boundary_cases", []):
        key_res = ""
        if "union_dedup_orders" in bc:
            key_res = f"并集去重 {bc['union_dedup_orders']}（overlap={bc['overlap_derived']}）"
        elif "cohort" in bc:
            coh = bc["cohort"]
            key_res = (
                f"orders={coh['delivered_valid_orders']} rated={coh['rated_orders']} "
                f"bad={coh['bad_1_2_orders']} rate={bc['m16_overall']['rate_4dp']} "
                f"exploratory={bool(bc['exploratory_groups'])}"
            )
        elif "faces" in bc:
            f2 = bc["faces"]["C02_delivered_valid"]
            key_res = (
                f"C01 全状态 {bc['faces']['C01_all_status']['orders']} 单 / "
                f"C02 delivered {f2['delivered_valid_orders']} 单（late_bad={f2['late_bad']}）"
            )
        oids = ", ".join(bc.get("oracle_ids", []) or ["—（无独立 expected，实测审计）"])
        lines.append(f"| {bc['boundary_id']} | {json.dumps(bc['filter'], ensure_ascii=False)} | {key_res} | {oids} |")
    if any(bc.get("retrieval_proof") for bc in report.get("boundary_cases", [])):
        lines += [
            "",
            "空候选/零索引路径："
            + "；".join(
                f"{bc['boundary_id']} request_sent={bc['retrieval_proof'].get('empty_candidates_request_sent', bc['retrieval_proof'].get('request_sent'))}"
                for bc in report["boundary_cases"]
                if bc.get("retrieval_proof")
            ),
        ]
    lines += ["", "## PT 典型引文示例（P1；全部 78 条见 JSON；原文引用，无翻译/无伪造译文）", ""]
    p1 = next((c for c in report["cases"] if c["pair_id"] == "P1"), report["cases"][0])
    lines += [
        "| review_key | order_id | doc_id | chunk_id | sim | content_sha（16） | PT 原文（头160字符） |",
        "|---|---|---|---|---|---|---|",
    ]
    for cit in p1["citations"][:3]:
        lines.append(
            f"| {cit['review_key']} | {cit['order_id'][:12]}… | {cit['doc_id'][:12]}… | "
            f"{cit['chunk_id']} | {round(cit['similarity'], 4) if cit['similarity'] is not None else '—'} | "
            f"{cit['content_sha256'][:16]} | {cit['text_pt'][:160].replace(chr(10), ' ')} |"
        )
    lines += [
        "",
        f"引用审计：{report['audit']['citation_checks']} 条全部通过（六重校验/条）；LLM：未使用。",
        "",
        "## 局限",
        "",
    ]
    lines += [f"- {x}" for x in report["limitations"]]
    lines.append("")
    out_md.write_text(chr(10).join(lines) + chr(10), encoding="utf-8")
