# KB514A 独立审阅（KB514A-review-1）

- reviewer: `session-f52127e1-da7c-4943-83d0-507080af42eb`（actual_turn=4，native_tier=flash，provider/model=yijing/glm-5.3-flash 由root在案提供，非自证）
- producer: `session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869`（nativePro actual3，CLOSED 停写）
- 冻结: `KB514A_stopped_manifest.json` `db60f0dd…ec10` 一致；scope/report SHA 一致；15/15 件、49/49 immutable witnesses 逐字节未变

## 裁决

| 项 | 值 |
|---|---|
| verdict | **pass**（仅签实际新组件 provider+offline draft） |
| default_chat20 | 未实现（8/20），readonly20≠chat20 |
| runtime_compatibility / local_release / production_required / full_project | false/false/false/false |

## Provider 真实实测（同 800 键，独立执行器注入）

- n=800；sanitized sha==manifest 800/800；16列+`_legacy_v2_sourced`全真；ready 800/800；版本单一
- rowset `ce2b8b47…` 与作者 probe **逐字节相同**；index_mapping active 800，dataset/index_version 与已签绑定一致
- legacy-v2 仅 3 版本列且全部带来源标记；不用于候选身份/评分真值；候选v1混主库已钉metadata双处披露
- fail-closed 拒绝面 **20/20**（未知键/缺行/cap/超时/回显/缺列/六类漂移/守卫错库/库形状/坏键/自由SQL/dataset漂移；真实行基线过全链）

## 离线构建器与 draft

- 双跑确定性：内容SHA全等；generation 仅在 entry_manifest 且排除于 content hash
- 冻结draft复现：4内容文件逐字节相同（791c0217…/c496306e…/1d19c968…/79175d80…），payload(剥generation)相等（3ce12d5d…）；--check 不写盘
- 拒绝实证：OUT_OF_WRITE_SCOPE / DEPENDENCY_SHA_DRIFT（审阅者fixture内，E零写入）
- 旧28逐ID：11 reuse=7 metric被M-doc取代(逐ID映射)+3 method原字节复用+1 ads_v_sales_overview待重绑；14 regen=3取代+11据实pending；3 legacy留旧；merge规则20码、无固定净增假设
- 20 metric：M07取消率(MC-01+expansion v2，MC07A错误行不作来源)、M10/M11/M18/M19语义同签收；后端SHA=MC-07B2/MC-07C逐字节；每doc声明只读候选面、非chat端点
- 26 schema：列集==冻结DESCRIBE快照；另以真实DESCRIBE×3（12/21/17列）实证无发明列；无ADS伪造端点

## 测试与复用

- 作者两套测试 42/42 OK（unittest，TEMP重定向至审阅者目录，复制隔离；未直接运行作者脚本）
- 旧证据按SHA复用：round-3 800实证、28条签收、9CSV/5391 M19行集/旧套件32/67/48 未重跑

## Non-blocking

- **NB-PROBE-ROWSET-DEF**：本批probe rowset定义(key|review_id|order_id|score|sha(sanitized))与第三轮raw行集(key|sha(title)|sha(message)|score)不同口径；两者各自内部一致且均与作者件逐字节对齐，不冲突。
- **NB-GUARD-ECHO-NOT-IN-REAL-CALL**：审阅者真实执行器未提供guard.referenced_views回显（provider在无回显时跳过该断言）；执行面落库由全限定SQL+expect_cand_db+registry20父manifest钉定保证；守卫回显路径已由合成用例(CAND_DB_MISMATCH)实证。
- **NB-G4-OPEN**：本轮真实SQL使用root验证凭据；G4应用只读凭据面未闭合，provider运行期应用权限不在本签收范围。
- **NB-ADS-REBIND-PENDING**：schema:d07:ads_v_sales_overview(REUSE_EXACT)视图在514不存在，正文原字节留待重绑（decision行记录old_content_sha256供追溯）；与其余8条旧D07 schema一样不迁入draft。
- **NB-PENDING-REGEN**：11条REGENERATE待后续批：8旧schema（5 D07视图不存在于514+3 m4视图已由新cand514条目覆盖语义）、m4_review_evidence_readiness、kb_scope_and_limits、monthly_catalog_boundary；均为据实pending，不假称完成。
- **NB-SNAPSHOT-PATH-ENV**：provenance.describe_snapshot.path 记录绝对输入路径（环境相关）；内容SHA不受影响，四内容文件确定性已证。

## 局限

- 800逐键结论仅限该800键；未扫9CSV/99,224或5391 M19行集（按SHA复用旧签收事实）。
- 未运行真实embedding/检索/发布/reader/publisher/selector/managed会话接线（本批无此权限与代码）；draft不等于运行时能力。
- 合成拒绝用例在进程内fixture上执行，非真实HTTP/SQL故障注入；真实DB仅固定只读SELECT/DESCRIBE/SHOW且仅三授权库。
- checkpoint/sqlite重开未涉及（无该类测试需求被触发）；若后续涉及仅用自有副本。
- 本轮未触发作者脚本probe_514.py的执行（其结果件按SHA复用核对）；审阅者以自有脚本独立实施同等实测。

## Root 后续

- R1: G4候选库应用只读凭据面签收后，provider方可进入运行期消费（本签收不含）
- R2: 后续批：schema/method 11条REGENERATE与ads_v_sales_overview重绑、reader/publisher/selector、managed会话接线(G3)、真实embedding/检索与恢复演练(G5)
- R3: 默认chat20(8/20)与六类知识覆盖不在本批；激活/发布须root另行授权

## 指纹

- 本JSON（kb514a_review_v1/review.json）与本MD的真实SHA均不由本人自填；root停写后核验。全部真实路径→64hex见本JSON `fingerprints`（冻结15件+采纳/决定/合同/registry/800四件+全部新源码+draft 5件+自有脚本/聚合结果/本MD）。

---
本审阅仅签：provider 实际组件（800实测+拒绝面）与 offline draft（确定性+逐ID可追溯）。不批准默认chat20、KB发布、运行时兼容、本地发布或完整V1；遇阻项均为据实pending，root签收后再推进。