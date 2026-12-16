# MC-07F readonly-plan — 开发机默认组合接线方案（planning_only；未实现）

- stage：`MC-07F/readonly-plan`；producer_session：`session-b99909a4-f626-4589-ad20-0b92c54829a8`；actual_turn=16；planning_only=true；implemented=false；self_approved=false；ready_for_review=true；stopped_writing=true
- scope `41d07ddc…` 匹配；仅写本目录；零 SQL/HTTP/model/RF/代码/数据/权限/profile/KB/网络/服务/默认激活/git；未读/印/哈希私密凭据；会话持久层仅 metadata。
- **观察时点**：8774/8772 均 **未运行**（root 观察，待重验，不声称服务已起）；MC07E actual4 独立审进行中，默认仍 **8/20**；live kb514 seq1/gate open/53 条/manifest `83ec4d1f…`，`reader.authoritative_tuple == KB514_ADOPTED_BUNDLE_V1.tuple`（DW514/kb/index/dataset `92db…`）；KB514G adoption `ae9c0f78…` pass。
- **本轮写入边界核对**：产品/测试/Temp r3 目录零写入（唯一近 20 分钟内 mtime 为 `tests/test_metric_entry_assembly.py` 15:36:32 = 本会话 r3 轮最后一次编辑，早于本轮 15:44 开始；r3 冻结后未动）。

## 目标
无 `requested` 的新默认会话自动钉住 root 已签 **DW514 + KB53 + index800** 完整 tuple；真实 G4 app-readonly f92 工厂；20 注册指标在默认 API 可用。**组件已签≠激活。**

## 1 默认首 pin（原子/可恢复）
- **现状**：`resolve_turn_snapshot`：无 pin + None → legacy_unpersisted；`requested='kb514'` 不能首 pin；`pin_kb514_for_conversation` 显式写入。`resolve_conversation` 的 `_created` 在别名与首 pin 间有时间差：两并发首请求第二个 `_created=false` 却仍无 pin；崩溃恢复同理 → **`_created` 不能作新旧识别**。
- **已核 store 保证**：`selector._write_in_txn` 为 `BEGIN IMMEDIATE` 单事务 CAS；首 pin 并发已有记录 → `__exists__`（不覆盖不丢）；`read_pin` 只读不建表。
- **方案**：新增 `services/commerce_default_bundle_policy.py`（不存在）：policy `{version, namespace: kb514, activation: approved_but_inactive|active, on_not_ready: refuse}`，pin 由 `authoritative_tuple`+ADOPTED tuple **构造**（不接受用户 path/sql/db/sha），verify=`verify_pin_strong` 固定 root authority。`resolve_turn_snapshot(…, requested=None)`：①有记录→原逻辑（已 pin 恒原 tuple，kb514 每 turn 重验）；②无记录且 policy active→走 `pin_kb514` CAS 首 pin（`__exists__` 即并发第二请求的正确结果；失败→`BundleNotReady` 在模型/SQL/RF 前拒绝，**不回退 legacy**）；③inactive→今日行为。
- **原子/恢复**：别名与 pin 不同事务，但“无记录”判定与首 pin 合并进 CAS；崩溃于别名后 pin 前→下一 turn 再 CAS（幂等）；pin 后→持久 seq1。
- **cutover 既有**：已存在别名但无 pin 的旧会话在 policy active 后首次新 turn 首 pin（这是“新默认”，不改旧 pin）；已有 pin 恒原 tuple；**不批量重写/不删旧 db/历史**；需继续 legacy → 显式 `requested='legacy'` 或 `switch`（CAS）。新旧识别 = pin 记录存在性。
- **只读盘点（已做）**：`data/` 下 live turns 0；现存 alias 库均审阅临时库（计数已列）。**未来写入范围**：policy 模块/配置 + `resolve_turn_snapshot` 分支 + `ask` 传 policy + 测试；写入面仅会话 sqlite `conversation_bundle(_history)`（经已签 CAS）。

## 2 tuple 与就绪
pin 由 `authoritative_tuple` 构造（==ADOPTED）；每 turn `verify_pin_strong` 逐项比对 DW/KB/index。未 ready/错误 gate/profile not ready/source drift → 模型/SQL/RF 前诚实拒绝；policy 不接受用户任意 path/sql/db/sha（router 已 400）。**默认 active 推导** = policy activation(root) ∧ tuple 构造成功 ∧ readonly f92 `public_status.ready`；`/api/unified/metrics` 增 `default_bundle` 如实；**不把 registered20 当可用20**。

## 3 legacy 边界（诚实）
- legacy pin 下显式 metric 问句已按 B2 拒绝；kb514 默认下 classifier 判 legacy 的普通经营问句将同样 `DW_OWNER_MISMATCH`。
- 探针：`物流超时率/M01/M13/取消率/M07/M18` → metric（514 可执行）；`月对比较/经营概况/月度销售额/差评率/运费/cohort` → legacy。
- 旧 8 intents（month_overview/month_pair_compare/category_*/late_rate_month/grain_discipline）+ logistics 6：无 514 等价物者**未迁移**，不静默去 b1bc，不假称全部已迁移。
- 优先：常见指标表达采用已签语义（registry20 + 5 alias）；可映射 M01/M10 者走 metric，否则 `unsupported_with_reason` 列出可用 20 表达。
- **gap（列出，不自改）**：classifier 对“月度销售额/经营概况”的 514 等价映射需在 `commerce_metric_entry.classify`/router 演进（不改 query20/registry/MC 契约）；旧 cohort 叙述待 M6；grain_discipline 澄清文案对齐。

## 4 cutover 语义
已 pin 线程不变；switch/CAS/rollback 与在途 owner 保持（r2/r3 已验）；恢复仅把 activation 回 inactive，不批量重写 pin；故障不得无声 fallback。源演进前旧字节归档 `runtime/MC-07F_source_before/manifest.json`；root 绑定更新由 root 签；readonly profile 不改；KB 候选/正式 manifest 不原地改状态。

## 5 开发机真实验证设计（草案，不执行）
启动器 `api/unified_app.py`（127.0.0.1:8774，workers=1，binding SHA 校验，PORT_CONFLICT fail-closed；仅本项目开发进程；不动 Mihomo/Clash/DNS/系统代理/生产机；8772 不触碰）。序列：health → 新默认不带 requested 的 20 显式指标 API→持久 task→新用户实际 SQL→report/projection/guard/compose（含 M18/M19 多行与 coverage；主链零模型）→ 知识问答 + mixed/supervisor 少量**真实**有界模型/RF（预算：真实模型 ≤8、真实 KB 检索 ≤8；观测 attempts/usage/预算扣减；失败诚实输出）→ 旧会话/两并发首 pin/重启/取消/预算/回滚定点 → 基线按 SHA 复用（原 20 数值/9CSV/M19/index800）；完整 48 留最终 RC。预算足够：单发×2、mixed×1、supervisor×1；不足只说明理由。**最终验收不能仍仅 stub**。

## 6 r3 testkit 可交付性
r3 测试引用被忽略的 `Temp/…/r3_testkit.py`。建议（不在本轮）：后续精确 scope 把两传输隔离+计数、忠实 RF stub、`build_legacy_rf_table` 内联现有 tests 或新增正式 `tests/_bundle_testkit.py`。

## 建议所有权（最小）
- 演进（归档后）：`commerce_bundle_runtime.py`（策略分支）、`unified_runtime.py`（ask 传 policy）、`api/unified_router.py`（metrics `default_bundle`）。
- 新增（均不存在）：`services/commerce_default_bundle_policy.py`、`config/bundle/default_bundle_policy_v1.json`、`tests/test_default_bundle_cutover.py`、`tests/_bundle_testkit.py`。
- 只读：selector（已签 CAS）、reader、metric_entry/adapter（classifier gap 另列）、query20/registry20/MC 契约/KB reader-publisher/readonly profile。

## 审批顺序 / 失败与恢复
MC07E actual4 最终签收 → root 对本 plan 与实现 scope 一并授权（含 classifier gap 是否纳入）→ 实现→隔离测试→开发机真实验收（≤8/≤8）→ 独立 Pro 审 → root 签 → **默认激活=最后一步由 root 激活 grant**。
失败：KB not ready/gate/drift→拒绝（修复后自动可用，无需重 pin）；profile not ready→拒绝；旧 legacy 叙述被拒→显式 `requested='legacy'`/switch，不批量回滚；policy 撤回→仅影响无 pin 新会话。

## 验收命令草案（不执行）
`set PYTHONUTF8=1&& set PYTHONDONTWRITEBYTECODE=1&& python -B -m unittest tests.test_default_bundle_cutover tests.test_bundle_entry_isolation tests.test_metric_entry_assembly -v`；legacy 回归同 r3 列表；live：`python -B api/unified_app.py --conversations-root <dev> --runtime-dir <dev> --model <approved>`（TestClient 不等同 live；live 轮须真实 HTTP 到 8774）。

## 状态
planning_only；未实现；**default_activated=false**；默认 8/20；local_release=false；full_project=false。已停写，不自行实施或继续任务。
