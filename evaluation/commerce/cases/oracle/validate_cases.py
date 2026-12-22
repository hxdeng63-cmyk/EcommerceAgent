"""M5 正式验收集机械检查（只读；stdlib only；不 import services/*；不连 Doris/LLM/RAG）。

检查面：
 A 分母/总数/唯一ID/标签；
 B QueryPlan 期望形状 ⊆ 最终契约（chain/intent/params 键/metrics 白名单/12 catalog 键）；
   monthly key→intent 与被测 catalog 文本一致（只读文本切片，不执行被测代码）；
 C 24 业务题 numeric_refs 齐备无 pending；approved 字段==已批 oracle；public 字段==公开 oracle（ref 解析）；
 D manifest 全部 path→sha 实算一致；不绑动态台账；无自指；
 E 原草案/候选/Temp oracle 字节未变；00 门禁 SHA 锚（report/review）一致；
 F 故障/生命周期题语义断言+隔离注入+api_binding_pending 结构齐备。
exit：0=全过；1=存在失败（逐条列出）。
运行：python -X utf8 validate_cases.py [repo_root]
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

REPO = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(r"E:\python\code\MultiAgent")
CASES = REPO / "evaluation/commerce/cases"

# 上轮已核字节锚（保留全部原字节的机械证据）
ORIGINAL_BYTES = {
    "Temp/m5_independent_cases/development/cases.json": "1ced43060434323a848df85949f02cd814690cf4995d04b224220fd6e2622b8b",
    "Temp/m5_independent_cases/acceptance/cases.json": "77f560f349496cf1e54942b3ab6dd651784c43f031a50f83785c80fca111a885",
    "Temp/m5_independent_cases/draft_summary.json": "2265be07ef3f2870eaea4264cad70250f2f91b6f5c5890df498158e9cb9e565c",
    "Temp/m5_independent_cases/draft_summary.md": "91a76f542a2715f95b6c59c36f4c22bceb77ce15d12ca6e031b2b39c734c2381",
    "Temp/m5_independent_cases/gen_draft_cases.py": "5a37f469f48b04d32f36823fc7732f8e971caf4caf922fecb65ba87d66e26e0e",
    "Temp/m5_acceptance_freeze/candidates/acceptance_cases_v2.json": "9b5bfc9ef2c44852342cf21babf887251308d7778d7ba3dca71cc9219c99307e",
    "Temp/m5_acceptance_freeze/candidates/draft_summary_v2.json": "e9d153a2cd42ce6a819eab44f1d8dc4e156cd8dc77701912895bcd5c8570f709",
    "Temp/m5_acceptance_freeze/oracle_m5/results/m5_source_oracles.json": "baa0a7fc890e2afc5b323a5a4de07bb240599c1cb5813abc5c75c296f1870d5a",
    "Temp/m5_acceptance_freeze/audit/audit.json": "324cbe982095e2763e799fa681dea516c4c22118642aa96bd81425681aab4b9b",
    "Temp/m5_acceptance_freeze/audit/audit.md": "502d06754860ae443d6433ece6709b5b455544e6ab204456232c85b3fe769b96",
}
# root M5-00 放行时刻锚（m5_status 声明值；静态锚非动态台账绑定）
GATE_ANCHORS = {
    "docs/implementation/M5-00/execution_report.json": "32e4cd4e54ebba62fa7787303b9e7ec9c732bdbb5caddc4e2ecafbcd4b5c60eb",
    "docs/implementation/reviews/M5-00_review.json": "dbfdf0fe20bba339b364e23cda365100075140c168c07e0a001088579930f7de",
}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def get_by_path(obj, path):
    cur = obj
    for seg in re.split(r"\.(?![^\[]*\])", path):
        m = re.fullmatch(r"([A-Za-z0-9_]+)\[(\d+)\]", seg)
        if m:
            seg, idx = m.group(1), int(m.group(2))
        else:
            idx = None
        if not isinstance(cur, dict) or seg not in cur:
            return "<<ABSENT>>"
        cur = cur[seg]
        if idx is not None:
            if not isinstance(cur, list) or idx >= len(cur):
                return "<<ABSENT>>"
            cur = cur[idx]
    return cur


def main() -> int:
    fails: list[str] = []

    # ---- 输入 ----
    dev = json.loads((CASES / "development/cases.json").read_text(encoding="utf-8"))
    acc = json.loads((CASES / "acceptance/cases.json").read_text(encoding="utf-8"))
    man = json.loads((CASES / "manifest.json").read_text(encoding="utf-8"))
    approved = json.loads(
        (REPO / "docs/implementation/runtime/M4_independent_oracles/oracles.json").read_text(encoding="utf-8")
    )
    public = json.loads((CASES / "oracle/results/m5_source_oracles.json").read_text(encoding="utf-8"))
    qp = json.loads((REPO / "config/contracts/commerce_m5/query_plan.contract.json").read_text(encoding="utf-8"))

    qp_keys = set(qp["properties"]["params"]["properties"]["d07_question_key"]["enum"])
    qp_intents = set(qp["properties"]["intent"]["enum"])
    qp_chains = set(qp["properties"]["chain"]["enum"])
    qp_param_keys = set(qp["properties"]["params"]["properties"])
    mm = set(qp["properties"]["params"]["properties"]["metrics_monthly"]["items"]["enum"])
    ml = set(qp["properties"]["params"]["properties"]["metrics_logistics"]["items"]["enum"])
    # catalog key→intent（只读文本切片，不执行被测代码）
    cat_text = (REPO / "services/monthly_analysis.py").read_text(encoding="utf-8")
    b0 = cat_text.index("QUESTION_CATALOG: dict[str, dict] = {")
    b1 = cat_text.index("METRIC_BY_INTENT", b0)
    key_intent = {
        m.group(1): m.group(3)
        for m in re.finditer(
            r'"([A-Za-z0-9_]+)": \{\s*"question": "(.*?)",\s*"intent": "([A-Za-z_]+)"', cat_text[b0:b1], re.S
        )
    }

    def label_ok(d) -> bool:
        return d.get("label_source") == "agent_assisted" and d.get("human_confirmed") is False

    # ---- A development ----
    dc = dev.get("cases", [])
    dids = [c["id"] for c in dc]
    dcat = {}
    for c in dc:
        dcat[c["category"]] = dcat.get(c["category"], 0) + 1
    if len(dc) != 20 or dev.get("count") != 20:
        fails.append("dev: 总数≠20")
    if len(set(dids)) != len(dids):
        fails.append("dev: ID 不唯一")
    if dcat != {"monthly": 12, "logistics": 8}:
        fails.append(f"dev: 类别分布 {dcat} ≠ 12/8")
    if not label_ok(dev) or not all(label_ok(c) for c in dc):
        fails.append("dev: label 标志不合规")
    for c in dc:
        if any(k in c for k in ("numeric_refs", "expected", "must_not_appear")):
            fails.append(f"dev: {c['id']} 含 expected 类字段（开发输入不得含 expected）")
        if c.get("chain") not in qp_chains:
            fails.append(f"dev: {c['id']} chain 非法")
        if c.get("intent") not in qp_intents:
            fails.append(f"dev: {c['id']} intent 非法")
        shape = (c.get("query_plan_expect") or {}).get("params_shape") or {}
        if not set(shape) <= qp_param_keys:
            fails.append(f"dev: {c['id']} params 键越界 {set(shape) - qp_param_keys}")
        if c["category"] == "monthly":
            if shape.get("d07_question_key") not in qp_keys:
                fails.append(f"dev: {c['id']} catalog 键不在契约 12 键")
            if key_intent.get(shape.get("d07_question_key")) != c.get("intent"):
                fails.append(f"dev: {c['id']} key→intent 与被测 catalog 不一致（R5b）")
            if set(shape) - {"d07_question_key"}:
                fails.append(f"dev: {c['id']} monthly ready 多余键 {set(shape) - {'d07_question_key'}}")
        else:
            if c.get("intent") != "logistics_late_vs_on_time_bad_review":
                fails.append(f"dev: {c['id']} logistics intent 非唯一值")
            if not shape.get("compare") or shape.get("needs_reviews") is not True:
                fails.append(f"dev: {c['id']} 缺 compare/needs_reviews（R2）")
            for m in shape.get("metrics_logistics", []):
                if m not in ml:
                    fails.append(f"dev: {c['id']} metrics_logistics 越界 {m}")

    # ---- A acceptance 结构 ----
    ac = acc.get("cases", [])
    aids = [c["id"] for c in ac]
    acat = {}
    for c in ac:
        acat[c["category"]] = acat.get(c["category"], 0) + 1
    vm = [c for c in ac if c["id"].startswith("ACC-V-M-")]
    vl = [c for c in ac if c["id"].startswith("ACC-V-L-")]
    if len(ac) != 40 or acc.get("count") != 40:
        fails.append("acc: 总数≠40")
    if len(set(aids)) != len(aids):
        fails.append("acc: ID 不唯一")
    if acat.get("valid_business") != 24 or len(vm) != 12 or len(vl) != 12:
        fails.append(f"acc: 24 业务分母不符 {acat}")
    if (acat.get("no_capability", 0) + acat.get("scope_ambiguous", 0)) != 8:
        fails.append(f"acc: 澄清/超范围 ≠8: {acat}")
    if sum(v for k, v in acat.items() if k.startswith(("fault_", "boundary_", "lifecycle_"))) != 8:
        fails.append(f"acc: 故障/生命周期 ≠8: {acat}")
    if not label_ok(acc) or not all(label_ok(c) for c in ac):
        fails.append("acc: label 标志不合规")
    if not acc.get("blind_test_statement") or "非全新盲测" not in acc.get("blind_test_statement", ""):
        fails.append("acc: 缺非全新盲测声明")
    if not acc.get("scoring", {}).get("denominator_rule"):
        fails.append("acc: 缺 24 分母不删失败规则")

    # ---- B acceptance 形状 ----
    for c in ac:
        if c["id"].startswith(("ACC-V-M-", "ACC-V-L-")):
            qpe = c.get("query_plan_expect") or {}
            if qpe.get("status") != "ready":
                fails.append(f"acc: {c['id']} 业务题非 ready 期望")
            shape = qpe.get("params_shape") or {}
            if not set(shape) <= qp_param_keys:
                fails.append(f"acc: {c['id']} params 键越界 {set(shape) - qp_param_keys}")
            if c["id"].startswith("ACC-V-M-"):
                key = shape.get("d07_question_key")
                if key not in qp_keys:
                    fails.append(f"acc: {c['id']} catalog 键非法")
                elif qpe.get("intent_expect") != key_intent.get(key):
                    fails.append(f"acc: {c['id']} intent_expect 与 catalog 不一致")
            else:
                if c.get("query_plan_expect", {}).get("intent_expect"):
                    fails.append(f"acc: {c['id']} logistics 不应写 intent_expect（唯一 intent 由契约定）")
                if not shape.get("compare") or shape.get("needs_reviews") is not True:
                    fails.append(f"acc: {c['id']} 缺 compare/needs_reviews（R2）")
        vd = c.get("verdict_dimensions") or {}
        if set(vd) != {"intent_condition", "sql_numbers", "chart_numbers", "citations_versions"}:
            fails.append(f"acc: {c['id']} 四维不齐 {set(vd)}")

    # ---- C numeric_refs ----
    business = vm + vl
    for c in business:
        nr = c.get("numeric_refs") or {}
        if not nr:
            fails.append(f"acc: {c['id']} 缺 numeric_refs（pending 数值冒充可执行验收）")
            continue
        ap = nr.get("approved_oracle")
        pb_list = nr.get("public_source_oracle")
        if isinstance(pb_list, dict):
            pb_list = [pb_list]
        elif not pb_list:
            pb_list = []
        checked = False
        if ap:
            oc, fields = ap.get("case"), ap.get("fields") or {}
            if not oc or oc not in approved["cases"]:
                fails.append(f"acc: {c['id']} approved case 不存在 {oc}")
            elif ap.get("sha256") != sha256_file(REPO / ap["path"]):
                fails.append(f"acc: {c['id']} approved oracle SHA 不符")
            else:
                for f, dv in fields.items():
                    av = get_by_path(approved["cases"][oc], f)
                    if av != dv:
                        fails.append(f"acc: {c['id']} {oc}.{f} 声明={dv!r} oracle={av!r}")
                checked = bool(fields)
        for pb in pb_list:
            if pb.get("sha256") != sha256_file(REPO / pb["path"]):
                fails.append(f"acc: {c['id']} public oracle SHA 不符")
                continue
            ref = pb.get("ref")
            sub = get_by_path(public, ref) if ref else "<<ABSENT>>"
            if sub == "<<ABSENT>>":
                fails.append(f"acc: {c['id']} public ref 不可解析 {ref}")
                continue
            for f, dv in (pb.get("fields") or {}).items():
                av = get_by_path(sub, f) if isinstance(sub, dict) else "<<ABSENT>>"
                if av != dv:
                    fails.append(f"acc: {c['id']} public {ref}.{f} 声明={dv!r} oracle={av!r}")
            checked = True
        if not checked:
            fails.append(f"acc: {c['id']} numeric_refs 无可核字段（pending 占位）")
        # 具体数值面（防占位）：approved 或 public 至少一处有 fields
        has_fields = bool((ap or {}).get("fields")) or any((p or {}).get("fields") for p in pb_list)
        if not has_fields:
            fails.append(f"acc: {c['id']} numeric_refs 无任何字段值")

    # ---- D manifest ----
    def walk_bindings(node, prefix=""):
        if isinstance(node, dict):
            if (
                "path" in node
                and "sha256" in node
                and isinstance(node["path"], str)
                and isinstance(node["sha256"], str)
                and len(node["sha256"]) == 64
            ):
                yield prefix, node["path"], node["sha256"]
            for k, v in node.items():
                yield from walk_bindings(v, f"{prefix}.{k}" if prefix else k)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                yield from walk_bindings(v, f"{prefix}[{i}]")

    bindings = list(walk_bindings(man))
    if not bindings:
        fails.append("manifest: 无任何 path→sha 绑定")
    for where, rel, declared in bindings:
        if any(tag in rel for tag in ("m5_status", "HANDOFF", "M5_checklist")):
            fails.append(f"manifest{where}: 绑定动态台账（禁止）{rel}")
            continue
        p = REPO / rel
        if not p.exists():
            fails.append(f"manifest{where}: 路径不存在 {rel}")
        elif sha256_file(p) != declared:
            fails.append(f"manifest{where}: SHA 不符 {rel}")
    if not man.get("not_bound"):
        fails.append("manifest: 缺 not_bound 声明")
    if any("manifest.json" == Path(rel).name for _, rel, _ in bindings):
        fails.append("manifest: 自指绑定（禁止）")

    # ---- E 原字节保留 + 门禁锚 ----
    for rel, want in ORIGINAL_BYTES.items():
        p = REPO / rel
        if not p.exists() or sha256_file(p) != want:
            fails.append(f"原字节漂移: {rel}")
    for rel, want in GATE_ANCHORS.items():
        p = REPO / rel
        if not p.exists() or sha256_file(p) != want:
            fails.append(f"00 门禁锚不符: {rel}")
    refs_json = json.dumps(dev.get("refs", {})) + json.dumps(acc.get("refs", {}))
    if (
        GATE_ANCHORS["docs/implementation/M5-00/execution_report.json"] not in refs_json
        or GATE_ANCHORS["docs/implementation/reviews/M5-00_review.json"] not in refs_json
    ):
        fails.append("cases refs 未绑当前 00 契约门禁 SHA")

    # ---- F 故障/生命周期 + 文本卫生 ----
    for c in ac:
        cid = c["id"]
        if c["category"].startswith(("fault_", "boundary_", "lifecycle_")) or cid.startswith("ACC-F-"):
            if not c.get("semantic_assertions"):
                fails.append(f"acc: {cid} 缺语义断言")
            inj = c.get("injection") or ""
            if not (("fixture" in inj) or ("自有" in inj)):
                fails.append(f"acc: {cid} 注入未限定隔离 fixture/自有进程")
            if not c.get("api_binding_pending", {}).get("note"):
                fails.append(f"acc: {cid} 缺 api_binding_pending")
        if c["category"] in ("no_capability", "scope_ambiguous"):
            if not c.get("expected_behavior"):
                fails.append(f"acc: {cid} 缺 expected_behavior")
            if c.get("numeric_refs"):
                fails.append(f"acc: {cid} 行为题不应含 numeric_refs")
    for name, obj in (("development", dev), ("acceptance", acc)):
        blob = json.dumps(obj, ensure_ascii=False)
        for bad in (
            "services/monthly_analysis.py",
            "services/m4_query_filters.py",
            "services/logistics_review_analysis.py",
            "m5_status",
            "HANDOFF",
        ):
            if bad in blob:
                fails.append(f"{name}: 含禁止引用 {bad}")
    oracle_src = (CASES / "oracle/m5_source_oracles.py").read_text(encoding="utf-8")
    for bad in ("import services", "doris_client", "commerce_facade", "requests.post", "openai", "anthropic"):
        if bad in oracle_src:
            fails.append(f"oracle 源码: 含禁止引用 {bad}")

    print(
        json.dumps(
            {
                "dev_cases": len(dc),
                "acc_cases": len(ac),
                "business_24": len(business),
                "manifest_bindings_checked": len(bindings),
                "original_bytes_checked": len(ORIGINAL_BYTES),
                "gate_anchors_checked": len(GATE_ANCHORS),
                "failures": fails,
                "pass": not fails,
            },
            ensure_ascii=False,
            indent=1,
        )
    )
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
