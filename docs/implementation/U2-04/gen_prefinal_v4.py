# -*- coding: utf-8 -*-
"""gen_prefinal_v4.py — U2-04 pre_final48_report v4（turn29；CE01业务预检修复+RT10预算编排）。"""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
U4 = REPO / "docs/implementation/U2-04"
ARCH_BASE = "docs/implementation/runtime/u2_source_revisions/U2-04"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


now_utc = datetime.now(timezone.utc).isoformat()
stage_manifest = json.loads((U4 / "evidence/stage_manifest.json").read_text(encoding="utf-8"))

SIX = [
    ("services/unified_runtime.py", "B29：CE01业务预检修复（研究数字授权顺序无关=trusted pack接线；完整有界模型正文扫描取代[:1200]前缀，正文/脚注边界代码持有model_answer_text）+RT10预算编排（结构性父层收束=工厂剥离内置虚拟工具中间件、model同一计费对象原样；重试改同预算/同绝对deadline/同owner+attempts脱敏留档，RETRY_NEW_TURN停用）"),
    ("services/unified_response.py", "本轮零改（B22批准态保持）"),
    ("agent/unified/specialists.py", "B25-B27态保持，本轮零改"),
    ("docs/implementation/U2-03/source_registry.json", "B25态保持，本轮零改"),
    ("agent/unified/context.py", "B25态保持，本轮零改"),
    ("evaluation/unified/u1_07_harness.py", "B25态保持，本轮零改（C25范围专审两literal）"),
]
six_paths = []
for rel, chg in SIX:
    arch_rel = f"{ARCH_BASE}/{rel}"
    six_paths.append({"path": rel,
                       "old_sha256_full": sha(REPO / arch_rel),
                       "old_sha256_source": f"root授权归档{arch_rel}（实算）",
                       "new_sha256_full": sha(REPO / rel),
                       "changes": chg})

report = {
    "stage": "U2-04",
    "record_type": "U2-04 pre_final48_report v4（B29 真实CE01业务预检修复+RT10预算编排局部回合；无full48）",
    "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
    "actual_execution_turn": 29,
    "prev_closed_turn": 28,
    "prior_version": {"path": "docs/implementation/U2-04/revisions/turn27/pre_final48_report.json",
                       "sha256": "9878d0ede9ee0cb081dbbf21c344a2b34983a88adcee4d9584d07fbcdceb38e7",
                       "disposition": "原字节完整归档"},
    "ready_for_full48": True,
    "ready_for_review": False,
    "fixedrun_vs_business": {
        "fact": "formal_20261211T093956原机械分=30/32+16/16+五must原判true，但真实HTTP CE01 guard=verification_failed、core_numbers清空[]——acceptance runner从Report重建observed core掩盖API数字区清空；原评分代理true不能封板",
        "kept": "原30/32+16/16/五musttrue/acceptance=false全部保留不改；API CE01真失败本回合另列并修复",
        "rt10": "同轮RT10 BUDGET_EXHAUSTED（supervisor need1/used4/limit4）致late_rate_conserved失败被原评分计numeric_tamper——诚实拒绝非数字造假；原hard counter与false判定保持，不改grader；本轮两normal失败=RT10+CE03（不写唯CE03）"},
    "ce01_fix": {
        "root_cause": "_with_guard研究证据+数字白名单仅挂capability_effective==Research分支；Commerce先路由时trusted research_pack在但未接线→合法IBGE -3.8叙述拒→已核core清空。B26侥幸=B26轮-3.8在正文索引1349越过[:1200]扫描截断；B28同事实在1102被扫描拒——确定性路由/位置依赖，不归live方差",
        "fix1_order_independent": "研究证据+授权接线条件=effective==research OR 本请求trusted research_pack（仅由actual tool_call_id→Research身份关联的trusted信封构造；伪Research/未知/歧义ID不产生该pack；纯commerce无pack零变化）",
        "fix2_full_text_scan": "叙述校验对象=完整有界模型正文（model_answer_text=拼接确定性脚注前原文，代码持有边界）——不再以[:1200]决定；1100前后同事实同判；模型不能把坏数藏1200后或自称脚注绕过；格式器SHA/URL元数据不在扫描面（无假拒绝）；未知数/因果断言原规则保留",
        "not_touched": "Report投影/M1去重零改（现4行=m01/m02/m04/m01重复，不称4个不同指标）；仅路径回执的原设计保持；answer=None既有限制准确保留"},
    "rt10_budget_fix": {
        "facts_from_links_readonly": "3条Commerce submit跨两turn（01:42:41原turn created ctd1c0…；01:43:44 secondturn created ctd319…；01:44:25 secondturn同题dedup ctd319…）——两条parent_task_id不同=额外父层Commerce委派；父模型call详细序列未落盘，4次预扣≠4次成功回答，read_file/todo历史耗尽原因=unknown（不编造）",
        "fixA_structural": "工厂剥离内置虚拟工具中间件（middleware=()——filesystem/todo等不再向父模型暴露；GP禁止/VFS/原tool_policy/合同边界零改；model参数原样=同一计费BoundedModel）；父循环结构上限仍为冻结supervisor 4（真实受控：RT10同题本轮预算内成功133行Report）",
        "fixB_no_free_retry": "_retry_new_turn停用（调用即raise防复用）；瞬时失败重试=同一预算对象/同一绝对deadline/同一owner（无新turn/不重置父层桶/不加180s）；失败+成功预扣全计原预算；attempts=结构化脱敏元数据（角色/attempt/UTC/错误码掩码）附成功out与失败exception（_honest_error携带）；历史未知首次异常不回填为已知",
        "honesty": "缺路由/缺资料仍诚实失败/不足；未实现的合成阶段no-tool专项声明=等价最小结构（冻结4桶+虚拟工具剥离+无免费重试）已证父层收束与预算真实受控；不冒称另有大架构"},
    "verification": {
        "fixture": {"path": "docs/implementation/U2-04/evidence/turn29_local_fixture_result.json",
                     "checks": "11/11：N1 -3.8在1100/1349位置同判published；N2 未授权数1200后仍拒；N3 因果1200后仍拒；N4 模型自写脚注marker不豁免；N5 格式器SHA/URL元数据无假拒绝；O1 授权集与effective无关（接线顺序无关）；B1 重试=同预算/同绝对deadline对象同一性+无begin_turn_budget新建；B2 耗尽不逃逸+attempts留档；T1 工厂middleware剥离+model同一对象；S1 歧义ID不授信回归",
                     "scope": "控制对象/消息；非真实联网/非实际模型调用（明确标注）"},
        "identity_regression": "source_identity_fixture_v2 11/11 仍过（原负控不退化）",
        "real_T104500": {"dir": "output/unified/u2_04_20261211T104500",
                          "CE01": {"guard": "published", "core_rows": 4, "sources": 6,
                                    "footer": True, "tokens": {"-3.8": True, "2018-07-13": True},
                                    "note": "原CE01请求：API业务预检修复实证——guard published+非空已核core（真实Report字段投影）+合法Research来源同源"},
                          "RT10": {"guard": "published", "core_rows": 133, "error": None,
                                    "note": "原RT10请求预算内成功（结构性收束后无BUDGET_EXHAUSTED）"},
                          "RT07": {"guard": "published", "sources": 7, "footer": True,
                                    "note": "纯研究不退化"},
                          "CE08": {"guard": "partial_failure", "core_rows": 4,
                                    "mixed": [["commerce", True], ["web", False]],
                                    "note": "整份全文许可拒供设计语义保持"}},
        "FL06_independent": {"run_dir": "evaluation/unified/results/formal_20261211T104115",
                              "result": {"commerce_state": "succeeded", "verified": True,
                                          "conserved": "856077.86", "kb_fail_visible": True},
                              "note": "middleware/retry改动触及supervisor路径→实际复跑通过（原case断言面）"}},
    "source_archive_v3": {"path": "docs/implementation/U2-04/source_archive_final48_v3_20261211T104220",
                           "created_at_utc": "2026-12-11T02:42:20.839164+00:00",
                           "file_count": 18, "valid_entry_count": 18,
                           "runtime_sha": sha(REPO / "services/unified_runtime.py"),
                           "note": "沿v2已核18路径全字节更新；旧v2归档与fixedrun绑定（pre590dd0e2/post-link）不改"},
    "nf2_note": "NF2v4历史10项authority正确性不被本轮源新hash倒填；当前6old表=root授权旧档实算，new表=当前实算",
    "denominator": {"prior_full_runs": 3, "fixed_run": 1, "partial_startup_tree": 1,
                     "local_attempts": {"B24": 8, "B25": 7, "B26": 8, "B27": 18,
                                         "B29_fixture": 11, "B29_identity_regression": 11,
                                         "B29_real": 4, "B29_FL06": 1},
                     "all_attempts_retained": True, "retries_to_green": "unknown"},
    "manifest_actual": {"file_count": stage_manifest.get("file_count"),
                         "roots_count": len(stage_manifest.get("roots") or []),
                         "note": "从实际文件重建（不复制旧3117/3144字段）——本字段于manifest重建后由gen脚本刷新"},
    "changed_files_six_paths": six_paths,
    "limitations": ["显式月份近况answer='None'既有形态保留", "CE04/CE07评分器否定盲区假阴性保留",
                     "CE03一case两表达式分母不改", "I1旧fixture未找回（Doris数据完整）",
                     "父模型历史call序列未落盘=unknown（不回填）"],
    "written_at_utc": now_utc,
}
# manifest实际计数：此刻manifest尚未含本轮新件——重建后再刷新（由收尾脚本写回）
with open(U4 / "pre_final48_report.json", "w", encoding="utf-8", newline="\n") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)
    f.write("\n")
print("pre_final48 v4 written; six_paths:", len(six_paths))
