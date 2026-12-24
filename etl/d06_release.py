"""D06 发布/回退真正 CLI（fail-closed 状态机 + 持久 journal/gate/pointer；本模块不冒称已实测）。

命令面（准确用法见 docs/implementation/D06/lifecycle_implementation.md）：
  python -X utf8 etl/d06_release.py publish  --manifest <loader manifest.json> --results <d06_results.json>
        [--dq10-result <dq10_result.json>] [--state-dir DIR]
        [--fail-after STEP --rehearsal]          # 受控演练注入（两参数必须成对）
  python -X utf8 etl/d06_release.py recover  --direction {rollback,forward}
        [--manifest M --results R]               # forward 必须带两者（重新过门禁）
  python -X utf8 etl/d06_release.py rollback [--state-dir DIR]
  python -X utf8 etl/d06_release.py status   [--state-dir DIR] [--live]

硬语义（root 任务 A/B/C）：
- publish 前置：manifest 与当前 identity（db/data_version/九源 hash/完整语义 hash）全等
  （identity_d06.resolve_loaded_target + 本模块九源 sha 复核 + identity_inputs 强制非空）；
  d06_results 的 DQ01-07 全部 ok=true、registry∩oracle_map 的 9 个 metric_id 逐项
  match is True 且有非 None 实测证据（None=="None" 假通过拒绝）、DQ10 独立实测 pass；
  候选库对象集恰为 23 物理表（无视图/无探针/无多余）；缺任何一项 → 非零退出并列缺失。
- 只接受当前派生候选 commerce_dw_cand_g*（主库 commerce_dw 硬拒绝）。
- 持久状态全在 state-dir（默认 docs/implementation/D06）：release_gate.json /
  release_journal.json / active_data_version.json，全部 temp+os.replace 原子写。
- 顺序：gate closed → journal（旧 5 视图真实 SHOW CREATE/旧 pointer/计划新定义）→
  逐视图切换（每步 DDL 成功后立即持久）→ 依赖图实查 → pointer 最后写 → journal
  released → gate open。任一步失败：恢复旧定义/旧 pointer，gate 保持 closed；
  首发无旧 active 失败 → 不写 pointer、不冒充 old active。
- 视图切换范围=4 个直接引用主库物理表的稳定视图（dws_sales_monthly /
  dws_logistics_monthly / v_order_logistics / ads_v_category_ranking）；
  ads_v_sales_overview 定义本身引用主库视图 dws_sales_monthly，切换后经传递依赖
  指向候选——不改其定义，依赖图校验做传递解析验证（真实 Doris 5.7.99 SHOW CREATE
  VIEW 三段名 `internal`.`db`.`obj` 格式，2026-12-03 实库只读取样确认）。
- recover/rollback 逐视图按 live 定义分类（old/new/unknown）；unknown 一律拒绝覆盖
  （防掩盖他人修改）；journal 从磁盘读取（重启不靠内存）。
- SQL 凭据仅进程内读 ignored deploy/doris/.env.local（cfg_read 同 loader），
  不入 argv、不打印；异常仅打印类型不打印 raw 文本。
- 退出码：0 成功；2 拒绝（缺参/门禁未完成/校验失败）；3 半切换需 recover；
  4 执行失败（fail-closed 已收敛）；5 恢复遇到未知定义拒绝收敛。
- 跨对象非原子（Doris 无此保证）——如实依赖 fail-closed+恢复，不做原子宣称。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import identity_d06 as I  # noqa: E402

OUTD = REPO / "docs/implementation/D06"
DEFAULT_STATE_DIR = OUTD
GATE = DEFAULT_STATE_DIR / "release_gate.json"
JOURNAL = DEFAULT_STATE_DIR / "release_journal.json"
POINTER = DEFAULT_STATE_DIR / "active_data_version.json"

STABLE_VIEWS = [
    "dws_sales_monthly",
    "dws_logistics_monthly",
    "v_order_logistics",
    "ads_v_category_ranking",
    "ads_v_sales_overview",
]
# 直接引用主库物理表、需要改定义切到候选库的视图；ads_v_sales_overview 经传递依赖跟随
SWITCH_VIEWS = ["dws_sales_monthly", "dws_logistics_monthly", "v_order_logistics", "ads_v_category_ranking"]
FOLLOW_VIEWS = ["ads_v_sales_overview"]
PHYSICAL_23 = [
    "ods_orders",
    "ods_order_items",
    "ods_order_payments",
    "ods_order_reviews",
    "ods_customers",
    "ods_products",
    "ods_sellers",
    "ods_geolocation",
    "ods_category_translation",
    "dim_date",
    "dim_category",
    "dim_product",
    "dim_customer",
    "dim_seller",
    "dim_geo_zip_state",
    "dwd_fact_order",
    "dwd_fact_order_item",
    "dwd_fact_payment",
    "dwd_fact_review",
    "bridge_order_category",
    "bridge_order_seller",
    "dws_sales_monthly_v1",
    "dws_logistics_monthly_v1",
]
PROTECTED_MAIN = "commerce_dw"
PROBE_PREFIX = "d02_"
DQ_REQUIRED = [
    "DQ01_source_row_conservation_9src_keys",
    "DQ02_no_unexplained_orphans",
    "DQ03_amount_cent_conservation_full_and_delivered_symmetric",
    "DQ04_dws_vs_fact_monthly_per_field",
    "DQ05_dim_keys_unique_c_equals_k",
    "DQ06_date_exclusion_conservation",
    "DQ07_payment_vs_items_diff_distribution",
    "DQ01_geo_content_integrity_double",
]
FAIL_AFTER_STEPS = {"gate_close", "journal_write", "graph_verify", "pointer_write", "gate_open"} | {
    f"view:{v}" for v in SWITCH_VIEWS
}
CAND_DB_RE = re.compile(
    r"^commerce_dw_cand_g[0-9a-f]{12}(_r01)?$"
)  # generation 枚举派生形态（primary=base；rehearsal_b=base_r01）
QUAL_REF = re.compile(r"`([A-Za-z0-9_]+)`\.`([A-Za-z0-9_]+)`\.`([A-Za-z0-9_]+)`")

# 退出码
EX_OK, EX_REFUSED, EX_HALF_SWITCH, EX_FAILED, EX_UNKNOWN_STATE = 0, 2, 3, 4, 5


class ReleaseError(Exception):
    """受控失败（触发 fail-closed 收敛；不携带任何原始 DB/凭据文本）。"""


def _h(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def atomic_write_json(path: Path, obj) -> None:
    """temp+os.replace 原子写（同目录；崩溃不留半文件）。"""
    path = Path(path)
    tmp = path.with_name(path.name + f".tmp-{os.getpid()}")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    os.replace(tmp, path)


def read_json_opt(path: Path):
    p = Path(path)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return "__CORRUPT__"


def cfg_read():
    """同 loader：ignored 配置文件进程内读取；不入 argv/产物。"""
    cfg = {}
    for envf in (REPO / "deploy/doris/.env.local", REPO / ".env"):
        if envf.exists():
            for line in envf.read_text(encoding="utf-8", errors="replace").splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.split("=", 1)
                    cfg.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    return cfg


# ---------------- 门禁验证（A：只认机器结果，绝不补 true / 只看 ready 字样） ----------------

_DORIS_EVIDENCE_KEYS = ("doris", "doris_rows", "doris_categories", "actual")
_ORACLE_EVIDENCE_KEYS = ("oracle", "oracle_rows", "oracle_categories", "oracle_map_value", "expected")


def _evidence(entry: dict, keys) -> list:
    out = []
    for k in keys:
        if k in entry and entry[k] is not None and str(entry[k]) != "None":
            out.append(entry[k])
    return out


def registry_metric_ids(repo: Path = REPO) -> tuple[list, list]:
    reg = json.loads((repo / "config/metrics/commerce_metrics_v1.json").read_text(encoding="utf-8"))
    om = json.loads((repo / "docs/implementation/runtime/D06_D04_oracle_map.json").read_text(encoding="utf-8"))
    reg_ids = [m["metric_id"] for m in reg.get("metrics", []) if m.get("metric_id")]
    om_ids = [m["metric_id"] for m in om.get("metrics", []) if m.get("metric_id")]
    return reg_ids, om_ids


def validate_metric_gates(results_doc: dict) -> tuple[list, list]:
    """9 metric 逐项：存在 + match is True + 两侧均有非 None 实测证据。返回 (problems, missing)。
    权威=reconciliation.metric_checks（transform schema 2 声明）；无 metric_checks 时兼容旧 flat
    reconciliation[mid]（测试 fixture/历史文档形态），判据一致、绝不补 true。"""
    reg_ids, om_ids = registry_metric_ids()
    problems: list[str] = []
    if len(reg_ids) != 9 or set(reg_ids) != set(om_ids):
        problems.append(f"registry(9 metric) 与 oracle_map metric 集不一致: reg={len(reg_ids)} om={len(om_ids)}")
        return problems, []
    recon = results_doc.get("reconciliation") or {}
    checks = recon.get("metric_checks") if isinstance(recon.get("metric_checks"), dict) else None
    missing = []
    for mid in sorted(set(reg_ids)):
        e = (checks or {}).get(mid) if checks is not None else recon.get(mid)
        if not isinstance(e, dict):
            missing.append(f"{mid}:reconciliation_absent")
            continue
        if e.get("match") is not True:
            missing.append(f"{mid}:match_is_{e.get('match')!r}")
            continue
        if not _evidence(e, _DORIS_EVIDENCE_KEYS):
            missing.append(f"{mid}:doris_evidence_null(拒绝None==None假通过)")
            continue
        if not _evidence(e, _ORACLE_EVIDENCE_KEYS):
            missing.append(f"{mid}:oracle_evidence_null")
    return problems, missing


def check_dq10_evidence(results_doc: dict, dq10_doc, dv: str, db: str) -> list[str]:
    """DQ10 门禁：独立实测文件优先；canonical results.dq10 仅在其本身 pass 且绑定一致时可用。"""
    problems = []
    standalone = None
    if isinstance(dq10_doc, dict):
        standalone = dq10_doc
        if dq10_doc.get("status") != "pass":
            problems.append(f"dq10_result.status={dq10_doc.get('status')!r} != pass")
        if str(dq10_doc.get("data_version")) != str(dv) or dq10_doc.get("db") != db:
            problems.append("dq10_result 与当前 manifest 绑定(db/data_version)不一致")
    canon = results_doc.get("dq10") or {}
    canon_status = canon.get("status")
    if standalone is None:
        if canon_status == "pass":
            if str(canon.get("data_version")) != str(dv) or canon.get("db") != db:
                problems.append("results.dq10 声称 pass 但绑定与当前 manifest 不一致——拒绝")
        else:
            problems.append(f"无 DQ10 pass 证据（results.dq10.status={canon_status!r}，独立实测文件缺）")
    else:
        if canon_status == "pass" and (str(canon.get("data_version")) != str(dv) or canon.get("db") != db):
            problems.append("results.dq10 与独立 dq10_result 冲突（绑定不一致）——拒绝")
    return problems


def validate_publish_gates(results_doc, dq10_doc, dv: str, db: str) -> dict:
    """A：全部门禁机器复核。缺项逐条列出；不满足一律 ok=False。"""
    problems: list[str] = []
    if results_doc is None or results_doc == "__CORRUPT__":
        return {"ok": False, "problems": ["results 文件缺失或损坏"], "missing_metrics": []}
    if results_doc.get("db") != db:
        problems.append(f"results.db={results_doc.get('db')!r} != 当前候选 {db}")
    if str(results_doc.get("data_version")) != str(dv):
        problems.append(f"results.data_version={results_doc.get('data_version')!r} != 当前 {dv}")
    dq = results_doc.get("dq") or {}
    for name in DQ_REQUIRED:
        e = dq.get(name)
        if not (isinstance(e, dict) and e.get("ok") is True):
            problems.append(
                f"DQ {name}: 缺失或 ok 非 true（现值={e.get('ok')!r}）" if isinstance(e, dict) else f"DQ {name}: 缺失"
            )
    p1, missing = validate_metric_gates(results_doc)
    problems += p1 + missing
    problems += check_dq10_evidence(results_doc, dq10_doc, dv, db)
    return {"ok": not problems, "problems": problems, "missing_metrics": missing}


# ---------------- manifest 绑定（A：候选 manifest 必须与当前 identity 全等） ----------------


def bind_manifest(manifest_path: str) -> tuple[str, str, dict]:
    """resolve_loaded_target + 加强：identity_inputs 必须存在且逐键全等；九源 sha 复核。"""
    db, dv, manifest = I.resolve_loaded_target(REPO, manifest_path)
    lm = manifest.get("identity_inputs") or {}
    cur_db, cur_dv, det = I.candidate_db(REPO)
    absent = [k for k, v in det["inputs"].items() if k not in lm]
    if absent:
        raise SystemExit(f"manifest identity_inputs 缺失键 {absent}——旧代次 manifest（冻结重载后方可发布）")
    tables = manifest.get("tables") or {}
    bad = []
    for t, entry in tables.items():
        src = REPO / entry.get("source_file", "")
        if not src.exists() or entry.get("source_file_sha256") != I._sha_file(src):
            bad.append(t)
    if bad:
        raise SystemExit(f"manifest 九源 sha 与当前文件不符: {bad}——拒绝")
    gen = manifest.get("physical_generation_id", "primary")
    allowed_db = I.derive_generation_db(dv, gen)  # 枚举派生（primary=base；rehearsal_b=base_r01）
    if db != allowed_db:
        raise SystemExit(f"manifest db={db} != generation({gen}) 派生目标 {allowed_db}——拒绝")
    return db, dv, manifest


# ---------------- 视图定义改写 / 依赖图（C：真实 Doris 三段名格式） ----------------


def rewrite_def_to_cand(def_text: str, cand_db: str) -> str:
    """把定义中指向 23 物理对象的库限定引用统一改写到候选库（internal 三段名）。
    同时覆盖：主库引用（首发）、旧候选代次引用（二代次发布）；兼容旧 mock 裸限定形式。
    非物理对象引用（如 ads_v_sales_overview → 主库视图 dws_sales_monthly）不改动。"""

    def _repl(m: re.Match) -> str:
        cat, db, obj = m.group(1), m.group(2), m.group(3)
        if cat == "internal" and obj in PHYSICAL_23 and db != cand_db:
            return f"`internal`.`{cand_db}`.`{obj}`"
        return m.group(0)

    new = QUAL_REF.sub(_repl, def_text)
    if new != def_text:
        return new
    # 无变化：若全部物理引用已指向本候选（同代次重发布 no-op），原样返回
    phys_refs = [
        (m.group(2), m.group(3))
        for m in QUAL_REF.finditer(def_text)
        if m.group(1) == "internal" and m.group(3) in PHYSICAL_23
    ]
    if phys_refs and all(db_ == cand_db for db_, _ in phys_refs):
        return def_text
    if "commerce_dw" in def_text:  # 旧 mock 裸限定形式
        new2 = re.sub(r"\bcommerce_dw\.", f"{cand_db}.", def_text)
        if new2 == def_text:
            raise ReleaseError("视图定义不含可改写的物理对象引用——未预期格式")
        return new2
    raise ReleaseError("视图定义不含可改写的物理对象引用——未预期格式")


def make_switch_ddl(def_text: str, view: str) -> str:
    """SHOW CREATE VIEW 文本（或此前执行过的 OR REPLACE DDL）→ 可执行
    CREATE OR REPLACE VIEW `commerce_dw`.`v` ... 语句。"""
    body = def_text.strip()
    if body.endswith(";"):
        body = body[:-1].rstrip()
    m = re.match(r"^CREATE (?:OR REPLACE )?VIEW (?:`[^`]+`\.)?`([^`]+)`", body)
    if not m or m.group(1) != view:
        raise ReleaseError(f"{view} 定义头不符 SHOW CREATE VIEW 预期格式")
    return "CREATE OR REPLACE VIEW `" + PROTECTED_MAIN + "`.`" + view + "`" + body[len(m.group(0)) :]


def plan_new_defs(old_defs: dict[str, str], cand_db: str) -> dict[str, dict]:
    """4 视图改写 + ads_v_sales_overview 保持原定义（传递依赖）；返回 {v: {definition, sha256, switch}}。"""
    out = {}
    for v in SWITCH_VIEWS:
        nd = rewrite_def_to_cand(old_defs[v], cand_db)
        ddl = make_switch_ddl(nd, v)  # 语法结构校验（真实可执行性待实库，文档标 pending）
        refs = parse_view_deps(nd)
        bad = [r for r in refs if not (r[0] == "internal" and r[1] == cand_db and r[2] in PHYSICAL_23)]
        if bad:
            raise ReleaseError(f"{v} 改写后引用越界: {bad}")
        out[v] = {"definition": nd, "ddl": ddl, "sha256": _h(nd), "switch": True}
    for v in FOLLOW_VIEWS:
        out[v] = {"definition": old_defs[v], "ddl": None, "sha256": _h(old_defs[v]), "switch": False}
    return out


def parse_view_deps(def_text: str) -> list[tuple[str, str, str]]:
    return [(m.group(1), m.group(2), m.group(3)) for m in QUAL_REF.finditer(def_text)]


def resolve_view_graph(defs: dict[str, str], cand_db: str) -> dict:
    """传递解析 5 视图依赖：终点必须全部为同一候选库的 23 物理对象之一。
    拒绝：残留主库物理表、其他库、探针、非 internal catalog、环。"""
    violations: list[str] = []
    resolved_bases: dict[str, set] = {}

    def resolve(name: str, stack: tuple) -> set:
        if name in resolved_bases:
            return resolved_bases[name]
        if name in stack:
            violations.append(f"cycle:{'->'.join(stack + (name,))}")
            return set()
        bases = set()
        for cat, db, obj in parse_view_deps(defs[name]):
            if cat != "internal":
                violations.append(f"{name}:catalog={cat}非internal")
            elif db == cand_db:
                if obj in PHYSICAL_23:
                    bases.add(obj)
                else:
                    violations.append(f"{name}:候选对象{obj}不在23白名单")
            elif db == PROTECTED_MAIN:
                if obj in defs:
                    bases |= resolve(obj, stack + (name,))
                else:
                    violations.append(
                        f"{name}:残留主库对象{obj}（{obj.startswith(PROBE_PREFIX) and '探针' or '物理表'}）"
                    )
            else:
                violations.append(f"{name}:未批准库{db}.{obj}")
        resolved_bases[name] = bases
        return bases

    for v in defs:
        resolve(v, ())
    for v, b in resolved_bases.items():
        if not b:
            violations.append(f"{v}:无候选终点")
    return {
        "consistent": not violations,
        "violations": violations,
        "resolved_bases": {k: sorted(v) for k, v in resolved_bases.items()},
    }


def check_dependency_graph_consistency(conn_cur, cand_db: str) -> dict:
    """实库校验：5 视图 SHOW CREATE → 传递解析全指同一候选。（修复旧实现未定义 cur 的 NameError）"""
    defs = {}
    for v in STABLE_VIEWS:
        conn_cur.execute(f"SHOW CREATE VIEW `{PROTECTED_MAIN}`.`{v}`")
        row = conn_cur.fetchone()
        text = row[1] if row and len(row) > 1 and row[1] is not None else (str(row[0]) if row else None)
        if not text:
            return {
                "consistent": False,
                "violations": [f"{v}:SHOW_CREATE_EMPTY"],
                "definitions_sha": {},
                "resolved_bases": {},
            }
        defs[v] = text
    g = resolve_view_graph(defs, cand_db)
    g["definitions_sha"] = {k: _h(v)[:16] for k, v in defs.items()}
    return g


def verify_candidate_objects(conn_cur, cand_db: str) -> dict:
    conn_cur.execute(f"SHOW FULL TABLES FROM `{cand_db}`")
    rows = conn_cur.fetchall()
    bases = {r[0] for r in rows if str(r[1]).upper() == "BASE TABLE"}
    views = {r[0] for r in rows} - bases
    missing = sorted(set(PHYSICAL_23) - bases)
    extra = sorted(bases - set(PHYSICAL_23))
    probes = [e for e in extra if e.startswith(PROBE_PREFIX)]
    non_probe_extra = [e for e in extra if not e.startswith(PROBE_PREFIX)]
    ok = not missing and not extra and not views
    return {
        "ok": ok,
        "missing": missing,
        "extra": non_probe_extra,
        "probes_in_cand": probes,
        "views_in_cand": sorted(views),
        "base_count": len(bases),
    }


# ---------------- journal / gate / pointer（B：持久+原子） ----------------


def build_journal(old_defs: dict[str, str], old_pointer: dict | None) -> dict:
    """legacy 签名保留。返回 switching 初始 journal（旧定义含 sha；steps_done 空表）。"""
    return {
        "state": "switching",
        "started_at": now_iso(),
        "updated_at": now_iso(),
        "old_view_defs": {k: {"definition": v, "sha256": _h(v)} for k, v in old_defs.items()},
        "old_pointer": old_pointer,
        "steps_done": [],
    }


def gate_state(conn_cur) -> dict:
    """legacy：读主库 gate 表（可选镜像；默认发布流程不建表——防 D05 对象指纹漂移）。"""
    try:
        conn_cur.execute("SELECT gate_state, active_data_version, physical_db FROM d06_release_gate")
        r = conn_cur.fetchone()
        return (
            {"gate_state": r[0], "active_data_version": r[1], "physical_db": r[2]}
            if r
            else {"gate_state": "never_released", "active_data_version": None, "physical_db": None}
        )
    except Exception:
        return {"gate_state": "no_gate_table", "active_data_version": None, "physical_db": None}


def plan_release(journal: dict, dv: str, cand_db: str) -> dict:
    """legacy 签名。半切换/未收敛 → fail-closed 需 recover。"""
    if isinstance(journal, dict) and journal.get("state") == "switching":
        return {"ok": False, "reason": "fail-closed：存在未收敛切换 journal——先 --recover"}
    return {"ok": True}


def restore_from_journal(journal: dict, exec_ddl) -> dict:
    """legacy 签名：按 journal 旧定义尽力恢复全部 5 视图（不宣称原子；逐对象+报告）。"""
    done = []
    for name in STABLE_VIEWS:
        meta = journal.get("old_view_defs", {}).get(name)
        if not meta:
            continue
        try:
            exec_ddl(
                make_switch_ddl(meta["definition"], name)
                if not meta["definition"].startswith("CREATE OR REPLACE")
                else meta["definition"]
            )
            done.append(name)
        except Exception:
            done.append(f"{name}:RESTORE_FAIL")
    journal["state"] = "rolled_back" if all(not d.endswith("RESTORE_FAIL") for d in done) else "rollback_failed"
    journal["rolled_back_views"] = done
    return {"views_restored": done, "pointer_restored": journal.get("old_pointer")}


def apply_switch(journal: dict, cand_db: str, dv: str, exec_ddl) -> dict:
    """legacy 签名：逐切换视图执行（4 个直接引用视图；ads_v_sales_overview 传递跟随）。
    全成功 → state=released；失败 → restore_from_journal。"""
    if "new_view_defs" not in journal:
        journal["new_view_defs"] = {
            v: {
                "definition": rewrite_def_to_cand(journal["old_view_defs"][v]["definition"], cand_db),
                "sha256": None,
                "switch": True,
            }
            for v in SWITCH_VIEWS
        }
    try:
        for v in SWITCH_VIEWS:
            exec_ddl(make_switch_ddl(journal["new_view_defs"][v]["definition"], v))
            journal["steps_done"].append({"step": f"view:{v}", "at": now_iso()})
        journal["state"] = "released"
        journal["active_data_version"] = dv
        journal["physical_db"] = cand_db
        return {"ok": True, "journal": journal}
    except Exception as e:
        restored = restore_from_journal(journal, exec_ddl)
        return {"ok": False, "error_type": type(e).__name__, "restored": restored, "journal": journal}


# ---------------- DB 适配（真实实现；测试注入 fake） ----------------


class RealAdapter:
    """进程内凭据连接；错误只暴露类型，不打印 raw/异常文本/环境。"""

    def __init__(self, repo: Path = REPO):
        self._repo = repo
        self._conn = None

    def connect(self):
        import mysql.connector

        cfg = cfg_read()
        for k in ("DORIS_HOST", "DORIS_QUERY_PORT"):
            if not cfg.get(k):
                raise ReleaseError(f"配置缺少 {k}（ignored env 文件）——拒绝连接")
        try:
            self._conn = mysql.connector.connect(
                host=cfg["DORIS_HOST"],
                port=int(cfg["DORIS_QUERY_PORT"]),
                user="root",
                password=cfg.get("DORIS_ROOT_PASSWORD", ""),
                connection_timeout=20,
            )
        except Exception as e:
            raise ReleaseError(f"DB_CONNECT_FAILED(type={type(e).__name__};raw已抑制)") from None
        return self._conn.cursor()

    def close(self):
        try:
            if self._conn is not None:
                self._conn.close()
        except Exception:
            pass

    @staticmethod
    def _wrap(step: str, fn):
        try:
            return fn()
        except ReleaseError:
            raise
        except Exception as e:
            raise ReleaseError(f"{step}_FAILED(type={type(e).__name__};raw已抑制)") from None

    def fetch_view_defs(self, cur, views=STABLE_VIEWS, db=PROTECTED_MAIN) -> dict:
        out = {}
        for v in views:

            def q(v=v):
                cur.execute(f"SHOW CREATE VIEW `{db}`.`{v}`")
                return cur.fetchone()

            row = self._wrap(f"SHOW_CREATE_VIEW_{v}", q)
            text = row[1] if row and len(row) > 1 and row[1] is not None else (str(row[0]) if row else None)
            if not text:
                raise ReleaseError(f"{v}: SHOW CREATE VIEW 空/缺视图")
            out[v] = text
        return out

    def verify_candidate_objects(self, cur, cand_db):
        return self._wrap("SHOW_FULL_TABLES", lambda: verify_candidate_objects(cur, cand_db))

    def execute_ddl(self, cur, sql, step="ddl"):
        self._wrap(step, lambda: cur.execute(sql))

    def graph_check(self, cur, cand_db):
        return self._wrap("GRAPH_CHECK", lambda: check_dependency_graph_consistency(cur, cand_db))


class FakeAdapter:
    """测试/演练注入：全内存，零 DB I/O。"""

    def __init__(
        self,
        view_defs: dict[str, str],
        cand_tables: set[str] | None = None,
        fail_on: set[str] | None = None,
        cand_views: set[str] | None = None,
    ):
        self.view_defs = dict(view_defs)
        self.cand_tables = set(cand_tables if cand_tables is not None else PHYSICAL_23)
        self.cand_views = set(cand_views or ())
        self.fail_on = set(fail_on or ())
        self.ddl_log: list[str] = []
        self.closed = False

    def connect(self):
        cur = self
        return cur

    def close(self):
        self.closed = True

    def _maybe_fail(self, step):
        if step in self.fail_on:
            raise ReleaseError(f"{step}_INJECTED(type=InjectedFailure)")

    def execute(self, sql):
        m = re.match(r"^SHOW CREATE VIEW `([A-Za-z0-9_]+)`\.`([A-Za-z0-9_]+)`$", sql)
        if m:
            self._maybe_fail(f"show:{m.group(2)}")
            v = self.view_defs.get(m.group(2))
            if v is None:
                raise ReleaseError(f"{m.group(2)}: SHOW CREATE VIEW 空/缺视图")
            self._last = (m.group(2), v)
            return
        if sql.startswith("SHOW FULL TABLES"):
            self._last = [
                (t, "BASE TABLE" if t in self.cand_tables else "VIEW")
                for t in sorted(self.cand_tables | self.cand_views)
            ]
            return
        self._maybe_fail(f"ddl:{sql[:60]}")
        m2 = re.match(r"^CREATE OR REPLACE VIEW `([A-Za-z0-9_]+)`\.`([A-Za-z0-9_]+)`", sql)
        if not m2:
            raise ReleaseError("UNRECOGNIZED_DDL(type=FakeAdapter)")
        self.view_defs[m2.group(2)] = sql
        self.ddl_log.append(sql)

    def _fake_views(self):
        return self.cand_views

    def fetchone(self):
        return getattr(self, "_last", None)

    def fetchall(self):
        return getattr(self, "_last", [])

    # adapter API
    def fetch_view_defs(self, cur, views=STABLE_VIEWS, db=PROTECTED_MAIN):
        out = {}
        for v in views:
            if v not in self.view_defs:
                raise ReleaseError(f"{v}: SHOW CREATE VIEW 空/缺视图")
            out[v] = self.view_defs[v]
        return out

    def verify_candidate_objects(self, cur, cand_db):
        bases = {t for t in self.cand_tables}
        views = self.cand_views
        missing = sorted(set(PHYSICAL_23) - bases)
        extra = sorted(bases - set(PHYSICAL_23))
        probes = [e for e in extra if e.startswith(PROBE_PREFIX)]
        return {
            "ok": not missing and not extra and not views,
            "missing": missing,
            "extra": [e for e in extra if not e.startswith(PROBE_PREFIX)],
            "probes_in_cand": probes,
            "views_in_cand": sorted(views),
            "base_count": len(bases),
        }

    def execute_ddl(self, cur, sql, step="ddl"):
        self.execute(sql)

    def graph_check(self, cur, cand_db):
        return check_dependency_graph_consistency(cur, cand_db)


# ---------------- 状态文件 helpers ----------------


def state_paths(state_dir: Path) -> dict:
    d = Path(state_dir)
    return {
        "gate": d / "release_gate.json",
        "journal": d / "release_journal.json",
        "pointer": d / "active_data_version.json",
    }


def read_state(state_dir: Path) -> dict:
    p = state_paths(Path(state_dir))
    return {k: read_json_opt(v) for k, v in p.items()}


def gate_write(state_dir: Path, gate_state: str, reason: str, extra: dict | None = None) -> None:
    p = state_paths(Path(state_dir))
    atomic_write_json(p["gate"], {"gate_state": gate_state, "reason": reason, "updated_at": now_iso(), **(extra or {})})


def pointer_restore(state_dir: Path, old_pointer) -> str:
    """恢复旧 pointer；old_pointer=None（首发无旧 active）→ 删除文件，不冒充 old active。"""
    p = state_paths(Path(state_dir))
    if old_pointer is None:
        if p["pointer"].exists():
            p["pointer"].unlink()
        return "pointer_removed(no_old_active)"
    atomic_write_json(p["pointer"], old_pointer)
    return "pointer_restored"


# ---------------- 发布 / 恢复 / 回退 / 状态 ----------------


def _def_body(text: str) -> str:
    """定义规范化体（仅判等用，不改写任何持久 DDL）：剥头（CREATE [OR REPLACE] VIEW
    [db.]`v`）+剥尾分号+压空白+剥冗余自别名（`c` AS `c` → `c`）。
    why：真实 Doris SHOW CREATE VIEW 回显为每个输出列补显式 `AS `列名``（执行 DDL 文本无），
    若不归一，真实库上 live==new/old 判等恒 unknown（2026-12-04 实库实证：
    A journal new_view_defs vs live 4/4 unknown），恢复/回退将拒绝恢复；
    归一后判等正确且语义差异（目标库/表达式）仍必现。"""
    t = str(text).strip()
    if t.endswith(";"):
        t = t[:-1].rstrip()
    m = re.match(r"^CREATE (?:OR REPLACE )?VIEW (?:`[^`]+`\.)?`[^`]+`", t)
    if m:
        t = t[m.end() :]
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"`([A-Za-z0-9_]+)` AS `\1`", r"`\1`", t)
    return t


def _classify(journal: dict, live_defs: dict[str, str]) -> dict:
    cls = {}
    for v in SWITCH_VIEWS:
        old = journal["old_view_defs"][v]["definition"]
        new = (journal.get("new_view_defs") or {}).get(v, {}).get("definition")
        d = live_defs.get(v)
        if new is not None and _def_body(d) == _def_body(new):
            cls[v] = "new"
        elif d is not None and _def_body(d) == _def_body(old):
            cls[v] = "old"
        else:
            cls[v] = "unknown"
    return cls


def sync_gate_table(cur, gate_state: str, dv: str, db: str) -> None:
    """可选镜像（--gate-table 才启用；会在主库新增对象，须登记指纹——默认不建）。"""
    cur.execute(
        "CREATE TABLE IF NOT EXISTS `commerce_dw`.`d06_release_gate` ("
        "gate_state varchar(16) NOT NULL, active_data_version varchar(64) NULL, "
        "physical_db varchar(128) NULL, updated_at datetime NULL) "
        "DISTRIBUTED BY HASH(`gate_state`) BUCKETS 1 "
        'PROPERTIES ("replication_allocation" = "tag.location.default: 1")'
    )
    cur.execute("TRUNCATE TABLE `commerce_dw`.`d06_release_gate`")
    cur.execute(
        "INSERT INTO `commerce_dw`.`d06_release_gate` "
        "(gate_state, active_data_version, physical_db, updated_at) VALUES (%s, %s, %s, NOW())",
        (gate_state, dv, db),
    )


def converge_closed(state_dir: Path, journal: dict, adapter, cur) -> dict:
    """失败路径收敛：恢复旧定义（仅 live==new 的视图；unknown 拒绝覆盖）→ 恢复 pointer → gate closed。"""
    cls = {}
    try:
        live = adapter.fetch_view_defs(cur)
        cls = _classify(journal, live)
    except ReleaseError as e:
        journal["state"] = "rollback_failed"
        journal["updated_at"] = now_iso()
        journal["converge_error"] = str(e)
        atomic_write_json(state_paths(Path(state_dir))["journal"], journal)
        gate_write(state_dir, "closed", f"converge_fetch_failed:{e}")
        return {"converged": False, "exit_code": EX_FAILED, "class": cls}
    unknown = sorted(v for v, c in cls.items() if c == "unknown")
    if unknown:
        journal["state"] = "rollback_failed"
        journal["unknown_views"] = unknown
        journal["updated_at"] = now_iso()
        atomic_write_json(state_paths(Path(state_dir))["journal"], journal)
        gate_write(state_dir, "closed", f"unknown_defs_refuse_overwrite:{','.join(unknown)}")
        return {"converged": False, "exit_code": EX_UNKNOWN_STATE, "class": cls, "unknown": unknown}
    restore_errors = []
    restored = []
    for v in reversed([v for v in SWITCH_VIEWS if cls.get(v) == "new"]):
        try:
            adapter.execute_ddl(cur, make_switch_ddl(journal["old_view_defs"][v]["definition"], v), step=f"restore:{v}")
            journal["steps_done"].append({"step": f"restore:{v}", "at": now_iso()})
            restored.append(v)
        except ReleaseError as e:
            restore_errors.append(f"{v}:{e}")
            break
    pointer_action = None
    if not restore_errors:
        pointer_action = pointer_restore(state_dir, journal.get("old_pointer"))
        journal["steps_done"].append({"step": pointer_action, "at": now_iso()})
    journal["state"] = "rolled_back" if not restore_errors else "rollback_failed"
    journal["restore_errors"] = restore_errors
    journal["updated_at"] = now_iso()
    atomic_write_json(state_paths(Path(state_dir))["journal"], journal)
    gate_write(state_dir, "closed", "converged_closed" if not restore_errors else "restore_failed")
    return {
        "converged": not restore_errors,
        "exit_code": EX_FAILED if restore_errors else EX_FAILED,
        "class": cls,
        "restored": restored,
        "pointer": pointer_action,
    }


def run_publish(args) -> int:
    state_dir = Path(args.state_dir)
    sp = state_paths(state_dir)
    state_dir.mkdir(parents=True, exist_ok=True)
    journal = None
    cur = None
    adapter = None
    try:
        if args.fail_after and not args.rehearsal:
            print(
                json.dumps(
                    {"status": "refused", "problems": ["--fail-after 必须与 --rehearsal 成对（受控演练）"]},
                    ensure_ascii=False,
                )
            )
            return EX_REFUSED
        # 1) manifest 绑定（identity 全等；旧代次/漂移/主库一律拒绝）
        db, dv, manifest = bind_manifest(args.manifest)  # SystemExit → 2
        # 2) 门禁：DQ01-07 + 9 metric + DQ10
        results_doc = read_json_opt(Path(args.results))
        if results_doc is None or results_doc == "__CORRUPT__":
            print(
                json.dumps(
                    {"status": "refused", "problems": [f"results 缺失或损坏: {args.results}"]}, ensure_ascii=False
                )
            )
            return EX_REFUSED
        dq10_path = args.dq10_result or (state_dir / "dq10_result.json")
        dq10_doc = read_json_opt(Path(dq10_path)) if Path(dq10_path).exists() else None
        gates = validate_publish_gates(results_doc, dq10_doc, dv, db)
        if not gates["ok"]:
            print(
                json.dumps(
                    {
                        "status": "refused",
                        "gate_problems": gates["problems"],
                        "missing_metrics": gates["missing_metrics"],
                    },
                    ensure_ascii=False,
                )
            )
            return EX_REFUSED
        # 3) 连接 + 候选对象集恰为 23
        adapter = RealAdapter() if args.adapter is None else args.adapter
        cur = adapter.connect()
        cand = adapter.verify_candidate_objects(cur, db)
        if not cand["ok"]:
            print(json.dumps({"status": "refused", "candidate_check": cand}, ensure_ascii=False))
            return EX_REFUSED
        # 4) 旧 5 视图定义 + 旧 pointer
        old_defs = adapter.fetch_view_defs(cur)
        old_pointer = read_json_opt(sp["pointer"])
        if old_pointer == "__CORRUPT__":
            print(json.dumps({"status": "refused", "problems": ["pointer 文件损坏——先人工核查"]}, ensure_ascii=False))
            return EX_REFUSED
        # 5) 计划新定义（4 改写 + 1 传递跟随；越界引用拒绝）
        new_defs = plan_new_defs(old_defs, db)
        # 6) 半切换 fail-closed
        prev_journal = read_json_opt(sp["journal"])
        if prev_journal == "__CORRUPT__":
            print(json.dumps({"status": "refused", "problems": ["journal 文件损坏——先人工核查"]}, ensure_ascii=False))
            return EX_REFUSED
        plan = plan_release(prev_journal or {"state": "idle"}, dv, db)
        if not plan["ok"]:
            print(json.dumps({"status": "fail_closed", "reason": plan["reason"]}, ensure_ascii=False))
            return EX_HALF_SWITCH
        # 7) gate closed
        gate_write(
            state_dir,
            "closed",
            "publish_start",
            {"journal_ref": sp["journal"].name, "physical_db": db, "data_version": dv},
        )
        if args.gate_table:
            sync_gate_table(cur, "closed", dv, db)
        if args.fail_after == "gate_close":
            raise ReleaseError("INJECTED fail-after gate_close (rehearsal)")
        # 8) journal 持久（旧定义/旧 pointer/计划新定义）
        journal = build_journal(old_defs, old_pointer)
        journal.update(
            {
                "new_view_defs": {
                    v: {"definition": d["definition"], "sha256": d["sha256"], "switch": d["switch"]}
                    for v, d in new_defs.items()
                },
                "db": db,
                "data_version": dv,
                "batch_id": manifest.get("batch_id"),
                "manifest_path": str(args.manifest),
                "results_path": str(args.results),
                "rehearsal": bool(args.rehearsal),
                "fail_after": args.fail_after or None,
            }
        )
        atomic_write_json(sp["journal"], journal)
        if args.fail_after == "journal_write":
            raise ReleaseError("INJECTED fail-after journal_write (rehearsal)")
        # 9) 逐视图切换（每步 DDL 成功后立即持久）
        for v in SWITCH_VIEWS:
            adapter.execute_ddl(cur, new_defs[v]["ddl"], step=f"switch:{v}")
            journal["steps_done"].append({"step": f"view:{v}", "at": now_iso(), "sha256": new_defs[v]["sha256"]})
            atomic_write_json(sp["journal"], journal)
            if args.fail_after == f"view:{v}":
                raise ReleaseError(f"INJECTED fail-after view:{v} (rehearsal)")
        # 10) 依赖图实查（传递解析全指候选）
        g = adapter.graph_check(cur, db)
        if not g["consistent"]:
            raise ReleaseError(f"graph_inconsistent: {g['violations']}")
        journal["steps_done"].append({"step": "graph_verify", "at": now_iso()})
        atomic_write_json(sp["journal"], journal)
        if args.fail_after == "graph_verify":
            raise ReleaseError("INJECTED fail-after graph_verify (rehearsal)")
        # 11) pointer 最后写
        atomic_write_json(
            sp["pointer"],
            {
                "active_data_version": dv,
                "physical_db": db,
                "batch_id": manifest.get("batch_id"),
                "released_at": now_iso(),
                "journal": sp["journal"].name,
            },
        )
        journal["steps_done"].append({"step": "pointer_write", "at": now_iso()})
        atomic_write_json(sp["journal"], journal)
        if args.fail_after == "pointer_write":
            raise ReleaseError("INJECTED fail-after pointer_write (rehearsal)")
        # 12) journal released → gate open
        journal["state"] = "released"
        journal["updated_at"] = now_iso()
        atomic_write_json(sp["journal"], journal)
        gate_write(state_dir, "open", "released", {"physical_db": db, "data_version": dv})
        if args.gate_table:
            sync_gate_table(cur, "open", dv, db)
        if args.fail_after == "gate_open":
            raise ReleaseError("INJECTED fail-after gate_open (rehearsal)")
        print(
            json.dumps(
                {"status": "released", "db": db, "data_version": dv, "switched": SWITCH_VIEWS, "follow": FOLLOW_VIEWS},
                ensure_ascii=False,
            )
        )
        return EX_OK
    except SystemExit as e:
        print(str(e), file=sys.stderr)
        return EX_REFUSED
    except ReleaseError as e:
        if journal is not None:
            conv = converge_closed(state_dir, journal, adapter, cur)
            print(json.dumps({"status": "fail_closed", "error": str(e), "converge": conv}, ensure_ascii=False))
            return conv["exit_code"]
        gate_write(state_dir, "closed", f"pre_journal_failure:{e}")
        print(json.dumps({"status": "fail_closed", "error": str(e), "converge": "pre_journal"}, ensure_ascii=False))
        return EX_FAILED
    finally:
        if adapter is not None:
            adapter.close()


def run_recover(args) -> int:
    state_dir = Path(args.state_dir)
    sp = state_paths(state_dir)
    is_explicit_rollback = getattr(args, "cmd", "recover") == "rollback"
    journal = read_json_opt(sp["journal"])
    if journal is None or journal == "__CORRUPT__":
        print(json.dumps({"status": "refused", "problems": ["journal 缺失或损坏——无可恢复状态"]}, ensure_ascii=False))
        return EX_REFUSED
    if journal.get("state") == "released" and not is_explicit_rollback:
        print(
            json.dumps(
                {"status": "refused", "problems": ["journal=released 已收敛；如需回退用 rollback"]}, ensure_ascii=False
            )
        )
        return EX_REFUSED
    gate = read_json_opt(sp["gate"])
    if journal.get("state") == "released" and is_explicit_rollback:
        gate_write(state_dir, "closed", "rollback_start")  # 回退起点：先关入口
    elif isinstance(gate, dict) and gate.get("gate_state") == "open":
        print(
            json.dumps(
                {"status": "refused", "problems": ["gate=open 但 journal 未收敛——状态矛盾，人工核查"]},
                ensure_ascii=False,
            )
        )
        return EX_REFUSED
    direction = args.direction
    adapter = RealAdapter() if getattr(args, "adapter", None) is None else args.adapter
    cur = None
    try:
        cur = adapter.connect()
        if direction == "forward":
            # forward 必须重新过门禁（缺 --manifest/--results 拒绝）
            if not (args.manifest and args.results):
                print(
                    json.dumps(
                        {
                            "status": "refused",
                            "problems": ["recover forward 必须带 --manifest 与 --results（重新过门禁）"],
                        },
                        ensure_ascii=False,
                    )
                )
                return EX_REFUSED
            try:
                db, dv, manifest = bind_manifest(args.manifest)
            except SystemExit as e:
                print(str(e), file=sys.stderr)
                return EX_REFUSED
            results_doc = read_json_opt(Path(args.results))
            dq10_path = args.dq10_result or (state_dir / "dq10_result.json")
            dq10_doc = read_json_opt(Path(dq10_path)) if Path(dq10_path).exists() else None
            gates = validate_publish_gates(results_doc, dq10_doc, dv, db)
            if not gates["ok"]:
                print(json.dumps({"status": "refused", "gate_problems": gates["problems"]}, ensure_ascii=False))
                return EX_REFUSED
        else:
            db = journal.get("db")
            dv = journal.get("data_version")
            if not db:
                print(json.dumps({"status": "refused", "problems": ["journal 缺 db——无法收敛"]}, ensure_ascii=False))
                return EX_REFUSED
        live = adapter.fetch_view_defs(cur)
        cls = _classify(journal, live)
        unknown = sorted(v for v, c in cls.items() if c == "unknown")
        if unknown:
            journal["state"] = "rollback_failed"
            journal["unknown_views"] = unknown
            journal["updated_at"] = now_iso()
            atomic_write_json(sp["journal"], journal)
            gate_write(state_dir, "closed", f"recover_unknown_defs:{','.join(unknown)}")
            print(
                json.dumps(
                    {
                        "status": "refused_converge",
                        "unknown_views": unknown,
                        "note": "未知定义拒绝覆盖——保持 closed，人工核查后重试",
                    },
                    ensure_ascii=False,
                )
            )
            return EX_UNKNOWN_STATE
        if direction == "rollback":
            restore_errors = []
            for v in reversed([v for v in SWITCH_VIEWS if cls[v] == "new"]):
                try:
                    adapter.execute_ddl(
                        cur, make_switch_ddl(journal["old_view_defs"][v]["definition"], v), step=f"recover_restore:{v}"
                    )
                    journal["steps_done"].append({"step": f"recover_restore:{v}", "at": now_iso()})
                    atomic_write_json(sp["journal"], journal)
                except ReleaseError as e:
                    restore_errors.append(f"{v}:{e}")
                    break
            if restore_errors:
                journal["state"] = "rollback_failed"
                journal["restore_errors"] = restore_errors
                journal["updated_at"] = now_iso()
                atomic_write_json(sp["journal"], journal)
                gate_write(state_dir, "closed", "recover_restore_failed")
                print(json.dumps({"status": "fail_closed", "restore_errors": restore_errors}, ensure_ascii=False))
                return EX_FAILED
            action = pointer_restore(state_dir, journal.get("old_pointer"))
            journal["steps_done"].append({"step": action, "at": now_iso()})
            journal["state"] = "rolled_back"
            journal["updated_at"] = now_iso()
            atomic_write_json(sp["journal"], journal)
            gate_write(state_dir, "closed", "recover_rolled_back")
            print(
                json.dumps(
                    {
                        "status": "rolled_back",
                        "restored": [v for v in SWITCH_VIEWS if cls[v] == "new"],
                        "pointer": action,
                    },
                    ensure_ascii=False,
                )
            )
            return EX_OK
        # forward：补完切换
        switch_errors = []
        for v in [v for v in SWITCH_VIEWS if cls[v] == "old"]:
            try:
                adapter.execute_ddl(
                    cur, make_switch_ddl(journal["new_view_defs"][v]["definition"], v), step=f"recover_switch:{v}"
                )
                journal["steps_done"].append({"step": f"recover_switch:{v}", "at": now_iso()})
                atomic_write_json(sp["journal"], journal)
            except ReleaseError as e:
                switch_errors.append(f"{v}:{e}")
                break
        if switch_errors:
            journal["state"] = "rollback_failed"
            journal["restore_errors"] = switch_errors
            journal["updated_at"] = now_iso()
            atomic_write_json(sp["journal"], journal)
            gate_write(state_dir, "closed", "recover_forward_failed")
            print(json.dumps({"status": "fail_closed", "restore_errors": switch_errors}, ensure_ascii=False))
            return EX_FAILED
        g = adapter.graph_check(cur, db)
        if not g["consistent"]:
            print(json.dumps({"status": "refused_converge", "violations": g["violations"]}, ensure_ascii=False))
            gate_write(state_dir, "closed", "recover_forward_graph_inconsistent")
            return EX_FAILED
        atomic_write_json(
            sp["pointer"],
            {
                "active_data_version": dv,
                "physical_db": db,
                "batch_id": journal.get("batch_id"),
                "released_at": now_iso(),
                "journal": sp["journal"].name,
                "recovered_forward": True,
            },
        )
        journal["steps_done"].append({"step": "pointer_write", "at": now_iso()})
        journal["state"] = "released"
        journal["updated_at"] = now_iso()
        atomic_write_json(sp["journal"], journal)
        gate_write(state_dir, "open", "recover_forward_released", {"physical_db": db, "data_version": dv})
        print(
            json.dumps(
                {"status": "released", "via": "recover_forward", "db": db, "data_version": dv}, ensure_ascii=False
            )
        )
        return EX_OK
    except ReleaseError as e:
        gate_write(state_dir, "closed", f"recover_error:{e}")
        print(json.dumps({"status": "fail_closed", "error": str(e)}, ensure_ascii=False))
        return EX_FAILED
    finally:
        adapter.close()


def run_rollback(args) -> int:
    """发布完成后显式回退：允许 journal=released/switching/rollback_failed/rolled_back。"""
    args.cmd = "rollback"
    args.direction = "rollback"
    args.manifest = None
    args.results = None
    args.dq10_result = None
    return run_recover(args)


def run_status(args) -> int:
    state_dir = Path(args.state_dir)
    st = read_state(state_dir)
    problems = []
    journal = st["journal"]
    gate = st["gate"]
    if journal == "__CORRUPT__" or gate == "__CORRUPT__":
        problems.append("状态文件损坏")
    jstate = journal.get("state") if isinstance(journal, dict) else None
    gstate = gate.get("gate_state") if isinstance(gate, dict) else None
    if jstate in ("switching", "rollback_failed") and gstate == "open":
        problems.append("矛盾：journal 未收敛但 gate=open")
    live = None
    if args.live and isinstance(journal, dict) and journal.get("db"):
        adapter = getattr(args, "adapter", None) or RealAdapter()
        try:
            cur = adapter.connect()
            live = adapter.graph_check(cur, journal["db"])
        except ReleaseError as e:
            live = {"error": str(e)}
        finally:
            adapter.close()
    out = {
        "gate": gstate,
        "journal_state": jstate,
        "pointer": st["pointer"],
        "journal_updated_at": journal.get("updated_at") if isinstance(journal, dict) else None,
        "problems": problems,
        "live_graph": live,
    }
    print(json.dumps(out, ensure_ascii=False))
    if problems:
        return EX_REFUSED
    if jstate in ("switching", "rollback_failed"):
        return EX_HALF_SWITCH
    return EX_OK


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="d06_release", description="D06 发布/回退状态机 CLI（fail-closed）")
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="{publish,recover,rollback,status}")

    p_pub = sub.add_parser("publish", help="门禁全过后执行 5 视图切换+pointer+open")
    p_pub.add_argument("--manifest", required=True, help="loader manifest.json（当前代次）")
    p_pub.add_argument("--results", required=True, help="canonical d06_results.json")
    p_pub.add_argument("--dq10-result", default=None, help="独立 DQ10 实测结果（默认 state-dir 下）")
    p_pub.add_argument("--state-dir", default=str(DEFAULT_STATE_DIR))
    p_pub.add_argument(
        "--fail-after",
        default=None,
        choices=sorted(FAIL_AFTER_STEPS),
        help="受控演练：在该步完成后注入失败（必须配 --rehearsal）",
    )
    p_pub.add_argument("--rehearsal", action="store_true", help="标记演练（fail-after 必需成对）")
    p_pub.add_argument(
        "--gate-table",
        action="store_true",
        help="额外同步主库 d06_release_gate 表（会新增主库对象，需登记指纹；默认不建）",
    )

    p_rec = sub.add_parser("recover", help="半切换收敛（默认 rollback；forward 需 --manifest/--results 重过门禁）")
    p_rec.add_argument("--direction", default="rollback", choices=["rollback", "forward"])
    p_rec.add_argument("--manifest", default=None)
    p_rec.add_argument("--results", default=None)
    p_rec.add_argument("--dq10-result", default=None)
    p_rec.add_argument("--state-dir", default=str(DEFAULT_STATE_DIR))

    p_rb = sub.add_parser("rollback", help="发布后/半切换显式回退到 journal 旧定义+旧 pointer")
    p_rb.add_argument("--state-dir", default=str(DEFAULT_STATE_DIR))

    p_st = sub.add_parser("status", help="读取 gate/journal/pointer 状态（只读）")
    p_st.add_argument("--state-dir", default=str(DEFAULT_STATE_DIR))
    p_st.add_argument("--live", action="store_true", help="附加实库依赖图检查（只读）")

    args = None
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return int(e.code or EX_REFUSED)
    args.adapter = None  # 注入点（测试用；真实运行恒 RealAdapter）
    if args.cmd == "publish":
        return run_publish(args)
    if args.cmd == "recover":
        return run_recover(args)
    if args.cmd == "rollback":
        return run_rollback(args)
    return run_status(args)


if __name__ == "__main__":
    sys.exit(main())


def read_release_state(outd: Path | None = None) -> dict:
    """读发布器实际状态（release_gate.json+active_data_version.json+journal）。
    损坏/矛盾/半切换→{"blocked": True, "reason": ...}（fail-closed）；缺失=未发布→bootstrap 拒绝由调用方定。"""
    outd = outd or OUTD
    gate_p = outd / "release_gate.json"
    act_p = outd / "active_data_version.json"
    j_p = outd / "release_journal.json"
    st = {"gate_exists": gate_p.exists(), "active_exists": act_p.exists(), "journal_exists": j_p.exists()}
    try:
        if gate_p.exists():
            st["gate"] = json.loads(gate_p.read_text(encoding="utf-8"))
        if act_p.exists():
            st["active"] = json.loads(act_p.read_text(encoding="utf-8"))
        if j_p.exists():
            st["journal"] = json.loads(j_p.read_text(encoding="utf-8"))
    except Exception as e:
        st["blocked"] = True
        st["reason"] = f"state files corrupt: {type(e).__name__}"
        return st
    jstate = (st.get("journal") or {}).get("state")
    if jstate in ("switching", "rollback_failed"):
        st["blocked"] = True
        st["reason"] = f"journal unstable state={jstate}"
        return st
    g = st.get("gate") or {}
    a = st.get("active") or {}
    gs = g.get("gate_state") or (st["journal"] or {}).get("gate_state")
    if st["active_exists"] and not st["gate_exists"]:
        st["blocked"] = True
        st["reason"] = "active pointer without gate file（矛盾）"
        return st
    if st["gate_exists"] and st["active_exists"] and gs != "open" and a:
        st["blocked"] = True
        st["reason"] = f"gate_state={gs} with active pointer（矛盾）"
        return st
    st["active_physical_db"] = a.get("physical_db")
    st["gate_state"] = gs
    st["blocked"] = False
    return st


def assert_target_writable(repo: Path, target_db: str, outd: Path | None = None) -> None:
    """loader/transform 在任何连接/GRANT/DDL/写入前调用：目标==active 物理库或主库→拒绝；
    损坏/半切换→fail-closed；从未发布（无 pointer/gate）→bootstrap 拒绝（须先经发布器合法路径）。"""
    st = read_release_state(outd or repo / "docs/implementation/D06")
    if st.get("blocked"):
        raise SystemExit(f"RELEASE STATE BLOCKED: {st.get('reason')}——fail-closed")
    if target_db == "commerce_dw":
        raise SystemExit("refusing protected/frozen base target commerce_dw")
    if st["active_exists"]:
        act_db = st.get("active_physical_db")
        if act_db and target_db == act_db:
            raise SystemExit(f"refusing target {target_db}: == active published physical_db（不可重建 active）")
    elif not (st["gate_exists"] or st["journal_exists"]):
        raise SystemExit("no release state（pointer/gate/journal 均缺）——bootstrap 须经发布器合法路径，禁止直接装载")
