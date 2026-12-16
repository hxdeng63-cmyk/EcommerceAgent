# M4-04 TransportUnknownOutcome caller 补丁支持稿（隔离副本；未合并、未审批）

> 辅助隔离补丁作者交付。所有权仅 `Temp/m4_unknown_outcome_patch/` 与本稿（runtime/M4_unknown_outcome_patch_support.json/.md）。被审源码/阶段产物/数据/服务/权限零改动；零真实 API/模型/DB 调用。时间为系统 UTC 实读。

## 1. 背景事实（root 现场件，本回合实读）
- `M4-04_root_gate_hold.json`：ROOT-M4-04-POST-UNKNOWN，源 `m4_build_index.py::_build_chunks` 重试块（原 :261-273），源 SHA `92009f7f…`，hold 保持（原字节未动）。
- 反例：首 POST 已提交合成 chunk 后抛 `TransportUnknownOutcome`，caller catch-all 盲重放 → 第 2 次 POST → 2 chunks → `CHUNK_RECONCILE_FAILED`。
- before-fix probe：normal ok；commit_then_response_loss fail（adds=2）；unknown_without_commit fail（adds=2 未分类）。
- transport 侧（主 pro 已集成）：`services/m4_ragflow_transport.py:43` `TransportUnknownOutcome(TransportError)`，变更型不自动重试。

## 2. 隔离补丁（副本内容）
基线实测 `92009f7fe6a4b755f33d0e02cbfa2bf682740bd5a137ee84879a67174b59c633`（== root 记录，BASELINE_MATCH）。副本仅两处最小 diff（unified diff SHA `7b1294b3f474ffd2f9451053ffff9dc83801ba968337708a44bc9aa723aad013`，2739B）：
1. import：`+from m4_ragflow_transport import TransportUnknownOutcome`；
2. add_chunk 重试块：新增 `except TransportUnknownOutcome` 分支——**禁止盲重发**；有界回读 `doc.list_chunks(page=1,page_size=50)`，按原四重判据（review_key/order_id/review_score/bodySHA）分拣 good/stray：**恰 1 good 且 0 stray → 复用真实 ID 不再 POST**；0/多个/漂移 → `CorpusRefused("CHUNK_ADD_UNKNOWN_OUTCOME")` fail-closed（gate 保持关闭）。明确失败分支保留原 3 次 0/2/5s 重试，分类准确。接口/正常路径/identity/模型/配置零改动；不删反例、不吞异常。

SHA 台账：**副本 `4c9ffd2e9488e61893894cbe2b9776c08c172f69894fa0e6e5ed09a2b4729aa9`**；diff 文件 `m4_build_index.minimal.patch`；测试结果 `d42a6ed3258f10912f313b4687985e9de5083d3c76fb379c5a5a7a779a9566de`。

## 3. 验证（全部通过）
runner：`run_isolated_verification.py`——独立进程，sys.path 先注入 Temp 副本并断言 `builder.__file__`==副本；root 实际 probe（`ops/dsh/m4_unknown_post_probe.py`，SHA `70387874…`）经 importlib 原路径加载，`run_case` 三例全部作用于隔离副本；未改生产/SDK 全局。命令 exit **0**，零真实调用。
- root probe 3 例：normal ✓（1 POST/1 chunk）；**commit_then_response_loss ✓（1 POST——回读恰一 good 复用真实 ID，修复原 adds=2）**；**unknown_without_commit ✓（1 POST——回读 0 good 即 fail-closed `CHUNK_ADD_UNKNOWN_OUTCOME`）**。
- 补充 2 例：readback_multiple ✓（2 good → fail-closed 不盲重发不在未知态删除）；content_drift ✓（漂移判 stray → good=0 → fail-closed）。
- 结果件：`isolated_patch_test_results.json`（all_ok=true，at_utc 实钟）。

## 4. 主 pro 合并指引（root 协调后）
前提：独立 review 全部 B 闭合、root 解除 hold/attestation。应用 diff `7b1294b3…` 或整件替换（实算 == `4c9ffd2e…`）；随后必跑 `python ops/dsh/m4_unknown_post_probe.py --out <新路径>`（期望 3/3、adds 均 1）+ `m4_build_index.py --check` 只读后验。不得重复 800 上传/嵌入、不改 identity/binding/pointer 既有值、hold 未解除不触碰生产。

## 5. 状态
**未合并、未审批**；不冒称 M4-04 通过；不自开 05、不派审。真实业务 800 未被触碰。
