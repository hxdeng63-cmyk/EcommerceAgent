# -*- coding: utf-8 -*-
"""U2-02 rev6 纯文件负控/正控探针：缺plan/坏plan/错key/缺参数——report自身参数权威。

fixture：A=root已存原B15 MT01 T1 report字节副本（缺plan，SHA=9b317255…原件字节不改）；
B=同字节副本+损坏plan.json；C=同字节副本+错key plan.json（compare_2018_06_07）；
D=合成fixture（标注，不冒充原件）：fixed_params缺失/不完整（块数不对应）。
正控：May品类事实声明May OK（basis=report_params_exec_order）+June块OK；
负控：May贴June拒、June贴May拒、不可derive→PERIOD_UNVERIFIABLE。
另：a=b六月/05-06/06-07 三形态投影逐月绑定+每月Decimal守恒（无值匹配猜月）。
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from copy import deepcopy
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
for _p in (str(REPO / "services"), str(REPO / "agent"), str(REPO)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from unified_fact_guard import FactRef, verify_fact  # noqa: E402
from unified_report_projection import project_category_factrefs  # noqa: E402

ROOT_COPY = Path(REPO / "Temp/u2_root/ce03_missing_plan_authority/report.json")
EXPECT_SHA = "9b317255095c5403aae989ba818702c41b2c0c9897649723916869054bdd40fe"

CHECKS, FAILURES = [], []


def check(name, ok, **detail):
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)


def m11_ref(path, sha, child, period, exec_idx, row_idx, value, category):
    return FactRef(metric_id="m11_category_sales_contribution", value=value,
                   unit="BRL", period=period, filters={"period": period},
                   source_field=f"stats.monthly.executions[{exec_idx}].rows[{row_idx}].amount",
                   child_task_id=child, report_sha=sha, report_path=str(path),
                   category=category)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="u2_02_rev6_"))
    rep_bytes = ROOT_COPY.read_bytes()
    rep = json.loads(rep_bytes.decode("utf-8"))
    child = str(rep.get("task_id"))
    sha_hex = EXPECT_SHA
    check("A0_fixture_bytes_match_original", hashlib_sha(ROOT_COPY) == EXPECT_SHA)

    # ---- A：缺plan（root观察复现面） ----
    fa = tmp / "missing_plan/report.json"
    fa.parent.mkdir(parents=True, exist_ok=True)
    fa.write_bytes(rep_bytes)
    v = verify_fact(m11_ref(fa, sha_hex, child, "2018-05", 1, 0, "119364.98", "watches_gifts"))
    check("A1_may_ref_ok_no_plan", v.ok
          and any(c.get("basis") == "report_params_exec_order"
                  for c in v.checks if c.get("check") == "period"),
          code=v.code, basis=[c.get("basis") for c in v.checks if c.get("check") == "period"])
    v = verify_fact(m11_ref(fa, sha_hex, child, "2018-06", 1, 0, "119364.98", "watches_gifts"))
    check("A2_may_as_june_rejected", (not v.ok) and v.code == "PERIOD_TAMPERED", code=v.code)
    v = verify_fact(m11_ref(fa, sha_hex, child, "2018-06", 2, 0, "106745.72", "health_beauty"))
    check("A3_june_ref_ok", v.ok, code=v.code)
    v = verify_fact(m11_ref(fa, sha_hex, child, "2018-05", 2, 0, "106745.72", "health_beauty"))
    check("A4_june_as_may_rejected", (not v.ok) and v.code == "PERIOD_TAMPERED", code=v.code)

    # ---- B：坏plan.json（report字节同，plan垃圾字节） ----
    fb_dir = tmp / "corrupt_plan"
    fb_dir.mkdir(parents=True, exist_ok=True)
    (fb_dir / "report.json").write_bytes(rep_bytes)
    (fb_dir / "plan.json").write_bytes(b"{not valid json!!!")
    v = verify_fact(m11_ref(fb_dir / "report.json", sha_hex, child, "2018-05", 1, 0,
                             "119364.98", "watches_gifts"))
    check("B1_corrupt_plan_may_ok", v.ok, code=v.code)
    v = verify_fact(m11_ref(fb_dir / "report.json", sha_hex, child, "2018-06", 1, 0,
                             "119364.98", "watches_gifts"))
    check("B2_corrupt_plan_may_as_june_rejected", (not v.ok)
          and v.code == "PERIOD_TAMPERED", code=v.code)

    # ---- C：错key plan（compare_2018_06_07）——不能把May变June合法 ----
    fc_dir = tmp / "mismatched_key"
    fc_dir.mkdir(parents=True, exist_ok=True)
    (fc_dir / "report.json").write_bytes(rep_bytes)
    (fc_dir / "plan.json").write_text(json.dumps(
        {"params": {"d07_question_key": "compare_2018_06_07"}}, ensure_ascii=False),
        encoding="utf-8")
    v = verify_fact(m11_ref(fc_dir / "report.json", sha_hex, child, "2018-05", 1, 0,
                             "119364.98", "watches_gifts"))
    check("C1_mismatched_key_may_still_ok", v.ok, code=v.code)
    v = verify_fact(m11_ref(fc_dir / "report.json", sha_hex, child, "2018-06", 1, 0,
                             "119364.98", "watches_gifts"))
    check("C2_mismatched_key_cannot_relabel_may_as_june", (not v.ok)
          and v.code == "PERIOD_TAMPERED", code=v.code)

    # ---- D：合成fixture（标注）：fixed_params缺失/不完整 → PERIOD_UNVERIFIABLE ----
    rep_d = deepcopy(rep)
    rep_d["stats"]["monthly"]["fixed_params"] = {}
    fd_dir = tmp / "no_params"
    fd_dir.mkdir(parents=True, exist_ok=True)
    (fd_dir / "report.json").write_text(json.dumps(rep_d, ensure_ascii=False), encoding="utf-8")
    sha_d = hashlib_sha(fd_dir / "report.json")
    v = verify_fact(m11_ref(fd_dir / "report.json", sha_d, child, "2018-05", 1, 0,
                             "119364.98", "watches_gifts"))
    check("D1_no_params_unverifiable", (not v.ok) and v.code == "PERIOD_UNVERIFIABLE",
          code=v.code, synthetic=True)
    rep_e = deepcopy(rep)
    rep_e["stats"]["monthly"]["fixed_params"] = {"b": "2018-06"}   # 不完整（缺a）
    fe_dir = tmp / "incomplete_params"
    fe_dir.mkdir(parents=True, exist_ok=True)
    (fe_dir / "report.json").write_text(json.dumps(rep_e, ensure_ascii=False), encoding="utf-8")
    sha_e = hashlib_sha(fe_dir / "report.json")
    v = verify_fact(m11_ref(fe_dir / "report.json", sha_e, child, "2018-05", 1, 0,
                             "119364.98", "watches_gifts"))
    check("D2_incomplete_params_unverifiable", (not v.ok)
          and v.code == "PERIOD_UNVERIFIABLE", code=v.code, synthetic=True)

    # ---- 三形态投影逐月绑定+每月守恒（无值匹配猜月） ----
    # a=b June（CE03最终套件报告）
    ce = Path(REPO / "output/unified/u2_ce03_r2_20261210T170600/ce03_run1.json")
    t = json.loads(ce.read_text(encoding="utf-8"))["turns"][0]["response"]
    rep_ce = json.loads(Path(t["result_ref"]).read_text(encoding="utf-8"))
    pr = project_category_factrefs(rep_ce, requested_period="2018-06",
                                    child_task_id=str(t.get("task_id")),
                                    report_sha=str(t.get("report_sha256") or ""),
                                    report_path=str(t["result_ref"]))
    june = [r for r in pr.core if r.metric_id == "m11_category_sales_contribution"
            and r.period == "2018-06" and r.unit == "BRL"]
    s = sum(Decimal(r.value) for r in june)
    check("P1_ab_june_bound_and_conserved", len(june) == 65
          and s == Decimal("856077.86") and pr.conservation_ok is True,
          rows=len(june), sum=str(s), note=pr.note)
    # 05/06 与 06/07（MT01 pair报告）
    mt01 = Path(REPO / "evaluation/unified/results/formal_20261210T124049/case_U1B-MT-01.json")
    case = json.loads(mt01.read_text(encoding="utf-8"))
    for ti, months in ((0, ["2018-05", "2018-06"]), (1, ["2018-06", "2018-07"])):
        tt = case["turns"][ti]["response"]
        rep_t = json.loads(Path(tt["result_ref"]).read_text(encoding="utf-8"))
        prt = project_category_factrefs(rep_t, requested_period=months,
                                         child_task_id=str(tt.get("task_id")),
                                         report_sha=str(tt.get("report_sha256") or ""),
                                         report_path=str(tt["result_ref"]))
        ok_all = all(verify_fact(r).ok for r in prt.core)
        M01_EXPECT = {"2018-05": "977544.69", "2018-06": "856077.86",
                      "2018-07": "867953.46"}
        per = {}
        for m in months:
            amt = [r for r in prt.core if r.metric_id == "m11_category_sales_contribution"
                   and r.period == m and r.unit == "BRL"]
            per[m] = str(sum(Decimal(r.value) for r in amt))
        check(f"P{ti+2}_pair_{months[0][5:]}_{months[1][5:]}_bound_conserved",
              ok_all and all(per[m] == M01_EXPECT[m] for m in months),
              periods=sorted({r.period for r in prt.core}), sums=per)

    result = {"record_type": "U2-02 rev6 missing-plan period-authority probe (pure file; zero LLM/SQL/net)",
               "fixture": {"root_copy": str(ROOT_COPY), "sha256": EXPECT_SHA,
                            "original_tree_untouched": True,
                            "synthetic_fixtures_labeled": True},
               "checks_total": len(CHECKS), "failures": FAILURES, "checks": CHECKS}
    out = Path(__file__).resolve().parent / "evidence" / "rev6_missing_plan_result.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"ok": not FAILURES, "checks_total": len(CHECKS),
                       "failures": FAILURES}, ensure_ascii=False))
    shutil.rmtree(tmp, ignore_errors=True)
    return 0 if not FAILURES else 1


def hashlib_sha(p: Path) -> str:
    import hashlib
    return hashlib.sha256(p.read_bytes()).hexdigest()


if __name__ == "__main__":
    sys.exit(main())
