"""KB514C — 离线 candidate 定稿器（新文件）：把已签 KB514A 49 draft 原件**复制**为新 candidate（不改原件），完成内容转换。

输出（仅 candidate 写域）：knowledge/generated/commerce_kb_514/bundles/commerce-kb-514-v1/candidate/
  entry_manifest.json / entries.json / chunks.json / entry_decisions.json / provenance.json

转换规则（全部可核、不伪造）：
  1. chunk 头转为已签产品 parse_header 格式：'[commerce_kb] entry_id=… | ktype=… | kb_version=… | content_sha256=…'；
     正文严格保持对应 entry.body 字节（content_sha256 = sha256("\\n".join(body_lines))，与已签旧构建器约定一致）。
  2. 旧 28 条逐 ID 完整去向（pending=0，每条有替代证据）：
     - REUSE_EXACT 11（已签分类）：3 条 method **逐字节复用**正文（sha256 与旧 content_sha256 相等）；7 条 metric 被新 M-doc 替代（语义重建，
       不虚称正文复用）；schema:d07:ads_v_sales_overview **退役**（514 无该物理 view；旧正文声称的 endpoint 不可用，不发布失真）。
     - REGENERATE 14：8 条旧 schema → 现有 26 schema 文档逐 ID 映射 / 5 条缺失 D07 view → 『旧逻辑面→514 受控函数/实际表』说明文档
       （明说旧 endpoint 不可用、无新增 view）；metric:m4:m4_review_evidence_readiness 与 method:monthly_catalog_boundary / kb_scope_and_limits
       按当前真实实现**再生**（pointer/provider/registry20/默认聊天 8/20/6 类未齐/800 子集/G4 pending/无 RFM-Cohort-ABC）。
     - LEGACY_ONLY 3：保留旧命名空间，不迁入。
  3. 20 metric 唯一（M01..M20，M07=取消率，M10/M11/M18/M19 语义保持）；counts 按实际覆盖产出，不拍脑袋。
  4. 确定性：同输入 → entries/chunks/decisions/provenance 字节 SHA 相同；generation 单列且不入内容 hash。
  5. 安全拒：自由路径/路径穿越、重复 entry_id、坏/旧头、body 漂移、跨 ktype、未解决去向、源 SHA 漂移。
candidate 状态：publish_ready=true（离线内容可送审）、released=false（未发布）、dataset_id=None（真实 ID 由 publish 的 ensure_dataset 产出）。
无 root approval（真实 approval 只能由 root 签发；本工具不写 approvals/）。

运行：.venv\\Scripts\\python.exe -B -X utf8 scripts\\knowledge\\kb514_finalize_candidate.py [--check] [--out <candidate 子路径>]
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

KB_VERSION = "commerce-kb-514-v1"
HEADER_TAG = "[commerce_kb]"
MANIFEST_VERSION = "commerce-kb-514-manifest-v1"
DRAFT = "knowledge/generated/commerce_kb_514/bundles/commerce-kb-514-v1/draft"
CANDIDATE_PREFIX = "knowledge/generated/commerce_kb_514/bundles/commerce-kb-514-v1/candidate"
OLD_MANIFEST = "knowledge/generated/commerce_m5/kb_manifest.json"
OLD_MANIFEST_SHA = "6fc93719e881b5d137a0ecf840ad28d2fd0afd3cb72c51e505914312bad50ab7"
DRAFT_WITNESS = {  # KB514B revision2 scope 所签 49 draft 字节
    "entries.json": "791c021733040676c50233c68ed799c9e0318d8583bfa5fe9449d09c08d764c6",
    "chunks.json": "c496306e3f1efb9ade95049da596152525c6cf6b615c79a12dc86512a619feab",
    "entry_decisions.json": "1d19c968c443c827ac16434a08f4edf7860486c0f68df73b954299e7d4f90540",
    "entry_manifest.json": "9c28cb9f0bacb1a93825b9f41cefbe46ebc14b87a05b6fdf94f883b3ca026965",
    "provenance.json": "79175d809c499d3fc2daab918fe47dd5940aa574d3e165efbbcf2c9b03f07874",
}
M4_POINTER = "knowledge/generated/m4/release/index_pointer.json"
M4_POINTER_SHA = "1dd2efcd2bcba47293c0b4ed420a7903ab7cc7f727c7e1235705b13913c284f1"
M4_BINDING = "knowledge/generated/m4/release/binding/index__b80e9cc0.binding.json"
M4_BINDING_SHA = "57ab2c07305f604a5bc7bfdbe92cdaef7a7423e898e32353b0b1c3b1158d3b73"
REGISTRY = "config/metrics/commerce_metric_registry20_v1.json"
REGISTRY_SHA = "c5828d11e498d56bd114b0ae9bbe70058030e39a71a500685866a927e12a7e8b"
SNAPSHOT = "Temp/kb514_author/KB514A/schema_514_snapshot.json"
SNAPSHOT_SHA = "4aabc0061d97cb29149d8a5f33325f0f1c0c8931b2abb3b043f86da86eaf5400"
KTYPES = ("schema", "metric", "method")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
ENTRY_ID_RE = re.compile(r"^(metric|schema|method):[a-z0-9_]+(?::[a-z0-9_]+)*$")
CODES = [f"M{i:02d}" for i in range(1, 21)]


class FinalizeRefused(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:400])
        self.code, self.detail = code, detail


def _sha_b(b):
    return hashlib.sha256(b).hexdigest()


def _sha_t(s):
    return hashlib.sha256((s or "").encode("utf-8")).hexdigest()


def _canon(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _read_pinned(repo: Path, rel: str, sha: str) -> dict:
    p = (repo / rel).resolve()
    if not str(p).startswith(str(repo.resolve())):
        raise FinalizeRefused("PATH_ESCAPE", rel)
    if not p.is_file():
        raise FinalizeRefused("SOURCE_MISSING", rel)
    got = _sha_b(p.read_bytes())
    if got != sha:
        raise FinalizeRefused("SOURCE_SHA_DRIFT", f"{rel} {got[:12]}… != {sha[:12]}…")
    return json.loads(p.read_text(encoding="utf-8-sig"))


def _out_path(repo: Path, out: str) -> Path:
    base = (repo / CANDIDATE_PREFIX).resolve()
    p = (Path(out) if Path(out).is_absolute() else (repo / out)).resolve()
    if not (p == base or str(p).startswith(str(base) + "\\") or str(p).startswith(str(base) + "/")):
        raise FinalizeRefused("OUT_OF_WRITE_SCOPE", str(p))
    return p


def format_header(entry: dict) -> str:
    return (
        f"{HEADER_TAG} entry_id={entry['entry_id']} | ktype={entry['ktype']}"
        f" | kb_version={KB_VERSION} | content_sha256={entry['content_sha256']}"
    )


def _entry(entry_id: str, ktype: str, title: str, lines: list[str], **meta) -> dict:
    if not ENTRY_ID_RE.fullmatch(entry_id):
        raise FinalizeRefused("ENTRY_ID_INVALID", entry_id)
    body = "\n".join([ln for ln in lines if ln is not None])
    return {
        "entry_id": entry_id,
        "ktype": ktype,
        "title": title,
        "body_lines": [ln for ln in lines if ln is not None],
        "body": body,
        "content_sha256": _sha_t(body),
        **meta,
    }


# ------------------------------------------------------------------ 再生文档（按当前真实实现；全部引用磁盘已签事实）


def _regenerated(ip: dict, bind: dict, reg: dict, snapshot: dict) -> list[dict]:
    groups = {m["code"]: m["groups_allowed"] for m in reg["metrics"]}
    wins = sorted({m["window_contract"] for m in reg["metrics"]})
    readiness = _entry(
        "metric:kb514:review_evidence_readiness",
        "metric",
        "评论证据就绪状态（当前实现，按 M4 pointer 与 provider）",
        [
            f"{HEADER_TAG} metric:kb514:review_evidence_readiness",
            "当前索引事实（source=knowledge/generated/m4/release/index_pointer.json sha256={}）：release_seq={}、state={}、index_version={}".format(
                M4_POINTER_SHA, ip["release_seq"], ip["state"], ip["index_version"]
            ),
            "expected_counts={}（source=binding/index__b80e9cc0.binding.json sha256={}；doc_count={}、chunk_count={}、dataset={}）".format(
                json.dumps(ip["expected_counts"]),
                M4_BINDING_SHA,
                bind["doc_count"],
                bind["chunk_count"],
                bind["ragflow_dataset_id"],
            ),
            "provider 实测（KB514A review_evidence_514，800 manifest 键）：index_ready=800、text_ready=800；sanitized sha 与 manifest 800/800 相等；仅这 800 键，不外推未索引全量。",
            "三版本列 text_data_version / sanitized_version / index_dataset_id 来自 legacy commerce_dw.m4_v_review_evidence_v2（LEGACY_ONLY，已钉索引）——非 514 原生。",
            "候选视图 m4_v_review_evidence 的索引/文本列在 DB 内解析到主库已钉元数据表（外部依赖）。",
            "应用只读凭据 G4：按当前应用指针事实仍 pending（已有账号未最终签）；本条不声称应用侧可检索。",
            "历史『NOT READY/空表』记录为旧时点状态，不得当当前事实引用。",
        ],
        replaces="metric:m4:m4_review_evidence_readiness",
        evidence=[
            "m4 index_pointer sha256=" + M4_POINTER_SHA,
            "binding sha256=" + M4_BINDING_SHA,
            "KB514A provider 800 实测",
        ],
    )
    scope = _entry(
        "method:kb514:kb_scope_and_limits",
        "method",
        "KB 范围与限制（当前实现）",
        [
            f"{HEADER_TAG} method:kb514:kb_scope_and_limits",
            "本 candidate=候选 514 schema（26 对象）/ 20 注册指标 / 方法；数值一律以受控执行面（query20 → core8_cand_adapter / engine_v4 / m19_query）为准，知识文本不含业务数值答案。",
            "统一只读面=registry20 注册 20 指标（MC-07C 已签）；≠ 默认聊天入口：default_chat20 仍 8/20。",
            "六类知识覆盖未齐（当前仅 schema/metric/method 三类；其余类型未实现，不得宣称可执行）。",
            "评论证据索引=800 条子集（已钉 b80e9cc0…），不是全量评论；三个版本列依赖 legacy v2 视图。",
            "应用只读凭据 G4 按当前应用指针事实 pending；已有账号未最终签。",
            "未实现的分析能力（RFM / Cohort / ABC 等）不得宣称可执行。",
            "排除：评测 questions/answers/relevant/oracle 数值、预计算答案、原始 9CSV、raw D6 MAX 口径。",
            "错版/漂移/越界一律 fail-closed：不回查旧 commerce_m5 KB，不静默降级。",
        ],
        replaces="method:kb_scope_and_limits",
        evidence=["registry20 sha256=" + REGISTRY_SHA, "MC-07C root adoption 9e099678…"],
    )
    catalog = _entry(
        "method:kb514:query_catalog_boundary",
        "method",
        "受控查询目录边界（当前实现：registry20）",
        [
            f"{HEADER_TAG} method:kb514:query_catalog_boundary",
            "受控目录=registry20 注册的 20 个指标 code（M01..M20）；目录外指标必须明确拒绝或澄清，不得以任意 SQL 充数。",
            f"合法 group：{json.dumps(groups, ensure_ascii=False)}",
            "窗口契约：{}".format("；".join(wins)),
            "只读参数：M05/M18 status_scope、M06 freight_caliber、M12 duration_caliber、M20 text_caliber、M11 category（仅筛行不缩分母）、M19 measure/theme/source（source 仅 rules_v2）。",
            "M10 为环比比值守恒尾策略：两侧 delivered 月行各≥30 且 coverage=full_in_sample 才可比，否则 mom_pct=NULL；不可跳过缺月。",
            "全状态排名属诊断口径，不得冒充 M11 delivered 口径；不同粒度计数不互相冒充。",
            "旧『受控目录 12 键』为 commerce_m5 时代口径，已被 registry20 取代。",
        ],
        replaces="method:monthly_catalog_boundary",
        evidence=["registry20 sha256=" + REGISTRY_SHA],
    )
    d07 = _entry(
        "schema:kb514:legacy_d07_endpoint_mapping",
        "schema",
        "旧 D07 逻辑面 → 514 受控函数/实际表（无新增 view）",
        [
            f"{HEADER_TAG} schema:kb514:legacy_d07_endpoint_mapping",
            "以下旧 commerce_dw D07 视图在候选 514 库**不存在**，本批不新增任何 view/DDL；旧 endpoint 不可用。",
            "ads_v_sales_overview（旧 endpoint_m04_m10_follow）→ 退役：M04 经 core8_cand_adapter.query_core8('M04')，M10 经 query_core8('M10')（月序列+基期）。",
            "ads_v_category_monthly_d07 → 替代：M11 经 query_core8('M11', category=…)（delivered 桥表；分母=同月全品类金额，不缩分母）。",
            "ads_v_category_ranking（诊断口径）→ 替代：M11 月×类别行集（query_core8('M11')），不得冒充 delivered 口径。",
            "dws_sales_monthly → 替代：dwd_fact_order + dwd_fact_order_item（候选库实际表）经 M01/M03 查询。",
            "dws_logistics_monthly → 替代：dwd_fact_order 的 delivered/estimated 列经 M13/M14 查询。",
            "v_order_logistics → 替代：dwd_fact_order（delivered 与日期列）经 core8_cand_adapter 窗口过滤。",
            f"实际表列清单见 schema:dwd514:dwd_fact_order / dwd_fact_order_item（DESCRIBE 快照 sha256={SNAPSHOT_SHA}）。",
        ],
        replaces=[
            "schema:d07:ads_v_sales_overview",
            "schema:d07:ads_v_category_monthly_d07",
            "schema:d07:ads_v_category_ranking",
            "schema:d07:dws_sales_monthly",
            "schema:d07:dws_logistics_monthly",
            "schema:d07:v_order_logistics",
        ],
        evidence=["schema snapshot sha256=" + SNAPSHOT_SHA, "registry20 sha256=" + REGISTRY_SHA],
    )
    return [readiness, scope, catalog, d07]


# ------------------------------------------------------------------ 旧 28 → 逐 ID 去向

OLD_SCHEMA_TO_CANDIDATE = {
    "schema:m4:m4_v_category_member": "schema:cand514:m4_v_category_member",
    "schema:m4:m4_v_order_scope": "schema:cand514:m4_v_order_scope",
    "schema:m4:m4_v_review_evidence": "schema:cand514:m4_v_review_evidence",
}
OLD_METRIC_TO_NEW = {
    "metric:d07:m01_goods_revenue_delivered_brl": "metric:expansion:m01_monthly_goods_revenue_delivered_brl",
    "metric:d07:m01_monthly_goods_revenue_delivered_brl": "metric:expansion:m01_monthly_goods_revenue_delivered_brl",
    "metric:d07:m02_valid_delivered_orders": "metric:expansion:m02_valid_delivered_orders",
    "metric:d07:m04_avg_order_value_delivered_brl": "metric:expansion:m04_avg_order_value_delivered_brl",
    "metric:d07:m10_sales_mom_pct_goods_revenue": "metric:expansion:m10_sales_mom_pct_goods_revenue",
    "metric:d07:m11_category_sales_contribution": "metric:expansion:m11_category_sales_contribution",
    "metric:d07:m13_delivery_late_rate_naturaldays": "metric:expansion:m13_delivery_late_rate_naturaldays",
    "metric:m4:m13_delivery_late_rate_naturaldays": "metric:expansion:m13_delivery_late_rate_naturaldays",  # 旧 M4 侧重复条目 → 同一 M13 新 doc
    "metric:m4:m15_avg_representative_review_score": "metric:expansion:m15_avg_representative_review_score",
    "metric:m4:m16_order_bad_review_rate": "metric:expansion:m16_order_bad_review_rate",
}
OLD_METHOD_REUSE = {
    "method:m16_cohort_caliber": "method:kb514:m16_cohort_caliber",
    "method:m15_representative_rule": "method:kb514:m15_representative_rule",
    "method:candidate_indexed_scope": "method:kb514:candidate_indexed_scope",
}
OLD_D07_TO_MAPPING = {
    "schema:d07:ads_v_sales_overview",
    "schema:d07:ads_v_category_monthly_d07",
    "schema:d07:ads_v_category_ranking",
    "schema:d07:dws_sales_monthly",
    "schema:d07:dws_logistics_monthly",
    "schema:d07:v_order_logistics",
}
REGENERATED_OLD = {
    "metric:m4:m4_review_evidence_readiness": "metric:kb514:review_evidence_readiness",
    "method:kb_scope_and_limits": "method:kb514:kb_scope_and_limits",
    "method:monthly_catalog_boundary": "method:kb514:query_catalog_boundary",
}


def _decide(old: dict, draft_dec: dict, by_id: dict, reuse_verified: dict) -> dict:
    signed = {r["old_entry_id"]: r["signed_disposition"] for r in draft_dec["old_entries"]}
    rows = []
    for e in old["entries"]:
        eid = e["entry_id"]
        d = signed[eid]
        row = {
            "old_entry_id": eid,
            "ktype": e["ktype"],
            "signed_disposition": d,
            "old_content_sha256": e["content_sha256"],
            "old_source_path": e["source_path"],
            "old_source_sha256": e["source_sha256"],
        }
        if eid in OLD_METHOD_REUSE:
            row.update(
                decision="REUSED_BODY_BYTE_EXACT",
                new_entry_id=OLD_METHOD_REUSE[eid],
                evidence=f"sha256('\\n'.join(body_lines)) == 旧 content_sha256（{reuse_verified[eid]}）",
            )
        elif eid in OLD_METRIC_TO_NEW:
            row.update(
                decision="SUPERSEDED_BY_NEW_METRIC_DOC",
                new_entry_id=OLD_METRIC_TO_NEW[eid],
                evidence="语义重建为新 M-doc（registry20/query20 已签）；不虚称正文逐字复用",
            )
        elif eid in OLD_SCHEMA_TO_CANDIDATE:
            row.update(
                decision="MAPPED_TO_CANDIDATE_SCHEMA_DOC",
                new_entry_id=OLD_SCHEMA_TO_CANDIDATE[eid],
                evidence="候选库受控视图 DESCRIBE 快照 sha256=" + SNAPSHOT_SHA,
            )
        elif eid in OLD_D07_TO_MAPPING:
            row.update(
                decision="RETIRED_ENDPOINT_MAPPING_DOC"
                if eid == "schema:d07:ads_v_sales_overview"
                else "MAPPED_LEGACY_ENDPOINT_DOC",
                new_entry_id="schema:kb514:legacy_d07_endpoint_mapping",
                evidence="514 无该物理 view；旧 endpoint 不可用；不新增 view/DDL（替代函数/表见文档）",
            )
        elif eid in REGENERATED_OLD:
            row.update(
                decision="REGENERATED_FROM_CURRENT_IMPLEMENTATION",
                new_entry_id=REGENERATED_OLD[eid],
                evidence="按当前真实实现再生（pointer/provider/registry20）",
            )
        else:
            row.update(
                decision="LEGACY_ONLY_STAY_OLD",
                new_entry_id=None,
                evidence="仅对旧 b1bc/已钉索引版成立；保留旧命名空间，不迁入",
            )
        rows.append(row)
    pending = [r["old_entry_id"] for r in rows if r["decision"] == "REGENERATE_PENDING_IN_LATER_BATCH"]
    if pending:
        raise FinalizeRefused("UNRESOLVED_OLD_ENTRY", str(pending))
    # 已签 LEGACY_ONLY 恰 3 条；任何已签 REGENERATE/REUSE_EXACT 被错判为 LEGACY_ONLY 即拒（不靠改名/删除凑 pending=0）
    wrong_legacy = [
        r["old_entry_id"]
        for r in rows
        if r["decision"] == "LEGACY_ONLY_STAY_OLD" and r["signed_disposition"] != "LEGACY_ONLY"
    ]
    if wrong_legacy:
        raise FinalizeRefused("LEGACY_MISCLASSIFIED", f"{wrong_legacy} 已签非 LEGACY_ONLY，必须有真实去向")
    if sum(1 for r in rows if r["decision"] == "LEGACY_ONLY_STAY_OLD") != 3:
        raise FinalizeRefused("LEGACY_COUNT_MISMATCH", "LEGACY_ONLY 必须恰 3 条（已签）")
    return {
        "old_entries": rows,
        "old_total": len(rows),
        "old_pending": 0,
        "signed_classification_counts": {
            k: sum(1 for r in rows if r["signed_disposition"] == k)
            for k in ("REUSE_EXACT", "REGENERATE", "LEGACY_ONLY")
        },
        "byte_reuse_actual": sum(1 for r in rows if r["decision"] == "REUSED_BODY_BYTE_EXACT"),
        "decision_counts": {
            k: sum(1 for r in rows if r["decision"] == k) for k in sorted({r["decision"] for r in rows})
        },
        "note": (
            "signed_classification_counts 为已签分类统计（REUSE_EXACT=11），不等于字节复用数；"
            f"byte_reuse_actual={sum(1 for r in rows if r['decision'] == 'REUSED_BODY_BYTE_EXACT')} 为真实逐字节复用"
        ),
    }


# ------------------------------------------------------------------ main


def build(repo: Path = REPO, out: str = CANDIDATE_PREFIX, check_only: bool = False) -> dict:
    draft = {n: _read_pinned(repo, f"{DRAFT}/{n}", s) for n, s in DRAFT_WITNESS.items()}
    old = _read_pinned(repo, OLD_MANIFEST, OLD_MANIFEST_SHA)
    ip = _read_pinned(repo, M4_POINTER, M4_POINTER_SHA)
    bind = _read_pinned(repo, M4_BINDING, M4_BINDING_SHA)
    reg = _read_pinned(repo, REGISTRY, REGISTRY_SHA)
    snapshot = _read_pinned(repo, SNAPSHOT, SNAPSHOT_SHA)
    if draft["entry_manifest.json"].get("kb_version") != KB_VERSION:
        raise FinalizeRefused("KB_VERSION_MISMATCH")
    entries = list(draft["entries.json"])
    codes = sorted(e["code"] for e in entries if e["ktype"] == "metric")
    if codes != CODES:
        raise FinalizeRefused("METRIC_DOCS_NOT_20_UNIQUE", str(codes))
    ids = [e["entry_id"] for e in entries]
    if len(ids) != len(set(ids)):
        raise FinalizeRefused("DUPLICATE_ENTRY_ID")
    for e in entries:  # 草稿 body 字节/hash 必须自洽（原 49 可追 body）
        if _sha_t(e["body"]) != e["content_sha256"]:
            raise FinalizeRefused("BODY_SHA_MISMATCH", e["entry_id"])
    by_id = {e["entry_id"]: e for e in entries}
    # 复用 3 method：draft 已携带 method:kb514:*（KB514A 按旧正文生成）→ 此处**核验**其字节等于已签旧 content_sha256；
    # 若 draft 缺失则从旧 manifest 原字节补建（sha 必须等于已签旧值）。
    reuse_verified = {}
    for old_eid, new_eid in OLD_METHOD_REUSE.items():
        oe = next(x for x in old["entries"] if x["entry_id"] == old_eid)
        if new_eid in by_id:
            ne = by_id[new_eid]
            if ne["body"] != "\n".join(oe["body_lines"]) or ne["content_sha256"] != oe["content_sha256"]:
                raise FinalizeRefused("REUSED_BODY_SHA_MISMATCH", f"{old_eid}: draft 正文 != 旧已签字节")
        else:
            ne = _entry(
                new_eid,
                "method",
                oe["title"],
                list(oe["body_lines"]),
                reused_from=old_eid,
                reused_content_sha256=oe["content_sha256"],
                reused_source_path=oe["source_path"],
                reused_source_sha256=oe["source_sha256"],
                usage_boundary="仅作方法论参考；分析能力未在 514 实现时不得宣称可执行",
            )
            if ne["content_sha256"] != oe["content_sha256"]:
                raise FinalizeRefused("REUSED_BODY_SHA_MISMATCH", old_eid)
            entries.append(ne)
            by_id[new_eid] = ne
        reuse_verified[old_eid] = ne["content_sha256"][:16]
    entries += _regenerated(ip, bind, reg, snapshot)
    by_id = {e["entry_id"]: e for e in entries}
    if len(by_id) != len(entries):
        raise FinalizeRefused("DUPLICATE_ENTRY_ID")
    for e in entries:
        if e["ktype"] not in KTYPES or not HEX64_RE.fullmatch(e["content_sha256"]):
            raise FinalizeRefused("ENTRY_SHAPE_INVALID", e["entry_id"])
    decisions = _decide(old, draft["entry_decisions.json"], by_id, reuse_verified)
    for r in decisions["old_entries"]:  # 每条去向的 new_entry_id 必须真实存在
        if r["new_entry_id"] and r["new_entry_id"] not in by_id:
            raise FinalizeRefused("DECISION_TARGET_MISSING", r["old_entry_id"])
    chunks = [
        {
            "entry_id": e["entry_id"],
            "ktype": e["ktype"],
            "kb_version": KB_VERSION,
            "content_sha256": e["content_sha256"],
            "content": format_header(e) + "\n" + e["body"],
        }
        for e in entries
    ]
    cb = {c["entry_id"]: c for c in chunks}
    for e in entries:  # 头/正文/ktype 自洽（跨 type 拒）
        first, _, body = cb[e["entry_id"]]["content"].partition("\n")
        if (
            first != format_header(e)
            or body != e["body"]
            or _sha_t(body) != e["content_sha256"]
            or cb[e["entry_id"]]["ktype"] != e["ktype"]
        ):
            raise FinalizeRefused("CHUNK_VERIFY_FAILED", e["entry_id"])
    counts = {
        "metric": sum(1 for e in entries if e["ktype"] == "metric"),
        "schema": sum(1 for e in entries if e["ktype"] == "schema"),
        "method": sum(1 for e in entries if e["ktype"] == "method"),
        "total": len(entries),
    }
    prov = dict(draft["provenance.json"])
    prov.update(
        candidate_source={"draft_files": DRAFT_WITNESS, "copied_not_modified": True},
        old_manifest={"path": OLD_MANIFEST, "sha256": OLD_MANIFEST_SHA},
        regenerated_evidence={
            "m4_index_pointer": {"path": M4_POINTER, "sha256": M4_POINTER_SHA},
            "m4_binding": {"path": M4_BINDING, "sha256": M4_BINDING_SHA},
            "registry20": {"path": REGISTRY, "sha256": REGISTRY_SHA},
            "schema_snapshot": {"path": SNAPSHOT, "sha256": SNAPSHOT_SHA},
        },
        boundaries={
            "default_chat20": "8/20",
            "six_types_complete": False,
            "index800_subset_only": True,
            "g4": "pending（按当前应用指针事实；已有账号未最终签）",
            "rfm_cohort_abc_implemented": False,
        },
        describe_snapshot={"path": SNAPSHOT, "sha256": SNAPSHOT_SHA},
    )  # 相对受控路径（原 draft 为绝对路径）
    payload = {
        "manifest_version": MANIFEST_VERSION,
        "kb_version": KB_VERSION,
        "entries_sha256": _sha_t(_canon(entries)),
        "chunks_sha256": _sha_t(_canon(chunks)),
        "entry_decisions_sha256": _sha_t(_canon(decisions)),
        "provenance_sha256": _sha_t(_canon(prov)),
        "counts": counts,
        "publish_ready": True,
        "released": False,
        "dataset_id": None,
        "dataset_name": "commerce_kb_514_" + KB_VERSION,
        "dw514_parent": dict(prov["dw514_parent"]),
        "index_reference": dict(prov["index800_reference"]),
        "runtime_compatibility_approved": False,
        "local_release": False,
        "default_chat20": "8/20",
        "ready_for_independent_review": True,
        "actual_published": False,
        "knowledge_six_types_complete": False,
        "real_retrieval_verified": False,
    }
    manifest = {
        **payload,
        "manifest_content_sha256": _sha_t(_canon(payload)),
        "generation": {
            "generated_at_utc": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
            "finalizer_path": "scripts/knowledge/kb514_finalize_candidate.py",
            "finalizer_sha256": _sha_b(Path(__file__).read_bytes()),
        },
    }
    o = _out_path(repo, out)  # 写域校验先于 check_only 返回（--check 也必须验证目标路径）
    if check_only:
        return {"check_only": True, **payload, "manifest_content_sha256": manifest["manifest_content_sha256"]}
    o.mkdir(parents=True, exist_ok=True)
    for n, obj in (
        ("entries.json", entries),
        ("chunks.json", chunks),
        ("entry_decisions.json", decisions),
        ("provenance.json", prov),
        ("entry_manifest.json", manifest),
    ):
        (o / n).write_bytes(json.dumps(obj, ensure_ascii=False, indent=1).encode("utf-8") + b"\n")
    return {"out_dir": str(o), **payload, "manifest_content_sha256": manifest["manifest_content_sha256"]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--out", default=CANDIDATE_PREFIX)
    a = ap.parse_args(argv)
    try:
        r = build(out=a.out, check_only=a.check)
    except FinalizeRefused as e:
        print(json.dumps({"refused": True, "code": e.code, "detail": e.detail}, ensure_ascii=False))
        return 2
    print(
        json.dumps(
            {
                k: v
                for k, v in r.items()
                if k
                in (
                    "check_only",
                    "out_dir",
                    "counts",
                    "publish_ready",
                    "released",
                    "dataset_id",
                    "entries_sha256",
                    "manifest_content_sha256",
                )
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
