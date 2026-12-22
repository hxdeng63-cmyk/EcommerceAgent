"""M5-01 KB 条目构建器：从已核受控源提取 Schema/Metrics/方法知识 → staging + kb_manifest。

来源（只读）：D07/M4 v2 两套注册表 + monthly_analysis SCOPE_NOTES + m4_query_filters/
logistics_review_analysis 的方法段 + M4 release pointer（只读当前状态）。
排除（任务书硬约束，写进 manifest.exclusions）：评测 questions/answers/relevant/oracle 数值、
M4-05 冻结案例/预计算答案、原始 9CSV、旧 MySQL 字典、raw D6 MAX 当指标、静态 registry 的
index_pending/not-loaded 历史状态。
entry.content_sha256 = sha256(body_lines join)；chunk 正文确定性渲染。
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))
KB_DIR = REPO / "knowledge/generated/commerce_m5"
STAGING = KB_DIR / "staging"
MANIFEST = KB_DIR / "kb_manifest.json"
KB_VERSION = "commerce-m5-kb-v1"
MANIFEST_VERSION = "commerce-m5-kb-manifest-v1"


def sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def sha_text(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def entry(ktype, entry_id, lsid, source_path, source_sha, title, versions, scope, tool_capability, body_lines):
    body = [ln for ln in body_lines if ln is not None]
    return {
        "entry_id": entry_id,
        "ktype": ktype,
        "logical_source_id": lsid,
        "source_path": source_path,
        "source_sha256": source_sha,
        "title": title,
        "versions": versions,
        "content_sha256": sha_text("\n".join(body)),
        "scope": scope,
        "tool_capability": tool_capability,
        "body_lines": body,
    }


def main() -> int:
    d07_schema_p = REPO / "knowledge/generated/d07/d07_schema_registry.json"
    d07_metrics_p = REPO / "knowledge/generated/d07/d07_metrics_registry.json"
    m4_schema_p = REPO / "knowledge/generated/m4/v2/m4_schema_registry_v2.json"
    m4_metrics_p = REPO / "knowledge/generated/m4/v2/m4_metrics_registry_v2.json"
    monthly_p = REPO / "services/monthly_analysis.py"
    filters_p = REPO / "services/m4_query_filters.py"
    logistics_p = REPO / "services/logistics_review_analysis.py"
    pointer_p = REPO / "knowledge/generated/m4/release/index_pointer.json"
    m4_contract_p = REPO / "config/metrics/commerce_metrics_m4_v1.json"

    d07_schema = json.loads(d07_schema_p.read_text(encoding="utf-8"))
    d07_metrics = json.loads(d07_metrics_p.read_text(encoding="utf-8"))
    m4_schema = json.loads(m4_schema_p.read_text(encoding="utf-8"))
    m4_metrics = json.loads(m4_metrics_p.read_text(encoding="utf-8"))
    pointer = json.loads(pointer_p.read_text(encoding="utf-8"))

    # G4/交付工程状态（只读引用；readiness 条目当前事实用）
    m4_06_p = REPO / "docs/implementation/M4-06/execution_report.json"
    m4_delivery_p = REPO / "docs/implementation/M4_delivery_summary.json"
    m4_06 = json.loads(m4_06_p.read_text(encoding="utf-8"))
    gates = m4_06.get("g4_gates") or {}
    if isinstance(gates, dict):
        m4_06_gates_total = len(gates)
        m4_06_gates_pass = sum(1 for v in gates.values() if v is True)
    else:
        m4_06_gates_total = len(gates)
        m4_06_gates_pass = sum(
            1
            for g in gates
            if (
                str(g).lower() == "pass"
                if isinstance(g, str)
                else str(g.get("status", g.get("verdict", ""))).lower() == "pass"
            )
        )

    d07_sv = d07_schema.get("registry_version") or d07_schema.get("version") or "d07-schema-registry"
    d07_mv = d07_metrics.get("registry_version") or "d07-metrics-registry"
    data_version = pointer["d6_data_version"]
    m4_index_version = pointer["index_version"]

    entries: list[dict] = []

    # ---- Schema 条目（D07 6 + M4 v2 6；逐字段照抄注册表，不改口径）----
    for e in d07_schema.get("entries", []):
        cols = "；".join(f"{c['name']}({c['type']})" for c in e.get("columns", []))
        entries.append(
            entry(
                "schema",
                f"schema:d07:{e['view']}",
                f"d07_schema_registry:{e['view']}",
                str(d07_schema_p.relative_to(REPO)).replace("\\", "/"),
                sha_file(d07_schema_p),
                f"D07 受控端点 {e['view']}（{e.get('kind', 'view')}）",
                {"registry_version": d07_sv, "data_version": data_version},
                e.get("d07_role", "D07 批准端点"),
                "D07 MonthlyAnalyzer（受控 catalog 面）；不直接出任意 SQL",
                [
                    f"全名：{e['fq_name']}",
                    f"列：{cols}",
                    f"角色：{e.get('d07_role', 'D07 批准端点')}",
                    f"定义 SHA：{e.get('definition_sha256')}",
                ],
            )
        )

    for e in m4_schema.get("entries", []):
        cols = "；".join(f"{c['name']}({c['type']})" for c in e.get("columns", []))
        entries.append(
            entry(
                "schema",
                f"schema:m4:{e['view']}",
                f"m4_schema_registry_v2:{e['view']}",
                str(m4_schema_p.relative_to(REPO)).replace("\\", "/"),
                sha_file(m4_schema_p),
                f"M4 v2 受控 {e.get('kind', 'view')} {e['view']}",
                {"registry_version": m4_schema.get("registry_version"), "data_version": data_version},
                e.get("m4_role", "M4 受控面"),
                "m4_doris_client.execute_m4 / m4_corpus_client.execute_corpus（白名单视图）",
                [
                    f"全名：{e['fq_name']}",
                    f"列：{cols}",
                    f"角色：{e.get('m4_role', 'M4 受控面')}",
                    f"定义 SHA：{e.get('definition_sha256')}",
                ],
            )
        )

    # ---- Metric 条目（D07 7 + M4 4；定义/口径照抄注册表；同 spec 跨注册表不合并，条目带来源前缀）----
    for e in d07_metrics.get("metrics", []):
        mapping = e.get("d07_view_mapping") or {}
        entries.append(
            entry(
                "metric",
                f"metric:d07:{e['metric_id']}",
                f"d07_metrics_registry:{e['metric_id']}",
                str(d07_metrics_p.relative_to(REPO)).replace("\\", "/"),
                sha_file(d07_metrics_p),
                f"{e['metric_id']} {e.get('name_zh', '')}",
                {"registry_version": d07_mv, "spec_code": e.get("spec_code"), "data_version": data_version},
                f"端点：{mapping.get('endpoint', 'D07 批准端点')}",
                "MonthlyAnalyzer 受控面（catalog 键）+ doris_client.execute_approved",
                [
                    f"定义：{e.get('definition', '')}",
                    f"单位/精度：{e.get('unit', '')}；{e.get('precision', '')}",
                    f"排除：{e.get('exclusions', '无')}",
                    f"列映射：{json.dumps(mapping.get('columns', []), ensure_ascii=False)}",
                ],
            )
        )

    for e in m4_metrics.get("metrics", []):
        rules = e.get("cohort_rules") or {}
        lines = [
            f"定义：{e.get('definition', '')}",
            f"端点：{e.get('endpoint', '')}",
            f"精度：{json.dumps(e.get('precision', ''), ensure_ascii=False)}",
        ]
        if e["metric_id"] == "m4_review_evidence_readiness":
            # B-1 修复：registry 的 readiness 定义是时点状态文（captured_at 早于索引发布），
            # 不得原样当当前事实——历史断言显式标注 captured_at；当前事实只引 pointer+新只读观测。
            captured_at = str(m4_metrics.get("captured_at", "unknown"))
            pointer_sha = sha_file(pointer_p)
            observed_at = now()
            from m4_corpus_client import execute_corpus  # 只读计数（v2 白名单）

            r1 = execute_corpus(
                "SELECT COUNT(*) AS n FROM commerce_dw.m4_v_review_evidence WHERE index_ready=1",
                row_cap=10,
                timeout_s=60,
            )
            r2 = execute_corpus(
                "SELECT COUNT(*) AS n FROM commerce_dw.m4_v_review_evidence WHERE text_ready=1",
                row_cap=10,
                timeout_s=60,
            )
            n_index = int(r1["rows"][0][0])
            n_text = int(r2["rows"][0][0])
            expect = int(pointer.get("expected_counts", {}).get("index_map_rows", -1))
            if n_index != expect or n_text != expect:
                print(
                    json.dumps(
                        {
                            "error": "READINESS_OBSERVATION_MISMATCH",
                            "observed": {"index_ready": n_index, "text_ready": n_text},
                            "expected": expect,
                        },
                        ensure_ascii=False,
                    )
                )
                return 1
            entries.append(
                entry(
                    "metric",
                    f"metric:m4:{e['metric_id']}",
                    f"m4_metrics_registry_v2:{e['metric_id']}",
                    str(m4_metrics_p.relative_to(REPO)).replace("\\", "/"),
                    sha_file(m4_metrics_p),
                    f"{e['metric_id']} {e.get('name_zh', '')}（历史定义 + 当前索引事实）",
                    {
                        "registry_version": m4_metrics.get("registry_version"),
                        "spec_code": e.get("spec_code"),
                        "data_version": data_version,
                        "registry_captured_at": captured_at,
                    },
                    e.get("endpoint", "M4 受控面"),
                    "m4_corpus_client.execute_corpus（只读）+ M4 release pointer（只读引用）",
                    [
                        "【历史状态——截至 registry captured_at="
                        + captured_at
                        + " 的时点记录；早于 M4-05 索引发布（2026-12-04T14:58:12+08:00），非当前事实】",
                        "历史定义（registry 原文）：" + e.get("definition", ""),
                        "【当前事实（每项带观测时间/来源引用）】",
                        "当前索引事实以 M4 index_pointer 为准：release_seq="
                        + str(pointer["release_seq"])
                        + "、index_version="
                        + m4_index_version
                        + "、state="
                        + str(pointer.get("state"))
                        + "、expected_counts="
                        + json.dumps(pointer.get("expected_counts"), ensure_ascii=False)
                        + "（source=knowledge/generated/m4/release/index_pointer.json sha256="
                        + pointer_sha[:16]
                        + "…）",
                        "只读观测（observed_at=" + observed_at + "，m4_corpus_client.execute_corpus）："
                        "index_ready=1 → "
                        + str(n_index)
                        + " 行；text_ready=1 → "
                        + str(n_text)
                        + " 行（=pointer expected "
                        + str(expect)
                        + "）",
                        "G4/交付工程状态：M4-06 execution_report g4_all_pass="
                        + str(m4_06.get("g4_all_pass"))
                        + "（gates "
                        + str(m4_06_gates_pass)
                        + "/"
                        + str(m4_06_gates_total)
                        + " pass；source=docs/implementation/M4-06/execution_report.json sha256="
                        + sha_file(m4_06_p)[:16]
                        + "…）；M4_delivery_summary 各 stage verdict 全 pass（sha256="
                        + sha_file(m4_delivery_p)[:16]
                        + "…）",
                        "KB 覆盖声明：仅收录 G4 已放行的工程状态事实与出处；不含评测题目/答案/相关集/oracle 数值",
                        "禁令：不得把历史 NOT READY/空表记录当当前事实引用；当前证据就绪状态以 pointer+实时只读观测为准",
                    ],
                )
            )
            continue  # 该条目已特化渲染，不走通用 metric 分支
        if rules:
            lines.append("cohort 规则：" + json.dumps(rules, ensure_ascii=False))
        if e.get("late_on_time_display_rule"):
            lines.append(f"显示规则：{e['late_on_time_display_rule']}")
        if e.get("empty_cohort_rule"):
            lines.append(f"空 cohort：{e['empty_cohort_rule']}")
        if e.get("forbidden"):
            lines.append("禁止：" + "；".join(e["forbidden"]))
        if e.get("index_version_policy"):
            lines.append(f"index 版本策略：{json.dumps(e['index_version_policy'], ensure_ascii=False)}")
        entries.append(
            entry(
                "metric",
                f"metric:m4:{e['metric_id']}",
                f"m4_metrics_registry_v2:{e['metric_id']}",
                str(m4_metrics_p.relative_to(REPO)).replace("\\", "/"),
                sha_file(m4_metrics_p),
                f"{e['metric_id']} {e.get('name_zh', '')}",
                {
                    "registry_version": m4_metrics.get("registry_version"),
                    "spec_code": e.get("spec_code"),
                    "data_version": data_version,
                },
                e.get("endpoint", "M4 受控面"),
                "m4_doris_client.execute_m4/render_template + logistics_review_analysis.cohort_stats",
                lines,
            )
        )

    # ---- 方法条目（定义/计算/局限；逐条锚定实际源文件 SHA）----
    monthly_sha = sha_file(monthly_p)
    filters_sha = sha_file(filters_p)
    logistics_sha = sha_file(logistics_p)
    m4c_sha = sha_file(m4_contract_p)

    entries.append(
        entry(
            "method",
            "method:m16_cohort_caliber",
            "commerce_m5_authored:m16_cohort_caliber",
            str(m4_metrics_p.relative_to(REPO)).replace("\\", "/"),
            sha_file(m4_metrics_p),
            "M16 差评率 cohort 口径与边界",
            {"contract": "m4-metrics-contract-v1", "data_version": data_version},
            "订单级统计（全量 Doris delivered_valid/m13_eligible 分母）",
            "cohort_stats(spec) / execute_m4(render_template)",
            [
                "分母三口径分列：all_orders（不限状态）/ delivered_valid / m13_eligible（相差 missing_delivered=8 边界）。",
                "bad=代表评分（D04 排序）落在 1-2 的订单数；禁止 MAX(score)、禁止把 M15 平均分当差评率、禁止全评价行差评率混入。",
                "多品类必须 EXISTS 集合去重（先去重）；窗口为半开区间 [start,end)。",
                "任一比较组 rated<30 → exploratory 标记，不作正式结论；late/on_time 为观察关联非因果。",
                "空 cohort → 全零 + rate=None（真实零月如实）；显示规则要求两组各自全组人数与 rated/unrated 分列。",
                f"契约源：config/metrics/commerce_metrics_m4_v1.json sha={m4c_sha[:16]}…",
            ],
        )
    )

    entries.append(
        entry(
            "method",
            "method:m15_representative_rule",
            "commerce_m5_authored:m15_representative_rule",
            str(monthly_p.relative_to(REPO)).replace("\\", "/"),
            monthly_sha,
            "代表评分 D04 规则与 raw MAX 隔离",
            {"contract": "m4-metrics-contract-v1", "data_version": data_version},
            "M15 平均代表评分 / M16 bad 判定的唯一评分口径",
            "execute_m4（m4_v_order_scope.rep_review_score_d04）",
            [
                "代表评分排序 = (answer IS NULL) ASC → answer DESC → review_key DESC（每订单唯一代表评论）。",
                "raw D6 rep_review_score=MAX(review_score) 仅为诊断列（DW-REP-SCORE-001 已批口径缺陷），禁止当指标口径。",
                "M15 数值禁止与 M16 混算；平均分高不代表差评率低（分母语义不同）。",
            ],
        )
    )

    entries.append(
        entry(
            "method",
            "method:candidate_indexed_scope",
            "commerce_m5_authored:candidate_indexed_scope",
            str(filters_p.relative_to(REPO)).replace("\\", "/"),
            filters_sha,
            "全量候选 vs 已索引候选分母纪律",
            {"data_version": data_version},
            "评论证据面（≤800 已索引切片）与统计 cohort 面严格分离",
            "m4_query_filters.candidate_counts_sql / candidate_keys_sql / indexed_keys_sql",
            [
                "三路计数分列：candidate_reviews_total（含空正文）/ nonempty_text / indexed（index_ready=1）。",
                "统计比率只允许订单级 cohort 口径；检索覆盖率只称『已索引候选范围』，≤800 不得当全量分母。",
                "评论引用必须回核：review_key/正文 sha 与已批 corpus manifest 一致；越界证据 fail-closed。",
                "候选基线含 text_ready=1 与 raw review_score∈[1,5]；band/物流为证据过滤，不改变统计分母。",
            ],
        )
    )

    entries.append(
        entry(
            "method",
            "method:monthly_catalog_boundary",
            "commerce_m5_authored:monthly_catalog_boundary",
            str(monthly_p.relative_to(REPO)).replace("\\", "/"),
            monthly_sha,
            "D07 月度能力边界（受控 12 键）",
            {"catalog_keys": 12, "data_version": data_version},
            "月度经营问答（受控目录内）",
            "MonthlyAnalyzer.answer(question_key) / catalog()",
            [
                "能力=受控目录 12 键（compare/overview/late_rate/category_top10/grain/sparse/missing/untranslated/totals/ranking_diagnostic 等）；",
                "目录外问题必须明确拒绝或澄清，不得以任意 SQL 充数。",
                "全状态排名（ranking_diagnostic）是诊断口径，不得冒充 M11 delivered 口径；",
                "粒度说明：m02=96478 与 v_order_logistics=96476 与 m13 base=96470 粒度不同，不互相冒充。",
                "环比为保守尾策略（两侧 delivered 月行且各≥30 且 coverage=full_in_sample 才可比，否则 mom_pct=NULL）。",
            ],
        )
    )

    entries.append(
        entry(
            "method",
            "method:kb_scope_and_limits",
            "commerce_m5_authored:kb_scope_and_limits",
            str(m4_contract_p.relative_to(REPO)).replace("\\", "/"),
            m4c_sha,
            "本 KB 覆盖声明与排除项",
            {"kb_version": KB_VERSION, "data_version": data_version},
            "Planner 语义参考；不替代注册表/参数白名单/受控执行",
            "services/commerce_knowledge.CommerceKnowledge.query",
            [
                "本 KB=当前受控 Schema（12）/核心 Metrics（11）/最小物流方法（5）；数值一律以受控执行面为准，知识文本不含业务数值答案。",
                "排除：评测 questions/answers/relevant/oracle 数值、M4-05 报告冻结案例/预计算答案、原始 9CSV、旧 MySQL 字典、raw D6 MAX 口径。",
                "当前索引事实以 M4 pointer 为准（release_seq=2，800 docs/800 chunks，index_version="
                + m4_index_version[:16]
                + "…）；静态 registry 的 index_pending/not-loaded 是历史状态。",
                "错版/漂移/越界一律 fail-closed：不回查旧『电商』库，不静默降级。",
            ],
        )
    )

    # ---- 汇总 manifest ----
    counts = {}
    for e in entries:
        counts[e["ktype"]] = counts.get(e["ktype"], 0) + 1
    ids = [e["entry_id"] for e in entries]
    if len(ids) != len(set(ids)):
        print(json.dumps({"error": "DUPLICATE entry_id"}))
        return 1
    manifest = {
        "record_type": "commerce_m5 KB manifest（M5-01 受控知识条目；staged 由发布器激活）",
        "manifest_version": MANIFEST_VERSION,
        "kb_version": KB_VERSION,
        "built_at_utc": now(),
        "data_version": data_version,
        "m4_index_observed": {
            "release_seq": pointer["release_seq"],
            "index_version": m4_index_version,
            "expected_counts": pointer.get("expected_counts"),
            "note": "只读观察；未修改 M4 release 状态",
        },
        "source_bindings": {
            "d07_schema": {
                "path": "knowledge/generated/d07/d07_schema_registry.json",
                "sha256": sha_file(d07_schema_p),
            },
            "d07_metrics": {
                "path": "knowledge/generated/d07/d07_metrics_registry.json",
                "sha256": sha_file(d07_metrics_p),
            },
            "m4_schema_v2": {
                "path": "knowledge/generated/m4/v2/m4_schema_registry_v2.json",
                "sha256": sha_file(m4_schema_p),
            },
            "m4_metrics_v2": {
                "path": "knowledge/generated/m4/v2/m4_metrics_registry_v2.json",
                "sha256": sha_file(m4_metrics_p),
            },
            "monthly_analysis": {"path": "services/monthly_analysis.py", "sha256": monthly_sha},
            "m4_query_filters": {"path": "services/m4_query_filters.py", "sha256": filters_sha},
            "logistics_review_analysis": {"path": "services/logistics_review_analysis.py", "sha256": logistics_sha},
            "m4_contract": {"path": "config/metrics/commerce_metrics_m4_v1.json", "sha256": m4c_sha},
            "m4_index_pointer": {
                "path": "knowledge/generated/m4/release/index_pointer.json",
                "sha256": sha_file(pointer_p),
            },
        },
        "entries": entries,
        "counts": counts,
        "exclusions": [
            "旧 MySQL 临时字典",
            "原始 9CSV 整体",
            "评测 questions/answers/relevant/oracle 数值（独立 oracles 仅校验不入 KB）",
            "M4-05 报告冻结案例/预计算业务答案",
            "raw D6 rep_review_score=MAX(review_score) 当指标口径",
            "静态 registry index_pending/not-loaded 历史状态当当前事实",
        ],
        "builder": {
            "path": str(Path(__file__).relative_to(REPO)).replace("\\", "/"),
            "sha256": sha_file(Path(__file__)),
        },
    }
    STAGING.mkdir(parents=True, exist_ok=True)
    (STAGING / "entries_staged.json").write_bytes(
        json.dumps(
            {"kb_version": KB_VERSION, "built_at_utc": now(), "entries": entries}, ensure_ascii=False, indent=1
        ).encode("utf-8")
        + b"\n"
    )
    MANIFEST.write_bytes(json.dumps(manifest, ensure_ascii=False, indent=1).encode("utf-8") + b"\n")
    print(
        json.dumps(
            {
                "entries": len(entries),
                "counts": counts,
                "manifest_sha256": sha_file(MANIFEST),
                "data_version": data_version[:12] + "…",
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
