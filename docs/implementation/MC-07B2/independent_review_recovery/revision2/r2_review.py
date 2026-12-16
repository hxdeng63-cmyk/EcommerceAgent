# -*- coding: utf-8 -*-
"""MC-07B2 复审 r2：汇总三份结果 → review.json / review.md。fingerprints 为纯映射 {真实绝对路径: sha256}，不列自身哈希。"""
import datetime as _dt
import hashlib
import json
import os

REPO = "E:/python/code/MultiAgent"
HERE = os.path.dirname(os.path.abspath(__file__))
R1 = os.path.dirname(HERE)
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()  # noqa: E731
load = lambda p: json.load(open(p, encoding="utf-8"))  # noqa: E731
F, G, T = load(HERE + "/r2_freeze_result.json"), load(HERE + "/r2_guard_result.json"), load(HERE + "/r2_tests_result.json")
checks = [{"section": s, "name": c["name"], "ok": c["ok"], "detail": c["detail"]} for s, cs in (("freeze", F["checks"]), ("guard", G["checks"])) for c in cs]
checks += [
    {"section": "tests", "name": "TestParamGuards_13_run_ok_new4_passed", "ok": T["ok"] and T["new4_present"] and T["new4_passed"] and T["tests_run"] == 13,
     "detail": f"run={T['tests_run']} failures={T['failures']} errors={T['errors']} new4={T['new4_passed']} preexisting_guard_tests={T['preexisting_guard_tests']}"},
    {"section": "tests", "name": "test_run_confined_zero_write_zero_delete_zero_repo_pyc", "ok": T["all_confined"] and not T["author_fixture_dir_exists_after"],
     "detail": {"writes_or_deletes": T["writes_or_deletes"], "violations": T["violations"], "repo_pyc": T["repo_pyc_written_during_run"]}},
    {"section": "freeze", "name": "author_slip_file_absent_at_review_time", "ok": G["results"]["author_slip_file_absent_now"], "detail": "Temp/mc_author/_unittest_r3_pre.txt"}]
failed = [c["name"] for c in checks if not c["ok"]]
NB = [
    {"id": "R2-N1", "code": "AUTHOR_SCRATCH_SLIP_OUTSIDE_ALLOWED_DIR_SELF_REPORTED", "target": "Temp/mc_author/_unittest_r3_pre.txt（作者自报；已删除）",
     "detail": "作者自报一次预跑单测输出短暂写到 revision3 允许目录之外并立即删除。复审核实：该路径现不存在；其历史内容与影响复审方无法核实。"
               "“净零残留”是作者陈述，不据此认定未越界；该局部日志偏差不等同于改保护规则事故，产品/冻结面未受影响（32 件全等、34 旧非源未变）。",
     "suggestion": "后续预跑输出一律落允许目录；偏差自报保留在本审记录中。"},
    {"id": "R2-N2", "code": "VALIDATE_ORDER_GROUP_BEFORE_WINDOW_UNCHANGED", "target": "core8_cand_adapter.py _validate() L134-L141",
     "detail": "group 检查先于 window（原设计未变）：group 非法且日期非规范时码为 group_not_supported_for_metric，仍为显式码且 factory0；本轮负向一律用合法 group，日期拒绝不被掩盖。", "suggestion": "无需修改。"},
    {"id": "R2-N3", "code": "ROUND1_DISCLOSURES_CARRIED_NOT_REMEASURED", "target": "第一轮 N2/N3/N4/N5/N7",
     "detail": "M10 派生字段以 Python float 计算：参考策略 SQL 字面执行的 DECIMAL scale-6（截断）与已签 DWS decimal(38,10) 的区别沿第一轮真审披露；产品 mom_pct 与已签 DWS 逐月 10 位相等，产品数值没有降精度，产品未改。"
               "share 为 Doris DECIMAL 除法 scale 10（求和残差为量化残差，非浮点误差）；sql_guard 在连接之后执行（execute=0）；M11 类目过滤位于 JOIN ON；mom_pct 为比值命名。相关代码 AST 未变，本轮未重测。",
     "suggestion": "无需修改；沿第一轮披露。"},
]
RESOLVED = [
    {"id": "B1", "how": "_validate 增加 ASCII YYYY-MM-DD fullmatch（先于 fromisoformat）；本轮 24 条负向 window_invalid+factory0、真实日历/月对齐/优先级保持、规范日期到达同一工厂并真实返回 M01 六月 856077.86/6099"},
    {"id": "N1(第一轮)", "how": "revision3 新增修正版探针（只在 revision3）；原 revision2 probe/blocked 结果未动（a33567cf…/47994f56…，含于 34 旧非源未变核）；复审以独立脚本核实六月 65 行无未译 PT、2017-04 pc_gamer 保留、share 与 D07 SELECT 体逐行精确同值、残差在 n×1e-10 界内"},
    {"id": "N6(第一轮)", "how": "新增 4 个回归测试（TestParamGuards），本轮实跑通过"},
]
LIM = [
    "第一轮 125 项检查中的数值/口径/身份/参数/SQL 守卫结论为历史实测（适配器 sha 9a0f6ef8…），本轮未重新实测；复用依据=复审方独立 AST 复核：模块级 48 节点仅 _validate 变化、无增删。",
    "两源自第一轮已变（适配器 9a0f6ef8→bc70c72d，测试 8174c647→7f5a0e1c）；旧字节由 root 归档于 MC-07B2_revision3_source，复审核实等于第一轮冻结值；不称旧源码当前未变。",
    "本轮真实 SELECT 仅 6 次（M01 六月；M11 六月/2017-04/pc_gamer；已签 D07 SELECT 体字面执行 2 次）；其余数值均为第一轮历史实测。",
    "只实跑 TestParamGuards 13 个（4 新增 + 9 既有守卫测试）；其余 16 个未变测试未重跑（AST 与第一轮逐字相同，沿用第一轮 25/25）；未运行 TestIdentityGuardIsolated（其 FIXTURE 指向作者 revision3 目录）。",
    "作者 r3 focused 探针（37 负向/13 检查）与 ast_proof 仅只读查阅、未复跑；同一面由复审方独立脚本覆盖。",
    "旧 11342 件未重哈希；本轮实算=r3 冻结 32 件+停止清单+报告+归档两源+旧 36 清单中 34 非源件+复审方第一轮 48 件。",
    "复审方原生路由会话内不可观测：provider=null，model 取 harness 声明值，由 root 核填；live 库为既有开发 Doris 候选库 commerce_dw_cand_g514423729791。",
]
verdict = "pass" if not failed else "fail"
fp = dict(F["fingerprints"])
for p in [R1 + "/" + n for n in ("review.json", "review.md", "verify_result.json", "evidence_manifest.json", "verify.py", "verify_iso.py", "verify_identity_neg.py",
                                 "verify_live.py", "verify_oracle.py", "verify_oracle2.py", "hash_frozen_result.json")] + \
        [HERE + "/" + n for n in ("r2_freeze.py", "r2_freeze_result.json", "r2_guard.py", "r2_guard_result.json", "r2_tests.py", "r2_tests_result.json",
                                  "r2_tests_run.txt", "r2_review.py")] + \
        [REPO + "/" + n for n in ("docs/implementation/runtime/MC-07B2_stopped_manifest_r3.json", "docs/implementation/runtime/MC_ROOT_NEXT.json",
                                  "Temp/mc_author/MC-07B2/revision2/real_probe.py", "Temp/mc_author/MC-07B2/revision2/real_probe.json")]:
    fp[p.replace("/", "\\")] = sha(p)
assert all(len(v) == 64 and "SELF" not in k for k, v in fp.items()) and not any(k.endswith(("revision2\\review.json", "revision2\\review.md")) for k in fp)
n1 = G["results"]["n1"]
review = {
    "review_id": "MC-07B2-review-recovery-r2", "stage": "MC-07B2", "producer_revision_reviewed": 3, "verdict": verdict,
    "generated_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    "reviewer_session": G["reviewer_session"], "actual_turn": 2, "native_tier": "pro", "provider": None, "model": "glm-5.4",
    "model_source": "harness system-prompt declaration; not independently verifiable in-session; root to fill/confirm",
    "predecessor_review": {"review_id": "MC-07B2-review-recovery", "reviewer_actual_turn": 1, "verdict": "fail",
                           "local_path": R1.replace("/", "\\") + "\\review.json", "sha256": sha(R1 + "/review.json"),
                           "e_copy": REPO.replace("/", "\\") + "\\docs\\implementation\\reviews\\MC-07B2-review-recovery.json"},
    "producer_session": "session-b99909a4-f626-4589-ad20-0b92c54829a8", "producer_actual_turn": 2,
    "report_sha256": F["r3_report"]["sha256"], "stopped_manifest_sha256": F["r3_manifest"]["sha256"],
    "stopped_manifest_files_verified": {"count": F["r3_files"]["count"], "all_sha256_match": F["r3_files"]["all_match"]},
    "verdict_basis": "定点复审 B1（ISO 日期守卫）：本轮 %d 项检查 %d 过；四形式×M01/M10·month/M11·month×start/end 全部显式 window_invalid 且 factory0、无非守卫异常；"
                     "规范日期到达同一工厂并真实返回 M01 六月 856077.86/6099；除 _validate 外适配器 AST 不变 → 复用第一轮业务/身份/SQL 结论（历史实测，非本轮重测）。无阻断发现。"
                     % (len(checks), len(checks) - len(failed)),
    "checks_summary": {"total": len(checks), "passed": len(checks) - len(failed), "failed": failed},
    "checks": checks,
    "b1_fix_verification": {"adapter_sha256_now": F["old36_now"]["sources_now"]["services/commerce_metric_expansion/core8_cand_adapter.py"],
                            "adapter_ast": F["adapter_ast"], "validate_diff_lines": F["validate_diff_lines"],
                            "negatives_4x3x2": [x for x in G["results"]["neg"] if not x["ok"]] or "24/24 window_invalid factory0",
                            "extra_cases": [x for x in G["results"]["extra"] if not x["ok"]] or "22/22 as expected",
                            "canonical_reach_factory": G["results"]["pos"], "real_m01_june": G["results"]["real_m01_june"],
                            "group_precedes_window_info": G["results"]["info_group_precedes_window"]},
    "n1_corrected_probe_points": n1,
    "tests": {k: T[k] for k in ("class", "tests_run", "failures", "errors", "ok", "new4_passed", "preexisting_guard_tests", "all_confined", "not_rerun")},
    "reused_from_round1": {"review": "MC-07B2-review-recovery (e36763711d42bff8d4a97de2e98f229e45475a024c0eb7376a010dadc55b0f39)",
                           "checks_then": {"total": 125, "passed": 124, "failed": ["NEG_window_format_guard_must_refuse_noncanonical_iso_forms_before_sql"]},
                           "measured_on_adapter_sha256": "9a0f6ef8cf0ae1b948f23f19a588f7debc0f63f4c5748ebfebc9a75170bd9575",
                           "basis": "非 _validate 模块级 AST 逐字相同（复审方独立复核）；结论为历史实测，本轮未重新实测",
                           "scope": "8 指标数值/口径/元数据、身份 12×8 factory0、参数 52、SQL 守卫 13 零 execute、半开窗/空窗 NULL、类目白名单 74、CLI smoke"},
    "resolved_from_round1": RESOLVED, "blocking_findings": [], "non_blocking_findings": NB, "limitations": LIM,
    "core8_candidate_adapter_implemented": True, "local_default_metric_coverage": "8/20", "local_release_approved": False,
    "production_deployment_required": False, "full_project_complete": False,
    "approval_scope": "复审结论仅覆盖 core8 候选只读适配器（固定 514 候选）的严格 ISO 日期守卫修复；不签默认 20/聊天/KB/V1；是否签收与 registry20 推进由 root 决定。",
    "fingerprints": dict(sorted(fp.items())),
}
json.dump(review, open(HERE + "/review.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
md = [f"# MC-07B2 定点复审 r2（review_id `{review['review_id']}`）", "",
      f"**verdict = {verdict.upper()}**（本轮 {len(checks)} 项检查 {len(checks) - len(failed)} 过；无阻断发现）", "",
      f"- 复审会话 `{review['reviewer_session']}`（actual_turn 2，native_tier pro；provider null / model glm-5.4 为 harness 声明，待 root 核填）；作者会话 `{review['producer_session']}`（actual_turn 2）",
      f"- r3 停止清单 SHA256 `{review['stopped_manifest_sha256']}`，32 件逐件实算全等；报告 SHA256 `{review['report_sha256']}`",
      "- 两源已变：适配器 9a0f6ef8→bc70c72d、测试 8174c647→7f5a0e1c；旧字节归档件 = 第一轮冻结值；旧 36 中 34 非源件现仍未变；第一轮 48 件未动", "",
      "## B1 修复核验", "",
      "- AST：模块级 48 节点仅 `_validate` 变化、无增删（SQL 生成/输出/lineage/常量/import 相同）→ 第一轮业务/身份/SQL 结论按历史实测复用，不称本轮重测。",
      "- 四形式 `20180601`/`2018-W23`/`2018-W23-1`/`2018-W01-1` × M01、M10(month)、M11(month) × start/end = 24 条：全部显式 `window_invalid`、factory0、无非守卫 ValueError（group 均合法，未被 group 错误掩盖）。",
      "- 类型/真实日历（2018-02-30）/`start<end`/月对齐/格式先于对齐 共 22 条保持原码；规范日期 7 例到达同一工厂恰 1 次；真实 `M01 2018-06-01..2018-07-01`（month）= **856077.86 / 6099**。",
      f"- 测试：TestParamGuards 13/13（4 新增 + 9 既有守卫测试），零写/零删/零越界；其余 16 个未变测试未重跑。", "",
      "## N1 修正点（真实 SELECT）", "",
      f"- 2018-06：{n1['june_2018']['rows']} 行，无未译 PT，UNKNOWN(-1) 保留，month_total {n1['june_2018']['month_total']}；share 逐行与已签 D07 SELECT 体精确同值；残差 {n1['june_2018']['residual_adapter']:.3e} ≤ {n1['june_2018']['rows']}×1e-10。",
      f"- 2017-04：{n1['apr_2017']['rows']} 行，`pc_gamer`(flag 0) 保留，month_total {n1['apr_2017']['month_total']}；残差 {n1['apr_2017']['residual_adapter']:.3e} ≤ {n1['apr_2017']['rows']}×1e-10（DECIMAL scale-10 量化界，非浮点误差，未放宽容差）。",
      "- M10 字面 SQL scale-6 与已签 DWS 10 位的区别沿第一轮披露；产品数值未降精度，本轮未重查。", "",
      "## 非阻断 / 局限", ""]
md += [f"- **{n['id']} {n['code']}**：{n['detail']}" for n in NB] + [""] + [f"- {l}" for l in LIM]
md += ["", "## 指纹", "", f"`review.json.fingerprints` 为纯映射（真实绝对路径 → sha256，共 {len(fp)} 条）：含本轮自有脚本与结果、第一轮复用依据、r3 冻结面/新报告/两源及归档旧字节；新 JSON/MD 不列自身哈希，由 root 停写后核。", "",
       f"**范围**：{review['approval_scope']}", ""]
open(HERE + "/review.md", "w", encoding="utf-8").write("\n".join(md))
print(json.dumps({"verdict": verdict, "checks": review["checks_summary"], "fingerprints": len(fp), "failed": failed}, ensure_ascii=True))
