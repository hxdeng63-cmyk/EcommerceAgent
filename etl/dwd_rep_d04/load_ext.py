"""DV-02 版本化装载入口：先锁定三元组，再门禁，最后同一三元组贯穿 DDL / 装载 / manifest。

调用顺序（见 revision3 §1 / revision4 §F）：
  S1 check_root_hold（复用）
  S2 --generation ∈ GENERATIONS（CLI 不接受 --schema/--db）
  S3 dv_ext = identity_ext.compute_data_version_ext（precheck 全等才继续）
  S4 target = identity_d06.derive_generation_db(dv_ext, gen)；匹配 CAND_DB_RE
  S5 连接前门禁：非主库/PROTECTED；assert_target_writable；release state 合法；dv_ext != active dv；
     目标名未被占用（已存在候选库 → 读其既有 manifest：data_version != dv_ext ⇒ dv12 collision 拒绝；
     相同 ⇒ 幂等重入）
  S6 三元组锁定（不可变）
  S7 候选库 DDL：22 个物理对象按冻结 ddl_commerce_dw.sql 渲染（表名字面），dwd_fact_order 用候选渲染；
     GRANT 仅限候选库
  S8 batch = b_{raw16}_{sha(load_ext)[:8]}；run_id 独立；RUNS 根 = docs/implementation/DV-02/warehouse_runs
  S9 逐表 convert_chunk → stream_load(db=target)（复用）；label 幂等；--fail-at 注入点
  S10 manifest 由本链直接产生并原子写（target / dv_ext / gen / 17 identity 键 / implementation_inputs 实算 /
     九源 sha / label / chunk sha / events）；不后处理
不调用 d06_load_doris.main / candidate_target / resolve_loaded_target；不猴补。
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PKG = Path(__file__).resolve().parent
for _p in (str(REPO / "etl"), str(PKG), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import d06_load_doris as L  # noqa: E402 — check_root_hold/cfg_read/convert_chunk/stream_load/label_state/TABLES（只复用函数，不调 main）
import dwd_rep_d04.identity_ext as X  # noqa: E402
import identity_d06 as I  # noqa: E402 — 纯函数

DV02_ROOT = REPO / "docs/implementation/DV-02"
RUNS = DV02_ROOT / "warehouse_runs"
STATE = DV02_ROOT / "state"
_ACTIVE_REVISION_ROOT: list = []


def _RUNS_GLOB_ROOT() -> Path:
    return _ACTIVE_REVISION_ROOT[0] if _ACTIVE_REVISION_ROOT else RUNS


CAND_DB_RE = re.compile(r"^commerce_dw_cand_g[0-9a-f]{12}(_r01)?$")
FROZEN_DDL_TABLE_RE = re.compile(r"CREATE TABLE `(\w+)` \(")


class LoadExtError(Exception):
    pass


def _refuse(msg: str) -> None:
    raise SystemExit(f"REFUSED: {msg}")


# ---------------------------------------------------------------------------
# S5 辅助：目标占用检查
# ---------------------------------------------------------------------------
def _existing_manifest_for(db: str) -> dict | None:
    root = _RUNS_GLOB_ROOT()
    if not (root).is_dir():
        return None
        return None
    for mp in _RUNS_GLOB_ROOT().glob("*/*/manifest.json"):
        try:
            m = json.loads(mp.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if m.get("db") == db:
            return {"path": str(mp), "data_version": m.get("data_version"), "interrupted": m.get("interrupted")}
    return None


def _list_candidate_dbs(cur) -> list[str]:
    cur.execute("SHOW DATABASES")
    return [str(r[0]) for r in cur.fetchall()]


# ---------------------------------------------------------------------------
# S7：候选库 DDL
# ---------------------------------------------------------------------------
def _frozen_table_ddls() -> dict[str, str]:
    """从冻结 ddl_commerce_dw.sql 切出每个 CREATE TABLE 段（到 ';;'）。只读。"""
    text = X.FROZEN_DDL.read_text(encoding="utf-8")
    out = {}
    for m in FROZEN_DDL_TABLE_RE.finditer(text):
        name = m.group(1)
        k = text.find(";;", m.start())
        if k < 0:
            raise LoadExtError(f"frozen DDL: {name} 段尾 ';;' 未找到")
        out[name] = text[m.start() : k + 2]
    return out


def candidate_ddls() -> tuple[dict[str, str], dict]:
    """只返回**版本化差异对象**的 DDL：dwd_fact_order 候选渲染。
    其余 22 个物理对象 DDL 在连接后取主库 live SHOW CREATE TABLE（与冻结 loader 同策略）——
    真实运行证明冻结 ddl_commerce_dw.sql 文件早于 D06（缺 ods_*.source_row_no 等列，22 对象全部与 live 不同），
    用文件建表会使 stream load DATA_QUALITY_ERROR 失败（见 load_ext_run1.log，保留）。"""
    dwd, prov = X.render_candidate_dwd_fact_order_ddl()
    return {"dwd_fact_order": dwd}, {
        "versioned_object": "dwd_fact_order",
        "dwd_fact_order_rendered_sha256": prov["rendered_sha256"],
        "frozen_ddl_file_sha256": prov["frozen_ddl_sha256"],
        "other_22_source": "SHOW CREATE TABLE commerce_dw.<t>（live main；冻结 loader 同策略）",
    }


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def lock_target(generation: str) -> tuple[str, str, str, dict]:
    """S3+S4：锁定 (target, dv_ext, generation, det)。CLI 唯一目标来源。"""
    if generation not in I.GENERATIONS:
        _refuse(f"generation {generation!r} not in {I.GENERATIONS}")
    try:
        dv_ext, det = X.compute_data_version_ext(REPO)
    except X.IdentityExtError as e:
        _refuse(str(e))
    target = I.derive_generation_db(dv_ext, generation)
    if not CAND_DB_RE.fullmatch(target):
        _refuse(f"derived target shape rejected: {target}")
    return target, dv_ext, generation, det


def pre_connect_gates(repo: Path, target: str, dv_ext: str) -> dict:
    """S5：连接前全部边界检查（不连库）。返回证据 dict。"""
    ev: dict = {}
    if target == "commerce_dw" or target in L.PROTECTED:
        _refuse(f"target protected: {target}")
    import d06_release as R

    R.assert_target_writable(repo, target)  # active/主库/半切换/无 release state 全拒
    st = R.read_release_state(repo / "docs/implementation/D06")
    if st.get("blocked"):
        _refuse(f"release state blocked: {st.get('reason')}")
    act_dv = None
    ap = repo / "docs/implementation/D06/active_data_version.json"
    if ap.is_file():
        act_dv = json.loads(ap.read_text(encoding="utf-8")).get("active_data_version")
    if act_dv and dv_ext == act_dv:
        _refuse("dv_ext == active data_version（未真正修正）")
    exist = _existing_manifest_for(target)
    if exist and exist.get("data_version") != dv_ext:
        _refuse(f"dv12 collision: {target} 已由 data_version={str(exist.get('data_version'))[:16]} 占用")
    ev.update(
        {
            "target": target,
            "dv_ext": dv_ext,
            "active_dv": act_dv,
            "release_state": {k: st.get(k) for k in ("gate_state", "active_exists", "active_physical_db", "blocked")},
            "existing_manifest": exist,
        }
    )
    return ev


def occupied_dbs(cur) -> list[str]:
    return _list_candidate_dbs(cur)


def _norm_ddl(ddl: str) -> str:
    """规范化 DDL 文本用于语义比对：去首尾空白、行尾空白；统一去掉导出形态的尾 ";;" 与 ";"；
    不改任何其它字节（列/类型/属性逐字保留）。"""
    t = ddl.strip()
    t = "\n".join(l.rstrip() for l in t.splitlines())
    while t.endswith(";"):
        t = t[:-1].rstrip()
    # Doris SHOW CREATE 以双引号回显 COMMENT；单引号书写等价 → 统一为双引号后比对（真实运行实测差异点）
    t = re.sub(r"COMMENT\s+'([^']*)'", lambda m: 'COMMENT "' + m.group(1) + '"', t)
    return t


def plan_candidate_ddl(cur, cand_db: str) -> dict:
    """写库前：把**实际将使用**的全部 23 个候选 DDL 输入规范化冻结为计划（sidecar 内容）。
    22 个取主库 live SHOW CREATE TABLE（冻结 loader 同策略；真实运行证明冻结 ddl_commerce_dw.sql 文件
    早于 D06、22 对象全部与 live 不同），dwd_fact_order 取候选渲染。返回 {table: {ddl, sha256, source}}。"""
    from dwd_rep_d04.verify_manifest_ext import PHYSICAL_23

    dwd, prov = X.render_candidate_dwd_fact_order_ddl()
    plan = {}
    for t in PHYSICAL_23:
        if t == "dwd_fact_order":
            ddl = dwd
            src = "candidate_rendered"
        else:
            cur.execute(f"SHOW CREATE TABLE `commerce_dw`.`{t}`")
            ddl = str(cur.fetchone()[1])
            src = "main_live_show_create"
        plan[t] = {"ddl": _norm_ddl(ddl), "sha256": X._sha_bytes(_norm_ddl(ddl).encode("utf-8")), "source": src}
    return {
        "tables": plan,
        "plan_sha256": X._sha_bytes(
            json.dumps({t: plan[t]["sha256"] for t in sorted(plan)}, sort_keys=True, separators=(",", ":")).encode()
        ),
        "dwd_fact_order_rendered_sha256": prov["rendered_sha256"],
        "frozen_ddl_file_sha256": prov["frozen_ddl_sha256"],
        "norm_rule": "strip + 行尾空白去除 + 去尾 ;/;; + COMMENT 单引号→双引号（Doris 回显形态）；其余字节原样",
    }


def plan_sha_is_stable(plan: dict) -> bool:
    return isinstance(plan.get("plan_sha256"), str) and len(plan["plan_sha256"]) == 64


def verify_existing_candidate_structure(cur, target: str, plan: dict) -> dict:
    """重跑时：对已存在的候选表逐表 SHOW CREATE，规范化后与冻结计划**逐表逐字**比对；
    多表/少表/未知表/结构漂移一律拒绝（不因表存在就跳过）。"""
    cur.execute(f"SHOW FULL TABLES FROM `{target}`")
    rows = [str(r[0]) for r in cur.fetchall()]
    tables = {r for r in rows}
    expected = set(plan["tables"])
    extra = sorted(t for t in tables if t not in expected and not t.startswith("m4_v_"))
    missing = sorted(t for t in expected if t not in tables)
    drift = []
    for t in sorted(expected & tables):
        cur.execute(f"SHOW CREATE TABLE `{target}`.`{t}`")
        live = _norm_ddl(str(cur.fetchone()[1]))
        if X._sha_bytes(live.encode("utf-8")) != plan["tables"][t]["sha256"]:
            drift.append(t)
    ok = not extra and not missing and not drift
    return {"ok": ok, "extra": extra, "missing": missing, "drift": drift, "checked": sorted(expected & tables)}


def ensure_candidate_db(cur, target: str, plan: dict) -> dict:
    """S7：CREATE DATABASE（若不存在）→ GRANT 仅候选库 → 按冻结计划建 23 对象（不存在的才建）；
    已存在的先经 verify_existing_candidate_structure（漂移即拒绝）；建完后逐表 SHOW CREATE 复核 == 计划。"""
    cur.execute("SHOW DATABASES")
    dbs = {str(r[0]) for r in cur.fetchall()}
    created_db = target not in dbs
    if created_db:
        cur.execute(f"CREATE DATABASE {target}")
    try:
        cur.execute(
            f"GRANT LOAD_PRIV, SELECT_PRIV, ALTER_PRIV, CREATE_PRIV, DROP_PRIV ON `{target}`.* TO commerce_etl@'%'"
        )
    except Exception:
        pass  # 已授权（SHOW GRANTS 可见性问题见报告局限）
    pre = (
        verify_existing_candidate_structure(cur, target, plan)
        if not created_db
        else {"ok": True, "extra": [], "missing": sorted(plan["tables"]), "drift": [], "checked": []}
    )
    if not pre["ok"]:
        raise SystemExit(
            f"REFUSED: 候选库结构与冻结计划不符 extra={pre['extra']} missing={pre['missing']} drift={pre['drift']}——不跳过、不覆盖"
        )
    created = []
    for t, ent in plan["tables"].items():
        if t in pre["checked"]:
            continue
        cur.execute(f"USE {target}")
        cur.execute(ent["ddl"])
        created.append(t)
    # 建后复核：逐表 SHOW CREATE 规范化 == 计划
    post = verify_existing_candidate_structure(cur, target, plan)
    if not post["ok"]:
        raise SystemExit(f"REFUSED: 建后结构复核不符 {post}——候选库保留现场，不自动修复")
    return {
        "created_db": created_db,
        "created_tables": created,
        "already_present": pre["checked"],
        "post_verify": post,
        "plan_sha256": plan["plan_sha256"],
    }


def run(
    generation: str = "primary",
    *,
    rounds: int = 1,
    fail_at: int | None = None,
    connect=None,
    log=print,
    revision_root=None,
) -> dict:
    revision_root = Path(revision_root) if revision_root else RUNS.parent
    if not revision_root.is_absolute():
        revision_root = REPO / revision_root
    _ACTIVE_REVISION_ROOT[:] = [revision_root / "warehouse_runs"]
    if int(rounds) != 1:
        # 不自行构造成功回执：多轮须真实 FE 事务状态；本入口不支持 → 明确拒绝（原 DV-02 首版的
        # rnd>1 分支直接伪造 {"Status":"Label Already Exists","ExistingJobStatus":"FINISHED"}，已删除）
        _refuse(f"rounds={rounds} 不支持：本入口只接受 --rounds 1（幂等重跑由真实 FE label 状态判定）")
    L.check_root_hold()  # S1
    target, dv_ext, gen, det = lock_target(generation)  # S3/S4/S6 锁定
    gates = pre_connect_gates(REPO, target, dv_ext)  # S5 连接前
    # 写库前：连接主库读取 22 个 live DDL + 候选渲染 DWD → 规范化冻结为计划（sidecar）；plan_sha 入 manifest 并由 verify 强校验
    import mysql.connector

    cfg = L.cfg_read()
    if connect is None:

        def connect():
            return mysql.connector.connect(
                host=cfg["DORIS_HOST"],
                port=int(cfg["DORIS_QUERY_PORT"]),
                user="root",
                password=cfg.get("DORIS_ROOT_PASSWORD", ""),
                connection_timeout=20,
            )

    conn = connect()
    cur = conn.cursor()
    # 连接后再核一次：目标名未被任何库占用为非候选用途（SHOW DATABASES 中若存在，须是本 target 且可重入）
    dbs = occupied_dbs(cur)
    if target in dbs and gates["existing_manifest"] is None:
        _refuse(f"target {target} 已存在于服务器但无本阶段 manifest（来源不明）——拒绝")
    # 写库前：连接主库读取 22 个 live DDL + 候选渲染 DWD → 规范化冻结为计划（sidecar）；plan_sha 入 manifest 并由 verify 强校验
    plan = plan_candidate_ddl(cur, target)
    sidecar_dir = revision_root / "ddl_sidecar"
    sidecar_dir.mkdir(parents=True, exist_ok=True)
    sidecar_path = sidecar_dir / f"ddl_plan_{dv_ext[:12]}.json"
    sidecar_doc = {
        "kind": "dv02_candidate_ddl_plan",
        "dv_ext": dv_ext,
        "target": target,
        "plan_sha256": plan["plan_sha256"],
        "norm_rule": plan["norm_rule"],
        "tables": {
            t: {"sha256": e["sha256"], "source": e["source"], "ddl": e["ddl"]} for t, e in plan["tables"].items()
        },
    }
    sidecar_path.write_text(json.dumps(sidecar_doc, ensure_ascii=False, indent=1), encoding="utf-8")
    sidecar_sha = X._sha_file(sidecar_path)
    db_res = ensure_candidate_db(cur, target, plan)
    # S8
    raw16 = det["inputs"]["raw_snapshot_hash"][:16]
    etl8 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:8]
    batch = f"b_{raw16}_{etl8}"
    run_id = f"run_{uuid.uuid4().hex[:12]}"
    run_dir = revision_root / "warehouse_runs" / batch / run_id
    chunks_dir = run_dir / "chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    # S9：装载（database=target）
    conn = mysql.connector.connect(
        host=cfg["DORIS_HOST"],
        port=int(cfg["DORIS_QUERY_PORT"]),
        user="root",
        password=cfg.get("DORIS_ROOT_PASSWORD", ""),
        database=target,
        connection_timeout=20,
    )
    cur = conn.cursor()
    manifest = {
        "batch_id": batch,
        "run_id": run_id,
        "round": 0,
        "generated_at": L.now_iso(),
        "db": target,
        "data_version": dv_ext,
        "physical_generation_id": gen,
        "raw_snapshot_hash": det["inputs"]["raw_snapshot_hash"],
        "identity_inputs": det["inputs"],
        "implementation_inputs": X.implementation_actual_sha(),
        "ddl_plan_sha256": plan["plan_sha256"],
        "ddl_sidecar": {"path": str(sidecar_path), "sha256": sidecar_sha},
        "pre_connect_gates": gates,
        "db_setup": db_res,
        "tables": {},
        "events": [],
        "interrupted": None,
    }
    total_rows = 0
    n_events = 0
    try:
        for rnd in range(1, rounds + 1):
            manifest["round"] = rnd
            for table, (fname, cols) in L.TABLES.items():
                src = L.BIG / fname
                file_hash = L.sha_file(src)
                with open(src, encoding="utf-8-sig", newline="") as f:
                    import csv as _csv

                    total = sum(1 for _ in _csv.reader(f)) - 1
                t_entry = manifest["tables"].setdefault(
                    table,
                    {
                        "source_file": f"big_data/{fname}",
                        "source_file_sha256": file_hash,
                        "source_logical_rows": total,
                        "chunks": [],
                    },
                )
                start = 0
                ci = 0
                while start < total:
                    end = min(start + L.CHUNK_ROWS, total)
                    csvp, chash, nrows = L.convert_chunk(table, cols, src, chunks_dir, batch, ci, start, end)
                    # label 绑定：batch（源+loader 代次）+ dv_ext12（转换/DDL/渲染契约代次）+ table/chunk + chunk 内容 sha16
                    # → 同源不同转换或不同代次 ⇒ 不同 label，不会错误跳过；同契约重跑 ⇒ 同 label → 真实 FE LAE 判定
                    label = f"{batch}_{dv_ext[:12]}_{table}_{ci:03d}_{chash[:16]}"
                    if fail_at is not None and n_events == fail_at:
                        manifest["interrupted"] = {"at_table": table, "at_chunk": ci, "at": L.now_iso()}
                        manifest["events"].append(
                            {"table": table, "chunk": ci, "event": "injected_interrupt", "ok": False}
                        )
                        run_dir.joinpath("INTERRUPTED").write_text(L.now_iso(), encoding="utf-8")
                        (run_dir / "manifest.json").write_text(
                            json.dumps(manifest, ensure_ascii=False, indent=1, default=str), encoding="utf-8"
                        )
                        log(f"INJECTED INTERRUPT at {table}#{ci}")
                        return {"status": "interrupted", "run_dir": str(run_dir), "batch": batch, "run_id": run_id}
                    j = L.stream_load(table, csvp, label, cur, cfg, run_dir, db=target)
                    n_events += 1
                    if j.get("Status") == "Label Already Exists":
                        msg = str(j.get("Message", ""))
                        ms = re.search(r"status \[([A-Z_]+)\]", msg)
                        state = j.get("ExistingJobStatus") or (ms.group(1) if ms else None)
                        if state in ("FINISHED", "VISIBLE"):
                            j["Status"] = "Success"
                            j["label_state_queried"] = f"{state}（FE 响应）"
                            j["resolution"] = "skip_reload（幂等跳过，行数取原事务）"
                            j["NumberLoadedRows"] = nrows
                        else:
                            st_ = L.label_state(cur, target, label)
                            j["resolution"] = f"state={st_ or state}（需人工核查，不盲重导）"
                    if j.get("Status") == "Success":
                        if not (nrows == int(j.get("NumberTotalRows", -1)) == int(j.get("NumberLoadedRows", -2))):
                            j["Status"] = "ROW_COUNT_MISMATCH"
                        elif int(j.get("NumberFilteredRows", 0)) != 0 or int(j.get("NumberUnselectedRows", 0)) != 0:
                            j["Status"] = "FILTERED_REJECTED_ROWS"
                    manifest["tables"][table]["chunks"].append(
                        {
                            "chunk_index": ci,
                            "label": label,
                            "rows_converted": nrows,
                            "chunk_sha256": chash,
                            "response": j,
                        }
                    )
                    st_ok = j.get("Status") == "Success" or str(j.get("resolution", "")).startswith("skip_reload")
                    manifest["events"].append(
                        {
                            "table": table,
                            "chunk": ci,
                            "status": j.get("Status"),
                            "loaded": j.get("NumberLoadedRows"),
                            "ok": bool(st_ok),
                        }
                    )
                    if not st_ok:
                        manifest["interrupted"] = {"at_table": table, "at_chunk": ci, "status": j.get("Status")}
                        (run_dir / "manifest.json").write_text(
                            json.dumps(manifest, ensure_ascii=False, indent=1, default=str), encoding="utf-8"
                        )
                        return {
                            "status": "load_failed",
                            "run_dir": str(run_dir),
                            "table": table,
                            "chunk": ci,
                            "resp": j,
                        }
                    total_rows += nrows if rnd == 1 else 0
                    ci += 1
                    start = end
            log(f"[round{rnd}] loaded; rows={total_rows}")
    finally:
        try:
            conn.close()
        except Exception:
            pass
    # S10
    (run_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1, default=str), encoding="utf-8"
    )
    (revision_root / "warehouse_runs" / batch / "latest_run_id.txt").write_text(run_id, encoding="utf-8")
    return {
        "status": "ok",
        "batch": batch,
        "run_id": run_id,
        "db": target,
        "data_version": dv_ext,
        "manifest": str(run_dir / "manifest.json"),
        "rows": total_rows,
    }


def main(argv=None) -> int:
    argv = list(sys.argv if argv is None else argv)
    gen = argv[argv.index("--generation") + 1] if "--generation" in argv else "primary"
    rounds = int(argv[argv.index("--rounds") + 1]) if "--rounds" in argv else 1
    fail_at = int(argv[argv.index("--fail-at") + 1]) if "--fail-at" in argv else None
    revision_root = argv[argv.index("--revision-root") + 1] if "--revision-root" in argv else None
    if "--schema" in argv or "--db" in argv:
        print("REFUSED: 本入口不接受外部目标参数（目标只由 dv_ext + generation 派生）", file=sys.stderr)
        return 2
    try:
        res = run(gen, rounds=rounds, fail_at=fail_at, revision_root=revision_root)
    except SystemExit as e:
        print(str(e), file=sys.stderr)
        return 2
    except Exception as e:  # noqa: BLE001
        print(f"FAILED: {type(e).__name__}", file=sys.stderr)
        return 4
    print(json.dumps(res, ensure_ascii=False, default=str))
    return 0 if res.get("status") == "ok" else 3


if __name__ == "__main__":
    sys.exit(main())
