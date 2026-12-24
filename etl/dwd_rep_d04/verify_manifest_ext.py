"""DV-02 统一校验入口：loader / transform / DQ10 每个入口在动手前都调用同一函数核对同一目标。

只用允许复用的纯函数：identity_d06.semantic_inputs（经 identity_ext）/ precheck_sources /
derive_generation_d06；不调用 compute_data_version / candidate_target / resolve_loaded_target /
bind_manifest；不猴补。

检查（任一不符 → VerifyError（SystemExit 子类），不连接）：
  G1 代次 ∈ GENERATIONS（且 == expect_generation 若给定）
  G2 manifest.db == derive_generation_db(dv_ext, gen)         关联错目标 / 假目标
  G3 manifest.data_version == dv_ext（当前实算）              版本
  G4 identity_inputs：缺键拒、未知键拒、逐键 == 当前实算       语义输入（字节相符，非键存在）
  G5 九源：manifest.tables 键集 == precheck 9 表名；每表 source_file_sha256 == 文件实算 == precheck actual
  G6 implementation_inputs：整套预期键逐项 == 当前文件实算 SHA（不只检查存在）
  G7 已完成批次证据：events 全 ok；每表 loaded_sum == source_logical_rows；无 INTERRUPTED
  G8 目标 != 主库 / active 物理库 / PROTECTED；assert_target_writable（release state 合法）
  （可选，连接后）G9 候选库 PHYSICAL_23 真实落表
  （连接后）G10 DDL 计划强校验：manifest.ddl_plan_sha256 == 由当前主库 live DDL + 候选渲染重算的计划 SHA；
            sidecar 文件 SHA == manifest.ddl_sidecar.sha256；候选库每表 SHOW CREATE（规范化）== 计划逐表 SHA（漂移/多表/少表拒）
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PKG = Path(__file__).resolve().parent
for _p in (str(REPO / "etl"), str(PKG), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import dwd_rep_d04.identity_ext as X  # noqa: E402
import identity_d06 as I  # noqa: E402 — 仅纯函数

CAND_DB_RE = re.compile(r"^commerce_dw_cand_g[0-9a-f]{12}(_r01)?$")
PHYSICAL_23 = (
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
)
ODS_9 = (
    "ods_orders",
    "ods_order_items",
    "ods_order_payments",
    "ods_order_reviews",
    "ods_customers",
    "ods_products",
    "ods_sellers",
    "ods_geolocation",
    "ods_category_translation",
)


class VerifyError(SystemExit):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:400])
        self.code = code
        self.detail = detail


@dataclass
class VerifiedTarget:
    db: str
    dv_ext: str
    generation: str
    manifest: dict
    det: dict


def _active_physical_db(repo: Path) -> str | None:
    p = repo / "docs/implementation/D06/active_data_version.json"
    if p.is_file():
        try:
            return json.loads(p.read_text(encoding="utf-8")).get("physical_db")
        except ValueError:
            return None
    return None


def verify_manifest_ext(
    repo: Path,
    manifest_path: str | Path,
    *,
    expect_generation: str | None = None,
    cur_factory=None,
    det_precomputed: tuple | None = None,
) -> VerifiedTarget:
    repo = Path(repo)
    mp = Path(manifest_path)
    if not mp.is_file():
        raise VerifyError("manifest_missing", str(mp))
    try:
        m = json.loads(mp.read_text(encoding="utf-8"))
    except ValueError as err:
        raise VerifyError("manifest_corrupt", str(mp)) from err

    # 当前实算身份（dv_ext / inputs / precheck）
    if det_precomputed is not None:
        dv_ext, det = det_precomputed
    else:
        try:
            dv_ext, det = X.compute_data_version_ext(repo)
        except X.IdentityExtError as e:
            raise VerifyError("source_drift", str(e)) from e

    # G1 代次
    gen = m.get("physical_generation_id")
    if gen not in I.GENERATIONS:
        raise VerifyError("bad_generation", repr(gen))
    if expect_generation is not None and gen != expect_generation:
        raise VerifyError("generation_mismatch", f"{gen} != {expect_generation}")

    # G2/G3 目标与版本
    db_expect = I.derive_generation_db(dv_ext, gen)
    if not CAND_DB_RE.fullmatch(str(m.get("db", ""))):
        raise VerifyError("db_shape", str(m.get("db")))
    if m.get("db") != db_expect:
        raise VerifyError("target_mismatch", f"manifest.db={m.get('db')} derive={db_expect}")
    if str(m.get("data_version")) != dv_ext:
        raise VerifyError("version_mismatch", f"manifest={str(m.get('data_version'))[:16]} current={dv_ext[:16]}")

    # G4 语义输入：完整扩展键集逐键实算相符
    lm = m.get("identity_inputs") or {}
    missing = [k for k in det["inputs"] if k not in lm]
    if missing:
        raise VerifyError("missing_identity_keys", ",".join(missing))
    extra = [k for k in lm if k not in det["inputs"]]
    if extra:
        raise VerifyError("unknown_identity_keys", ",".join(extra))
    bad = [k for k, v in det["inputs"].items() if str(lm.get(k)) != str(v)]
    if bad:
        raise VerifyError("semantic_hash_mismatch", ",".join(bad))

    # G5 九源精确全量
    tables = m.get("tables") or {}
    if set(tables) != set(ODS_9):
        raise VerifyError("nine_sources_keyset", f"manifest={sorted(tables)} expected={sorted(ODS_9)}")
    per = det["precheck"]["per_file"]
    src_map = {k: v for k, v in per.items()}
    # precheck 键（customers/geolocation/...）与 ODS 表名映射：按 loader TABLES 的源文件名对齐
    import d06_load_doris as L  # noqa: E402 — 只读 TABLES 常量

    file_to_precheck = {
        "olist_customers_dataset.csv": "customers",
        "olist_geolocation_dataset.csv": "geolocation",
        "olist_orders_dataset.csv": "orders",
        "olist_order_items_dataset.csv": "order_items",
        "olist_order_payments_dataset.csv": "order_payments",
        "olist_order_reviews_dataset.csv": "order_reviews",
        "olist_products_dataset.csv": "products",
        "olist_sellers_dataset.csv": "sellers",
        "product_category_name_translation.csv": "category_translation",
    }
    for t, te in tables.items():
        fname = L.TABLES[t][0]
        actual = X._sha_file(repo / "big_data" / fname)
        pk = file_to_precheck[fname]
        if te.get("source_file") != f"big_data/{fname}":
            raise VerifyError("source_path_mismatch", f"{t}:{te.get('source_file')}")
        if (
            te.get("source_file_sha256") != actual
            or src_map[pk]["actual"] != actual
            or src_map[pk]["expected"] != actual
        ):
            raise VerifyError("source_drift", t)

    # G6 实现清单：整套预期键逐项 == 实算
    ii = m.get("implementation_inputs") or {}
    actual_impl = X.implementation_actual_sha()
    for k in X.expected_implementation_keys():
        if k not in ii:
            raise VerifyError("missing_implementation_inputs", k)
        if actual_impl.get(k) is None:
            raise VerifyError("implementation_file_missing", k)
        if str(ii[k]) != str(actual_impl[k]):
            raise VerifyError("implementation_sha_mismatch", k)

    # G7 已完成批次证据
    ev = m.get("events") or []
    bad_ev = [e for e in ev if not e.get("ok")]
    if bad_ev:
        raise VerifyError("batch_events_not_ok", f"{len(bad_ev)} not ok")
    for t, te in tables.items():
        loaded = 0
        for ch in te.get("chunks") or []:
            loaded += int((ch.get("response") or {}).get("NumberLoadedRows", 0) or 0)
        if loaded != te.get("source_logical_rows"):
            raise VerifyError("batch_incomplete", f"{t}: loaded={loaded} src={te.get('source_logical_rows')}")
    if m.get("interrupted"):
        raise VerifyError("batch_interrupted", str(m.get("interrupted")))

    # G8 目标边界（连接前）
    if m.get("db") == "commerce_dw":
        raise VerifyError("target_protected", "commerce_dw")
    if m.get("db") in L.PROTECTED:
        raise VerifyError("target_protected", str(m.get("db")))
    act = _active_physical_db(repo)
    if act and m.get("db") == act:
        raise VerifyError("target_is_active", str(act))
    import d06_release as R  # noqa: E402 — assert_target_writable 只读 release state

    R.assert_target_writable(repo, str(m.get("db")))

    # G9（可选）真实落表
    if cur_factory is not None:
        cur = cur_factory()
        cur.execute(f"SHOW TABLES FROM {m['db']}")
        have = {r[0] for r in cur.fetchall()}
        miss = [t for t in PHYSICAL_23 if t not in have]
        if miss:
            raise VerifyError("physical_objects_incomplete", ",".join(miss))
        # G10 DDL 计划强校验（连接后）
        import dwd_rep_d04.load_ext as _LE

        plan = _LE.plan_candidate_ddl(cur, str(m["db"]))
        if str(m.get("ddl_plan_sha256")) != plan["plan_sha256"]:
            raise VerifyError(
                "ddl_plan_mismatch",
                f"manifest={str(m.get('ddl_plan_sha256'))[:16]} recomputed={plan['plan_sha256'][:16]}（主库 DDL 或候选渲染漂移）",
            )
        sc = m.get("ddl_sidecar") or {}
        scp = Path(str(sc.get("path", "")))
        if not scp.is_file():
            raise VerifyError("ddl_sidecar_missing", str(scp))
        if X._sha_file(scp) != sc.get("sha256"):
            raise VerifyError("ddl_sidecar_sha_mismatch", str(scp))
        sc_doc = json.loads(scp.read_text(encoding="utf-8"))
        if sc_doc.get("plan_sha256") != plan["plan_sha256"] or {
            t: e["sha256"] for t, e in sc_doc["tables"].items()
        } != {t: e["sha256"] for t, e in plan["tables"].items()}:
            raise VerifyError("ddl_sidecar_content_mismatch", "sidecar tables != recomputed plan")
        st = _LE.verify_existing_candidate_structure(cur, str(m["db"]), plan)
        if not st["ok"]:
            raise VerifyError(
                "candidate_structure_drift", f"extra={st['extra']} missing={st['missing']} drift={st['drift']}"
            )

    return VerifiedTarget(db=str(m["db"]), dv_ext=dv_ext, generation=str(gen), manifest=m, det=det)
