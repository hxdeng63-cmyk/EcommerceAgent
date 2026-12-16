# MC-06A revision2 执行报告（人读版）——execute/verify 完整实现

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=18。
- 门：root 送审前拒收（`480c1049…`，Flash27 从未派发）+ 三路径旧字节授权（`98fbb1b3…`）复验一致；首轮 39 工件/两 config（规则 SHA `2127d8d5…`）/旧计划/日志**原字节保持**。

## PF-1 execute 完整实现（占位撤除）

grant 校验链：**authority root/stage MC-06B/allow_database_mutation 三元组** + plan 物理文件 SHA 与 canonical SHA **分列** + **双模块 code map** + 规则/契约 SHA + 父 db/DV/manifest + 精确 target/run/label + 语句顺序+SQL SHA → 父身份三方（实际 manifest 字节+内容==期望==plan）→ READY 不可变 → 事务预检（VISIBLE 恢复跳过 INSERT）→ 按序执行真实计划语句 → SHOW TRANSACTION 按 label → 仅 VISIBLE 进验证 → READY manifest。字段匹配≠授权本身（root 签发行为共同构成）；本阶段无 grant：真实 CLI 实测 `execute_requires_grant` exit 2 零触库。DI 仅函数参数（无后门）；MetricEngine 守卫未触碰。

## PF-2 verify 完整实现

行数/8 主题（**零值主题补零对齐**——产品真实缺陷修复：GROUP BY 无零行主题）/绑定唯一/rowset 规范 hash+去重键/June 双数/事务分支（仅 VISIBLE 可 READY；COMMITTED rc5 / ABORTED rc4 / PREPARE·NONE 拒）；表存在≠READY；verify 全程零写（FakeDb 断言）；NOT_BUILT 如实。

## PF-3 守卫

run_id 严格 `^[0-9a-f]{12}$`（历史非 hex 原件保留作负向 fixture）；路径 workspace 白名单（穿越拒）；journal（append 事件）与 ready manifest（不可变）与 verify 结果分列——首轮日志/manifest 未追加未覆盖。

## 真实只读复核（run `0a06c0ffee12`）

权威基线全中（40968/5079/**5391**；June 1428/139/**147**）；8 主题 SQL/Python 等价；**rowset_hash 不变量 `17979475…` 与首轮一致**；新计划 canonical sha `b2cf2759…`（内嵌 grant 需求清单）；verify=NOT_BUILT；Doris 4.1.5+官方事务研究按首轮 SHA 引用。

## 测试 94/94

旧 67 未改 + 新 27：FakeDb（**受控假库声明**：canned 行集+可配置事务状态，非真实 Doris）走真实计划语句全链——VISIBLE→READY（语句序/journal 链/manifest）、COMMITTED/ABORTED/PREPARE/rowset 错、READY 重写拒、恢复跳 INSERT、NOT_BUILT、verify 零写、负向矩阵（具体错误码+连接前）。fixture 迁至本阶段 Temp。

## 过程缺陷（4 处如实）

FakeDb 元组括号坑+表名段取错；**产品 verify 零值主题缺陷**（真实执行亦会误判——修复+锁定）；fixture 路径/命名两处；Refused 捕获统一。复用声明更正：首轮 78/78 中旧 67 确曾整组重跑；本轮 94/94 为全套一次执行，M18/67 业务查询按 SHA 复用未重跑。

## 状态

m19_implemented=false；m19_ddl_executed=false；**database_write_grant_issued=false**；候选 11；local/legacy 8/20；blocking_findings=[]。清单逐项实算后停写，交同 Flash actual27 首次独立审；root 发 MC-06B 执行 grant 后才真写。
