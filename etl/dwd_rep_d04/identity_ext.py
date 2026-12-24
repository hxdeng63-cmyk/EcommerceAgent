"""DV-02 版本化身份：在冻结 identity_d06 的 11 个继承键之上追加扩展键（实算字节 SHA），生成新 64 位 dv_ext。

- 继承键：identity_d06.semantic_inputs(repo)（原固定路径、原强度，零改动）
- raw_snapshot_hash：identity_d06 同规则（九源 actual sha 的规范化 json）
- 扩展键（本阶段新实现的真实字节）：
    dwd_rep_d04_transform_sha256        etl/dwd_rep_d04/transform_dwd_rep_d04.py
    dwd_rep_d04_ddl_sha256              etl/dwd_rep_d04/ddl_dwd_fact_order_rep_d04.sql
    dwd_rep_d04_load_ext_sha256         etl/dwd_rep_d04/load_ext.py（会改物理数据的 loader）
    dwd_rep_d04_rendered_ddl_sha256     候选 DDL 渲染结果字节（实际渲染输入）
    dwd_rep_d04_identity_ext_sha256     本文件自身（_sha_self 规则同 identity_d06）
  键集（17）⊃ 旧键集（12）→ 同源同继承语义下 dv_ext 必 != 旧 dv。
- 产物（manifest/results）不进入任何 identity 输入 → 无自引用哈希。
- 不调用 compute_data_version / candidate_target / resolve_loaded_target；不猴补。
"""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PKG = Path(__file__).resolve().parent

TRANSFORM = PKG / "transform_dwd_rep_d04.py"
DDL_FRAGMENT = PKG / "ddl_dwd_fact_order_rep_d04.sql"
LOAD_EXT = PKG / "load_ext.py"
FROZEN_TRANSFORM = REPO / "etl/d06_transform_dq.py"
FROZEN_DDL = REPO / "warehouse/sql/doris/ddl_commerce_dw.sql"

EXT_KEYS = (
    "dwd_rep_d04_transform_sha256",
    "dwd_rep_d04_ddl_sha256",
    "dwd_rep_d04_load_ext_sha256",
    "dwd_rep_d04_rendered_ddl_sha256",
    "dwd_rep_d04_identity_ext_sha256",
)


class IdentityExtError(Exception):
    pass


def _sha_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def _sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _sha_self() -> str:
    return _sha_file(Path(__file__).resolve())


# ---------------------------------------------------------------------------
# 冻结 INSERT 语句提取（只读 AST；dwd_fact_order 由本阶段 D04 实现替换）
# ---------------------------------------------------------------------------
def frozen_inserts() -> list[dict]:
    """从冻结 etl/d06_transform_dq.py 提取 14 条 INSERT（按行号序）。不执行、不改写。"""
    tree = ast.parse(FROZEN_TRANSFORM.read_text(encoding="utf-8"))
    out = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in ("execute", "executemany")
            and node.args
        ):
            a = node.args[0]
            if (
                isinstance(a, ast.Constant)
                and isinstance(a.value, str)
                and a.value.lstrip().upper().startswith("INSERT INTO")
            ):
                tgt = a.value.lstrip().split()[2].split("(")[0].strip()
                out.append(
                    {
                        "lineno": node.lineno,
                        "method": node.func.attr,
                        "target": tgt,
                        "sql": a.value,
                        "sha256": _sha_bytes(a.value.encode("utf-8")),
                        # 冻结调用的实参表达式（如 (BATCH_ID,) / vals）——复用时必须同样绑定
                        "params": [ast.unparse(x) for x in node.args[1:]],
                    }
                )
    out.sort(key=lambda x: x["lineno"])
    return out


# ---------------------------------------------------------------------------
# 候选 dwd_fact_order DDL：冻结 DDL 的 dwd_fact_order 段 + 两列语义修正
# ---------------------------------------------------------------------------
def _frozen_dwd_fact_order_ddl() -> str:
    """从冻结 ddl_commerce_dw.sql 截取 CREATE TABLE dwd_fact_order 段（到下一个 CREATE 或文件尾）。"""
    text = FROZEN_DDL.read_text(encoding="utf-8")
    key = "CREATE TABLE `dwd_fact_order` ("
    i = text.find(key)
    if i < 0:
        raise IdentityExtError("frozen DDL: dwd_fact_order 段未找到")
    j = text.find("CREATE TABLE", i + len(key))
    seg = text[i:] if j < 0 else text[i:j]
    # 段尾截到导出形态的 ";;"（不含其后的 "-- [next]" 注释行）；不改段内任何字节
    k = seg.find(";;")
    if k < 0:
        raise IdentityExtError("frozen DDL: dwd_fact_order 段尾 ';;' 未找到")
    return seg[: k + 2]


def render_candidate_dwd_fact_order_ddl() -> tuple[str, dict]:
    """渲染候选 dwd_fact_order DDL：rep_review_score 改为 D04 代表评分并加列注释；
    新增 rep_review_score_max（原 MAX 口径，显式诊断列）。其余列/属性原样。
    返回 (ddl_text, provenance)。"""
    frag = DDL_FRAGMENT.read_text(encoding="utf-8")
    seg = _frozen_dwd_fact_order_ddl()
    rep_line_old = "`rep_review_score` double NULL,"
    if seg.count(rep_line_old) != 1:
        raise IdentityExtError("frozen DDL: rep_review_score 列定义形态与预期不符")
    # 从片段文件读取两列定义（保证渲染输入=本阶段受控文件）
    new_cols = [line.strip() for line in frag.splitlines() if line.strip().startswith("`rep_review_score")]
    if len(new_cols) != 2:
        raise IdentityExtError("ddl fragment: 须恰含 rep_review_score 与 rep_review_score_max 两列")
    # rep_line_old 不含行首缩进：原行的 2 空格缩进自然保留给第一列；后续列补同样的 2 空格
    # （真实运行实测：缩进不一致会被 G10 建后复核判为漂移——两次尝试被正确拒绝并保留）
    rendered = seg.replace(rep_line_old, "\n".join([new_cols[0]] + ["  " + line for line in new_cols[1:]]))
    prov = {
        "frozen_ddl_sha256": _sha_file(FROZEN_DDL),
        "frozen_segment_sha256": _sha_bytes(seg.encode()),
        "fragment_sha256": _sha_file(DDL_FRAGMENT),
        "rendered_sha256": _sha_bytes(rendered.encode()),
        "changed_lines": 1,
        "replaced_by": new_cols,
    }
    return rendered, prov


# ---------------------------------------------------------------------------
# 扩展身份
# ---------------------------------------------------------------------------
def semantic_inputs_ext(repo: Path = REPO) -> dict:
    """11 继承键（identity_d06 原函数）+ 5 扩展键（实算字节 SHA）。"""
    import sys

    if str(repo / "etl") not in sys.path:
        sys.path.insert(0, str(repo / "etl"))
    import identity_d06 as I

    inputs = dict(I.semantic_inputs(repo))
    rendered, _ = render_candidate_dwd_fact_order_ddl()
    inputs["dwd_rep_d04_transform_sha256"] = _sha_file(TRANSFORM)
    inputs["dwd_rep_d04_ddl_sha256"] = _sha_file(DDL_FRAGMENT)
    inputs["dwd_rep_d04_load_ext_sha256"] = _sha_file(LOAD_EXT)
    inputs["dwd_rep_d04_rendered_ddl_sha256"] = _sha_bytes(rendered.encode("utf-8"))
    inputs["dwd_rep_d04_identity_ext_sha256"] = _sha_self()
    return inputs


def compute_data_version_ext(repo: Path = REPO, precheck: dict | None = None) -> tuple[str, dict]:
    """(dv_ext, det)。raw_snapshot_hash 与 dv 的序列化规则与 identity_d06 逐字相同。"""
    import sys

    if str(repo / "etl") not in sys.path:
        sys.path.insert(0, str(repo / "etl"))
    import identity_d06 as I

    pre = precheck or I.precheck_sources(repo)
    if not pre["all_match"]:
        bad = [k for k, v in pre["per_file"].items() if not v["match"]]
        raise IdentityExtError(f"SOURCE DRIFT: {bad}——阻断")
    inputs = semantic_inputs_ext(repo)
    inputs["raw_snapshot_hash"] = hashlib.sha256(
        json.dumps({k: v["actual"] for k, v in pre["per_file"].items()}, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    dv = hashlib.sha256(json.dumps(inputs, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return dv, {"inputs": inputs, "precheck": pre}


def derive_target(dv_ext: str, generation: str) -> str:
    """复用 identity_d06.derive_generation_db（primary=base；rehearsal_b=base_r01；枚举外拒绝）。"""
    import sys

    if str(REPO / "etl") not in sys.path:
        sys.path.insert(0, str(REPO / "etl"))
    import identity_d06 as I

    return I.derive_generation_db(dv_ext, generation)


def expected_implementation_keys() -> tuple[str, ...]:
    """manifest.implementation_inputs 的整套预期键（与 verify 逐项相等；不只检查存在）。"""
    return (
        "load_ext_sha256",
        "transform_dwd_rep_d04_sha256",
        "ddl_dwd_fact_order_rep_d04_sha256",
        "identity_ext_sha256",
        "rendered_ddl_sha256",
        "verify_manifest_ext_sha256",
        "dq10_ext_sha256",
        "candidate_client_sha256",
    )


def implementation_actual_sha() -> dict:
    """当前文件实算 SHA（按 expected_implementation_keys 同名映射）。"""
    m = {
        "load_ext_sha256": _sha_file(LOAD_EXT),
        "transform_dwd_rep_d04_sha256": _sha_file(TRANSFORM),
        "ddl_dwd_fact_order_rep_d04_sha256": _sha_file(DDL_FRAGMENT),
        "identity_ext_sha256": _sha_self(),
        "verify_manifest_ext_sha256": _sha_file(PKG / "verify_manifest_ext.py")
        if (PKG / "verify_manifest_ext.py").is_file()
        else None,
        "dq10_ext_sha256": _sha_file(PKG / "dq10_ext.py") if (PKG / "dq10_ext.py").is_file() else None,
        "candidate_client_sha256": _sha_file(REPO / "services/m4_doris_client_cand.py")
        if (REPO / "services/m4_doris_client_cand.py").is_file()
        else None,
    }
    rendered, _ = render_candidate_dwd_fact_order_ddl()
    m["rendered_ddl_sha256"] = _sha_bytes(rendered.encode("utf-8"))
    return m
