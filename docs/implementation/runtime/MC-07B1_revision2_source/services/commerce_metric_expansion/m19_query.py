# -*- coding: utf-8 -*-
"""M19 只读运行查询（MC-07B1）：唯一 root 采纳事实绑定上的 S1-S4 语义实现。

公开接口（供后续 engine/bridge 调用）：
    query_m19(measure="theme_share"|"coverage", start="YYYY-MM-DD", end="YYYY-MM-DD",
              group="scalar"|"month", theme=None, source="rules_v2", connect_fn=None) -> dict

语义（MC-01 rev3 合同 + MC-05 rev2 批准 SQL S1-S4 + root 执行澄清 52c69545…）：
- 资格（分母域）：score_valid=1 AND 正文非空 TRIM；时间归属 review_creation_date∈[start,end)；
- S1 share·scalar：每主题 DISTINCT 键 ÷ 同窗同 source/run/规则已分类 DISTINCT 键（多标签和可>100%）；
- S2 share·month：逐月（窗口∩该月）分子/分母独立；
- S3 coverage·scalar：已分类 DISTINCT ÷ 全部资格 DISTINCT（单列，绝不以已分类 join 子集/rating 总体替代）；
- S4 coverage·month：逐月 eligible/labelled/coverage；
- 空约定：eligible=0→coverage NULL；eligible>0 且 labelled=0→coverage 0.0；
  share 分母 0→ratio NULL（此时无主题行）；月组仅含有资格记录的月份（契约注明）；
- 输出：theme/count/numerator/denominator/ratio；coverage 单列；完整 provenance（SQL 原文+sha、
  绑定元组、grain/window/filter/unit、行定位 result_index）；声明：规则投诉信号非人工 gold、
  未命中≠无投诉、coverage 非投诉发生率；不归一化、不默认饼图。

纪律：连接前完成全部身份守卫（绑定物理 SHA/父 manifest 字节+内容/规则 SHA/READY 精确路径+内容
+字节/构建器 as-built SHA/journal append-only 延伸核验）；不得 glob READY；不收任意
SQL/db/table/path；仅对绑定元组的全限定 SELECT；lineage 异常 fail-closed 不重导。
导入零连接（连接惰性建立）。
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

BINDING_REL = "docs/implementation/runtime/M19_ADOPTED_FACT_BINDING_V1.json"
BINDING_SHA_EXPECTED = "67078697857974f39598932fb77834e507d11fbf6c79ead06ceb2e9efd595b32"
ALLOWED_SOURCE = "rules_v2"
UNAVAILABLE_SOURCES = ("rules_v1", "human_gold")
MEASURES = ("theme_share", "coverage")
GROUPS = ("scalar", "month")
UNIT = {"theme_share": "ratio_of_classified_distinct_keys",
         "coverage": "ratio_of_eligible_distinct_keys"}


class M19QueryRefused(Exception):
    """连接前/查询期受控拒绝（具体错误码；不借 AttributeError 冒充守卫）。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}:{detail}")
        self.code = code
        self.detail = detail


# ---------------------------------------------------------------- 身份守卫（连接前）
def _sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _repo_rel(target: str, what: str) -> Path:
    """仅接受仓库内相对路径（拒绝穿越/绝对盘符）；返回解析后 Path。"""
    if not isinstance(target, str) or not target.strip():
        raise M19QueryRefused(f"{what}_invalid", repr(target)[:80])
    q = Path(target)
    if q.is_absolute() or ".." in q.parts:
        raise M19QueryRefused(f"{what}_invalid", target)
    p = (REPO / q).resolve(strict=False)
    if REPO.resolve(strict=False) not in p.parents and p != REPO.resolve(strict=False):
        raise M19QueryRefused(f"{what}_invalid", target)
    return p


def load_verified_binding() -> dict:
    """装载唯一 root 绑定并核验物理 SHA（每次查询现算——不缓存旧值）。"""
    p = _repo_rel(BINDING_REL, "binding_path")
    if not p.is_file():
        raise M19QueryRefused("binding_missing", str(p))
    sha = _sha_file(p)
    if sha != BINDING_SHA_EXPECTED:
        raise M19QueryRefused("binding_sha_mismatch", sha[:16])
    b = json.loads(p.read_text(encoding="utf-8"))
    for k in ("availability", "classification_source", "materialized_target", "parent",
               "ready_manifest", "journal", "code_sha256_map", "verified_fact_values"):
        if k not in b:
            raise M19QueryRefused("binding_field_missing", k)
    return b


def _verify_chain(b: dict) -> dict:
    """连接前全链核验：父 manifest/规则/构建器 as-built/READY 精确内容/journal 延伸。"""
    cs = b["classification_source"]
    if cs.get("source") != ALLOWED_SOURCE:
        raise M19QueryRefused("binding_source_invalid", str(cs.get("source")))
    rules_p = _repo_rel(cs["rules_path"], "rules_path")
    if _sha_file(rules_p) != cs["rules_sha256"]:
        raise M19QueryRefused("rules_sha_mismatch", cs["rules_path"])

    par = b["parent"]
    man_p = _repo_rel(par["manifest"], "parent_manifest_path")
    man_sha = _sha_file(man_p)
    if man_sha != par["manifest_sha256"]:
        raise M19QueryRefused("parent_manifest_sha_mismatch", man_sha[:16])
    man = json.loads(man_p.read_text(encoding="utf-8"))
    if man.get("db") != par["db"] or man.get("data_version") != par["data_version"]:
        raise M19QueryRefused("parent_manifest_content_mismatch", f"db={man.get('db')}")

    for rel, exp in b["code_sha256_map"].items():
        cp = _repo_rel(rel, "builder_code_path")
        if not cp.is_file() or _sha_file(cp) != exp:
            raise M19QueryRefused("builder_code_mismatch", rel)

    ready_p = _repo_rel(b["ready_manifest"], "ready_path")
    if not ready_p.is_file():
        raise M19QueryRefused("ready_missing", b["ready_manifest"])
    if _sha_file(ready_p) != b["ready_manifest_sha256"]:
        raise M19QueryRefused("ready_sha_mismatch", b["ready_manifest"])
    ready = json.loads(ready_p.read_text(encoding="utf-8"))
    mt = b["materialized_target"]
    if ready.get("status") != "READY" or ready.get("run_id") != mt["run_id"] \
            or ready.get("target") != f"{mt['derived_db']}.{mt['table']}":
        raise M19QueryRefused("ready_content_mismatch", str(ready.get("status")))

    # journal append-only 延伸核验：adoption SHA 必须等于 journal 某行前缀的哈希
    jp = _repo_rel(b["journal"], "journal_path")
    if not jp.is_file():
        raise M19QueryRefused("journal_missing", b["journal"])
    data = jp.read_bytes()
    ok_ext = False
    off = 0
    while off < len(data):
        nl = data.find(b"\n", off)
        if nl < 0:
            break
        off = nl + 1
        if hashlib.sha256(data[:off]).hexdigest() == b["journal_sha256_at_adoption"]:
            ok_ext = True
            break
    if not ok_ext:
        raise M19QueryRefused("journal_extension_invalid", b["journal"])
    return {"rules": rules_p, "parent_manifest": man_p, "ready": ready_p, "journal": jp,
            "themes": sorted(b["verified_fact_values"]["themes"])}


def _validate_params(measure, start, end, group, theme, source, themes) -> None:
    if not isinstance(measure, str) or measure not in MEASURES:
        raise M19QueryRefused("measure_invalid", repr(measure)[:60])
    if not isinstance(group, str) or group not in GROUPS:
        raise M19QueryRefused("group_invalid", repr(group)[:60])
    if not isinstance(source, str):
        raise M19QueryRefused("source_invalid", repr(source)[:60])
    if source in UNAVAILABLE_SOURCES:
        raise M19QueryRefused("source_unavailable",
                               f"{source} 不可用（root 已决策唯一来源={ALLOWED_SOURCE}）")
    if source != ALLOWED_SOURCE:
        raise M19QueryRefused("source_invalid", source)
    for name, v in (("start", start), ("end", end)):
        if isinstance(v, Path) or not isinstance(v, str):
            raise M19QueryRefused("window_invalid", f"{name}={v!r}")
        try:
            _dt.date.fromisoformat(v)
        except ValueError:
            raise M19QueryRefused("window_invalid", f"{name}={v}") from None
    if not (_dt.date.fromisoformat(start) < _dt.date.fromisoformat(end)):
        raise M19QueryRefused("calendar_invalid", f"{start}..{end}")
    if theme is not None:
        if isinstance(theme, Path) or not isinstance(theme, str) or theme not in themes:
            raise M19QueryRefused("theme_invalid", repr(theme)[:60])


# ---------------------------------------------------------------- 真实只读连接
def _real_connect():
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
                                    connection_timeout=30, charset="utf8mb4")


def _sha_text(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def _month_expr(alias: str = "r") -> str:
    return f"SUBSTR(CAST({alias}.review_creation_date AS CHAR), 1, 7)"


def _build_sqls(b: dict, measure: str, group: str, start: str, end: str,
                 theme: str | None) -> dict:
    """S1-S4 全限定 SQL（绑定元组字面量注入；月键='YYYY-MM' 字符串）。"""
    mt, cs, par = b["materialized_target"], b["classification_source"], b["parent"]
    fact = f"`{mt['derived_db']}`.`{mt['table']}`"
    parent = f"`{par['db']}`.`dwd_fact_review`"
    bind_cols = (f"t.source = '{ALLOWED_SOURCE}' AND t.rules_version = '{cs['rules_version']}' "
                  f"AND t.rules_sha256 = '{cs['rules_sha256']}' "
                  f"AND t.build_run_id = '{mt['run_id']}' "
                  f"AND t.upstream_data_version = '{par['data_version']}' "
                  f"AND t.upstream_manifest_sha256 = '{par['manifest_sha256']}' "
                  f"AND t.valid = 1")
    theme_f = f" AND t.theme = '{theme}'" if theme else ""
    win = f"r.review_creation_date >= '{start}' AND r.review_creation_date < '{end}'"
    elig = (f"r.score_valid = 1 AND r.review_comment_message IS NOT NULL "
             f"AND TRIM(r.review_comment_message) <> ''")
    mk = _month_expr()
    if group == "scalar":
        r_elig = f"SELECT r.review_key FROM {parent} r WHERE {elig} AND {win}"
        t_num = (f"SELECT t.review_key, t.theme FROM {fact} t "
                  f"JOIN ({r_elig}) re ON re.review_key = t.review_key "
                  f"WHERE {bind_cols}{theme_f}")
        t_cls = (f"SELECT DISTINCT t.review_key FROM {fact} t "
                  f"JOIN ({r_elig}) re ON re.review_key = t.review_key WHERE {bind_cols}")
        if measure == "theme_share":
            sql = (f"WITH r_e AS ({r_elig}), t_n AS ({t_num}), t_c AS ({t_cls}), "
                    f"d AS (SELECT COUNT(*) AS den FROM t_c) "
                    f"SELECT n.theme AS theme, COUNT(*) AS cnt, "
                    f"COUNT(DISTINCT n.review_key) AS numerator, d.den AS denominator, "
                    f"CASE WHEN d.den = 0 THEN NULL "
                    f"ELSE CAST(COUNT(DISTINCT n.review_key) AS DOUBLE) / d.den END AS ratio "
                    f"FROM t_n n CROSS JOIN d GROUP BY n.theme, d.den ORDER BY n.theme")
        else:
            sql = (f"WITH r_e AS ({r_elig}), t_c AS ({t_cls}) "
                    f"SELECT (SELECT COUNT(*) FROM t_c) AS labelled, "
                    f"(SELECT COUNT(DISTINCT review_key) FROM r_e) AS eligible, "
                    f"CASE WHEN (SELECT COUNT(DISTINCT review_key) FROM r_e) = 0 THEN NULL "
                    f"ELSE CAST((SELECT COUNT(*) FROM t_c) AS DOUBLE) "
                    f"/ (SELECT COUNT(DISTINCT review_key) FROM r_e) END AS coverage")
    else:
        r_elig = (f"SELECT r.review_key, {mk} AS month_key FROM {parent} r "
                   f"WHERE {elig} AND {win}")
        t_num = (f"SELECT re.month_key, t.review_key, t.theme FROM {fact} t "
                  f"JOIN ({r_elig}) re ON re.review_key = t.review_key "
                  f"WHERE {bind_cols}{theme_f}")
        t_cls = (f"SELECT DISTINCT re.month_key, t.review_key FROM {fact} t "
                  f"JOIN ({r_elig}) re ON re.review_key = t.review_key WHERE {bind_cols}")
        if measure == "theme_share":
            sql = (f"WITH r_e AS ({r_elig}), t_n AS ({t_num}), t_c AS ({t_cls}), "
                    f"d AS (SELECT month_key, COUNT(*) AS den FROM t_c GROUP BY month_key) "
                    f"SELECT n.month_key AS month_key, n.theme AS theme, COUNT(*) AS cnt, "
                    f"COUNT(DISTINCT n.review_key) AS numerator, d.den AS denominator, "
                    f"CASE WHEN d.den = 0 THEN NULL "
                    f"ELSE CAST(COUNT(DISTINCT n.review_key) AS DOUBLE) / d.den END AS ratio "
                    f"FROM t_n n JOIN d ON d.month_key = n.month_key "
                    f"GROUP BY n.month_key, n.theme, d.den "
                    f"ORDER BY n.month_key, n.theme")
        else:
            sql = (f"WITH r_e AS ({r_elig}), t_c AS ({t_cls}) "
                    f"SELECT e.month_key AS month_key, "
                    f"COUNT(DISTINCT c.review_key) AS labelled, "
                    f"COUNT(DISTINCT e.review_key) AS eligible, "
                    f"CASE WHEN COUNT(DISTINCT e.review_key) = 0 THEN NULL "
                    f"ELSE CAST(COUNT(DISTINCT c.review_key) AS DOUBLE) "
                    f"/ COUNT(DISTINCT e.review_key) END AS coverage "
                    f"FROM r_e e LEFT JOIN t_c c ON c.review_key = e.review_key "
                    f"GROUP BY e.month_key ORDER BY e.month_key")
    # lineage 双守卫（fail-closed）：绑定同质 + 孤儿键（窗口无关全表）
    lineage = {
        "homogeneity": (f"SELECT COUNT(*) FROM {fact} t WHERE NOT ({bind_cols})"),
        "orphans": (f"SELECT COUNT(*) FROM {fact} t LEFT JOIN `{par['db']}`.`dwd_fact_review` r "
                     f"ON r.review_key = t.review_key "
                     f"WHERE r.review_key IS NULL AND {bind_cols}")}
    return {"main": sql, "lineage": lineage}


def _run(cur, sql: str):
    cur.execute(sql)
    cols = [d[0] for d in cur.description] if cur.description else []
    return cols, [list(r) for r in cur.fetchall()]


def query_m19(measure: str, start: str, end: str, group: str = "scalar",
              theme: str | None = None, source: str = ALLOWED_SOURCE,
              connect_fn=None) -> dict:
    """M19 只读查询主入口。返回 JSON 可序列化 dict（shape 见模块 docstring）。

    measure: "theme_share" | "coverage"；group: "scalar" | "month"；
    theme: 可选——仅过滤分子，绝不缩小已分类分母；source: 仅 rules_v2；
    connect_fn: 测试注入口（返回 DB-API 连接；生产缺省=真实只读连接）。
    """
    b = load_verified_binding()
    chain = _verify_chain(b)
    _validate_params(measure, start, end, group, theme, source, chain["themes"])
    sqls = _build_sqls(b, measure, group, start, end, theme)

    conn = (connect_fn() if connect_fn is not None else _real_connect())
    try:
        cur = conn.cursor()
        # lineage 守卫（查询期 fail-closed；不自动修/不重导）
        for name, lsql in sqls["lineage"].items():
            _, rows = _run(cur, lsql)
            if int(rows[0][0]) != 0:
                raise M19QueryRefused("lineage_mismatch", f"{name}={int(rows[0][0])}")
        cols, rows = _run(cur, sqls["main"])
    finally:
        try:
            conn.close()
        except Exception:
            pass

    mt, cs, par = b["materialized_target"], b["classification_source"], b["parent"]
    prov = {
        "binding_file": BINDING_REL, "binding_sha256": BINDING_SHA_EXPECTED,
        "source": ALLOWED_SOURCE, "rules_version": cs["rules_version"],
        "rules_sha256": cs["rules_sha256"], "run_id": mt["run_id"], "label": mt["label"],
        "fact_table": f"{mt['derived_db']}.{mt['table']}",
        "parent_db": par["db"], "parent_data_version": par["data_version"],
        "parent_manifest_sha256": par["manifest_sha256"],
        "ready_manifest": b["ready_manifest"], "ready_manifest_sha256": b["ready_manifest_sha256"],
        "grain": group, "window": {"start": start, "end": end, "right_open": True},
        "filters": {"theme": theme, "measure": measure},
        "time_attribution": "review_creation_date",
        "eligibility": "score_valid=1 AND body non-empty TRIM",
        "unit": UNIT[measure],
        "sql": sqls["main"], "sql_sha256": _sha_text(sqls["main"]),
        "lineage_checks": {k: _sha_text(v) for k, v in sqls["lineage"].items()},
        "empty_conventions": {
            "eligible_zero_coverage_null": True, "labelled_zero_coverage_0.0": True,
            "share_denominator_zero_ratio_null": True,
            "month_rows_only_where_eligible_records": True},
        "multi_label_sum_may_exceed_one": True,
        "statement": ("source=rules_v2 为规则投诉信号（非人工 gold）；未命中≠无投诉；"
                       "coverage=规则识别覆盖率非投诉发生率；不归一化、不默认饼图"),
    }
    out = {"measure": measure, "group": group,
            "window": {"start": start, "end": end}, "source": ALLOWED_SOURCE,
            "columns": cols, "rows": [], "provenance": prov}
    if measure == "theme_share":
        out["rows"] = [
            {"result_index": i,
             **{c: (float(v) if isinstance(v, float) else
                     (int(v) if isinstance(v, int) and not isinstance(v, bool) else v)
                     if c in ("cnt", "numerator", "denominator") else str(v))
                 for c, v in zip(cols, r)}}
            for i, r in enumerate(rows)]
        dens = {r[cols.index("denominator")] for r in rows} if rows else set()
        out["summary"] = {"theme_rows": len(rows),
                           "distinct_denominators": sorted({str(d) for d in dens})}
    else:
        vals = [{"result_index": i,
                  **{c: ((float(v) if v is not None else None) if c in ("coverage",) else
                         (int(v) if c in ("labelled", "eligible") else str(v)))
                      for c, v in zip(cols, r)}}
                 for i, r in enumerate(rows)]
        if group == "scalar":
            out["coverage"] = vals[0] if vals else None
        else:
            out["rows"] = vals
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="m19_query",
                                 description="M19 只读查询（唯一 root 事实绑定；S1-S4）")
    ap.add_argument("--measure", required=True, choices=list(MEASURES))
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--group", default="scalar", choices=list(GROUPS))
    ap.add_argument("--theme", default=None)
    args = ap.parse_args(argv)
    try:
        res = query_m19(args.measure, args.start, args.end, args.group, args.theme)
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0
    except M19QueryRefused as r:
        print(json.dumps({"refused": True, "code": r.code, "detail": r.detail},
                          ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
