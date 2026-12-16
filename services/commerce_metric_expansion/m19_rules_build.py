# -*- coding: utf-8 -*-
"""M19 受控构建器 CLI（revision2：完整实现——execute/verify 不再占位）。

纪律（MC-06A-PF-1/2/3 闭合）：
- execute：root grant 逐项绑定（物理 plan 文件 SHA + canonical 计划 SHA 分列、双模块代码 SHA map、
  规则 SHA+实施契约 SHA、父 db/DV+manifest 字节与内容、精确 derived_db/table/run、语句顺序+SQL SHA、
  authority/stage/allow_database_mutation）——全部通过后真实执行计划语句（FakeDb 可测全路径）；
  本阶段无 root 执行 grant：真实 CLI 仍将建连接前受控拒绝（database_write_grant_issued=false）；
- verify：完整只读验证（行数/8 主题/rowset 规范 hash/行级绑定/June/事务状态分支）——
  UNKNOWN 不能仅凭表存在/行数就 READY；READY 后不可重导/修改同表；
- 身份三方校验：实际父 manifest 文件 SHA+内容(db/data_version)==已签期望==契约/plan；
- run_id 严格 ^[0-9a-f]{12}$；全部路径 workspace 白名单（禁穿越）；
- journal append-only；READY manifest 独立不可变文件；失败证据保留；
- 注入面仅函数参数 _connect_fn（测试 DI）——无全局后门/无 --skip-auth；
  MetricEngine 的 SELECT-only 守卫不受影响；本模块不注册为 Agent 通用写工具。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import secrets
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from services.commerce_metric_expansion import m19_rules as R  # noqa: E402
from services.commerce_metric_expansion import m19_bootstrap as BOOT  # noqa: E402

CAND = "commerce_dw_cand_g514423729791"
DV = "514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0"
MANIFEST_SHA = "bba39105016521ce3846fc10e0b9511dc76942710bb7c6075ebe7dbad98533b2"
PARENT_MANIFEST_REL = ("docs/implementation/DV-02/revision2/warehouse_runs/"
                       "b_8f61fb4d2d721259_69d11b9c/run_3bafae84d0fb/manifest.json")
DERIVED_DB = f"{CAND}_m19v1"
RULES_REL = "config/metrics/m19_complaint_rules_v2.json"
CONTRACT_REL = "config/metrics/m19_implementation_contract_v1.json"
CODE_FILES = ["services/commerce_metric_expansion/m19_rules.py",
              "services/commerce_metric_expansion/m19_rules_build.py",
              "services/commerce_metric_expansion/m19_bootstrap.py"]
JUN = ("2017-06-01", "2017-07-01")
RUN_RE = re.compile(r"^[0-9a-f]{12}$")
WS_ROOTS = [REPO / "Temp/mc_author/MC-06A/revision3", REPO / "Temp/mc_author/MC-06A"]
# 权威执行输出根（MC-06B 真写阶段使用）：唯一位置=执行根/run_<run_id>（与 grant 逐项比对；
# 同 run 换目录/写回冻结证据区一律连接前拒绝——MC-06A-BLOCK-2 修复）
EXEC_ROOT_REL = "Temp/mc_author/MC-06A/exec"
FROZEN_AREA_MARKERS = ("/revision1", "/revision2", "/revision3")
GRANT_AUTHORITY_REQUIRED = {"authority": "root", "stage": "MC-06B",
                             "allow_database_mutation": True}


def canonical_exec_dir(run_id: str) -> Path:
    return REPO / EXEC_ROOT_REL / f"run_{run_id}"


def canonical_exec_dir_rel(run_id: str) -> str:
    return f"{EXEC_ROOT_REL}/run_{run_id}"


class Refused(Exception):
    def __init__(self, code, detail=""):
        super().__init__(f"{code}:{detail}")
        self.code, self.detail = code, detail


def _sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _norm_rules_path(p: str) -> Path:
    q = Path(p)
    return q if q.is_absolute() else (REPO / q)


def _safe_ws_path(p: str | Path, roots: list[Path]) -> Path:
    """workspace 白名单路径：resolve 后必须落在某根下（禁穿越）。"""
    q = Path(p)
    if not q.is_absolute():
        q = REPO / q
    try:
        rq = q.resolve(strict=False)
    except OSError:
        raise Refused("path_illegal", str(p)) from None
    for root in roots:
        if rq == root.resolve(strict=False) or root.resolve(strict=False) in rq.parents:
            return rq
    raise Refused("path_not_in_workspace", str(p))


def _connect():
    import mysql.connector
    cfg = {}
    for envf in (REPO / "deploy/doris/.env.local", REPO / ".env"):
        if envf.exists():
            for line in envf.read_text(encoding="utf-8", errors="replace").splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.split("=", 1)
                    cfg.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    return mysql.connector.connect(host=cfg["DORIS_HOST"], port=int(cfg["DORIS_QUERY_PORT"]),
                                    user="root", password=cfg.get("DORIS_ROOT_PASSWORD", ""),
                                    connection_timeout=20, charset="utf8mb4")


def _journal(jdir: Path, run_id: str, event: str, **kw):
    jdir.mkdir(parents=True, exist_ok=True)
    rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S+08:00"), "run_id": run_id, "event": event, **kw}
    with (jdir / "journal.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def _ready_path(jdir: Path, run_id: str) -> Path:
    return jdir / f"ready_{run_id}.json"


def _is_ready(jdir: Path, run_id: str) -> bool:
    return _ready_path(jdir, run_id).is_file()


def _rowset_hash(rows: list[tuple[str, str]]) -> str:
    lines = sorted(f"{rk}\t{th}\t{R.SOURCE}\n" for rk, th in rows)
    return hashlib.sha256("".join(lines).encode("utf-8")).hexdigest()


def _canon_plan_sha(plan: dict) -> str:
    core = {k: v for k, v in plan.items() if k not in ("plan_sha256", "plan_file_sha256")}
    return hashlib.sha256(json.dumps(core, ensure_ascii=False, sort_keys=True,
                                      separators=(",", ":")).encode("utf-8")).hexdigest()


def _code_map() -> dict[str, str]:
    return {f: _sha_file(REPO / f) for f in CODE_FILES}


def _check_parent_identity() -> dict:
    """三方校验：实际父 manifest 文件字节+内容 == 已签期望 ==（调用方再对 plan/grant）。"""
    mp = REPO / PARENT_MANIFEST_REL
    if not mp.is_file():
        raise Refused("parent_manifest_missing", PARENT_MANIFEST_REL)
    sha = _sha_file(mp)
    if sha != MANIFEST_SHA:
        raise Refused("parent_manifest_sha_mismatch", sha[:16])
    man = json.loads(mp.read_text(encoding="utf-8"))
    if man.get("db") != CAND or man.get("data_version") != DV:
        raise Refused("parent_manifest_content_mismatch", f"db={man.get('db')}")
    return {"parent_db": CAND, "parent_data_version": DV,
            "parent_manifest_sha256": sha, "parent_manifest_path": PARENT_MANIFEST_REL}


def build_plan(rules: dict, run_id: str, rows: list[tuple[str, str]],
               full_stats: dict, jun_stats: dict, out_dir: Path) -> dict:
    table = f"dwd_rt_rc2_{run_id}"
    label = f"m19_rc2_{run_id}"
    bindings = {
        "source": R.SOURCE, "rules_version": rules["rules_version"],
        "rules_sha256": R.RULES_SHA256_EXPECTED,
        "parent_db": CAND, "parent_data_version": DV, "parent_manifest_sha256": MANIFEST_SHA,
        "code_sha256": _code_map(),
        "run_id": run_id, "derived_db": DERIVED_DB, "table": table, "label": label}
    theme_selects = []
    for theme in sorted(rules["themes"]):
        pred = R.sql_predicate(theme, rules)
        theme_selects.append(
            f"SELECT r.review_key, '{theme}' AS theme FROM `{CAND}`.`dwd_fact_review` r "
            f"WHERE {R.eligibility_predicate('r')} AND {pred}")
    # 方言修正（MC-06B rev2）：Doris 4.1.5 不支持派生表列别名 `) x(rk, theme)`
    # （attempt1 实证 Do not implemented line22 pos2）——改为 `) x` + 外层 x.列 引用；
    # 列名承自 UNION 首支（r.review_key / '<theme>' AS theme）；INSERT 列位与原合同一致。
    insert_sql = (
        f"INSERT INTO `{DERIVED_DB}`.`{table}` WITH LABEL `{label}`\n"
        f"  (review_key, theme, source, rules_version, rules_sha256, build_run_id,\n"
        f"   upstream_data_version, upstream_manifest_sha256, matched_patterns, built_at, valid)\n"
        f"SELECT x.review_key AS rk, x.theme AS theme, '{R.SOURCE}', "
        f"'{rules['rules_version']}', '{R.RULES_SHA256_EXPECTED}',\n"
        f"       '{run_id}', '{DV}', '{MANIFEST_SHA}', NULL, NOW(), 1\n"
        f"FROM (\n  " + "\n  UNION ALL\n  ".join(theme_selects) + "\n) x")
    ddl = [
        f"CREATE DATABASE IF NOT EXISTS `{DERIVED_DB}`;",
        (f"CREATE TABLE IF NOT EXISTS `{DERIVED_DB}`.`{table}` (\n"
         f"  `review_key` varchar(64) NOT NULL,\n  `theme` varchar(64) NOT NULL,\n"
         f"  `source` varchar(16) NOT NULL,\n  `rules_version` varchar(64) NOT NULL,\n"
         f"  `rules_sha256` char(64) NOT NULL,\n  `build_run_id` char(12) NOT NULL,\n"
         f"  `upstream_data_version` char(64) NOT NULL,\n"
         f"  `upstream_manifest_sha256` char(64) NOT NULL,\n"
         f"  `matched_patterns` varchar(1024) NULL,\n  `built_at` datetime NOT NULL,\n"
         f"  `valid` tinyint NOT NULL DEFAULT '1'\n"
         f") ENGINE=OLAP\nUNIQUE KEY(`review_key`, `theme`, `source`)\n"
         f"DISTRIBUTED BY HASH(`review_key`) BUCKETS 4\n"
         f"PROPERTIES ('replication_num' = '1');")]
    prechecks = [
        ("pre_parent_eligibility",
         f"SELECT COUNT(*) FROM `{CAND}`.`dwd_fact_review` r WHERE {R.eligibility_predicate('r')};"),
        ("pre_target_absent", f"SHOW TABLES FROM `{DERIVED_DB}`;")]
    jun_win = f"r.review_creation_date >= '{JUN[0]}' AND r.review_creation_date < '{JUN[1]}'"
    verify_selects = [
        ("verify_row_count", f"SELECT COUNT(*) FROM `{DERIVED_DB}`.`{table}` WHERE valid = 1;"),
        ("verify_theme_counts",
         f"SELECT theme, COUNT(*) FROM `{DERIVED_DB}`.`{table}` WHERE valid = 1 GROUP BY theme;"),
        ("verify_binding_distinct",
         f"SELECT COUNT(DISTINCT CONCAT(rules_sha256,'|',build_run_id,'|',upstream_data_version))"
         f" FROM `{DERIVED_DB}`.`{table}`;"),
        ("verify_rowset",
         f"SELECT review_key, theme FROM `{DERIVED_DB}`.`{table}` WHERE valid = 1"
         f" ORDER BY review_key, theme;"),
        ("verify_june_labelled",
         f"SELECT COUNT(DISTINCT t.review_key) FROM `{DERIVED_DB}`.`{table}` t "
         f"JOIN `{CAND}`.`dwd_fact_review` r ON r.review_key = t.review_key "
         f"WHERE t.valid = 1 AND {R.eligibility_predicate('r')} AND {jun_win};"),
        ("verify_june_pairs",
         f"SELECT COUNT(*) FROM `{DERIVED_DB}`.`{table}` t "
         f"JOIN `{CAND}`.`dwd_fact_review` r ON r.review_key = t.review_key "
         f"WHERE t.valid = 1 AND {R.eligibility_predicate('r')} AND {jun_win};"),
        ("unknown_commit_observation",
         f"SHOW TRANSACTION FROM `{DERIVED_DB}` WHERE LABEL = '{label}';")]
    rollback = [
        f"DROP TABLE IF EXISTS `{DERIVED_DB}`.`{table}`;  -- 仅当 journal 证明属本 run（先 verify 后删）",
        f"-- 可选（root 确认库内无其它对象）：DROP DATABASE IF EXISTS `{DERIVED_DB}`;"]
    plan = {
        "artifact": "m19_execution_plan", "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S+08:00"),
        "status": "PLANNED_NOT_EXECUTED",
        "bindings": bindings,
        "statements": {
            "ddl_create_database": ddl[0], "ddl_create_table": ddl[1], "insert_select": insert_sql,
            "statement_order": ["ddl_create_database", "ddl_create_table", "insert_select"],
            "sql_sha256": {k: hashlib.sha256(v.encode("utf-8")).hexdigest()
                            for k, v in [("ddl_create_database", ddl[0]),
                                          ("ddl_create_table", ddl[1]),
                                          ("insert_select", insert_sql)]}},
        "prechecks": [{"name": n, "sql": s} for n, s in prechecks],
        "verify_selects": [{"name": n, "sql": s} for n, s in verify_selects],
        "rollback_plan": rollback,
        "expected": {
            "full": full_stats, "june": jun_stats,
            "rowset_hash": _rowset_hash(rows),
            "rowset_hash_definition": ("sorted(review_key, theme) 行 'review_key\\ttheme\\tsource\\n' "
                                        "UTF-8 串的 sha256；排除 matched_patterns/built_at 等 volatile 元数据；"
                                        "source 常量 rules_v2"),
            "authoritative_baseline_note": "root 执行澄清（52c69545…）：pairs=5391（5481 笔误）；June pairs=147"},
        "atomicity_note": ("Apache Doris 同步 INSERT 语句级原子为 DOC-CLAIMED（官方 4.x 文档）；"
                            "本机故障恢复/部分提交 UNTESTED——留执行批真实演练"),
        "grant_requirements": {
            "authority": GRANT_AUTHORITY_REQUIRED["authority"],
            "stage": GRANT_AUTHORITY_REQUIRED["stage"],
            "allow_database_mutation": True,
            "fields": ["plan_file_sha256", "plan_sha256_canonical", "code_sha256_map",
                        "rules_sha256", "implementation_contract_sha256",
                        "parent_db", "parent_data_version", "parent_manifest_sha256",
                        "derived_db", "table", "run_id", "label",
                        "statement_order", "statement_sql_sha256_map",
                        "execution_output_dir"],
            "note": "grant 由 root 在 MC-06B 阶段签发；字段匹配不构成授权本身——authority/stage/"
                     "allow_database_mutation 三元组与 root 签发行为共同构成授权"},
        "cli_replay": [f".venv\\Scripts\\python.exe services\\commerce_metric_expansion\\m19_rules_build.py"
                        f" --mode execute --rules {RULES_REL} --plan <plan_file> --grant <root_grant>"
                        f" --run-id {run_id} --journal-dir <dir>"]}
    plan["plan_sha256"] = _canon_plan_sha(plan)
    out = out_dir / f"m19_execution_plan_{run_id}.json"
    out.write_text(json.dumps(plan, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    plan["plan_file_sha256"] = _sha_file(out)
    out.write_text(json.dumps(plan, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return plan


def _load_plan(plan_arg: str) -> tuple[dict, Path, str, str]:
    """装载并结构校验计划；返回 (plan, path, 物理文件 SHA, canonical SHA)。"""
    if not plan_arg:
        raise Refused("plan_required", "")
    pp = _safe_ws_path(plan_arg, [REPO])  # 计划须在仓库内（防穿越）
    if not pp.is_file():
        raise Refused("plan_file_missing", str(pp))
    try:
        plan = json.loads(pp.read_text(encoding="utf-8"))
        b = plan["bindings"]
        stmt = plan["statements"]
        for k in ("run_id", "derived_db", "table", "rules_sha256", "parent_data_version"):
            if not b.get(k):
                raise KeyError(k)
        if not stmt.get("statement_order"):
            raise KeyError("statement_order")
    except (json.JSONDecodeError, KeyError, TypeError) as e:
        raise Refused("plan_invalid", f"{type(e).__name__}") from None
    if not RUN_RE.match(b["run_id"]):
        raise Refused("run_id_not_hex12", b["run_id"])
    if b["derived_db"] != DERIVED_DB:
        raise Refused("plan_target_mismatch", b["derived_db"])
    if b["table"] != f"dwd_rt_rc2_{b['run_id']}":
        raise Refused("plan_table_formula_mismatch", b["table"])
    if b["rules_sha256"] != R.RULES_SHA256_EXPECTED:
        raise Refused("plan_rules_sha_mismatch", b["rules_sha256"][:16])
    if b["parent_data_version"] != DV or b.get("parent_db") != CAND \
            or b.get("parent_manifest_sha256") != MANIFEST_SHA:
        raise Refused("plan_parent_identity_mismatch", "db/dv/manifest")
    canon = _canon_plan_sha(plan)
    return plan, pp, _sha_file(pp), canon


def _prior_execute_attempt(jdir: Path, run_id: str) -> bool:
    """journal 中是否已有本 run 的写尝试（statement_executed/execute_start）。"""
    jf = jdir / "journal.jsonl"
    if not jf.is_file():
        return False
    for line in jf.read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if rec.get("run_id") == run_id and rec.get("event") in (
                "statement_executed", "execute_start", "resume_visible_skip_insert"):
            return True
    return False


def _check_grant(grant_path: str, plan: dict, plan_file_sha: str, canon_sha: str) -> None:
    gp = _safe_ws_path(grant_path, [REPO])
    if not gp.is_file():
        raise Refused("grant_file_missing", str(gp))
    try:
        grant = json.loads(gp.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        raise Refused("grant_invalid_json", "") from None
    for k, v in GRANT_AUTHORITY_REQUIRED.items():
        if grant.get(k) != v:
            raise Refused("grant_authority_invalid", f"{k}={grant.get(k)!r}")
    b = plan["bindings"]
    # 语句 SHA 逐条重算（非自报）：从计划语句文本重算并与 grant 比对
    recomputed_sql_sha = {k: hashlib.sha256(v.encode("utf-8")).hexdigest()
                           for k, v in plan["statements"].items()
                           if k in plan["statements"]["statement_order"]}
    need = {
        "plan_file_sha256": plan_file_sha,
        "plan_sha256_canonical": canon_sha,
        "code_sha256_map": _code_map(),
        "rules_sha256": R.RULES_SHA256_EXPECTED,
        "implementation_contract_sha256": _sha_file(REPO / CONTRACT_REL),
        "parent_db": CAND, "parent_data_version": DV, "parent_manifest_sha256": MANIFEST_SHA,
        "derived_db": DERIVED_DB, "table": b["table"], "run_id": b["run_id"],
        "label": b.get("label", f"m19_rc2_{b['run_id']}"),
        "statement_order": plan["statements"]["statement_order"],
        "statement_sql_sha256_map": recomputed_sql_sha,
        "execution_output_dir": canonical_exec_dir_rel(b["run_id"])}
    mismatch = [k for k, v in need.items() if grant.get(k) != v]
    if mismatch:
        raise Refused("grant_binding_mismatch", f"fields={mismatch}")


def _observed_txn_status(cur, label: str) -> str:
    """SHOW TRANSACTION 按 label → 'VISIBLE'|'COMMITTED'|'PREPARE'|'ABORTED'|'NONE'。"""
    cur.execute(f"SHOW TRANSACTION FROM `{DERIVED_DB}` WHERE LABEL = '{label}';")
    cols = [d[0].lower() for d in cur.description] if cur.description else []
    rows = cur.fetchall()
    if not rows:
        return "NONE"
    if "transactionstatus" in cols:
        return str(rows[0][cols.index("transactionstatus")]).upper()
    return "UNKNOWN_FORMAT"


def _run_verify(cur, plan: dict) -> tuple[bool, dict]:
    """完整只读验证：行数/8 主题/绑定/rowset hash/June/事务状态。"""
    b = plan["bindings"]
    exp = plan["expected"]
    vsql = {v["name"]: v["sql"] for v in plan["verify_selects"]}
    det: dict = {}

    cur.execute(vsql["verify_row_count"])
    det["row_count"] = int(cur.fetchone()[0])
    ok_rows = det["row_count"] == exp["full"]["pairs_total_rows"]

    cur.execute(vsql["verify_theme_counts"])
    got_theme = {str(t): int(c) for t, c in cur.fetchall()}
    # GROUP BY 不产生零值主题——对 expected 主题全集补零后比较（缺=0）
    exp_theme = {k: int(v) for k, v in exp["full"]["theme_counts"].items()}
    got_theme = {k: got_theme.get(k, 0) for k in exp_theme}
    det["theme_counts"] = got_theme
    ok_theme = got_theme == exp_theme

    cur.execute(vsql["verify_binding_distinct"])
    det["binding_distinct"] = int(cur.fetchone()[0])
    ok_bind = det["binding_distinct"] == 1

    cur.execute(vsql["verify_rowset"])
    rows = [(str(a), str(bb)) for a, bb in cur.fetchall()]
    det["rowset_rows"] = len(rows)
    det["rowset_distinct_keys"] = len({rk for rk, _ in rows})
    det["rowset_hash"] = _rowset_hash(rows)
    ok_rowset = (det["rowset_hash"] == exp["rowset_hash"]
                 and det["rowset_distinct_keys"] == exp["full"]["labelled_distinct_keys"]
                 and len(rows) == len({(rk, th) for rk, th in rows}))  # 唯一键无重复行

    cur.execute(vsql["verify_june_labelled"])
    det["june_labelled"] = int(cur.fetchone()[0])
    cur.execute(vsql["verify_june_pairs"])
    det["june_pairs"] = int(cur.fetchone()[0])
    ok_june = (det["june_labelled"] == exp["june"]["labelled_distinct_keys"]
               and det["june_pairs"] == exp["june"]["pairs_total_rows"])

    txn = _observed_txn_status(cur, b["label"])
    det["txn_status"] = txn
    # 事务门槛：仅 VISIBLE 可 READY（COMMITTED=未可见；PREPARE/ABORTED/NONE 均不可）
    ok_txn = txn == "VISIBLE"

    det["checks"] = {"rows": ok_rows, "themes": ok_theme, "binding": ok_bind,
                      "rowset": ok_rowset, "june": ok_june, "txn_visible": ok_txn}
    det["ok"] = all(det["checks"].values())
    return det["ok"], det


def _target_table_exists(cur, table: str) -> bool:
    """表级存在性：库不存在→False；库存在则查表清单。"""
    try:
        cur.execute(f"SHOW TABLES FROM `{DERIVED_DB}`")
        return table in [r[0] for r in cur.fetchall()]
    except Exception as e:
        if BOOT.is_unknown_derived_db(e):
            return False
        raise


def _publish_ready(jdir: Path, plan: dict, det: dict, canon_sha: str):
    ready = {"status": "READY", "run_id": plan["bindings"]["run_id"],
             "target": f"{DERIVED_DB}.{plan['bindings']['table']}",
             "plan_sha256_canonical": canon_sha, "code_sha256_map": _code_map(),
             "rules_sha256": R.RULES_SHA256_EXPECTED,
             "verified_at": time.strftime("%Y-%m-%dT%H:%M:%S+08:00"),
             "verification": det}
    _ready_path(jdir, plan["bindings"]["run_id"]).write_text(
        json.dumps(ready, ensure_ascii=False, indent=1), encoding="utf-8")
    return ready


def cmd_dry_run(args, _connect_fn=None) -> int:
    if _norm_rules_path(args.rules) not in [REPO / RULES_REL]:
        raise Refused("rules_path_not_whitelisted", args.rules)
    rules = R.load_rules(_norm_rules_path(args.rules))
    if args.run_id and not RUN_RE.match(args.run_id):
        raise Refused("run_id_not_hex12", args.run_id)
    run_id = args.run_id or secrets.token_hex(6)
    out_dir = _safe_ws_path(args.out_dir, WS_ROOTS)
    jdir = _safe_ws_path(args.journal_dir, WS_ROOTS)
    out_dir.mkdir(parents=True, exist_ok=True)
    conn_target = {"host": "(env DORIS_HOST)", "db": CAND, "readonly": True}
    _journal(jdir, run_id, "dry_run_start", rules_sha=R.RULES_SHA256_EXPECTED, target=conn_target)
    identity = _check_parent_identity()
    conn = (_connect_fn or _connect)()
    cur = conn.cursor()
    cur.execute(f"SELECT COUNT(*) FROM `{CAND}`.`dwd_fact_review` r WHERE {R.eligibility_predicate('r')}")
    elig_sql = int(cur.fetchone()[0])
    cur.execute(f"SELECT r.review_key, r.review_comment_message FROM `{CAND}`.`dwd_fact_review` r "
                f"WHERE {R.eligibility_predicate('r')}")
    rows_raw = cur.fetchall()
    rows: list[tuple[str, str]] = []
    for rk, msg in rows_raw:
        for th in R.match_all(msg, rules):
            rows.append((rk, th))
    py_theme = {t: 0 for t in rules["themes"]}
    for _, th in rows:
        py_theme[th] += 1
    py_labelled = len({rk for rk, _ in rows})
    sql_theme = {}
    for theme in sorted(rules["themes"]):
        cur.execute(f"SELECT COUNT(DISTINCT r.review_key) FROM `{CAND}`.`dwd_fact_review` r "
                    f"WHERE {R.eligibility_predicate('r')} AND {R.sql_predicate(theme, rules)}")
        sql_theme[theme] = int(cur.fetchone()[0])
    py_theme_distinct = {t: len({rk for rk, th in rows if th == t}) for t in py_theme}
    win = f"r.review_creation_date >= '{JUN[0]}' AND r.review_creation_date < '{JUN[1]}'"
    cur.execute(f"SELECT COUNT(DISTINCT r.review_key) FROM `{CAND}`.`dwd_fact_review` r "
                f"WHERE {R.eligibility_predicate('r')} AND {win}")
    jun_elig = int(cur.fetchone()[0])
    jun_sql_theme = {}
    for theme in sorted(rules["themes"]):
        cur.execute(f"SELECT COUNT(DISTINCT r.review_key) FROM `{CAND}`.`dwd_fact_review` r "
                    f"WHERE {R.eligibility_predicate('r')} AND {win} AND {R.sql_predicate(theme, rules)}")
        jun_sql_theme[theme] = int(cur.fetchone()[0])
    jun_date_keys = set()
    cur.execute(f"SELECT r.review_key FROM `{CAND}`.`dwd_fact_review` r "
                f"WHERE {R.eligibility_predicate('r')} AND {win}")
    jun_date_keys = {rk for (rk,) in cur.fetchall()}
    jun_rows = [(rk, th) for rk, th in rows if rk in jun_date_keys]
    jun_py_theme = {t: 0 for t in rules["themes"]}
    for _, th in jun_rows:
        jun_py_theme[th] += 1
    jun_py_distinct = {t: len({rk for rk, th in jun_rows if th == t}) for t in jun_py_theme}
    conn.close()

    equivalence = {
        "eligibility_sql": elig_sql, "python_eligible_rows": len(rows_raw),
        "theme_sql": sql_theme, "theme_python_distinct": py_theme_distinct,
        "theme_python_pairs": py_theme, "equal": (sql_theme == py_theme_distinct
                                                   and elig_sql == len(rows_raw)),
        "june": {"eligible": jun_elig, "theme_sql": jun_sql_theme,
                  "theme_python_distinct": jun_py_distinct, "theme_python_pairs": jun_py_theme,
                  "equal": jun_sql_theme == jun_py_distinct}}
    got = {"full": {"eligible": elig_sql, "labelled": py_labelled, "pairs": len(rows)},
            "june": {"eligible": jun_elig,
                      "labelled": len({rk for rk, _ in jun_rows}), "pairs": len(jun_rows)}}
    full_stats = {"eligible_distinct_keys": elig_sql, "labelled_distinct_keys": py_labelled,
                   "pairs_total_rows": len(rows), "theme_counts": py_theme}
    jun_stats = {"eligible_distinct_keys": jun_elig,
                  "labelled_distinct_keys": len({rk for rk, _ in jun_rows}),
                  "pairs_total_rows": len(jun_rows), "theme_counts": jun_py_theme}
    plan = build_plan(rules, run_id, rows, full_stats, jun_stats, out_dir)
    evidence = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S+08:00"),
        "mode": "dry_run", "connection_target": conn_target,
        "readonly": "全部 Doris 调用=SELECT/SHOW",
        "parent_identity": identity,
        "rules": {"version": rules["rules_version"], "sha256": R.RULES_SHA256_EXPECTED,
                   "path": RULES_REL},
        "equivalence": equivalence,
        "baseline_root_52c69545": {"full": {"eligible": 40968, "labelled": 5079, "pairs": 5391},
                                     "june": {"eligible": 1428, "labelled": 139, "pairs": 147}},
        "got": got,
        "baseline_match": (got["full"]["eligible"] == 40968 and got["full"]["labelled"] == 5079
                            and got["full"]["pairs"] == 5391 and got["june"]["eligible"] == 1428
                            and got["june"]["labelled"] == 139 and got["june"]["pairs"] == 147),
        "plan": {"file": str((out_dir / f"m19_execution_plan_{run_id}.json").relative_to(REPO)),
                  "plan_sha256": plan["plan_sha256"],
                  "plan_file_sha256": plan["plan_file_sha256"],
                  "rowset_hash": plan["expected"]["rowset_hash"],
                  "run_id": run_id, "derived_db": DERIVED_DB, "table": plan["bindings"]["table"]},
        "output_hygiene": "本地证据/计划零原评论（仅 key/theme/计数/SQL/hash）"}
    ev_path = out_dir / f"dryrun_evidence_{run_id}.json"
    ev_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=1), encoding="utf-8")
    _journal(jdir, run_id, "dry_run_complete", plan_sha=plan["plan_sha256"],
             baseline_match=evidence["baseline_match"],
             equivalence_ok=equivalence["equal"] and equivalence["june"]["equal"])
    ok = equivalence["equal"] and equivalence["june"]["equal"] and evidence["baseline_match"]
    print(json.dumps({"run_id": run_id, "equivalence": ok, "baseline_match": ok,
                       "full": got["full"], "june": got["june"],
                       "plan_sha256": plan["plan_sha256"],
                       "rowset_hash": plan["expected"]["rowset_hash"]}, ensure_ascii=False, indent=1))
    return 0 if ok else 1


def cmd_execute(args, _connect_fn=None) -> int:
    rules_path = _norm_rules_path(args.rules)
    if rules_path not in [REPO / RULES_REL]:
        raise Refused("rules_path_not_whitelisted", args.rules)
    rules = R.load_rules(rules_path)
    plan, pp, plan_file_sha, canon_sha = _load_plan(args.plan)
    run_id = plan["bindings"]["run_id"]
    if args.run_id and args.run_id != run_id:
        raise Refused("run_id_mismatch", f"cli={args.run_id} plan={run_id}")
    # 父身份三方（实际文件==已签期望；plan 侧已核）
    _check_parent_identity()
    # grant（authority 三元组+全字段逐项）
    if not args.grant:
        raise Refused("execute_requires_grant", "root 执行 grant 未签发——建连接前拒绝（零执行）")
    # 权威执行目录（BLOCK-2）：唯一位置=执行根/run_<run>；同 run 换目录/写回冻结区一律连接前拒
    exec_dir = canonical_exec_dir(run_id)
    norm_exec = _safe_ws_path(args.journal_dir, [REPO])
    if EXEC_ROOT_REL.replace("/", "\\") not in str(norm_exec) and \
            any(m in str(norm_exec).replace("/", "\\") for m in
                ("\\revision1", "\\revision2", "\\revision3")):
        raise Refused("execution_dir_frozen_area", str(norm_exec))
    if norm_exec != exec_dir.resolve(strict=False):
        raise Refused("execution_dir_not_canonical",
                      f"expected={canonical_exec_dir_rel(run_id)} got={norm_exec}")
    _check_grant(args.grant, plan, plan_file_sha, canon_sha)
    jdir = exec_dir
    _journal(jdir, run_id, "grant_accepted",
             plan_file_sha=plan_file_sha, plan_sha256_canonical=canon_sha,
             authority=dict(GRANT_AUTHORITY_REQUIRED))
    # READY 不可变：以权威目录查表（不随 --journal-dir 漂移）
    if _is_ready(jdir, run_id):
        raise Refused("ready_immutable_no_rewrite", run_id)
    prior_attempt = _prior_execute_attempt(jdir, run_id)
    conn = (_connect_fn or _connect)()
    cur = conn.cursor()
    stmts = plan["statements"]
    try:
        # ---- 先观测后写（BLOCK-1/4）：未确认态零写；严格区分『库确认不存在』与观测失败 ----
        db_exists = None  # 三态：True/False/None（SHOW DATABASES 自身失败→观测失败）
        try:
            db_exists = BOOT.derived_db_exists(cur)
        except Exception as e:
            _journal(jdir, run_id, "observation_failed", stage="show_databases",
                     error=BOOT.safe_exc_summary(e))
            conn.close()
            print(json.dumps({"status": "NOT_READY", "txn": "OBSERVATION_FAILED",
                               "run_id": run_id, "writes": 0,
                               "note": "SHOW DATABASES 观测失败——零写语句"}, ensure_ascii=False))
            return 5
        try:
            prior = _observed_txn_status(cur, plan["bindings"]["label"])
        except Exception as e:
            if db_exists is False and BOOT.is_unknown_derived_db(e):
                # 库经 SHOW DATABASES 确认不存在 + SHOW TRANSACTION 异常文本绑定本库名
                # → 『确认不存在』语义（fresh 候选）；仍须无既往写尝试/无目标才可建
                _journal(jdir, run_id, "derived_db_confirmed_absent",
                         via="show_databases_exact+unknown_db_token_bound")
                prior = "NONE"
            elif db_exists is True and BOOT.is_label_txn_not_found(e):
                # 暖实测（coldwarm_probe）：库存在 + 'transaction with label … does not exist'
                # → 服务端明确回答 label 无事务（NONE 语义——非观测失败）
                _journal(jdir, run_id, "label_txn_confirmed_not_found",
                         via="warm_probe_semantics")
                prior = "NONE"
            else:
                # 网络/权限/语法/任意未绑定 1105——一律观测失败，零写
                _journal(jdir, run_id, "observation_failed", stage="show_transaction",
                         error=BOOT.safe_exc_summary(e), db_exists=db_exists)
                conn.close()
                print(json.dumps({"status": "NOT_READY", "txn": "OBSERVATION_FAILED",
                                   "run_id": run_id, "writes": 0,
                                   "note": "SHOW TRANSACTION 观测失败（非确认不存在）——零写"},
                                  ensure_ascii=False))
                return 5
        _journal(jdir, run_id, "txn_precheck", status=prior, db_exists=db_exists)
        if prior == "VISIBLE":
            _journal(jdir, run_id, "resume_visible_readonly_verify")
        elif prior in ("PREPARE", "COMMITTED", "UNKNOWN_FORMAT"):
            _journal(jdir, run_id, "not_ready_uncertain_commit", txn=prior, writes=0)
            conn.close()
            print(json.dumps({"status": "NOT_READY", "txn": prior, "writes": 0,
                               "run_id": run_id,
                               "note": "未确认提交态仅观测——零 CREATE/INSERT"},
                              ensure_ascii=False))
            return 5
        elif prior == "ABORTED":
            _journal(jdir, run_id, "failed", reason="txn_aborted_no_auto_reimport", writes=0)
            conn.close()
            print(json.dumps({"status": "FAILED", "txn": "ABORTED", "writes": 0,
                               "run_id": run_id,
                               "note": "ABORTED 如实失败——重建须另 root 批准新 run/label"},
                              ensure_ascii=False))
            return 4
        elif prior == "NONE":
            if prior_attempt:
                _journal(jdir, run_id, "not_ready_none_with_prior_attempt", writes=0)
                conn.close()
                print(json.dumps({"status": "NOT_READY", "txn": "NONE", "writes": 0,
                                   "run_id": run_id,
                                   "note": "NONE≠首次：journal 有既往写尝试——不盲重放"},
                                  ensure_ascii=False))
                return 5
            if db_exists is True and _target_table_exists(cur, plan["bindings"]["table"]):
                _journal(jdir, run_id, "not_ready_table_without_txn", writes=0)
                conn.close()
                print(json.dumps({"status": "NOT_READY", "txn": "NONE_TABLE_PRESENT",
                                   "writes": 0, "run_id": run_id,
                                   "note": "表存在却无事务记录——不确定态零写"},
                                  ensure_ascii=False))
                return 5
            _journal(jdir, run_id, "execute_start")
            for i, key in enumerate(stmts["statement_order"], 1):
                sql = stmts[key]
                cur.execute(sql)
                _journal(jdir, run_id, "statement_executed", idx=i, name=key,
                         sql_sha256=hashlib.sha256(sql.encode("utf-8")).hexdigest())
        else:
            _journal(jdir, run_id, "not_ready_unexpected_status", txn=prior, writes=0)
            conn.close()
            print(json.dumps({"status": "NOT_READY", "txn": prior, "writes": 0,
                               "run_id": run_id}, ensure_ascii=False))
            return 5
        txn = _observed_txn_status(cur, plan["bindings"]["label"])
        _journal(jdir, run_id, "txn_observed", status=txn)
        if txn == "ABORTED":
            _journal(jdir, run_id, "failed", reason="txn_aborted_after_execution")
            conn.close()
            print(json.dumps({"status": "FAILED", "txn": "ABORTED",
                               "run_id": run_id,
                               "note": "执行后事务 ABORTED——如实失败；重建须另 root 批准新 run/label"},
                              ensure_ascii=False))
            return 4
        if txn != "VISIBLE":
            _journal(jdir, run_id, "not_ready_pending_visibility", txn=txn)
            conn.close()
            print(json.dumps({"status": "NOT_READY", "txn": txn,
                               "run_id": run_id,
                               "note": "需事务 VISIBLE+数据核验才可 READY"}, ensure_ascii=False))
            return 5
        ok, det = _run_verify(cur, plan)
        _journal(jdir, run_id, "verify_result", ok=ok, detail=det)
        if not ok:
            _journal(jdir, run_id, "failed", reason="verification_mismatch")
            conn.close()
            print(json.dumps({"status": "FAILED", "verification": det}, ensure_ascii=False))
            return 4
        ready = _publish_ready(jdir, plan, det, canon_sha)
        _journal(jdir, run_id, "ready_published", target=ready["target"])
        conn.close()
        print(json.dumps({"status": "READY", "run_id": run_id, "target": ready["target"],
                           "verification": det}, ensure_ascii=False))
        return 0
    except Exception as e:
        _journal(jdir, run_id, "execute_error", error=f"{type(e).__name__}")
        try:
            conn.close()
        except Exception:
            pass
        raise


def cmd_verify(args, _connect_fn=None) -> int:
    plan, pp, plan_file_sha, canon_sha = _load_plan(args.plan)
    run_id = plan["bindings"]["run_id"]
    # 真实性核验（BLOCK-2/3）：实际父 manifest 字节+内容/规则 SHA/契约 SHA/代码 map（非计划自报）
    _check_parent_identity()
    if R.RULES_SHA256_EXPECTED != _sha_file(REPO / RULES_REL):
        raise Refused("rules_file_changed", "")
    if plan["bindings"]["rules_sha256"] != _sha_file(REPO / RULES_REL):
        raise Refused("plan_rules_drift", "")
    # verify 的 READY 发布须 root 执行授权收据（--grant 可选：仅授权收据，不触发任何写）
    authority_receipt = None
    if args.grant:
        _check_grant(args.grant, plan, plan_file_sha, canon_sha)
        authority_receipt = True
    # 权威执行目录（与 execute 同公式；无授权收据时只读结果落 args 目录不发布 READY）
    jdir = canonical_exec_dir(run_id) if authority_receipt else _safe_ws_path(args.journal_dir, WS_ROOTS)
    _journal(jdir, run_id, "verify_start", authorized=bool(authority_receipt))
    conn = (_connect_fn or _connect)()
    cur = conn.cursor()
    try:
        cur.execute(f"SHOW TABLES FROM `{DERIVED_DB}`")
        tables = [r[0] for r in cur.fetchall()]
    except Exception as e:
        if "Unknown database" in str(e):
            tables = []
        else:
            conn.close()
            raise
    if plan["bindings"]["table"] not in tables:
        result = {"status": "NOT_BUILT", "run_id": run_id,
                   "target": f"{DERIVED_DB}.{plan['bindings']['table']}",
                   "note": "目标未建——verify 如实 NOT_BUILT（不制造 READY）"}
        (jdir).mkdir(parents=True, exist_ok=True)
        (jdir / f"verify_{run_id}.json").write_text(
            json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S+08:00"), **result},
                        ensure_ascii=False, indent=1), encoding="utf-8")
        _journal(jdir, run_id, "verify_result", status="NOT_BUILT")
        conn.close()
        print(json.dumps(result, ensure_ascii=False))
        return 0
    ok, det = _run_verify(cur, plan)  # 完整只读验证（无写语句；零 DML/DDL）
    det["readonly"] = True
    if not ok:
        status = "VERIFICATION_FAILED"
    elif not authority_receipt:
        # 只读核验可返回结果，但不冒充已授权构建（无 root 执行收据不发布 READY）
        status = "VERIFIED_UNAUTHORIZED_NO_READY"
        det["note"] = "只读核验通过——未经 root 执行授权收据，不发布权威 READY"
    else:
        if _is_ready(jdir, run_id):
            status = "READY_ALREADY_PUBLISHED"
        else:
            _publish_ready(jdir, plan, det, canon_sha)
            _journal(jdir, run_id, "ready_published", via="verify_mode_authorized")
            status = "READY"
    (jdir / f"verify_{run_id}.json").write_text(
        json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S+08:00"), "status": status,
                     "run_id": run_id, "verification": det}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    _journal(jdir, run_id, "verify_result", status=status, ok=ok)
    conn.close()
    print(json.dumps({"status": status, "run_id": run_id,
                       "verification": det}, ensure_ascii=False))
    return 0 if ok else 6


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="m19_rules_build",
                                 description="M19 受控构建器（默认零写；execute 须 root grant）")
    ap.add_argument("--mode", required=True, choices=["dry_run", "execute", "verify"])
    ap.add_argument("--rules", default=RULES_REL)
    ap.add_argument("--plan", default=None, help="execute/verify 绑定的计划文件")
    ap.add_argument("--grant", default=None, help="root 签发的绑定文件（JSON）")
    ap.add_argument("--journal-dir", default=str(REPO / "Temp/mc_author/MC-06A/revision2/journal"))
    ap.add_argument("--run-id", default=None, help="12 hex（dry_run 缺省自动生成并写入计划）")
    ap.add_argument("--out-dir", default=str(REPO / "Temp/mc_author/MC-06A/revision2"))
    args = ap.parse_args(argv)
    try:
        if args.mode == "dry_run":
            return cmd_dry_run(args)
        if args.mode == "execute":
            return cmd_execute(args)
        return cmd_verify(args)
    except Refused as r:
        print(json.dumps({"refused": True, "code": r.code, "detail": r.detail,
                           "executed": False}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
