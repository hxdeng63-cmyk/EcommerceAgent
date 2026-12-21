# -*- coding: utf-8 -*-
"""M6-B3 candidate r4: services/m6_review_execution_v2.py — bounded REAL executor primitives (plan binding, load apply+readback, RF pagination, mutation gate, post-GET release). REVIEW CODE ONLY.

所有权：M6-B3 候选源 r4（producer session-97d04c99-5270-4a8a-b1b7-a1de45995953 / actual_turn 2）。live app 不导入；本阶段**绝不**调用任何真实 DB/RF/profile 写连接
（operator 的 fixture 适配器注入同一执行面；生产适配器只在精确 root 许可下懒构造）。

r4 修订（在 r3 IC2/IC3/IC4/IC6 之上）：
  * 计划绑定：grant 绑定 **顶层 execution_plan.json 的精确文件字节 SHA**；子计划（load / index_actions / index_identity / planned_statements / **inputs** / **probe**）
    在装载时**独立重算 canonical digest** 并与计划内记录比对；任何可变 `plan_sha` 字段都不作为期望值。期望 CV/IV 来自**已批准的调用方计划**，不取 grant 自值。
  * 输入见证：`verify_plan_inputs(plan, corpus_dir)` 在任何连接之前重算 corpus_manifest / accepted_keys / sanitized_reviews / 每个批文件的字节 SHA，并与计划比对；
    批文件内容（keys/entries/batch_sha256）重核；records 集合必须恰为批 keys 并集。
  * 装载：批内精确 keys 全部携带；缺记录 → 拒绝（绝不静默跳过）；统一 mysql.connector `%s` 占位；源/脱敏/父/批字段正确；
    每批装完后 **reader** 回读精确 keys/计数/去重/版本/textSHA，全部相等才标 loaded；**幂等恢复**（resume=True）：先 reader 读已存在行并逐字段核等（不等 → resume_mismatch，
    绝不 DELETE/替换/跳过未核实行），只对缺失 keys INSERT；回读失败/批失败 → 停止、不发布、receipt 保留真实尝试状态；`batch_guard` **必填**（无 None 旁路）。
  * RF 分页：枚举**唯一实际 document/chunk ID**；同名不同 ID = 冲突（拒绝，不是去重）；稳定排序 + 短页完成 + 重复/矛盾页检测 + cap 显式；保留 ID/name/content 映射；
    核每批 name/key/ID 子集 vs 累计 owned 并集；一评一 chunk + 精确 header/body/source SHA；不从 list-only SDK 猜总数。
  * 每个 mutation RPC（含 async_parse_documents）调用前都核**精确 grant 动作 + 真实时钟 expiry**（MutationGate 缺省 now_fn = 系统 UTC）；过期后可轮询/读记录结果，但不能再发起 mutation。
  * 发布授权（post-GET）与预索引执行许可分离：最终 root 批准绑定**不可变 release PAYLOAD 摘要**（实际 dataset/doc/chunk ID + metadata/source binding + parent/CV/IV）；
    auth envelope 字段被排除出 payload 以避免 hash 环；pointer.binding_sha / manifest / binding 内容 hash 对 root 批准 payload 校验；`reconstruct_release_payload`
    从版本目录文件重建 payload（读者侧同样核：被替换的 dataset/binding 即使本地 hash 自洽也拒绝）；缺 binding → 拒绝。
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
from datetime import datetime, timezone
from pathlib import Path

EXEC_RULE = "m6-execution-v4"
RELEASE_PAYLOAD_RULE = "m6-release-payload@1"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
KEY_RE = re.compile(r"^rk_[0-9a-f]{16}_[0-9]{6}$")
DOC_PAGE_SIZE = 100
CHUNK_PAGE_SIZE = 30
UPLOAD_DOCS_PER_CALL = 40
PARSE_DOCS_PER_CALL = 100
MAX_PAGES = 10000
POLL_CAP_S = 2700
POLL_INTERVAL_S = 5
PROBE_KEYS_MAX = 3
# (revision15) RF dataset create wire contract for the running server VERSION v1.0.0-484-g70ed4c95d (upstream 70ed4c95d, cached public handler/service tests):
# the create handler allowlists exactly these fields and REQUIRES parse_type (BuiltIn = 1) + a registry-resolvable parser_id; the installed SDK 0.26
# create_dataset sends avatar/description/chunk_method (rejected) and omits both required fields. Bound into the plan and validated BEFORE adapters.
RF_CREATE_WIRE_CONTRACT = {
    "server_version": "v1.0.0-484-g70ed4c95d", "upstream_commit": "70ed4c95d", "path": "/datasets", "method": "POST",
    "allowlist": ["name", "embedding_model", "parser_config", "language", "permission", "parser_id", "pipeline_id", "pipeline_version_id", "parse_type"],
    "required": ["name", "parse_type", "parser_id"], "parse_type_builtin": 1, "parser_id": "general", "parser_id_from_chunk_method": {"naive": "general"},
    "forbidden_sdk_fields": ["avatar", "description", "chunk_method"], "transport": "existing instance bounded transport (self.rf.post); no fallback/probe/discovery/retry",
    "response": "code == 0 and data.id required; otherwise controlled refusal with the numeric operation code only",
}


# (revision16, ROOT-R15-SCOPED-PARSER-CONFIG-SEMANTICS) The running server (upstream 70ed4c95d, cached dataset_helpers.go) DROPS every unscoped
# (flat) parser_config key and merges the general pipeline DSL defaults (cached ingestion_pipeline_general.json). The legacy plan's flat keys therefore
# never reach the components. This table is the EXACT component-scoped translation of the plan's logical parser settings for fixed plain-text .txt input.
# Legacy logical setting -> scoped key (component IDs pinned from the cached general DSL):
#   chunk_token_num: 512           -> GeneralChunker:SixApplesFall.chunk_token_size = 512          (same meaning)
#   delimiter: "\n"               -> GeneralChunker:SixApplesFall.delimiters = ["\n"]             (overrides the DSL default ["\n","!","?",";","。","；","！","？"]: newline-only is kept)
#   overlapped_percent 0 / children_delimiters [] : DSL defaults already equal the legacy intent (no overlap, no child splitting) -> not sent, VERIFIED by readback
#   layout_recognize: Plain Text   -> NOT APPLICABLE for fixed .txt input: Parser:HipSignsRhyme has no layout_recognize for text&code (layout/DeepDOC applies to pdf/image)
#   html4excel: false              -> NOT APPLICABLE: spreadsheet-only option; input is .txt
#   raptor: {use_raptor: false}    -> NOT APPLICABLE as a key: the general DSL has no raptor component; extra transforms come from Extractor:AutoExtractDefault
#                                    whose DSL defaults are keywords.top_n 0 / questions.top_n 0 / tags.top_n 0 / summary.enabled false / metadata.enabled false
#                                    -> nothing is enabled by defaults; these are VERIFIED by readback (critical: no unexpected transform)
#   task_page_size: 200            -> NOT APPLICABLE: legacy python parser batch size, not a component parameter of this Go pipeline
# Critical settings that MUST be observed on the created dataset (GET) before upload/parse: chunk_token_size 512, delimiters == ["\n"],
# overlapped_percent 0, children_delimiters [], extractor keywords/questions/tags top_n 0, summary.enabled false, metadata.enabled false, parser_id general.
PARSER_WIRE_TRANSLATION = {
    "schema": "m6-parser-wire-translation@1", "server_version": "v1.0.0-484-g70ed4c95d", "upstream_commit": "70ed4c95d", "parser_id": "general",
    "dsl_source": "Temp/mc_root/M6_B3_probe_v4_server_contract/ingestion_pipeline_general.json", "dsl_source_sha256": "5e26b32aee307aa2fa097ace412fc0082a35aa1151778cf1da6712fbe03a3129",
    "components": {"chunker": "GeneralChunker:SixApplesFall", "extractor": "Extractor:AutoExtractDefault", "tokenizer": "Tokenizer:LegalReadersDecide", "parser": "Parser:HipSignsRhyme"},
    "legacy_to_scoped": {"chunk_token_num": "GeneralChunker:SixApplesFall.chunk_token_size", "delimiter": "GeneralChunker:SixApplesFall.delimiters"},
    "scoped_settings": {"GeneralChunker:SixApplesFall": {"chunk_token_size": 512, "delimiters": ["\n"]}},
    "legacy_not_applicable": {
        "layout_recognize": "fixed .txt input: Parser:HipSignsRhyme text&code has no layout_recognize (layout/DeepDOC applies to pdf/image)",
        "html4excel": "spreadsheet-only option; input is .txt",
        "raptor": "no raptor component in the general DSL; extra transforms are Extractor:AutoExtractDefault keywords/questions/tags top_n 0 + summary/metadata disabled by DSL default (verified by readback)",
        "task_page_size": "legacy python parser batch size; not a component parameter of this pipeline"},
    "expected_critical_readback": {"parser_id": "general", "GeneralChunker:SixApplesFall": {"chunk_token_size": 512, "delimiters": ["\n"], "overlapped_percent": 0, "children_delimiters": []},
                                   "Extractor:AutoExtractDefault": {"keywords": {"top_n": 0}, "questions": {"top_n": 0}, "tags": {"top_n": 0}, "summary": {"enabled": False}, "metadata": {"enabled": False}}},
    "policy": "send only scoped keys; verify critical settings on the created dataset via GET BEFORE upload/parse; wrong/missing/tampered -> controlled stop, no extra query/retry/cleanup",
}


def parser_wire_translation(plan: dict) -> dict:
    """(revision16) the plan must carry EXACTLY the frozen parser_config wire translation (schema / version / component IDs / legacy mapping /
    not-applicable reasons / expected critical readback). Drift or absence -> ExecutionRefused BEFORE any adapter."""
    if plan.get("parser_wire_translation") != PARSER_WIRE_TRANSLATION:
        raise ExecutionRefused("parser_wire_translation_mismatch", "plan parser_wire_translation != frozen translation")
    if plan.get("parser_readback_rule") != PARSER_READBACK_RULE:
        raise ExecutionRefused("parser_readback_rule_mismatch", "plan parser_readback_rule != frozen projection rule")
    return dict(PARSER_WIRE_TRANSLATION)


def scoped_parser_config(plan: dict, tr: dict | None = None) -> dict:
    """Translate the plan's logical (flat) parser_config into component-scoped keys. Only the two meaningful legacy keys are sent; every other
    legacy key must be listed as not applicable (otherwise the translation is incomplete -> refuse)."""
    tr = tr or parser_wire_translation(plan)
    flat = dict((plan.get("index_identity") or {}).get("parser_config") or {})
    out: dict = {}
    for k, scoped in tr["legacy_to_scoped"].items():
        if k not in flat:
            raise ExecutionRefused("parser_translation_incomplete", f"plan parser_config lacks legacy key {k!r}")
        node, field = scoped.split(".", 1)
        v = flat[k]
        if field == "delimiters":                                               # the component field is a LIST; the legacy scalar delimiter becomes a one-element list
            v = list(v) if isinstance(v, (list, tuple)) else [str(v)]
        out.setdefault(node, {})[field] = v
    for k in flat:
        if k not in tr["legacy_to_scoped"] and k not in tr["legacy_not_applicable"]:
            raise ExecutionRefused("parser_translation_incomplete", f"legacy key {k!r} has neither a scoped mapping nor a not-applicable reason")
    return out


# (revision18, ROOT-R17 CRITICAL PROJECTION) The real server (probe-v5, root V34 audit) applies the general DSL with EXTRA default fields that the cached DSL
# summary omitted: Extractor tags.tag_file_id="" , metadata.metadata=[] / built_in_metadata=[], llm_id non-empty, GeneralChunker image/table_context_size,
# parent_child, File, Parser, Tokenizer nodes. The former whole-node "==" compared the nested critical SUBSET as a whole object and refused these benign extras.
# Rule: recursively project ONLY the REQUIRED expected leaves; presence + exact type (bool is not int) + exact value; extra observed fields outside the
# projection are tolerated. Missing / wrong / tampered critical leaves still fail closed. Mismatch output = path + type only (never observed values).
PARSER_READBACK_RULE = {"schema": "m6-parser-readback-projection@2", "projection": "required_expected_leaves", "type_check": "exact (bool is not int)", "extras_outside_projection": "tolerated",
                        "mismatch_output": "path+type only", "witness": "matching projection subset + full observed config digest", "matrix_version": PARSER_WIRE_TRANSLATION["schema"]}


def _leaf_type(v) -> str:
    if isinstance(v, bool): return "bool"
    if isinstance(v, int): return "int"
    if isinstance(v, float): return "float"
    if isinstance(v, str): return "str"
    if isinstance(v, list): return "list"
    if isinstance(v, dict): return "dict"
    return "none" if v is None else type(v).__name__


def _project_mismatch(expected: object, observed: object, path: str, out: list) -> None:
    """Recursively require every expected leaf under `path`; extra observed keys are tolerated (not compared). Appends 'path:type' entries (no values)."""
    if isinstance(expected, dict):
        if not isinstance(observed, dict):
            out.append(f"{path}:expected_dict_observed_{_leaf_type(observed)}"); return
        for k, sub in expected.items():
            if k not in observed:
                out.append(f"{path}.{k}:missing"); continue
            _project_mismatch(sub, observed[k], f"{path}.{k}", out)
        return
    if isinstance(expected, list):
        if not isinstance(observed, list):
            out.append(f"{path}:expected_list_observed_{_leaf_type(observed)}"); return
        if len(observed) != len(expected):
            out.append(f"{path}:len_{len(observed)}_expected_{len(expected)}"); return
        for i, (e_i, o_i) in enumerate(zip(expected, observed)): _project_mismatch(e_i, o_i, f"{path}[{i}]", out)
        return
    # leaf: presence (already), exact type (bool is not int), exact value
    if _leaf_type(expected) != _leaf_type(observed):
        out.append(f"{path}:type_{_leaf_type(observed)}_expected_{_leaf_type(expected)}"); return
    if observed != expected:
        out.append(f"{path}:value_mismatch")


def verify_parser_readback(observed: dict, tr: dict | None = None) -> dict:
    """Compare the server-OBSERVED parser_config (GET dataset) against the expected critical settings. Returns a safe witness
    {ok, expected, observed_subset, mismatch}. Missing/wrong -> ExecutionRefused('parser_readback_mismatch') (fail closed; caller stops)."""
    tr = tr or PARSER_WIRE_TRANSLATION
    exp = tr["expected_critical_readback"]; observed = observed or {}
    if not isinstance(observed, dict):
        raise ExecutionRefused("parser_readback_mismatch", "observed:type_not_dict")
    # (revision18) recursive REQUIRED-LEAF projection over the WHOLE expected tree (parser_id is a leaf): extras outside the projection are tolerated;
    # missing / wrong type (bool is not int) / wrong value fail closed with PATH + TYPE only (never an observed value or secret in the detail).
    mismatch: list = []
    _project_mismatch(exp, observed, "observed", mismatch)
    if mismatch:
        raise ExecutionRefused("parser_readback_mismatch", "critical parser settings mismatch/missing: " + ",".join(mismatch)[:200])
    def _project(e, o):
        if isinstance(e, dict): return {k: _project(v, (o or {}).get(k)) for k, v in e.items()}
        if isinstance(e, list): return [_project(ei, oi) for ei, oi in zip(e, o)]
        return o
    subset = _project(exp, observed)                                      # the MATCHING projection only (safe witness)
    return {"ok": True, "expected": exp, "observed_subset": subset, "digest": digest(subset), "full_config_sha256": digest(observed), "rule": PARSER_READBACK_RULE["schema"]}


def rf_create_wire_contract(plan: dict) -> dict:
    """(revision15) the plan must carry EXACTLY the frozen create wire contract (allowlist / required / parse_type / parser_id alias). Any drift ->
    ExecutionRefused BEFORE any adapter access. Returns the validated contract for the port."""
    got = plan.get("rf_create_wire_contract")
    if got != RF_CREATE_WIRE_CONTRACT:
        raise ExecutionRefused("rf_create_contract_mismatch", "plan rf_create_wire_contract != frozen create wire contract")
    # the only bound translation is the operator's legacy chunk_method 'naive' -> canonical builtin 'general' (alias; no semantics switch);
    # index_identity / index_version are untouched by this contract (it lives at the plan top level, not inside the content-addressed identity)
    if RF_CREATE_WIRE_CONTRACT["parser_id_from_chunk_method"] != {"naive": "general"} or RF_CREATE_WIRE_CONTRACT["parser_id"] != "general":
        raise ExecutionRefused("rf_create_contract_mismatch", "parser translation is not the single bound naive->general alias")
    return dict(RF_CREATE_WIRE_CONTRACT)
PROBE_RULE = "sha256('m6-probe-v1|' + review_key) ascending over batch 0 keys; reused in batch 0 (never re-uploaded)"
DOC_NAMING = "m6r_<review_key>.txt"
# auth envelope：这些字段**不**进入 release payload digest（避免 hash 环）
AUTH_ENVELOPE_FIELDS = ("auth_sha256", "record_sha256", "sha256", "issued_at", "approved_at", "signature", "pointer_version", "released_at")


class ExecutionRefused(Exception):
    def __init__(self, code: str, detail: str = "", context: dict | None = None):
        super().__init__(f"{code}: {detail}"[:400])
        self.code, self.detail, self.context = code, str(detail)[:240], context or {}


def _canon(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def digest(obj) -> str:
    return hashlib.sha256(_canon(obj)).hexdigest()


def file_sha256(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _utcnow(now: datetime | None) -> datetime:
    cur = now if now is not None else datetime.now(timezone.utc)
    if not isinstance(cur, datetime) or cur.tzinfo is None or cur.utcoffset() is None:
        raise ExecutionRefused("clock_naive", "clock must be timezone-aware")
    return cur.astimezone(timezone.utc)


# ======================================================================================
# IC2：计划装载与绑定（顶层文件 SHA 由 grant 绑定；子计划独立重算）
# ======================================================================================
REQUIRED_PLAN_SECTIONS = ("corpus_version", "index_version", "dataset_name", "new_db", "tables", "load", "index_actions", "index_identity", "planned_statements", "inputs", "probe")
SUBPLAN_SECTIONS = ("load", "index_actions", "index_identity", "planned_statements", "inputs", "probe")


def subplan_digests(plan: dict) -> dict:
    """独立重算各子计划 canonical digest（以计划文件内容为准；load 内的可变 plan_sha256 字段排除）。
    (source30) 计划若含 "windows"（分窗口索引计划）则一并纳入 digest；旧计划没有该节 → 结果与旧版逐项相同（旧 r21–r26 计划的 digest 不变）。"""
    out = {"load": digest({k: v for k, v in plan["load"].items() if k != "plan_sha256"}), "index_actions": digest(plan["index_actions"]),
           "index_identity": digest(plan["index_identity"]), "planned_statements": digest(plan["planned_statements"]),
           "inputs": digest(plan["inputs"]), "probe": digest(plan["probe"])}
    if "windows" in plan:
        out["windows"] = digest(plan["windows"])
    return out


def load_execution_plan(path: Path, *, expected_file_sha256: str) -> dict:
    """读顶层 execution_plan.json；**文件字节 SHA 必须等于 grant 绑定的 expected_file_sha256**；然后独立重算各子计划 canonical digest，
    与计划内 digests 比对（计划文件内含 subplan_digests；任何不一致 → plan_subplan_drift）。不使用计划内任何 `plan_sha` 字段作为期望值。
    额外形状核：SQL 模板只含 %s（无 '?'）、不含 DELETE、目标库/表 = 计划 new_db/tables；版本 64hex。"""
    p = Path(path)
    if not p.is_file():
        raise ExecutionRefused("plan_missing", p.name)
    raw = p.read_bytes()
    got = hashlib.sha256(raw).hexdigest()
    if not HEX64.fullmatch(expected_file_sha256 or ""):
        raise ExecutionRefused("grant_plan_sha_invalid", "expected plan file sha must be 64hex")
    if got != expected_file_sha256:
        raise ExecutionRefused("plan_file_sha_mismatch", f"file {got[:12]} != grant-bound {expected_file_sha256[:12]}")
    try:
        plan = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise ExecutionRefused("plan_corrupt", type(e).__name__) from None
    if not isinstance(plan, dict):
        raise ExecutionRefused("plan_invalid", "top level must be an object")
    # Load the same predicate used by the direct operator from this candidate's own sibling.
    spec = importlib.util.spec_from_file_location("m6_execution_legacy_authority", Path(__file__).with_name("m6_authority_v2.py"))
    authority = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(authority)
    try:
        authority.reject_c02_legacy(plan)
    except authority.TrustRefused as error:
        raise ExecutionRefused("c02_legacy_route", "C02 plan requires an explicit C02 route") from error
    missing = [k for k in REQUIRED_PLAN_SECTIONS if k not in plan]
    if missing:
        raise ExecutionRefused("plan_invalid", "missing sections: " + ",".join(missing))
    cv, iv = plan.get("corpus_version"), plan.get("index_version")
    if not HEX64.fullmatch(cv or "") or not HEX64.fullmatch(iv or ""):
        raise ExecutionRefused("plan_invalid", "corpus_version/index_version must be 64hex")
    if plan.get("dataset_name") != plan.get("index_identity", {}).get("dataset_name_planned"):
        raise ExecutionRefused("plan_invalid", "dataset_name != index_identity.dataset_name_planned")
    if plan["index_identity"].get("corpus_version") != cv:
        raise ExecutionRefused("plan_invalid", "index_identity.corpus_version drift")
    for st in plan["planned_statements"]:
        sql = str(st.get("sql") or "")
        if "?" in sql:
            raise ExecutionRefused("plan_invalid", f"statement {st.get('id')} uses '?' placeholders (mysql.connector needs %s)")
        if any(v in sql.upper() for v in ("DELETE", "TRUNCATE", "DROP")):
            raise ExecutionRefused("plan_invalid", f"statement {st.get('id')} contains a forbidden verb (rollback bounds are documentary, never planned statements)")
    if plan["inputs"].get("corpus_version") != cv:
        raise ExecutionRefused("plan_invalid", "inputs.corpus_version drift")
    rf_create_wire_contract(plan)                                                # (revision15) exact create wire contract bound in the plan; refused before any adapter
    parser_wire_translation(plan); scoped_parser_config(plan)                    # (revision16) frozen scoped parser translation + completeness; refused before any adapter
    # 子计划独立重算（以文件内容为准）
    sub = plan.get("subplan_digests") or {}
    recomputed = subplan_digests(plan)
    for name, d in recomputed.items():
        want = sub.get(name)
        if want is None or want != d:
            raise ExecutionRefused("plan_subplan_drift", f"{name}: recomputed {d[:12]} != recorded {str(want)[:12]}")
    if set(sub) != set(recomputed):
        raise ExecutionRefused("plan_subplan_drift", f"unexpected/missing subplan digest keys: {sorted(set(sub) ^ set(recomputed))}")
    return {"plan": plan, "plan_file_sha256": got, "subplan_digests": recomputed, "corpus_version": cv, "index_version": iv, "dataset_name": plan["dataset_name"]}


# ======================================================================================
# 输入见证（连接前重算）
# ======================================================================================
def describe_corpus_inputs(corpus_dir: Path, *, raw_source_data_version: str) -> dict:
    """从冻结接受语料目录构造 inputs 见证（只读）：manifest 文件 sha + 内容 sha + accepted_keys/sanitized_reviews 文件 sha + 每批文件 sha/n_keys/batch_sha256。"""
    cd = Path(corpus_dir)
    man_p, keys_p, rows_p = cd / "corpus_manifest.json", cd / "accepted_keys.txt", cd / "sanitized_reviews.jsonl"
    for q in (man_p, keys_p, rows_p):
        if not q.is_file():
            raise ExecutionRefused("corpus_input_missing", q.name)
    man = json.loads(man_p.read_text(encoding="utf-8"))
    recomputed = digest({k: v for k, v in man.items() if k != "manifest_sha256"})
    if recomputed != man.get("manifest_sha256"):
        raise ExecutionRefused("corpus_manifest_corrupt", "manifest content sha mismatch")
    keys_sha, rows_sha = file_sha256(keys_p), file_sha256(rows_p)
    if keys_sha != man.get("accepted_keys_sha256") or rows_sha != man.get("sanitized_reviews_sha256"):
        raise ExecutionRefused("corpus_input_mismatch", "accepted_keys/sanitized_reviews file sha != manifest-recorded sha")
    if man.get("raw_source_data_version") != raw_source_data_version:
        raise ExecutionRefused("corpus_input_mismatch", "raw_source_data_version")
    batches = []
    for bp in sorted((cd / "batches").glob("batch_[0-9][0-9][0-9][0-9].json")):
        b = json.loads(bp.read_text(encoding="utf-8"))
        if digest(b["entries"]) != b["batch_sha256"]:
            raise ExecutionRefused("corpus_input_mismatch", f"batch {b['batch_index']} batch_sha256")
        batches.append({"batch_index": b["batch_index"], "file": f"batches/{bp.name}", "file_sha256": file_sha256(bp), "n_keys": b["n_keys"],
                        "key_first": b["key_first"], "key_last": b["key_last"], "batch_sha256": b["batch_sha256"]})
    if len(batches) != man["batches"]["n_batches"]:
        raise ExecutionRefused("corpus_input_mismatch", "n_batches")
    return {"corpus_version": man["corpus_version"], "corpus_manifest_sha256": man["manifest_sha256"], "corpus_manifest_file_sha256": file_sha256(man_p),
            "accepted_keys_sha256": keys_sha, "sanitized_reviews_sha256": rows_sha, "raw_source_data_version": man["raw_source_data_version"],
            "n_accepted": man["n_accepted"], "n_batches": len(batches), "batches": batches}


def verify_plan_inputs(plan: dict, corpus_dir: Path) -> dict:
    """连接前：重算实际文件字节 SHA，与计划 inputs 逐项比对（任何漂移 → input_drift）。返回 {n_records, n_batches}。"""
    want = plan["inputs"]
    got = describe_corpus_inputs(corpus_dir, raw_source_data_version=want["raw_source_data_version"])
    keys_cmp = ("corpus_version", "corpus_manifest_sha256", "corpus_manifest_file_sha256", "accepted_keys_sha256", "sanitized_reviews_sha256", "raw_source_data_version", "n_accepted", "n_batches")
    drift = [k for k in keys_cmp if want.get(k) != got[k]]
    if not drift and [ {k: v for k, v in b.items() if k != "file"} for b in want["batches"] ] != [ {k: v for k, v in b.items() if k != "file"} for b in got["batches"] ]:
        drift.append("batches")
    if not drift and [b["file"] for b in want["batches"]] != [b["file"] for b in got["batches"]]:
        drift.append("batch_files")
    if drift:
        raise ExecutionRefused("input_drift", ",".join(drift))
    return {"n_records": got["n_accepted"], "n_batches": got["n_batches"]}


def load_corpus_records(corpus_dir: Path) -> tuple[dict, list]:
    """只读装载：records_by_key（sanitized_reviews.jsonl）+ batches（批文件，按 index）。不改任何文件。"""
    cd = Path(corpus_dir)
    rows_p = cd / "sanitized_reviews.jsonl"
    if not rows_p.is_file():
        raise ExecutionRefused("corpus_input_missing", "sanitized_reviews.jsonl")
    records = {}
    with rows_p.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line); records[r["review_key"]] = r
    batches = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((cd / "batches").glob("batch_[0-9][0-9][0-9][0-9].json"))]
    for b in batches:
        if [e["review_key"] for e in b["entries"]] != b["keys"]:
            raise ExecutionRefused("corpus_input_mismatch", f"batch {b['batch_index']} entries/keys order")
    return records, batches


# ---------------------------------------------------------------- 探针 keys（确定性；<=3；来自实际 batch 0；复用）
def select_probe_keys(batches: list, n: int = PROBE_KEYS_MAX) -> list:
    """确定性：batch 0 的 keys 按 sha256('m6-probe-v1|' + key) 升序取前 n（<=3）。"""
    if not batches or batches[0].get("batch_index") != 0:
        raise ExecutionRefused("probe_batch_missing", "batch 0")
    if not 1 <= int(n) <= PROBE_KEYS_MAX:
        raise ExecutionRefused("probe_size_invalid", str(n))
    keys = sorted(batches[0]["keys"], key=lambda k: hashlib.sha256(("m6-probe-v1|" + k).encode("utf-8")).hexdigest())
    return keys[:int(n)]


def probe_batch(batches: list, probe_keys: list) -> dict:
    """probe 子批 = batch 0 的子集（batch_index 0；entries 仅含 probe keys）；batch_sha256 = 子集 entries 的 canonical digest（与 corpus 规则同）。"""
    b0 = batches[0]
    by_key = {e["review_key"]: e for e in b0["entries"]}
    missing = [k for k in probe_keys if k not in by_key]
    if missing:
        raise ExecutionRefused("probe_keys_not_in_batch0", f"{len(missing)}")
    keys = sorted(probe_keys)
    entries = [by_key[k] for k in keys]
    return {"batch_index": 0, "n_keys": len(keys), "key_first": keys[0], "key_last": keys[-1], "keys": keys, "entries": entries, "batch_sha256": digest(entries), "probe_subset": True}


def require_grant_for_plan(grant, trust, *, plan_state: dict, action: str, now: datetime | None = None) -> str:
    """grant.require 绑定：plan **文件** SHA + 期望 CV/IV **来自已批准计划**（不取 grant 自值）+ 精确动作 + expiry（连接前；now 缺省 = 真实时钟）。
    grant/trust 都**必填**（None → 受控拒绝；无旁路）。"""
    if grant is None:
        raise ExecutionRefused("grant_required", "execution defaults to dry-run")
    if trust is None:
        raise ExecutionRefused("trusted_root_required", "the anchored root trust view is mandatory at every execution entry")
    return grant.require(plan_sha256=plan_state["plan_file_sha256"], corpus_version=plan_state["corpus_version"], index_version=plan_state["index_version"],
                         action=action, trust=trust, now=_utcnow(now))


# ======================================================================================
# IC3：装载计划（精确 keys）与 apply（writer INSERT + reader 回读；幂等恢复）
# ======================================================================================
def build_load_plan(plan: dict, batches: list, records_by_key: dict, *, stage: str = "full", batch0_keys: list | None = None) -> dict:
    """从顶层计划 + 批文件 + 记录构造完整 load plan：每批携带**精确 keys 列表**（apply 直接消费）；统一 %s 占位；
    源数据版本 = raw CSV sha（raw source identity），父 = DW parent，批字段 = batch_index。
    stage='probe'：batches 必须恰为 batch 0 的 probe 子集且 keys == plan['probe']['keys']；若给出 batch0_keys（实际 batch 0 全部 keys）则同时核确定性选取；
    stage='full'：计数必须等于计划 load 计数，records 必须恰为批 keys 并集。"""
    cv = plan["corpus_version"]
    new_db = plan["new_db"]; text_table = next(t for t in plan["tables"] if "text" in t)
    parent = plan["index_identity"]["dw_parent"]
    raw_src = plan["inputs"]["raw_source_data_version"]
    if not HEX64.fullmatch(raw_src or ""):
        raise ExecutionRefused("plan_invalid", "raw_source_data_version missing/invalid")
    if stage == "probe":
        want = list(plan["probe"]["keys"])
        if len(batches) != 1 or batches[0].get("batch_index") != 0 or sorted(batches[0]["keys"]) != sorted(want) or not 1 <= len(want) <= PROBE_KEYS_MAX:
            raise ExecutionRefused("probe_plan_mismatch", "probe stage must load exactly the plan's deterministic probe keys of batch 0")
        if batch0_keys is not None and select_probe_keys([{"batch_index": 0, "keys": list(batch0_keys)}], len(want)) != want:
            raise ExecutionRefused("probe_plan_mismatch", "probe keys are not the deterministic selection from the actual batch 0")
    elif stage != "full":
        raise ExecutionRefused("stage_invalid", stage)
    out_batches, all_keys = [], []
    for b in sorted(batches, key=lambda x: x["batch_index"]):
        keys = list(b["keys"])
        if not keys or len(keys) != b["n_keys"] or len(set(keys)) != len(keys) or not all(KEY_RE.fullmatch(k) for k in keys):
            raise ExecutionRefused("batch_keys_invalid", f"batch {b['batch_index']}")
        if keys != sorted(keys):
            raise ExecutionRefused("batch_keys_unsorted", f"batch {b['batch_index']}")
        missing = [k for k in keys if k not in records_by_key]
        if missing:
            raise ExecutionRefused("batch_records_missing", f"batch {b['batch_index']}: {len(missing)} keys without sanitized record")
        all_keys.extend(keys)
        out_batches.append({"batch_index": b["batch_index"], "n_keys": b["n_keys"], "keys": keys, "key_first": keys[0], "key_last": keys[-1], "batch_sha256": b["batch_sha256"],
                            "insert_sql": (f"INSERT INTO `{new_db}`.`{text_table}` (corpus_version, review_key, sanitized_text, sanitized_version, text_sha256, "
                                           f"source_data_version, dw_parent_data_version, batch_index, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW());"),   # (revision13) single terminal ';' — the strict one_statement_per_action guard requires it
                            "readback_sql": (f"SELECT review_key, corpus_version, sanitized_text, sanitized_version, text_sha256, source_data_version, dw_parent_data_version, batch_index "
                                             f"FROM `{new_db}`.`{text_table}` WHERE corpus_version = %s AND review_key IN ({', '.join(['%s'] * len(keys))}) ORDER BY review_key")})
    if len(set(all_keys)) != len(all_keys):
        raise ExecutionRefused("plan_duplicate_keys", "a review_key appears in more than one batch")
    if stage == "full":
        if set(all_keys) != set(records_by_key):
            raise ExecutionRefused("plan_records_mismatch", "records_by_key must equal the union of batch keys exactly")
    lp = {"rule": EXEC_RULE, "stage": stage, "corpus_version": cv, "target": {"db": new_db, "table": text_table}, "raw_source_data_version": raw_src, "dw_parent": parent,
          "batch_size": plan["load"]["batch_size"], "n_batches": len(out_batches), "n_rows": len(all_keys), "batches": out_batches, "delete_statements": []}
    if stage == "full" and (plan["load"].get("n_batches") != len(out_batches) or plan["load"].get("n_rows") != len(all_keys)):
        raise ExecutionRefused("plan_load_drift", "plan load counts != batches")
    if stage == "probe" and plan["probe"].get("n") != len(all_keys):
        raise ExecutionRefused("probe_plan_mismatch", "probe n != plan probe n")
    lp["load_plan_digest"] = digest({k: v for k, v in lp.items() if k != "load_plan_digest"})
    return lp


def _rows(executor, sql, args):
    """通过注入的 executor 执行（真实实现由 mysql.connector cursor 提供；测试注入 fake）。"""
    return executor(sql, list(args))


def _row_matches(r: dict, rec: dict, *, cv: str, raw_src: str, parent_dv: str, batch_index=None) -> bool:
    ok = str(r["corpus_version"]) == cv and str(r["sanitized_text"]) == rec["sanitized_text"] and str(r["text_sha256"]) == rec["hashes"]["sanitized_text_sha256"] \
        and str(r["sanitized_version"]) == rec["sanitized_version"] and str(r["source_data_version"]) == raw_src and str(r["dw_parent_data_version"]) == parent_dv
    return ok and (batch_index is None or str(r.get("batch_index")) == str(batch_index))


def apply_load(lp: dict, records_by_key: dict, *, writer_exec, reader_exec, batch_guard, now: datetime | None = None, resume: bool = True) -> dict:
    """受控装载（IC3）。writer_exec(sql, rows)/reader_exec(sql, args) 为注入的执行面（真实：writer/reader 身份的 cursor.executemany/execute+fetchall(dictionary)）。
    batch_guard(now) **必填**：每批 mutation 前核 grant 动作 + 真实时钟 expiry（None → batch_guard_required）。
    每批：（resume）reader 预读已存在行并逐字段核等（不等 → resume_mismatch，不 DELETE/不替换/不跳过）→ 只对缺失 keys INSERT（executemany, %s）→
    reader 回读精确 keys/计数/去重/版本/textSHA/源/父/批 → 全部相等才标 loaded_unpublished；缺记录/回读不符 → 停止（failed_readback），不发布。"""
    if not callable(batch_guard):
        raise ExecutionRefused("batch_guard_required", "every mutation needs the grant action + real-clock expiry guard (no None bypass)")
    cv, raw_src, parent = lp["corpus_version"], lp["raw_source_data_version"], lp["dw_parent"]
    receipts, state = [], {"status": "running", "loaded_batches": [], "failed": None, "published": False, "pointer_moved": False, "stage": lp.get("stage", "full")}
    for b in lp["batches"]:
        args_rb = [cv] + b["keys"]
        cur = _utcnow(now)
        rec_ = {"batch_index": b["batch_index"], "n_keys": b["n_keys"], "preexisting_verified": 0, "rows_inserted": 0, "rows_readback": 0, "status": "started", "problems": [], "at": cur.isoformat()}
        to_insert, existing_rows, mutated = list(b["keys"]), [], False
        try:
            existing_rows = _rows(reader_exec, b["readback_sql"], args_rb) if resume else []      # (B-5) every adapter call is inside the guarded block
            by = {str(r["review_key"]): r for r in existing_rows}
            for k, r in by.items():
                if k not in b["keys"] or not _row_matches(r, records_by_key[k], cv=cv, raw_src=raw_src, parent_dv=parent["data_version"], batch_index=b["batch_index"]):
                    raise ExecutionRefused("resume_mismatch", f"batch {b['batch_index']} key …{k[-6:]}: pre-existing row differs; never DELETE/replace/skip unverified")
            if len(by) != len(existing_rows):
                raise ExecutionRefused("resume_duplicate_rows", f"batch {b['batch_index']}")
            rec_["preexisting_verified"] = len(existing_rows)
            to_insert = [k for k in b["keys"] if k not in by]
            if to_insert:
                batch_guard(cur)                                       # 每批 mutation 前：grant action + 真实时钟 expiry 再核（唯一 guard；在受控块内）
                rows = []
                for k in to_insert:
                    r = records_by_key[k]
                    rows.append((cv, k, r["sanitized_text"], r["sanitized_version"], r["hashes"]["sanitized_text_sha256"], raw_src, parent["data_version"], b["batch_index"]))
                mutated = True
                rec_["rows_inserted"] = int(writer_exec(b["insert_sql"], rows) or 0)   # executemany 语义：返回影响行数
            got = _rows(reader_exec, b["readback_sql"], args_rb)      # reader 回读（精确 keys）
        except Exception as e:  # noqa: BLE001 — (B-5) guard refusal / adapter exception → controlled state WITH receipts (already-loaded batches retained, unpublished)
            code = getattr(e, "code", None)
            if code in ("resume_mismatch", "resume_duplicate_rows"):
                raise ExecutionRefused(code, getattr(e, "detail", ""), context={"batch_index": b["batch_index"], "receipts": receipts}) from None
            rec_.update({"status": ("stopped_" + str(code)) if code else "failed_batch", "code": str(code) if code else None, "error_type": type(e).__name__, "mutation_attempted": mutated})
            receipts.append(rec_); state["status"] = rec_["status"]; state["failed"] = rec_; break
        by = {str(r["review_key"]): r for r in got}
        problems = []
        if len(got) != b["n_keys"] or len(by) != b["n_keys"]:
            problems.append(f"count {len(got)}/{len(by)} != {b['n_keys']}")
        for k in b["keys"]:
            r = by.get(k)
            if r is None:
                problems.append(f"missing {k[-6:]}"); continue
            if not _row_matches(r, records_by_key[k], cv=cv, raw_src=raw_src, parent_dv=parent["data_version"], batch_index=b["batch_index"]):
                problems.append(f"content {k[-6:]}")
        rec_.update({"rows_readback": len(got), "status": ("resumed_verified" if not to_insert else "loaded_unpublished") if not problems else "failed_readback", "problems": problems[:20]})
        receipts.append(rec_)
        if problems:
            state["status"] = "failed_readback"; state["failed"] = rec_; break
        state["loaded_batches"].append(b["batch_index"])
    else:
        state["status"] = "all_loaded_unpublished"
    state["receipts"] = receipts
    return state


def verify_resume_rows(lp: dict, records_by_key: dict, reader_exec, *, cv_rows: list) -> dict:
    """幂等恢复（独立校验入口）：对已存在的 corpus_version 行逐字段核等（content/version/sha/source/parent/batch）。任何不等 → mismatch（拒绝；不 DELETE/不替换）。
    返回 {verified: n, mismatch: [...], by_batch}；调用方只对**已核等**的批跳过 INSERT。"""
    cv, raw_src, parent = lp["corpus_version"], lp["raw_source_data_version"], lp["dw_parent"]
    by_batch, mism = {}, []
    for r in cv_rows:
        k = str(r["review_key"]); rec = records_by_key.get(k)
        if rec is None or not _row_matches(r, rec, cv=cv, raw_src=raw_src, parent_dv=parent["data_version"]):
            mism.append(k); continue
        by_batch.setdefault(int(r["batch_index"]), set()).add(k)
    return {"verified": sum(len(v) for v in by_batch.values()), "mismatch": mism, "by_batch": {b: sorted(v) for b, v in by_batch.items()}}


# ---------------------------------------------------------------- index map 装载（版本键；writer INSERT %s；reader 回读）
# (source25 / revision25, ROOT-R8 observation 1) BOUNDED sub-batches: every pre-read / COUNT-DISTINCT / per-key readback / INSERT of the index map carries
# at most INDEX_MAP_SUBBATCH_MAX keys or rows (the real FE refused a 42,689-argument IN list with errno 1105 / HY000 at max_allowed_packet 16777216; the
# exact numeric limit is unknown and must never be probed or raised). The plan keeps the WHOLE map (rows / expected / n_rows); apply_index_map walks the
# sub-batches in key order with a real-clock grant guard before EVERY sub-batch mutation, a per-key complete-and-unique readback proof per sub-batch, and
# an optional exact-total COUNT/DISTINCT (no IN list) for the full stage. A mid-way failure persists the completed sub-batches / inserted rows / failed
# position / mutation state and never deletes, overwrites or claims full success.
INDEX_MAP_SUBBATCH_MAX = 2000

# (source30, R2 第 5–6 页) 分窗口索引：窗口覆盖全部计划 keys 的有序唯一并集（真实规模 42,687 = 21 x 2000 + 687），每窗口 ≤ WINDOW_KEYS_MAX 个键；窗口定义
# 冻结在计划 "windows" 节（唯一键、偏移、大小、键摘要、累计摘要、前序窗口），许可按窗口切片授权；每窗口尝试数 / 同 doc 有界重解析预算 / 整窗时限都有上限。
WINDOW_RULE = "m6-index-window@1"
WINDOW_KEYS_MAX = 2000
WINDOW_MAX_ATTEMPTS = 3          # 每窗口最多尝试次数（attempt 1..n；每次尝试都是一次新的许可预算）
WINDOW_REPARSE_BUDGET_MAX = 1    # 每窗口内、确认为可恢复解析失败时允许的有界重解析（同一 doc 最多一次）
WINDOW_DEADLINE_S_MAX = 2700     # 整窗口时限上限（秒）；到期停止新写入并只读对账
WINDOW_POLL_CAP_S = 900          # 每窗口解析轮询上限（秒，< WINDOW_DEADLINE_S_MAX）：parse_requested 永不是成功，超时记为 window_parse_timeout 的在途未知


def _index_map_sql(plan: dict, map_table: str, keys: list) -> tuple[str, str]:
    readback = (f"SELECT review_key, order_id, doc_id, chunk_id, dataset_id, status FROM `{plan['new_db']}`.`{map_table}` WHERE index_version = %s AND corpus_version = %s "
                f"AND review_key IN ({', '.join(['%s'] * len(keys))}) ORDER BY review_key")
    counts = f"SELECT COUNT(*) AS n, COUNT(DISTINCT review_key) AS nd FROM `{plan['new_db']}`.`{map_table}` WHERE index_version = %s AND corpus_version = %s AND review_key IN ({', '.join(['%s'] * len(keys))})"
    return readback, counts


def index_map_subbatches(mp: dict) -> list:
    """The bounded sub-batches of an index-map plan (each ≤ mp["subbatch_max"] keys, in key order, covering every key exactly once)."""
    return mp["subbatches"]


def build_index_map_plan(plan: dict, mapping_rows: list) -> dict:
    """mapping_rows: [{review_key, order_id, doc_id, chunk_id, dataset_id}]（全部来自公开 GET 回执）；INSERT 模板只含 %s；回读 = 精确 keys 行 + COUNT/DISTINCT，
    全部按 ≤ INDEX_MAP_SUBBATCH_MAX keys 的有界子批执行（whole-map readback_sql/counts_sql 模板仅在小样本（≤ 一个子批）时保留，兼容旧调用方；大地图为 None，绝不执行）。"""
    cv, iv = plan["corpus_version"], plan["index_version"]
    map_table = next(t for t in plan["tables"] if "map" in t)
    if not mapping_rows or len({m["review_key"] for m in mapping_rows}) != len(mapping_rows):
        raise ExecutionRefused("index_map_invalid", "mapping rows must be non-empty with unique review keys")
    for m in mapping_rows:
        if not (m.get("doc_id") and m.get("chunk_id") and m.get("dataset_id")):
            raise ExecutionRefused("index_map_invalid", f"…{m['review_key'][-6:]}: server-assigned ids missing (never fabricated)")
        if str(m.get("dataset_id")) != str(mapping_rows[0]["dataset_id"]):
            raise ExecutionRefused("index_map_invalid", "all rows must bind one dataset_id")
    rows = sorted(((iv, cv, m["review_key"], m["order_id"], m["doc_id"], m["chunk_id"], m["dataset_id"], "indexed") for m in mapping_rows), key=lambda r: r[2])
    keys = [r[2] for r in rows]
    sql = (f"INSERT INTO `{plan['new_db']}`.`{map_table}` (index_version, corpus_version, review_key, order_id, doc_id, chunk_id, dataset_id, status, updated_at) "
           f"VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW());")   # (revision13) single terminal ';'
    subs = []
    for i in range(0, len(keys), INDEX_MAP_SUBBATCH_MAX):
        ck = keys[i:i + INDEX_MAP_SUBBATCH_MAX]
        rb, cc = _index_map_sql(plan, map_table, ck)
        subs.append({"index": i // INDEX_MAP_SUBBATCH_MAX, "keys": ck, "row_offset": i, "readback_sql": rb, "readback_args": [iv, cv] + ck, "counts_sql": cc, "counts_args": [iv, cv] + ck})
    small = len(keys) <= INDEX_MAP_SUBBATCH_MAX                                  # legacy whole-map templates: small-sample API compatibility ONLY (never a large IN list)
    return {"rule": EXEC_RULE, "index_version": iv, "corpus_version": cv, "target": {"db": plan["new_db"], "table": map_table}, "n_rows": len(mapping_rows), "rows": rows, "insert_sql": sql,
            "subbatch_max": INDEX_MAP_SUBBATCH_MAX, "n_subbatches": len(subs), "subbatches": subs,
            "readback_sql": subs[0]["readback_sql"] if small else None, "readback_args": list(subs[0]["readback_args"]) if small else None,
            "counts_sql": subs[0]["counts_sql"] if small else None, "counts_args": list(subs[0]["counts_args"]) if small else None,
            "exact_total_sql": f"SELECT COUNT(*) AS n, COUNT(DISTINCT review_key) AS nd FROM `{plan['new_db']}`.`{map_table}` WHERE index_version = %s AND corpus_version = %s", "exact_total_args": [iv, cv],
            "expected": {m["review_key"]: (str(m["order_id"]), str(m["doc_id"]), str(m["chunk_id"]), str(m["dataset_id"])) for m in mapping_rows}}


def _verify_index_map_rows(mp: dict, sub: dict, reader_exec) -> dict:
    """一个有界子批的逐 key 回读证明：COUNT == DISTINCT == 子批 keys 数；每行恰好回读一次且 (order_id, doc_id, chunk_id, dataset_id, status) == 回执；否则
    index_map_readback_mismatch。返回该子批的 count / distinct。"""
    keys = sub["keys"]; want = set(keys)
    cnt = _rows(reader_exec, sub["counts_sql"], sub["counts_args"])
    c = cnt[0] if cnt else {}
    if int(c.get("n", -1)) != len(keys) or int(c.get("nd", -1)) != len(keys):
        raise ExecutionRefused("index_map_readback_mismatch", f"sub-batch {sub['index']}: count {c.get('n')}/{c.get('nd')} != {len(keys)}")
    got = _rows(reader_exec, sub["readback_sql"], sub["readback_args"])
    if len(got) != len(keys):
        raise ExecutionRefused("index_map_readback_mismatch", f"sub-batch {sub['index']}: rows {len(got)} != {len(keys)}")
    seen = set()
    for r in got:
        k = str(r["review_key"])
        if k not in want or k in seen or mp["expected"].get(k) != (str(r["order_id"]), str(r["doc_id"]), str(r["chunk_id"]), str(r["dataset_id"])) or str(r["status"]) != "indexed":
            raise ExecutionRefused("index_map_readback_mismatch", f"sub-batch {sub['index']}: …{k[-6:]} row differs from receipts / duplicated / foreign")
        seen.add(k)
    return {"count": int(c["n"]), "distinct": int(c["nd"])}


def verify_index_map_readback(mp: dict, reader_exec) -> dict:
    """reader 回读（小样本兼容入口：whole-map 模板必须存在）；大地图必须走 apply_index_map 的有界子批路径。COUNT == n_rows、DISTINCT == n_rows、每行
    (order_id, doc_id, chunk_id, dataset_id, status) == 回执；否则 index_map_readback_mismatch。"""
    if not mp.get("readback_sql") or mp["n_rows"] != len(mp["expected"]):
        raise ExecutionRefused("index_map_readback_mismatch", "whole-map readback is only defined for a small map (≤ one sub-batch); use the bounded sub-batch path")
    one = {"index": 0, "keys": mp["readback_args"][2:], "readback_sql": mp["readback_sql"], "readback_args": mp["readback_args"], "counts_sql": mp["counts_sql"], "counts_args": mp["counts_args"]}
    v = _verify_index_map_rows(mp, one, reader_exec)
    return {"n_rows": mp["n_rows"], "count": v["count"], "distinct": v["distinct"], "verified": True}


def apply_index_map(mp: dict, *, writer_exec, reader_exec, guard, require_exact_total: bool = False) -> dict:
    """index map 受控装载（幂等恢复，有界子批）：每个子批 reader 预读已存在行并逐字段核等（不等 → resume_mismatch，绝不 DELETE/替换/跳过）→ 只对缺失 keys
    INSERT（executemany, %s，≤ INDEX_MAP_SUBBATCH_MAX 行）→ 该子批逐 key 回读证明；guard(now) **必填**且在**每个**子批 mutation 前核 grant 动作 load_index_map
    + 真实时钟 expiry；require_exact_total（full 阶段）最后再核一次无 IN 列表的整体 COUNT/DISTINCT == n_rows。中途失败：已完成的子批 / 实际 insert 行数 /
    失败位置 / 是否已 mutation 全部进入受控拒绝的 context，绝不删除/覆盖/声称全量成功。"""
    if not callable(guard):
        raise ExecutionRefused("batch_guard_required", "index map mutation needs the grant action + real-clock expiry guard")
    subs = index_map_subbatches(mp)
    if mp["n_rows"] != len(mp["expected"]) or sum(len(s["keys"]) for s in subs) != mp["n_rows"] or any(len(s["keys"]) > mp["subbatch_max"] for s in subs) \
            or sorted(k for s in subs for k in s["keys"]) != sorted(mp["expected"]):
        raise ExecutionRefused("index_map_invalid", "sub-batches must cover every key exactly once within the bound")
    preexisting, rows_inserted, completed, failed = 0, 0, 0, None
    mutated, seen_total = [], set()
    try:
        for s in subs:
            failed = s["index"]
            existing = _rows(reader_exec, s["readback_sql"], s["readback_args"])
            have = {}
            for r in existing:
                k = str(r["review_key"])
                if k in have:
                    raise ExecutionRefused("resume_duplicate_rows", f"index map sub-batch {s['index']} returned a duplicate key")
                if k not in mp["expected"] or k not in s["keys"] or mp["expected"][k] != (str(r["order_id"]), str(r["doc_id"]), str(r["chunk_id"]), str(r["dataset_id"])) or str(r["status"]) != "indexed":
                    raise ExecutionRefused("resume_mismatch", f"index map …{k[-6:]}: pre-existing row differs; never DELETE/replace/skip unverified")
                have[k] = r
            preexisting += len(existing)
            rows = [row for row in mp["rows"][s["row_offset"]:s["row_offset"] + len(s["keys"])] if str(row[2]) not in have]
            if rows:
                guard(_utcnow(None))                                                # real clock + grant BEFORE EVERY sub-batch mutation
                mutated.append(s["index"])
                n_ins = int(writer_exec(mp["insert_sql"], rows) or 0)
                if n_ins != len(rows):
                    raise ExecutionRefused("index_map_insert_incomplete", f"sub-batch {s['index']}: writer inserted {n_ins} of {len(rows)} rows")
                rows_inserted += n_ins
            _verify_index_map_rows(mp, s, reader_exec)                             # per-key complete + unique proof for this sub-batch
            seen_total.update(s["keys"]); completed += 1; failed = None
        total_source = "subbatch_sum"
        if require_exact_total:                                                    # (full stage) the table must hold EXACTLY the map for this IV/CV — no IN list, 2 bound parameters
            cnt = _rows(reader_exec, mp["exact_total_sql"], mp["exact_total_args"])
            c = cnt[0] if cnt else {}
            if int(c.get("n", -1)) != mp["n_rows"] or int(c.get("nd", -1)) != mp["n_rows"]:
                raise ExecutionRefused("index_map_readback_mismatch", f"exact total {c.get('n')}/{c.get('nd')} != {mp['n_rows']} (rows outside the map for this IV/CV)")
            total_source = "exact_total"
    except Exception as e:  # noqa: BLE001 — (B-5) guard refusal / adapter exception → controlled refusal with the attempt state
        code = getattr(e, "code", None)
        raise ExecutionRefused(("stopped_" + str(code)) if code else "index_map_failed", getattr(e, "detail", type(e).__name__),
                               context={"preexisting_verified": preexisting, "rows_inserted": rows_inserted, "mutation_attempted": bool(mutated), "error_type": type(e).__name__, "n_rows": mp["n_rows"],
                                        "subbatch_max": mp["subbatch_max"], "subbatch_count": len(subs), "subbatches_completed": completed, "subbatch_failed": failed,
                                        "mutated_subbatches": list(mutated), "keys_verified": len(seen_total)}) from None
    return {"preexisting_verified": preexisting, "rows_inserted": rows_inserted, "n_rows": mp["n_rows"], "count": len(seen_total), "distinct": len(seen_total), "verified": True,
            "subbatch_max": mp["subbatch_max"], "subbatch_count": len(subs), "count_source": total_source, "status": "resumed_verified" if not rows_inserted else "loaded_unpublished"}


# ======================================================================================
# (source30, R2 第 5–7 页) 分窗口索引：窗口计划冻结 / 窗口切片解析 / 只读全量逐键对账 / 429 识别
# ======================================================================================
def build_windows(batches: list, *, window_keys_max: int = WINDOW_KEYS_MAX) -> dict:
    """由全部批次计算分窗口计划（builder 调用，冻结进计划 "windows" 节）：all_keys = 批次 keys 的有序唯一并集；按 all_keys 顺序切成每窗 ≤ window_keys_max 的连续段；
    每窗记录 window_id / offset / n_keys / key_first / key_last / keys_sha256 / cumulative_keys_sha256（从第 0 个键累计到本窗末尾——"前序窗口全部完成"的对账锚）。
    批次之间重复的键 → window_keys_duplicated；窗口大小非法 → window_size_invalid。"""
    seen: dict = {}
    for b in batches:
        for k in b["keys"]:
            if k in seen:
                raise ExecutionRefused("window_keys_duplicated", f"key …{str(k)[-8:]} appears in batch {seen[k]} and batch {b.get('batch_index')}")
            seen[k] = b.get("batch_index")
    all_keys = sorted(seen)
    if not isinstance(window_keys_max, int) or isinstance(window_keys_max, bool) or window_keys_max < 1 or window_keys_max > WINDOW_KEYS_MAX:
        raise ExecutionRefused("window_size_invalid", f"window_keys_max must be an integer 1..{WINDOW_KEYS_MAX}")
    windows = []; off = 0
    while off < len(all_keys):
        keys = all_keys[off:off + window_keys_max]
        windows.append({"window_id": f"w{len(windows):03d}", "offset": off, "n_keys": len(keys), "key_first": keys[0], "key_last": keys[-1],
                        "keys_sha256": digest(keys), "cumulative_keys_sha256": digest(all_keys[:off + len(keys)])})
        off += len(keys)
    return {"rule": WINDOW_RULE, "window_keys_max": window_keys_max, "n_windows": len(windows), "total_keys": len(all_keys), "all_keys_sha256": digest(all_keys),
            "max_attempts_per_window": WINDOW_MAX_ATTEMPTS, "reparse_budget_max": WINDOW_REPARSE_BUDGET_MAX, "window_deadline_s_max": WINDOW_DEADLINE_S_MAX, "poll_cap_s": WINDOW_POLL_CAP_S, "windows": windows}


def window_slice(plan: dict, batches: list, *, window_id: str, offset: int | None = None, n_keys: int | None = None) -> dict:
    """按计划 "windows" 节解析一个窗口切片（Operator 与 CLI 共用同一函数）：window_id 必须是计划内窗口；允许**缩小**（offset 省略 = 窗口起点；给出时为
    全局键序内的绝对起点且必须落在窗口内，n_keys ≤ 剩余键数），绝不越出窗口；批次 keys 的并集必须与计划冻结的并集（total_keys / all_keys_sha256）一致；
    整窗切片还必须与窗口 keys_sha256 相等。返回 {window_id, offset, n_keys, keys, keys_sha256, spec}（offset = 切片的全局起点）——许可的 scope_window_*
    必须与它逐项相等（Operator._index_window 再核一次）。"""
    W = plan.get("windows")
    if not isinstance(W, dict) or W.get("rule") != WINDOW_RULE or not isinstance(W.get("windows"), list):
        raise ExecutionRefused("window_plan_missing", "plan has no m6-index-window@1 windows section")
    spec = next((w for w in W["windows"] if w.get("window_id") == window_id), None)
    if spec is None:
        raise ExecutionRefused("window_unknown", f"window {window_id!r} is not in the plan")
    w_off, w_n = int(spec["offset"]), int(spec["n_keys"])
    try:
        off = w_off if offset is None else int(offset); n = (w_off + w_n - off) if n_keys is None else int(n_keys)
    except (TypeError, ValueError):
        raise ExecutionRefused("window_slice_invalid", "offset / n_keys must be integers") from None
    if off < w_off or off >= w_off + w_n:
        raise ExecutionRefused("window_slice_invalid", f"offset {off} is outside window {window_id} [{w_off}, {w_off + w_n})")
    remaining = w_off + w_n - off
    if n < 1 or n > remaining:
        raise ExecutionRefused("window_slice_invalid", f"n_keys {n} exceeds the {remaining} keys left in window {window_id} from offset {off}")
    all_keys = sorted({k for b in batches for k in b["keys"]})
    if len(all_keys) != int(W["total_keys"]) or digest(all_keys) != W["all_keys_sha256"]:
        raise ExecutionRefused("window_plan_mismatch", "batch keys do not match the plan's frozen window union")
    keys = all_keys[off:off + n]
    if off == w_off and n == w_n and (keys[0] != spec["key_first"] or keys[-1] != spec["key_last"] or digest(keys) != spec["keys_sha256"]):
        raise ExecutionRefused("window_plan_mismatch", f"window {window_id} keys do not match the plan's frozen digest")
    return {"window_id": window_id, "offset": off, "n_keys": n, "keys": keys, "keys_sha256": digest(keys), "spec": spec}


def verify_index_map_full(mp: dict, *, reader_exec) -> dict:
    """(source30, R2 第 5 页"整体验收") **只读**全量逐键对账——与 apply_index_map 共用同一组读回 SQL 与比较：每个子批 _verify_index_map_rows（COUNT == DISTINCT ==
    子批键数；每键恰一行；(order_id, doc_id, chunk_id, dataset_id, status) == 回执）+ 无 IN 的精确 COUNT/DISTINCT 总量 == n_rows == expected 键数。
    任何不符 → ExecutionRefused(index_map_readback_mismatch)，绝不部分汇总、不抽样、不写入。返回 {n_rows, count, distinct, subbatch_count, verified, count_source}。"""
    seen: set = set()
    for sub in mp["subbatches"]:
        _verify_index_map_rows(mp, sub, reader_exec)
        seen.update(sub["keys"])
    if len(seen) != mp["n_rows"] or len(mp["expected"]) != mp["n_rows"]:
        raise ExecutionRefused("index_map_readback_mismatch", f"sub-batch key union {len(seen)} / expected {len(mp['expected'])} != n_rows {mp['n_rows']}")
    cnt = _rows(reader_exec, mp["exact_total_sql"], mp["exact_total_args"])
    c = cnt[0] if cnt else {}
    if int(c.get("n", -1)) != mp["n_rows"] or int(c.get("nd", -1)) != mp["n_rows"]:
        raise ExecutionRefused("index_map_readback_mismatch", f"exact total {c.get('n')}/{c.get('nd')} != {mp['n_rows']} (rows missing from or outside the map for this IV/CV)")
    return {"n_rows": mp["n_rows"], "count": int(c["n"]), "distinct": int(c["nd"]), "subbatch_count": len(mp["subbatches"]), "verified": True, "count_source": "exact_total"}


def is_rate_limited(exc) -> bool:
    """(source30, R2 第 6 页) 适配器异常是否为服务端 429 / 限流：HTTP status_code 429、异常 code 429、或文本含独立的 429 / 'rate limit' / 'too many requests'。"""
    if getattr(exc, "status_code", None) == 429 or getattr(exc, "code", None) in (429, "429"):
        return True
    txt = f"{getattr(exc, 'code', '')} {getattr(exc, 'detail', '')} {exc}".lower()
    return "429" in txt or "rate limit" in txt or "too many requests" in txt


# ======================================================================================
# IC4：RF 分页（唯一实际 ID；同名不同 ID = 冲突）
# ======================================================================================
def paginate_unique(list_page, *, page_size: int, id_of, name_of, sort_key, max_pages: int = MAX_PAGES, label: str = "") -> dict:
    """list-only 分页 → 唯一实际 ID 集合；稳定排序（本地按 sort_key 排序后比对相邻页）；重复/矛盾页检测；cap 显式。
    返回 {ids: {id: item}, names: {name: id}, n, pages, complete}。同名不同 ID → duplicate_name_collision 拒绝（不是去重）。"""
    seen_ids, by_name, pages, prev_sig = {}, {}, 0, None
    while True:
        items = list_page(page=pages + 1, page_size=page_size)
        pages += 1
        if not isinstance(items, list):
            raise ExecutionRefused("pagination_shape", f"{label}: expected list")
        if items:
            sig = digest(sorted(id_of(it) for it in items))
            if sig == prev_sig:
                raise ExecutionRefused("pagination_stalled", f"{label}: page {pages} identical to previous")
            prev_sig = sig
        for it in items:
            iid, name = str(id_of(it)), str(name_of(it))
            if iid in seen_ids:
                if name != str(name_of(seen_ids[iid])):
                    raise ExecutionRefused("pagination_conflicting_page", f"{label}: id {iid[:8]} reappears with a different name")
                continue                                            # 同一 ID 重复出现（页间重叠）→ 幂等
            seen_ids[iid] = it
            if name in by_name and by_name[name] != iid:
                raise ExecutionRefused("duplicate_name_collision", f"{label}: display_name {name[:40]} maps to {by_name[name][:8]} and {iid[:8]}")
            by_name[name] = iid
        if len(items) < page_size:
            return {"ids": seen_ids, "names": by_name, "n": len(seen_ids), "pages": pages, "complete": True}
        if pages >= max_pages:
            raise ExecutionRefused("pagination_cap", f"{label}: {max_pages}")


def verify_batch_subset(all_docs: dict, batch_keys: list, *, doc_name_of_key) -> dict:
    """每批子集：batch 的 doc_name 集合中每个都必须映射到**唯一**实际 ID；observed 子集数 == n_keys；与累计 owned 并集不重叠。"""
    want = {doc_name_of_key(k) for k in batch_keys}
    got = {n: all_docs["names"].get(n) for n in want}
    missing = sorted(n for n, i in got.items() if i is None)
    if missing:
        raise ExecutionRefused("batch_docs_missing", f"{len(missing)} of {len(want)}")
    ids = {i for i in got.values()}
    if len(ids) != len(want):
        raise ExecutionRefused("batch_doc_id_collision", "two batch docs map to one ID")
    return {"n_keys": len(batch_keys), "n_docs": len(ids), "ids": sorted(ids)}


def prove_one_chunk(doc_item, list_chunks_page, *, expected_content_sha256: str, content_of, id_of=None, max_pages: int = MAX_PAGES) -> dict:
    """一评一 chunk：枚举该 doc 的实际 chunk ID（分页至短页）；要求恰 1 个 chunk 且 content sha == 计划 content_sha256。
    id_of：chunk → id（缺省 dict 取 ['id']；SDK Chunk 对象传 attrgetter('id')）。"""
    id_of = id_of or (lambda c: c["id"])
    seen = {}
    pages = 0
    while True:
        items = list_chunks_page(doc_item, page=pages + 1, page_size=CHUNK_PAGE_SIZE)
        pages += 1
        for c in items:
            seen[str(id_of(c))] = c
        if len(items) < CHUNK_PAGE_SIZE:
            break
        if pages >= max_pages:
            raise ExecutionRefused("pagination_cap", "chunks")
    if len(seen) != 1:
        raise ExecutionRefused("chunk_count_mismatch", f"n_chunks={len(seen)} (expect 1)")
    c = next(iter(seen.values()))
    got = hashlib.sha256(content_of(c).encode("utf-8")).hexdigest()
    if got != expected_content_sha256:
        raise ExecutionRefused("chunk_content_sha_mismatch", f"{got[:12]} != {expected_content_sha256[:12]}")
    return {"chunk_id": next(iter(seen)), "content_sha256": got, "pages": pages}


def parse_progress(doc) -> float | None:
    try:
        progress = float(getattr(doc, "progress", None))
    except (TypeError, ValueError):
        return None
    return progress if 0 <= progress <= 1 else None


def run_state(doc) -> tuple[str, str]:
    """An explicit DONE and complete progress are required before verifying the chunk."""
    run = str(getattr(doc, "run", "") or "").upper()
    progress = parse_progress(doc)
    if run in ("FAIL", "CANCEL"):
        return "failed", run
    if run == "DONE":
        return ("done" if progress == 1 else "conflict"), run
    if progress == 1:
        return "conflict", run
    return "pending", run

class MutationGate:
    """每个 mutation RPC 调用前：精确 grant 动作 + 真实时钟 expiry。now_fn 缺省 = 系统 UTC（生产）；测试可注入时钟（仅经构造参数；生产 CLI 不暴露）。"""

    def __init__(self, grant, trust, plan_state: dict, now_fn=None):
        if grant is None or trust is None:
            raise ExecutionRefused("gate_untrusted", "MutationGate needs the grant record and the anchored trust view (no None)")
        self.grant, self.trust, self.plan_state, self.now_fn = grant, trust, plan_state, now_fn
        self.log = []

    def allow(self, action: str) -> datetime:
        cur = _utcnow(self.now_fn() if self.now_fn else None)
        require_grant_for_plan(self.grant, self.trust, plan_state=self.plan_state, action=action, now=cur)   # 过期/动作不符 → ExecutionRefused（经 MetadataRefused）
        self.log.append({"action": action, "at": cur.isoformat()})
        return cur

    def readonly(self, action: str = "poll") -> datetime:
        """过期后仍可轮询/读记录结果（不 mutation）；只记录时间，不核 expiry。"""
        cur = _utcnow(self.now_fn() if self.now_fn else None)
        self.log.append({"action": action, "at": cur.isoformat(), "readonly": True})
        return cur


# ======================================================================================
# IC6：post-GET 发布授权（payload 摘要；auth envelope 排除；无自引用环）
# ======================================================================================
def release_payload(*, corpus_version: str, index_version: str, dw_parent: dict, dataset_id: str, doc_map: dict, chunk_map: dict, metadata_binding: dict, source_binding: dict) -> dict:
    """不可变 release PAYLOAD：实际 dataset/doc/chunk ID + metadata/source binding + parent/CV/IV。**不含**任何 auth 字段（避免 hash 环）。"""
    if not (HEX64.fullmatch(corpus_version) and HEX64.fullmatch(index_version)):
        raise ExecutionRefused("release_invalid", "cv/iv")
    if not dataset_id:
        raise ExecutionRefused("release_invalid", "dataset_id missing (actual ID required)")
    if not doc_map or not chunk_map or set(doc_map) != set(chunk_map):
        raise ExecutionRefused("release_invalid", "doc/chunk maps must be non-empty with the same keys")
    if any(not v for v in doc_map.values()) or any(not v for v in chunk_map.values()):
        raise ExecutionRefused("release_invalid", "every review needs an actual doc_id and chunk_id")
    return {"rule": RELEASE_PAYLOAD_RULE, "corpus_version": corpus_version, "index_version": index_version, "dw_parent": dict(sorted(dw_parent.items())),
            "dataset_id": str(dataset_id), "docs": {k: str(v) for k, v in sorted(doc_map.items())}, "chunks": {k: str(v) for k, v in sorted(chunk_map.items())},
            "metadata_binding": dict(sorted(metadata_binding.items())), "source_binding": dict(sorted(source_binding.items()))}


def release_payload_digest(payload: dict) -> str:
    return digest({k: v for k, v in payload.items() if k not in AUTH_ENVELOPE_FIELDS})


def reconstruct_release_payload(manifest: dict, binding: dict | None) -> dict:
    """读者侧：从版本目录的 manifest + binding **重建** payload（docs/chunks/dataset/metadata/source/parent/CV/IV）。
    binding 缺失 → binding_required；任何被替换的 dataset/binding 内容都会改变 payload 摘要 → 与 root 批准值不符。"""
    if not isinstance(binding, dict) or not binding:
        raise ExecutionRefused("binding_required", "release needs the binding manifest (actual IDs)")
    cv = manifest.get("corpus_version", binding.get("corpus_version")); iv = manifest.get("index_version", binding.get("index_version"))
    if not (cv and iv):
        raise ExecutionRefused("release_invalid", "manifest/binding lack corpus_version/index_version")
    return {"rule": RELEASE_PAYLOAD_RULE, "corpus_version": str(cv), "index_version": str(iv),
            "dw_parent": dict(sorted((manifest.get("dw_parent") or binding.get("dw_parent") or {}).items())), "dataset_id": str(binding["dataset_id"]),
            "docs": {str(k): str(v) for k, v in (binding.get("docs") or {}).items()}, "chunks": {str(k): str(v) for k, v in (binding.get("chunks") or {}).items()},
            "metadata_binding": dict(sorted((binding.get("metadata_binding") or {}).items())), "source_binding": dict(sorted((binding.get("source_binding") or {}).items()))}


def verify_release_against_authority(payload: dict, *, authority: dict, trust, binding: dict, pointer: dict, manifest: dict, now: datetime | None = None) -> dict:
    """post-GET 最终校验：root 批准的 authority（锚定 registry 记录）必须绑定 **payload digest**；binding/pointer/manifest 的 hash 必须与批准 payload 一致；
    binding 缺失 → 拒绝；dataset/binding 被替换（即使本地 pointer/manifest 自洽）→ payload digest 变 → 拒绝。trust 必填（RegistryTrustView / FixtureTrust）。"""
    if not isinstance(binding, dict) or not binding:
        raise ExecutionRefused("binding_required", "release needs the binding manifest (actual IDs)")
    pd = release_payload_digest(payload)
    # authority 记录内含 release_payload_sha256（由 root 批准时写入，属于批准内容）
    if authority.get("release_payload_sha256") != pd:
        raise ExecutionRefused("release_payload_mismatch", f"payload digest {pd[:12]} not bound by authority")
    if trust is None:
        raise ExecutionRefused("trusted_root_required", "release verification needs the anchored trust view")
    try:
        trust.approve_authority(authority, now=_utcnow(now))
    except Exception as e:  # noqa: BLE001
        if type(e).__name__ in ("TrustRefused", "ProvisioningRefused"):
            raise ExecutionRefused(e.code, e.detail) from None
        raise
    b_digest = digest({k: v for k, v in binding.items() if k not in AUTH_ENVELOPE_FIELDS and k != "binding_sha256"})
    if binding.get("binding_sha256") != b_digest:
        raise ExecutionRefused("binding_corrupt", "binding content hash != recorded")
    if pointer.get("binding_sha256") != b_digest:
        raise ExecutionRefused("pointer_binding_mismatch", "pointer.binding_sha256 != binding content hash")
    if binding.get("release_payload_sha256") != pd or manifest.get("release_payload_sha256") != pd:
        raise ExecutionRefused("binding_payload_mismatch", "binding/manifest must carry the approved payload digest")
    # binding **内容**必须等于批准 payload 的实际 ID 绑定（不只是携带同一 digest 字段）：docs/chunks/dataset 逐项比对（root replay probe: swapped binding）
    if str(binding.get("dataset_id")) != payload["dataset_id"] or manifest.get("dataset_id") != payload["dataset_id"]:
        raise ExecutionRefused("dataset_substituted", "dataset id differs from approved payload")
    if {str(k): str(v) for k, v in (binding.get("docs") or {}).items()} != payload["docs"] or {str(k): str(v) for k, v in (binding.get("chunks") or {}).items()} != payload["chunks"]:
        raise ExecutionRefused("binding_payload_mismatch", "binding docs/chunks differ from the approved payload (self-consistent hashes are not approval)")
    for k in ("metadata_binding", "source_binding"):
        if binding.get(k) is not None and {str(a): str(b) for a, b in binding[k].items()} != {str(a): str(b) for a, b in payload[k].items()}:
            raise ExecutionRefused("binding_payload_mismatch", f"binding {k} differs from the approved payload")
    if pointer.get("manifest_sha256") != manifest.get("manifest_sha256"):
        raise ExecutionRefused("pointer_manifest_mismatch", "pointer/manifest drift")
    # 读者侧重放：从 manifest+binding 重建 payload 必须与批准 payload 完全一致（替换 dataset/binding → 摘要变）
    if release_payload_digest(reconstruct_release_payload(manifest, binding)) != pd:
        raise ExecutionRefused("release_payload_mismatch", "payload reconstructed from manifest/binding != approved payload")
    return {"release_payload_sha256": pd, "binding_sha256": b_digest, "verified": True}


def release_version(*, index_version: str, release_payload_sha256: str, auth_sha256: str) -> str:
    """发布版本身份（full64）：{rule, kind=index, index_version, release_payload_sha256, auth_sha256} 的 canonical digest。
    目录名不进入任何文件 → 无自引用；同 payload+同 authority → 同目录同字节（幂等）；不同 payload 或不同 authority → 不同目录（旧版本保留，绝不覆盖）。"""
    if not (HEX64.fullmatch(index_version) and HEX64.fullmatch(release_payload_sha256) and HEX64.fullmatch(auth_sha256)):
        raise ExecutionRefused("release_invalid", "index_version/payload/auth sha must be 64hex")
    return digest({"rule": "m6-release-version@1", "kind": "index", "index_version": index_version, "release_payload_sha256": release_payload_sha256, "auth_sha256": auth_sha256})


def spot_check_keys(all_keys: list, *, seed: str, fraction: float = 0.02, minimum: int = 40) -> list:
    """确定性抽样（854 post-index 审计的选 key 规则；审计本身是后续独立步骤）：按 sha256(seed|review_key) 升序，n = max(minimum, ceil(fraction·N))。"""
    import math
    n = max(int(minimum), int(math.ceil(float(fraction) * len(all_keys))))
    return sorted(all_keys, key=lambda k: hashlib.sha256((seed + "|" + k).encode("utf-8")).hexdigest())[:n]


__all__ = ["EXEC_RULE", "RELEASE_PAYLOAD_RULE", "AUTH_ENVELOPE_FIELDS", "ExecutionRefused", "load_execution_plan", "subplan_digests", "describe_corpus_inputs", "verify_plan_inputs",
           "load_corpus_records", "select_probe_keys", "probe_batch", "require_grant_for_plan", "build_load_plan", "apply_load", "verify_resume_rows", "build_index_map_plan",
           "verify_index_map_readback", "apply_index_map", "paginate_unique", "verify_batch_subset", "prove_one_chunk", "run_state", "MutationGate", "release_payload", "release_payload_digest",
           "reconstruct_release_payload", "verify_release_against_authority", "release_version", "spot_check_keys", "digest", "file_sha256", "PROBE_KEYS_MAX", "PROBE_RULE", "DOC_NAMING"]
