# MC-07F 执行报告 — 开发机默认组合接线（代码 + 候选真实资格验收；最终激活归 root）

- stage：`MC-07F`；producer_session：`session-b99909a4-f626-4589-ad20-0b92c54829a8`；actual_turn=17；self_approved=false；ready_for_review=true；stopped_writing=true
- scope `69e6f549…`、root 条件 `013f02a2…`、前字节 `0cf4f51d…`、开发态备份 `0370ef43…` 匹配；11 existing 允许中 **9 改 2 不改**（adapter/context 无需改）；5 新建；原 645/16 仓外/KB reader-publisher/query20/registry/MC 契约/数仓事实/两 numeric guard/原 48/scorer/U3 ledger/root 审批文件不动；r3 冻结输出未覆写。
- **三列分报**：代码实现 ✅ ／ 候选真实资格 ✅（本批 Temp roots + 候选 config）／ **正式 default activation = false**（repo config 仍 inactive；默认 8/20）。

## F-OLD-UNPINNED（旧会话保全 + 原子首 pin）
- 真实 launcher roots `output/unified`：5 alias/5 conv/4 turn/0 bundle（已逐字备份）。**absence-of-pin 不是新会话证据**。
- 实现：`resolve_turn_snapshot(default_policy=True)`：无 pin → 在 cutover marker（旧会话）经 **selector 窄 API `pin_legacy_first`** 持久首 pin **原完整 legacy tuple**（仅写 bundle/history；复用同一 BEGIN IMMEDIATE CAS；kb514 一律拒不绕强校验）；真实新会话 → policy active 则 `pin_kb514` CAS 首 pin（并发第二请求 `__exists__` 返回既有；崩溃幂等）。
- cutover marker 已在服务停写时（8774 不监听）写：`_runtime/default_bundle_cutover.json`（5/5/4，sha fbd00b23…）。
- **旧 store 守恒**：全部测试与 live 后 alias db `604a524d…` 不变、5 conv 目录 SHA 汇总不变（含 4 历史 turns）→ 逐项 true。

## F-CANDIDATE-THEN-APPROVAL（政策/tuple/状态/CLI）
- `commerce_default_bundle_policy.py` + 固定 config（**inactive**）；候选 active 仅 Temp config + 仅本项目子进程 `COMMERCE_DEFAULT_BUNDLE_POLICY`（精确 repo 内 json；schema/adopted ref/root grant 全核；HTTP 不能传路径/版本）。
- tuple = `reader.authoritative_tuple`（== ADOPTED_BUNDLE_V1：DW514/KB53 seq1 `83ec4d1f…`/index b80e…+9b66…）；`verify_pin_strong` 每 turn；不 ready/gate/drift/profile → 模型/SQL/RF 前拒，不无声 fallback。
- status 真实：registered20 / tuple_ok / readonly_ready / default_active / `default_activation_root_approved`（仅当 root_grant 指向最终 `MC-07F_final_default_adoption.json` 且 SHA 匹配）/ candidate_qualification=active_candidate；API `default_bundle` 如实。
- CLI `ops/unified/default_bundle_cutover.py`：`inventory` / `dry-run` / `status` / `activate --root-grant <json> --expected-sha256 <sha>`（校验 grant 字节、MC-07E adoption+ADOPTED 字节、tuple+readonly、marker；CAS 写 config；已 active 不覆盖）/ `recover`（仅回 inactive；pins_rewritten=0）。**最终 activate 未执行。**

## F-NATURAL-LANGUAGE-AND-PARITY
- `commerce_metric_entry.COMMON_METRIC_ALIASES`（与已签 hints 同源）：客单价→M04、商品销售额→M01、差评率→M16、配送超时→M13、有效订单数→M02、品类占比→M11；仅单一别名+明确窗口+无复合/比较/多指标/TopN/概况词时规范化（一次分类/规划；原话持久保真；`alias_applied` 透出）；不改 registry/query20/契约。测试 7 正向 + 7 不改路。
- **parity gap 诚实**：无 514 等价的复合/旧 intents（经营概况/月对比较/品类 TopN·diagnostic/cohort/物流复合/grain 叙述）→ 结构化 `DW_OWNER_MISMATCH`/unsupported_with_reason，不静默 b1bc、不假称已迁；live mixed 经营分部 failed 即此边界；列入 M6-B5 / RC 原 48 parity。旧 legacy 会话仍走原路径。

## F-WARM-CACHE-OWNER
`_knowledge(identity)` 无论 cache 冷热均须 == 当前 turn owner snapshot（`KNOWLEDGE_OWNER_MISMATCH`）；kb514 turn 不得借 None 走 legacy；`registry_summary` 改用静态 `_registry_knowledge`（不检索、不受守卫）。测试覆盖 warm 异 identity 拒 / owner 放行。

## F-REGRESSION-AND-TESTKIT
正式 `tests/_bundle_testkit.py`（两模型传输 stub+计数；RF 忠实 stub 由真实 legacy manifest 构造；路由 stub；冷进程 runner）；两个 owned 测试已重定向，不依赖 ignored Temp r3；恢复 r2 断言（CAS switch/rollback+history、每 turn 重验、KB evidence 由 pin 派生、窄 API）。

## F-LIVE-QUALIFICATION（批准 8774 单进程 launcher；仅本项目进程）
- **A 默认 API 20/20**：`capability=auto` 无 requested（每问句唯一 synthetic 会话）→ 新会话 kb514 首 pin → 持久 task → 实际 f92 用户 Doris → report/projection/guard/compose：全部 succeeded/published/kb514（M11 195 行、M18 12 行、M19 24 行含 coverage）；主链零模型。
- **B 真实知识**（glm-5.4 + 真实 RF；凭据仅 client 内部）：单发 → `commerce-kb-514-v1` 真实条目+evidence 由 pin；mixed → knowledge_delivery ok:true 真实条目（经营分部 failed=诚实边界）；supervisor → business_knowledge_agent 真实检索。
- **预算**（共享计数器、真实传输逐笔）：model **7/8**、retrieve **3/8**、exceeded=0；8774 验后空闲；未碰 8772/Mihomo/Clash/DNS/系统代理/生产机。

## 测试
新 `test_default_bundle_cutover` **15/15**；owned r3 isolation 8 + assembly 12（含 alias）+ selector 25（含窄 API 4）；受影响 legacy+coverage **95/95**；原 20 数值/9CSV/M19/index800 按 SHA 复用；完整 48 RC。

## 状态
code_implementation=true（政策/窄 API/alias/warm-cache 守卫/正式 testkit/CLI）；candidate_real_qualification=A 20/20 + B ok（预算内）；**default_activation=false**；default_chat20_implemented=false；默认 8/20；local_release=false；full_project=false；KB53 为既有 root 签收引用，非本批发布。已停写，等同独立 Pro actual5 审批；不自行最终激活或进入 M6。
