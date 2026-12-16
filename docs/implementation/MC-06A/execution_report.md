# MC-06A 执行报告（人读版）——M19 受控构建器与可执行 dry-run

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=17。
- 门：MC-05 终签（bbf0a8ee…）+ Flash26（25e6672e…）+ 范围（0505d0c2…）+ 4 源见证（29b43ec5…，**未授予演进**）+ root 执行澄清（52c69545…，**权威基线 5391/5079/June 147**）复验一致。零数据库写入。

## 交付

| 件 | 说明 |
|---|---|
| [m19_rules.py](../../../services/commerce_metric_expansion/m19_rules.py) | 冻结规则产品化（装载即校验 SHA `2127d8d5…`；require **OR** 组共现 **AND NOT** 分域排除；SQL 谓词同构导出）——独立于 Temp 脚本 |
| [规则复制](../../../config/metrics/m19_complaint_rules_v2.json) | 逐字节复制已批规则，SHA 复验相等 |
| [实施契约](../../../config/metrics/m19_implementation_contract_v1.json) | availability=PLANNED_NOT_BUILT；链接 MC01 合约 SHA（原件不改）；source/rules 物理绑定+全部语义+未来物理绑定+验收基线+门 |
| [m19_rules_build.py](../../../services/commerce_metric_expansion/m19_rules_build.py) | CLI `--mode dry_run\|execute\|verify --rules --plan --grant --journal-dir --run-id --out-dir`；默认零写；**execute 须 root grant 逐项绑定（plan_sha256/code_sha256/rules_sha256/target/run/语句数）——缺/错在建连接前拒**；verify 只读如实 NOT_BUILT |
| [测试](../../../tests/commerce_metric_expansion/test_m19_rules_build.py) | 11 新用例（78/78 全绿） |

## 真实 dry-run（全部 SELECT/SHOW；零原评论落盘）

- **结果全中 root 权威基线**：full 40968/**5079**/**5391**；June 1428/139/**147**；8 主题 SQL 与 Python **双算逐主题等价**。
- **最终计划**（run `0mc06a000002`，plan_sha `68ca0cb6…`，rowset_hash `17979475…`）：完全展开 CREATE/CREATE TABLE/**INSERT WITH LABEL m19_rc2_\<run\>**…SELECT（8 主题谓词机械展开）/prechecks/verify（含 **SHOW TRANSACTION 按 label**）/回退/expected——目标 `…_m19v1.dwd_rt_rc2_0mc06a000002`。
- **verify=NOT_BUILT**（不制造 READY）；execute 实调→`execute_requires_grant`（exit 2，零触库）。

## 事务研究（真实版本+官方依据+UNTESTED）

- **真实 Doris=doris-4.1.5-release**（SHOW FRONTENDS；`SELECT VERSION()=5.7.99` 仅协议串未误用）。
- 官方（4.x INSERT/SHOW TRANSACTION/Load Transactions，链接与页更新日期在档）：同步导入返回 label/txnId/status；**WITH LABEL 库内唯一**；`SHOW TRANSACTION WHERE LABEL` 观测 PREPARE/COMMITTED/**VISIBLE**/ABORTED；同 label 重提交去重。
- 采纳协议：单条同步 INSERT WITH LABEL；超时 UNKNOWN→label 观测+数据核验→才 READY。**本机原子性/恢复/去重全部 UNTESTED 留执行批**。

## 过程缺陷（5 处，全修复记录）

match_theme 两轮语义 bug（组共现 AND 误配/无组空真——fixture+等价测试捕获）；相对路径归一；verify 库不存在崩→NOT_BUILT；坏 plan KeyError→受控拒绝；计划指纹 canonical 统一。

## 状态

**builder_implemented=true；m19_implemented=false；m19_ddl_executed=false**；签署候选仍 11；local/legacy **8/20**；production_deployment_required=false；blocking_findings=[]。清单逐项实算后停写，交同 Flash27 审构建器/执行计划；root 绑定计划 SHA 后方执行本机建设。
