# -*- coding: utf-8 -*-
"""build_packet.py — M7 人工标注规范 / 已暴露样例确认包构建脚本。

纪律：
- 纯 stdlib；只读 E 盘输入文件；只写本脚本所在目录（隔离产物工作区）。
- 不导入任何产品模块；不连 DB/SQL/HTTP/模型 API；不运行 oracle；不算新数值。
- 只白名单抽取 query / structured_filter / candidate key / text / 上下文字段；
  relevant_keys / judgments / uncertain_or_disputed 等旧判断字段从不访问、从不复制。
- 不生成任何人工标签：label / topic_tags / evidence_or_reason / note 全部留空。

用法（在本目录执行）：
  python -X utf8 build_packet.py --preview
  python -X utf8 build_packet.py --build  [--translations ai_translations.json]
  python -X utf8 build_packet.py --finalize [--translations ai_translations.json]
        [--provider P] [--model M] [--tier T] [--actual-turn N]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

PACKET_ID = "m7_human_calibration_v1"
WORKDIR = Path(__file__).resolve().parent

# ---- 只读输入（绝对路径）----
INPUTS = {
    "m4_cases": {
        "path": r"E:\python\code\MultiAgent\docs\implementation\runtime\M4_semantic_label_support\cases.json",
        "role": "pair_id / queries / structured_filter / candidate_keys",
    },
    "m4_candidate_members": {
        "path": r"E:\python\code\MultiAgent\docs\implementation\runtime\M4_semantic_label_support\candidate_members.json",
        "role": "候选成员：key / text(已脱敏正文) / score / band / lg / state / ym",
    },
    "tech_spec": {
        "path": r"E:\python\code\MultiAgent\技术文档\CommerceAgent_技术方案_V1.0.md",
        "role": "第15章评估原则（15.1/15.2/15.4/15.7、T11）与第16章 M7 行（G6）",
    },
    "delivery_agreement": {
        "path": r"E:\python\code\MultiAgent\技术文档\CommerceAgent_V1.0.0_开发机交付与验收约定_2026-12-14.md",
        "role": "「V1.0.0 完成条件」第4条：人工记录由实际人员提供，不用 AI 结果冒充",
    },
    "acceptance_cases": {
        "path": r"E:\python\code\MultiAgent\evaluation\commerce\cases\acceptance\cases.json",
        "role": "仅取元数据（label_source / human_confirmed / blind_test_statement），不取任何 expected 数值",
    },
    "m5_source_oracles": {
        "path": r"E:\python\code\MultiAgent\evaluation\commerce\cases\oracle\m5_source_oracles.py",
        "task_stated_path": r"E:\python\code\MultiAgent\evaluation\commerce\oracle\m5_source_oracles.py",
        "role": "仅读文件头 docstring 以界定 SQL 数值 oracle 的独立身份；不运行、不取数值",
    },
}

# ---- 白名单 ----
CASE_WHITELIST = ("pair_id", "queries", "structured_filter", "candidate_keys")
CASE_FORBIDDEN = ("relevant_keys", "judgments", "uncertain_or_disputed", "theme", "candidate_selection")
MEMBER_WHITELIST = ("key", "text", "score", "band", "lg", "state", "ym")
CONTEXT_FIELDS = ("score", "band", "lg", "state", "ym")

# 构建前由 agent 以 pwsh Get-FileHash 观测到的输入 SHA（早于任何写入；供三方一致性核对）
PRIOR_SHA_OBSERVATION = {
    "observed_at_local": "2026-12-14T19:33+08:00（首次 Get-FileHash，早于本工作区任何写入）",
    "tool": "pwsh Get-FileHash -Algorithm SHA256",
    "values": {
        "m4_cases": "f3d58527509e9ac67c54262d339267be8073e01a1ffd8c21df477690405439a8",
        "m4_candidate_members": "45c887649dee3feb2fdcd42667d24a63f34440d42a316ac5eb06f8316a10e1d4",
        "tech_spec": "9d9d1cb2e97ba4b46e6cb4ae2ff2a5433a8ca374fdec1f1860a01dfc0bb27ea2",
        "delivery_agreement": "fb907d8ec5e00bafa424a4592ec365062ea9c110555f39de81f558ea6fec7d1b",
        "acceptance_cases": "343f3ecf0a8a8aec08401776d37f47adf8ca35cbda9776128283ceb86a7d10d5",
    },
    "m5_source_oracles": "当时任务给定路径不存在故未取 SHA；实际路径文件首次 SHA 于构建时取得",
}

# ---- 固定抽样参数 ----
MAX_PAIRS = 4
MAX_KEYS_PER_PAIR = 3
MAX_ITEMS = 12
MAX_TEXT_CHARS = 300

# ---- 副本掩码规则（仅对复制到包内的文本副本生效）----
RE_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
RE_PHONE = re.compile(r"(?<!\d)(?:\+?55\s?)?(?:\(?\d{2}\)?\s?)?\d{4,5}-\d{4}(?!\d)")
RE_CPF_CNPJ = re.compile(r"(?<!\d)(?:\d{3}\.\d{3}\.\d{3}-\d{2}|\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})(?!\d)")


# ============================================================================
# 通用工具
# ============================================================================
def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def stat_input(key: str) -> dict:
    p = Path(INPUTS[key]["path"])
    if not p.is_file():
        return {"exists": False, "path": str(p)}
    return {"exists": True, "path": str(p), "size_bytes": p.stat().st_size,
            "sha256": sha256_file(p), "mtime_local": datetime.fromtimestamp(p.stat().st_mtime).astimezone().isoformat()}


def stat_all_inputs() -> dict:
    return {k: stat_input(k) for k in INPUTS}


def load_json(key: str):
    with open(INPUTS[key]["path"], "r", encoding="utf-8-sig") as f:
        return json.load(f)


def natural_key(pair_id: str):
    m = re.match(r"^([A-Za-z_]*)(\d+)$", pair_id)
    if m:
        return (0, m.group(1), int(m.group(2)))
    return (1, pair_id, 0)


def mask_copy(text: str):
    """对将复制到包内的文本做显眼邮箱/电话/CPF-CNPJ 掩码；返回(副本, 记录列表)。"""
    records = []
    out = text
    for name, rx, repl in (("email", RE_EMAIL, "[EMAIL]"), ("phone", RE_PHONE, "[PHONE]"),
                           ("cpf_cnpj", RE_CPF_CNPJ, "[CPF/CNPJ]")):
        hits = rx.findall(out)
        if hits:
            records.append({"rule": name, "count": len(hits)})
            out = rx.sub(repl, out)
    return out, records


def excerpt(text: str):
    masked, mask_records = mask_copy(text)
    truncated = len(masked) > MAX_TEXT_CHARS
    return {
        "text_excerpt": masked[:MAX_TEXT_CHARS] + ("…" if truncated else ""),
        "text_original_length_chars": len(text),
        "text_excerpt_length_chars": min(len(masked), MAX_TEXT_CHARS),
        "text_truncated_to_300": truncated,
        "text_masking_applied": bool(mask_records),
        "text_masking_records": mask_records,
    }


# ============================================================================
# 固定抽样（纯文件读取）
# ============================================================================
def select_items(cases_doc, members_doc):
    cases = cases_doc["cases"]
    members = members_doc
    pairs_sorted = sorted(cases, key=lambda c: natural_key(c["pair_id"]))

    selection_log = []
    items = []
    chosen_pairs = 0
    index_of = {id(c): i for i, c in enumerate(cases)}  # 原始文件位置（JSON 数组下标）
    for case in pairs_sorted:
        pid = case["pair_id"]
        keys = list(case.get("candidate_keys", []))
        member_index = {}
        if pid in members and isinstance(members[pid], list):
            for mi, mem in enumerate(members[pid]):
                if isinstance(mem, dict) and "key" in mem:
                    member_index.setdefault(mem["key"], mi)
        found_with_text = [k for k in dict.fromkeys(keys)
                           if k in member_index and isinstance(members[pid][member_index[k]].get("text"), str)
                           and members[pid][member_index[k]]["text"].strip()]
        has_real_candidates = bool(found_with_text)

        if chosen_pairs >= MAX_PAIRS:
            selection_log.append({"pair_id": pid, "action": "skipped", "reason": "MAX_PAIRS reached",
                                  "candidate_keys_total": len(keys), "keys_found_with_text": len(found_with_text)})
            continue
        if not has_real_candidates:
            selection_log.append({"pair_id": pid, "action": "skipped", "reason": "no real candidate (none found in candidate_members with non-empty text)",
                                  "candidate_keys_total": len(keys), "keys_found_with_text": 0})
            continue

        chosen_pairs += 1
        queries = case.get("queries", [])
        qi_sel, q_sel = None, None
        for qi, q in enumerate(queries):
            if isinstance(q, dict) and isinstance(q.get("query"), str) and q["query"].strip():
                qi_sel, q_sel = qi, q
                break
        counterpart = None
        if qi_sel is not None:
            for qi, q in enumerate(queries):
                if qi != qi_sel and isinstance(q, dict) and isinstance(q.get("query"), str) and q["query"].strip():
                    counterpart = {"lang": q.get("lang"), "text": q["query"], "json_path": f"$.cases[{index_of[id(case)]}].queries[{qi}].query"}
                    break

        picked, seen = [], set()
        for k in sorted(keys):  # 字典序
            if k in seen:
                continue
            seen.add(k)
            if len(picked) >= MAX_KEYS_PER_PAIR:
                break
            if k not in member_index:
                continue
            mem = members[pid][member_index[k]]
            txt = mem.get("text")
            if not (isinstance(txt, str) and txt.strip()):
                continue
            picked.append((k, mem))
        selection_log.append({
            "pair_id": pid, "action": "selected", "cases_index": index_of[id(case)],
            "candidate_keys_total": len(keys), "keys_found_with_text": len(found_with_text),
            "candidate_keys_sorted_lexicographic_first3_picked": [k for k, _ in picked],
            "picked_count": len(picked),
            "not_found_or_empty_within_sorted_scan": len(keys) - len(found_with_text),
        })

        for k, mem in picked:
            ci = index_of[id(case)]
            mi = member_index[k]
            ck_index = keys.index(k)
            items.append({
                "item_id": f"HC{len(items) + 1:03d}",
                "pair_id": pid,
                "query": {"lang": q_sel.get("lang") if q_sel else None, "text": q_sel["query"] if q_sel else None},
                "query_bilingual_counterpart_for_reference": counterpart,
                "structured_filter": case.get("structured_filter"),
                "candidate_key": k,
                **excerpt(mem["text"]),
                "ai_translation_zh": None,
                "context_from_source": {f: mem.get(f) for f in CONTEXT_FIELDS if f in mem},
                "source": {
                    "cases_file": INPUTS["m4_cases"]["path"],
                    "pair_json_path": f"$.cases[{ci}]",
                    "query_json_path": f"$.cases[{ci}].queries[{qi_sel}].query" if qi_sel is not None else None,
                    "filter_json_path": f"$.cases[{ci}].structured_filter",
                    "candidate_key_json_path": f"$.cases[{ci}].candidate_keys[{ck_index}]",
                    "members_file": INPUTS["m4_candidate_members"]["path"],
                    "member_json_path": f"$.{pid}[{mi}]",
                    "text_json_path": f"$.{pid}[{mi}].text",
                    "context_json_paths": {f: f"$.{pid}[{mi}].{f}" for f in CONTEXT_FIELDS if f in mem},
                },
                "label": None,
                "topic_tags": None,
                "evidence_or_reason": None,
                "note": None,
            })
            if len(items) >= MAX_ITEMS:
                break
        if len(items) >= MAX_ITEMS:
            break

    if len(items) < MAX_ITEMS:
        shortage = []
        for e in selection_log:
            if e["action"] == "selected" and e["picked_count"] < MAX_KEYS_PER_PAIR:
                shortage.append(f"{e['pair_id']}: 仅 {e['picked_count']} 个候选可选中（candidate_keys 共 {e['candidate_keys_total']}，其中 {e['keys_found_with_text']} 个可在 candidate_members 找到且有非空正文）")
        for e in selection_log:
            if e["action"] != "selected":
                shortage.append(f"{e['pair_id']}: 跳过（{e['reason']}）")
    else:
        shortage = []
    return items, selection_log, shortage


def pair_order_note(cases_doc):
    pids = [c["pair_id"] for c in cases_doc["cases"]]
    nat = [c["pair_id"] for c in sorted(cases_doc["cases"], key=lambda c: natural_key(c["pair_id"]))]
    lex = sorted(pids)
    return {
        "rule": "按 pair_id 自然序（数字后缀按数值比较）升序，取前 4 个有真实候选的 pair",
        "pair_ids_in_file_order": pids,
        "pair_ids_natural_order": nat,
        "pair_ids_pure_lexicographic_order": lex,
        "note": "若按纯字符串字典序，前 4 个为 " + ", ".join(lex[:4]) + "；本包采用自然序，前 4 个为 " + ", ".join(nat[:4]) + "。两种顺序都记录在此供核对。",
    }


# ============================================================================
# 写出
# ============================================================================
def fmt_filter(f):
    if not isinstance(f, dict):
        return json.dumps(f, ensure_ascii=False)
    return "; ".join(f"{k}={'/'.join(v) if isinstance(v, list) else v}" for k, v in f.items())


def md_escape(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def bq(s, indent="  "):
    """多行文本逐行加 blockquote 前缀，保证换行后仍在引用块内。"""
    return ("\n" + indent + "> ").join(str(s).split("\n"))


def render_review_packet(items, input_stats, translations_meta):
    L = []
    L.append(f"# M7 人工标注规范 / 已暴露样例确认包 — review_packet.md")
    L.append("")
    L.append(f"- packet_id: `{PACKET_ID}`")
    L.append("- 身份：**human_confirmed=false · gold_status=AWAITING_HUMAN_INPUT · agent_prepared=true · exposed_cases=true · counts_as_heldout=false**")
    L.append("- 这些样例来自 M4 语义标签支持集 P1–P10，其查询与相关集早已公开（见 acceptance cases.json 的 blind_test_statement），**不是留出集、不是盲评**。")
    L.append("- 本包**不含任何人工标签**；每例的 label / topic_tags / evidence_or_reason / note 全部留空，等待真实人员填写。旧 AI 判断、模型互审、计划同意或「继续」均不算人工确认。")
    L.append("- 本包**不含任何 SQL 数值 gold**；SQL 数值正确性属于独立源 oracle，人工只确认问题含义/口径与候选评论的相关性。")
    L.append(f"- 样例数：{len(items)}（规则：pair_id 自然序前 {MAX_PAIRS} 个有真实候选的 pair；每 pair 取源中第一个非空 query；candidate_keys 字典序前 {MAX_KEYS_PER_PAIR} 个可在 candidate_members 找到且有非空已脱敏正文的唯一候选；上限 {MAX_ITEMS}）。")
    L.append("- 中文直译为本包准备 agent 用自身语言能力生成的 **AI 辅助直译**，仅供参考；葡语原文为准；译文不暗示任何相关/不相关判断。")
    L.append("")
    L.append("## 标注规则（待确认）")
    L.append("")
    L.append("1. **相关**：候选评论的已脱敏正文**本身**表达了该 query 所问的语义（对本单的投诉/赞扬）。结构化过滤命中（评分档/物流/月份/州吻合）**不构成**相关。")
    L.append("2. 同义不同表述按语义判，不按词面命中判；query 为中文而评论为葡语属正常跨语言情形。")
    L.append("3. 无法判断时选**不确定**并在 evidence_or_reason 写明原因（例如：文本含糊、缺少要素、语义边界）。源策略对自动标注设 default_on_uncertain=0（不相关）；人工是否沿用该默认，请一并确认。")
    L.append("4. 只依据给出的原文/译文与上下文判断，不参考任何模型推荐、排序或旧判断。")
    L.append("5. 规则出处：cases.json `$.relevance_policy.definition`（agent_assisted、human_confirmed=false）与技术方案 15.1/15.4（人工金标、金标不完备性须说明、自动评估不能替代人工核验）。")
    L.append("")
    L.append("## 样例")
    L.append("")
    for it in items:
        s = it["source"]
        tr = it.get("ai_translation_zh")
        L.append(f"### {it['item_id']}")
        L.append("")
        L.append(f"- **pair_id**：{it['pair_id']}")
        L.append(f"- **query（源中第一个非空 query，{it['query']['lang']}）**：{it['query']['text']}")
        cp = it.get("query_bilingual_counterpart_for_reference")
        if cp:
            L.append(f"  - 同 pair 另一语种 query（源中实际存在，供参考，{cp['lang']}）：{cp['text']}")
        L.append(f"- **structured_filter**：`{fmt_filter(it['structured_filter'])}`")
        L.append(f"- **candidate_key**：`{it['candidate_key']}`")
        L.append(f"- **评论原文（葡语，已脱敏，节选 ≤{MAX_TEXT_CHARS} 字符{ '，已截断' if it['text_truncated_to_300'] else '，未截断'}{ '，副本已掩码' if it['text_masking_applied'] else '，副本未额外掩码'}）**：")
        L.append(f"  > {bq(it['text_excerpt'])}")
        if tr and tr.get("text"):
            L.append(f"- **AI 辅助中文直译（{translations_meta.get('translator_note','')}；仅供参考，原文为准，不暗示标签）**：")
            L.append(f"  > {bq(tr['text'])}")
        else:
            L.append("- **AI 辅助中文直译**：（未提供；请以葡语原文为准）")
        ctx = " · ".join(f"{k}={v}" for k, v in it["context_from_source"].items())
        L.append(f"- **源中上下文（仅源中实际存在的非敏感字段）**：{ctx}")
        L.append(f"- **来源**：cases.json `{s['pair_json_path']}`（query `{s['query_json_path']}`；filter `{s['filter_json_path']}`；key `{s['candidate_key_json_path']}`）；candidate_members.json `{s['member_json_path']}`（text `{s['text_json_path']}`）；源文件 SHA 见 source_manifest.json")
        L.append("")
        L.append("**标注（全部空白，待真实人员填写）**")
        L.append("")
        L.append("- label（相关 / 不相关 / 不确定）：")
        L.append("- topic_tags（可选）：")
        L.append("- evidence_or_reason：")
        L.append("- note：")
        L.append("")
    return "\n".join(L)


def write_csv_template(items, path: Path):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\r\n")
        w.writerow(["packet_id", "item_id", "label", "topic_tags", "evidence_or_reason", "note"])
        for it in items:
            w.writerow([PACKET_ID, it["item_id"], "", "", "", ""])


def write_json(path: Path, obj):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def apply_translations(items, tr_path: Path):
    meta = {"file": tr_path.name, "ai_assisted": True, "original_prevails": True, "implies_label": False,
            "translator_note": "由准备本包的 agent 用自身语言能力生成，非人工、非翻译 API"}
    if not tr_path.is_file():
        return items, {**meta, "file": None, "applied": 0, "note": "未找到译文文件，packet 中 ai_translation_zh 保持 null"}
    with open(tr_path, "r", encoding="utf-8-sig") as f:
        tr = json.load(f)
    meta["translator_note"] = tr.get("translator_note", meta["translator_note"])
    meta["applied"] = 0
    for it in items:
        t = tr.get("items", {}).get(it["item_id"])
        if t and t.get("candidate_key") == it["candidate_key"] and t.get("text_zh", "").strip():
            it["ai_translation_zh"] = {"text": t["text_zh"], "ai_assisted": True, "original_prevails": True,
                                      "implies_label": False, "source": "prepared_by_agent_not_human"}
            meta["applied"] += 1
    return items, meta


# ============================================================================
# 模式
# ============================================================================
def mode_preview(args):
    before = stat_all_inputs()
    cases_doc = load_json("m4_cases")
    members_doc = load_json("m4_candidate_members")
    items, log, shortage = select_items(cases_doc, members_doc)
    out = {"pair_order": pair_order_note(cases_doc), "selection_log": log, "shortage": shortage,
           "items": [{k: it[k] for k in ("item_id", "pair_id", "candidate_key", "text_excerpt", "text_original_length_chars",
                                          "text_truncated_to_300", "text_masking_applied")} for it in items]}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def build(args):
    before = stat_all_inputs()
    for k, v in before.items():
        if not v["exists"]:
            print(f"STOP: input missing: {k} -> {v['path']}", file=sys.stderr)
            return 2
    cases_doc = load_json("m4_cases")
    members_doc = load_json("m4_candidate_members")
    acc_doc = load_json("acceptance_cases")  # 仅取元数据三字段，见 exposed_evidence
    acc_meta = {k: acc_doc.get(k) for k in ("label_source", "human_confirmed", "blind_test_statement")}
    del acc_doc
    items, log, shortage = select_items(cases_doc, members_doc)
    items, tr_meta = apply_translations(items, WORKDIR / args.translations)
    after = stat_all_inputs()
    sha_match = all(before[k]["sha256"] == after[k]["sha256"] and before[k]["size_bytes"] == after[k]["size_bytes"] for k in before)

    review = render_review_packet(items, before, tr_meta)
    (WORKDIR / "review_packet.md").write_text(review, encoding="utf-8", newline="\n")
    write_csv_template(items, WORKDIR / "annotation_template.csv")

    relevance_policy = cases_doc.get("relevance_policy") if isinstance(cases_doc.get("relevance_policy"), dict) else {}
    packet = {
        "packet_id": PACKET_ID,
        "title": "M7 人工标注规范 / 已暴露样例确认包",
        "human_confirmed": False,
        "gold_status": "AWAITING_HUMAN_INPUT",
        "agent_prepared": True,
        "exposed_cases": True,
        "counts_as_heldout": False,
        "contains_sql_numeric_gold": False,
        "self_declared_not_blind_evaluation": True,
        "annotation_fields_all_empty": True,
        "label_vocabulary": ["相关", "不相关", "不确定"],
        "item_count": len(items),
        "selection_rule": {
            "pair_order": pair_order_note(cases_doc),
            "pairs_taken": MAX_PAIRS,
            "query_rule": "每 pair 取源中 queries 列表第一个非空 query 文本",
            "candidate_rule": f"candidate_keys 按字典序，取前 {MAX_KEYS_PER_PAIR} 个可在 candidate_members 找到且有非空已脱敏正文的唯一 candidate",
            "max_items": MAX_ITEMS,
            "text_excerpt_max_chars": MAX_TEXT_CHARS,
            "shortage_explanation": shortage or None,
            "selection_log": log,
        },
        "rule_under_confirmation": {
            "relevance_policy_definition_from_source": relevance_policy.get("definition"),
            "relevance_policy_default_on_uncertain_from_source": relevance_policy.get("default_on_uncertain"),
            "relevance_policy_bilingual_pairs_share_relevant": relevance_policy.get("bilingual_pairs_share_relevant"),
            "relevance_policy_note": "default_on_uncertain 是源策略对自动标注的默认处理；人工标注允许选「不确定」，是否沿用该默认由实际人员确认",
            "relevance_policy_source": {"file": INPUTS["m4_cases"]["path"], "json_path": "$.relevance_policy.definition",
                                        "source_label_source": cases_doc.get("label_source"), "source_human_confirmed": cases_doc.get("human_confirmed")},
            "tech_spec_references": [
                {"file": INPUTS["tech_spec"]["path"], "section": "15.1 评估总体原则", "point": "人工可复核金标集；测试集冻结；禁止把测试问题及答案写入 KB/Prompt 示例"},
                {"file": INPUTS["tech_spec"]["path"], "section": "15.2 建议测试集", "point": "评论主题人工集 200–400 条（完整版本目标而非已收集数据）；近义问题按组拆分避免开发/测试重复"},
                {"file": INPUTS["tech_spec"]["path"], "section": "15.4 RAG 评估", "point": "Recall@K 依赖相关证据人工标注；金标不完备须说明；自动评估不能替代人工核验；中文问/葡语评论单独计算跨语言子集召回"},
                {"file": INPUTS["tech_spec"]["path"], "section": "15.8 T11", "point": "中文提问与葡语评论：召回相关原文并正确标注译文"},
                {"file": INPUTS["tech_spec"]["path"], "section": "16.1 M7 / 16.3 G6", "point": "M7 评估与交付：独立测试；G6 独立测试已运行，风险与缺陷公开"},
            ],
            "human_confirmation_clause": {"file": INPUTS["delivery_agreement"]["path"], "section": "V1.0.0 完成条件 第4条 原 M7 完成",
                                          "text": "留出集和真实人工确认、SQL/RAG/Agent 与安全评估、消融及 Doris/MySQL 对照保留原要求；人工记录由实际人员提供，不用 AI 结果冒充。尚需人工参与的事项单独列出，其他工作继续。"},
        },
        "ai_translation": tr_meta,
        "exposed_evidence": {
            "file": INPUTS["acceptance_cases"]["path"],
            "fields_read": ["$.label_source", "$.human_confirmed", "$.blind_test_statement"],
            "label_source": acc_meta.get("label_source"),
            "human_confirmed": acc_meta.get("human_confirmed"),
            "blind_test_statement": acc_meta.get("blind_test_statement"),
            "note": "该声明写明旧 M4 二十题（P1–P10 中/葡）的评论语义检索与 ranked 相关集已公开，仅作回归；故本包样例属已暴露校准样例，不计入留出集。构建时只读取上述三个元数据字段，不读 cases[].expected 等任何数值。",
        },
        "inputs": before,
        "inputs_sha_before_after_match": sha_match,
        "fields_excluded_from_user_packet": [
            "cases[].relevant_keys", "cases[].judgments.*", "cases[].uncertain_or_disputed",
            "cases[].theme", "cases[].candidate_selection",
            "acceptance_cases.cases[].expected / numeric_refs / query_plan_expect", "任何 oracle 结果或预测相关性/置信度/排序分数",
        ],
        "fields_excluded_note": "构建阶段从不访问上述字段；finalize 的泄露守卫仅读取 judgments.reason/evidence 以断言其不出现在输出中，不复制到任何文件",
        "reply_format": "确认人标识｜确认时间｜HC001｜相关/不相关/不确定｜可选主题｜证据/理由",
        "items": items,
    }
    write_json(WORKDIR / "packet.json", packet)

    outputs_names = ["README.md", "review_packet.md", "annotation_template.csv", "packet.json", "source_manifest.json",
                     "build_packet.py", "ai_translations.json", "execution_report.json", "execution_report.md", "evidence_manifest.json"]
    manifest = {
        "packet_id": PACKET_ID,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "inputs": {k: {**before[k], "sha256_after_read": after[k]["sha256"], "size_after_read": after[k]["size_bytes"],
                       "sha_before_after_match": before[k]["sha256"] == after[k]["sha256"]} for k in before},
        "input_path_discrepancy": {
            "m5_source_oracles": {"task_stated_path": INPUTS["m5_source_oracles"]["task_stated_path"],
                                   "task_stated_path_exists": Path(INPUTS["m5_source_oracles"]["task_stated_path"]).exists(),
                                   "actual_path_read": INPUTS["m5_source_oracles"]["path"],
                                   "note": "任务给出的 oracle 目录不存在；实际文件位于 evaluation/commerce/cases/oracle/，仅读文件头 docstring，未运行、未取数值。"},
        },
        "selection_relationships": [
            {"item_id": it["item_id"], "pair_id": it["pair_id"], "candidate_key": it["candidate_key"], **it["source"]} for it in items
        ],
        "text_copy_records": [
            {"item_id": it["item_id"], "candidate_key": it["candidate_key"],
             "text_json_path": it["source"]["text_json_path"],
             "text_original_length_chars": it["text_original_length_chars"],
             "text_excerpt_length_chars": it["text_excerpt_length_chars"],
             "truncated_to_300": it["text_truncated_to_300"],
             "masking_applied": it["text_masking_applied"], "masking_records": it["text_masking_records"],
             "ai_translation_zh_provided": bool(it.get("ai_translation_zh"))}
            for it in items
        ],
        "outputs": outputs_names,
        "outputs_note": "输出文件 SHA/字节见 evidence_manifest.json（避免自引用 hash 循环；evidence_manifest.json 自身不在其中）",
    }
    write_json(WORKDIR / "source_manifest.json", manifest)
    print(f"BUILD OK items={len(items)} pairs={sum(1 for e in log if e['action']=='selected')} translations={tr_meta.get('applied',0)} sha_match={sha_match}")
    return 0


def leak_check(cases_doc, members_doc, outputs_text):
    """仅用于证明未泄露：读取禁止字段的字符串，断言其不出现在任何输出中；不复制到任何文件。

    judgments.evidence 常是评论原文（candidate_members.text，白名单字段）的逐字引用；这类引用
    与白名单正文重合，不构成独立判断文本，按"引用评论原文"计数后跳过字符串比对。
    judgments.reason（模型判断理由）与不引用原文的 evidence 全部参与比对。
    """
    reason_strings, evidence_strings, quoted_review_text = set(), set(), 0
    for c in cases_doc["cases"]:
        pid = c["pair_id"]
        mem_text_by_key = {m.get("key"): m.get("text") for m in members_doc.get(pid, []) if isinstance(m, dict)}
        for k, v in (c.get("judgments") or {}).items():
            if not isinstance(v, dict):
                continue
            r, ev = v.get("reason"), v.get("evidence")
            if isinstance(r, str) and len(r) >= 6:
                reason_strings.add(r)
            if isinstance(ev, str) and len(ev) >= 6:
                mt = mem_text_by_key.get(k)
                if isinstance(mt, str) and ev in mt:
                    quoted_review_text += 1
                else:
                    evidence_strings.add(ev)
    judge_strings = reason_strings | evidence_strings
    hits = []
    for name, text in outputs_text.items():
        for s in judge_strings:
            if s in text:
                hits.append({"output": name, "leaked_fragment": s[:40]})
    return {"judgment_reason_strings_checked": len(reason_strings),
            "judgment_evidence_strings_not_quoting_review_text_checked": len(evidence_strings),
            "judgment_evidence_strings_that_quote_review_text_skipped": quoted_review_text,
            "leaks_found": hits,
            "relevant_keys_membership": "包中不出现 relevant_keys 字段；item 的 candidate_key 取自 candidate_keys 字典序，与 relevant_keys 无关（见 selection_log）"}


def finalize(args):
    before = stat_all_inputs()
    cases_doc = load_json("m4_cases")
    members_doc = load_json("m4_candidate_members")
    outputs = ["README.md", "review_packet.md", "annotation_template.csv", "packet.json", "source_manifest.json",
               "build_packet.py", "ai_translations.json"]
    man = json.loads((WORKDIR / "source_manifest.json").read_text(encoding="utf-8"))
    pk = json.loads((WORKDIR / "packet.json").read_text(encoding="utf-8"))
    sha_match = all(man["inputs"][k]["sha256"] == before[k]["sha256"] for k in before)
    outputs_text = {n: (WORKDIR / n).read_text(encoding="utf-8-sig", errors="replace") for n in outputs if (WORKDIR / n).is_file()}
    lk = leak_check(cases_doc, members_doc, outputs_text)

    # 人工字段全空检查
    csv_rows = list(csv.reader((WORKDIR / "annotation_template.csv").read_text(encoding="utf-8-sig").splitlines()))
    csv_empty = all(r[2:] == ["", "", "", ""] for r in csv_rows[1:])
    pk_empty = all(it["label"] is None and it["topic_tags"] is None and it["evidence_or_reason"] is None and it["note"] is None for it in pk["items"])
    csv_bom = (WORKDIR / "annotation_template.csv").read_bytes()[:3] == b"\xef\xbb\xbf"

    env = {k: os.environ.get(k) for k in ("DSH_SESSION_ID", "DSH_PROFILE", "DSH_HOME")}
    agent = {
        "name": "lead",
        "role_claimed_by_task": "原生 DSH-pro（任务指派；agent 无法独立核验自身型号）",
        "harness_env_verified": {k: v for k, v in env.items()},
        "session_id": env.get("DSH_SESSION_ID"),
        "provider": args.provider or None,
        "model": args.model or None,
        "tier": args.tier or None,
        "actual_turn": args.actual_turn or None,
        "system_prompt_statement": {
            "harness": "DeepSeek Harness",
            "model_claimed": "glm-5.4",
            "verification": "仅为宿主系统提示词自述，agent 无法独立核验；不作为已核 provider/model 写入",
        },
        "metadata_note": "session_id/profile 来自宿主环境变量 DSH_*（已核）；provider/model/tier/actual_turn 未经参数传入时为 null，由 root 根据 job 记录填写，不伪造。",
    }
    outputs = ["README.md", "review_packet.md", "annotation_template.csv", "packet.json", "source_manifest.json",
               "build_packet.py", "ai_translations.json"]
    outs = [{"name": n, "exists": (WORKDIR / n).is_file(), "size_bytes": (WORKDIR / n).stat().st_size if (WORKDIR / n).is_file() else None}
            for n in outputs]
    prior = {**PRIOR_SHA_OBSERVATION,
             "matches_build_sha": {k: PRIOR_SHA_OBSERVATION["values"][k] == man["inputs"][k]["sha256"] for k in PRIOR_SHA_OBSERVATION["values"]}}
    report = {
        "packet_id": PACKET_ID,
        "status": "ready_for_review",
        "stopped_writing": True,
        "self_review": "not_self_reviewed_passed（本 agent 不自审通过；待独立原生 Flash 只读核）",
        "human_confirmed": False,
        "gold_status": "AWAITING_HUMAN_INPUT",
        "agent_prepared": True,
        "exposed_cases": True,
        "counts_as_heldout": False,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "agent": agent,
        "interface": {
            "workspace": str(WORKDIR),
            "workspace_kind": "隔离产物工作区，非 git worktree；仅写本目录",
            "e_drive_writes": "无（仅读取输入文件）",
            "no_db_sql_http_model_api_probe": True,
            "no_oracle_run": True,
            "no_network": True,
            "no_commit_push": True,
            "python": sys.version.split()[0],
            "build_script": "build_packet.py（纯 stdlib，不导入产品模块）",
        },
        "selection_counts": {
            "items": len(pk["items"]),
            "pairs_selected": sum(1 for e in pk["selection_rule"]["selection_log"] if e["action"] == "selected"),
            "per_pair": {e["pair_id"]: e["picked_count"] for e in pk["selection_rule"]["selection_log"] if e["action"] == "selected"},
            "shortage_explanation": pk["selection_rule"]["shortage_explanation"],
            "ai_translations_applied": pk["ai_translation"].get("applied", 0),
            "text_truncated_items": sum(1 for it in pk["items"] if it["text_truncated_to_300"]),
            "text_masked_items": sum(1 for it in pk["items"] if it["text_masking_applied"]),
        },
        "input_sha_consistency": {"build_time_before_after_match": man["inputs"] and all(v["sha_before_after_match"] for v in man["inputs"].values()),
                                  "finalize_time_match_build_sha": sha_match,
                                  "per_input": {k: {"build_sha256": man["inputs"][k]["sha256"], "finalize_sha256": before[k]["sha256"]} for k in before},
                                  "prior_observation_by_agent": prior},
        "checks": {
            "csv_human_fields_all_empty": csv_empty,
            "csv_has_utf8_bom": csv_bom,
            "csv_rows": len(csv_rows) - 1,
            "packet_json_human_fields_all_null": pk_empty,
            "packet_json_identity_flags": {k: pk[k] for k in ("human_confirmed", "gold_status", "agent_prepared", "exposed_cases", "counts_as_heldout", "contains_sql_numeric_gold")},
            "leak_check": lk,
            "leak_check_passed": len(lk["leaks_found"]) == 0,
        },
        "outputs": outs,
        "outputs_note": "execution_report.json/.md 与 evidence_manifest.json 的字节/SHA 记录在 evidence_manifest.json（避免自引用）",
        "boundaries": [
            "本包是已暴露校准样例确认包，不是独立留出集/盲评；后续真正未暴露留出集另建。",
            "本包不含任何人工标签；人工确认须由实际人员回复，由后续 root 记录原文/时间/包 SHA。",
            "本包不含任何新 SQL 数值 gold；SQL 数值正确性属于独立源 oracle。",
            "本包不代表 V1/M7 完成或通过；human_gold 尚不可用。",
        ],
    }
    write_json(WORKDIR / "execution_report.json", report)
    md = [f"# execution_report — {PACKET_ID}", "",
          f"- status: **{report['status']}** · stopped_writing: {report['stopped_writing']} · self_review: {report['self_review']}",
          f"- 身份：human_confirmed={report['human_confirmed']} · gold_status={report['gold_status']} · agent_prepared={report['agent_prepared']} · exposed_cases={report['exposed_cases']} · counts_as_heldout={report['counts_as_heldout']}",
          f"- agent: name=lead · session_id={agent['session_id']} · provider={agent['provider']} · model={agent['model']} · tier={agent['tier']} · actual_turn={agent['actual_turn']}",
          f"  - {agent['metadata_note']}",
          f"- 选择计数：items={report['selection_counts']['items']} · pairs={report['selection_counts']['pairs_selected']} · per_pair={report['selection_counts']['per_pair']} · 译文={report['selection_counts']['ai_translations_applied']} · 截断={report['selection_counts']['text_truncated_items']} · 掩码={report['selection_counts']['text_masked_items']}",
          f"- 输入 SHA：构建前后一致={report['input_sha_consistency']['build_time_before_after_match']} · finalize 复核一致={sha_match}",
          f"- 检查：CSV 人工字段全空={csv_empty} · CSV BOM={csv_bom} · packet.json 人工字段全 null={pk_empty} · 旧判断泄露检查通过={report['checks']['leak_check_passed']}（比对 {lk['judgment_reason_strings_checked']} 条 judgment.reason 与 {lk['judgment_evidence_strings_not_quoting_review_text_checked']} 条非引用原文的 judgment.evidence；另 {lk['judgment_evidence_strings_that_quote_review_text_skipped']} 条 evidence 为评论原文逐字引用，与白名单正文重合，不作比对）",
          "- 边界：" + "；".join(report['boundaries']),
          "", "输出字节与 SHA 见 evidence_manifest.json（execution_report 自身由 evidence_manifest 记录）。", ""]
    (WORKDIR / "execution_report.md").write_text("\n".join(md), encoding="utf-8", newline="\n")

    ev_names = outputs + ["execution_report.json", "execution_report.md"]
    ev = {"packet_id": PACKET_ID, "generated_at_utc": datetime.now(timezone.utc).isoformat(),
          "self_reference_note": "evidence_manifest.json 不含自身 hash，避免自引用循环",
          "inputs": {k: {"path": before[k]["path"], "size_bytes": before[k]["size_bytes"], "sha256": before[k]["sha256"]} for k in before},
          "outputs": [{"name": n, "size_bytes": (WORKDIR / n).stat().st_size, "sha256": sha256_file(WORKDIR / n)} for n in ev_names if (WORKDIR / n).is_file()]}
    write_json(WORKDIR / "evidence_manifest.json", ev)
    print(f"FINALIZE OK items={len(pk['items'])} sha_match={sha_match} csv_empty={csv_empty} pk_empty={pk_empty} bom={csv_bom} leaks={len(lk['leaks_found'])}")
    return 0 if (sha_match and csv_empty and pk_empty and csv_bom and not lk["leaks_found"]) else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--finalize", action="store_true")
    ap.add_argument("--translations", default="ai_translations.json")
    ap.add_argument("--provider"); ap.add_argument("--model"); ap.add_argument("--tier"); ap.add_argument("--actual-turn")
    a = ap.parse_args()
    if a.preview:
        return mode_preview(a)
    if a.build:
        return build(a)
    if a.finalize:
        return finalize(a)
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
