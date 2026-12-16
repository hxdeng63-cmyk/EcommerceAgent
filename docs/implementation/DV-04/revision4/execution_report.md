# DV-04 revision4 执行报告（人读版）

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，native provider=yijing / model=glm-5.3；spawn 回执=DSH 会话存储记录，见 JSON identity_correction）。actual_turn=2（本会话第 2 实际回合）。
- 身份纠正：revision3 报告头部的 deepseek-account/deepseek-v4-pro 系恢复会话复制 revision2 头所致；旧报告已归档不改，本报告纠正并以会话存储回执佐证。
- ready_for_review=true，self_approved=false，stopped_writing=true；生产切换未执行（production_switch_executed=false）。

## 三个预检缺口的闭合（root 静态预检存档：docs/implementation/runtime/DV-04_cli_pre_review_findings.json）

1. **生产入口**：status/publish/recover/rollback 全部支持 `--mode production`（可解析）；生产常量固定（commerce_dw + D06 + REPO，覆盖即拒）；setup 拒 production；默认只读 + 显式 --execute。不再"永久禁止后宣称完成"。
2. **写边界绑定**：expected-active/plan-hash 下沉 release_ext——同一写连接、同一将执行计划、命名空间操作锁（msvcrt 单字节锁，进程死亡自动释放）上校验后才写入；计划取数先于 gate 关闭 → 拒绝零残留（实证：错 hash 拒绝后 gate/journal/pointer 字节不变、无新 epoch）。recover/rollback 强制 --expected-epoch/--expected-target + journal state/mode 门（错 epoch → ABA 拒绝实证；混 journal → 拒绝；单测覆盖）。
3. **journal 共存审计**：旧 D06 读者只消费 pointer/gate/journal.state（扩展 journal 兼容）；接管 D06 journal 前原字节经 state_pre 入 epoch 备份（在任何状态写入前捕获，受控演练字节级实证）；生产只读 preflight 消费真实已发布态 → plan_hash=9edc73b6…（与 rev2 一致）。

## 前提A：双绑定真实读取（闭合）

新 CLI 真实驱动 rehearsal：preflight → publish（expected 绑定，epoch3 released，verify 全绿）→ 新绑定读取 → rollback（epoch3+target 身份锁定）→ 旧绑定读取。

| 维度 | 新绑定 | 旧绑定 |
|---|---|---|
| KB seq / data_version | 5 / 514423729791… | 4 / b1bc516f… |
| KB 查询（原 query 方法+真实 rf.retrieve） | 5 entries（top m16_order_bad_review_rate 0.4908） | 5 entries（同 entry_id 集） |
| M4 读门（原函数直调） | corpus 8c3f3c83/seq2，index 132d8670/seq3 | corpus 9b660bc6/seq1，index b80e9cc0/seq2 |
| 评论检索（真实 retrieval） | 3 chunks（m4r_rk_* doc，sim≈0.2796） | 3 chunks（同 document_id 集） |
| SQL 行级身份 | 演练视图 800 行 b80e9cc0 ×800 | 生产视图（只读）800 行 b80e9cc0 ×800 |

适配披露：dv04_read_adapter.kb_query（rev2 已签模块，未改）以私有 state 覆盖实例属性后调用**原 query 方法**；kb_load_state 为 path-parameterized 复刻判据。无猴补、无 reader 改动。

index map 兼容审计：生产 vs 候选真实读者内容 sha 相等（800:b1122c09…）；revision3 检索证据复用（dataset/内容零变更）。

## 前提B：Mihomo 治理（host 侧持久 / 容器侧回落）

- 已做：运行时配置最小字节补丁（dns 段 +3 字段：default-nameserver/nameserver/fake-ip-filter=[精确名, .lan 形态]）＋命名管道热加载 204×2 ＋ fake-ip 缓存清 204；原字节备份于仓库外私有位置（sha 166cd818…）。
- 验证：host 精确名→真实公网 IP；google/baidu 仍 fake-ip；代理健康零回归。
- 阻断：TUN 劫持路径热加载后不消费 filter → 容器仍拿 fake-ip；持久闭合需内核重启（超出授权，未执行）。按授权回落：容器 hosts 条目重应用（sha 35441afd…），真实检索复验 code=0。
- 残余风险与精确恢复/重应用/重启治理操作清单见 JSON prerequisite_B。

## 测试与边界

- 53/53 单测（DV-03 release_ext 30 + DV-04 binding 8 + 新增 production 15）。
- 真实 SQL：演练库写 + 候选/生产 SELECT/SHOW 只读；未重放 setup；48 例未跑（按约定）。
- 他人 5 件未提交变更零触碰；revision2/3 工件原字节未改。

## blocking_findings

- DV-04-R4-BLOCK-1：容器侧 embedding DNS 依赖仍为运行时 hosts 条目（ALB IP 可轮换、不跨容器重建）；无重启持久治理已达边界（host 侧已持久）。resolved=false，scope 不阻塞本轮验收。

## 交付物

- 报告：docs/implementation/DV-04/revision4/execution_report.json / .md
- 命令与对象清单：docs/implementation/DV-04/revision4/switch_objects.md（含生产 preflight 实测参数绑定的 PowerShell 调用）
- 证据：Temp/dv_author/DV-04/revision4/**（evidence_manifest.json 逐项实算核对）
