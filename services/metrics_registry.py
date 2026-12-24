"""commerce_metrics_v1 指标注册表：加载、校验与文档生成（v1.1：spec_code + 第7章映射）。

用法：
    python services/metrics_registry.py validate
    python services/metrics_registry.py generate
纪律：source_tables 必须实依赖（白名单内、非空）；metric_id 语义化 + spec_code 显式引用第7章编码；
     legacy_mysql_validation_v0 仅作映射不覆写；V1.0 第7章 M01–M20 全枚举映射为唯一事实源对齐面。
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CONFIG = REPO / "config" / "metrics" / "commerce_metrics_v1.json"
GEN = REPO / "knowledge" / "generated" / "commerce_metrics_v1"
WHITELIST = {
    "olist_orders",
    "olist_order_items",
    "olist_order_payments",
    "olist_order_reviews",
    "olist_customers",
    "olist_products",
    "olist_sellers",
    "olist_category_translation",
}
REQUIRED = (
    "metric_id",
    "spec_code",
    "name_zh",
    "grain",
    "definition",
    "source_tables",
    "date_field",
    "filters",
    "numerator",
    "unit",
    "precision",
    "additive",
    "exclusions",
)


def load_registry() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def validate(reg: dict | None = None) -> tuple[bool, list[str]]:
    reg = reg or load_registry()
    issues: list[str] = []
    auth = reg.get("authority", {})
    if "CommerceAgent_技术方案_V1.0.md" not in auth.get("document", "") or "7.1" not in "".join(
        auth.get("sections", [])
    ):
        issues.append("authority 必须指向原件 技术文档/CommerceAgent_技术方案_V1.0.md §7.1/7.2/7.3")
    dv = reg.get("data_version", {})
    if len(dv.get("d03_dataset_version_full64", "")) != 64:
        issues.append("data_version 必须绑定 64 位完整 D03 版本")
    ids = set()
    for m in reg.get("metrics", []):
        mid = m.get("metric_id", "?")
        ids.add(mid)
        for f in REQUIRED:
            v = m.get(f)
            if v is None or (isinstance(v, str) and not v.strip()) or (isinstance(v, (list, tuple)) and not v):
                issues.append(f"{mid}: 必填字段 {f} 为空（含 spec_code/source_tables）")
        bad = [s for s in m.get("source_tables", []) if s not in WHITELIST]
        if bad:
            issues.append(f"{mid}: source_tables 越白名单 {bad}")
        if not isinstance(m.get("additive"), bool):
            issues.append(f"{mid}: additive 必须显式 bool")
        if "non_additive_dimensions" not in m:
            issues.append(f"{mid}: 缺 non_additive_dimensions（可加性按维度声明）")
        if "legacy_mapping" not in m:
            issues.append(f"{mid}: 缺 legacy_mapping")
    if len(ids) != len(reg.get("metrics", [])):
        issues.append("metric_id 重复")
    mp = reg.get("v1_0_chapter7_mapping", {}).get("mapping", {})
    expected = {f"M{i:02d}" for i in range(1, 21)}
    if set(mp.keys()) != expected:
        issues.append(f"v1_0_chapter7_mapping 必须全枚举 M01–M20（缺 {sorted(expected - set(mp))}）")
    impl = {k for k, v in mp.items() if v.get("implemented")}
    for m in reg.get("metrics", []):
        sc = m.get("spec_code", "")
        if sc.startswith("ch7-"):
            code = sc.split("ch7-", 1)[1].split("（")[0]
            if code not in impl:
                issues.append(f"{mid}: spec_code {code} 未在 ch7 mapping 标 implemented")
            elif "（" not in sc and mp[code].get("metric_id") != m["metric_id"]:
                issues.append(f"{mid}: ch7 mapping 指向不一致")
    cc = reg.get("cleaning_contract", {})
    for k in (
        "shipping_limit_date_lag_diagnostic",
        "products_dimension_missing",
        "review_answer_null_sort",
        "no_fabrication",
    ):
        if k not in cc:
            issues.append(f"cleaning_contract 缺 {k}")
    two = cc.get("shipping_limit_date_lag_diagnostic", {}).get("two_predicates_declared", {})
    if not two:
        issues.append("shipping 两谓词（234/239）必须显式声明（B-01）")
    if "legacy_namespace" not in reg or "legacy_mysql_validation_v0" not in reg.get("legacy_namespace", {}):
        issues.append("缺 legacy_namespace.legacy_mysql_validation_v0")
    if not reg.get("source_artifacts"):
        issues.append("缺 source_artifacts（DS02 映射等非表依赖工件）")
    return (not issues), issues


def generate_docs(reg: dict | None = None) -> dict:
    reg = reg or load_registry()
    ok, issues = validate(reg)
    GEN.mkdir(parents=True, exist_ok=True)
    out_reg = dict(reg)
    out_reg["validation"] = {
        "ok": ok,
        "issues": issues,
        "validated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    out_reg["registry_sha256"] = hashlib.sha256(
        json.dumps(reg, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    (GEN / "registry.json").write_text(json.dumps(out_reg, indent=1, ensure_ascii=False), encoding="utf-8")

    rows = []
    for m in reg["metrics"]:
        rows.append(
            f"| `{m['metric_id']}` | {m.get('spec_code')} | {m['name_zh']} | {m['grain']} | {m['numerator']}"
            f" / {m.get('denominator') or '—'} | {m['unit']} | {m['precision']} | "
            f"{'可加' if m['additive'] else '不可加（' + ','.join(m.get('non_additive_dimensions', [])[:2]) + '…）'} | "
            f"{', '.join(m['source_tables'])} |"
        )
    lm = []
    for m in reg["metrics"]:
        lm_entry = m.get("legacy_mapping") or {}
        if lm_entry.get("legacy_metric"):
            lm.append(
                f"| 本命名空间 `{m['metric_id']}` ({m.get('spec_code')}) | {lm_entry['legacy_metric']} | "
                f"{'同定义' if lm_entry.get('same_definition') else '**不同口径**'} | {lm_entry.get('note', '')} |"
            )
    ch7 = reg.get("v1_0_chapter7_mapping", {}).get("mapping", {})
    ch7rows = []
    for code in sorted(ch7.keys()):
        v = ch7[code]
        ch7rows.append(
            f"| {code} | {v['name']} | " + (f"✓ `{v['metric_id']}`" if v.get("implemented") else "本轮未实现") + " |"
        )
    ext = reg.get("v1_0_chapter7_mapping", {}).get("extensions_not_in_ch7", [])
    extrows = [f"| `{e['metric_id']}` | {e['spec_code']} |" for e in ext]
    doc = f"""# commerce_metrics_v1 指标文档（自动生成）

> 由 `services/metrics_registry.py` 生成于 {datetime.now().astimezone().isoformat(timespec="seconds")}；
> 校验：{"PASS" if ok else "FAIL " + str(issues)}；registry_sha256=`{out_reg["registry_sha256"][:16]}…`；
> data_version（64 位）=`{reg["data_version"]["d03_dataset_version_full64"]}`。
> 权威={reg["authority"]["document"]} §7.1/§7.2/§7.3；DS08 legacy_mysql_validation_v0 保留为历史（不覆写）。

## 指标清单

| 本命名空间 metric_id | spec_code | 名称 | 粒度 | 分子/分母 | 单位 | 精度 | 可加性 | source_tables |
|---|---|---|---|---|---|---|---|---|
{chr(10).join(rows)}

## 第7章编码 ↔ 本命名空间映射（§7.1 M01–M20 全枚举；唯一事实源对齐面）

| 第7章编码 | 名称 | 本轮实现 |
|---|---|---|
{chr(10).join(ch7rows)}

| 扩展 ID（非第7章编码） | 说明 |
|---|---|
{chr(10).join(extrows)}

## legacy_mysql_validation_v0 ↔ 本命名空间（保留历史，编号错位显式映射）

| 本命名空间 metric_id | 旧 legacy | 同定义? | 说明 |
|---|---|---|---|
{chr(10).join(lm)}

## 清洗契约摘要

- shipping_limit_date 两谓词显式：日期截断差（234）/时间戳级差（239，D03 基线口径）——并存各定量；30 天仅诊断，不参与经营过滤；M13 用实际/预计送达自然日。
- 产品尺寸缺失保留 NULL+质量标志；UNKNOWN 仅含空品类，未译 2 类保留葡语原名+未翻译标志（不并入 UNKNOWN、不虚构译名；D07 展示原名）。
- 代表评分排序：answer 非空优先→answer DESC→review_key DESC（NULL 显式最后；全序确定性；源实测 answer NULL=0）。
- 禁止编造成本/库存/曝光/退款指标。
"""
    (GEN / "metrics_doc.md").write_text(doc, encoding="utf-8")
    return {"ok": ok, "issues": issues, "out": [str(GEN / "registry.json"), str(GEN / "metrics_doc.md")]}


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "validate"
    if cmd == "validate":
        ok, issues = validate()
        print("VALIDATE:", "PASS" if ok else f"FAIL {issues}")
        sys.exit(0 if ok else 1)
    elif cmd == "generate":
        r = generate_docs()
        print("GENERATE:", r)
        sys.exit(0 if r["ok"] else 1)
    else:
        print("usage: validate|generate")
        sys.exit(2)
