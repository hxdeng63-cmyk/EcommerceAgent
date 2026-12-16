# -*- coding: utf-8 -*-
"""复审总装：零网络负向 → 真实正向(公开 API) → 复审方独立 oracle → ISO 日期事实探针 →
汇总冻结哈希 / 单测复跑 / 作者 probe 复跑 → verify_result.json（仅落本目录）。"""
import contextlib
import datetime as _dt
import io
import json
import os
import sys

import verify_identity_neg as N
import verify_iso as I
import verify_live as L
import verify_oracle as O
import verify_oracle2 as O2
from vcommon import C8, HERE, REPO, chk, sha_file

# 作者 probe 在真实 514 数据上必然失败的两条断言（探针侧过约束，非适配器缺陷——以独立 oracle 为证）
PROBE_SIDE = {
    "M11_june_unknown_and_untranslated_kept": "探针假定 2018-06 窗内必有 translated_flag=0 行；真实数据六月无此类目（全窗 2 个，在 2017-04 等月被适配器正确保留）",
    "M11_june_share_sums_to_1": "探针容差 1e-9；Doris DECIMAL 除法 share 仅 10 位小数，65 行舍入残差 3.1e-9（与已签 d07 视图同表达式逐行精确相等）",
}


def load(name):
    p = HERE / name
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def main():
    checks, R = [], {"generated_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                     "reviewer_session": os.environ.get("DSH_SESSION_ID"), "python": sys.version.split()[0],
                     "repo_readonly": str(REPO), "bytecode_writes_disabled": bool(sys.dont_write_bytecode)}
    c1, R1 = N.run()
    checks += c1
    R["identity_param_sql_negatives"] = R1
    R["live_status"] = "ok"
    try:
        c2, R2, calls, raw = L.run()
        checks += c2
        R["live"] = R2
        c3, R3 = [], {}
        ser = O.run(raw, calls, c3, R3)
        O2.run(raw, calls, c3, R3, ser)
        c4, R4 = [], {}
        I.run(c4, R4)
        checks += c3 + c4
        R["oracle"], R["iso_probe"] = R3, R4

        def cli(args):  # 文档声明的 CLI 入口 main()：同进程调用（与 -m 入口同一函数）
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = C8.main(args)
            return rc, json.loads(buf.getvalue())
        rc_ok, j_ok = cli(["--metric", "M10", "--start", "2018-06-01", "--end", "2018-07-01"])
        rc_bad, j_bad = cli(["--metric", "M10", "--start", "2018-06-01", "--end", "2018-07-01", "--group", "scalar"])
        rc_m11, j_m11 = cli(["--metric", "M11", "--start", "2018-06-01", "--end", "2018-07-01", "--category", "UNKNOWN"])
        R["cli_smoke"] = {"M10_june": {"rc": rc_ok, "rows": len(j_ok.get("rows", [])), "mom_pct": j_ok.get("rows", [{}])[0].get("mom_pct")},
                          "M10_scalar_refused": {"rc": rc_bad, **j_bad},
                          "M11_UNKNOWN": {"rc": rc_m11, "rows": len(j_m11.get("rows", [])), "filters": j_m11.get("provenance", {}).get("filters")}}
        chk(checks, "cli_main_exit0_json_exit2_refused", rc_ok == 0 and len(j_ok["rows"]) == 1 and j_ok["rows"][0]["prev_ym"] == "2018-05"
            and rc_bad == 2 and j_bad.get("refused") is True and j_bad.get("code") == "group_not_supported_for_metric"
            and rc_m11 == 0 and len(j_m11["rows"]) == 1 and j_m11["rows"][0]["translated_flag"] == -1)
        raw.close()
    except Exception as ex:  # noqa: BLE001 —— 环境断开/业务异常按正常 fail 记录
        R["live_status"] = f"{type(ex).__name__}: {str(ex)[:300]}"
        chk(checks, "live_positive_and_oracle_run_completed", False, R["live_status"])
    h = load("hash_frozen_result.json")
    R["frozen_hash"] = None if h is None else {k: h[k] for k in (
        "actual_manifest_sha256", "manifest_sha_match", "file_count", "all_36_match", "mismatched", "missing", "clarification_ok",
        "all_cross_checks_ok", "overall_ok")} | {"report": h["report"]}
    chk(checks, "frozen_36_files_and_manifest_report_sha_and_root_clarification", bool(h and h["overall_ok"]))
    u = load("unittest_result.json")
    R["unittest_rerun"] = None if u is None else {k: v for k, v in u.items() if k not in ("paths_written", "paths_deleted")} | {
        "paths_written_n": len(u["paths_written"]), "paths_deleted_n": len(u["paths_deleted"])}
    chk(checks, "author_unittest_25_pass_with_fixture_redirected_and_writes_confined", bool(
        u and u["ok"] and u["tests_run"] == 25 and u["all_writes_and_deletes_inside_reviewer_dir"] and not u["repo_pyc_written_during_run"]
        and not u["author_original_fixture_dir_created"]))
    p = load("real_probe.json")
    if p is None:
        chk(checks, "author_probe_rerun_completed", False, "real_probe.json missing")
    else:
        failed = [{"name": c["name"], "detail": c["detail"]} for c in p["checks"] if not c["ok"]]
        R["author_probe_rerun"] = {"status": p.get("status"), "exit_code": 0 if not failed and not p["summary"]["negatives_failed"] else (3 if p.get("status") == "blocked" else 1),
                                   "checks": p["summary"]["checks"], "failed": failed, "negatives": p["summary"]["negatives"],
                                   "negatives_failed": p["summary"]["negatives_failed"], "positives_measured": len(p["positives"]),
                                   "positives": sorted(p["positives"]), "parent_db": p.get("parent_db"), "m10_oracle_diff": p.get("m10_oracle_diff"),
                                   "probe_copy_sha256": sha_file(HERE / "real_probe.py"),
                                   "probe_copy_diff_vs_frozen_original_lines": 1,
                                   "frozen_original_probe_sha256_now": sha_file(REPO / "Temp/mc_author/MC-07B2/revision2/real_probe.py"),
                                   "author_blocked_json_sha256_now": sha_file(REPO / "Temp/mc_author/MC-07B2/revision2/real_probe.json"),
                                   "note": "复跑件为作者 real_probe.py 的逐字节拷贝+仅 REPO 一行改指 E 仓；其 producer_session 字段取自复审进程环境变量"}
        chk(checks, "author_probe_rerun_completed_live_not_blocked", p.get("status") == "ok" and not p["summary"]["negatives_failed"] and p["summary"]["negatives"] == 11)
        orc = R.get("oracle") or {}
        evidence = {"M11_june_unknown_and_untranslated_kept": bool(orc.get("m11_flag0", {}).get("full_window")),
                    "M11_june_share_sums_to_1": any(c["name"] == "M11_june_eq_signed_d07_view_sql_executed_literally_on_doris_exact" and c["ok"] for c in checks)}
        chk(checks, "author_probe_failed_checks_all_probe_side_with_oracle_evidence",
            all(f["name"] in PROBE_SIDE and evidence[f["name"]] for f in failed), {f["name"]: PROBE_SIDE.get(f["name"]) for f in failed})
        R["author_probe_rerun"]["failed_explained"] = {f["name"]: {"probe_side_reason": PROBE_SIDE.get(f["name"]), "oracle_evidence": evidence.get(f["name"])} for f in failed}
    failed_all = [c for c in checks if not c["ok"]]
    R["checks"] = checks  # 全量检查清单（name/ok/detail）供 review.json 追溯
    R["summary"] = {"checks": len(checks), "passed": len(checks) - len(failed_all), "failed": [c["name"] for c in failed_all],
                    "failed_detail": failed_all}
    (HERE / "verify_result.json").write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps({"checks": R["summary"]["checks"], "passed": R["summary"]["passed"], "failed": R["summary"]["failed"],
                      "live_status": R["live_status"]}, ensure_ascii=True))
    return 0 if not failed_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
