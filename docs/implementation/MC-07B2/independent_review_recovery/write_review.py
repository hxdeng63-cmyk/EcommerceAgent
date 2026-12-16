# -*- coding: utf-8 -*-
"""由 verify_result.json / hash_frozen_result.json / unittest_result.json 程序化生成 review.json 与 review.md（不手抄数值）。"""
import datetime as _dt
import json
import os

from vcommon import ANCHOR, HERE, REPO, sha_file

V = json.loads((HERE / "verify_result.json").read_text(encoding="utf-8"))
H = json.loads((HERE / "hash_frozen_result.json").read_text(encoding="utf-8"))
U = json.loads((HERE / "unittest_result.json").read_text(encoding="utf-8"))
S, O, P = V["live"]["scalar_full_rows"], V["oracle"], V["iso_probe"]["iso_noncanonical_probe"]
ISO_REF = V["iso_probe"]["iso_reference_canonical_june_M01"]
SRC = "services/commerce_metric_expansion/core8_cand_adapter.py"
row = lambda c, k: c["row0"].get(k) if "row0" in c else None  # noqa: E731


def iso(name):
    c = P[name]
    if c.get("refused"):
        return f"拒绝 `{c['code']}`"
    if "uncaught_exception" in c:
        return f"**未捕获 {c['uncaught_exception']}**：{c['msg']}"
    r = c.get("row0") or {}
    val = r.get("value")
    return f"未拒绝，rows={c['rows_n']}，value={val}，SQL 含字面量 `'{c['window'][0]}'`={c['window_literal_in_sql']}"


B1 = {
    "id": "B1", "code": "WINDOW_FORMAT_GUARD_FAIL_OPEN", "severity": "blocking", "impact": "low", "fix_size": "2 lines + 4 test cases",
    "location": f"{SRC} _validate() L130-L139（仅 date.fromisoformat 判合法）；原始串直接拼入 SQL：_win() L165-L166、_m10_series_sql() L202；"
                f"星期日期越界路径触发 _prev_ym() L119-L121 int() 异常",
    "summary": "窗参数守卫对合同外日期格式 fail-open：Python>=3.11 的 date.fromisoformat 额外接受基本格式 YYYYMMDD 与星期日期 YYYY-Www / YYYY-Www-D，"
               "这些串未经规范格式校验即进入 SQL 谓词。星期日期在 Doris 不可转换→谓词为 NULL→静默返回空/NULL 指标值（与合法空窗的合同 NULL 无法区分）；"
               "当星期日期恰为当月 1 号（如 2018-W01-1=2018-01-01）时 M10 泄漏非守卫 ValueError、M11 返回空集。",
    "evidence_public_api_live": [
        {"call": 'query_core8("M01","2018-W23","2018-07-01")', "result": iso("week_date_M01"),
         "canonical_same_window": {"revenue": ISO_REF["revenue"], "orders": ISO_REF["orders"], "value": ISO_REF["value"]}},
        {"call": 'query_core8("M13","2018-W23","2018-07-01")', "result": iso("week_date_M13")},
        {"call": 'query_core8("M15","2018-W23","2018-07-01")', "result": iso("week_date_M15")},
        {"call": 'query_core8("M11","2018-W01-1","2018-02-01")  # =2018-01-01，day==1 绕过月对齐', "result": iso("week_monday_is_1st_M11")},
        {"call": 'query_core8("M10","2018-W01-1","2018-02-01")', "result": iso("week_monday_is_1st_M10")},
        {"call": 'query_core8("M01","20180601","20180701")', "result": iso("basic_format_M01") + "（数值正确，但 provenance.window 为非规范串）"},
        {"call": 'query_core8("M10"|"M11","2018-W23-1","2018-07-01")  # =2018-06-04', "result": iso("week_date_M10_day4") + " / " + iso("week_date_M11_day4")
         + "（仅因 day!=1 被 window_not_month_aligned 偶然拒绝）"}],
    "why_blocking": "与本批负向标准直接冲突：非法 calendar 输入须在拼 SQL 前以显式守卫码拒绝（factory0），不得借偶然异常作守卫。"
                    "此处为 fail-open 的静默错值（NULL/0/[]）+ 一条非守卫异常泄漏，属适配器对外公开 API 的真实可复现缺陷。",
    "minimal_fix_not_applied_by_reviewer": [
        f"{SRC} _validate() 循环内：d = _dt.date.fromisoformat(v) 之后增加",
        "    if d.isoformat() != v:  # 仅接受规范 YYYY-MM-DD",
        "        raise Core8Refused(\"window_invalid\", f\"{name}={v}\")",
        "tests/commerce_metric_expansion/test_core8_cand_equivalence.py TestParamGuards 增补 4 例：20180601 / 2018-W23 / 2018-W01-1 / 2018-W23-1 → window_invalid 且 factory0"],
    "re_review_scope": "窄复审：仅 _validate() 与新增用例；本审全部数值等价/元数据/身份/SQL 守卫结论不受影响（SQL 生成与行整形代码未动）。",
}
NB = [
    {"id": "N1", "code": "AUTHOR_PROBE_ASSERTIONS_MISPECIFIED_FOR_REAL_DATA", "target": "Temp/mc_author/MC-07B2/revision2/real_probe.py（冻结证据）",
     "detail": "环境恢复后复跑 exit=1：22 检查 20 过 2 败。① M11_june_unknown_and_untranslated_kept——探针假定 2018-06 窗内必有 translated_flag=0 行；真实数据六月无此类目"
               f"（全窗 2 个：{O['m11_flag0']['full_window']}，出现月 {O['m11_flag0']['full_window_months']}，适配器均正确保留）。"
               f"② M11_june_share_sums_to_1——容差 1e-9；Doris DECIMAL 除法 share 仅 {O['m11_share_scale']['share_decimals_observed']} 位小数，65 行舍入残差 3.1e-9。"
               "两条均为探针侧过约束，独立 oracle 证明适配器行为正确。",
     "suggestion": "探针改在有 flag=0 的窗（如全窗或 2017-04）断言未译保留；Σshare 容差放宽到 1e-8 或改为与 d07 视图 SQL 字面值逐行相等。"},
    {"id": "N2", "code": "M10_DERIVED_FIELDS_BINARY_FLOAT", "target": f"{SRC} _m10_rows() L295-L305",
     "detail": "numerator/mom_pct 在 Python float 上计算：numerator 呈二进制噪声（如 124975.44999999998）；mom_pct 为全精度，"
               f"与参考策略 SQL 字面执行值（Doris DECIMAL scale=6 截断）最大差 {O['m10_mom_precision']['adapter_vs_reference_sql_max_abs_diff']:.2e}，"
               "与已签 dws_sales_monthly_v1 decimal(38,10) 逐月 10 位相等。金额/订单/三态/可比判定与参考 SQL 完全一致。", "suggestion": "无需修改；如需整洁可对 numerator 保留 2 位或用 Decimal 相减。"},
    {"id": "N3", "code": "M11_SHARE_ENGINE_DECIMAL_SCALE", "target": f"{SRC} _build_sql() M11 分支",
     "detail": f"share 由 Doris DECIMAL 除法给出（10 位小数）；六月 Σshare={O['m11_june']['sum_share']}（残差 3.1e-9）。与已签 d07 视图 SELECT 体字面执行逐行精确相等（65/65）。", "suggestion": "无需修改。"},
    {"id": "N4", "code": "SQL_GUARD_RUNS_AFTER_CONNECT", "target": f"{SRC} query_core8() L375-L377",
     "detail": "sql_guard.validate_sql 在 connect_fn() 之后、execute 之前执行：13 条跨库/非白名单/多语句/写语句/SHOW 用例全部显式 SqlGuardError 且 execute=0，但连接已建立（connect=1）。"
               "只读性依赖静态 AST 守卫+钉死模板；连接账户为 root（沿已批 DV-02 候选客户端 m4_doris_client_cand.read_cfg 模式）。", "suggestion": "本批不要求修改；后续 engine 装配时可考虑数据库层只读授权作为纵深。"},
    {"id": "N5", "code": "M11_CATEGORY_FILTER_IN_JOIN_ON", "target": f"{SRC} _build_sql() L184,L194",
     "detail": "类目过滤被拼入 JOIN 的 ON 子句（ON mt.ym = base.ym AND base.category = '…'）；内连接下语义等价，分母不缩已实证。", "suggestion": "可读性：改为 WHERE。"},
    {"id": "N6", "code": "UNIT_TEST_WINDOW_FORMAT_GAP", "target": "tests/commerce_metric_expansion/test_core8_cand_equivalence.py TestParamGuards.test_window_bad_and_path",
     "detail": "未覆盖基本格式/星期日期串（与 B1 相关）。", "suggestion": "随 B1 补 4 例。"},
    {"id": "N7", "code": "RATIO_NOT_PERCENT_NAMING", "target": "M10.mom_pct / M11.share 命名与 UNIT",
     "detail": "mom_pct 为比值（非 ×100 百分数），与已签参考 SQL 同名同式；unit 字符串如实为 mom_pct_or_null / share_of_month_category_amount。", "suggestion": "消费方注意；无需修改。"},
]
LIM = [
    "旧 11342 件/旧 8 中断工件/2 源旧字节/此前 M19 签收按 STOPPED baseline 签名见证复用，未重新哈希；本审实算范围=冻结 36 件+停止清单+原报告+澄清权威文件。",
    "复审方原生路由（provider/model）会话内不可观测：provider=null，model 取 harness 系统提示声明值，由 root job 核填。",
    "live Doris 为 root 恢复的既有开发 Docker（FE 协议版本串 5.7.99，Doris 4.1.5 见冻结 root JSON）；仅触达固定候选库 commerce_dw_cand_g514423729791，未触生产/active 库。",
    "身份负向夹具位于本复审目录并使用 \\\\?\\ 长路径前缀（cwd 深层致父 manifest 相对路径超 MAX_PATH）；12 例中 8 例受控 patch 绑定 sha 钉值以逼出内容层校验，钉值层本身由 binding_bytes_tampered（真实钉值）覆盖。",
    "作者 probe 复跑件=作者脚本逐字节拷贝+仅 REPO 一行改指 E 仓，与复审方独立 oracle 脚本严格区分；作者合成 dryrun 未作证据。",
    "运行时 Windows + 仓内 .venv Python 3.12.2（python -B）；date.fromisoformat 行为随 Python 版本变化（>=3.11 接受额外 ISO 形式），B1 在该钉定运行时复现。",
    "未做 git 操作；除冻结 36 件与跨文档自洽外，无法独立证明仓内其他既有文件未被改动，沿用停止清单 existing_legacy_source_modifications=[] 的声明。",
    "停止清单 reviewer_native_model（glm-5.3-flash）指原 Flash 复审（陷插件管理循环，未做业务验核）；本审为替补，未接触其文件或结论。",
]
review = {
    "review_id": "MC-07B2-review-recovery", "stage": "MC-07B2", "revision": 2, "verdict": "fail",
    "generated_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    "reviewer_session": V["reviewer_session"], "actual_turn": 1, "native_tier": "pro", "provider": None, "model": "glm-5.4",
    "model_source": "harness system-prompt declaration; not independently verifiable in-session; root job to fill/confirm",
    "reviewer_role": "independent native DSH-pro substitute reviewer; original Flash reviewer produced no business verification and was not contacted",
    "producer_session": "session-b99909a4-f626-4589-ad20-0b92c54829a8", "producer_actual_turn": 1,
    "report_sha256": H["report"]["actual"], "stopped_manifest_sha256": H["actual_manifest_sha256"],
    "frozen_files_verified": {"count": H["file_count"], "all_sha256_match": H["all_36_match"], "root_clarification_ok": H["clarification_ok"],
                              "cross_document_consistency_ok": H["all_cross_checks_ok"], "rechecked_unchanged_at_end": True},
    "verdict_basis": "125 项检查 124 过；唯一失败 NEG_window_format_guard_must_refuse_noncanonical_iso_forms_before_sql（真实缺陷 B1：公开 API 对星期日期串不拒绝→静默 NULL/空集，M10 泄漏非守卫 ValueError）。"
                     "8 指标数值、口径、元数据、身份守卫、参数守卫、SQL 守卫、live 类目白名单全部真实核过；按“遇真缺陷正常 fail”裁决。",
    "checks_summary": {"total": V["summary"]["checks"], "passed": V["summary"]["passed"], "failed": V["summary"]["failed"]},
    "checks": V["checks"],
    "blocking_findings": [B1], "non_blocking_findings": NB, "limitations": LIM,
    "verified_values": {
        "parent": {"db": V["live"]["live_identity"]["database()"], "dv12": "514423729791", "manifest_sha_eq_binding": V["live"]["live_identity"]["manifest_sha_eq_binding"]},
        "M01_full": {"value": S["M01"]["value"], "repr": repr(S["M01"]["value"]), "ods_layer_oracle": O["ods_full"][0], "signed_anchor": ANCHOR["m01"]},
        "M02_full": {"value": S["M02"]["value"], "ods_layer_oracle": O["ods_full"][1]},
        "M04_full": {"value": S["M04"]["value"], "numerator": S["M04"]["numerator"], "denominator": S["M04"]["denominator"]},
        "M10": {"full_rows": 23, "states_observed": O["m10_states_observed"], "dws_policy_version": O["m10_policy_versions_in_dws"],
                "june_only": O["m10_june"], "oracles": ["python policy re-implementation", "reference policy SQL executed literally on Doris", "signed dws_sales_monthly_v1"]},
        "M11": {"june": O["m11_june"], "full_total_decimal_exact": ANCHOR["m01"], "flag0": O["m11_flag0"], "share_scale": O["m11_share_scale"]},
        "M13_full": {k: S["M13"][k] for k in ("base_orders", "delivered_total", "missing_delivered", "missing_estimated", "time_anomaly", "late_orders", "late_rate", "exclusion_identity_ok")},
        "M15_full": {"orders_with_representative": S["M15"]["orders_with_representative"], "value": S["M15"]["value"]},
        "M16_full": {k: S["M16"][k] for k in ("eligible_orders", "rated_orders", "unrated_orders", "bad_1_2_orders", "bad_review_rate")},
        "M16_old_max_caliber_would_be": ANCHOR["bad_max"], "rep_lower_than_max": ANCHOR["rep_lower"],
        "live_category_whitelist": O["live_categories"], "half_open_additivity": V["live"]["half_open"], "empty_window_null_conventions": V["live"]["empty_window"]},
    "negatives": {"param_factory0": V["identity_param_sql_negatives"]["summary"]["param"], "unknown_kwargs_typeerror": V["identity_param_sql_negatives"]["summary"]["unknown_kw"],
                  "identity_cases_x_metrics": f"{len(V['identity_param_sql_negatives']['identity']) - 1}x8 factory0",
                  "sql_layer_zero_execute": len(V["identity_param_sql_negatives"]["sql_layer"])},
    "author_unittest_rerun": {k: U[k] for k in ("tests_run", "failures", "errors", "ok", "all_writes_and_deletes_inside_reviewer_dir", "repo_pyc_written_during_run")},
    "author_probe_rerun": V["author_probe_rerun"], "cli_smoke": V["cli_smoke"],
    "core8_candidate_adapter_implemented": True, "local_default_metric_coverage": "8/20",
    "local_release_approved": False, "production_deployment_required": False, "full_project_complete": False,
    "signing_scope": "本审仅针对 core8 候选只读适配器（固定 514 候选）；verdict=fail → 未签任何对象；不签默认 20 聊天/KB/V1。",
    "artifacts": {n: {"abs_path": str(HERE / n), "sha256": sha_file(HERE / n)} for n in (
        "verify.py", "verify_result.json", "vcommon.py", "verify_identity_neg.py", "verify_live.py", "verify_oracle.py", "verify_oracle2.py", "verify_iso.py",
        "hash_frozen.py", "hash_frozen_result.json", "run_unittest.py", "unittest_result.json", "unittest_run.txt", "real_probe.py", "real_probe.json",
        "real_probe_run.log", "explore.py", "explore_result.json", "probe_m13_month.py", "probe_m10_mom.py", "probe_m10_mom.log", "write_review.py")},
    "repo_readonly": str(REPO), "writes_confined_to": str(HERE),
}
(HERE / "review.json").write_text(json.dumps(review, ensure_ascii=False, indent=1), encoding="utf-8")

md = [f"# MC-07B2 独立复审（替补 · 原生 DSH-pro）—— review_id `{review['review_id']}`", "",
      f"**verdict = FAIL**（125 项检查 124 过；1 条阻断 B1，影响面小、修法 2 行）。8 指标数值/口径/元数据/身份/参数/SQL 守卫/live 类目白名单均已对真实 Doris 核过；"
      f"按“遇真缺陷正常 fail”裁决，未签任何对象。", "",
      f"- 复审会话：`{review['reviewer_session']}`（actual_turn 1，native_tier pro，provider null / model glm-5.4 为 harness 声明，待 root 核填）",
      f"- 作者会话：`{review['producer_session']}`（actual_turn 1）",
      f"- 原报告 SHA256 `{review['report_sha256']}`；停止清单 SHA256 `{review['stopped_manifest_sha256']}`；冻结 36 件逐件实算全等，收尾复核仍未变",
      "", "## 已核事实（真实候选库 `commerce_dw_cand_g514423729791`，51 次公开 API 真实调用 + 独立 oracle）", "",
      "| 项 | 适配器实测 | 独立 oracle / 已签锚 |", "|---|---|---|",
      f"| M01 全期 | `{S['M01']['value']!r}`（repr 精确） | ODS 层 `{O['ods_full'][0]}`；dq10 `{ANCHOR['m01']}` |",
      f"| M02 全期 | {S['M02']['value']} | ODS 层 {O['ods_full'][1]} |",
      f"| M04 全期 | {S['M04']['value']!r} = {S['M04']['numerator']}/{S['M04']['denominator']} | 先聚合再除 |",
      f"| M10 | 23 行；三态 {O['m10_states_observed']}；可比 18 月；六月单查 prev={O['m10_june']['prev_ym']} amount={O['m10_june']['prev_amount']} mom={O['m10_june']['mom_pct']!r} | 策略 Python 复刻逐月等；参考策略 SQL 在 Doris 字面执行（三态/可比/金额全等，mom 差≤scale-6 截断）；已签 dws decimal(38,10) 逐月 10 位等 |",
      f"| M11 | 六月 65 行，month_total={O['m11_june']['month_total']}=M01 六月；top {O['m11_june']['top']} share={O['m11_june']['top_row']['share']}；UNKNOWN(-1) 保留 | 桥表基表 oracle；已签 d07 视图 SQL 字面执行 65/65 精确等；全期 Σamount=13221498.11（Decimal 精确）；23 个月分母=M01 月序列 |",
      f"| M13 全期 | {S['M13']['base_orders']}/{S['M13']['delivered_total']}/{S['M13']['missing_delivered']}/{S['M13']['missing_estimated']}/{S['M13']['time_anomaly']}/{S['M13']['late_orders']} | 基表派生（合格/超时从原始列重算）全期/六月/按月全等 |",
      f"| M15 全期 | {S['M15']['orders_with_representative']} / `{S['M15']['value']!r}` | 两路评分 oracle（dwd 列 / review 表 ROW_NUMBER） |",
      f"| M16 全期 | {S['M16']['eligible_orders']}/{S['M16']['rated_orders']}/{S['M16']['unrated_orders']}/{S['M16']['bad_1_2_orders']} | 基表 oracle；旧 max 口径会是 {ANCHOR['bad_max']}（差 113 单 rep<max），未沿用 |",
      f"| live 类目白名单 | {O['live_categories']['n']} 个类目 0 违规，公开 API 全部接受 | 零网络哨兵 |",
      "", f"- 负向：参数 {review['negatives']['param_factory0']} 例 factory0；未知参 8 例 TypeError 不吞；身份 12×8 指标 factory0（物理+内容：缺件/篡改字节/错 DB/错 DV/错 manifest sha/错路径/非只读）；"
      f"SQL 守卫层 13 例（跨库/非白名单/三段名/多语句/写/SHOW/零引用）显式码且 execute=0。",
      f"- 作者 25 单测复跑 25/25（FIXTURE 重定向到复审目录，写/删零越界，仓库零 pyc）。",
      f"- 作者 probe 复跑 exit=1：22 检查 20 过 2 败（均为探针侧过约束，见 N1）。",
      "", "## 阻断发现", "", f"### {B1['id']} · {B1['code']}（阻断 · 影响低 · 修法 {B1['fix_size']}）", "",
      f"- **位置**：{B1['location']}", f"- **问题**：{B1['summary']}", "- **真实公开 API 证据**："]
md += [f"  - `{e['call']}` → {e['result']}" + (f"（规范同窗：{e['canonical_same_window']}）" if "canonical_same_window" in e else "") for e in B1["evidence_public_api_live"]]
md += [f"- **为何阻断**：{B1['why_blocking']}", "- **最小修法（复审方未代改）**："] + [f"  - `{l}`" for l in B1["minimal_fix_not_applied_by_reviewer"]]
md += [f"- **复审范围**：{B1['re_review_scope']}", "", "## 非阻断发现", ""]
md += [f"- **{n['id']} {n['code']}**（{n['target']}）：{n['detail']} 建议：{n['suggestion']}" for n in NB]
md += ["", "## 局限", ""] + [f"- {l}" for l in LIM]
md += ["", "## 产物（均在复审目录，E 仓只读未改）", "", f"完整检查清单 {review['checks_summary']['total']} 条与各项证据见 `review.json` / `verify_result.json`；"
       "独立脚本：verify.py（总装）、verify_identity_neg.py、verify_live.py、verify_oracle.py、verify_oracle2.py、verify_iso.py、vcommon.py、hash_frozen.py、run_unittest.py；"
       "作者 probe 拷贝件 real_probe.py（仅 REPO 一行差异）→ real_probe.json；指纹 evidence_manifest.json。", "",
       f"**签署范围**：{review['signing_scope']}", ""]
(HERE / "review.md").write_text("\n".join(md), encoding="utf-8")
print(json.dumps({"verdict": review["verdict"], "checks": review["checks_summary"], "blocking": len(review["blocking_findings"]),
                  "non_blocking": len(NB), "limitations": len(LIM)}, ensure_ascii=True))
