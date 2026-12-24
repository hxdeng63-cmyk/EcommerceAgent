"""KB514A — 离线知识条目构建器（draft；不发布、不 embedding、不连库、不写 release/current|gate、不改旧文件）。

输出（仅 draft 写域）：knowledge/generated/commerce_kb_514/bundles/commerce-kb-514-v1/draft/**
  entry_manifest.json   draft schema 清单（publish_ready=false / released=false）
  entries.json          全部条目（ktype=metric|schema|method；每条含 body 与 content_sha256）
  chunks.json           检索 chunk（头行 + 正文；头四重判据字段；本轮不上传）
  entry_decisions.json  原 28 条逐 ID 去向 + 20 metric 新集合与旧 11 metric doc 的逐 ID 合并/替换决定
  provenance.json       DW514 父 manifest、MC-07C registry/code/source authority、800 index_reference 绑定、来源 SHA

确定性：同输入 → entries/chunks/entry_decisions/provenance 字节 SHA 相同；generation 记录（墙钟/构建器 SHA）
单独放在 entry_manifest.generation，且被排除在 manifest content hash 之外。
安全：重复 ID、路径穿越、写域外路径、依赖缺失/SHA 漂移一律拒绝（不静默继续）。

运行：.venv\\Scripts\\python.exe -B -X utf8 scripts\\knowledge\\kb514_build_entries.py
      可选 --check（只校验不写）/ --out <dir>（仅限 draft 前缀下的隔离目录，供确定性测试）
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
for _p in (str(REPO / "services"), str(REPO / "etl"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

KB_VERSION = "commerce-kb-514-v1"
BUNDLE_DIR = "knowledge/generated/commerce_kb_514/bundles/commerce-kb-514-v1"
DRAFT_PREFIX = BUNDLE_DIR + "/draft"
MANIFEST_VERSION = "commerce-kb-514-draft-manifest-v1"
HEADER_TAG = "[commerce_kb]"
SCOPE_REL = "docs/implementation/runtime/KB514A_scope_and_ownership.json"
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
ENTRY_ID_RE = re.compile(r"^(metric|schema|method):[a-z0-9_]+(?::[a-z0-9_]+)*$")
RT = "docs/implementation/runtime/"


class BuildRefused(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:400])
        self.code, self.detail = code, detail


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _canonical(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def _read(repo: Path, rel: str, expect: str | None = None) -> tuple[dict, str]:
    p = (repo / rel).resolve()
    if not str(p).startswith(str(repo.resolve())):
        raise BuildRefused("PATH_ESCAPE", rel)
    if not p.is_file():
        raise BuildRefused("DEPENDENCY_MISSING", rel)
    got = _sha(p.read_bytes())
    if expect is not None and got != expect:
        raise BuildRefused("DEPENDENCY_SHA_DRIFT", f"{rel} got={got[:12]}… want={expect[:12]}…")
    return json.loads(p.read_text(encoding="utf-8-sig")), got


def _out_path(repo: Path, out: str | Path) -> Path:
    base = (repo / DRAFT_PREFIX).resolve()
    p = (Path(out) if Path(out).is_absolute() else (repo / out)).resolve()
    if not (p == base or str(p).startswith(str(base) + "\\") or str(p).startswith(str(base) + "/")):
        raise BuildRefused("OUT_OF_WRITE_SCOPE", str(p))
    return p


def _entry(entry_id: str, ktype: str, title: str, lines: list[str], **meta) -> dict:
    """content_sha256 = sha256("\\n".join(body_lines))，无尾换行——与已签 commerce_m5 KB 构建器（m5_build_entries.py L46）
    的约定逐字相同，使“正文按 content_sha256 原字节复用”可与已签 SHA 直接比对。"""
    if not ENTRY_ID_RE.fullmatch(entry_id):
        raise BuildRefused("ENTRY_ID_INVALID", entry_id)
    body_lines = [ln for ln in lines if ln is not None]
    body = "\n".join(body_lines)
    return {
        "entry_id": entry_id,
        "ktype": ktype,
        "title": title,
        "body_lines": body_lines,
        "body": body,
        "content_sha256": _sha(body.encode("utf-8")),
        **meta,
    }


# ------------------------------------------------------------------ metric docs (20)


def _metric_docs(reg: dict, contracts: dict, base: dict, m4: dict, adoption: dict, witnesses: dict) -> list[dict]:
    c01 = contracts["contracts"]
    bm = {m["spec_code"].split("（")[0].replace("ch7-", ""): m for m in base["metrics"]}
    sem = {}
    for code, m in c01.items():
        a = m["aggregation"]
        sem[code] = {
            "agg": a.get("function"),
            "numerator": a.get("numerator"),
            "denominator": a.get("denominator"),
            "argument": a.get("argument"),
            "distinct_key": a.get("distinct_key"),
            "population": (m.get("population") or {}).get("predicates"),
            "unit": m.get("unit"),
            "calibers": sorted((a.get("calibers") or {}).keys()),
        }
    src = {
        c: (bm.get(c) or next((x for x in m4["metrics"] if x["spec_code"] == c), {}))
        for c in ("M01", "M02", "M04", "M10", "M11", "M13", "M15", "M16")
    }
    out = []
    for m in reg["metrics"]:
        code, backend, mid = m["code"], m["backend"], m["metric_id"]
        be_path = {
            "core8_cand_adapter": "services/commerce_metric_expansion/core8_cand_adapter.py",
            "engine_v4": "services/commerce_metric_expansion/engine.py",
            "m19_query": "services/commerce_metric_expansion/m19_query.py",
        }[backend]
        be_sha = witnesses[be_path]  # scope immutable witness（core8 经 MC-07B2 rev3 签；engine/m19 经 MC-07C 签）
        mc07c = adoption["source_sha256_map"].get(be_path)
        if mc07c is not None and mc07c != be_sha:
            raise BuildRefused("BACKEND_SHA_DISAGREES_WITH_MC07C", be_path)
        callable_sig = {
            "core8_cand_adapter": "core8_cand_adapter.query_core8(metric, start, end, group, category=None, connect_fn=None)",
            "engine_v4": "engine.MetricEngine(profile='v4', connection_factory=...).query(metric_id, *, start, end, grouping, params)",
            "m19_query": "m19_query.query_m19(measure, start, end, group, theme, source, connect_fn=None)",
        }[backend]
        params = (
            "; ".join(
                "{}∈{} (default={})".format(
                    p["name"], "|".join(p["enum"]) if isinstance(p["enum"], list) else p["enum"], p.get("default")
                )
                + (" UNAVAILABLE={}".format(p["unavailable"]) if p.get("unavailable") else "")
                for p in m["params"]
            )
            or "none"
        )
        L = [
            "{} {} — {}".format(HEADER_TAG, code, m["name"]),
            f"metric_id: {mid}",
            f"backend: {backend}（已签 SHA256 {be_sha}）",
            f"callable: {callable_sig}",
            "facade: query20.query_metric(metric_code, start, end, grouping, params, connection_factory)（统一只读面；≠ 默认聊天入口）",
            "default_group: {}; groups_allowed: {}; multi_row: {}".format(
                m["default_group"], m["groups_allowed"], m["multi_row"]
            ),
            "time_attribution: {}; window: {}".format(m["time_attribution"], m["window_contract"]),
            f"params: {params}",
            "unit: {}; value_kind: {}".format(m["unit"], m["value_kind"]),
            "null_conventions: {}".format(m["null_conventions"]),
            "row_keys: %s"
            % (
                m["row_keys"] if "row_keys" in m else {k: m[k] for k in ("row_keys_theme_share", "row_keys_coverage")}
            ),  # M19 按 measure 分列
            "numeric_surface: candidate DB commerce_dw_cand_g514423729791 (parent manifest bba39105…); readonly=True",
        ]
        s = sem.get(code)
        if s:  # MC-01 v2 合同（11 个扩展指标 + M19）
            L += [
                "aggregation: {}{}{}{}".format(
                    s["agg"],
                    "; numerator=" + str(s["numerator"]) if s["numerator"] else "",
                    "; denominator=" + str(s["denominator"]) if s["denominator"] else "",
                    "; argument=" + str(s["argument"]) if s["argument"] else "",
                ),
                "population: {}".format(s["population"]),
            ]
            if s["calibers"]:
                L.append("calibers: {}".format(s["calibers"]))
        b = src.get(code)
        if b:  # core8 八指标：语义来自已签 base/M4 合同
            L += [
                "definition(base contract): {}".format(b.get("definition")),
                "grain: {}".format(b.get("grain")),
                "unit(base): {}".format(b.get("unit")),
                "source_tables(base): {}".format(b.get("source_tables")),
            ]
        if code == "M07":
            L.append(
                "TRUTH: 订单取消率 = order_status='canceled' 订单数 / 全部下单订单数（MC-01 + expansion v2）；非 state 分布。MC-07A/revision3 的 M07 行为错误原件，不作来源。"
            )
        if code == "M10":
            L += [
                "ratio: (当月 m01_monthly − 上月)/上月；上月=0→NULL；缺月→NULL（不可跳过补位）",
                "comparability-policy-v2-conservative-tail；min_orders_both_sides=30；coverage sparse/tail_coverage_unverified/full_in_sample；不可比月份 mom_pct=NULL 且 amount 保留",
                "基期 = 首月前一自然月（series_window 从 base_period_ym 起）",
            ]
        if code == "M11":
            L += [
                "分母 = 同月全品类商品金额（category 仅筛行，不缩分母）；month_total=0→share NULL",
                "UNKNOWN 仅含空品类；translated_flag: -1 UNKNOWN / 0 未译 PT / 1 已译；不存在的类别 → 空行集",
            ]
        if code == "M18":
            L += [
                "scalar 为多行（每个 payment_type 一行）：numerator_amount / denominator_amount / value；分母不随 payment_type 分组",
                "total=0→value NULL；status_scope=delivered|all_status",
            ]
        if code == "M19":
            L += [
                "机器规则信号（rules_v2 only；rules_v1/human_gold 不可用）；不是投诉率；无人工 gold",
                "theme_share 分母 = 已分类有效去重 review_key；theme 仅过滤分子不缩分母",
                "多标签非互斥：占比之和可>1；coverage 在 backend_coverage 键而非 rows；labelled=0→coverage 0.0，eligible=0→NULL",
                "物理面：commerce_dw_cand_g514423729791_m19v1.dwd_rt_rc2_0b5eedc0ffee（M19_ADOPTED_FACT_BINDING_V1 67078697…）",
            ]
        L.append("NOT deployed as a chat endpoint; readonly candidate surface only. 检索/发布未执行。")
        out.append(
            _entry(
                f"metric:expansion:{mid}",
                "metric",
                "{} {}".format(code, m["name"]),
                L,
                code=code,
                metric_id=mid,
                backend=backend,
                backend_path=be_path,
                backend_sha256=be_sha,
                groups_allowed=m["groups_allowed"],
                default_group=m["default_group"],
                unit=m["unit"],
                registry_version=reg["registry_version"],
                adoption_stage=adoption["stage"],
            )
        )
    return out


# ------------------------------------------------------------------ schema docs (fixed 514 metadata)


def _schema_docs(parent: dict, sidecar: dict, snapshot: dict | None, snap_sha: str | None) -> list[dict]:
    out = []
    for t in sorted(sidecar["tables"]):
        o = (snapshot or {}).get("objects", {}).get(t) if snapshot else None
        cols = o.get("columns") if o else None
        L = [
            f"{HEADER_TAG} schema:dwd514:{t} — 候选 DW 514 表 {t}",
            "database: {}; data_version: {}; parent_manifest_sha256: {}".format(
                parent["db"], parent["data_version"], parent["parent_manifest_sha256"]
            ),
            "ddl_plan_sha256: {} (sidecar {})".format(sidecar["plan_sha256"], sidecar["tables"][t]["sha256"]),
            "grain/keys: 见列清单（主键/分布列以 DESCRIBE Key 列为准）",
        ]
        if cols:
            L.append(
                "columns(DESCRIBE@514): "
                + "; ".join("{} {}{}".format(c["name"], c["type"], " KEY" if c.get("key") else "") for c in cols)
            )
        else:
            L.append("columns: 未在本批 DESCRIBE 快照中（需 SHOW/DESCRIBE 复核后方可引用列）")
        L.append(
            "lineage: DV-02 候选装载（source: {}）".format(sidecar["tables"][t].get("source", "candidate DDL plan"))
        )
        L.append(
            "controlled_readonly_surface: core8_cand_adapter / engine_v4 经 query20.query_metric（已签）；不直接出任意 SQL"
        )
        L.append(
            "ads/dws D07 视图（ads_v_sales_overview / ads_v_category_* / dws_*_monthly / v_order_logistics）在候选 514 库不存在：无，不以 DDL 补齐。"
        )
        out.append(
            _entry(
                f"schema:dwd514:{t}",
                "schema",
                f"候选 514 表 {t}",
                L,
                table=t,
                describe_snapshot_sha256=snap_sha,
                describe_captured=bool(cols),
            )
        )
    for v in ("m4_v_category_member", "m4_v_order_scope", "m4_v_review_evidence"):
        o = (snapshot or {}).get("objects", {}).get(v) if snapshot else None
        cols = o.get("columns") if o else None
        L = [
            f"{HEADER_TAG} schema:cand514:{v} — 候选库受控视图",
            "database: {}; data_version: {}".format(parent["db"], parent["data_version"]),
            "note: 索引/文本列在 DB 内解析到主库 commerce_dw.m4_review_index_map + m4_review_sanitized_text（外部依赖，非候选库原生）"
            if v == "m4_v_review_evidence"
            else "note: 候选自有只读投影",
        ]
        if cols:
            L.append("columns(DESCRIBE@514): " + "; ".join("{} {}".format(c["name"], c["type"]) for c in cols))
        L.append("controlled_readonly_surface: CandClient.query / review_evidence_514（新 provider，见 provenance）")
        out.append(
            _entry(f"schema:cand514:{v}", "schema", f"候选 514 视图 {v}", L, view=v, describe_snapshot_sha256=snap_sha)
        )
    return out


# ------------------------------------------------------------------ old 28 → decisions


def _old_decisions(old: dict, compat: dict, metric_docs: list[dict]) -> dict:
    disp = {r["entry_id"]: r["disposition"] for r in compat["entries"]}
    new_by_code = {d["code"]: d["entry_id"] for d in metric_docs}
    old_metric_code = {
        "metric:d07:m01_goods_revenue_delivered_brl": "M01",
        "metric:d07:m01_monthly_goods_revenue_delivered_brl": "M01",
        "metric:d07:m02_valid_delivered_orders": "M02",
        "metric:d07:m04_avg_order_value_delivered_brl": "M04",
        "metric:d07:m10_sales_mom_pct_goods_revenue": "M10",
        "metric:d07:m11_category_sales_contribution": "M11",
        "metric:d07:m13_delivery_late_rate_naturaldays": "M13",
        "metric:m4:m13_delivery_late_rate_naturaldays": "M13",
        "metric:m4:m16_order_bad_review_rate": "M16",
        "metric:m4:m15_avg_representative_review_score": "M15",
    }
    rows, carried = [], {}
    for e in old["entries"]:
        eid, d = e["entry_id"], disp[e["entry_id"]]
        row = {
            "old_entry_id": eid,
            "ktype": e["ktype"],
            "signed_disposition": d,
            "old_content_sha256": e["content_sha256"],
            "old_source_path": e["source_path"],
            "old_source_sha256": e["source_sha256"],
        }
        code = old_metric_code.get(eid)
        if d == "REUSE_EXACT":
            row["decision"] = "REUSE_BODY_REBIND_METADATA"
            carried[eid] = e
            row["new_entry_id"] = (
                ("metric:expansion:{}".format(next(m["metric_id"] for m in metric_docs if m["code"] == code)))
                if code
                else None
            )
            row["note"] = "正文按 content_sha256 原字节复用；metadata（数据版本/端点/来源绑定）必须重绑到 514"
        elif d == "REGENERATE":
            row["decision"] = "REGENERATED_BY_NEW_METRIC_DOC" if code else "REGENERATE_PENDING_IN_LATER_BATCH"
            row["new_entry_id"] = new_by_code.get(code)
            row["note"] = "正文含失真/缺陷/未核验事实；%s" % (
                "由 20 metric 新 doc 取代" if code else "schema/method 再生成不在本批 metric 范围"
            )
        else:
            row["decision"] = "LEGACY_ONLY_STAY_OLD"
            row["note"] = "仅对旧 b1bc/已钉索引版成立；留旧命名空间，不假称迁入 514"
        rows.append(row)
    merge = []
    for code in sorted(new_by_code):
        olds = [r["old_entry_id"] for r in rows if r.get("new_entry_id") == new_by_code[code]]
        merge.append(
            {
                "code": code,
                "new_entry_id": new_by_code[code],
                "replaces_or_supersedes_old": olds,
                "old_metric_doc_count": len(olds),
                "rule": f"新 doc 为唯一 M{int(code[1:]):02d} 权威；旧同名 metric doc 不并存（不假设净新增 12 或固定 37）",
            }
        )
    return {
        "old_entries": rows,
        "merge_rule": merge,
        "old_total": len(rows),
        "disposition_counts": {
            k: sum(1 for r in rows if r["signed_disposition"] == k)
            for k in ("REUSE_EXACT", "REGENERATE", "LEGACY_ONLY")
        },
        "new_metric_docs": len(metric_docs),
        "reused_body_count": len(carried),
    }


def _method_docs(old: dict, m4: dict, compat: dict) -> list[dict]:
    """只携带已签 REUSE_EXACT 的 method 正文（3 条）；REGENERATE 的 2 条不迁入（留待后续批按事实再生成）。"""
    reuse = {r["entry_id"] for r in compat["entries"] if r["disposition"] == "REUSE_EXACT"}
    out = []
    for e in old["entries"]:
        if e["ktype"] != "method" or e["entry_id"] not in reuse:
            continue
        orig = "\n".join(e["body_lines"])
        if _sha(orig.encode("utf-8")) != e["content_sha256"]:
            raise BuildRefused("REUSED_BODY_SHA_MISMATCH", e["entry_id"])  # 原字节必须复现已签 content_sha256
        # 正文=已签原字节，逐字不改（content_sha256 与已签值相等）；来源/边界写入 metadata，不污染复用正文
        out.append(
            _entry(
                "method:kb514:{}".format(e["entry_id"].split(":", 1)[1]),
                "method",
                e["title"],
                list(e["body_lines"]),
                reused_from=e["entry_id"],
                reused_content_sha256=e["content_sha256"],
                reused_body_sha256_verified=True,
                reusable_as_is=True,
                reused_source_path=e["source_path"],
                reused_source_sha256=e["source_sha256"],
                usage_boundary="仅作方法论参考；分析能力未在 514 实现时不得宣称可执行；端点/数值绑定以 514 metric doc 为准",
            )
        )
    return out


# ------------------------------------------------------------------ main


def build(
    repo: Path = REPO, out: str | Path | None = None, snapshot_path: str | Path | None = None, check_only: bool = False
) -> dict:
    scope, scope_sha = _read(repo, SCOPE_REL)
    w = scope["immutable_source_witnesses"]
    reg, reg_sha = _read(
        repo,
        "config/metrics/commerce_metric_registry20_v1.json",
        w["config/metrics/commerce_metric_registry20_v1.json"],
    )
    adoption, _ = _read(repo, RT + "MC-07C_root_adoption.json", scope["metric_facade_adoption_sha256"])
    plan_adopt, _ = _read(repo, RT + "KB514_plan_revision2_root_adoption.json", scope["plan_adoption_sha256"])
    # core8 后端 SHA 不在 MC-07C 清单内：取自 MC-07B2 rev3 正式采纳（KB 计划采纳件 core8_gate_closed_by_later_root_adoption 所指）
    core8_adopt_path = RT + "MC-07B2_root_adoption.json"
    core8_adopt, core8_adopt_sha = _read(
        repo, core8_adopt_path, plan_adopt["core8_gate_closed_by_later_root_adoption"]["sha256"]
    )
    for k, v in core8_adopt["source_sha256_map"].items():  # 合并进 witness（重复键必须一致）
        if k in w and w[k] != v:
            raise BuildRefused("WITNESS_DISAGREES", k)
        w = {**w, k: v}
    contracts, _ = _read(
        repo,
        "docs/implementation/MC-01/revision3/metric_contracts_v2.json",
        w["docs/implementation/MC-01/revision3/metric_contracts_v2.json"],
    )
    base, _ = _read(repo, "config/metrics/commerce_metrics_v1.json", w["config/metrics/commerce_metrics_v1.json"])
    m4, _ = _read(repo, "config/metrics/commerce_metrics_m4_v1.json", w["config/metrics/commerce_metrics_m4_v1.json"])
    p514 = reg["root_adopted"]["parent_514"]
    parent, parent_sha = _read(repo, p514["manifest_path"], p514["manifest_sha256"])
    if parent["db"] != p514["db"] or parent["data_version"] != p514["data_version"]:
        raise BuildRefused("PARENT_IDENTITY_MISMATCH")
    sidecar, _ = _read(
        repo,
        "docs/implementation/DV-02/revision2/ddl_sidecar/ddl_plan_514423729791.json",
        parent["ddl_sidecar"]["sha256"],
    )  # 路径固定；SHA 取自父 manifest（不信任其中的绝对路径）
    if sidecar["plan_sha256"] != parent["ddl_plan_sha256"]:
        raise BuildRefused("SIDECAR_PLAN_MISMATCH")
    old, _ = _read(
        repo, "knowledge/generated/commerce_m5/kb_manifest.json", w["knowledge/generated/commerce_m5/kb_manifest.json"]
    )
    compat, _ = _read(
        repo,
        "docs/implementation/KB514/inventory-v1/compatibility_matrix.json",
        "21b5e73a8002abae4af8566a586d9ab4ff90e81ad11aabbcb619b81279fd2626",
    )
    # 800 index_reference：已钉 M4 index 指针/binding/归档（已签 witness）
    ip, ip_sha = _read(
        repo,
        "knowledge/generated/m4/release/index_pointer.json",
        w["knowledge/generated/m4/release/index_pointer.json"],
    )
    bind, bind_sha = _read(
        repo,
        "knowledge/generated/m4/release/binding/index__b80e9cc0.binding.json",
        w["knowledge/generated/m4/release/binding/index__b80e9cc0.binding.json"],
    )
    idxm, idxm_sha = _read(
        repo,
        "knowledge/generated/m4/release/manifests/index__b80e9cc0.json",
        w["knowledge/generated/m4/release/manifests/index__b80e9cc0.json"],
    )
    corpm, corpm_sha = _read(
        repo,
        "knowledge/generated/m4/release/manifests/corpus__9b660bc6.json",
        w["knowledge/generated/m4/release/manifests/corpus__9b660bc6.json"],
    )
    snap, snap_sha = (None, None)
    if snapshot_path is not None:
        sp = Path(snapshot_path)
        snap, snap_sha = json.loads(sp.read_text(encoding="utf-8")), _sha(sp.read_bytes())

    metric_docs = _metric_docs(reg, contracts, base, m4, adoption, w)
    ids = [d["entry_id"] for d in metric_docs]
    if (
        len(ids) != 20
        or len(set(ids)) != 20
        or sorted(d["code"] for d in metric_docs) != [f"M{i:02d}" for i in range(1, 21)]
    ):
        raise BuildRefused("METRIC_DOCS_NOT_20_UNIQUE", f"n={len(ids)}")
    schema_docs = _schema_docs({**parent, "parent_manifest_sha256": parent_sha}, sidecar, snap, snap_sha)
    method_docs = _method_docs(old, m4, compat)
    all_ids = [d["entry_id"] for d in metric_docs + schema_docs + method_docs]
    if len(set(all_ids)) != len(all_ids):
        raise BuildRefused("DUPLICATE_ENTRY_ID")
    decisions = _old_decisions(old, compat, metric_docs)
    chunks = [
        {
            "entry_id": d["entry_id"],
            "ktype": d["ktype"],
            "kb_version": KB_VERSION,
            "content_sha256": d["content_sha256"],
            "content": "entry_id: {} | ktype: {} | kb_version: {} | content_sha256: {}\n{}".format(
                d["entry_id"], d["ktype"], KB_VERSION, d["content_sha256"], d["body"]
            ),
        }
        for d in metric_docs + schema_docs + method_docs
    ]
    entries = metric_docs + schema_docs + method_docs
    prov = {
        "dw514_parent": {
            "db": parent["db"],
            "data_version": parent["data_version"],
            "manifest_path": p514["manifest_path"],
            "manifest_sha256": parent_sha,
            "raw_snapshot_hash": parent["raw_snapshot_hash"],
            "ddl_plan_sha256": parent["ddl_plan_sha256"],
        },
        "mc07c": {
            "stage": adoption["stage"],
            "adoption_path": RT + "MC-07C_root_adoption.json",
            "adoption_sha256": scope["metric_facade_adoption_sha256"],
            "registry_path": "config/metrics/commerce_metric_registry20_v1.json",
            "registry_sha256": reg_sha,
            "registry_version": reg["registry_version"],
            "source_sha256_map": adoption["source_sha256_map"],
            "default_chat20_implemented": adoption["default_chat20_implemented"],
            "readonly20_is_not_default_chat20": True,
        },
        "kb_plan_adoption": {
            "path": RT + "KB514_plan_revision2_root_adoption.json",
            "sha256": scope["plan_adoption_sha256"],
            "runtime_compatibility_approved": plan_adopt["runtime_compatibility_approved"],
        },
        "index800_reference": {
            "index_pointer_sha256": ip_sha,
            "binding_sha256": bind_sha,
            "index_manifest_sha256": idxm_sha,
            "corpus_manifest_sha256": corpm_sha,
            "index_version": ip["index_version"],
            "corpus_version": ip["corpus_version"],
            "dataset_id": bind["ragflow_dataset_id"],
            "doc_count": bind["doc_count"],
            "chunk_count": bind["chunk_count"],
            "d6_data_version": ip["d6_data_version"],
            "status": "pinned legacy index; referenced, never written; consistency proven only for these 800 keys",
        },
        "scope": {"path": SCOPE_REL, "sha256": scope_sha},
        "describe_snapshot": ({"path": str(snapshot_path), "sha256": snap_sha} if snapshot_path else None),
    }
    gen = {
        "generated_at_utc": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
        "builder_path": "scripts/knowledge/kb514_build_entries.py",
        "builder_sha256": _sha(Path(__file__).read_bytes()),
    }
    payload = {
        "manifest_version": MANIFEST_VERSION,
        "kb_version": KB_VERSION,
        "entries_sha256": _sha(_canonical(entries)),
        "chunks_sha256": _sha(_canonical(chunks)),
        "entry_decisions_sha256": _sha(_canonical(decisions)),
        "provenance_sha256": _sha(_canonical(prov)),
        "counts": {
            "metric": len(metric_docs),
            "schema": len(schema_docs),
            "method": len(method_docs),
            "total": len(entries),
        },
        "publish_ready": False,
        "released": False,
        "runtime_compatibility_approved": False,
        "local_release": False,
        "default_chat20": "8/20",
        "knowledge_six_types_complete": False,
        "real_retrieval_verified": False,
    }
    manifest = {**payload, "manifest_content_sha256": _sha(_canonical(payload)), "generation": gen}
    o = _out_path(repo, out or DRAFT_PREFIX)  # 写域校验先于 check_only 返回：--check 也必须验证目标路径
    if check_only:
        return {"check_only": True, **payload}
    o.mkdir(parents=True, exist_ok=True)
    for name, obj in (
        ("entries.json", entries),
        ("chunks.json", chunks),
        ("entry_decisions.json", decisions),
        ("provenance.json", prov),
        ("entry_manifest.json", manifest),
    ):
        (o / name).write_bytes(json.dumps(obj, ensure_ascii=False, indent=1).encode("utf-8") + b"\n")
    return {"out_dir": str(o), **payload}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--out", default=None)
    ap.add_argument("--describe-snapshot", default=None)
    a = ap.parse_args(argv)
    try:
        r = build(out=a.out, snapshot_path=a.describe_snapshot, check_only=a.check)
    except BuildRefused as e:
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
