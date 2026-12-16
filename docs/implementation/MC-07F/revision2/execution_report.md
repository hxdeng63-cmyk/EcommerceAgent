# MC-07F revision2 执行报告 — 闭合 review1 阻断 F-B1…B5（+F-N1/N2/N4），候选资格再验收

- stage：`MC-07F/revision2`；producer_session：`session-b99909a4-f626-4589-ad20-0b92c54829a8`；actual_turn=18；self_approved=false；ready_for_review=true；stopped_writing=true
- scope `075aa1e9…`（candidate_execution_grant，allow_final=false）/拒收件 `4467850b…`/前字节 `64489df9…` 匹配；16 existing 中 **8 改 8 不改**、无新文件；**不可变见证零漂移**；query20/registry/KB reader-publisher/两 numeric guard/原 645/16 外部/U3 ledger/原 48/root 审批文件不动；implementation/r3/oldC/失败原件只读；**冻结 actual marker sha fbd00b23… 前后一致**。
- **三列分报**：代码实现 ✅ ／ 候选真实资格 ✅ ／ **正式 default_activation=false**（repo config inactive；默认 8/20）。

## peer 复现 → 修复 → 证据
| 阻断 | peer 观察（已在本批 Temp 重现） | 修复 | 证据 |
|---|---|---|---|
| **F-B1** | 默认路径已有 pin 不 verify（verify_calls=0）；gate 关闭下 rt.ask 仍执行 SQL 发布 3 行 | `_resolve_default_policy`：已有记录经 `read_pin(verify=verify_kb514)`（每 turn 核 DW/KB/index/gate/authority/manifest，模型/SQL 前） | 单测 gate closed→PIN_VERIFY_FAILED；**真实 rt.ask 默认路径**：gate 关闭 → BUNDLE_NOT_READY/PIN_VERIFY_FAILED，factory_built=[]（0 连接）、model 0、retrieve 0、0 数字；legacy pin 不迁移；live 20/20 |
| **F-B2** | legacy 句被 DW_OWNER_MISMATCH；M17 执行成 M16；日窗→整月；跨月→首月；多 code 化一；sql=/db= 被抹 | `classify(question, owner_namespace)`：别名仅 kb514 owner（adapter 经真实任务边界传入）；仅已签 parser 判 no_metric 时介入（显式 Mxx/多 code 不覆盖）；规范问句=CODE+原句剩余（保留分组/参数/forbidden 痕迹）并经已签 parser 重解析 ok+单月窗口；日窗/跨月/语义词→不改路/澄清 | peer alias 表逐项符合；legacy owner 原句→legacy 链无 MISMATCH，kb514 同句→M01 真实任务 succeeded；forbidden_hit 保留→已签 parser 标记不入 SQL；≤1 规划 |
| **F-B3/N1** | load_policy 接受假 path/sha；CLI 以 scope JSON 当 grant rc=0 | `validate_grant`：repo 内文件+64hex 字节 SHA+body schema（stage/authority/grant_kind/producer_session/witnesses==当前字节；candidate 只准候选；final 须 default_activation+final_tuple==ADOPTED+final_source_bindings）；CLI 解析 body；status.root_approved 仅由合法 final 推导 | 假 sha/非 hex/普通 JSON（真实 sha）/空/不存在/仓外→拒；candidate 冒充 final→拒；合法 candidate→激活 candidate；root final record 未产生，coverage 8/20 |
| **F-B4** | marker 丢失/清空→旧无 pin 迁 kb514；config 绑定 sha 被忽略 | 受验 `load_cutover_manifest`（schema/真实 roots/alias db 字节/config 绑定 sha+path；active 须存在）；缺失/篡改/错 roots/漂移→**写入前拒**；inventory 幂等不覆盖（不同→拒，--reinventory 留档）；区分 tasks db（pin/history）与 turns db | MISSING/ALIAS_DB_DRIFT/ROOTS_MISMATCH/BINDING_MISMATCH 均拒且未创建 conv；已 pin 不变；冻结 marker 前后一致 |
| **F-B5** | 两进程 A 读旧→B 提交→A 覆写，both ok | `ConfigCas`：.lock 独占（陈旧回收）+ 锁内 read-compare-write + 进程唯一 tmp + os.replace；缺 config 明确拒 | 两真实进程交错：B 赢、A CONFIG_CAS_FAILED、final=赢家、无残留 tmp；recover 同机制 pins_rewritten=0 |
| **F-N2** | helper/测试 BATCH 指向冻结 E 目录 | `resolve_batch_dir`：仅 Temp/mc_author（排除冻结/归档）或批准 C 根；两模块 BATCH=TK.BATCH_DIR | 7 个 E cold + 3 个 F live JSON 测试前后字节相同 |
| **F-N4** | C 根触发未捕获 ValueError | `_trusted_roots/_trusted_config` 干净拒绝 | ROOTS_UNTRUSTED/CONFIG_PATH_UNTRUSTED，无 ValueError |

F-N5：live mixed 仍 commerce-failed/knowledge-ok（经营复合句无 514 等价），继续列 M6-B5/RC parity；supervisor 工具 loop 引用 r1 真实证据。N6：startup 源未扩。

## 测试
cutover r2 **13/13**；isolation 8 + assembly 12 + selector 12 → owned **55/55**；受影响 legacy+coverage **95/95**；numeric 20/9CSV/M19/index800/39/原 48 按 SHA 复用。隔离：两传输 stub+计数、RF stub、python -B、嵌套 lock 已消。

## 候选真实资格（8774 本项目单进程）
真实 CLI 路径：inventory（旧 conv 入 marker）→ activate（grant body+marker+ConfigCas）→ launcher 候选 config → **20 default-auto 20/20**（修后默认路径每 turn 强 verify）→ kb514 别名句 succeeded → recover→inactive。旧会话（alias-mapped、marker 内）→ **legacy pin 4350b2c8… seq1**，state=failed（legacy pin 下 M01 诚实 MISMATCH，无静默 514）。**真实知识单发 1 次：model 1/2、retrieve 1/2**（上轮 7/3 不抹，累计 8/4）。诚实：首轮 old_conv_turn 的 kb514 为脚本误传 conversation_id（API 不识别→新 conv），已用 alias-mapped thread 重验为 legacy。

## 状态
code_implementation（F-B1…B5/N2/N4）=true；candidate_real_qualification=A 20/20+alias+old_conv+knowledge ok；**default_activation=false**；default_coverage 8/20；local_release=false；full_project=false；KB53 既有 root 签收引用。已停写，交同独立 Pro actual6；不自行进 M6 或最终激活。
