"""DV-03 新协调器：扩展版本发布/回退的隔离演练（rehearsal 命名空间；不触碰生产状态）。

复用（仅底层纯函数 / 原子文件写入 / RealAdapter 运维连接）——etl/d06_release.py：
  atomic_write_json / now_iso / _h / _def_body / rewrite_def_to_cand / make_switch_ddl / parse_view_deps /
  RealAdapter（connect/close/fetch_view_defs(views=显式)/execute_ddl）
不复用（绑定旧身份/五视图/内部开门时序）：run_publish / run_recover / run_rollback / apply_switch /
  converge_closed / restore_from_journal / build_journal / plan_new_defs / _classify / bind_manifest；不猴补。

对象清单（全部显式）：
  A 视图（主库 commerce_dw 内，演练时映射到演练库）：
     rewrite 类（定义中物理对象引用 → 目标库）：dws_sales_monthly / dws_logistics_monthly / v_order_logistics /
        ads_v_category_ranking / m4_v_order_scope / m4_v_category_member / m4_v_review_evidence（主库元数据表引用保留）
     follow 类（传递，不改定义）：ads_v_sales_overview
     regenerate 类（引用稳定视图，按模板重渲染）：ads_v_category_monthly_d07
  B 派生注册表/状态文件（文件对象，演练时映射到演练状态目录）：
     knowledge/generated/m4/m4_schema_registry.json、d07/d07_schema_registry.json、d07/d07_metrics_registry.json、
     commerce_m5/kb_manifest.json、m4/release/corpus_pointer.json、m4/release/index_pointer.json、commerce_m5/release/gate.json
  C 门/指针：release_gate.json / active_data_version.json（演练目录内）

状态机（每步成功后持久 journal，原子写；epoch 单调，不复制旧 epoch → 无 ABA）：
  gate closed → journal(old bytes 备份 + plan) → 切 A（依赖序：rewrite 直接 4 → M4 3 → d07 regenerate）→
  写 B 新版 → 门仍关：核验所有绑定 + 真实查询 → pointer → journal released → gate open → 门开后业务入口复验。
  任一步失败 → 按 journal 备份旧字节恢复（分类 old/new/unknown；unknown 拒覆盖）→ gate closed → 回退核验 → open。
恢复：进程重启后从 journal 续（steps_done 已做的步骤不重做；按 live 分类判定前进或回退）。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO / "etl"), str(REPO / "etl/dwd_rep_d04"), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import d06_release as R6  # noqa: E402 — 只用底层纯函数与 RealAdapter

# ---------------------------------------------------------------------------
# 对象清单
# ---------------------------------------------------------------------------
VIEWS_REWRITE_DIRECT = ("dws_sales_monthly", "dws_logistics_monthly", "v_order_logistics", "ads_v_category_ranking")
VIEWS_REWRITE_M4 = ("m4_v_order_scope", "m4_v_category_member", "m4_v_review_evidence")
VIEWS_FOLLOW = ("ads_v_sales_overview",)
VIEWS_REGENERATE_D07 = ("ads_v_category_monthly_d07",)
VIEWS_ALL = VIEWS_REWRITE_DIRECT + VIEWS_REWRITE_M4 + VIEWS_FOLLOW + VIEWS_REGENERATE_D07
# 主库内 M4 自有元数据表（视图引用保留；不随 dv 变）
MAIN_META_TABLES = ("m4_review_index_map", "m4_review_sanitized_text")
MAIN_META_WHITELIST = (
    ("internal", "commerce_dw", "m4_review_index_map"),
    ("internal", "commerce_dw", "m4_review_sanitized_text"),
)

DERIVED_FILES = (  # (相对路径, 绑定字段)
    ("knowledge/generated/m4/m4_schema_registry.json", ("data_version", "captured_physical_db")),
    ("knowledge/generated/d07/d07_schema_registry.json", ("data_version", "captured_physical_db")),
    ("knowledge/generated/d07/d07_metrics_registry.json", ("data_version",)),
    ("knowledge/generated/commerce_m5/kb_manifest.json", ("data_version",)),
    ("knowledge/generated/m4/release/corpus_pointer.json", ("d6_data_version", "d6_physical_db")),
    ("knowledge/generated/m4/release/index_pointer.json", ("d6_data_version", "d6_physical_db")),
    ("knowledge/generated/commerce_m5/release/gate.json", ()),  # KB gate：epoch/seq，不直接绑 dv
)
POINTER_FILE = "active_data_version.json"
GATE_FILE = "release_gate.json"
JOURNAL_FILE = "release_journal.json"


class ReleaseExtError(Exception):
    pass


def _refuse(msg: str):
    raise SystemExit(f"REFUSED: {msg}")


def _sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _sha_file(p: Path) -> str:
    return _sha_bytes(Path(p).read_bytes())


# ---------------------------------------------------------------------------
# Doris live SHOW CREATE VIEW 引用形态：`internal`.`db`.`table`（可带 .`alias` 第四段）。
# 冻结 R6.rewrite_def_to_cand / parse_view_deps 以三段 `a`.`b`.`c` 匹配，在四段 token 上只命中部分
# （真实实测：43 个 active 引用只改写 10 个）——因此本模块自写解析与改写；冻结函数不动、不调用。
# 真实 live 形态（2026-12-13 实查）：FROM 子句 `internal`.`db`.`table` AS `alias`；
# 列引用 `internal`.`db`.`alias`.`column`（第三段是别名，不是表名）。故改写按 **库名** 进行：
# 任何 `internal`.`<候选库>`. 出现 → 目标库（表/别名两段自然跟随）；主库 `commerce_dw` 与稳定视图引用不动。
_QREF = re.compile(r"`internal`\.`([A-Za-z0-9_]+)`\.`([A-Za-z0-9_]+)`")
_CAND_DB_ANY = re.compile(r"^commerce_dw_cand_g[0-9a-f]{12}(_r01)?$")


def parse_refs(defn: str) -> list[tuple[str, str]]:
    """返回 [(db, table)]（去重保序；忽略别名第四段）。"""
    out, seen = [], set()
    for db, tbl in _QREF.findall(defn):
        if (db, tbl) not in seen:
            seen.add((db, tbl))
            out.append((db, tbl))
    return out


# ---- DV-03 revision2 修复一：候选 DWD 的诊断别名语义变换（精确、schema 核对） ----
# 候选 dwd_fact_order 实列：rep_review_score=D04 代表评分、rep_review_score_max=旧 MAX（DV-02）。
# 生产 m4_v_order_scope 的诊断别名 `o`.`rep_review_score` AS `rep_review_score_dwd_max` 若只按库名改写，
# 会读到候选的 D04 列 → 诊断自比较恒 0（DV-03-BLOCK-1）。此处在目标确有 rep_review_score_max 列时，
# 仅把**该别名表达式**的列引用改为 rep_review_score_max；其它 rep_review_score 引用一律不动。
_DIAG_ALIAS_COL = "rep_review_score_dwd_max"
_REP_COL = "rep_review_score"
_REP_MAX_COL = "rep_review_score_max"


def candidate_has_rep_max(cur, target_db: str) -> bool:
    """核对目标实际 schema（DESCRIBE dwd_fact_order）。"""
    cur.execute(f"DESCRIBE `{target_db}`.`dwd_fact_order`")
    return any(str(r[0]) == _REP_MAX_COL for r in cur.fetchall())


def transform_diagnostic_alias(defn: str, target_db: str, target_has_rep_max: bool) -> tuple[str, dict]:
    """精确变换：`` `internal`.`<任意库>`.`<alias>`.`rep_review_score` AS `rep_review_score_dwd_max` ``
    → `` `internal`.`<target>`.`<alias>`.`rep_review_score_max` AS `rep_review_score_dwd_max` ``。
    必须恰好匹配 0 或 1 处；其它 rep_review_score 引用不变。返回 (定义, 统计)。"""
    pat = re.compile(
        r"`internal`\.`([A-Za-z0-9_]+)`\.`([A-Za-z0-9_]+)`\.`" + _REP_COL + r"`\s+AS\s+`" + _DIAG_ALIAS_COL + r"`"
    )
    hits = pat.findall(defn)
    if len(hits) > 1:
        raise ReleaseExtError(f"诊断别名表达式出现 {len(hits)} 处——形态变化，拒绝")
    if not hits:
        return defn, {"diag_alias_hits": 0, "rewritten_to": None}
    if not target_has_rep_max:
        # 目标无 rep_review_score_max（如回退到旧物理库）：别名必须保持旧列名，不得把新列名用于旧库
        return defn, {"diag_alias_hits": 1, "rewritten_to": None, "kept_old_column": True}
    new = pat.sub(
        lambda m: f"`internal`.`{target_db}`.`{m.group(2)}`.`{_REP_MAX_COL}` AS `{_DIAG_ALIAS_COL}`", defn, count=1
    )
    return new, {"diag_alias_hits": 1, "rewritten_to": _REP_MAX_COL, "kept_old_column": False}


def assert_published_def_diag_alias(defn: str, target_db: str, target_has_rep_max: bool) -> None:
    """发布态定义文本断言（负向回归用）：候选有 rep_review_score_max 时，诊断别名必须绑该列、
    不得绑 rep_review_score；候选无该列（旧库）时相反。"""
    alias_src = re.findall(
        r"`internal`\.`([A-Za-z0-9_]+)`\.`[A-Za-z0-9_]+`\.`(rep_review_score(?:_max)?)`\s+AS\s+`"
        + _DIAG_ALIAS_COL
        + r"`",
        defn,
    )
    if not alias_src:
        raise ReleaseExtError("发布态定义缺 rep_review_score_dwd_max 诊断别名")
    ((db, col),) = alias_src
    if db != target_db:
        raise ReleaseExtError(f"诊断别名库 {db} != 目标 {target_db}")
    want = _REP_MAX_COL if target_has_rep_max else _REP_COL
    if col != want:
        raise ReleaseExtError(f"诊断别名绑 {col}，应为 {want}（候选有 rep_review_score_max={target_has_rep_max}）")


def rewrite_to_target(defn: str, target_db: str) -> tuple[str, dict]:
    """把定义中所有 `internal`.`<db>`.`<PHYSICAL_23 对象>` 改写到目标库；主库元数据表与稳定视图引用不动。
    返回 (新定义, 统计)；若改写后仍有任何非目标库的 PHYSICAL_23 引用 → ReleaseExtError。"""

    def _repl(m):
        db, nxt = m.group(1), m.group(2)
        if _CAND_DB_ANY.fullmatch(db):  # 旧候选库（active/历史）→ 目标库
            return f"`internal`.`{target_db}`.`{nxt}`"
        return m.group(0)

    new = _QREF.sub(_repl, defn)
    refs = parse_refs(new)
    bad = [(db, t) for db, t in refs if t in R6.PHYSICAL_23 and db != target_db]
    if bad:
        raise ReleaseExtError(f"改写后仍有非目标库物理引用: {bad[:5]}")
    return new, {
        "target_refs": sum(1 for db, t in refs if db == target_db and t in R6.PHYSICAL_23),
        "old_candidate_refs_left": sum(1 for db, t in refs if _CAND_DB_ANY.fullmatch(db) and db != target_db),
        "main_meta_refs": sum(1 for db, t in refs if db == "commerce_dw" and t in MAIN_META_TABLES),
        "stable_view_refs": sum(
            1
            for db, t in refs
            if db == "commerce_dw"
            and t
            in (
                "dws_sales_monthly",
                "dws_logistics_monthly",
                "v_order_logistics",
                "ads_v_category_ranking",
                "ads_v_sales_overview",
            )
        ),
    }


# ---------------------------------------------------------------------------
# 命名空间（演练 vs 生产）——演练绝不指向生产
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Namespace:
    """目标策略：生产 = 主库 commerce_dw + 真实文件路径；演练 = 演练库 + 演练目录。"""

    mode: str  # "rehearsal" | "production"
    view_db: str  # 视图所在库
    state_dir: Path  # gate / pointer / journal
    backup_dir: Path  # 旧字节备份
    files_root: Path  # 派生文件根（生产 = REPO；演练 = 演练目录镜像）
    d07_template: str  # d07 视图模板文件

    @staticmethod
    def rehearsal(root: Path, view_db: str) -> Namespace:
        if view_db not in ("commerce_dw_dv03_rehearsal", "commerce_dw_dv04_rehearsal"):
            _refuse(f"演练命名空间只允许 commerce_dw_dv03_rehearsal / commerce_dw_dv04_rehearsal，得到 {view_db}")
        return Namespace(
            "rehearsal",
            view_db,
            root / "state",
            root / "backup",
            root / "files_mirror",
            "services/sql/d07_category_monthly.sql",
        )

    @staticmethod
    def rehearsal_dv04(root: Path) -> Namespace:
        return Namespace.rehearsal(root, "commerce_dw_dv04_rehearsal")

    @staticmethod
    def production() -> Namespace:
        return Namespace(
            "production",
            "commerce_dw",
            REPO / "docs/implementation/D06",
            REPO / "docs/implementation/D06" / "release_backups",
            REPO,
            "services/sql/d07_category_monthly.sql",
        )

    def file(self, rel: str) -> Path:
        return self.files_root / rel

    def gate_path(self) -> Path:
        return self.state_dir / GATE_FILE

    def pointer_path(self) -> Path:
        return self.state_dir / POINTER_FILE

    def journal_path(self) -> Path:
        return self.state_dir / JOURNAL_FILE


# ---------------------------------------------------------------------------
# 状态原语（演练目录内原子写；复用 R6.atomic_write_json）
# ---------------------------------------------------------------------------
def read_json(p: Path):
    return json.loads(Path(p).read_text(encoding="utf-8")) if Path(p).is_file() else None


def gate_read(ns: Namespace) -> dict | None:
    return read_json(ns.gate_path())


def gate_write(ns: Namespace, state: str, reason: str, extra: dict | None = None) -> None:
    ns.state_dir.mkdir(parents=True, exist_ok=True)
    R6.atomic_write_json(
        ns.gate_path(), {"gate_state": state, "reason": reason, "updated_at": R6.now_iso(), **(extra or {})}
    )


def pointer_write(ns: Namespace, pointer: dict) -> None:
    ns.state_dir.mkdir(parents=True, exist_ok=True)
    R6.atomic_write_json(ns.pointer_path(), pointer)


def journal_write(ns: Namespace, j: dict) -> None:
    ns.state_dir.mkdir(parents=True, exist_ok=True)  # atomic_write_json 不建目录
    R6.atomic_write_json(ns.journal_path(), j)


def next_epoch(ns: Namespace) -> int:
    """epoch 单调递增：读现有 journal/备份目录最大 epoch + 1；不复制旧 epoch（无 ABA）。"""
    mx = 0
    j = read_json(ns.journal_path())
    if j and isinstance(j.get("epoch"), int):
        mx = max(mx, j["epoch"])
    if ns.backup_dir.is_dir():
        for d in ns.backup_dir.iterdir():
            m = re.fullmatch(r"epoch_(\d+)", d.name)
            if m:
                mx = max(mx, int(m.group(1)))
    return mx + 1


# ---------------------------------------------------------------------------
# DV-04 revision4：确定性计划 hash / 当前 active / 写操作互斥锁（写边界绑定三件套）
# ---------------------------------------------------------------------------
def deterministic_plan_hash(target_db: str, dv_ext: str, view_plan: dict, m4_kb: dict) -> str:
    """确定性计划 hash（不含时间戳）：preflight 与 publish 用同一函数，供 expected_plan_hash 比对。
    仅含确定性字段：target_db/dv_ext/视图定义 sha/派生 identity（corpus_version/index_version/manifest_sha）。
    （自 dv04_cli 迁移为权威实现；CLI 侧保留同名薄委托，输出逐字节一致。）"""
    payload = {
        "target_db": target_db,
        "dv_ext": dv_ext,
        "views": {k: v["sha256"] for k, v in sorted(view_plan.items())},
        "m4_kb": {
            k: m4_kb.get(k)
            for k in (
                "new_corpus_version",
                "new_index_version",
                "new_corpus_manifest_sha256",
                "new_index_manifest_sha256",
            )
        },
    }
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def current_active_dv(ns: Namespace) -> str | None:
    """当前 active 数据版本：命名空间 pointer 优先；无则回落生产 D06 active（只读）。
    （自 dv04_cli 迁移为权威实现；CLI 侧保留同名薄委托。）"""
    ptr = read_json(ns.pointer_path())
    if isinstance(ptr, dict) and ptr.get("active_data_version"):
        return ptr["active_data_version"]
    prod = read_json(REPO / "docs/implementation/D06/active_data_version.json")
    return (prod or {}).get("active_data_version") if isinstance(prod, dict) else None


def _assert_journal_identity(
    ns: Namespace, j: dict, *, expected_epoch=None, expected_target=None, require_released: bool = False
) -> None:
    """journal 身份校验（防错 namespace / 过期 ABA / 混 journal）。任何不符 → 拒绝（零写入）。"""
    if ns.mode == "production" and j.get("mode") != "production":
        _refuse(f"journal mode={j.get('mode')!r} != production——混 journal/错 namespace 拒绝")
    if require_released and j.get("state") != "released":
        _refuse(f"显式 rollback 仅允许 journal state=released（当前 {j.get('state')!r}）；switching/失败态先 recover")
    if expected_epoch is not None and j.get("epoch") != expected_epoch:
        _refuse(f"journal epoch={j.get('epoch')!r} != expected {expected_epoch!r}——过期/错位拒绝（ABA 守卫）")
    if expected_target is not None and j.get("target") != expected_target:
        _refuse(f"journal target={str(j.get('target'))[:48]!r} != expected {str(expected_target)[:48]!r}——错目标拒绝")


def _op_lock(ns: Namespace, op: str):
    """同一命名空间内 publish/recover/rollback 互斥（写操作串行化）。

    实现：state_dir/operation.lock 单字节范围锁（msvcrt/fcntl）。进程崩溃/被杀时由 OS
    自动释放——锁文件残留不阻塞后续操作（无手工清锁步骤、无 stale-lock 死锁）。
    演练与生产 state_dir 不同 → 各自独立锁，互不阻塞。只约束本发布器操作，不涉及 Doris 侧锁。
    """
    import contextlib

    @contextlib.contextmanager
    def _cm():
        ns.state_dir.mkdir(parents=True, exist_ok=True)
        lock_path = ns.state_dir / "operation.lock"
        fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT, 0o644)
        try:
            try:
                import msvcrt

                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            except ImportError:
                import fcntl

                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as err:
                raise ReleaseExtError(f"另一 {op} 操作持锁中（{lock_path.name}）——拒绝并发写") from err
            try:
                os.lseek(fd, 0, 0)
                os.truncate(fd, 0)
                os.write(fd, f"{op} pid={os.getpid()} at={R6.now_iso()}\n".encode())
            except OSError:
                pass
            yield
        finally:
            try:
                import msvcrt

                os.lseek(fd, 0, 0)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            except Exception:
                try:
                    import fcntl

                    fcntl.flock(fd, fcntl.LOCK_UN)
                except Exception:
                    pass
            os.close(fd)

    return _cm()


# ---------------------------------------------------------------------------
# 旧字节备份（原文落盘；恢复用原文，不由 hash 反推）
# ---------------------------------------------------------------------------
def backup_old_bytes(
    ns: Namespace,
    epoch: int,
    old_view_defs: dict[str, str],
    old_pointer: dict | None,
    derived_rels: list | None = None,
    state_pre_bytes: dict | None = None,
) -> dict:
    bdir = ns.backup_dir / f"epoch_{epoch:04d}"
    bdir.mkdir(parents=True, exist_ok=False)
    rec = {"epoch": epoch, "views": {}, "files": {}, "pointer": None, "taken_at": R6.now_iso()}
    for v, d in old_view_defs.items():
        p = bdir / f"view__{v}.sql"
        p.write_text(d, encoding="utf-8")
        rec["views"][v] = {"path": str(p), "sha256": _sha_file(p), "bytes": p.stat().st_size}
    for rel in derived_rels if derived_rels is not None else [r for r, _ in DERIVED_FILES]:
        src = ns.file(rel) if ns.file(rel).is_file() else (REPO / rel)  # 镜像缺失则取真实文件（只读）
        if src.is_file():
            b = src.read_bytes()
            p = bdir / ("file__" + rel.replace("/", "__"))
            p.write_bytes(b)
            rec["files"][rel] = {"path": str(p), "sha256": _sha_bytes(b), "bytes": len(b)}
    if old_pointer is not None:
        p = bdir / "pointer.json"
        p.write_text(json.dumps(old_pointer, ensure_ascii=False, indent=1), encoding="utf-8")
        rec["pointer"] = {"path": str(p), "sha256": _sha_file(p)}
    # DV-04 revision4：journal/gate 原字节入 epoch 备份。
    # 生产命名空间下 release_journal.json/release_gate.json 与旧 D06 同路径同名——发布将接管该文件
    # （扩展 journal 保管权转移）；接管前原字节在此留取证快照（回退不回写 journal——状态机需保留
    # 本次操作记录，D06 旧 journal 字节可经本快照审计/人工恢复）。
    # state_pre_bytes：由调用方在**任何状态写入之前**捕获的原始字节（覆盖默认现场读取——
    # 因为 gate_write(closed) 先于本函数执行，现场读取会捕到关门后字节）。
    rec["state_pre"] = {}
    _pre_src = {}
    for tag, p in (("journal", ns.journal_path()), ("gate", ns.gate_path())):
        captured = (state_pre_bytes or {}).get(tag)
        _pre_src[tag] = captured if captured is not None else (p.read_bytes() if p.is_file() else None)
    for tag, b in _pre_src.items():
        if b is not None:
            bp = bdir / f"state_pre__{tag}.json"
            bp.write_bytes(b)
            rec["state_pre"][tag] = {"path": str(bp), "sha256": _sha_bytes(b), "bytes": len(b)}
    return rec


# ---------------------------------------------------------------------------
# 视图定义计划
# ---------------------------------------------------------------------------
def plan_view_defs(ns: Namespace, old_defs: dict[str, str], target_db: str, cur=None) -> dict:
    """返回 {view: {class, definition, ddl, sha256}}。rewrite 用 R6.rewrite_def_to_cand（仅改 PHYSICAL_23 引用，
    主库元数据表/稳定视图引用不动）；follow 原样；d07 按模板 {TARGET_DB} 重渲染。"""
    out = {}
    for v in VIEWS_REWRITE_DIRECT + VIEWS_REWRITE_M4:
        if v not in old_defs:
            raise ReleaseExtError(f"缺旧定义 {v}")
        nd, stats = rewrite_to_target(old_defs[v], target_db)
        # 修复一：若该视图含 rep_review_score_dwd_max 诊断别名，按目标实际 schema 精确变换列引用
        if _DIAG_ALIAS_COL in nd and f"AS `{_DIAG_ALIAS_COL}`" in nd:
            if cur is None:
                raise ReleaseExtError(f"{v}: 含诊断别名，须提供 cur 以核对目标 schema")
            has_max = candidate_has_rep_max(cur, target_db)
            nd, dstats = transform_diagnostic_alias(nd, target_db, has_max)
            stats = {**stats, "diag_alias": dstats}
            assert_published_def_diag_alias(nd, target_db, has_max)
        for db, tbl in parse_refs(nd):
            if tbl in MAIN_META_TABLES and db != "commerce_dw":
                raise ReleaseExtError(f"{v}: 主库元数据表引用越界 {db}.{tbl}")
        out[v] = {
            "class": "rewrite",
            "definition": nd,
            "ddl": R6.make_switch_ddl(nd, v),
            "sha256": R6._h(nd),
            "rewrite": stats,
        }
    for v in VIEWS_FOLLOW:
        if v in old_defs:
            out[v] = {"class": "follow", "definition": old_defs[v], "ddl": None, "sha256": R6._h(old_defs[v])}
    # d07 regenerate：模板 CREATE VIEW `commerce_dw`.`ads_v_category_monthly_d07` → 演练/生产视图库；{TARGET_DB}=目标库
    tpl = (REPO / ns.d07_template).read_text(encoding="utf-8")
    body = "\n".join(line for line in tpl.splitlines() if not line.strip().startswith("--"))
    m = re.search(r"CREATE VIEW `commerce_dw`\.`ads_v_category_monthly_d07`", body)
    if not m:
        raise ReleaseExtError("d07 模板头形态变化")
    nd = body.replace(
        "CREATE VIEW `commerce_dw`.`ads_v_category_monthly_d07`",
        f"CREATE VIEW `{ns.view_db}`.`ads_v_category_monthly_d07`",
        1,
    )
    nd = nd.replace("{TARGET_DB}", target_db).rstrip().rstrip(";")
    out["ads_v_category_monthly_d07"] = {"class": "regenerate", "definition": nd, "ddl": nd, "sha256": R6._h(nd)}
    return out


def _old_target_of(defn: str) -> str:
    """从（旧）视图定义中取 dwd_fact_order 所在库（回退目标物理库）。"""
    for db, t in parse_refs(defn):
        if t == "dwd_fact_order":
            return db
    raise ReleaseExtError("定义中无 dwd_fact_order 引用，无法判定旧目标库")


def assert_ddl_targets_namespace(ns: Namespace, ddl: str, view: str) -> None:
    """执行前守卫：DDL 的视图库名必须等于 ns.view_db（演练库/生产）；否则拒绝——防止未限定 DDL 落到默认库。"""
    db = _view_db_of(ddl)
    if db != ns.view_db:
        raise ReleaseExtError(f"{view}: DDL 视图库 {db!r} != 命名空间 {ns.view_db!r}——拒绝执行")


def _view_db_of(defn: str) -> str | None:
    m = re.match(r"CREATE (?:OR REPLACE )?VIEW `([^`]+)`\.`", defn.strip())
    return m.group(1) if m else None


def retarget_view_ddl(ns: Namespace, ddl: str, view: str) -> str:
    """把计划 DDL 的视图所在库**显式**改为 ns.view_db（演练库 / 生产 commerce_dw）。
    安全教训（DV-03 revision2 真实事故）：未限定库的 CREATE OR REPLACE VIEW 会落到连接默认库——曾把演练篡改写到
    生产 commerce_dw.m4_v_order_scope（已按备份字节精确还原）。因此任何模式下都强制输出 `<ns.view_db>`.`<view>` 限定头。"""
    if _view_db_of(ddl) == ns.view_db:
        d0 = ddl.strip()
        return (
            d0
            if d0.upper().startswith("CREATE OR REPLACE VIEW")
            else re.sub(r"^CREATE VIEW", "CREATE OR REPLACE VIEW", d0, count=1, flags=re.I)
        )
    d = re.sub(
        r"^CREATE (?:OR REPLACE )?VIEW (?:`[^`]+`\.)?`" + re.escape(view) + "`",
        lambda m: f"CREATE OR REPLACE VIEW `{ns.view_db}`.`{view}`",
        ddl.strip(),
        count=1,
        flags=re.M | re.I,
    )
    if _view_db_of(d) != ns.view_db:
        raise ReleaseExtError(f"{view}: DDL 视图库未落到命名空间 {ns.view_db}")
    return d
    d = re.sub(
        r"^CREATE (?:OR REPLACE )?VIEW `(?:[^`]+)`\.`" + re.escape(view) + "`",
        lambda m: f"CREATE OR REPLACE VIEW `{ns.view_db}`.`{view}`",
        ddl.strip(),
        count=1,
        flags=re.M,
    )
    if _view_db_of(d) != ns.view_db:
        raise ReleaseExtError(f"{view}: 演练 DDL 视图库未落到 {ns.view_db}")
    return d


# ---------------------------------------------------------------------------
# live 分类（新写；覆盖 8 视图；unknown 拒覆盖）
# ---------------------------------------------------------------------------
_COLS_RE = re.compile(r"^CREATE VIEW (?:`[^`]+`\.)?`[^`]+`\s*\(([^)]*)\)")


def _cols(defn: str) -> tuple:
    m = _COLS_RE.match(defn.strip().replace("\n", " "))
    if not m:
        return ()
    return tuple(c.strip().strip("`") for c in m.group(1).split(",") if c.strip())


_QREF_BARE = re.compile(r"(?<![`\w.])(commerce_dw(?:_cand_g[0-9a-f]{12}(?:_r01)?)?)\.(\w+)")


def _phys_targets(defn: str) -> set:
    """定义中 PHYSICAL_23 对象引用所在的库集合：兼容 Doris 回显 `internal`.`db`.`tbl` 与模板裸写 db.tbl。"""
    out = {db for db, t in parse_refs(defn) if t in R6.PHYSICAL_23}
    for db, t in _QREF_BARE.findall(defn):
        if t in R6.PHYSICAL_23:
            out.add(db)
    return out


# ---- DV-03 revision2 修复二：AST 规范化严格比较（含 WHERE/JOIN/聚合/DISTINCT/GROUP/HAVING） ----
# root 控制复现（Temp/dv_root/DV-03_classifier_predicate_probe.json）：对合法计划定义追加 WHERE 1=0，
# 仅比「列清单+物理引用集合」会判 new。此处用 sqlglot（sql_guard 已 pin）解析为 AST 后规范化比较：
#  - 去掉视图头的库名限定（单独以 view_db 键比较）；去掉冗余自别名 x AS x；
#  - 「计划 vs 回显」比较时去掉列的表限定（Doris 回显补 `alias`.`col`）；
#  - 「回显 vs 回显」（live vs backup）比较保留表限定。
# 任何 WHERE/JOIN/聚合/DISTINCT/GROUP/HAVING 变化都会改变 AST → 不等 → unknown。
def ast_normalize(defn: str, *, strip_view_db: bool = True, strip_table_quals: bool = False) -> str:
    import sqlglot
    import sqlglot.expressions as exp

    e = sqlglot.parse_one(defn, read="doris")

    def _pass1(node):
        # 视图头库名：Create.this = Schema(this=Table(this=Identifier, db=...))——去掉 Table 的 db/catalog
        if (
            strip_view_db
            and isinstance(node, exp.Create)
            and isinstance(node.this, exp.Schema)
            and isinstance(node.this.this, exp.Table)
        ):
            node.this.this.set("db", None)
            node.this.this.set("catalog", None)
        if strip_table_quals and isinstance(node, exp.Column):
            node.set("table", None)
            node.set("db", None)
            node.set("catalog", None)  # 回显中子查询列带伪 catalog `internal`
        # 引号归一：Doris 标识符不区分大小写；回显用反引号、模板用裸名，语义相同
        if isinstance(node, exp.Identifier):
            node.set("quoted", False)
        # 回显 FROM 为 `internal`.`db`.`tbl`（catalog 伪限定），模板为 db.tbl：剥 catalog（库仍保留，属语义）
        if strip_table_quals and isinstance(node, exp.Table):
            node.set("catalog", None)
        return node

    e = e.transform(_pass1)

    def _pass2(
        node,
    ):  # 表限定剥离后再解冗余自别名 x AS x（别名以 node.alias 取，sqlglot 30 下 .name 不解析 alias 参数）
        if (
            isinstance(node, exp.Alias)
            and isinstance(node.this, exp.Column)
            and node.alias == node.this.name
            and not node.this.table
        ):
            return node.this
        return node

    e = e.transform(_pass2)
    return e.sql(dialect="doris")


def ast_equal(a: str, b: str, *, echo_vs_plan: bool) -> bool:
    """两定义 AST 规范化后相等。echo_vs_plan=True 时剥离列的表限定（回显会补别名限定）。"""
    try:
        if ast_normalize(a, strip_table_quals=echo_vs_plan) == ast_normalize(b, strip_table_quals=echo_vs_plan):
            return True
        # 回显与计划混比时再尝试：两边都剥表限定仍不等则不等
        return False
    except Exception:
        return False


def semantic_view_state(live: str | None, plan_def: str | None, old_def: str | None, target_db: str) -> str:
    """语义分类：new ⇔ live 存在 ∧ 列清单==plan ∧ 物理引用集合=={target}（follow/无物理引用类：物理引用集合==plan 的）；
    old ⇔ live 存在 ∧ 列清单==old ∧ 物理引用集合==old 的；否则 unknown（含文本判等命中时直接采信）。"""
    if live is None:
        return "absent"
    lt = _phys_targets(live)
    # 严格：AST 规范化（含谓词/连接/聚合）相等 ∧ 物理引用集合相等 ∧ 目标库一致。
    # old（备份）为回显形态：保留表限定比较；plan 为书写形态：剥表限定比较。
    # new：物理引用集合 == 计划 且 含目标库；old：物理引用集合 == 备份 且 不含目标库（回退态不得残留新目标）。
    # 两者均要求 AST 规范化相等（含 WHERE/JOIN/聚合/DISTINCT/GROUP/HAVING）。
    if plan_def is not None:
        want = _phys_targets(plan_def)
        if lt == want and (target_db in lt or not want) and ast_equal(live, plan_def, echo_vs_plan=True):
            return "new"
    if old_def is not None:
        want = _phys_targets(old_def)
        if lt == want and target_db not in lt and ast_equal(live, old_def, echo_vs_plan=False):
            return "old"
    return "unknown"


def classify_live(ns: Namespace, cur, journal: dict) -> dict:
    live = {}
    for v in VIEWS_ALL:
        try:
            cur.execute(f"SHOW CREATE VIEW `{ns.view_db}`.`{v}`")
            row = cur.fetchone()
            live[v] = str(row[1]) if row and len(row) > 1 else None
        except Exception:
            live[v] = None
    cls = {}
    for v in VIEWS_ALL:
        new = (journal.get("plan") or {}).get(v, {}).get("definition")
        old = ((journal.get("backup") or {}).get("views") or {}).get(v)
        old_def = Path(old["path"]).read_text(encoding="utf-8") if old and Path(old["path"]).is_file() else None
        cls[v] = semantic_view_state(live.get(v), new, old_def, journal.get("target", ""))
    return {"class": cls, "live_sha": {v: (R6._h(live[v]) if live[v] else None) for v in VIEWS_ALL}}


# ---------------------------------------------------------------------------
# 派生文件新版（演练：写到 files_mirror；绑定 dv_ext/目标库；corpus/index 内容复用 + 派生绑定单独生成）
# ---------------------------------------------------------------------------
def plan_derived_files(ns: Namespace, dv_ext: str, target_db: str, batch_id: str, epoch: int) -> dict:
    """DV-04 派生文件（修复 DV-03 仅改 d6 字段却保留旧 identity/hash 的公式矛盾）：
    6 注册表重绑定（含 m4 v1/v2 m4_index_version 消除 not-loaded）+ M4 corpus/index/KB 派生重绑定
    （内容复用 + identity.d6 重派生 → 新 corpus_version/index_version/binding_sha256）。
    委托 dv04_binding.derive_m4_kb_artifacts；产出 {rel: {content, sha256, fields_rebound, source_sha256}}。"""
    import dwd_rep_d04.dv04_binding as DB4

    now = R6.now_iso()
    arts = DB4.derive_m4_kb_artifacts(dv_ext, target_db, now, now.replace("+08:00", "Z"))
    out = {}
    for rel, b in arts["files"].items():
        out[rel] = {
            "content": b.decode("utf-8"),
            "sha256": _sha_bytes(b),
            "fields_rebound": [],
            "source_sha256": None,
            "derived_m4_kb": True,
        }
    return out


def m4_kb_binding_summary(dv_ext: str, target_db: str) -> dict:
    """派生关键值（新 corpus_version/index_version/binding_sha256 等）供 journal/report 记录。"""
    import dwd_rep_d04.dv04_binding as DB4

    now = R6.now_iso()
    return DB4.derive_m4_kb_artifacts(dv_ext, target_db, now, now.replace("+08:00", "Z"))["derived"]


# ---------------------------------------------------------------------------
# 核验（门仍关）：所有绑定 + 真实查询
# ---------------------------------------------------------------------------
def verify_bindings(ns: Namespace, cur, journal: dict, target_db: str, dv_ext: str) -> dict:
    """返回 {ok, checks, problems}。任一不符 → ok=False。"""
    checks = {}
    problems = []
    # 1) 视图 live 定义 == 计划（_def_body 判等）且全部落在 ns.view_db
    for v, p in journal["plan"].items():
        if p["class"] == "follow":
            continue
        cur.execute(f"SHOW CREATE VIEW `{ns.view_db}`.`{v}`")
        live = str(cur.fetchone()[1])
        ok = (
            (_cols(live) == _cols(p["definition"]))
            and _phys_targets(live) == _phys_targets(p["definition"])
            and ast_equal(live, p["definition"], echo_vs_plan=True)
        )
        checks[f"view:{v}"] = ok
        if not ok:
            problems.append(f"view {v} live != plan")
    # 2) 物理引用全部 → 目标库（主库元数据表白名单除外）；follow 传递解析
    for v in VIEWS_REWRITE_DIRECT + VIEWS_REWRITE_M4 + VIEWS_REGENERATE_D07:
        cur.execute(f"SHOW CREATE VIEW `{ns.view_db}`.`{v}`")
        for db, tbl in parse_refs(str(cur.fetchone()[1])):
            if tbl in MAIN_META_TABLES:
                continue
            if tbl in R6.PHYSICAL_23 and db != target_db:
                problems.append(f"view {v} 物理引用 {db}.{tbl} != {target_db}")
    checks["views_target"] = not any("物理引用" in p for p in problems)
    # 修复一核验：发布态 m4_v_order_scope 诊断别名必须绑目标库的 rep_review_score_max（候选）；旧库则保持 rep_review_score
    try:
        cur.execute(f"SHOW CREATE VIEW `{ns.view_db}`.`m4_v_order_scope`")
        live_os = str(cur.fetchone()[1])
        has_max = candidate_has_rep_max(cur, target_db)
        assert_published_def_diag_alias(live_os, target_db, has_max)
        checks["diag_alias_bound_correctly"] = True
    except Exception as e:
        checks["diag_alias_bound_correctly"] = False
        problems.append(f"诊断别名绑定错误: {str(e)[:120]}")
    # 3) 派生文件：镜像文件 sha == journal 计划 sha；绑定字段 == dv_ext/target
    for rel, p in journal["derived_plan"].items():
        f = ns.file(rel)
        if not f.is_file() or _sha_file(f) != p["sha256"]:
            problems.append(f"derived {rel} 缺失或 sha 不符")
            continue
        doc = json.loads(f.read_text(encoding="utf-8"))
        for fld, want in (
            ("data_version", dv_ext),
            ("d6_data_version", dv_ext),
            ("captured_physical_db", target_db),
            ("d6_physical_db", target_db),
        ):
            if fld in p["fields_rebound"] and doc.get(fld) != want:
                problems.append(f"derived {rel}.{fld}={doc.get(fld)} != {want}")
    checks["derived_files_bound"] = not any("derived" in p for p in problems)
    # 4) corpus/index 复用绑定：内容身份（corpus_version）+ ID 映射在 target_db 上与 active 完全一致
    keys_sha = _index_map_content_sha(cur, "commerce_dw")
    cand_sha = _index_map_content_sha(cur, target_db)
    checks["index_800_content_sha_equal_active"] = keys_sha == cand_sha and keys_sha is not None
    if not checks["index_800_content_sha_equal_active"]:
        problems.append(f"index 内容/ID 映射不一致 active={str(keys_sha)[:12]} cand={str(cand_sha)[:12]}")
    return {"ok": not problems, "checks": checks, "problems": problems}


def _index_map_content_sha(cur, view_db: str) -> str | None:
    try:
        cur.execute(
            f"SELECT review_key, review_score, index_doc_id, index_version, index_data_version FROM `{view_db}`.`m4_v_review_evidence` WHERE index_ready=1 ORDER BY review_key"
        )
    except Exception:
        return None
    rows = cur.fetchall()
    if not rows:
        return None
    h = hashlib.sha256()
    for r in rows:
        h.update(("|".join(str(x) for x in r) + "\n").encode())
    return f"{len(rows)}:{h.hexdigest()}"


def verify_metrics(cur, ns: Namespace, target_db: str, phys_db: str | None = None) -> dict:
    """八项指标权威 SQL：通过**命名空间内视图**（演练库 / 生产 commerce_dw）读取 vs 通过当前生产视图
    （commerce_dw.*，active 绑定）读取；物理对象直接读各自目标库。两侧口径一致（同一模板语义）。"""
    phys_db = phys_db or target_db
    import json as _json

    act = _json.loads((REPO / "docs/implementation/D06/active_data_version.json").read_text(encoding="utf-8"))[
        "physical_db"
    ]
    V, A = ns.view_db, "commerce_dw"
    pairs = {  # (通过视图读：namespace vs production)
        "M16_global": "SELECT COUNT(*), SUM(score_rated), SUM(1-score_rated), SUM(CASE WHEN rep_review_score_d04 BETWEEN 1 AND 2 THEN 1 ELSE 0 END) FROM `{db}`.m4_v_order_scope",
        "M15": "SELECT COUNT(*), ROUND(AVG(rep_review_score_d04),4) FROM `{db}`.m4_v_order_scope WHERE score_rated=1",
        "M13": "SELECT COUNT(*), SUM(CASE WHEN late_group='late' THEN 1 ELSE 0 END) FROM `{db}`.m4_v_order_scope WHERE m13_eligible=1",
        "M11_monthly": "SELECT COUNT(*), SUM(amount) FROM `{db}`.ads_v_category_monthly_d07",
        "M11_rank": "SELECT COUNT(*), SUM(amount), MAX(rnk) FROM `{db}`.ads_v_category_ranking",
    }
    phys = {  # (直接读物理：目标库 vs active 物理库)
        "M01_M02": "SELECT COUNT(*), SUM(revenue), SUM(orders) FROM `{db}`.dws_sales_monthly_v1",
        "M13_dws": "SELECT COUNT(*), SUM(late_orders), SUM(base_orders) FROM `{db}`.dws_logistics_monthly_v1",
    }
    out = {}
    for k, sql in pairs.items():
        a = _q1(cur, sql.format(db=A))
        c = _q1(cur, sql.format(db=V))
        out[k] = {"active": a, "cand": c, "equal": a == c}
    for k, sql in phys.items():
        a = _q1(cur, sql.format(db=act))
        c = _q1(cur, sql.format(db=phys_db))
        out[k] = {"active": a, "cand": c, "equal": a == c}
    out["all_equal"] = all(v["equal"] for v in out.values() if isinstance(v, dict))
    return out


def _q1(cur, sql):
    cur.execute(sql)
    return [str(x) for x in cur.fetchone()]


# ---------------------------------------------------------------------------
# 主流程：publish / recover / rollback（显式 ns；演练与生产同一代码路径，仅 Namespace 不同）
# ---------------------------------------------------------------------------
def _publish_impl(
    ns: Namespace,
    manifest_path: str,
    *,
    connect=None,
    fail_after: str | None = None,
    log=print,
    expected_active: str | None = None,
    expected_plan_hash: str | None = None,
) -> dict:
    # 前置（零成本，先于 manifest 校验）：命名空间 pointer 不得已指向目标——否则『旧』备份实为新态，回退目标错位
    _cp = read_json(ns.pointer_path()) if ns.pointer_path().is_file() else None
    if _cp and _cp.get("physical_db") == "commerce_dw_cand_g514423729791":
        _refuse(f"命名空间 pointer 已指向目标 {_cp.get('physical_db')}（已是新态；须先回退再发布）")
    from dwd_rep_d04.verify_manifest_ext import verify_manifest_ext

    adapter = R6.RealAdapter(REPO)
    cur0 = connect() if connect else adapter.connect()
    v = verify_manifest_ext(REPO, manifest_path, cur_factory=lambda: cur0)
    target_db, dv_ext = v.db, v.dv_ext
    if target_db == "commerce_dw" or target_db == ns.view_db:
        _refuse(f"目标库 {target_db} 非法（主库/视图库不可作为发布目标）")
    # 生产：active pointer 不得已是目标；演练/任何模式：命名空间 pointer 不得已是目标（否则『旧』备份实为新态，回退目标错位）
    if ns.mode == "production":
        act = read_json(REPO / "docs/implementation/D06/active_data_version.json")
        if act and act.get("physical_db") == target_db:
            _refuse("目标已是 active")
    cur_ptr = read_json(ns.pointer_path()) if ns.pointer_path().is_file() else None
    if cur_ptr and cur_ptr.get("physical_db") == target_db:
        _refuse(f"命名空间 pointer 已指向目标 {target_db}（已是新态；须先回退再发布）")
    # 0) 门必须可关；若 journal 处于 switching → 先 recover
    pj = read_json(ns.journal_path())
    if pj and pj.get("state") == "switching":
        _refuse("存在未收敛 journal（state=switching）——先 recover")
    # DV-04 revision4 写边界绑定①：expected_active 在**写连接(cur0)**上实查，先于任何状态写入；
    # 与后续 DDL/pointer 写入同连接、同操作锁（见 cmd_publish 公开包装）——CLI 不再在另一连接预检。
    if expected_active is not None:
        active_dv = current_active_dv(ns)
        if active_dv != expected_active:
            _refuse(f"active 漂移：当前={str(active_dv)[:16]} != expected={str(expected_active)[:16]}——拒绝（写边界）")
        if active_dv == dv_ext:
            _refuse(f"当前 active {str(active_dv)[:16]} == 目标 dv，已是新态——拒绝重复发布")
    # 先取旧定义并规划（只读）——使 plan_hash 校验发生在 gate 关闭/备份/journal 之前（拒绝零残留）
    old_defs = adapter.fetch_view_defs(
        cur0, views=[x for x in VIEWS_ALL if x != "ads_v_category_monthly_d07"], db=ns.view_db
    )
    try:
        old_defs.update(adapter.fetch_view_defs(cur0, views=["ads_v_category_monthly_d07"], db=ns.view_db))
    except R6.ReleaseError:
        pass  # 首发无 d07 视图：无旧定义（备份不含）
    plan = plan_view_defs(ns, old_defs, target_db, cur=cur0)
    m4_kb = m4_kb_binding_summary(dv_ext, target_db)
    # DV-04 revision4 写边界绑定②：同一连接上以**将执行的同一 plan** 复算确定性 plan_hash 并逐字比对
    if expected_plan_hash is not None:
        ph = deterministic_plan_hash(target_db, dv_ext, plan, m4_kb)
        if ph != expected_plan_hash:
            _refuse(f"计划 hash 漂移：当前={ph} != expected={expected_plan_hash}——拒绝（写边界）")
    epoch = next_epoch(ns)
    old_pointer = read_json(ns.pointer_path()) if ns.pointer_path().is_file() else None
    # DV-04 revision4：在任何状态写入（gate 关门）之前捕获 journal/gate 原字节——
    # 作为 epoch 备份 state_pre 的取证来源（生产 D06 journal 保管权转移前快照）。
    _state_pre_bytes = {}
    for _tag, _p in (("journal", ns.journal_path()), ("gate", ns.gate_path())):
        _state_pre_bytes[_tag] = _p.read_bytes() if _p.is_file() else None
    # 1) gate closed
    gate_write(ns, "closed", "publish_start", {"epoch": epoch, "target": target_db, "dv_ext": dv_ext})
    if fail_after == "gate_close":
        raise ReleaseExtError("INJECTED fail_after gate_close")
    # 2) 旧定义 + 备份 + 计划 → journal
    derived = plan_derived_files(ns, dv_ext, target_db, str(v.manifest.get("batch_id")), epoch)
    backup = backup_old_bytes(
        ns, epoch, old_defs, old_pointer, derived_rels=list(derived.keys()), state_pre_bytes=_state_pre_bytes
    )
    journal = {
        "state": "switching",
        "epoch": epoch,
        "started_at": R6.now_iso(),
        "updated_at": R6.now_iso(),
        "target": target_db,
        "dv_ext": dv_ext,
        "manifest": str(manifest_path),
        "manifest_sha256": _sha_file(Path(manifest_path)),
        "mode": ns.mode,
        "backup": backup,
        "plan": plan,
        "derived_plan": derived,
        "m4_kb_binding": m4_kb,
        "steps_done": [],
        "problems": [],
    }
    journal_write(ns, journal)
    if fail_after == "journal_write":
        raise ReleaseExtError("INJECTED fail_after journal_write")
    # 3) 切视图（依赖序），每步持久；不改 state
    order = list(VIEWS_REWRITE_DIRECT) + list(VIEWS_REWRITE_M4) + list(VIEWS_REGENERATE_D07)
    for vname in order:
        ddl = retarget_view_ddl(ns, plan[vname]["ddl"], vname)
        assert_ddl_targets_namespace(ns, ddl, vname)
        adapter.execute_ddl(cur0, ddl, step=f"switch:{vname}")
        journal["steps_done"].append({"step": f"switch:{vname}", "at": R6.now_iso()})
        journal_write(ns, journal)
        if fail_after == f"switch:{vname}":
            raise ReleaseExtError(f"INJECTED fail_after switch:{vname}")
    # 4) 写派生文件新版
    for rel, p in derived.items():
        f = ns.file(rel)
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_name(f.name + ".tmp")
        tmp.write_bytes(p["content"].encode("utf-8"))
        os.replace(tmp, f)  # 字节写：避免 Windows 换行翻译使文件 sha != 计划 sha（真实演练实测）
        journal["steps_done"].append({"step": f"derived:{rel}", "at": R6.now_iso()})
        journal_write(ns, journal)
    if fail_after == "derived_write":
        raise ReleaseExtError("INJECTED fail_after derived_write")
    # 5) 门仍关：核验所有绑定 + 真实查询
    ver = verify_bindings(ns, cur0, journal, target_db, dv_ext)
    met = verify_metrics(cur0, ns, target_db, phys_db=target_db)
    journal["verify"] = {"bindings": ver, "metrics": met, "at": R6.now_iso()}
    journal_write(ns, journal)
    if fail_after == "verify":
        raise ReleaseExtError("INJECTED fail_after verify")
    if not ver["ok"] or not met["all_equal"]:
        journal["problems"].append({"verify_bindings": ver["problems"], "metrics_equal": met["all_equal"]})
        journal_write(ns, journal)
        return _rollback_impl(ns, cur_factory=lambda: cur0, reason="verify_failed", log=log)
    # 6) pointer → released → gate open
    pointer_write(
        ns,
        {
            "active_data_version": dv_ext,
            "physical_db": target_db,
            "batch_id": v.manifest.get("batch_id"),
            "released_at": R6.now_iso(),
            "journal": JOURNAL_FILE,
            "epoch": epoch,
            "mode": ns.mode,
        },
    )
    journal["steps_done"].append({"step": "pointer_write", "at": R6.now_iso()})
    journal_write(ns, journal)
    if fail_after == "pointer_write":
        raise ReleaseExtError("INJECTED fail_after pointer_write")
    journal["state"] = "released"
    journal["updated_at"] = R6.now_iso()
    journal_write(ns, journal)
    gate_write(ns, "open", "released", {"epoch": epoch, "physical_db": target_db, "data_version": dv_ext})
    if fail_after == "gate_open":
        raise ReleaseExtError("INJECTED fail_after gate_open")
    return {
        "status": "released",
        "epoch": epoch,
        "target": target_db,
        "dv_ext": dv_ext,
        "verify": ver,
        "metrics_equal": met["all_equal"],
    }


def _rollback_impl(
    ns: Namespace, *, cur_factory=None, reason: str = "explicit", log=print, expected_epoch=None, expected_target=None
) -> dict:
    adapter = R6.RealAdapter(REPO)
    cur = cur_factory() if cur_factory else adapter.connect()
    j = read_json(ns.journal_path())
    if not j:
        _refuse("无 journal——不可回退")
    # DV-04 revision4：显式回退（CLI/expected_* 提供）必须锁定 journal 身份（epoch/target/state/mode）；
    # 内部回退（verify_failed/recover_verify_failed，expected_* 均空）沿用原语义。
    if expected_epoch is not None or expected_target is not None:
        _assert_journal_identity(
            ns, j, expected_epoch=expected_epoch, expected_target=expected_target, require_released=True
        )
    gate_write(ns, "closed", f"rollback_start:{reason}", {"epoch": j.get("epoch")})
    # 分类；unknown 拒覆盖
    cl = classify_live(ns, cur, j)
    unknown = [v for v, c in cl["class"].items() if c == "unknown"]
    if unknown:
        j["state"] = "rollback_failed"
        j["problems"].append({"unknown_views": unknown})
        journal_write(ns, j)
        gate_write(ns, "closed", f"rollback_unknown:{','.join(unknown)}")
        raise ReleaseExtError(f"unknown live 定义，拒绝覆盖: {unknown}")
    # 恢复视图（按备份原文；仅 live==new 的）
    restored = []
    for vname in reversed(
        [x for x in VIEWS_REWRITE_DIRECT + VIEWS_REWRITE_M4 + VIEWS_REGENERATE_D07 if cl["class"].get(x) == "new"]
    ):
        b = j["backup"]["views"].get(vname)
        if not b:
            continue
        ddl = R6.make_switch_ddl(Path(b["path"]).read_text(encoding="utf-8"), vname)
        ddl = retarget_view_ddl(ns, ddl, vname)
        assert_ddl_targets_namespace(ns, ddl, vname)
        adapter.execute_ddl(cur, ddl, step=f"restore:{vname}")
        restored.append(vname)
        j["steps_done"].append({"step": f"restore:{vname}", "at": R6.now_iso()})
        journal_write(ns, j)
    # 恢复派生文件旧字节
    for rel, b in j["backup"]["files"].items():
        f = ns.file(rel)
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_name(f.name + ".tmp")
        tmp.write_bytes(Path(b["path"]).read_bytes())
        os.replace(tmp, f)
        j["steps_done"].append({"step": f"restore_file:{rel}", "at": R6.now_iso()})
        journal_write(ns, j)
    # 恢复 pointer（无旧 pointer → 删除文件，不冒充 old active；DV-04 修复首发无旧 active 回退遗留）
    if j["backup"].get("pointer"):
        pb = Path(j["backup"]["pointer"]["path"])
        pointer_write(ns, json.loads(pb.read_text(encoding="utf-8")))
    else:
        if ns.pointer_path().is_file():
            ns.pointer_path().unlink()
    j["steps_done"].append({"step": "pointer_restore", "at": R6.now_iso()})
    journal_write(ns, j)
    # 门仍关核验：先核 journal 自洽（备份文件实际字节 sha == journal 记录 sha；被篡改即拒绝，不得被语义判等掩盖），
    # 再核 live == old（语义：Doris 回显形态）与派生文件/pointer 字节还原。
    probs = []
    for kind, recs in (("view", j["backup"]["views"]), ("file", j["backup"]["files"])):
        for name, b in recs.items():
            bp = Path(b["path"])
            if not bp.is_file() or _sha_file(bp) != b["sha256"] or bp.stat().st_size != b["bytes"]:
                probs.append(f"backup {kind} {name} 自洽性失败（文件缺失/字节 sha != journal 记录）")
    if j["backup"].get("pointer") and (
        not Path(j["backup"]["pointer"]["path"]).is_file()
        or _sha_file(Path(j["backup"]["pointer"]["path"])) != j["backup"]["pointer"]["sha256"]
    ):
        probs.append("backup pointer 自洽性失败")
    for vname, b in j["backup"]["views"].items():
        if vname in VIEWS_FOLLOW:
            continue
        try:
            cur.execute(f"SHOW CREATE VIEW `{ns.view_db}`.`{vname}`")
            live = str(cur.fetchone()[1])
            old_def = Path(b["path"]).read_text(encoding="utf-8")
            # 修复二：AST 规范化严格比较（备份与 live 均为回显形态，保留表限定）；文本 sha 相等时直接采信
            if R6._h(live) != b["sha256"] and not ast_equal(live, old_def, echo_vs_plan=False):
                probs.append(f"view {vname} != backup(old) AST")
            # 修复一：回退到旧库后诊断别名不得使用新列名
            if vname == "m4_v_order_scope":
                _old_has_max = any(
                    str(r[0]) == _REP_MAX_COL
                    for r in (cur.execute(f"DESCRIBE `{_old_target_of(old_def)}`.`dwd_fact_order`") or cur.fetchall())
                )
                if _old_has_max:
                    probs.append("回退目标旧库出现 rep_review_score_max 列——非预期")
        except Exception as e:
            probs.append(f"view {vname} show failed {type(e).__name__}")
    for rel, b in j["backup"]["files"].items():
        f = ns.file(rel)
        if not f.is_file() or _sha_file(f) != b["sha256"]:
            probs.append(f"file {rel} sha != backup")
    if j["backup"].get("pointer"):
        if _sha_file(ns.pointer_path()) != j["backup"]["pointer"]["sha256"]:
            probs.append("pointer sha != backup")
    j["rollback_verify"] = {"problems": probs, "at": R6.now_iso()}
    if probs:
        j["state"] = "rollback_failed"
        journal_write(ns, j)
        gate_write(ns, "closed", "rollback_verify_failed")
        raise ReleaseExtError(f"回退核验失败: {probs}")
    j["state"] = "rolled_back"
    j["updated_at"] = R6.now_iso()
    journal_write(ns, j)
    gate_write(ns, "open", "rolled_back", {"epoch": j.get("epoch")})
    return {"status": "rolled_back", "restored_views": restored, "epoch": j.get("epoch")}


def _recover_impl(
    ns: Namespace, *, cur_factory=None, retry_failed: bool = False, log=print, expected_epoch=None, expected_target=None
) -> dict:
    """进程重启后：若 journal state=switching → 按 live 分类决定前进（已切的继续，从断点续）或回退。
    state=rollback_failed（上次因 unknown 拒绝收敛）默认不动；仅 retry_failed=True 且重新分类无 unknown 时重试。
    DV-04 revision4：expected_epoch/expected_target 提供时锁定 journal 身份（防错 namespace/过期 ABA/混 journal）。"""
    j = read_json(ns.journal_path())
    if not j:
        return {"status": "no_journal"}
    _assert_journal_identity(ns, j, expected_epoch=expected_epoch, expected_target=expected_target)
    if j.get("state") == "rollback_failed" and retry_failed:
        j["state"] = "switching"
        j["problems"].append({"retry_failed_requested_at": R6.now_iso()})
        journal_write(ns, j)
    elif j.get("state") != "switching":
        # released/rolled_back：无事可做，但仍分类 live；若出现 unknown（发布后被篡改）→ 显式报告漂移，不做任何写入
        _cur = cur_factory() if cur_factory else R6.RealAdapter(REPO).connect()
        _cl = classify_live(ns, _cur, j)["class"]
        _unk = sorted(v for v, c in _cl.items() if c == "unknown")
        return {"status": f"nothing_to_do:{j.get('state')}", "live_drift_unknown": _unk, "live_class": _cl}
    adapter = R6.RealAdapter(REPO)
    cur = cur_factory() if cur_factory else adapter.connect()
    gate_write(ns, "closed", "recover_start", {"epoch": j.get("epoch")})
    cl = classify_live(ns, cur, j)
    if any(c == "unknown" for c in cl["class"].values()):
        j["state"] = "rollback_failed"
        j["problems"].append({"recover_unknown": cl["class"]})
        journal_write(ns, j)
        raise ReleaseExtError(f"recover: unknown live 定义 {cl['class']}")
    done = {s["step"] for s in j.get("steps_done", [])}
    # 前进：续做未完成的 switch/derived，再 verify → pointer → open
    plan = j["plan"]
    for vname in list(VIEWS_REWRITE_DIRECT) + list(VIEWS_REWRITE_M4) + list(VIEWS_REGENERATE_D07):
        if f"switch:{vname}" in done:
            continue
        if cl["class"].get(vname) == "new":
            j["steps_done"].append({"step": f"switch:{vname}", "at": R6.now_iso(), "note": "recovered_from_live"})
            journal_write(ns, j)
            continue
        ddl = retarget_view_ddl(ns, plan[vname]["ddl"], vname)
        assert_ddl_targets_namespace(ns, ddl, vname)
        R6.RealAdapter(REPO).execute_ddl(cur, ddl, step=f"switch:{vname}")
        j["steps_done"].append({"step": f"switch:{vname}", "at": R6.now_iso()})
        journal_write(ns, j)
    for rel, p in j["derived_plan"].items():
        if _sha_file(ns.file(rel)) != p["sha256"] if ns.file(rel).is_file() else True:
            f = ns.file(rel)
            f.parent.mkdir(parents=True, exist_ok=True)
            tmp = f.with_name(f.name + ".tmp")
            tmp.write_bytes(p["content"].encode("utf-8"))
            os.replace(tmp, f)  # 字节写：避免 Windows 换行翻译使文件 sha != 计划 sha（真实演练实测）
        j["steps_done"].append({"step": f"derived:{rel}", "at": R6.now_iso()})
        journal_write(ns, j)
    ver = verify_bindings(ns, cur, j, j["target"], j["dv_ext"])
    met = verify_metrics(cur, ns, j["target"], phys_db=j["target"])
    j["verify"] = {"bindings": ver, "metrics": met, "at": R6.now_iso(), "recovered": True}
    journal_write(ns, j)
    if not ver["ok"] or not met["all_equal"]:
        return _rollback_impl(ns, cur_factory=lambda: cur, reason="recover_verify_failed", log=log)
    pointer_write(
        ns,
        {
            "active_data_version": j["dv_ext"],
            "physical_db": j["target"],
            "batch_id": (j.get("manifest") and read_json(Path(j["manifest"])) or {}).get("batch_id"),
            "released_at": R6.now_iso(),
            "journal": JOURNAL_FILE,
            "epoch": j["epoch"],
            "mode": ns.mode,
            "recovered": True,
        },
    )
    j["steps_done"].append({"step": "pointer_write", "at": R6.now_iso()})
    j["state"] = "released"
    j["updated_at"] = R6.now_iso()
    journal_write(ns, j)
    gate_write(
        ns,
        "open",
        "released",
        {"epoch": j["epoch"], "physical_db": j["target"], "data_version": j["dv_ext"], "recovered": True},
    )
    return {"status": "released_via_recover", "epoch": j["epoch"], "verify": ver, "metrics_equal": met["all_equal"]}


# ---------------------------------------------------------------------------
# DV-04 revision4 公开写入口：同命名空间操作锁（publish/recover/rollback 互斥）。
# impl 间内部互调（verify_failed/recover_verify_failed → rollback）走 _rollback_impl，
# 不重复加锁（单字节范围锁不可重入——避免自死锁）；CLI 必须经由本层公开入口。
# ---------------------------------------------------------------------------
def cmd_publish(
    ns: Namespace,
    manifest_path: str,
    *,
    connect=None,
    fail_after: str | None = None,
    log=print,
    expected_active: str | None = None,
    expected_plan_hash: str | None = None,
) -> dict:
    with _op_lock(ns, "publish"):
        return _publish_impl(
            ns,
            manifest_path,
            connect=connect,
            fail_after=fail_after,
            log=log,
            expected_active=expected_active,
            expected_plan_hash=expected_plan_hash,
        )


def cmd_recover(
    ns: Namespace, *, cur_factory=None, retry_failed: bool = False, log=print, expected_epoch=None, expected_target=None
) -> dict:
    # 无锁前置身份校验（零写入——拒绝时不创建 operation.lock，生产目录零足迹）；锁内 impl 复核。
    if expected_epoch is not None or expected_target is not None:
        j = read_json(ns.journal_path())
        if j:
            _assert_journal_identity(ns, j, expected_epoch=expected_epoch, expected_target=expected_target)
    with _op_lock(ns, "recover"):
        return _recover_impl(
            ns,
            cur_factory=cur_factory,
            retry_failed=retry_failed,
            log=log,
            expected_epoch=expected_epoch,
            expected_target=expected_target,
        )


def cmd_rollback(
    ns: Namespace, *, cur_factory=None, reason: str = "explicit", log=print, expected_epoch=None, expected_target=None
) -> dict:
    # 无锁前置身份校验（零写入——拒绝时不创建 operation.lock，生产目录零足迹）；锁内 impl 复核。
    if expected_epoch is not None or expected_target is not None:
        j = read_json(ns.journal_path())
        if j:
            _assert_journal_identity(
                ns, j, expected_epoch=expected_epoch, expected_target=expected_target, require_released=True
            )
    with _op_lock(ns, "rollback"):
        return _rollback_impl(
            ns,
            cur_factory=cur_factory,
            reason=reason,
            log=log,
            expected_epoch=expected_epoch,
            expected_target=expected_target,
        )
