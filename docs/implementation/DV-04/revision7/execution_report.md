# DV-04 revision7 执行报告（人读版）——只读源码研究与可审修复设计

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=5。
- 范围：零现场试配、零重启（授权内一次内核重启已于 rev6 使用且无效）、零运行态变更；仅官方源码/文档研究+设计。rev6 归档（3f25f50c…）复验一致；53/双绑定/回落检索证据复用不重跑。
- 材料：21 个上游源（官方 tag v1.19.15 源码 19 文件 + wiki 文档 2 页），URL/获取时间（04:28–04:39+08）/SHA256/关键行定位见 [research_evidence.json](../../../Temp/dv_author/DV-04/revision7/research_evidence.json)。二进制身份=v1.19.15（/version）与源码 tag 一致。

## 核心结论（实测 / 源码支持 / 推断 三分）

**源码直接支持（新证，推翻旧归因）**：
1. **不存在独立"劫持应答器"**——TUN 劫持包经 `relayDnsPacket→ServeMsg→DefaultService` 进入与监听器（若有）**同一个** dns 模块（executor.updateDNS 单一 Service）。官方文档同义："dns-hijack 将匹配到的连接导入内部 dns 模块"。
2. 本配置未设 `dns.listen`→**无独立监听器**；rev4-6 的"监听器 vs 劫持"二分法不成立。
3. filter 判定在 `withFakeIP→fakePool.ShouldSkipped`（域名 trie，blacklist 默认）；未跳过时仅回**无 CNAME 的单条 fake A**——而容器实测应答带真实 canonical 链，**mihomo dns 服务不可能产出该复合形态**。
4. Windows 文档：局域网 DNS 请求不可自动劫持；strict-route=false 不阻止多宿主解析竞速——host 系统解析的真实 IP 可以来自路由器竞速。
5. GET /configs 只回 General（此前 running_dns=null 是响应形状）；命名管道=内核自身。
6. filter/policy 按**查询名**匹配——CNAME 别名（api-0x0x3c…/alb-*）**无需**加入（源码判据明确）。
7. 默认值/池起始 .4/跨 reload 池迁移（PatchFrom）——与全部实测分配序列（.4 稳定、重启后 .16 新分配）吻合。

**实测现象**（历史证据）：容器原生路径裸名 fake（跨 reload/tun 重建/重启）；.lan 形态被放行（NXDOMAIN）；host 定向 198.18.0.2 得真实；对照域全程 fake。

**仍是推断（未定论）**：复合 fake 应答的真实产出者（首要嫌疑=Docker Desktop backend/VM 解析器中间层，未取证）；host 定向查询真实 vs 容器 fake 在同处理器前提下无完全解释；**"升级可修复"无证据**。

## 对旧报告的 addendum 更正（原件不改）

| 旧表述 | 更正 |
|---|---|
| rev6"劫持应答器不消费 filter——版本级行为" | 撤回：不存在独立劫持应答器（源码 B1）；系错误二分法+日志误读的推断 |
| rev6 可审路径①"升级 mihomo" | 移除：无证据（机制未定位到 mihomo） |
| rev5"日志 qname 即精确域名（排他）" | 降级为推断：hijack 日志行不含 qname；且 resolve 日志亦来自连接期解析 |
| rev4/5"监听器路径生效"表述体系 | B3 修正：无独立监听器 |

## 配置来源审计（任务2）

dns 段层级正确、无重复键；重启消费同一文件（sha 5ecbe3f2 恒定+直读 -f 路径）；Merge.yaml=全局链生成必经；排除"字段未被消费/错层级"假象。敏感完整配置未输出（仅字段名/域名/公共 DNS IP/SHA）。

## 可审修复设计（只设计不应用）

**Plan A（唯一推荐，最小按域，可证伪）**：`fake-ip-filter` 追加 `+.api.siliconflow.cn`（官方通配语法）+ `nameserver-policy` 同步键；写入 runtime+Merge 持久源；单次 PUT 热加载；验收=移除容器 ALB 条目后容器解析真实公网+M4/KB 检索全绿+对照域仍 fake+内部正常；任一失败→回滚并**证伪 filter 语义假说**。
**变体 A2**（A 无效时第二序列）：`fake-ip-filter-mode: rule` + `DOMAIN-SUFFIX,api.siliconflow.cn,real-ip`（官方规则语法，改动面更大）。
**不推荐**：版本升级（无证据）、任何全局 DNS 变更/SSRF 放开/关 fake-ip。

## blocking_findings（保留）

**DV-04-R7-BLOCK-1**：容器路径 fake 产出者未定位（源码已排除 mihomo 自身）；按域闭合只剩 Plan A 一个可证伪实验；当前可用态依赖 ALB hosts 回落。若 A 证伪→剩余=中间层取证后处置（可能涉 Docker 服务面）或 root 显式接受回落重划前提B。验收证据链不受影响；激活前须闭合或重划。

清单实算核对后停写，交 root 依据有证方案决定下一步。
