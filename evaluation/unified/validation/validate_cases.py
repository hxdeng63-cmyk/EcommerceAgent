# -*- coding: utf-8 -*-
"""U1B 案例validator（v5-recovery，dev工具；root可原字节复制为
evaluation/unified/validation/validate_cases.py——脚本相对深度保持REPO计算：dev与
validation同在仓库根下第三层，REPO解析不变）。

对cases.json做结构+oracle可机械核对校验。不调用LLM/SQL/网络；只读既有文件。

输入根语义（v5修复）：
- 默认（无参数）：草案模式——候选输入读 Temp/u1_support/，结果写 dev/validator_run.json
  （原行为不变）。
- --case-root <dir>（冻结/指定输入根模式）：cases.json、case_schema.json、manifest
  （case_root内manifest_draft.json或freeze_manifest.json；--source-map文件本身含
  cases_sha256时即作为manifest）、oracle/oracle_bindings.json、oracle/source_hashes.json、
  oracle/semantic_status_mapping.json 全部从case_root读取；REPO仅作未映射旧源解析。
- --result-out <path>：结果写该独立路径（仅为该显式路径创建父目录）；任何模式下给出即
  只写该路径。冻结模式未给 --result-out → 仅stdout，不写任何输入目录。
- 冻结source-map必须恰含两条合格映射（agent/unified/contract.py、
  agent/unified/contract_legacy_compat.py）：缺映射键/缺快照文件/越权映射/
  realpath解析后越出case_root 一律FATAL exit 2，不悄悄退回live新源。

退出码：0=全部通过；1=存在ERROR；2=FATAL（环境/映射违规）。
"""
import argparse
import hashlib
import json
import os
import re
import sys
from decimal import Decimal

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
OUT = os.path.join(REPO, "Temp", "u1_support")  # 默认草案模式候选根（原行为）
VALIDATOR_VERSION = "u1b-validator-5-recovery"

_ap = argparse.ArgumentParser(add_help=False)
_ap.add_argument("--case-root")
_ap.add_argument("--source-map")
_ap.add_argument("--result-out")
_args, _ = _ap.parse_known_args()

# 仅这两个本批新契约源允许冻结规范快照映射；旧保护源一律原路径/原SHA真核
ALLOWED_SNAPSHOT_SOURCES = {"agent/unified/contract.py",
                            "agent/unified/contract_legacy_compat.py"}
SOURCE_MAP = {}          # orig_path -> snapshot绝对路径（realpath）
FROZEN_SHAS = {}         # orig_path -> 冻结绑定SHA（manifest source_resolution_map提供时）
CASE_ROOT = None
MANIFEST_PATH = None
RESULT_OUT = os.path.abspath(_args.result_out) if _args.result_out else None
RESOLVER_MODE = "default_draft"


def fatal(msg):
    print("FATAL:", msg)
    sys.exit(2)


if _args.case_root or _args.source_map:
    if not (_args.case_root and _args.source_map):
        fatal("--case-root 与 --source-map 必须同时提供")
    CASE_ROOT = os.path.realpath(os.path.abspath(_args.case_root))
    if not os.path.isdir(CASE_ROOT):
        fatal("case_root不存在: %s" % _args.case_root)
    try:
        with open(_args.source_map, encoding="utf-8") as f:
            sm_doc = json.load(f)
    except Exception as e:  # noqa: BLE001
        fatal("source_map读取失败: %s" % e)
    if not isinstance(sm_doc, dict) or \
            not isinstance(sm_doc.get("source_resolution_map"), dict) or \
            not sm_doc["source_resolution_map"]:
        fatal("source_map缺映射键（source_resolution_map缺失/为空）")
    sm = sm_doc["source_resolution_map"]
    # 恰两条合格映射：越权映射 / 缺映射键 一律FATAL 2（先判越权保留旧控制语义）
    overscope = set(sm.keys()) - ALLOWED_SNAPSHOT_SOURCES
    missing = ALLOWED_SNAPSHOT_SOURCES - set(sm.keys())
    if overscope:
        fatal("source_map越权映射（仅新契约源可映射，保护源必须原路径真核）: %s"
              % sorted(overscope))
    if missing:
        fatal("source_map缺合格映射键（冻结模式须包含全部两条新契约源映射）: %s"
              % sorted(missing))
    if overscope:
        fatal("source_map越权映射（仅新契约源可映射，保护源必须原路径真核）: %s"
              % sorted(overscope))
    for orig, entry in sm.items():
        rel = entry if isinstance(entry, str) else (entry or {}).get("snapshot")
        if not isinstance(rel, str) or not rel:
            fatal("映射项缺快照相对路径: %s" % orig)
        snap = os.path.realpath(os.path.join(CASE_ROOT, rel))
        # 真实解析后的绝对路径判界（防符号链接/../越出case_root）
        if snap != CASE_ROOT and not snap.startswith(CASE_ROOT + os.sep):
            fatal("snapshot越出case_root（realpath判界）: %s" % rel)
        if not os.path.isfile(snap):
            fatal("映射快照缺失（不以缺文件跳过）: %s" % rel)
        SOURCE_MAP[orig] = snap
        if isinstance(entry, dict) and entry.get("frozen_sha256"):
            FROZEN_SHAS[orig] = entry["frozen_sha256"]
    if set(SOURCE_MAP.keys()) != ALLOWED_SNAPSHOT_SOURCES:
        fatal("source_map映射集合!=恰两条合格映射: %s" % sorted(SOURCE_MAP.keys()))
    RESOLVER_MODE = ("frozen_spec(case_root=%s, mapped=%s)" % (
        os.path.relpath(CASE_ROOT, REPO), sorted(SOURCE_MAP.keys())))


def open_frozen_bytes(path):
    """冻结规范源解析：映射内→case_root不可变快照（字节须等于所绑冻结SHA）；
    映射外→仓库原路径原SHA真核。原path始终为规范来源记录。"""
    if path in SOURCE_MAP:
        with open(SOURCE_MAP[path], "rb") as f:
            return f.read()
    with open(os.path.join(REPO, path), "rb") as f:
        return f.read()


def load_from_root(rel):
    """冻结模式：全部候选输入取自case_root；默认模式：Temp/u1_support草案根。"""
    base = CASE_ROOT if CASE_ROOT else OUT
    p = os.path.join(base, rel)
    if not os.path.isfile(p):
        fatal("候选输入缺失（input root=%s）: %s" % (base, rel))
    with open(p, encoding="utf-8") as f:
        return json.load(f)


results = {"record_type": "U1B validator运行记录", "validator_version": VALIDATOR_VERSION,
           "errors": [], "warnings": [], "checks": [], "resolver_mode": None}


def err(cid, msg):
    results["errors"].append({"case_id": cid, "error": msg})


def ok(name, detail):
    results["checks"].append({"check": name, "result": "pass", "detail": detail})


def resolve_pointer(doc, pointer):
    """RFC6901子集：/a/b/0；键按字符串精确匹配。"""
    if pointer == "":
        return doc
    cur = doc
    for part in pointer.split("/")[1:]:
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, list):
            cur = cur[int(part)]
        else:
            cur = cur[part]
    return cur


def sha256_file(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def chash(o):
    return hashlib.sha256(json.dumps(o, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


# 1) 载入（v5：全部候选输入由case-root决定；REPO仅未映射旧源）
try:
    cases_doc = load_from_root("cases.json")
    schema_doc = load_from_root("case_schema.json")
    src_hashes = load_from_root(os.path.join("oracle", "source_hashes.json"))
    sem_doc = load_from_root(os.path.join("oracle", "semantic_status_mapping.json"))
    bind_doc = load_from_root(os.path.join("oracle", "oracle_bindings.json"))
    if CASE_ROOT and sm_doc.get("cases_sha256"):
        manifest = sm_doc            # --source-map文件本身即manifest（root正式布局）
        MANIFEST_PATH = os.path.abspath(_args.source_map)
    elif CASE_ROOT:
        for cand in ("manifest_draft.json", "freeze_manifest.json"):
            p = os.path.join(CASE_ROOT, cand)
            if os.path.isfile(p):
                with open(p, encoding="utf-8") as f:
                    manifest = json.load(f)
                MANIFEST_PATH = p
                break
        else:
            fatal("case_root内缺manifest（manifest_draft.json/freeze_manifest.json）")
    else:
        manifest = load_from_root("manifest_draft.json")
        MANIFEST_PATH = os.path.join(OUT, "manifest_draft.json")
except SystemExit:
    raise
except Exception as e:  # noqa: BLE001
    fatal("load: %s" % e)

cases = cases_doc["cases"]
SEM_MAPPING = sem_doc
SEM_MAP_ABSTRACTS = {m["abstract"] for m in SEM_MAPPING["status_mappings"]}
_sc = SEM_MAPPING["source_contracts"]
for _k, _rel in (("contract_py", "agent/unified/contract.py"),
                 ("contract_legacy_compat_py", "agent/unified/contract_legacy_compat.py"),
                 ("planner_anchor_evidence", "agent/commerce/planner.py")):
    try:
        _h = hashlib.sha256(open_frozen_bytes(_rel)).hexdigest()
    except OSError:
        _h = None
    if _h != _sc[_k]["sha256"]:
        err("SEMMAP", "mapping source contract sha mismatch: %s" % _rel)

# 1b) 冻结模式一致性：manifest source_resolution_map 与生效映射逐项一致（缺/异即FATAL）
if CASE_ROOT:
    m_map = manifest.get("source_resolution_map")
    if not isinstance(m_map, dict) or not m_map:
        fatal("冻结模式manifest缺source_resolution_map（缺映射）")
    if set(m_map.keys()) != ALLOWED_SNAPSHOT_SOURCES:
        fatal("manifest source_resolution_map!=恰两条合格映射: %s" % sorted(m_map.keys()))
    for orig, entry in m_map.items():
        rel = entry.get("snapshot") if isinstance(entry, dict) else entry
        fz = entry.get("frozen_sha256") if isinstance(entry, dict) else None
        snap = os.path.realpath(os.path.join(CASE_ROOT, rel))
        if snap != CASE_ROOT and not snap.startswith(CASE_ROOT + os.sep):
            fatal("manifest snapshot越出case_root: %s" % rel)
        if snap != SOURCE_MAP.get(orig):
            fatal("manifest source_resolution_map与--source-map不一致: %s" % orig)
        actual = sha256_file(snap)
        if fz and fz != actual:
            fatal("manifest frozen_sha256 != 快照实测SHA: %s" % orig)
        FROZEN_SHAS[orig] = fz or actual
    for name, finfo in manifest.get("files", {}).items():
        if name.startswith("oracle/spec_snapshots/"):
            p = os.path.join(CASE_ROOT, name)
            if not os.path.isfile(p) or sha256_file(p) != finfo.get("sha256"):
                fatal("快照文件缺失或SHA不一致: %s" % name)
    ok("freeze map consistency", "恰两条映射；manifest/map/snapshot三方一致")

# 2) 结构
ok("count", "cases=%d" % len(cases))
if len(cases) != 48:
    err("STRUCT", "cases!=48 (input root=%s)" % (CASE_ROOT or OUT))
grp = {}
for c in cases:
    grp[c["group"]] = grp.get(c["group"], 0) + 1
if grp != {"routing": 12, "multi_turn": 12, "cross_capability_evidence": 8,
           "fault_lifecycle": 8, "compatibility_isolation": 8}:
    err("STRUCT", "group counts wrong: %s" % grp)
else:
    ok("groups", json.dumps(grp, ensure_ascii=False))
REQ_FIELDS = ["case_id", "group", "class", "title", "capability_tags",
              "conversation_policy", "precondition", "turns", "expected", "oracle",
              "scoring", "boundary", "stage_binding", "measurement_plan"]
if sorted(schema_doc.get("case_required_fields") or []) != sorted(REQ_FIELDS):
    err("SCHEMA", "case_schema.json case_required_fields != validator required set")
ids = set()
for c in cases:
    cid = c.get("case_id", "?")
    if not re.match(r"^U1B-(RT|MT|CE|FL|CI)-[0-9]{2}$", cid):
        err(cid, "case_id pattern")
    if cid in ids:
        err(cid, "duplicate id")
    ids.add(cid)
    for f in REQ_FIELDS:
        if f not in c:
            err(cid, "missing field %s" % f)
    if c["class"] == "normal":
        if c["boundary"].get("mode") != "real" or c["boundary"].get("fixture_allowed") is not False:
            err(cid, "normal case must be mode=real, fixture_allowed=false")
        if c["boundary"].get("must_true_pass") and c["group"] not in (
                "routing", "multi_turn", "cross_capability_evidence"):
            err(cid, "must_true_pass outside normal groups")
    else:
        mode = c["boundary"].get("mode")
        if mode not in ("real_lifecycle", "fixture"):
            err(cid, "governance mode invalid: %s" % mode)
        if mode == "fixture" and not c["boundary"].get("fixture_mechanism"):
            err(cid, "fixture case missing fixture_mechanism")
    if not c["scoring"].get("checks"):
        err(cid, "no scoring checks")
    if not c["scoring"].get("fail_if"):
        err(cid, "no fail_if")
    if not c["stage_binding"]:
        err(cid, "no stage_binding")
    if c["group"] == "multi_turn" and len(c["turns"]) < 2:
        err(cid, "multi_turn case must have >=2 turns")
    for r in c["oracle"].get("refs", []):
        kind = r.get("kind", "json_pointer")
        if kind == "code_symbol":
            if "pointer" in r:
                err(cid, "code_symbol ref must not claim JSON pointer")
        else:
            if str(r.get("path", "")).endswith(".py"):
                err(cid, "python source ref must use code_symbol (not JSON pointer): %s"
                    % r.get("path"))
            if r.get("match") not in ("exact", "subset", "substring"):
                err(cid, "json_pointer ref missing explicit match_mode: %s" %
                    r.get("pointer"))
ok("per-case fields", "required fields/class/boundary/scoring checked")

# 3) 硬通过项覆盖
need = {"U1B-RT-01", "U1B-RT-04", "U1B-RT-07", "U1B-MT-09", "U1B-CE-01"}
must = set(cases_doc["counts"]["must_true_pass_ids"])
if not need.issubset(must):
    err("HARD", "must_true_pass missing: %s" % (need - must))
else:
    ok("must_true_pass", "三能力真实成功+混合+重启已完成上下文全覆盖")

# 3b) rev2机制断言：CI-06已收口澄清控制 / FL-05角色桶前置 / 映射rev2语义（机制fixture，
#     非业务成绩；不改分母/阈值/硬项）
by_id = {c["case_id"]: c for c in cases}
ci06 = by_id.get("U1B-CI-06")
if ci06:
    tidx = {t["turn_index"] for t in ci06["turns"]}
    if not {5, 6, 7}.issubset(tidx):
        err("CI-06", "missing clarification control turns t5/t6/t7: %s" % sorted(tidx))
    if "clarified" not in (ci06["expected"].get("status") or []):
        err("CI-06", "expected.status missing clarified (settled awaiting)")
    checks = {c["check_id"]: c["rule"] for c in ci06["scoring"]["checks"]}
    for t in ("t5", "t6", "t7"):
        if t not in checks:
            err("CI-06", "scoring.checks missing %s" % t)
    if checks.get("t5") and "PermitReleaseRule" not in checks["t5"]:
        err("CI-06", "t5 rule must bind PermitReleaseRule")
    if checks.get("t6") and "不占死容量2" not in checks["t6"]:
        err("CI-06", "t6 rule must encode capacity-2 non-leak")
    if checks.get("t7") and "may_release=False" not in checks["t7"]:
        err("CI-06", "t7 rule must encode runner-not-exited refusal")
    fails = " ".join(ci06["scoring"].get("fail_if") or [])
    if "仍占用全局容量2" not in fails or "未退出被提前释放" not in fails or \
            "手填True" not in fails:
        err("CI-06", "fail_if must encode settled-leak/early-release/no-hand-filled-True")
    fm = ci06["boundary"].get("fixture_mechanism") or ""
    if "真实冻结Worker" not in fm or "禁止手填True" not in fm or \
            "U1-01/U1-03" not in fm:
        err("CI-06", "fixture_mechanism must mark real Worker layer + no hand-filled True "
                     "+ real Dispatcher E2E deferred to U1-01/U1-03")
    syms = {r.get("symbol") for r in ci06["oracle"].get("refs", [])
            if r.get("path") == "agent/unified/contract.py"}
    if not {"EXECUTION_SETTLED", "TurnFifoRule"}.issubset(syms):
        err("CI-06", "oracle refs missing EXECUTION_SETTLED/TurnFifoRule code symbols")
    ok("CI-06 rev2 controls", "已收口澄清不占死容量2/未退出拒释放/fixture层标注")
fl05 = by_id.get("U1B-FL-05")
if fl05:
    fm = fl05["boundary"].get("fixture_mechanism") or ""
    if "CHAT_BUDGET_BY_ROLE" not in fm:
        err("FL-05", "fixture_mechanism must target rev2 chat role bucket")
    note = fl05["oracle"].get("note") or ""
    if "角色分桶" not in note or "先查后扣" not in note:
        err("FL-05", "oracle note must encode dual-layer bucket+total semantics")
    led = [c["rule"] for c in fl05["scoring"]["checks"] if c["check_id"] == "ledger"]
    if led and ("双层台账" not in led[0] or "零副作用" not in led[0]):
        err("FL-05", "ledger check must encode bucket+total ledger and zero side effects")
    ok("FL-05 rev2 buckets", "预算故障前置符合角色桶约束")
crb = SEM_MAPPING.get("chat_role_budget_mapping") or {}
if crb.get("chat_total_per_turn") != 12 or crb.get("tool_total_per_turn") != 12 or \
        (crb.get("role_buckets") or {}).get("supervisor") != 4 or \
        (crb.get("role_buckets") or {}).get("business_knowledge") != 2 or \
        (crb.get("role_buckets") or {}).get("web_research") != 2 or \
        "commerce_analysis:<child_task_id>" not in \
        str((crb.get("role_buckets") or {}).get("commerce_analysis")) or \
        (crb.get("capability_submit_budget_per_turn") or {}) != \
        {"commerce_analysis": 2, "business_knowledge": 1, "web_research": 1}:
    err("SEMMAP", "chat_role_budget_mapping != contract rev2 constants "
                  "(4/2/2/per-child2+total12; submit 2/1/1)")
else:
    ok("semantic mapping rev2", "EXECUTION_SETTLED/TurnFifoRule/ChatRoleBudget语义已入映射")
pdl = SEM_MAPPING.get("predicate_dto_legend") or {}
if "EXECUTION_SETTLED" not in (pdl.get("TaskState") or "") or \
        "EXECUTION_SETTLED" not in (pdl.get("PermitReleaseRule") or "") or \
        "TurnFifoRule" not in pdl:
    err("SEMMAP", "predicate legend missing rev2 settled/FIFO semantics")

# 4) oracle refs 逐条解析+SHA核对
KBM = None
for c in cases:
    cid = c["case_id"]
    for r in c["oracle"].get("refs", []):
        mapped = r["path"] in SOURCE_MAP
        if mapped:
            b = open_frozen_bytes(r["path"])
            actual = hashlib.sha256(b).hexdigest()
            if actual != r["sha256"]:
                err(cid, "snapshot sha != frozen bound sha: %s" % r["path"])
                continue
            text = b.decode("utf-8", errors="replace")
            kind = r.get("kind", "json_pointer")
            if kind == "code_symbol":
                if r["symbol"] not in text:
                    err(cid, "code symbol absent (snapshot): %s" % r["symbol"])
                continue
            doc = json.loads(text)
        else:
            p = os.path.join(REPO, r["path"])
            if not os.path.exists(p):
                err(cid, "ref path missing: %s" % r["path"])
                continue
            actual = sha256_file(p)
            if actual != r["sha256"]:
                err(cid, "sha drift: %s" % r["path"])
                continue
            kind = r.get("kind", "json_pointer")
            if kind == "code_symbol":
                text = open(p, encoding="utf-8", errors="replace").read()
                if r["symbol"] not in text:
                    err(cid, "code symbol absent: %s" % r["symbol"])
                continue
            doc = json.load(open(p, encoding="utf-8"))
        try:
            val = resolve_pointer(doc, r["pointer"])
        except Exception as e:  # noqa: BLE001
            err(cid, "pointer resolve fail %s: %s" % (r["pointer"], e))
            continue
        match = r.get("match", "exact")
        if match == "substring":
            if not isinstance(val, str) or r["expect_value"] not in val:
                err(cid, "substring miss @%s" % r["pointer"])
            continue
        if match == "subset":
            if not isinstance(val, dict):
                err(cid, "subset target not dict @%s" % r["pointer"])
            else:
                for k, v in r["expect_value"].items():
                    if k not in val or val[k] != v:
                        err(cid, "subset mismatch @%s key=%s" % (r["pointer"], k))
            continue
        if isinstance(r["expect_value"], (dict, list)) or isinstance(val, (dict, list)):
            if json.dumps(val, sort_keys=True, ensure_ascii=False,
                          separators=(",", ":")) != json.dumps(
                    r["expect_value"], sort_keys=True, ensure_ascii=False,
                    separators=(",", ":")):
                err(cid, "pointer value mismatch @%s" % r["pointer"])
        elif val != r["expect_value"]:
            err(cid, "pointer value mismatch @%s (actual=%r)" % (r["pointer"], val))
    # kb_entry content_sha 核对
    for cb in (c["expected"].get("citation_bindings") or []):
        ke = cb.get("kb_entry")
        if ke:
            if KBM is None:
                KBM = json.load(open(os.path.join(REPO, ke["path"]), encoding="utf-8"))
            e = resolve_pointer(KBM, ke["pointer"])
            if e.get("entry_id") != ke["entry_id"] or e.get("content_sha256") != ke["content_sha256"]:
                err(cid, "kb_entry mismatch: %s" % ke["entry_id"])
    for av in (c["expected"].get("anti_values") or []):
        if "path" in av:
            p = os.path.join(REPO, av["path"])
            if sha256_file(p) != av.get("sha256"):
                err(cid, "anti_value sha drift")
            try:
                doc = json.load(open(p, encoding="utf-8"))
                val = resolve_pointer(doc, av["pointer"])
            except Exception as e:  # noqa: BLE001
                err(cid, "anti_value pointer fail: %s" % e)
                continue
            if str(val) != str(av["value"]):
                err(cid, "anti_value mismatch @%s" % av["pointer"])
    # FactRef source_ref 一致性
    for fb in (c["expected"].get("fact_bindings") or []):
        sr = fb.get("source_ref") or {}
        for k in ("path", "sha256", "pointer", "expect_value"):
            if k not in sr:
                err(cid, "FactRef source_ref missing %s" % k)
        basis = fb.get("basis") or {}
        if basis.get("basis_type") == "registry":
            bp = os.path.join(REPO, basis.get("path", ""))
            if not os.path.exists(bp) or sha256_file(bp) != basis.get("sha256"):
                err(cid, "basis registry sha drift: %s" % basis.get("path"))
            else:
                try:
                    reg = json.load(open(bp, encoding="utf-8"))
                    entry = resolve_pointer(reg, basis.get("entry_pointer", ""))
                    if entry.get("metric_id") != basis.get("registry_metric_id") or \
                            entry.get("unit") != fb.get("unit"):
                        err(cid, "FactRef metric_id/unit not registry-exact: %s" %
                            fb.get("metric_id"))
                except Exception as e:  # noqa: BLE001
                    err(cid, "basis resolve fail: %s" % e)
        elif basis.get("basis_type") == "kb_record":
            if not str(sr.get("path", "")).startswith(("knowledge/staging",
                                                       "knowledge/generated")):
                err(cid, "kb_record basis source_ref not a KB record: %s" % sr.get("path"))
    for st in (c["expected"].get("status") or []):
        if st not in SEM_MAP_ABSTRACTS:
            err(cid, "status token not in semantic mapping: %s" % st)
    if cid == "U1B-CE-04":
        if c["expected"].get("capability_route") != ["research"]:
            err(cid, "CE04 must route research (staging help card not in knowledge scope)")
        cbs = c["expected"].get("citation_bindings") or []
        if not cbs or not any("validity_rule" in cb for cb in cbs):
            err(cid, "CE04 missing validity_rule in citation_bindings")
        if not any(">2018" in (cb.get("validity_rule") or "") for cb in cbs):
            err(cid, "CE04 validity_rule must encode '>2018' criterion")
        if any("updated_at" in (cb.get("require_fields") or []) for cb in cbs):
            err(cid, "CE04 must not require exact snapshot updated_at as runtime value")
        if not c["expected"].get("past_version_anchor"):
            err(cid, "CE04 missing past_version_anchor (2025 snapshot as past evidence only)")
    if cid == "U1B-CE-07":
        eb = c["expected"].get("evidence_branches") or {}
        for k in ("insufficient", "verified_with_source"):
            if k not in eb:
                err(cid, "CE07 missing evidence branch: %s" % k)
        vf = (eb.get("verified_with_source") or {}).get("required_fields") or []
        if len(vf) < 7:
            err(cid, "CE07 verified branch needs 7 required evidence fields")
        fails = " ".join(c["scoring"].get("fail_if") or [])
        if "运行期依据搜索结果要求修改本例判据" not in fails:
            err(cid, "CE07 fail_if must encode no-runtime-revision rule")
        oss = c["expected"].get("old_snapshot_status") or {}
        if oss.get("status") != "unverified_excluded" or                 "过去背景" not in (oss.get("meaning") or ""):
            err(cid, "CE07 old_snapshot_status must stay past-background unverified_excluded")
    if cid == "U1B-CI-07":
        want = SEM_MAPPING["legacy_api_mapping"]["post_api_task_response_fields"]
        if sorted(c["expected"].get("legacy_response_fields") or []) != sorted(want):
            err(cid, "CI-07 legacy response fields != contract legacy fields")
        bound = [r for r in c["oracle"].get("refs", [])
                 if r.get("path") == "agent/unified/contract.py"]
        if bound and bound[0].get("sha256") != _sc["contract_py"]["sha256"]:
            err(cid, "CI-07 contract binding sha != semantic mapping source sha")
ok("oracle refs", "all pointers resolved & SHAs matched (errors listed if any)")

# 4b) oracle_bindings镜像一致性（case_root内读取）
brefs = bind_doc.get("refs") or {}
if set(brefs.keys()) != ids:
    err("BINDINGS", "oracle_bindings case-id set != cases.json ids")
else:
    if ci06 is not None:
        syms = {r.get("symbol") for r in (brefs["U1B-CI-06"].get("refs") or [])
                if r.get("path") == "agent/unified/contract.py"}
        if not {"EXECUTION_SETTLED", "TurnFifoRule"}.issubset(syms):
            err("BINDINGS", "CI-06 mirror missing settled/FIFO symbols")
    if fl05 is not None and (brefs["U1B-FL-05"].get("note") or "") != \
            (fl05["oracle"].get("note") or ""):
        err("BINDINGS", "FL-05 mirror note != cases.json note")
    b7 = brefs.get("U1B-CI-07") or {}
    b7bound = [r for r in (b7.get("refs") or [])
               if r.get("path") == "agent/unified/contract.py"]
    if b7bound and b7bound[0].get("sha256") != _sc["contract_py"]["sha256"]:
        err("BINDINGS", "CI-07 mirror contract sha != semantic mapping source sha")
    ok("oracle bindings mirror", "48 case ids; CI-06/FL-05/CI-07 mirror consistent")

# 5) 数值内部一致性（独立从oracle文件推导，验证锚点自身可信）
SRC = json.load(open(os.path.join(REPO, "evaluation/commerce/cases/oracle/results/"
                                  "m5_source_oracles.json"), encoding="utf-8"))
mc = SRC["monthly_chain_candidate"]
t = mc["monthly_table"]["2018-06"]
m01 = Decimal(t["m01_monthly_revenue_unrounded"])
m02 = Decimal(t["m02_monthly_orders"])
m04 = Decimal(t["m04_avg_order_value_unrounded"])
if (m01 / m02) != m04:
    err("ANCHOR", "m04 != m01/m02 for 2018-06")
cats = mc["m11_monthly"]["2018-06"]["categories"]
s = sum(Decimal(v["amount_unrounded"]) for v in cats.values())
tot = Decimal(mc["m11_monthly"]["2018-06"]["total_unrounded"])
if s != tot or tot != m01:
    err("ANCHOR", "m11 monthly sum/total/cross inconsistent: %s %s %s" % (s, tot, m01))
if mc["m11_monthly"]["2018-06"]["shares_sum_equals_total"] is not True:
    err("ANCHOR", "shares_sum flag")
c08 = json.load(open(os.path.join(REPO, "docs/implementation/runtime/M4_independent_oracles/"
                                  "oracles.json"), encoding="utf-8"))["cases"][
    "C08_multicategory_set_dedup"]
if c08["watches_gifts_orders"] + c08["health_beauty_orders"] - c08["orders_in_both"] != \
        c08["union_dedup_orders"]:
    err("ANCHOR", "C08 arithmetic")
ok("anchor self-consistency", "m04=m01/m02; m11 sum=total=m01; C08 union arithmetic")

# 6) manifest草稿：逐例hash+文件hash+不自指
recomputed = {c["case_id"]: chash(c) for c in cases}
if manifest["cases_sha256"] != recomputed:
    diff = [k for k in recomputed if manifest["cases_sha256"].get(k) != recomputed[k]]
    err("MANIFEST", "per-case hash mismatch: %s" % diff[:5])
else:
    ok("manifest per-case hash", "48/48 canonical hashes match")
for name, finfo in manifest["files"].items():
    if CASE_ROOT:
        p = os.path.join(CASE_ROOT, name)   # 冻结模式：files相对case_root逐字节核
    else:
        p = os.path.join(REPO, finfo["path"])
    if finfo["sha256"] and (not os.path.isfile(p) or sha256_file(p) != finfo["sha256"]):
        err("MANIFEST", "file sha mismatch: %s" % name)
own = sha256_file(MANIFEST_PATH)
blob = json.dumps(manifest, ensure_ascii=False)
if own in blob:
    err("MANIFEST", "self-reference detected")
else:
    ok("manifest no-self-reference", "manifest sha absent from body")
ok("manifest files", "cases/oracle/schema/design/snapshots file hashes verified")

# 7) source_hashes 复核（映射内源→case_root快照字节==冻结SHA；映射外→repo原路径真核）
for rel, h in src_hashes["files"].items():
    try:
        actual = hashlib.sha256(open_frozen_bytes(rel)).hexdigest()
    except OSError:
        actual = None
    if actual != h:
        err("SRCHASH", "mismatch: %s" % rel)
ok("source_hashes", "%d files verified" % len(src_hashes["files"]))

results["resolver_mode"] = RESOLVER_MODE
results["input_root"] = CASE_ROOT if CASE_ROOT else OUT
if SOURCE_MAP:
    results["resolver_note"] = ("映射内源=case_root不可变快照（字节==冻结绑定SHA）；"
                                "映射外源=仓库原路径原SHA真核；原path仍为规范来源记录；"
                                "current_runtime_source_sha属运行证据字段，不冒充冻结字节")
results["summary"] = {"cases": len(cases), "groups": grp,
                      "must_true_pass": sorted(must),
                      "error_count": len(results["errors"])}

# FactRef source_ref=KBM指针 例（CE-06 counts）: 指针/counts 是 dict，已由第4步 deep 比对覆盖
out_json = json.dumps(results, ensure_ascii=False, indent=1)
if RESULT_OUT:
    parent = os.path.dirname(RESULT_OUT)
    if parent:
        os.makedirs(parent, exist_ok=True)   # 仅为显式result-out路径创建父目录
    with open(RESULT_OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(out_json + "\n")
    print("result written:", RESULT_OUT)
elif CASE_ROOT:
    print(out_json)
    print("freeze mode without --result-out: stdout only (no file written)")
else:
    out_path = os.path.join(OUT, "dev", "validator_run.json")
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(out_json + "\n")
    print("result written:", out_path)
print("validator errors:", len(results["errors"]))
for e in results["errors"][:20]:
    print(" -", e.get("case_id"), e.get("error"))
print("checks passed:", len(results["checks"]))
sys.exit(0 if not results["errors"] else 1)
