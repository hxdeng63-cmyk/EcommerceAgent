"""隔离测试：针对 D06_transform_patch/etl.d06_transform_dq.py 的真实函数（非复制实现、非恒真）。

覆盖：oracle 真实数组字段形状、M10 policy-v2 旧版排除+2018-08 NULL 保留、M11 跨月不吞行+
parts==total、M15/x01 同均值不同计数粒度、任一 metric/DQ 失败或缺项 gate 拒绝、DQ10 pending
拒 publish、dim c!=k、active/主库拒绝、manifest 缺 batch_id 拒绝、伪 json_path 免疫。
运行：python -X utf8 test_d06_transform_patch.py（无 DB、无驱动依赖；临时目录内自建 fake repo）
"""

from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parents[2] / "etl"))

import importlib.util
import json
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parents[2] / "etl"
spec = importlib.util.spec_from_file_location("d06t", HERE / "d06_transform_dq.py")
d06t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d06t)  # 模块级零副作用：不连库、不读文件

S6 = d06t.SHARE6
PASS, FAIL = [], []


def check(name, cond, note=""):
    (PASS if cond else FAIL).append(name)
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f" — {note}" if note else ""))


def _m10_row(rev, comp, mom, cov):
    return {
        "revenue_this": Decimal(str(rev)),
        "comparable": comp,
        "mom_pct": None if mom is None else Decimal(str(mom)),
        "cur_coverage_status": cov,
    }


def base_docs():
    def sh(cat, total):
        return str((Decimal(cat) / Decimal(total)).quantize(Decimal("0.000001")))

    return {
        "v1_mysql": {
            "v1": {
                "m01_goods_revenue_delivered_brl": [{"goods_revenue_brl": "13221498.11"}],
                "m02_valid_delivered_orders": [{"valid_delivered_orders": "96478"}],
                "m04_avg_order_value_delivered_brl": [{"avg_order_value_brl": "137.041586"}],
                "m01_monthly_goods_revenue_delivered_brl": [
                    {"ym": "2016-09", "goods_revenue_brl": "134.97", "orders": "1"},
                    {"ym": "2017-02", "goods_revenue_brl": "234223.40", "orders": "1653"},
                    {"ym": "2018-07", "goods_revenue_brl": "867953.46", "orders": "6159"},
                    {"ym": "2018-08", "goods_revenue_brl": "838576.64", "orders": "6351"},
                ],
                "m11_category_sales_contribution": [
                    {
                        "ym": "2018-07",
                        "category": "watches_gifts",
                        "cat_rev": "69767.06",
                        "total_rev": "867953.46",
                        "share": sh("69767.06", "867953.46"),
                        "share_prev": None,
                        "delta_share_pp": None,
                    },
                    {
                        "ym": "2018-07",
                        "category": "health_beauty",
                        "cat_rev": "798186.40",
                        "total_rev": "867953.46",
                        "share": sh("798186.40", "867953.46"),
                        "share_prev": None,
                        "delta_share_pp": None,
                    },
                    {
                        "ym": "2018-08",
                        "category": "watches_gifts",
                        "cat_rev": "69767.06",
                        "total_rev": "838576.64",
                        "share": sh("69767.06", "838576.64"),
                        "share_prev": sh("69767.06", "867953.46"),
                        "delta_share_pp": "0.002776",
                    },
                    {
                        "ym": "2018-08",
                        "category": "health_beauty",
                        "cat_rev": "768809.58",
                        "total_rev": "838576.64",
                        "share": sh("768809.58", "838576.64"),
                        "share_prev": sh("798186.40", "867953.46"),
                        "delta_share_pp": "-0.002776",
                    },
                ],
                "m13_delivery_late_rate_strict": [
                    {
                        "late_orders": "6534",
                        "base_orders": "96470",
                        "excluded_missing_date": "8",
                        "excluded_unparsable_date": "0",
                        "excluded_time_anomaly": "0",
                    }
                ],
                "m15_representative_ds08_rule": [
                    {"avg_representative_ds08_rule": "4.0864", "orders_with_representative": "98673"}
                ],
                "x01_review_score_full_record_avg": [
                    {"avg_score_all_records": "4.0864", "review_rows": "99224", "distinct_orders": "98673"}
                ],
            }
        },
        "v1_source": {
            "m13": {
                "late": 6534,
                "base": 96470,
                "rate": "0.0677",
                "excluded": {"missing_date": 8, "time_anomaly": 0, "unparsable_date": 0},
            }
        },
        "m10_v2": {
            "policy_version": "comparability-policy-v2-conservative-tail",
            "key_rows": {
                "2018-07": {"revenue_this": "867953.46", "comparable": True, "mom_pct": "0.0139"},
                "2018-08": {"revenue_this": "838576.64", "comparable": False, "mom_pct": None},
            },
        },
        "coverage": {
            "months": {
                "2018-07": {"coverage_status": "full_in_sample"},
                "2018-08": {"coverage_status": "tail_coverage_unverified"},
            }
        },
        "m10_source": [
            {
                "ym": "2016-09",
                "revenue_this": "134.97",
                "comparable": False,
                "mom_pct": None,
                "cur_coverage_status": "sparse",
            },
            {
                "ym": "2017-02",
                "revenue_this": "234223.40",
                "comparable": True,
                "mom_pct": "1.0951",
                "cur_coverage_status": "full_in_sample",
            },
            {
                "ym": "2018-07",
                "revenue_this": "867953.46",
                "comparable": True,
                "mom_pct": "0.0139",
                "cur_coverage_status": "full_in_sample",
            },
            {
                "ym": "2018-08",
                "revenue_this": "838576.64",
                "comparable": False,
                "mom_pct": None,
                "cur_coverage_status": "tail_coverage_unverified",
            },
        ],
    }


def base_dor():
    m10 = {
        "2016-09": _m10_row("134.97", False, None, "sparse"),
        "2017-02": _m10_row("234223.40", True, "1.0951000000", "full_in_sample"),
        "2018-07": _m10_row("867953.46", True, "0.0139000000", "full_in_sample"),
        "2018-08": _m10_row("838576.64", False, None, "tail_coverage_unverified"),
    }
    m11_raw = {
        ("2018-07", "watches_gifts"): Decimal("69767.06"),
        ("2018-07", "health_beauty"): Decimal("798186.40"),
        ("2018-08", "watches_gifts"): Decimal("69767.06"),
        ("2018-08", "health_beauty"): Decimal("768809.58"),
    }
    totals = {"2018-07": Decimal("867953.46"), "2018-08": Decimal("838576.64")}
    return {
        "m01": Decimal("13221498.11"),
        "m02": 96478,
        "m04": Decimal("137.04"),
        "monthly": {
            "2016-09": {"revenue": Decimal("134.97"), "orders": 1},
            "2017-02": {"revenue": Decimal("234223.40"), "orders": 1653},
            "2018-07": {"revenue": Decimal("867953.46"), "orders": 6159},
            "2018-08": {"revenue": Decimal("838576.64"), "orders": 6351},
        },
        "m10": m10,
        "m10_chain": ["2017-02", "2018-07"],
        "m11": {k: {"cat_rev": v, "share": (v / totals[k[0]]).quantize(S6)} for k, v in m11_raw.items()},
        "m13": {
            "delivered_total": 96478,
            "missing_estimated": 0,
            "missing_delivered": 8,
            "time_anomaly": 0,
            "base": 96470,
            "late": 6534,
        },
        "m13_rate": Decimal("0.0677"),
        "m15": {"orders_with_representative": 98673, "avg": Decimal("4.0864")},
        "x01": {"review_rows": 99224, "distinct_orders": 98673, "avg": Decimal("4.0864")},
    }


# ---- T1 oracle 真实数组字段形状（m01_monthly 由数组行构造 dict；m11 键为 (ym,category) 元组） ----
docs = base_docs()
exp_m, ev_m = d06t.get_oracle(docs, "m01_monthly_goods_revenue_delivered_brl")
check(
    "T1a m01_monthly oracle 数组→按月 dict 含 revenue/orders",
    exp_m["2018-08"]["revenue"] == Decimal("838576.64") and exp_m["2018-08"]["orders"] == 6351 and ev_m["rows"] == 4,
)
exp_11, ev_11 = d06t.get_oracle(docs, "m11_category_sales_contribution")
check(
    "T1b m11 oracle 键=(ym,category) 且字段为 cat_rev/total_rev/share（非 contribution/goods_revenue_brl）",
    ("2018-08", "watches_gifts") in exp_11
    and exp_11[("2018-08", "watches_gifts")]["cat_rev"] == Decimal("69767.06")
    and set(exp_11[("2018-08", "watches_gifts")].keys()) == {"cat_rev", "total_rev", "share"},
)
check(
    "T1c 全 9 metric get_oracle 均可解析（批准结构显式选择）",
    all([d06t.get_oracle(docs, m) for m in d06t.CANONICAL_METRICS]),
)

# ---- T2 全绿 fixture：9/9 match=True ----
checks = d06t.build_metric_checks(base_dor(), base_docs())
fails = {m: c for m, c in checks.items() if not c["match"]}
check("T2a 全绿 fixture 下 9 项全 match", not fails, f"未过={list(fails)}")
check("T2b match 严格布尔（无 None）", all(isinstance(c["match"], bool) for c in checks.values()))

# ---- T3 M10：2018-08 NULL/金额保留 + 旧版(comparable=true)必须判 False ----
c8 = checks["m10_sales_mom_pct_goods_revenue"]
check(
    "T3a 2018-08 comparable=false/mom=None/838576.64 保留计入 match", c8["match"] and c8["evidence"]["aug18_ok"] is True
)
bad_dor = base_dor()
bad_dor["m10"]["2018-08"] = _m10_row("838576.64", True, "-0.033846", "full_in_sample")  # 旧 policy-v1 形态
bad_dor["m10_chain"] = ["2017-02", "2018-07", "2018-08"]
c_bad = d06t.build_metric_checks(bad_dor, base_docs())["m10_sales_mom_pct_goods_revenue"]
check("T3b 旧版 2018-08 comparable=true/19月链 → match=False（排除+NULL 保留门禁生效）", c_bad["match"] is False)

# ---- T4 M11 跨月不吞行 / parts==total / 旧键名取值必然失败 ----
swallow = base_dor()
# 模拟 A6 旧实现：按 category 吞并月份（每类只剩最后一月）
last = {}
for (_ym, cat), v in base_dor()["m11"].items():
    last[cat] = v
swallow["m11"] = last
c_sw = d06t.build_metric_checks(swallow, base_docs())["m11_category_sales_contribution"]
check("T4a 按类吞并月份 → match=False（不丢月份门禁）", c_sw["match"] is False)
drop = base_dor()
drop["m11"].pop(("2018-08", "health_beauty"))
c_drop = d06t.build_metric_checks(drop, base_docs())["m11_category_sales_contribution"]
check("T4b 缺一个 (ym,category) 行 → match=False", c_drop["match"] is False)
badshare = base_dor()
badshare["m11"][("2018-07", "watches_gifts")]["share"] = Decimal("0.090000")
c_sh = d06t.build_metric_checks(badshare, base_docs())["m11_category_sales_contribution"]
check("T4c share 6dp 不符 → match=False", c_sh["match"] is False)

# ---- T5 M15/x01 同均值不同粒度：计数互换必 False ----
swap = base_dor()
swap["m15"]["orders_with_representative"] = 99224
swap["x01"]["review_rows"] = 98673
c15 = d06t.build_metric_checks(swap, base_docs())["m15_order_avg_representative_score"]
cx1 = d06t.build_metric_checks(swap, base_docs())["x01_review_score_full_record_avg"]
check("T5a M15 与 x01 靠 98673/99224 计数区分（互换→各自 False）", c15["match"] is False and cx1["match"] is False)
no_rep = base_dor()
no_rep["m15"] = {"orders_with_representative": 98673, "avg": Decimal("4.0870")}
c15b = d06t.build_metric_checks(no_rep, base_docs())["m15_order_avg_representative_score"]
check("T5b M15 均值不符 → False", c15b["match"] is False)

# ---- T6 缺 oracle / 缺 doris → match=False（非 None） ----
docs_no15 = base_docs()
del docs_no15["v1_mysql"]["v1"]["m15_representative_ds08_rule"]
c_no = d06t.build_metric_checks(base_dor(), docs_no15)["m15_order_avg_representative_score"]
check(
    "T6a oracle 缺失 → match=False + reason=oracle_missing",
    c_no["match"] is False and str(c_no["evidence"].get("reason", "")).startswith("oracle_missing"),
)
dor_no = base_dor()
dor_no.pop("m13_rate")
c_nd = d06t.build_metric_checks(dor_no, base_docs())["m13_delivery_late_rate_naturaldays"]
check(
    "T6b doris 侧缺项 → match=False（非崩溃、非 None==None）",
    c_nd["match"] is False and isinstance(c_nd["match"], bool),
)

# ---- T7 gate：任一失败/缺项拒绝；dq10 pending 拒 publish；全绿+非 pending 才允许 ----
g_ok = d06t.evaluate_gate(True, checks, dq10_pending=True)
check(
    "T7a 全绿但 dq10 pending → publish_allowed=False 且 exit=0",
    g_ok["publish_allowed"] is False and g_ok["exit_code"] == 0,
)
g_ok2 = d06t.evaluate_gate(True, checks, dq10_pending=False)
check("T7b 全绿且 dq10 完成 → publish_allowed=True", g_ok2["publish_allowed"] is True and g_ok2["exit_code"] == 0)
one_bad = dict(checks)
one_bad["m04_avg_order_value_delivered_brl"] = {**one_bad["m04_avg_order_value_delivered_brl"], "match": False}
g_bad = d06t.evaluate_gate(True, one_bad, dq10_pending=False)
check(
    "T7c 任一 metric 失败 → recon_9_all_match=False/publish=False/exit=2",
    g_bad["recon_9_all_match"] is False and g_bad["publish_allowed"] is False and g_bad["exit_code"] == 2,
)
partial = {k: v for k, v in checks.items() if k != "x01_review_score_full_record_avg"}
g_part = d06t.evaluate_gate(True, partial, dq10_pending=False)
check("T7d 9 项缺一项 → missing_metrics 非空且拒绝", g_part["missing_metrics"] and g_part["publish_allowed"] is False)
g_dq = d06t.evaluate_gate(False, checks, dq10_pending=False)
check("T7e 任一 DQ 失败 → publish=False/exit=2", g_dq["publish_allowed"] is False and g_dq["exit_code"] == 2)

# ---- T8 DQ 纯断言：dim c!=k、DQ03 对称、DQ06 守恒、DQ07 桶守恒 ----
check(
    "T8a DQ05 c!=k → False",
    d06t.dq05_eval({"dim_date": {"c": "791", "k": "791"}, "dim_seller": {"c": "3095", "k": "3094"}}) is False,
)
check(
    "T8b DQ03 全量+delivered 双粒度对称通过",
    d06t.dq03_eval("13221498.11", "13221498.11", "13221498.11", "13221498.11") is True,
)
check(
    "T8c DQ03 delivered 不对称 → False（不允许单侧过滤）",
    d06t.dq03_eval("13221498.11", "13221498.11", "13221498.11", "13221000.00") is False,
)
check(
    "T8d DQ06 排除守恒+late<=base 通过（8/96470/6534）",
    d06t.dq06_eval(
        {"delivered_total": "96478", "miss_est": "0", "miss_del": "8", "anomaly": "0", "base": "96470", "late": "6534"}
    )
    is True,
)
check(
    "T8e DQ06 base+排除≠总数 → False",
    d06t.dq06_eval(
        {"delivered_total": "96478", "miss_est": "0", "miss_del": "9", "anomaly": "0", "base": "96470", "late": "6534"}
    )
    is False,
)
rows = [{"diff": "0.00"}] * 3 + [{"diff": "0.50"}, {"diff": "5"}, {"diff": "50"}, {"diff": "500"}, {"diff": None}]
b, ok = d06t.dq07_buckets(rows)
check(
    "T8f DQ07 桶守恒 ok=True 且分布正确",
    ok and b == {"equal_0": 3, "lt_1": 1, "b_1_10": 1, "b_10_100": 1, "gte_100": 1, "null_items": 1},
)

# ---- T9 active/主库写保护（fake repo 状态文件，Temp 内） ----
with tempfile.TemporaryDirectory() as td:
    repo = Path(td)
    (repo / "docs/implementation/runtime").mkdir(parents=True)

    def expect_exit(fn, label):
        try:
            fn()
            check(label, False, "未拒绝")
        except SystemExit:
            check(label, True)

    expect_exit(
        lambda: d06t.check_active_protection(repo, "commerce_dw", "commerce_dw_cand_gX"), "T9a 主库 commerce_dw 拒绝"
    )
    expect_exit(
        lambda: d06t.check_active_protection(repo, "commerce_dw_cand_gOLD", "commerce_dw_cand_gNEW"),
        "T9b 非当前代次候选拒绝",
    )
    d06t.check_active_protection(repo, "commerce_dw_cand_gNEW", "commerce_dw_cand_gNEW")
    check("T9c 无状态文件+候选一致 → 放行", True)
    (repo / "docs/implementation/runtime/D06_release_state.json").write_text(
        json.dumps(
            {
                "state": "ACTIVE",
                "active_db": "commerce_dw_cand_gNEW",
                "published_candidate_dbs": ["commerce_dw_cand_gOLD1"],
            }
        ),
        encoding="utf-8",
    )
    expect_exit(
        lambda: d06t.check_active_protection(repo, "commerce_dw_cand_gNEW", "commerce_dw_cand_gNEW"),
        "T9d release active_db 拒绝",
    )
    expect_exit(
        lambda: d06t.check_active_protection(repo, "commerce_dw_cand_gOLD1", "commerce_dw_cand_gNEW"),
        "T9e 已发布候选（历史活跃快照）拒绝",
    )
    (repo / "docs/implementation/runtime/D06_release_state.json").write_text(
        json.dumps({"state": "PUBLISHING", "active_db": "commerce_dw", "published_candidate_dbs": []}), encoding="utf-8"
    )
    expect_exit(
        lambda: d06t.check_active_protection(repo, "commerce_dw_cand_gNEW2", "commerce_dw_cand_gNEW2"),
        "T9f 发布窗口期拒绝（入口关闭）",
    )

# ---- T10 manifest 必须带真实 batch_id（A11） ----
try:
    d06t.require_manifest_fields({"db": "x", "data_version": "y"})
    check("T10a 缺 batch_id 拒绝", False, "未拒绝")
except SystemExit:
    check("T10a 缺 batch_id 拒绝", True)
check("T10b 真实 batch_id 放行", d06t.require_manifest_fields({"batch_id": "b_012b61c7_abc"}) == "b_012b61c7_abc")

# ---- T11 伪 json_path 免疫（A1）：map 文件内容垃圾不影响 oracle 解析 ----
with tempfile.TemporaryDirectory() as td:
    repo = Path(td)
    d04 = repo / "docs/implementation/D04"
    d04.mkdir(parents=True)
    (repo / "docs/implementation/runtime").mkdir(parents=True)
    (d04 / "v1_mysql_results.json").write_text(json.dumps(base_docs()["v1_mysql"]), encoding="utf-8")
    (d04 / "v1_source_independent.json").write_text(json.dumps(base_docs()["v1_source"]), encoding="utf-8")
    (d04 / "m10_policy_v2_results.json").write_text(json.dumps(base_docs()["m10_v2"]), encoding="utf-8")
    (d04 / "monthly_coverage_status.json").write_text(json.dumps(base_docs()["coverage"]), encoding="utf-8")
    (d04 / "v1_source_m10.json").write_text(json.dumps(base_docs()["m10_source"]), encoding="utf-8")
    (repo / "docs/implementation/runtime/D06_D04_oracle_map.json").write_text(
        json.dumps(
            {
                "metrics": [
                    {
                        "metric_id": "m01_goods_revenue_delivered_brl",
                        "oracle": {
                            "mysql": {"json_path": "$.v1.m01_goods_revenue_delivered_brl[0..22]（ym/垃圾说明）"}
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    docs2 = d06t.load_oracle_docs(repo)
    checks2 = d06t.build_metric_checks(base_dor(), docs2)
    check(
        "T11 map 含垃圾伪路径仅作证据 → 9 项解析/比较不受影响",
        all(c["match"] for c in checks2.values()) and checks2["m01_goods_revenue_delivered_brl"]["match"],
    )
    check("T11b map sha 记入证据（可观测）", bool(docs2.get("oracle_map_sha256")))

# ---- 汇总 ----
print(f"\n== {len(PASS)} PASS / {len(FAIL)} FAIL ==")
if FAIL:
    print("FAILED:", FAIL)
    sys.exit(1)
sys.exit(0)
