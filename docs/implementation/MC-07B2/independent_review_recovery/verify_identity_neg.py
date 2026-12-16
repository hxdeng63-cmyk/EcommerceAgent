# -*- coding: utf-8 -*-
"""复审方零网络负向核：身份（隔离副本，物理+内容）/参数/注入/未知参/SQL 守卫层（受控 patch）。
断言：拒绝必须是显式守卫码（Core8Refused/SqlGuardError/TypeError），不得借 AttributeError 等意外异常。"""
import json
import unittest.mock as mock
from pathlib import Path

from vcommon import C8, HERE, REPO, QUAL, Factory0, FakeConn, ReachedConnection, chk, load, sha_file

S, E = "2018-06-01", "2018-07-01"
WM, WM2 = ("2018-06-15", E), (S, "2018-07-15")
BIND = REPO / C8.BINDING_REL
MAN_REL = load(C8.BINDING_REL)["parent"]["manifest"]


def outcome(fn):
    try:
        fn()
        return None, "no-refusal"
    except C8.Core8Refused as ex:
        return ex.code, "Core8Refused"
    except C8.SqlGuardError as ex:
        return ex.code, "SqlGuardError"
    except ReachedConnection:
        return None, "reached-connection"
    except Exception as ex:  # noqa: BLE001
        return None, type(ex).__name__


def refuse(name, code, **kw):
    f = Factory0()
    got, typ = outcome(lambda: C8.query_core8(connect_fn=f, **kw))
    return {"name": name, "expect": code, "got": got, "exc": typ, "factory_calls": f.calls,
            "ok": typ == "Core8Refused" and got == code and f.calls == 0}


def param_cases():
    c = [refuse(f"metric:{m!r}", "metric_invalid", metric=m, start=S, end=E)
         for m in ("M99", "m01", "M01 ", "M08", "", None, 1, ["M01"], b"M01")]
    c += [refuse(f"group:{met}:{g!r}", "group_not_supported_for_metric", metric=met, start=S, end=E, group=g)
          for met, g in (("M15", "month"), ("M16", "month"), ("M10", "scalar"), ("M11", "scalar"), ("M01", "week"),
                         ("M01", "day"), ("M01", "MONTH"), ("M01", ""), ("M01", None), ("M13", 1))]
    c += [refuse(f"window:{a!r}..{b!r}"[:70], code, metric="M01", start=a, end=b) for a, b, code in (
        (E, S, "calendar_invalid"), (S, S, "calendar_invalid"), ("2018-6-1", E, "window_invalid"), (None, E, "window_invalid"),
        (Path("x"), E, "window_invalid"), (20180601, E, "window_invalid"), ("2018-02-30", E, "window_invalid"),
        (S, "", "window_invalid"), (S, S + "T00:00:00", "window_invalid"), (S + "' OR 1=1 -- ", E, "window_invalid"),
        (S, E + "'; DROP TABLE x -- ", "window_invalid"))]
    c += [refuse(f"month_aligned:{met}:{w}", "window_not_month_aligned", metric=met, start=w[0], end=w[1], group="month")
          for met in ("M10", "M11") for w in (WM, WM2)]
    c += [refuse(f"category:{cat!r}"[:60], "category_invalid", metric="M11", start=S, end=E, group="month", category=cat)
          for cat in ("x'y", "a; DROP", "cat egory", "Cat_A", "cat--", "abc\n", "", "a" * 65, 1, ["x"], b"x")]
    c += [refuse(f"category_wrong_metric:{met}", "category_not_supported_for_metric", metric=met, start=S, end=E,
                 group="month" if met in C8.MONTH_ONLY else "scalar", category="x")
          for met in ("M01", "M02", "M04", "M10", "M13", "M15", "M16")]
    return c


def unknown_kw_cases():
    out = []
    for kw in ({"foo": 1}, {"db": "commerce_dw"}, {"sql": "SELECT 1"}, {"table": "x"}, {"path": "y"}, {"limit": 10},
               {"cand_db": "commerce_dw"}):
        f = Factory0()
        try:
            C8.query_core8(metric="M01", start=S, end=E, connect_fn=f, **kw)
            got = "no-error"
        except TypeError as ex:
            got = f"TypeError:{ex}"
        except Exception as ex:  # noqa: BLE001
            got = type(ex).__name__
        out.append({"name": f"unknown_kw:{list(kw)[0]}", "got": got[:80], "factory_calls": f.calls,
                    "ok": got.startswith("TypeError") and f.calls == 0})
    f = Factory0()
    try:
        C8.query_core8("M01", S, E, "scalar", None, f, 1)
        out.append({"name": "extra_positional", "got": "no-error", "ok": False})
    except TypeError as ex:
        out.append({"name": "extra_positional", "got": f"TypeError:{ex}"[:80], "factory_calls": f.calls, "ok": f.calls == 0})
    return out


def mk_fixture(root, bmut=None, mmut=None, drop_b=False, drop_m=False, bind_bytes=None):
    """在复审目录内镜像绑定+父 manifest 副本并按用例篡改；返回被篡改绑定副本的 sha（供受控 patch 钉值）。"""
    b = load(C8.BINDING_REL)
    if bmut:
        bmut(b)
    if not drop_b:
        bp = root / C8.BINDING_REL
        bp.parent.mkdir(parents=True, exist_ok=True)
        bp.write_bytes(bind_bytes if bind_bytes is not None else (json.dumps(b).encode() if bmut else BIND.read_bytes()))
    mrel = Path(b["parent"]["manifest"])
    if not drop_m and not mrel.is_absolute() and ".." not in mrel.parts:
        m, mp = load(MAN_REL), root / mrel
        if mmut:
            mmut(m)
        mp.parent.mkdir(parents=True, exist_ok=True)
        # 未篡改=原字节拷贝（sha 必须等于绑定钉值）；篡改用例才重序列化
        mp.write_bytes(m.pop("__bytes__", None) or (json.dumps(m).encode() if mmut else (REPO / MAN_REL).read_bytes()))
        if b.get("__rehash_manifest__"):  # 用例：绑定里的 manifest sha 同步为被篡改副本 → 逼出内容层校验
            b["parent"]["manifest_sha256"] = sha_file(mp)
            (root / C8.BINDING_REL).write_bytes(json.dumps(b).encode())
    return sha_file(root / C8.BINDING_REL) if (bmut and not drop_b) else None


Z = "0" * 64


def identity_cases():
    setdb = lambda v: (lambda d, k, v=v: d.__setitem__(k, v))  # noqa: E731
    return [
        ("binding_missing", "binding_missing", dict(drop_b=True)),
        ("binding_bytes_tampered", "binding_sha_mismatch", dict(bind_bytes=BIND.read_bytes() + b"\n")),
        ("binding_wrong_db", "parent_manifest_content_mismatch", dict(bmut=lambda b: b["parent"].__setitem__("db", "commerce_dw"))),
        ("binding_wrong_dv", "parent_manifest_content_mismatch", dict(bmut=lambda b: b["parent"].__setitem__("data_version", Z))),
        ("binding_wrong_manifest_sha", "parent_manifest_sha_mismatch", dict(bmut=lambda b: b["parent"].__setitem__("manifest_sha256", Z))),
        ("manifest_physical_tampered", "parent_manifest_sha_mismatch",
         dict(mmut=lambda m: m.__setitem__("__bytes__", json.dumps(m).encode() + b"\n"))),
        ("manifest_content_db_tampered", "parent_manifest_content_mismatch",
         dict(bmut=lambda b: b.__setitem__("__rehash_manifest__", True), mmut=lambda m: m.__setitem__("db", "x"))),
        ("manifest_content_dv_tampered", "parent_manifest_content_mismatch",
         dict(bmut=lambda b: b.__setitem__("__rehash_manifest__", True), mmut=lambda m: m.__setitem__("data_version", Z))),
        ("manifest_missing", "parent_manifest_missing", dict(drop_m=True)),
        ("binding_access_write", "parent_access_not_readonly", dict(bmut=lambda b: b["parent"].__setitem__("access", "write"))),
        ("manifest_path_escape", "parent_manifest_path_invalid",
         dict(bmut=lambda b: b["parent"].__setitem__("manifest", "docs/../../escape.json"))),
        ("manifest_path_absolute", "parent_manifest_path_invalid",
         dict(bmut=lambda b: b["parent"].__setitem__("manifest", "C:/Windows/win.ini"))),
    ]


def _lproot(p):
    """隔离副本根仍在复审目录内；仅因 cwd 深层相对路径超 MAX_PATH 而加 \\\\?\\ 长路径前缀（系统未开长路径）。"""
    p = p.resolve()
    assert HERE.resolve() in p.parents, "fixture root must stay inside reviewer dir"
    return Path("\\\\?\\" + str(p))


def identity_neg(res):
    fx = HERE / "fixture_identity"
    for name, code, kw in identity_cases():
        root = _lproot(fx / name)
        pin = mk_fixture(root, **kw)
        bad = []
        for met in C8.METRICS:
            f = Factory0()
            with mock.patch.object(C8, "REPO", root), \
                    mock.patch.object(C8, "BINDING_SHA_EXPECTED", pin or C8.BINDING_SHA_EXPECTED):
                got, typ = outcome(lambda: C8.query_core8(met, S, E, "month" if met in C8.MONTH_ONLY else "scalar", connect_fn=f))
            if not (typ == "Core8Refused" and got == code and f.calls == 0):
                bad.append([met, typ, got, f.calls])
        res.append({"name": name, "expect": code, "pin_patched_to_reach_content_layer": pin is not None,
                    "fixture_root": str(root), "metrics": 8, "bad": bad, "ok": not bad})
    conn, root = FakeConn(), _lproot(fx / "_pristine_control")
    mk_fixture(root)  # 对照：未篡改隔离副本 → 守卫放行到假连接并恰好执行 1 条
    with mock.patch.object(C8, "REPO", root):
        C8.query_core8("M01", S, E, connect_fn=lambda: conn)
    res.append({"name": "pristine_copy_control_reaches_connection", "ok": conn.opens == 1 and len(conn.cur.executed) == 1,
                "executed": len(conn.cur.executed)})


XDB = "commerce_dw_cand_g020e8ef8380b"
M01 = "SELECT SUM(i.price) FROM {P}.`dwd_fact_order_item` i JOIN {P}.`dwd_fact_order` o ON o.order_id=i.order_id WHERE o.order_status='delivered'"


def sql_layer_neg(checks):
    db = C8._verified_parent()["db"]
    P, X = f"`{db}`", f"`{XDB}`"
    cases = [("whitelist_emptied", "M01", "NON_WHITELIST_OBJECT", None, "objects"),
             ("cross_db_main", "M01", "NON_WHITELIST_DB", M01.format(P="`commerce_dw`"), "_build_sql"),
             ("cross_db_other_candidate", "M01", "NON_WHITELIST_DB", M01.format(P=X), "_build_sql"),
             ("non_whitelist_object_same_db", "M01", "NON_WHITELIST_OBJECT", f"SELECT COUNT(*) FROM {P}.`dws_sales_monthly_v1`", "_build_sql"),
             ("non_whitelist_object_review", "M01", "NON_WHITELIST_OBJECT", f"SELECT COUNT(*) FROM {P}.`dwd_fact_review`", "_build_sql"),
             ("three_part_name", "M01", "THREE_PART_NAME", f"SELECT COUNT(*) FROM internal.{P}.`dwd_fact_order`", "_build_sql"),
             ("multi_statement", "M01", "MULTI_STATEMENT", M01.format(P=P) + f"; DROP TABLE {P}.`dwd_fact_order`", "_build_sql"),
             ("write_statement", "M01", "TOP_LEVEL_NOT_READONLY", f"DELETE FROM {P}.`dwd_fact_order`", "_build_sql"),
             ("show_tables", "M01", "TOP_LEVEL_NOT_READONLY", f"SHOW TABLES FROM {P}", "_build_sql"),
             ("no_approved_reference", "M01", "NO_APPROVED_REFERENCE", "SELECT 1", "_build_sql"),
             ("m10_path_cross_db", "M10", "NON_WHITELIST_DB", M01.format(P=X), "_m10_series_sql"),
             ("m11_path_cross_db", "M11", "NON_WHITELIST_DB", M01.format(P=X), "_build_sql"),
             ("template_path_cross_db", "M13", "NON_WHITELIST_DB", M01.format(P=X), "_template_sql")]
    out, ret = [], {"_build_sql": lambda s: s, "_m10_series_sql": lambda s: (s, "2018-05-01"),
                    "_template_sql": lambda s: (s, {"template": "x", "template_sha256": "0" * 64})}
    for name, met, code, sql, target in cases:
        conn = FakeConn()
        ctx = mock.patch.object(C8, "CORE8_OBJECTS", frozenset()) if target == "objects" \
            else mock.patch.object(C8, target, return_value=ret[target](sql))
        with ctx:
            got, typ = outcome(lambda: C8.query_core8(met, S, E, "month" if met in C8.MONTH_ONLY else "scalar", connect_fn=lambda: conn))
        out.append({"name": name, "metric": met, "expect": code, "got": got, "exc": typ, "connect_opens": conn.opens,
                    "executes": len(conn.cur.executed), "ok": typ == "SqlGuardError" and got == code and not conn.cur.executed})
    chk(checks, "sql_layer_all_refused_zero_execute", all(x["ok"] for x in out), [x["name"] for x in out if not x["ok"]])
    return out


def capture_sql(checks):
    """正向守卫路径：8 指标×合法粒度经真实 sql_guard 放行，捕获将执行的 SQL+SHA（假连接，零网络）。"""
    db, out = C8._verified_parent()["db"], {}
    for met in C8.METRICS:
        for g in C8.GROUP_OK[met]:
            conn = FakeConn()
            C8.query_core8(met, S, E, g, "UNKNOWN" if met == "M11" else None, connect_fn=lambda c=conn: c)
            sqls = conn.cur.executed
            quals = set(QUAL.findall(sqls[0])) if sqls else set()
            w0 = C8._prev_ym(S[:7]) + "-01" if met == "M10" else S  # M10 序列窗自基期月起（基期仅作分母）
            ok = len(sqls) == 1 and ";" not in sqls[0] and bool(quals) and all(d == db and t in C8.CORE8_OBJECTS for d, t in quals) \
                and f">= '{w0}'" in sqls[0] and f"< '{E}'" in sqls[0]
            chk(checks, f"generated_sql_{met}_{g}", ok, {"n": len(sqls), "quals": sorted(quals)})
            out[f"{met}_{g}"] = {"sql_sha256": C8._sha_text(sqls[0]) if sqls else None, "sql": sqls[0] if sqls else None,
                                 "objects": sorted(f"{d}.{t}" for d, t in quals)}
    return out


def run():
    checks, R = [], {}
    R["param"] = param_cases()
    chk(checks, "param_negatives_factory0", all(x["ok"] for x in R["param"]), [x for x in R["param"] if not x["ok"]])
    R["unknown_kw"] = unknown_kw_cases()
    chk(checks, "unknown_kwargs_typeerror_not_dropped", all(x["ok"] for x in R["unknown_kw"]), [x for x in R["unknown_kw"] if not x["ok"]])
    R["identity"] = []
    identity_neg(R["identity"])
    chk(checks, "identity_negatives_factory0_8metrics", all(x["ok"] for x in R["identity"]), [x["name"] for x in R["identity"] if not x["ok"]])
    R["sql_layer"] = sql_layer_neg(checks)
    R["generated_sql"] = capture_sql(checks)
    R["summary"] = {"param": len(R["param"]), "param_failed": [x["name"] for x in R["param"] if not x["ok"]],
                    "unknown_kw": len(R["unknown_kw"]), "identity": len(R["identity"]),
                    "identity_failed": [x["name"] for x in R["identity"] if not x["ok"]],
                    "sql_layer": len(R["sql_layer"]), "sql_layer_failed": [x["name"] for x in R["sql_layer"] if not x["ok"]]}
    return checks, R
