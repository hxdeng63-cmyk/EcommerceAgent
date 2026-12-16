# -*- coding: utf-8 -*-
"""M4-04 execution report generator v2（transport 收口升版；两遍式扫描 pre→报告→post）。"""
import hashlib, json, sys
from datetime import datetime
from pathlib import Path

REPO = Path(r"E:\python\code\MultiAgent")
OUT = REPO / "docs/implementation/M4-04"
REL = REPO / "knowledge/generated/m4/release"
sys.path.insert(0, str(REPO / "services"))

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def fres(p):
    p = Path(p)
    return {"path": str(p), "sha256": sha(p), "bytes": p.stat().st_size}
def now(): return datetime.now().astimezone().isoformat(timespec="seconds")

PINNED = {
 "docs/implementation/M4-04/superseded_M4-03/services/m4_release.py": "cc9bba73989fd692783d430608602e14b34446c59953088bf460f961c735fa26",
 "docs/implementation/M4-04/superseded_M4-03/tests/m4/test_corpus_release.py": "908c109c09c2236019df2cb037daa5e817c2f850fe9c9352690b150538db6c21",
 "services/m4_corpus_client.py": "e9a523697bd3b8bb15db27111e98bf9b18bd7f3c36ef653f74078644b27b8ed4",
 "data/processed/m4_reviews/corpus_manifest.json": "575822ec5910f8496dba510985e3dfd17e4a8d33e83946e67713540f7782f6ad",
 "knowledge/generated/m4/release/manifests/corpus__9b660bc6.json": "575822ec5910f8496dba510985e3dfd17e4a8d33e83946e67713540f7782f6ad",
 "docs/implementation/runtime/M4_sdk_timeout_counterexample.json": None,
 "docs/implementation/runtime/M4-04_observed_build_attempts/40b66df910f42dc3.json": "40b66df910f42dc3c5f5da02bf6997ad558f02bc8e81c103385431579860efc6",
}
checks = {}
root_ce_sha = None
for rel, want in PINNED.items():
    got = sha(REPO / rel)
    match = True if want is None else (got == want)
    checks[rel] = {"expected": want, "actual": got, "match": match}
    if "counterexample" in rel:
        root_ce_sha = got
bad = [k for k, v in checks.items() if not v["match"]]
if bad:
    print(json.dumps({"report": "ABORT", "reason": "PINNED_BYTE_DRIFT", "files": bad}))
    sys.exit(5)

# ---------- step1 pre 扫描（固定集；秘密内存注册；报告尚未生成） ----------
import m4_llm_client as llmc
for envf in (REPO / "rawflow/.env", REPO / ".env", REPO / "deploy/doris/.env.local",
             Path.home() / ".m4_secrets" / "m4_doris_m4app.local.env"):
    if Path(envf).exists():
        llmc.load_private_secrets_from_env(Path(envf))
fixed_set = [
 REPO/"services/m4_ragflow_transport.py", REPO/"services/review_index.py", REPO/"services/review_retrieval.py",
 REPO/"scripts/indexing/m4_build_index.py", REPO/"scripts/indexing/m4_retrieval_probes.py",
 REPO/"scripts/indexing/m4_es_dim_probe.py",
 REPO/"tests/m4/test_transport_fake.py", REPO/"tests/m4/test_transport_unit.py",
 REPO/"tests/m4/test_retrieval_release.py", REPO/"tests/m4/test_retrieval_mapping.py",
 REPO/"tests/m4/test_corpus_release.py", REPO/"tests/m4/test_corpus_selection.py",
 REPO/"tests/m4/test_corpus_manifest.py", REPO/"tests/m4/test_corpus_client.py",
 OUT/"m4_index_build.json", OUT/"m4_index_check.json", OUT/"m4_es_dim_probe.json",
 OUT/"m4_retrieval_probes.json", OUT/"m4_release_upgrade_record.json",
 OUT/"m4_corpus_verify_compat_rerun.json", OUT/"superseded/superseded_index.json",
 OUT/"superseded/execution_report.v1.json", OUT/"superseded/execution_report.v1.md",
]
import glob as _glob
fixed_set += [Path(p) for p in _glob.glob(str(REPO / "Temp/m4_04_gen_report*.py"))]
fixed_set += [Path(p) for p in _glob.glob(str(REPO / "Temp/m4_tp_dbg*.py"))]
fixed_set += [Path(p) for p in _glob.glob(str(REPO / "Temp/m4_*_dbg*.py"))]
findings = []
for f in fixed_set:
    if not f.exists():
        continue
    t = f.read_text(encoding="utf-8", errors="replace")
    for v in llmc._REGISTERED_SECRETS:
        if v and v in t:
            findings.append({"file": str(f), "kind": "registered_secret_value"})
pre_scan = {"record_type": "M4-04 v2 pre 发布扫描（固定集；报告尚未生成，如实不含最终报告）",
             "at": now(), "files_scanned": len(fixed_set),
             "registered_secrets_count": llmc.registered_count(),
             "findings_count": len(findings), "findings_head": findings[:5],
             "covers_final_report": False}
(OUT / "security_scan.json").write_text(json.dumps(pre_scan, ensure_ascii=False, indent=1), encoding="utf-8")

# ---------- 事实装载 ----------
build = json.loads((OUT / "m4_index_build.json").read_text(encoding="utf-8"))
build_by = {s.get("step"): s for s in build.get("steps", [])}
check = json.loads((OUT / "m4_index_check.json").read_text(encoding="utf-8"))
es = json.loads((OUT / "m4_es_dim_probe.json").read_text(encoding="utf-8"))
probes = json.loads((OUT / "m4_retrieval_probes.json").read_text(encoding="utf-8"))
pointer = json.loads((REL / "index_pointer.json").read_text(encoding="utf-8"))
gate = json.loads((REL / "index_gate.json").read_text(encoding="utf-8"))
journal = json.loads((REL / "index_journal.json").read_text(encoding="utf-8"))
origin = json.loads((REPO / "docs/implementation/runtime/M4-03_pro_dispatch.json").read_text(encoding="utf-8"))
arch = json.loads((REL / "binding" / "index__b80e9cc0.binding.json").read_text(encoding="utf-8"))
v1 = json.loads((OUT / "superseded/execution_report.v1.json").read_text(encoding="utf-8"))
idx_manifest_sha = sha(REL / "manifests/index__b80e9cc0.json")
binding_sha = sha(REL / "binding/index__b80e9cc0.binding.json")
old_code = {k: v["sha256"] for k, v in v1["deliverables"]["new_modules"].items()}
new_code = {"services/m4_ragflow_transport.py": sha(REPO/"services/m4_ragflow_transport.py"),
             "services/review_index.py": sha(REPO/"services/review_index.py"),
             "services/review_retrieval.py": sha(REPO/"services/review_retrieval.py"),
             "scripts/indexing/m4_build_index.py": sha(REPO/"scripts/indexing/m4_build_index.py"),
             "scripts/indexing/m4_retrieval_probes.py": sha(REPO/"scripts/indexing/m4_retrieval_probes.py"),
             "scripts/indexing/m4_es_dim_probe.py": sha(REPO/"scripts/indexing/m4_es_dim_probe.py")}
upgrade_map = {}
for k, old in old_code.items():
    upgrade_map[k] = {"v1_sha256": old, "v2_sha256": new_code.get(k), "changed": old != new_code.get(k)}
upgrade_map["services/m4_ragflow_transport.py"] = {"v1_sha256": None, "v2_sha256": new_code["services/m4_ragflow_transport.py"], "changed": True, "note": "v2 新增（04 所有权）"}

report = {
 "stage": "M4-04 候选约束索引与检索",
 "report_version": 2,
 "report_version_note": ("v2 = root 定点补充收口：transport-only 实例级有界适配（显式 per-request timeout；"
                          "socket.setdefaulttimeout '30s 有界'声明被 root 真实反例推翻并更正）+ fake HTTP 负控测试 + "
                          "构建实录叙事修正（kept57/added743/stray742 中间态；chunk 数≠已验证 logical mapping）+ "
                          "v1 报告字节归档 superseded/（old→new SHA 见 upgrade_map）。同 corpus/index identity、"
                          "dataset/doc/chunk 零重建零重嵌（run2 幂等证据复用）"),
 "generated_at": now(),
 "executor": {
  "role": "原生 DSH pro 执行者（04 同会话续办 turn2/3；非新 job、非旧 c84；辅助 pro 只改自有 advisory/Temp）",
  "identity_source": "docs/implementation/runtime/M4-03_pro_dispatch.json（origin 收据；session 沿用）",
  "dispatch": {"origin_id": origin["id"], "session_id": origin["sessionId"],
                "tier": origin["tier"], "model": origin["model"], "provider": origin["provider"],
                "origin_started_at": origin["startedAt"]}
 },
 "ready_for_review": True,
 "review_status": "awaiting root 派不同会话 flash 独立审批；NOT self-approved；不自开 M4-05",
 "nb_closure": v1["nb_closure"],
 "predecessor": v1["predecessor"],
 "transport_hardening": {
  "root_counterexample": {"path": "docs/implementation/runtime/M4_sdk_timeout_counterexample.json",
                            "sha256": root_ce_sha,
                            "fact": "socket.setdefaulttimeout(0.05) 下真实 SDK get 对 0.25s 延迟 fakeHTTP 仍 200/0.25s；显式 requests timeout 才 0.062s Timeout（socket 全局默认对 requests/urllib3 无约束力）",
                            "at_utc": "2026-12-04T06:57:55+00:00"},
  "advisory_correction": "runtime/M4_transport_advisory v1 的 '30s 有界（socket 操作意义上为真）' 表述被上述真实反例推翻；辅助 pro 已在 v2 自纠（§2 独立复现+源码根因：requests 未获显式 timeout 时归一 None，urllib3 显式 settimeout(None) 覆盖全局）。本轮按 v2/反例语义实现并测试锁定，不沿用 v1 表述",
  "implementation": {"module": fres(REPO/"services/m4_ragflow_transport.py"),
                      "mechanism": "实例级覆写 RAGFlow 五个传输方法（SDK 全模块经 self.rag 实例方法发请求→全链生效；不改 SDK 包/类/全局）",
                      "timeout": "(connect=10, read=30) 显式 per-request；(0,30] 硬上限策略校验",
                      "session": "专用 requests.Session trust_env=False（01-F1：WinINET 系统代理会截胡本机请求）——代理豁免/超时均实例内生效",
                      "GET": "重试≤3（仅 Timeout/ConnectionError），退避，总预算 45s（GET_BUDGET_EXCEEDED）；HTTP 状态码透传",
                      "mutating": "POST/PUT/PATCH/DELETE 无自动重试；超时/中断→TransportUnknownOutcome（结果未知）——由 m4_build_index reconcile/受控审计回读后决定重发",
                      "masking": "错误经 mask_transport_detail（注册秘密精确替换+Bearer/Cookie/键值掩码+URL 去 query）；零 headers/keys/raw auth 错误出模块",
                      "globals_removed": "m4_build_index.py 与 review_retrieval.py 的 socket.setdefaulttimeout 已移除（grep 验证：无 import socket/调用；仅 docstring 提及边界）"}
 },
 "fake_http_tests": {
  "files": {"fake": fres(REPO/"tests/m4/test_transport_fake.py"),
             "unit": fres(REPO/"tests/m4/test_transport_unit.py")},
  "coverage": ["GET 首慢后快→重试恰 2 次命中 200", "GET 恒慢→3 次尝试后有界 typed error",
                "GET 总预算 0.5s→GET_BUDGET_EXCEEDED（<3 次尝试，时间有界）",
                "POST 恒慢→TransportUnknownOutcome 且服务端恰 1 次命中（无暗重试）",
                "DELETE 变更型同语义", "EOF abort→脱敏且注册 secret/Bearer 零泄露",
                "mask_transport_detail：secret/Bearer/password= 值全掩码", "策略 (0,30] 硬上限",
                "实例作用域：SDK 类未被改（plain 实例不受影响）"],
  "note": "全部隔离短超时 fake HTTP（0.3s 量级），不等真实 30s、零模型调用"
 },
 "deliverables": {
  "new_modules_v2": {k: {"path": str(REPO/k), "sha256": sh} for k, sh in new_code.items()},
  "upgrade_map_v1_to_v2": upgrade_map,
  "upgraded_with_archive_03": v1["deliverables"]["upgraded_with_archive"],
  "tests": {p.name: sha(REPO / "tests/m4" / p.name)
             for p in sorted((REPO / "tests/m4").glob("test_*.py"))},
  "index_manifest_frozen": v1["deliverables"]["index_manifest_frozen"],
  "binding_manifest_post_generated": {"path": str(REL / "binding/index__b80e9cc0.binding.json"),
                                        "sha256": binding_sha,
                                        "ragflow_dataset_id": arch["ragflow_dataset_id"],
                                        "doc_id_map_sha256": arch["doc_id_map_sha256"],
                                        "doc_count": arch["doc_count"], "chunk_count": arch["chunk_count"],
                                        "note": "真实 dataset/doc/chunk ID 只进后生成 binding，不进建库前 identity（无循环）"}
 },
 "index_build": {
  "dataset": v1["index_build"]["dataset"],
  "documents": 800, "logical_chunks": 800, "one_review_one_doc_one_chunk": True,
  "es_dim_probe": {"file": fres(OUT / "m4_es_dim_probe.json"), "all_ok": es["all_ok"],
                    "vector_field": es["steps"].get("vector_field"),
                    "vector_length": es["steps"].get("vector_length"),
                    "expected": es["steps"].get("expected")},
  "release_state": v1["index_build"]["release_state"],
  "build_history_narrative_v2": {
   "correction": "v1 run_history 中 '799 有 chunk' 不得表述为 799 个已验证 logical mapping——文档有 chunk 数≠good 逻辑映射数（good 判据=review_key/order/score/正文 sha 四重校验）",
   "root_archived_first_eof_failure": {"file": "docs/implementation/runtime/M4-04_observed_build_attempts/40b66df910f42dc3.json",
                                         "sha256": "40b66df910f42dc3c5f5da02bf6997ad558f02bc8e81c103385431579860efc6",
                                         "observation": "docs/implementation/runtime/M4-04_observed_build_attempts/40b66df910f42dc3.observation.json",
                                         "fact": "RAGFLOW_BUILD_EXCEPTION: encode chunk embedding unexpected EOF；gate_left_closed=true（失败即拒读保持）"},
   "machine_recorded_intermediate_walk": {"kept": 57, "added": 743, "stray_deleted": 742,
                                            "note": "root 观察的中途实录（以机器实录为准）：首次完整 reconcile 走廊——57 个已四重校验保留、743 个新加、742 个 parser 残留删除；其后单键 EOF 失败（root 旁存件）→ 有界重试后续传成功"},
   "final_state_authoritative": {"run2_reconcile": {"kept": build_by.get("chunks_reconciled", {}).get("kept"),
                                                      "added": build_by.get("chunks_reconciled", {}).get("added"),
                                                      "stray_deleted": build_by.get("chunks_reconciled", {}).get("stray_deleted")},
                                   "ragflow_counts": build_by.get("ragflow_counts"),
                                   "index_map_audit": build_by.get("index_map_audit", {}).get("audit"),
                                   "mapping_verified": build_by.get("post_mapping_verified")}
  },
  "build_record": {"file": fres(OUT / "m4_index_build.json"), "outcome": build.get("outcome"),
                    "reconcile_idempotent_run": {"kept": build_by.get("chunks_reconciled", {}).get("kept"),
                                                  "added": build_by.get("chunks_reconciled", {}).get("added"),
                                                  "stray_deleted": build_by.get("chunks_reconciled", {}).get("stray_deleted"),
                                                  "to_upload": build_by.get("docs_existing", {}).get("to_upload"),
                                                  "meaning": "run2（幂等证明）：0 上传/0 追加/0 残留删除/800 复用同 chunk"},
   "run_history": {"run1": {"release_seq": 1, "summary_recorded_in_session": True,
                              "note": "run1 完成实录被 run2 同文件覆写（如实披露；run1 事实由 seq 历史与 backups/index-00000001 空表快照佐证）"},
                    "run2": {"release_seq": 2, "file": fres(OUT / "m4_index_build.json")}},
   "backups": [fres(REL / "backups/index-00000001/backup_manifest.json"), fres(REL / "backups/index-00000002/backup_manifest.json")],
   "transport_resumption_note": "EOF 失败续传=transport-only 跟进：同 identity/dataset/doc/chunk，未重嵌 800/未重建 KB；run2 kept=800/added=0 证明既有 chunk 全部复用"
  }
 },
 "retrieval": v1["retrieval"],
 "tests": {"suite": "tests/m4 全套 95 项 = 02(22) + corpus_selection(13)+corpus_manifest(5)+corpus_release(16)+corpus_client(11) + retrieval_release(7)+retrieval_mapping(9) + transport_fake(9)+transport_unit(3)",
            "result": "95/95 OK"},
 "executed_real_commands_v2": [
  {"cmd": "归档 v1 报告字节（superseded/ + old→new SHA 记录）", "exit_code": 0},
  {"cmd": "新增 services/m4_ragflow_transport.py（实例级显式 timeout/GET 预算/变更型未知结局/脱敏）+ tests/m4/test_transport_fake.py(9)+test_transport_unit.py(3)",
   "exit_code": "初跑 5F+1E：fake 服务器 handler 类构造错误→修复；路径未剥 /api/v1 前缀与 query→归一化；适配器改专用 Session trust_env=False（代理截胡防线）→ 95/95 OK"},
  {"cmd": "review_retrieval.py/_rf_client 与 m4_build_index.py/_rf_parts 切换适配器；移除 socket.setdefaulttimeout（grep 验证仅剩 docstring）", "exit_code": 0},
  {"cmd": "m4_build_index.py --check（适配后只读兼容复核）", "exit_code": 0, "note": "800/800+probe KB 2/3 保持"},
  {"cmd": "m4_retrieval_probes.py --run（适配后真实小量检索复验）", "exit_code": 0, "all_ok": True,
   "note": "P1 中/葡+G4 反例+N2/N3+漂移+去重+覆盖+注入扫描全过；未重做 800 循环、未重嵌"},
  {"cmd": "python -c 验证 socket 残留（grep）+ 全套 unittest", "exit_code": "95/95 OK"}
 ],
 "deviations": v1["deviations"],
 "boundaries_not_executed": v1["boundaries_not_executed"] + [
  "不改第三方 SDK 包/其它服务/provider/model 绑定（适配仅本实例属性层，测试锁定）",
  "transport-only 跟进未重嵌 800/未重建 KB/未改 identity/dataset/doc/chunk（run2 kept=800/added=0 证明）",
  "03 已批 corpus/模块（除已授权归档升级件）零改动；原 02 文件/D6/D7 保护零改动"
 ],
 "pinned_byte_identity": checks,
 "security_scan_chain": {
  "step1_pre_scan": {"file": fres(OUT / "security_scan.json"),
                      "phase": "pre_publication_fixed_set",
                      "files_scanned": pre_scan["files_scanned"],
                      "findings_count": pre_scan["findings_count"],
                      "covers_final_report": False},
  "step2_report": "本报告内嵌 step1 固定文件真实 sha256/files_scanned/findings（单一来源）",
  "step3_post_scan": {"file_path": str(OUT / "publication_scan.json"),
                       "status": "报告生成后立即独立执行；hash 不反写报告"},
 },
 "artifacts": {"report_generator_v2": None, "output_rule": "公开 artifact 白名单：真实 ID/状态/数值/hash；无凭据/评论正文/原始错误落盘"},
}
gen_p = Path(sys.argv[0])
report["artifacts"]["report_generator_v2"] = {"path": str(gen_p), "sha256": sha(gen_p), "bytes": gen_p.stat().st_size}
jp = OUT / "execution_report.json"
jp.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

b = report["retrieval"]["probes"]
md = []
md.append(f"# M4-04 执行报告 v2（{report['stage']}）")
md.append("")
md.append(f"- 报告版本：**2**（v1 已字节归档 superseded/；权威=execution_report.json，本 MD 为机械生成视图）；generated_at={report['generated_at']}")
md.append(f"- ready_for_review=**{report['ready_for_review']}**；{report['review_status']}")
md.append(f"- 执行者：04 同会话续办（origin `{origin['id']}` / session `{origin['sessionId']}` / {origin['tier']}/{origin['model']}/{origin['provider']}）")
md.append("")
md.append("## transport 收口（root 定点补充）")
md.append("")
md.append(f"- **真实反例更正**：root 隔离实测（sha `{root_ce_sha[:16]}…`）：socket.setdefaulttimeout(0.05) 下 SDK get 对 0.25s fakeHTTP 仍 200/0.25s；显式 requests timeout 才有界——v1 '30s 有界（socket 意义为真）'表述被推翻，辅助 advisory v2 已自纠，本轮按反例语义实现并测试锁定")
md.append(f"- **实例级适配**：{report['transport_hardening']['implementation']['mechanism']}；timeout=(10,30) 显式 per-request，(0,30] 硬上限；专用 Session trust_env=False（代理截胡防线）")
md.append("- **GET**：重试≤3（仅传输类错误）+总预算 45s；**变更型 POST/PUT/PATCH/DELETE 不暗重试**：超时/中断→TransportUnknownOutcome（结果未知），由 reconcile/受控审计回读后决定重发")
md.append("- **脱敏**：错误仅类型/状态/去 query URL；注册 secret/Bearer/键值形态全掩码；零 headers/keys/raw auth 错误出模块")
md.append("- **fake HTTP 负控 12 项**：GET 次数/预算、POST 恰 1 次命中、EOF/超时脱敏零泄露、实例作用域（SDK 类未被改）；全部短超时隔离，不等真实 30s、零模型调用")
md.append("- 全局 socket.setdefaulttimeout 已从 build/retrieval 路径移除（grep 验证）；corpus/index identity、dataset/doc/chunk **零重建零重嵌**（run2 kept=800/added=0 复用证明）")
md.append("")
md.append("## NB01-03 收口与索引构建（同 v1，续版有效）")
md.append("")
md.append("- NB01/NB02/NB03 closed（消费者逐行判据/归档字节自证/corpus_version 链绑定；单测锁定）")
md.append(f"- dataset `m4_review_corpus_v1`（{arch['ragflow_dataset_id']}）800 文档×1 logical chunk；ES 实测 q_1024_vec dims=1024、业务 chunk 存储向量 len=**{es['steps'].get('vector_length')}**")
md.append(f"- pointer seq={pointer['release_seq']}（单调）+ gate 绑定 corpus_version/manifest/seq/d6 + journal released；受控快照审计 800/唯一/单版本")
md.append("")
md.append("## 构建实录叙事 v2（以机器实录为准）")
md.append("")
md.append("- **首次 EOF 失败**（root 旁存）：`runtime/M4-04_observed_build_attempts/40b66df910f42dc3.json`（sha `40b66df9…`）+ observation 记录；gate 保持 closed 拒读")
md.append("- **中间走廊机器实录**：kept=57 / added=743 / stray_deleted=742——**文档有 chunk 数≠已验证 logical mapping 数**（good=review_key/order/score/正文 sha 四重校验；parser 残留按内容校验删除）")
md.append(f"- **终态权威**：run2 kept={build_by.get('chunks_reconciled', {}).get('kept')}/added={build_by.get('chunks_reconciled', {}).get('added')}/stray=0 + RAGFlow 800/800 + index_map 审计 800 + mapping 逐键核验 {build_by.get('post_mapping_verified', {}).get('keys')} 键")
md.append("- 续传=transport-only：同 identity/dataset/doc/chunk，未重嵌 800/未重建 KB")
md.append("")
md.append("## 检索（候选约束先行；v2 复验通过）")
md.append("")
md.append(f"- 适配后真实复验：P1_zh={b['P1_zh']} / P1_pt={b['P1_pt']}；**G4** 候选外干扰={b['G4_counterexample']['interference_late_outside_candidates']}、证据全在候选内且非空；空候选/未知键短路；无效 doc_ids 0 返回；漂移拒（{b['DRIFT_refused_code']}）；注入扫描 0 命中")
md.append(f"- 覆盖率仅批次范围：{json.dumps(b['candidate_coverage_batch_scope'], ensure_ascii=False)}；只称已索引候选范围 TopK")
md.append("")
md.append("## 测试与命令")
md.append("")
md.append("- tests/m4 全套 **95/95 OK**（02 22 + 03 corpus 45 + 04 retrieval 16 + transport 12）")
md.append("- 命令/失败迭代如实记录（fake 服务器三类修复：handler 构造/路径前缀归一/query 剥离；适配器 Session trust_env 代理防线）——详见 JSON")
md.append("")
md.append("## 偏差（如实）")
md.append("")
for d in report["deviations"]:
    md.append(f"- {d['what']}")
md.append("")
md.append("## 边界（未执行/未改动）")
md.append("")
for x in report["boundaries_not_executed"]:
    md.append(f"- {x}")
md.append("")
md.append("## pinned 字节校验（含 root 旁存件）")
md.append("")
md.append("| 路径 | sha256（前16） | match |")
md.append("|---|---|---|")
for k, v in checks.items():
    md.append(f"| {k} | `{v['actual'][:16]}…` | {v['match']} |")
md.append("")
mp = OUT / "execution_report.md"
mp.write_text("\n".join(md) + "\n", encoding="utf-8")

# step3 post 扫描（独立；hash 不反写报告）
findings2 = []
for f in (jp, mp):
    t = f.read_text(encoding="utf-8")
    for v in llmc._REGISTERED_SECRETS:
        if v and v in t:
            findings2.append({"file": f.name, "kind": "registered_secret_value"})
scan = {"record_type": "M4-04 v2 报告 post 发布扫描（值零落盘仅计数）", "at": now(),
         "files_scanned": [f.name for f in (jp, mp)],
         "registered_secrets_count": llmc.registered_count(),
         "findings_count": len(findings2), "findings_head": findings2[:5],
         "report_binding": {"execution_report.json": sha(jp), "execution_report.md": sha(mp)},
         "pre_scan_binding": {"security_scan.json": sha(OUT / "security_scan.json")}}
(OUT / "publication_scan.json").write_text(json.dumps(scan, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({"report": "ok", "version": 2, "json_sha256": sha(jp), "md_sha256": sha(mp),
                   "pre_findings": len(findings), "post_findings": len(findings2)}, ensure_ascii=False))
