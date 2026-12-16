# DV-04 独立审批（DV-04-review-1）

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`，实际回合 **14**（公开边界采样佐证）
- 作者会话：`session-5cb03aa6-a334-4544-8668-8f3db16b5a6b`（模型故障后恢复的原生 Pro 新会话，model=glm-5.3），CLOSED **2**
- 报告：`docs/implementation/DV-04/revision4/execution_report.json`
  SHA256 `3dbd13ddbdac230fe8275aa1d6e8e1b01e77cefb3fabf8c146f58e7788475950`
- 停写清单：`docs/implementation/runtime/DV-04_stopped_manifest.json`
  SHA256 `6f87da89b7ca4df8630d34b41252dc550e77210097824f52bc9a848e448773c8`——**199 项逐一实算 0 缺漏**
- **判定：fail（2 项阻断）**——前提A（双绑定真实读取）与前提C（CLI 生产入口实现+受控测试）经独立核验闭合；**前提B（Mihomo 容器侧 DNS 持久治理）未闭合 → fail**。本轮未授权生产激活；候选切换不批准。

## 一、通过的部分

1. **前提A（M4/KB 双绑定真实读取）闭合**：`dual_binding_drill.json`（`7857da63…`）记录新 CLI 真实 rehearsal 发布（preflight→publish --execute + expected-active/plan-hash→released epoch3）→KB seq=5/新绑定（manifest `da00a4a3…`）/kb_query 5 entries/m4 gates corpus `8c3f3c83…`/index `132d8670…`→真实评论检索 3 chunks（document_id 在档）→身份锁定回退→旧绑定 seq=4/`b1bc516f…`/index `b80e9cc0…`/同 entry 集；index map 生产 vs 候选 800 行内容 sha 相等（800:`b1122c09…`）。内容身份与 dv 无关 + 派生绑定合法同时成立——非仅改 pointer/COUNT。
2. **前提C（CLI 生产入口）实现+受控测试**：--mode production 固定常量不可覆盖、默认只读+显式 --execute、expected-active/plan-hash 写边界（同一连接+同一计划）、expected-epoch/target ABA 守卫、setup 拒 production、操作锁（进程死亡自动释放）；hermetic 测试零真实库依赖；`switch_objects.md` §1 命令清单参数取自真实生产只读 preflight（`prod_preflight.json` `e1028f9a…`）。
3. **journal 共存审计**：旧读者消费同名字段兼容；state_pre 在任何状态写入前捕获原字节；生产只读 preflight 消费真实 D06 active（plan_hash `9edc73b6…`）。
4. **回归**：53/53 OK（新输出目录）；CLI 生产测试 hermetic（0 真实库引用）。
5. **保留**：revision2/3 报告原件在档（`4729f59a…`/`cc5327bf…`）；DV-02 已签 manifest/sidecar 未动；u3_gate pass；DV-01..04 审批链在档。
6. **身份更正**：revision3 头部 provider/model 沿用错误已更正（DSH 会话存储收据，旧报告未动）。

## 二、阻断发现

### DV-04-BLOCK-1：切换前提B（Mihomo 容器侧 DNS 持久治理）未闭合
- 只读实测：现配置 `fe696a96…`（含补丁三字段）、备份 `166cd818…`/109006B 与报告一致；**host** A 解析返回真实公网 IP×4（filter 在 host 路径生效）；**容器** A 路径当前由 /etc/hosts 回落条目 `47.83.139.152` 应答（掩蔽 fake-ip 问题本身）；容器 /etc/hosts 仍含静态条目（ALB IP 可轮换）；持久闭合需内核重启（本轮授权禁止）。
- **独立归因审查**：flush 后出现新轮换 `198.18.0.4/.5` 支持 mihomo 分配侧归因（Docker/OS 缓存会回旧 IP；TTL 论据仅适用真实 ALB IP）；host A 真实/容器 AAAA 真实表明 host 路径已生效；但容器 A 路径被 hosts 掩蔽，作者「TUN 劫持路径热加载后不消费 filter」归因合理而**非完全排他**——最终确认须重启后复核。
- **范围审查**：default-nameserver 为 DoH nameserver（doh.pub/dns.alidns.com）引导必需；但**全局 nameserver 变更超出精确域名最小范围**（nameserver-policy 按域方案未尝试）——可逆、备份完备，要求治理定稿时补评估或书面说明。
- **最小修复**：按作者 `blocked.durable_fix_requires` ①–④（择时重启内核→容器 getent A 验证真实 IP→移除 hosts 条目→复验 ab code=0），或由 root 显式重划前提边界（接受 hosts 回落态并记录风险）后另行放行。

### DV-04-BLOCK-2：报告表述失实「revision2 已签模块」
- L65 称 `dv04_read_adapter` 为「revision2 已签模块」；**DV-04 无任何 root 已签收子模块**。该模块 `ff671e98…` 由停写清单冻结、字节验证一致——复用有效性成立，但签收状态表述必须准确。
- **最小修复**：addendum 更正为「已冻结未签收模块」并全文订正其它「已签」表述。

## 三、author_blocker_dispositions

`DV-04-R4-BLOCK-1`（DNS 条目）→ **agree_non_blocking_for_acceptance / blocking_for_activation**：双绑定证据不依赖 embedding API（内容身份复用 + 回落态真实检索 code=0 + 审批者独立只读核验），故对 DV-04 验收非阻断；激活阶段若触发重嵌入/KB 重生成则必需——应从 blocking_findings 移入 release_blockers 清单并保持为激活前必闭合。

## 四、非阻断发现

- 当前态独立复核：演练库 9 视图、99,224/800/800；生产 99,441/98,673/14,494、99,224 行；KB manifest/corpus/index pointer/gate 均回旧绑定（seq4/seq1/seq2、open）——与回退终态一致。
- 五项发布前提演练状态标注：隔离演练发布/中断恢复/回退/负向矩阵/回退核验已演练；M4/KB 发布器联调、生产 D06 journal 兼容实测、生产 CLI 真实对象写入、完整 48 例未完成——激活阻断（作者如实申报）。
- 通道故障原件与前两版交付保留（rev2 `4729f59a…`/rev3 `cc5327bf…` 在档）。

## 局限

- 只读约束：未执行 apply/restore/热加载/缓存清除/重启；容器 A 路径终局确认被 hosts 条目掩蔽。
- rev3 归档 manifest `b40fd486…` 为用户给定值未复验（报告同申）；完整 48 例未跑。
- 未输出任何含凭据的代理配置（仅 dns 段非敏感字段与 hash）。
- 写入仅 `docs/implementation/reviews/DV-04-review-1.{json,md}` 与 `Temp/dv_review/DV-04/review1/**`。

**verdict=fail，STOP WRITING，CLOSED** —— 交作者按 BLOCK-1/2 最小修复后复审；root 签收前不得激活。
