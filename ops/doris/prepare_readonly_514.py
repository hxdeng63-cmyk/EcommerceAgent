"""APP514-RO-PLAN 只读账号授权计划器（所有权：ops/doris/prepare_readonly_514.py；新文件；本批**不执行**任何写库/建用户/授权）。

默认 CLI（inspect / plan）零写 DB：
- inspect：经已批准 root 工厂只读元数据（对象存在性/视图 definer/账号存在布尔/SHOW GRANTS 白名单列），不读密码/认证串；
- plan：从本地已核常量生成 reviewable plan.json + planned_statements.sql（无明文密码/认证哈希；CREATE USER 用待注入参数模板）。

固定身份（来自本地已核计划，非用户输入）：
- 新用户唯一具体名 commerce_dev514_ro（若已存在 → 不覆写，按确定性规则选 _v1/_v2… 并记录）；
- host：Doris 4.1.5 现有账号全为 '%'（元数据实证）；开发机 loopback 9030 由 FE 网络决定，host 精确值标为待 root 执行前核验，
  计划默认取 '127.0.0.1'（与 profile ALLOWED_HOSTS 一致）并在 plan 中显式标注 `host_requires_verification`；
- 权限：仅逐对象 SELECT（候选库 7 对象 + M19 当前绑定 run 表 + 800 provider 依赖：候选视图 + 主库 legacy v2 视图），
  无全局 admin/load/create/export/grant，无 root/Admin 角色；
- 所有 SQL 标识符来自本地固定白名单；拒绝自由 identifier / 越权 grant。

apply（本批禁止执行）：仅提供受控入口骨架——须 root 精确 grant 文件 SHA + 计划固定身份 + one-shot 日志 + 新用户名存在性核对；
密码永不进入 argv/stdout/证据；apply flag 本身不是授权。
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

STAGE = "APP514-RO-PLAN"
REVISION = 2
NEW_USER = "commerce_dev514_ro"  # 固定；若已存在 → 停报（PlanRefused），不自动换名/覆写
# ---- 两个不同的 host 概念（revision2 核心修正）----
ACCOUNT_HOST = (
    "172.20.0.1"  # 数据库账号 identity 的 host：FE 观察到的来源（USER()='root'@'172.20.0.1'，本机 Docker bridge）
)
NETWORK_HOSTS = (
    "127.0.0.1",
    "localhost",
    "::1",
)  # 运行时网络 endpoint：仍 loopback；绝不因 FE 桥接地址把应用连接 host 改成任意网段
HOST_OBSERVATION_SHA256 = (
    "b3fbf41999084d0aa6552da12743de736e70c9b721d7b1b20eedbc171c193ebe"  # 本轮只读实测证据 hash（host_observation.json）
)
PORT = 9030
CAND_DB = "commerce_dw_cand_g514423729791"
M19_DB = CAND_DB + "_m19v1"
M19_TABLE = "dwd_rt_rc2_0b5eedc0ffee"
LEGACY_DB = "commerce_dw"
IDENT_RE = re.compile(r"^[A-Za-z0-9_]+$")
# ---- 本地已核对象白名单（来源：capture_sql_objects 闭包 + final_metadata_probe 元数据；不含别名噪声）----
NUMERIC20_OBJECTS = (
    (CAND_DB, "dwd_fact_order"),
    (CAND_DB, "dwd_fact_order_item"),
    (CAND_DB, "dwd_fact_payment"),
    (CAND_DB, "dwd_fact_review"),
    (CAND_DB, "dim_customer"),
    (CAND_DB, "bridge_order_category"),
    (CAND_DB, "m4_v_order_scope"),
    (M19_DB, M19_TABLE),
)
REVIEW_PROVIDER_OBJECTS = (
    (CAND_DB, "m4_v_review_evidence"),
    (LEGACY_DB, "m4_v_review_evidence_v2"),
)
SELECT_OBJECTS = NUMERIC20_OBJECTS + REVIEW_PROVIDER_OBJECTS
FORBIDDEN_PRIVS = (
    "Load_priv",
    "Alter_priv",
    "Create_priv",
    "Drop_priv",
    "Grant_priv",
    "Admin_priv",
    "Node_priv",
    "Operator",
    "Export_priv",
    "Insert_priv",
    "Update_priv",
    "Delete_priv",
)
PLAN_VERSION = "app514_ro_plan@2"


class PlanRefused(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:240])
        self.code, self.detail = code, str(detail)[:160]


def _q(s: str) -> str:
    if not IDENT_RE.fullmatch(s):
        raise PlanRefused("IDENTIFIER_NOT_ALLOWED", s[:60])
    return f"`{s}`"


def select_user_name(existing: list[str] | None) -> tuple[str, str]:
    """固定新用户名 commerce_dev514_ro。若该名已存在 → PlanRefused（停报；不自动换名、不覆写）。"""
    if NEW_USER in set(existing or []):
        raise PlanRefused("NEW_USER_ALREADY_EXISTS", f"{NEW_USER} 已存在——停止，不自动覆写/换名；由 root 决定后续")
    return NEW_USER, "fixed_primary"


def _check_host(host: str) -> None:
    if host != ACCOUNT_HOST:
        raise PlanRefused(
            "HOST_NOT_ALLOWED", f"account host 须为已观测 {ACCOUNT_HOST}（FE USER() 来源）；不允许 '%' 或其它网段"
        )


def planned_statements(user: str, host: str) -> list[dict]:
    """固定顺序语句：CREATE USER（密码为待注入参数模板，不含明文）→ 逐对象 GRANT SELECT → 回读 SHOW GRANTS → 规则校验。
    每条带 sha256（对语句文本；非 SQL 的校验动作用 canonical rule 文本 hash，不为凑 hash 发无意义 SQL）；不生成任何密码。"""
    if user != NEW_USER:
        raise PlanRefused("USER_NOT_ALLOWED", f"固定 {NEW_USER}；不允许 {user[:40]!r}")
    _check_host(host)
    readback_rule = (
        "TablePrivs 须恰为 "
        + str(len(SELECT_OBJECTS))
        + " 个对象的 Select_priv："
        + ";".join(f"internal.{db}.{obj}" for db, obj in SELECT_OBJECTS)
        + "；UserIdentity 须精确 == '"
        + user
        + "'@'"
        + host
        + "'（拒绝同 username@'%' 或其它 host）"
        "；GlobalPrivs 仅 'normal: Usage_priv'；CatalogPrivs/DatabasePrivs/ResourcePrivs 为空；不保留 Password/Roles/Comment 列"
    )
    stmts = [
        {
            "seq": 1,
            "action": "CREATE_USER",
            "sql": f"CREATE USER '{user}'@'{host}' IDENTIFIED BY :password",
            "note": "密码为待注入参数模板 :password——仅 root 执行时在本机随机生成并注入，永不进入 argv/stdout/证据",
            "precondition": "新用户名不存在（inspect 回读 mysql.user user/host 仅此两列）；FE 观察来源 host 已实测为 "
            + host,
            "on_failure": "保持无凭据、不开放应用；不重放；按已执行回读修复",
        },
        {
            "seq": 2,
            "action": "GRANT_SELECT_TABLES",
            "sql": "",
            "grants": [
                {"db": db, "obj": obj, "sql": f"GRANT SELECT ON {db}.{obj} TO '{user}'@'{host}'"}
                for db, obj in SELECT_OBJECTS
            ],
            "note": "逐对象 SELECT（Doris 4.1.5 SHOW GRANTS 回显形态 internal.<db>.<obj>: Select_priv）；不授权限于库级/全局/角色；CREATE/GRANT 语法未执行验证（scope 禁止）——不得假称已验证",
            "precondition": "CREATE USER 已成功且回读存在",
            "on_failure": "不重放；按回读修复（REVOKE 不在本计划内）",
        },
        {
            "seq": 3,
            "action": "READBACK_SHOW_GRANTS",
            "sql": f"SHOW GRANTS FOR '{user}'@'{host}'",
            "note": "只保留白名单列 UserIdentity/GlobalPrivs/CatalogPrivs/DatabasePrivs/TablePrivs/ResourcePrivs；不含 Password/Roles/Comment",
            "precondition": "GRANT 全部成功",
            "on_failure": "停止；不开放应用",
        },
        {
            "seq": 4,
            "action": "VERIFY_READBACK",
            "sql": "",
            "kind": "rule_check_not_sql",
            "rule": readback_rule,
            "note": "非 SQL 校验动作：sha256 取 canonical rule 文本（不再对空串 hash）；不为凑 hash 发无意义 SQL",
        },
    ]
    for s in stmts:
        if s.get("kind") == "rule_check_not_sql":
            s["sha256"] = hashlib.sha256(("rule:" + s["rule"]).encode("utf-8")).hexdigest()
            continue
        text = s.get("sql") or ";\n".join(g["sql"] for g in s.get("grants", []))
        s["sha256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return stmts


def build_plan(
    *, existing_users: list[str] | None = None, host: str = ACCOUNT_HOST, metadata_evidence: dict | None = None
) -> dict:
    user, how = select_user_name(existing_users)  # 已存在 → PlanRefused（停报）
    stmts = planned_statements(user, host)
    plan = {
        "stage": STAGE,
        "revision": REVISION,
        "version": PLAN_VERSION,
        "generated_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "producer_session": os.environ.get("DSH_SESSION_ID"),
        "target": {
            "user": user,
            "user_selection": how,
            "account_host": host,  # 数据库账号 identity host（FE 观察到的来源）
            "network_hosts": list(NETWORK_HOSTS),  # 运行时网络 endpoint（loopback；连接 socket host 只用这些）
            "port": PORT,
            "scope": "开发机本机；连接 user 永不 root",
            "host_verified": HOST_OBSERVATION_SHA256,  # 本轮只读实测证据 hash（USER()='root'@'172.20.0.1'）
            "host_note": "revision2：原计划账号 host 127.0.0.1（plan f8647a54...）经 PRE1 实证失败——FE 看到来源 172.20.0.1（Docker bridge）；"
            "账号 identity host 改为已观测 172.20.0.1，不使用 '%' wildcard；网络 endpoint 仍 loopback；"
            "CREATE/GRANT 语法未执行验证（scope 禁止）",
            "doris_version": (metadata_evidence or {}).get("server", {}).get("version_comment"),
        },
        "predecessor_plan_sha256": "f8647a54c2997fb6262cf5f01b94a18892bbcb862f966e7512edbbe3bb49e5ca",
        "predecessor_plan_status": "superseded（账号 host 127.0.0.1 与 FE 观察来源不符；原件保留不改）",
        "privileges": {
            "select_objects": [{"db": db, "object": obj} for db, obj in SELECT_OBJECTS],
            "select_objects_count": len(SELECT_OBJECTS),
            "priv": "SELECT only（逐对象）",
            "forbidden": list(FORBIDDEN_PRIVS),
            "no_global_admin_load_create_export_grant": True,
            "no_roles": True,
            "no_db_level_all": True,
            "no_grant_all": True,
        },
        "identifier_source": "本地已核计划常量（capture_sql_objects 闭包 + final_metadata_probe 元数据）；不接受用户自由 SQL/host/db/table",
        "statements": stmts,
        "execution_rules": {
            "order": "seq 1→4，严格顺序",
            "no_blind_replay": True,
            "preconditions": "每步前提不满足即停；CREATE USER 失败保持无凭据；GRANT 失败不重放",
            "recovery": "原账号不改；不 drop 新账号回滚（失败保持无凭据、不开放应用）；只根据已执行回读修复",
            "readback_rule": stmts[3]["rule"],
            "password_policy": "仅 root 执行时本机随机生成；永不在计划/argv/stdout/证据中",
        },
        "apply_authorization_required": {
            "root_grant_file_sha256_required": True,
            "plan_sha256_must_match": True,
            "statement_sha256_must_match": True,
            "account_host_must_match": True,
            "plan_identity_pinned": True,
            "one_shot_log": True,
            "new_user_existence_check": True,
            "apply_flag_is_not_authorization": True,
            "apply_status_this_batch": "disabled（零连接）",
        },
        "not_done_this_batch": [
            "CREATE/GRANT/REVOKE/ALTER USER/ROLE 任何执行",
            "真实密码生成",
            "profile 写入",
            "服务/网络/代理变更",
        ],
    }
    # plan 身份与调用方传入的元数据（doris_version）无关：只对 version/target(去 doris_version)/privileges/statements 做 canonical hash
    target_for_hash = {k: v for k, v in plan["target"].items() if k != "doris_version"}
    body = json.dumps(
        {
            "version": plan["version"],
            "target": target_for_hash,
            "privileges": plan["privileges"],
            "statements": plan["statements"],
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    plan["plan_sha256"] = hashlib.sha256(body.encode("utf-8")).hexdigest()
    return plan


def render_sql(plan: dict) -> str:
    lines = [
        f"-- {STAGE} planned_statements v{plan['version'].split('@')[1]}（可审；不含明文密码/认证哈希；plan_sha256={plan['plan_sha256']}）",
        "-- 顺序执行；每条前提不满足即停；不盲目重放；仅 root 获批后执行；密码仅执行时本机随机注入",
        "",
    ]
    for s in plan["statements"]:
        lines.append(f"-- seq={s['seq']} action={s['action']} sha256={s['sha256']}")
        lines.append(f"-- precondition: {s.get('precondition', '')}")
        if s.get("sql"):
            lines.append(s["sql"] + ";" if not s["sql"].upper().startswith("SHOW") else s["sql"] + ";")
        for g in s.get("grants", []):
            lines.append(g["sql"] + ";")
        if s.get("rule"):
            lines.append(f"-- verify: {s['rule']}")
        lines.append("")
    return "\n".join(lines) + "\n"


def check_grant_shape(grants_rows: list[dict], *, expected_user: str, expected_host: str) -> dict:
    """回读 SHOW GRANTS 白名单列 → 校验恰为期望对象集 + **精确身份** expected_user@expected_host（拒绝同 username@'%' 或其它 host）。"""
    if len(grants_rows) != 1:
        return {"ok": False, "code": "GRANT_ROW_COUNT", "detail": str(len(grants_rows))}
    r = grants_rows[0]
    ident = str(r.get("UserIdentity", "")).strip()
    want = f"'{expected_user}'@'{expected_host}'"
    if ident.replace('"', "'") != want:
        return {"ok": False, "code": "GRANT_IDENTITY_MISMATCH", "detail": f"got={ident[:60]} want={want}"}
    for col in ("GlobalPrivs", "CatalogPrivs", "DatabasePrivs", "ResourcePrivs"):
        v = str(r.get(col, "")).strip()
        if col == "GlobalPrivs":
            if v not in ("normal: Usage_priv", "None", ""):
                return {"ok": False, "code": "GLOBAL_PRIV_NOT_ALLOWED", "detail": v[:120]}
        elif v not in ("None", ""):
            return {"ok": False, "code": f"{col.upper()}_NOT_ALLOWED", "detail": v[:120]}
    tp = str(r.get("TablePrivs", ""))
    got = sorted(set(re.findall(r"internal\.([A-Za-z0-9_]+)\.([A-Za-z0-9_]+): Select_priv", tp)))
    want = sorted(SELECT_OBJECTS)
    extra = [x for x in got if x not in want]
    missing = [x for x in want if x not in got]
    if extra or missing or "Select_priv" not in tp:
        return {"ok": False, "code": "TABLE_PRIV_SET_MISMATCH", "detail": f"extra={extra} missing={missing}"}
    for p in FORBIDDEN_PRIVS:
        if p in json.dumps(r, ensure_ascii=False):
            return {"ok": False, "code": "FORBIDDEN_PRIV_PRESENT", "detail": p}
    return {"ok": True, "code": "OK", "table_privs": got}


def inspect(*, connection_factory=None) -> dict:
    """只读元数据预检（经已批准 root 工厂；不读密码/认证串）。零写 DB。"""
    if connection_factory is None:
        from services.commerce_metric_expansion import engine as E  # noqa: WPS433 — 已批准 root 工厂（内部读配置）

        connection_factory = E.default_connection_factory
    out = {
        "stage": STAGE,
        "generated_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "objects": {},
        "accounts": {},
        "views": [],
    }
    conn = connection_factory()
    cur = conn.cursor()
    try:
        cur.execute("SELECT user, host FROM mysql.user WHERE user LIKE 'commerce_dev514_ro%'")
        out["accounts"]["existing_matches"] = [[str(a), str(b)] for a, b in cur.fetchall()]
        cur.execute("SELECT user, host FROM mysql.user ORDER BY user, host")
        out["accounts"]["all_user_host"] = [[str(a), str(b)] for a, b in cur.fetchall()]
        for db, obj in SELECT_OBJECTS:
            cur.execute(
                "SELECT TABLE_NAME, TABLE_TYPE FROM information_schema.TABLES WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s",
                (db, obj),
            )
            rows = cur.fetchall()
            out["objects"][f"{db}.{obj}"] = {"exists": bool(rows), "type": str(rows[0][1]) if rows else None}
        cur.execute(
            "SELECT TABLE_SCHEMA, TABLE_NAME, DEFINER, SECURITY_TYPE FROM information_schema.VIEWS WHERE TABLE_SCHEMA IN (%s,%s,%s)",
            (CAND_DB, M19_DB, LEGACY_DB),
        )
        out["views"] = [
            {"db": str(a), "view": str(b), "definer": str(c), "security_type": str(d)} for a, b, c, d in cur.fetchall()
        ]
        cur.execute("SELECT @@version_comment")
        out["server_version"] = str(cur.fetchall()[0][0])
        cur.execute("SELECT USER()")
        out["fe_observed_identity"] = str(cur.fetchall()[0][0])
        cur.execute("SELECT CURRENT_USER()")
        out["account_identity"] = str(cur.fetchall()[0][0])
    finally:
        conn.close()
    out["fe_observed_source_host"] = out["fe_observed_identity"].rsplit("@", 1)[-1].strip("'\"")
    out["account_host_matches_observation"] = out["fe_observed_source_host"] == ACCOUNT_HOST
    user, how = select_user_name([a for a, _ in out["accounts"]["all_user_host"]])
    out["selected_user"] = {"user": user, "how": how}
    out["objects_all_exist"] = all(v["exists"] for v in out["objects"].values())
    return out


def apply(*, plan: dict, root_grant_file: Path, one_shot_log: Path, connection_factory=None) -> dict:
    """受控执行入口（本批**无条件禁用、零连接**）：后续仅当 root grant 文件精确绑定 plan_sha256/statement sha256/account host
    且新用户存在性前提通过后才 one-shot 执行；apply flag 本身不是授权。本批版本在执行前显式拒绝。
    密码不在此处生成/接收：实际建用户需 root 另行授权的本机流程注入。"""
    raise PlanRefused(
        "APPLY_DISABLED_THIS_BATCH", "allow_activation=false；本批只交付计划与预检，不执行 CREATE/GRANT；零连接"
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="prepare_readonly_514", description="APP514 只读账号计划器 revision2（inspect/plan 零写 DB）"
    )
    ap.add_argument("command", choices=["inspect", "plan"])
    ap.add_argument("--out-dir", default=str(REPO / "docs/implementation/APP514-RO-PLAN/revision2"))
    a = ap.parse_args(argv)
    if a.command == "inspect":
        res = inspect()
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0 if res["objects_all_exist"] and res["account_host_matches_observation"] else 1
    insp = inspect()
    if not insp["account_host_matches_observation"]:
        print(
            json.dumps(
                {
                    "refused": "ACCOUNT_HOST_OBSERVATION_MISMATCH",
                    "observed": insp["fe_observed_source_host"],
                    "expected": ACCOUNT_HOST,
                }
            )
        )
        return 1
    plan = build_plan(
        existing_users=[u for u, _ in insp["accounts"]["all_user_host"]],
        metadata_evidence={"server": {"version_comment": insp["server_version"]}},
    )
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "planned_statements.sql").write_text(render_sql(plan), encoding="utf-8")
    print(
        json.dumps(
            {
                "plan_sha256": plan["plan_sha256"],
                "version": plan["version"],
                "user": plan["target"]["user"],
                "account_host": plan["target"]["account_host"],
                "select_objects": plan["privileges"]["select_objects_count"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
