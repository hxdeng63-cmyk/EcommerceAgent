# KB514B revision2 执行报告（闭合 BLK-PIN-VERIFY-TUPLE 及 root 同轮指出的三项）

- 身份：`producer_session=session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869`；`actual_turn=5`；nativePro `yijing/glm-5.4/pro`（root 授权 prompt 所给）。
- 状态：`stage=KB514B`、`revision=2`；`self_approved=false`；`ready_for_review=true`；`stopped_writing=true`；`product_files_changed=true`（仅 scope 7 个 owned 源/测试 + 本批 revision2 docs/Temp；无第 8 文件；消费者未改）；`runtime_compatibility_approved=false`；`default_chat20_implemented=false`；`local_default_metric_coverage=8/20`；`local_release_approved=false`；`full_project_complete=false`。
- 真实 HTTP/发布 = 0；未打开 live 会话库；未写 DB。开工前 7 个 owned 文件 SHA 与 `KB514B_revision2_source/manifest.json` 归档字节 7/7 一致。

## 1. BLK-PIN-VERIFY-TUPLE（闭合）

**根因**：旧 CLI `_verify_kb514` 只比 `manifest_sha256`；selector 只要求 `verify` 可调用，no-op 回调可过。

**修法**：新增产品级 `commerce_knowledge_v2.verify_pin_strong(pin, namespace_dir, *, repo)`——以 `load_bundle`（已核 released）+ `load_authority`（固定受信源）构造权威 DW+KB+index 完整 tuple，**逐项**比较：`dw.db / data_version / parent_manifest_path+SHA`、`kb.kb_version / release_seq / manifest_sha256`、`index.index_version / corpus_version / dataset_id`，返回已核 tuple。selector 的 `_consume_verify` 必须消费返回值：非 dict、no-op（None）、True、缺组、缺字段、任一不等 → `PIN_VERIFY_FAILED`；未给 verify → `KB514_VERIFY_REQUIRED`。CLI 的 pin-switch / pin-rollback 统一绑定 `strong_verify`。

**S6 经真实 CLI 路径复现**：错 `dw.db=commerce_dw_WRONG` + 错 `index.dataset_id=ds-wrong`（`manifest_sha` 正确）→ CLI verifier `PIN_DW_MISMATCH`；selector `PIN_VERIFY_FAILED`。正确 pin → seq 1。no-op → `PIN_VERIFY_FAILED`。

**可信回调边界**：verify 由进程内产品代码提供；不接受 HTTP 请求/外部输入传入的任意函数或路径；selector 没有“跳过校验”开关。

**读回**：`read_pin`/`resolve` 重验 schema 与规范 hash（`pin_json`↔`pin_sha256` 不符 → `PIN_STORE_CORRUPT`，不返回坏快照）；verify 给出时每 Turn 重验 tuple，权威漂移即拒，不悄悄换数据。

## 2. Reader 对照固定受信源（闭合）

`load_authority(repo)`：MC-07C root adoption 字节 SHA 固定 → `source_sha256_map` 逐文件实算 → parent_514 父 manifest 真实字节 → M4 `index_pointer` ↔ index manifest ↔ binding 三者字节互证。`load_bundle` 要求 bundle 的 `dw514_parent`/`index_reference`（manifest 与 current 各自独立，不互相遮蔽）逐项 == 权威；KB dataset 不得等于评论 index dataset。query 前后守恒：先重验 authority 再重跑全链，任一漂移 → `KB_DRIFT_DURING_QUERY`。

KB 数据真值 = 固定数值/parent/index authority；受管 consumer 源码的历史 witness **不**作为 KB 内容真值。

## 3. SQLite 原子 CAS（闭合）

`_write_in_txn`：单个 `BEGIN IMMEDIATE` → expected 检查 → seq 分配 → 写 current + history → `COMMIT`。不符在事务内 `ROLLBACK` 并抛 `PIN_CAS_FAILED`。移除进程内 `_LOCK`。

跨进程实测（两个独立 OS 进程、有界屏障同时放行、同一 expected）：switch 竞争恰一胜（另一 `PIN_CAS_FAILED`，history [1,2] 无漏无重复）；rollback 竞争恰一胜；并发首 pin 恰一条历史。全部临时 sqlite。

## 4. 独立 root approval（闭合）

approval artifact 固定受控路径 `<namespace>/approvals/<kb_version>/<manifest_sha 前16>.approval.json`；`authority=="root"`、`approval_id` 前缀 `root-approval-`；绑定 manifest 字节、entries/chunks 规范 sha、content binding、`dw514_parent`、`index_reference`（逐项 == `load_authority`）、`source_sha256_map`（⊆ MC-07C 已签集且字节相符）。preflight 零网络调用；缺 → `APPROVAL_MISSING`。不接受用户任意 path 作为 root trust。

**自称 ready 不构成授权**：真实 49 draft 副本即使翻 flag、重建头、消除 11 pending、修 manifest_version，无 approval 仍 `APPROVAL_MISSING`（零 RF）。原件未改。

14+ 种错配（内容/哈希/DW/索引/来源/未知 authority/缺字段/candidate 与权威矛盾/approval 后 manifest 被改）全部精确码拒绝，零 current 写入。已批准 bundle 的读取走同一权威链。

**dataset bootstrap 无循环依赖**：approval 在 publish **之前**签发，绑定内容 + DW/index 权威，**不绑定 dataset_id**；dataset_id 是 publish 时的唯一输出。步骤：构建完整 candidate → 独立审 → root 签 approval → publish（唯一名 dataset）→ reader 同链校验 → `pin_kb514(strong_verify)`。

真实 namespace 无 approvals/、无 current/gate；synthetic approval 仅存在于测试 Temp fixture。

## 5. NB-HEADER-SEAM（保留，不改已签 builder/draft）

49 draft 的 chunks 头是旧构建器无标签格式；新组件要求 `[commerce_kb] k=v`。拒绝是正确 fail-closed。**现有 draft 不可发布**。后续 candidate 转换：重建头行（body 字节不动，content_sha256 不变）→ 解决 11 pending 与 ADS 重绑（legacy-only 不迁入）→ 独立审 + root approval → publish。

## 最终签名

- **reader**：`load_authority(repo=None)`；`load_bundle(namespace_dir, *, repo=None, authority=None)`；`authoritative_tuple(namespace_dir, *, repo=None)`；`verify_pin_strong(pin, namespace_dir, *, repo=None)`；`CommerceKnowledgeV2(namespace_dir, rf=None, *, repo=None).query(...)`。
- **publisher**：`BundleSpec(..., repo=None)`；`approval_path(manifest_sha256)`；`load_approval(d)`；`preflight()`（返回含 approval_id/authority）；`publish(*, allow_create=True, crash_after=None)`；`status()`；`rollback(*, to_release_seq, expected_current_seq)`；`smoke(questions)`。
- **selector**：`resolve_bundle_pin(..., *, requested=None, legacy=None, verify=None)`；`pin_kb514(..., *, pin, verify)`；`switch_bundle_pin(..., *, expected_pin_sha256, reason, verify=None)`；`rollback_bundle_pin(..., *, to_seq, expected_current_seq, verify=None)`；`read_pin(..., *, verify=None)`。
- **较 turn4 变更**：新增 `load_authority`/`authoritative_tuple`/`verify_pin_strong`/`approval_path`/`load_approval`；`CommerceKnowledgeV2`/`load_bundle`/`BundleSpec` 增 keyword-only `repo`；`resolve_bundle_pin`/`read_pin` 增 keyword-only `verify`；CLI 改用 `strong_verify`。

## 测试

65/65：selector 18、reader 21、publisher 26。只测变化协议；未复跑旧 42/800/9CSV/48。fixture 重定向 rev2 Temp；忠实 RF mock 与多进程本地 sqlite **不是**真实网络/断电。

## 完整性

scope witness 83/83、protected645 645/645 字节一致；真实 namespace 无 current/gate/approvals；真实 draft 未改；消费者未改；E 内无新字节码；live 会话库最新 mtime 2026-12-10。

## 仍开

G4 运行期应用只读凭据；真实 RAGFlow/embedding/retrieval 未测；managed 会话接线未做；root 未授权任何 candidate approval。

## 交 root

由 root 交同一 Flash6 窄复审（selector + probe 重跑即可覆盖 BLK；其余为新增回归）。本产出者不自行审批、不派任务。
