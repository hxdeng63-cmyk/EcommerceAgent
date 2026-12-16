# DV-04 revision5 执行报告（人读版）

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=3。
- 触发：Flash actual14 首审 **fail**（DV-04-review-1.json，sha 74e02424…）+ root 核验拒签。不换审查者、不改原件。
- 范围合规：本轮零源码变更（dv04_*/release_ext/tests 未触碰，199 项停写清单 sha 6f87da89… 复验一致）；未重跑 53/48；未重演演练库；他人 5 件未提交变更零触碰。

## 整改一：表述更正（BLOCK-2 / C9）

DV-04 至今无任何 root 完整签收。逐处更正（原报告不改）：

| 位置 | 原句 | 更正 |
|---|---|---|
| rev4 execution_report.json L65 | 『revision2 已签模块』 | 『revision2 **冻结未签收**模块（SHA ff671e98… 停写清单冻结+独立核验一致；复用成立，签收状态=未签收）』 |
| rev4 execution_report.json L122 | 『revision2 签收模块』 | 同上 |
| rev4 execution_report.md L25 | 『rev2 已签模块』 | 同上 |
| rev4 blocking_findings scope | 阻断清单内又称『不阻断本轮验收』 | 结构化：**验收非阻断 / 激活（前提B）阻断**两维度分列，不互掩 |

『代码/读者核验通过』≠『完整切换前提闭合/已签收』——P1 运行态证据成立，但环境治理维度至 rev4 时确未闭合（Flash C6 判定成立）。

## 整改二：DNS 治理收窄 + 前提B实质闭合（BLOCK-1 / C6 / C7 / C8）

1. **收窄**：撤销上轮全局 default-nameserver/nameserver——运行时配置从原始字节 166cd818… 重建，仅保留按域块（fake-ip-filter 精确名+.lan 实证形态；nameserver-policy 同两域→223.5.5.5/223.6.6.6）。全局上游语义与原始一致；对照域 baidu/google 仍 fake-ip（原路径保持实证）。
2. **持久源**：profiles/Merge.yaml（全局合并链，profiles.yaml items[0] uid=Merge——Verge 每次生成必经，不会被再生成覆盖；原字节备份 f0120e3a…）。
3. **排他归因（C7）**：debug 日志+容器 A/B——劫持路径 qname=精确名、引擎同刻真实解析、flush 后新轮换、host 三路径真实 → 排除搜索域/缓存/宿主因素；实证『劫持应答器不消费热加载 filter（监听器消费）』。『重启可根除』仍为未证推断，如实分列。
4. **容器路径**：resolv.conf→198.18.0.2（守 filter 监听器）+ 内部服务 hosts（es01 等 5 项私有网 IP）；**移除本域 hosts 条目**（不再依赖可轮换 ALB IP）。过程性 ES EOF（内部名失解析）已修复并如实记录。
5. **终局验证**：容器解析 api.siliconflow.cn→47.238.75.100/47.83.139.152（真实公网）；真实 M4 检索 3 chunks（m4r_rk_*+相似度）与 KB 查询 3 entries（provenance seq4/b1bc516f/6fc93719…）断言全绿。mihomo PID 4456 未重启；所有容器 Up；log-level 已还原 info。

## blocking_findings（保留）

- **DV-04-R5-BLOCK-1**：容器侧 resolv.conf/hosts 为运行时措施——容器重建后需重应用（单命令已固化）或经内核重启根除；激活前必须闭合或由 root 重划前提边界。**对验收证据链无依赖；对激活为阻断**——分列表述。重启路径的影响/验收命令/备份恢复已列明，未擅自执行、不索要宽泛授权。

## 回退路径（全部可用）

runtime yaml / Merge.yaml / resolv.conf / hosts 四路原字节备份+命令；紧急回落=已验证 ALB 钉扎 hosts（fix_apply_hosts.sh）。详见 Temp/dv_author/DV-04/revision5/final_state_snapshot.json。

## 证据

docs/implementation/DV-04/revision5/evidence_manifest.json（逐项实算核对）；脚本/证据在 Temp/dv_author/DV-04/revision5/**。停写，交原 Flash actual15。
