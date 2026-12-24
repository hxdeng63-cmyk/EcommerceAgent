"""DV-04 可执行命令入口（新适配模块；不改已签源码）。

命令：preflight / status / publish / recover / rollback / setup。
硬语义：
- 默认只读预检；写入（publish/recover/rollback/setup）必须显式 --execute。
- 双模式：rehearsal（自有演练库 commerce_dw_dv04_rehearsal + 允许根内 state-dir）与
  production（固定命名空间：view_db=commerce_dw、state_dir=docs/implementation/D06、
  files_root=REPO——不接受 --state-dir/--view-db 覆盖）。setup 仅 rehearsal。
- 目标/活动版本/计划 hash 校验复用 dwd_rep_d04.verify_manifest_ext（G1-G10）。
- DV-04 revision4 写边界绑定：publish 的 expected-active/expected-plan-hash 与
  recover/rollback 的 expected-epoch/expected-target 全部下沉 release_ext 写入口
  （同一连接 + 同一计划 + 同命名空间操作锁校验后才写入）——CLI 不再做另一连接的预检。
- 每条 DDL 执行前经 release_ext.assert_ddl_targets_namespace 校验视图库 == view-db。
- 退出码：0 成功；2 拒绝（守卫/校验失败）；3 半切换；4 执行失败；5 未知定义。

生产写入门控说明：production publish/recover/rollback 为**已实现并经受控测试的入口**
（受控测试见 tests/etl/test_dv04_cli_production.py 与 Temp/dv_author/DV-04/revision4/
production_mode_drill.py——真实 SQL 仅落在 DV-04 自有命名空间）；对真实生产对象的执行
须 root 已审计划/执行许可，且本阶段任务明确不执行生产写入。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO / "etl"), str(REPO / "etl/dwd_rep_d04"), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import d06_release as R6  # noqa: E402
import release_ext as RX  # noqa: E402

VIEW_DB_DV04 = "commerce_dw_dv04_rehearsal"
PROD_VIEW_DB = "commerce_dw"
PROD_STATE_DIR = REPO / "docs/implementation/D06"
DEFAULT_STATE_DIR = REPO / "docs/implementation/DV-04/rehearsal"
ALLOWED_ROOTS = (REPO / "docs/implementation/DV-04", REPO / "Temp/dv_author/DV-04")
EX_OK, EX_REFUSED, EX_HALF_SWITCH, EX_FAILED, EX_UNKNOWN = 0, 2, 3, 4, 5


class GuardError(SystemExit):
    def __init__(self, msg: str):
        super().__init__(f"GUARD_REFUSED: {msg}"[:500])
        self.code = EX_REFUSED


def _resolve(root: Path) -> Path:
    return Path(root).resolve()


def assert_state_dir_scope(state_dir: str | Path) -> Path:
    """文件范围守卫：state-dir 必须落在允许根内（docs/implementation/DV-04 或 Temp/dv_author/DV-04）。"""
    sd = _resolve(state_dir)
    for root in ALLOWED_ROOTS:
        r = _resolve(root)
        if sd == r or r in sd.parents:
            return sd
    raise GuardError(f"state-dir {sd} 不在允许根 {[str(r) for r in ALLOWED_ROOTS]} 内——拒绝（文件范围外）")


def assert_view_db(view_db: str) -> str:
    if view_db != VIEW_DB_DV04:
        raise GuardError(f"view-db {view_db} != {VIEW_DB_DV04}——拒绝（禁止复用 DV-03/主库/候选库）")
    return view_db


def build_ns(state_dir: Path, view_db: str) -> RX.Namespace:
    assert_view_db(view_db)
    return RX.Namespace.rehearsal_dv04(state_dir)


def _ns_for_mode(args) -> tuple[RX.Namespace, str]:
    """按 --mode 构造命名空间。

    rehearsal：state-dir 落允许根 + view-db 固定演练库（既有守卫）。
    production：固定 RX.Namespace.production()（view_db=commerce_dw、state_dir=D06、
    files_root=REPO、backup_dir=D06/release_backups）；显式拒绝任何 --state-dir/--view-db
    对生产常量的覆盖（防路径注入把生产写引到别处）。"""
    mode = getattr(args, "mode", "rehearsal")
    if mode == "production":
        sd = _resolve(PROD_STATE_DIR)
        ns = RX.Namespace.production()
        if ns.view_db != PROD_VIEW_DB or _resolve(ns.state_dir) != sd or _resolve(ns.files_root) != _resolve(REPO):
            raise GuardError("生产命名空间常量校验失败（view_db/state_dir/files_root 与固定值不符）")
        ov_sd = getattr(args, "state_dir", None)
        ov_vb = getattr(args, "view_db", None)
        if ov_sd and _resolve(ov_sd) != sd:
            raise GuardError(f"production 模式 state-dir 固定为 {sd}（不接受覆盖为 {ov_sd}）")
        if ov_vb and ov_vb != PROD_VIEW_DB:
            raise GuardError(f"production 模式 view-db 固定为 {PROD_VIEW_DB}（不接受覆盖为 {ov_vb}）")
        return ns, PROD_VIEW_DB
    state_dir = assert_state_dir_scope(args.state_dir or DEFAULT_STATE_DIR)
    view_db = assert_view_db(args.view_db or VIEW_DB_DV04)
    return build_ns(state_dir, view_db), view_db


def _now() -> str:
    return R6.now_iso()


# 权威实现已在 release_ext（DV-04 revision4 写边界绑定）；CLI 保留同名薄委托（输出逐字节一致）。
def deterministic_plan_hash(target_db: str, dv_ext: str, view_plan: dict, m4_kb: dict) -> str:
    return RX.deterministic_plan_hash(target_db, dv_ext, view_plan, m4_kb)


def current_active_dv(ns: RX.Namespace) -> str | None:
    return RX.current_active_dv(ns)


# ---------------------------------------------------------------------------
# preflight（只读）：目标/活动版本/计划 hash/文件范围 + 计划快照
# ---------------------------------------------------------------------------


def cmd_preflight(args) -> int:
    mode = getattr(args, "mode", "rehearsal")
    from dwd_rep_d04.verify_manifest_ext import verify_manifest_ext

    if mode == "production":
        # 生产只读预检：view_db=commerce_dw，state_dir=docs/implementation/D06，files_root=REPO；不写任何生产对象
        ns, view_db = _ns_for_mode(args)
        state_dir = ns.state_dir
    else:
        state_dir = assert_state_dir_scope(args.state_dir or DEFAULT_STATE_DIR)
        view_db = assert_view_db(args.view_db or VIEW_DB_DV04)
        ns = build_ns(state_dir, view_db)
    adapter = R6.RealAdapter(REPO)
    cur = None
    try:
        cur = adapter.connect()
        v = verify_manifest_ext(REPO, args.manifest, cur_factory=lambda: cur)
        target_db, dv_ext = v.db, v.dv_ext
        if target_db == "commerce_dw" or target_db == view_db:
            raise GuardError(f"目标库 {target_db} 非法（主库/视图库不可作为发布目标）")
        old_defs = adapter.fetch_view_defs(
            cur, views=[x for x in RX.VIEWS_ALL if x != "ads_v_category_monthly_d07"], db=view_db
        )
        try:
            old_defs.update(adapter.fetch_view_defs(cur, views=["ads_v_category_monthly_d07"], db=view_db))
        except R6.ReleaseError:
            pass
        plan = RX.plan_view_defs(ns, old_defs, target_db, cur=cur)
        m4_kb = RX.m4_kb_binding_summary(dv_ext, target_db)
        plan_hash = RX.deterministic_plan_hash(target_db, dv_ext, plan, m4_kb)
        active_dv = RX.current_active_dv(ns)
        out = {
            "status": "preflight_ok",
            "mode": mode,
            "view_db": view_db,
            "target_db": target_db,
            "dv_ext": dv_ext,
            "expected_active": active_dv,
            "manifest_sha256": RX._sha_file(Path(args.manifest)),
            "ddl_plan_sha256": v.manifest.get("ddl_plan_sha256"),
            "plan_hash": plan_hash,
            "views": {k: {"class": p["class"], "sha256": p["sha256"]} for k, p in plan.items()},
            "m4_kb_binding": m4_kb,
            "state_dir": str(state_dir),
            "files_root": str(ns.files_root),
            "writes": "none",
        }
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return EX_OK
    finally:
        if cur is not None:
            adapter.close()


# ---------------------------------------------------------------------------
# publish / recover / rollback（写；需 --execute；身份校验下沉 RX 写边界）
# ---------------------------------------------------------------------------


def _require_execute(args, cmd: str) -> None:
    if not getattr(args, "execute", False):
        raise GuardError(f"{cmd} 为写入命令，须显式 --execute（默认只读预检）")


def cmd_publish(args) -> int:
    _require_execute(args, "publish")
    ns, _ = _ns_for_mode(args)
    # 强制要求预期 active 与完整计划 hash（缺失即拒）；比对发生在 RX 写边界
    # （同一连接 + 同一将执行计划 + 操作锁），CLI 不再另行连接预检（消除双连接 TOCTOU）。
    if not getattr(args, "expected_active", None):
        raise GuardError("publish 必须提供 --expected-active（预期当前 active data_version）")
    if not getattr(args, "expected_plan_hash", None):
        raise GuardError("publish 必须提供 --expected-plan-hash（由 preflight 产出的确定性计划 hash）")
    result = RX.cmd_publish(
        ns,
        args.manifest,
        fail_after=args.fail_after,
        expected_active=args.expected_active,
        expected_plan_hash=args.expected_plan_hash,
    )
    print(json.dumps(result, ensure_ascii=False, default=str, indent=1))
    return EX_OK


def cmd_recover(args) -> int:
    _require_execute(args, "recover")
    ns, _ = _ns_for_mode(args)
    if getattr(args, "expected_epoch", None) is None:
        raise GuardError("recover 必须提供 --expected-epoch（status 读取的当前 journal epoch——防过期/错位恢复）")
    if not getattr(args, "expected_target", None):
        raise GuardError("recover 必须提供 --expected-target（journal 记录的目标物理库——防错 namespace 恢复）")
    result = RX.cmd_recover(
        ns,
        retry_failed=args.retry_failed,
        expected_epoch=int(args.expected_epoch),
        expected_target=args.expected_target,
    )
    print(json.dumps(result, ensure_ascii=False, default=str, indent=1))
    return EX_OK


def cmd_rollback(args) -> int:
    _require_execute(args, "rollback")
    ns, _ = _ns_for_mode(args)
    if getattr(args, "expected_epoch", None) is None:
        raise GuardError("rollback 必须提供 --expected-epoch（status 读取的当前 journal epoch——防过期 ABA 回退）")
    if not getattr(args, "expected_target", None):
        raise GuardError("rollback 必须提供 --expected-target（journal 记录的目标物理库——防错 namespace 回退）")
    result = RX.cmd_rollback(ns, expected_epoch=int(args.expected_epoch), expected_target=args.expected_target)
    print(json.dumps(result, ensure_ascii=False, default=str, indent=1))
    return EX_OK


def cmd_status(args) -> int:
    ns, view_db = _ns_for_mode(args)
    gate = RX.gate_read(ns)
    pointer = RX.read_json(ns.pointer_path())
    journal = RX.read_json(ns.journal_path())
    st = {
        "mode": getattr(args, "mode", "rehearsal"),
        "gate": (gate or {}).get("gate_state"),
        "gate_reason": (gate or {}).get("reason"),
        "journal_state": (journal or {}).get("state"),
        "journal_epoch": (journal or {}).get("epoch"),
        "journal_target": (journal or {}).get("target"),
        "journal_mode": (journal or {}).get("mode"),
        "pointer_physical_db": (pointer or {}).get("physical_db"),
        "pointer_data_version": ((pointer or {}).get("active_data_version") or "")[:16] or None,
        "m4_kb_binding": (journal or {}).get("m4_kb_binding"),
        "steps_done": [s.get("step") for s in (journal or {}).get("steps_done", [])],
        "state_dir": str(ns.state_dir),
        "view_db": view_db,
        "writes": "none",
    }
    print(json.dumps(st, ensure_ascii=False, indent=1))
    return EX_OK


# ---------------------------------------------------------------------------
# setup（写；需 --execute）：建 commerce_dw_dv04_rehearsal + 9 视图（指向旧 active）
# ---------------------------------------------------------------------------

SETUP_VIEWS = (
    list(RX.VIEWS_REWRITE_DIRECT) + list(RX.VIEWS_REWRITE_M4) + list(RX.VIEWS_FOLLOW) + list(RX.VIEWS_REGENERATE_D07)
)


def cmd_setup(args) -> int:
    _require_execute(args, "setup")
    if getattr(args, "mode", "rehearsal") == "production":
        raise GuardError("setup 仅限自有演练库（production 无 setup——生产视图已存在，禁止建库脚本触碰生产）")
    state_dir = assert_state_dir_scope(args.state_dir or DEFAULT_STATE_DIR)
    view_db = assert_view_db(args.view_db or VIEW_DB_DV04)
    adapter = R6.RealAdapter(REPO)
    cur = adapter.connect()
    created = []
    try:
        cur.execute("SHOW DATABASES")
        dbs = {r[0] for r in cur.fetchall()}
        if view_db in dbs:
            cur.execute(f"SHOW FULL TABLES FROM `{view_db}`")
            existing = cur.fetchall()
            if existing:
                raise GuardError(f"演练库 {view_db} 已存在且非空（{len(existing)} 对象）——禁止复用/覆盖")
        # 建库（限定库名；解析目标=view_db）
        cur.execute(f"CREATE DATABASE `{view_db}`")
        created.append(view_db)
        # 复制 9 视图（从 commerce_dw 读旧 active 定义，重限定视图库到 view_db）
        for v in SETUP_VIEWS:
            cur.execute(f"SHOW CREATE VIEW `commerce_dw`.`{v}`")
            row = cur.fetchone()
            text = row[1] if row and len(row) > 1 else None
            if not text:
                raise GuardError(f"主库缺视图 {v}——无法复制")
            ddl = RX.retarget_view_ddl(build_ns(state_dir, view_db), text, v)
            RX.assert_ddl_targets_namespace(build_ns(state_dir, view_db), ddl, v)  # DDL 目标库守卫
            cur.execute(ddl)
            created.append(v)
        # 所有权标记
        state_dir.mkdir(parents=True, exist_ok=True)
        own = {
            "db": view_db,
            "stage": "DV-04",
            "created_at": _now(),
            "created_views": {v: None for v in SETUP_VIEWS},
            "note": "本阶段所有权标记；仅 DV-04 可写",
        }
        RX.R6.atomic_write_json(state_dir / "OWNERSHIP.json", own)
        print(json.dumps({"status": "setup_ok", "db": view_db, "created": created}, ensure_ascii=False, indent=1))
        return EX_OK
    finally:
        adapter.close()


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="dv04_cli", description="DV-04 发布/回退 CLI（默认只读预检，写入需 --execute）")
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="{preflight,status,publish,recover,rollback,setup}")

    p_pre = sub.add_parser("preflight", help="只读预检：目标/活动版本/计划hash/文件范围 + 计划快照")
    p_pre.add_argument("--manifest", required=True)
    p_pre.add_argument("--state-dir", default=None)
    p_pre.add_argument("--view-db", default=None)
    p_pre.add_argument(
        "--mode",
        default="rehearsal",
        choices=["rehearsal", "production"],
        help="rehearsal=演练命名空间；production=生产只读预检（不写生产）",
    )

    p_st = sub.add_parser("status", help="只读状态（rehearsal/production）")
    p_st.add_argument("--state-dir", default=None)
    p_st.add_argument("--view-db", default=None)
    p_st.add_argument(
        "--mode",
        default="rehearsal",
        choices=["rehearsal", "production"],
        help="production=读 docs/implementation/D06 生产状态（只读）",
    )

    p_pub = sub.add_parser(
        "publish", help="发布（需 --execute + --expected-active + --expected-plan-hash；校验绑定写边界）"
    )
    p_pub.add_argument("--manifest", required=True)
    p_pub.add_argument("--state-dir", default=None)
    p_pub.add_argument("--view-db", default=None)
    p_pub.add_argument("--execute", action="store_true")
    p_pub.add_argument("--fail-after", default=None)
    p_pub.add_argument("--expected-active", default=None, help="预期当前 active data_version（写边界实查比对）")
    p_pub.add_argument("--expected-plan-hash", default=None, help="preflight 产出的确定性计划 hash（写边界实查比对）")
    p_pub.add_argument("--mode", default="rehearsal", choices=["rehearsal", "production"])

    p_rec = sub.add_parser("recover", help="恢复（需 --execute + --expected-epoch + --expected-target）")
    p_rec.add_argument("--state-dir", default=None)
    p_rec.add_argument("--view-db", default=None)
    p_rec.add_argument("--execute", action="store_true")
    p_rec.add_argument("--retry-failed", action="store_true")
    p_rec.add_argument("--expected-epoch", type=int, default=None, help="status 读取的 journal epoch（防过期恢复）")
    p_rec.add_argument("--expected-target", default=None, help="journal 记录的目标物理库（防错 namespace 恢复）")
    p_rec.add_argument("--mode", default="rehearsal", choices=["rehearsal", "production"])

    p_rb = sub.add_parser("rollback", help="回退（需 --execute + --expected-epoch + --expected-target）")
    p_rb.add_argument("--state-dir", default=None)
    p_rb.add_argument("--view-db", default=None)
    p_rb.add_argument("--execute", action="store_true")
    p_rb.add_argument("--expected-epoch", type=int, default=None, help="status 读取的 journal epoch（防过期 ABA 回退）")
    p_rb.add_argument("--expected-target", default=None, help="journal 记录的目标物理库（防错 namespace 回退）")
    p_rb.add_argument("--mode", default="rehearsal", choices=["rehearsal", "production"])

    p_set = sub.add_parser("setup", help="建演练库+9 视图（需 --execute；仅 rehearsal）")
    p_set.add_argument("--state-dir", default=None)
    p_set.add_argument("--view-db", default=None)
    p_set.add_argument("--execute", action="store_true")
    p_set.add_argument("--mode", default="rehearsal", choices=["rehearsal", "production"])

    args = ap.parse_args(argv)
    try:
        if args.cmd == "preflight":
            return cmd_preflight(args)
        if args.cmd == "status":
            return cmd_status(args)
        if args.cmd == "publish":
            return cmd_publish(args)
        if args.cmd == "recover":
            return cmd_recover(args)
        if args.cmd == "rollback":
            return cmd_rollback(args)
        if args.cmd == "setup":
            return cmd_setup(args)
        return EX_REFUSED
    except GuardError as e:
        print(json.dumps({"status": "guard_refused", "error": str(e)}, ensure_ascii=False))
        return EX_REFUSED
    except RX.ReleaseExtError as e:
        print(json.dumps({"status": "fail_closed", "error": str(e), "note": "需 recover 收敛"}, ensure_ascii=False))
        return EX_FAILED
    except SystemExit as e:
        print(json.dumps({"status": "refused", "error": str(e)}, ensure_ascii=False))
        return EX_REFUSED


if __name__ == "__main__":
    sys.exit(main())
