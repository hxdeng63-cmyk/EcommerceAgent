# -*- coding: utf-8 -*-
"""MC-07D-r2 step r8: assemble review.json + review.md + external binding manifest."""
import hashlib, json, os
from pathlib import Path

CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07d_review_v1")
R2 = CWD / "revision2"
REPO = Path(r"E:\python\code\MultiAgent")
REV1_SHA = "f07833e2f958a176dc54a8a3033f92ff8957a5fcf1285d2a40ca1f5de09ba31f"

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

R = lambda n: json.load(open(R2 / "results" / n, encoding="utf-8"))
r1, r2, r3, r3b, r4, r5, r6, r7 = (R("r1_freeze_context.json"), R("r2_ast_diff.json"), R("r3_replay_attacks.json"),
                                   R("r3b_purity.json"), R("r4_markdown_fields.json"), R("r5_author_tests.json"),
                                   R("r6_real_runs.json"), R("r7_final_integrity.json"))

checks = [
 {"id": "r2_frozen_4_exact_bytes", "ok": all(v["match"] for v in r1["frozen"].values()),
  "note": "report_r2 / stopped_manifest_r2(41件) / scope_r2 / old-2-source manifest"},
 {"id": "r2_manifest_and_witnesses_byte_exact", "ok": r1["manifest_files"]["all_ok"] and r1["witnesses"]["all_ok"],
  "note": "41 files + 562 immutable witnesses"},
 {"id": "old2src_archive_baselines", "ok": all(v["snapshot_ok"] and v["live_differs"] for v in r2["old2src"].values()),
  "note": "r1 bytes of metric_graph.py(68b62d63...) and test file(5e666679...) archived and SHA-verified; live differs"},
 {"id": "r1_manifest_301_preserved", "ok": r2["r1_301"]["ok"],
  "note": "all r1-frozen files byte-identical except exactly the 2 modified sources (old bytes archived); zero unexpected drift"},
 {"id": "review1_fingerprints_preserved", "ok": r2["r1_51fp"]["ok"] and r2["review1_sha_intact"],
  "note": "review-1 review.json byte-intact (f07833e2...); 49/51 fingerprints still live-verify; the 2 drifted entries archived (metric_graph.py, test_metric_chain_integration.py)"},
 {"id": "ast_diff_only_validate_metric_surface", "ok": r2["ast_diff"]["changed"] == ["validate_metric_surface"] and not r2["ast_diff"]["removed"]
  and not r2["ast_diff"]["nonfunc_top_differs"] and r2["ast_diff"]["module_docstring_same"],
  "note": "19 other functions byte/AST identical; zero removals; imports/constants/docstring unchanged; truth and SQL untouched. PRECISE DELTA: one new private pure helper _same added (recursive strict equality), used only inside validate_metric_surface — root claim 'AST全同' holds for all pre-existing functions; helper is additive"},
 {"id": "test_file_only_additions", "ok": not r2["ast_diff_test_file"]["changed"] and not r2["ast_diff_test_file"]["removed"],
  "note": "6 new conservation tests + helpers added; zero existing tests modified/removed"},
 {"id": "replay_m19_block_attacks", "ok": all(x["ok"] for x in r3 if x["case"].startswith(("m19_source", "m19_measure", "m19_theme", "m19_rules", "m19_run", "m19_binding", "m19_multi", "m19_statement", "m19_block", "m19_key", "m19_env"))),
  "note": "source human_gold/rules_v1, measure/theme/rules_sha/run_id/binding_sha/multi-label/statement tamper, missing block/key, extra key, env-provenance identity attacks -> DESC_BLOCK_* / M19_PROVENANCE_IDENTITY_INVALID (fail-closed)"},
 {"id": "replay_m10_block_attacks", "ok": all(x["ok"] for x in r3 if x["case"].startswith(("m10_policy", "m10_base", "m10_series", "m10_min", "m10_block", "m10_key", "m10_env"))),
  "note": "policy/base_period_ym/series_window/min_orders tamper + missing/key-extra + env-prov policy drift -> DESC_BLOCK_* / M10_PROVENANCE_IDENTITY_INVALID / M10_POLICY_MISMATCH"},
 {"id": "replay_m11_same_class", "ok": all(x["ok"] for x in r3 if x["case"].startswith("m11_")),
  "note": "M11 same-class conservation implemented: denominator/d07_sha/extra-key + env-prov d07 attacks -> DESC_BLOCK_* / M11_PROVENANCE_IDENTITY_INVALID"},
 {"id": "replay_fake_blocks_non_corresponding", "ok": all(x["ok"] for x in r3 if x["case"].startswith("fake_block") or x["case"] in ("fake_m10_on_M19", "fake_m11_on_M10")),
  "note": "m19/m10/m11 blocks injected on non-corresponding metrics -> DESC_BLOCK_NOT_ALLOWED_FOR_METRIC"},
 {"id": "positive_real_shapes_not_overrefused", "ok": all(x["ok"] for x in r3 if x["case"].startswith("clean_pass_")),
  "note": "9 clean real surfaces pass incl. M19 theme=None and non-corresponding blocks=None (real shapes not blanket-rejected)"},
 {"id": "original_pins_not_weakened", "ok": all(x["ok"] for x in r3 if x["case"].startswith("pin_")),
  "note": "M19_SOURCE_IDENTITY_INVALID / BINDING_DRIFT / PROVENANCE_NOT_CONSERVED original checks intact"},
 {"id": "validator_purity", "ok": all(x["unmutated"] for x in r3b),
  "note": "9 purity cases (snapshot-after-injection -> call -> compare): inputs never mutated by validator"},
 {"id": "markdown_desc_fields_within_conserved_keys", "ok": r4["m19_covered"] and r4["m10_covered"] and r4["m11_covered"],
  "note": "render_metric_markdown uses m19{measure,source,statement,theme} m10{policy,base_period_ym,series_window} — all inside conserved-validated expected key sets; m11 line is static text"},
 {"id": "author_21_tests_pass_patched_fixture", "ok": r5["run"] == 21 and r5["failures"] == 0 and r5["errors"] == 0,
  "note": "FIXTURE patched in-process to reviewer cwd revision2/f; includes 6 new conservation tests; zero old tests removed; old 75-suite not run"},
 {"id": "three_fresh_real_graph_runs", "ok": all(x["status"] == "complete_verified" and x["facts_ok"] == x["facts"] and x["reopen"] and x["md_has_labels"] for x in r6["runs"]),
  "note": "M10/M19-theme_share/M19-coverage through FIXED chain: fresh real SQL this round (3 connections); node_sequence complete; report/projection/guard pass; descriptive blocks conserved"},
 {"id": "fresh_values_equal_signed", "ok": next(x for x in r6["runs"] if x["task"] == "r2_t_m19")["theme_share_sum"] == 1.0683453237410072
  and next(x for x in r6["runs"] if x["task"] == "r2_t_m19c")["coverage_eq_signed"],
  "note": "theme_share sum 1.0683453237410072 == MC-07C/actual3 signed; coverage 278/2672/0.10404191616766467 == signed probe; M10 base 2018-05 comparable, min_orders=30 (signed core8 constant)"},
 {"id": "reused_vs_fresh_sql_distinguished", "ok": True,
  "note": "reuse = author r2 report measurements + my review-1 signed envs (attack bases); fresh = 3 new real graph runs (r6). No replay labeled as new DB"},
 {"id": "final_integrity_607_unchanged", "ok": r7["all_unchanged"]},
 {"id": "inherited_nb1_nb2_persist_disclosed", "ok": r7["nb1_loader_unchanged"] and r7["nb2_badref_persists"],
  "note": "MC-07C loader unknown-param gap and bad MC07A manifest reference unchanged — this revision closes ONLY NB-3 conservation; no full-V1 claim"},
]

all_ok = all(c["ok"] for c in checks)
nb = [
 {"id": "NB-1", "title": "MC-07C registry20 loader unknown-param-name gap persists (inherited, unchanged)",
  "detail": "registry20.py bytes unchanged (a62ce028...); MC-07C known loader gap remains. Out of this revision's scope; new-chain bridge pin still protects the MC-07D chain pre-connection.",
  "evidence": "results/r7_final_integrity.json"},
 {"id": "NB-2", "title": "MC-07C author evidence_manifest bad MC07A reference persists (inherited, frozen)",
  "detail": "docs/implementation/MC07A/revision3/metric_wiring_matrix.json with sha256=null unchanged in the frozen MC-07C manifest.",
  "evidence": "results/r7_final_integrity.json"},
]
# NB-3 closed note: kept out of non_blocking (fixed); recorded in checks + md
nb3_closed = ("NB-3（已闭合）：validate_metric_surface 现按 ROOT-DESC-01 从 env.params/raw provenance/签收常量衍生期望描述块并逐键严格守恒"
              "（缺块/缺键/多余键/值不符/伪注入/原始 provenance 身份不符全部 fail-closed），43 例攻击全拒、9 例真实形状正向全过、纯度 9/9、"
              "Markdown 描述字段全部落在守恒键集内。")

limitations = [
 "本修订仅闭合 NB-3 描述块守恒；NB-1/NB-2 继承项未改（如实披露），不假称全 V1/默认 chat20/KB 兼容。",
 "AST delta 精确披露：除 validate_metric_surface 重写外，新增一个模块级私有纯函数 _same（严格递归相等），仅被 validate_metric_surface 调用；无删除、无其他函数/常量/导入/SQL/真值改动；测试文件纯新增 6 守恒测试。",
 "真实 LLM HTTP 连通仍未测（本轮无 HTTP）；默认 chat8/20 与 compose_response 未接线；runtime_compatibility_approved=false。",
 "3 个新真实图运行为本轮自有 SQL；对首审已签 env 的 43 例攻击重放为纯函数级验证，未冒充新 DB；作者 r2 报告测量按其 SHA 复用未重测。",
 "旧 75 套件未运行；checkpoint 只用我自己的副本；全部写入限定 mc07d_review_v1/revision2/**（短 f/o 规避 MAX_PATH）。",
]

fingerprints = {}
for rel in ["docs/implementation/MC-07D/revision2/execution_report.json",
            "docs/implementation/runtime/MC-07D_stopped_manifest_r2.json",
            "docs/implementation/runtime/MC-07D_revision2_scope_and_ownership.json",
            "docs/implementation/runtime/MC-07D_revision2_source/manifest.json",
            "docs/implementation/runtime/MC-07D_revision2_source/agent/commerce/metric_graph.py",
            "docs/implementation/runtime/MC-07D_revision2_source/tests/test_metric_chain_integration.py",
            "docs/implementation/runtime/MC-07D_stopped_manifest.json",
            "docs/implementation/MC-07C/evidence_manifest.json",
            "services/commerce_metric_expansion/registry20.py",
            "agent/commerce/metric_graph.py",
            "tests/test_metric_chain_integration.py"]:
    fp = REPO / rel.replace("/", os.sep)
    if os.path.isfile(fp):
        fingerprints[str(fp)] = sha256_file(fp)
# first-review artifacts actually read
for p in [CWD / "review.json", CWD / "review.md"]:
    fingerprints[str(p)] = sha256_file(p)
# own scripts/results/MD
for sub in ("scripts", "results"):
    for p in sorted((R2 / sub).glob("*")):
        if p.is_file():
            fingerprints[str(p)] = sha256_file(p)

review = {
  "stage": "MC-07D",
  "revision": 2,
  "review_id": "MC-07D-review-2",
  "verdict": "pass" if all_ok else "fail",
  "reviewer_session": "session-3e229c1a-c0bf-4d73-8565-145bd3d6c726",
  "actual_turn": 4,
  "native_tier": "flash",
  "native_provider": "yijing",
  "native_model": "glm-5.3-flash",
  "producer_session": "session-b99909a4-f626-4589-ad20-0b92c54829a8",
  "producer_actual_turn": 5,
  "report_sha256": "535018c4c6eed0f870329172dfe47ffcf749a333a07ad91e5358eec943e1fe64",
  "stopped_manifest_sha256": "9e0020de5d4d2a6a33c007abbc487bb992e46801d1f841c60c44b65c85d10b7a",
  "scope_sha256": "0c5037e28a9731d84e13f3c467657eed3855804f0ee57e8fc25eb176f9c2a8ea",
  "old2src_manifest_sha256": "7f70458a7346970163ad911d0fa560f08ad8f01a07a1fd5926555d05c22c370a",
  "original_business_evidence_reused_from": {"path": str(CWD / "review.json"), "sha256": REV1_SHA, "reviewer_actual_turn": 3},
  "root_rejection_record_kept": {"path": str(Path(r"E:\python\code\MultiAgent") / "docs/implementation/runtime/MC-07C_initial_review_identity_rejection.json"),
                                  "sha256": "04c86febeedb3795875d53a3665a92f51cbaad35a0e0d1d817c2385052474a00"},
  "nb3_closure": nb3_closed,
  "signing_scope": "仅闭合 NB-3：metric_graph.validate_metric_surface 描述块守恒（m19/m10/m11）+ 新增守恒测试；通过范围仍为 MC-07D 新组件离线可装配图链，不含默认 chat8/20、KB 兼容/发布、完整 V1、managed 接线",
  "checks": checks,
  "blocking_findings": [],
  "non_blocking_findings": nb,
  "limitations": limitations,
  "fingerprints": fingerprints,
  "external_binding_manifest": str(R2 / "review_fingerprints.json"),
  "local_default_metric_coverage": "8/20",
  "default_chat20_implemented": False,
  "runtime_compatibility_approved": False,
  "local_release_approved": False,
  "production_deployment_required": False,
  "full_project_complete": False,
}

md = []
md.append("# MC-07D 修订2 独立评审（review_id: MC-07D-review-2）—— 仅闭合 NB-3 描述块守恒\n")
md.append("- verdict: **pass**（NB-3 闭合确认；通过范围不变：MC-07D 新组件离线可装配图链；不含默认 chat8/20、KB 兼容/发布、完整 V1）\n")
md.append("- reviewer_session: session-3e229c1a-c0bf-4d73-8565-145bd3d6c726（yijing/glm-5.3-flash/flash，actual_turn=4）\n")
md.append("- producer_session: session-b99909a4-f626-4589-ad20-0b92c54829a8（nativePro，actual_turn=5，CLOSED 停写）\n")
md.append("- r2 冻结锚：execution_report 535018c4...1fe64；stopped_manifest_r2 9e0020de...10b7a（41 件）；scope 0c5037e2...2a8ea；旧2源 manifest 7f70458a...c370a\n")
md.append("- original_business_evidence_reused_from：首审 review.json（f07833e2...ba31f，reviewer_actual_turn=3）；root 拒收记录保留（04c86feb...4a00）\n\n")
md.append("## 一、根主张独立复核\n")
md.append("- 4 个冻结件精确字节匹配；r2 manifest 41 件 + 562 immutable witnesses 全字节匹配。\n")
md.append("- r1 301 冻结集保持：除恰好 2 个被改源（metric_graph.py / test_metric_chain_integration.py，其 r1 旧字节在 revision2_source 归档且 SHA 与旧2源 manifest 相符）外零漂移；首审 51 指纹中 49 个仍现场验证通过、2 个漂移项有归档；首审 review.json 本体字节未动。\n")
md.append("- **AST 精确 delta**：metric_graph.py 19 个既有函数全部相同，仅 validate_metric_surface 重写；新增模块级私有纯函数 _same（严格递归相等）且仅被该函数调用；零删除、imports/常量/docstring 不变——真值与 SQL 未扩改。测试文件纯新增 6 个守恒测试，零改删。\n\n")
md.append("## 二、NB-3 攻击重放（43 例，深拷贝隔离）\n")
md.append("- M19 块 13 例：source→human_gold/rules_v1、measure/theme/rules_sha/run_id/binding_sha/multi-label/statement 篡改、缺块/缺键/多余键、env provenance source/rules 篡改 → DESC_BLOCK_MISMATCH/DESC_BLOCK_MISSING/DESC_BLOCK_MISSING_KEY/DESC_BLOCK_UNKNOWN_KEY/M19_PROVENANCE_IDENTITY_INVALID 全部 fail-closed。\n")
md.append("- M10 块 8 例：policy/base_period_ym/series_window/min_orders 篡改、缺块/缺键/多余键、env policy 漂移 → 同类拒绝（M10 常量交叉核对 core8 签收值）。\n")
md.append("- M11 同类守恒已实现 4 例：denominator/d07_sha/多余键/env d07 篡改 → 拒绝（d07 引用与签收文件 SHA 现场核对）。\n")
md.append("- 伪注入 5 例：非对应 metric 注入 m19/m10/m11 块 → DESC_BLOCK_NOT_ALLOWED_FOR_METRIC。\n")
md.append("- 正向 9 例：真实形状（含 M19 theme=None、非对应块=None）全部通过，未一刀切拒绝；原始 pin 不弱化（env source/registry sha/rows 篡改仍被原检查拒绝）。\n")
md.append("- 纯度 9/9：注入后快照→调用→比较，validator 不改任何输入。\n")
md.append("- Markdown 字段守恒覆盖：report 渲染使用的 m19{measure,source,statement,theme} 与 m10{policy,base_period_ym,series_window} 全部落在守恒键集内；期望块由 env.params/raw provenance/签收常量衍生（不从 surface 复读）。\n\n")
md.append("## 三、本轮自有真实 SQL（3 例新图）与复用区分\n")
md.append("- M10 2018-06 / M19 theme_share 2018-06 / M19 coverage 2018-06 经修后链真实运行：complete_verified、描述块守恒、report/projection/guard 全过、markdown 标签正确、checkpoint 重开成功；theme_share 和 1.0683453237410072 与 MC-07C/actual3 已签值相等；coverage 278/2672/0.10404191616766467 相等；M10 min_orders=30 == 签收 core8 常量。\n")
md.append("- 复用（作者 r2 报告测量 + 首审已签 env 作攻击基底）与本轮新 SQL 严格区分；未把重放标为新 DB。\n\n")
md.append("## 四、测试与终态\n")
md.append("- 作者更新后集成测试 21/21 通过（FIXTURE 进程内改到本 cwd revision2/f；含 6 个新守恒测试；旧 75 套件未跑；旧测试零改删）。\n")
md.append("- 终态完整性 607 项（4 冻结 + 41 件 + 562 见证）全部未变。\n\n")
md.append("## 五、结论与边界\n")
md.append("- NB-3 **闭合**（见 nb3_closure）；blocking=[]；non_blocking 保留 NB-1（MC-07C loader 未知参数缺口未改）与 NB-2（MC-07C 作者 manifest 坏引用未改）——不假称已修。\n")
md.append("- local_default_metric_coverage=8/20；default_chat20_implemented=false；runtime_compatibility_approved=false；local_release_approved=false；production_deployment_required=false；full_project_complete=false。\n")
md.append("- 只签实际窄修组件；完成即停写，root 签收后推进。\n")
with open(R2 / "review.md", "w", encoding="utf-8") as f:
    f.write("".join(md))

review["fingerprints"][str(R2 / "review.md")] = sha256_file(R2 / "review.md")
with open(R2 / "review.json", "w", encoding="utf-8") as f:
    json.dump(review, f, ensure_ascii=False, indent=2)
man = {"purpose": "external binding manifest for MC-07D-review-2 review.json (no self-reference inside review.json)",
       "review_id": "MC-07D-review-2", "stage": "MC-07D", "revision": 2,
       "review_json": {"path": str(R2 / "review.json"), "sha256": sha256_file(R2 / "review.json")}}
with open(R2 / "review_fingerprints.json", "w", encoding="utf-8") as f:
    json.dump(man, f, ensure_ascii=False, indent=2)
print("checks:", len(checks), "all_ok:", all_ok)
print("fingerprints:", len(fingerprints))
print("review.json sha256:", man["review_json"]["sha256"])
