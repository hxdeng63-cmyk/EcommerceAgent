# DV-04 revision6 执行报告（人读版）

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=4。
- 范围：仅 DNS 修复收口与临时绕行清理。零源码变更；未跑 53/48/双绑定；生产零写入、候选未激活；rev5 归档（67b93c6e… 复验一致）、199 冻结、首审 fail 与更正 addendum 全部保留。

## 1. 事故如实记录（revision5 resolv.conf 事件）

~90 秒窗口（04:08:25–04:09:55+08）：容器解析器切至 198.18.0.2 后 Docker 内部名（es01 等）全部不可解析 → 4 次只读 /retrieval ES EOF（含 1 次重试）；窗口内其它请求影响**无法确证**（如实列出）；无数据变异证据（dataset 800/800、KB 28 不变；容器全程 healthy）。根因=作者操作，非单纯环境问题。详见 incident_resolv_conf_2026-12-14.json。

## 2. 清理与原生化（任务2）

- resolv.conf 恢复原生（127.0.0.11，备份 f6aaa043… 逐字节）；hosts 恢复原字节（83365360…），172.24.* 内部静态表**已移除**。
- 原生内部解析复验：es01→172.24.0.2、mysql→172.24.0.3。
- 无条目真实检索**未成功** → 按授权保留已验证 ALB 本域回落（终态 hosts sha=35441afd…=原字节+47.83.139.152 一行）。

## 3. 一次授权内核受控重启（任务3/4）

- 前置：配置有效（自 04:07 运行）、PID 4456/父进程 clash-verge.exe(5484)、无 clash-verge-service（33211 不通）→ 杀进程路径被排除（无拉起实证）。
- 入口核对：GET /restart → 405（无效果）；**POST /restart → 200**（命名管道 REST，原生 core 级入口）。
- 执行：2026-12-14T04:19:53+08：00，**PID 4456→53580**；2 秒恢复（/version 200、TUN enable、mode=global、代理探针 204）。仅内核重启；应用(5484)/DSH/Doris/RAGFlow/ES/old8772/整机零触碰。
- **结果：无效于劫持路径**——重启后容器原生路径仍分配新 fake（198.18.0.16；对照域亦新轮换，证明重启真实生效）。
- 实证结论（mihomo v1.19.15）：TUN 劫持应答器不消费 fake-ip-filter（监听器消费）——热加载/PATCH tun 重建/内核重启三者均不改变。版本级行为。

## 4. 终态与验证

- 容器：api→47.83.139.152（ALB 回落）、es01 原生通；host：api→真实（监听器/系统/路由器）、对照域保持 fake。
- 按域配置：运行时 yaml sha 5ecbe3f2…（=原始+仅按域块）+ **持久源 Merge.yaml sha 58105cd3…**（全局合并链，重启后内核即读该配置）——重启前后两 sha 未变。
- 真实检索（verify_final_retrieval.json）：M4 3 chunks（m4r_rk_*+document_id+similarity）assert_pass=true；KB 3 entries（provenance seq4/b1bc516f…/6fc93719…）assert_pass=true。

## 5. 成功标准对账

| 标准 | 状态 |
|---|---|
| 原生 DNS + 无 ALB 条目 → 真实 IP | **未达成**（授权手段内已证不可达） |
| 内部服务原生解析/健康 | 达成 |
| 真实 M4+KB（ID/得分/版本） | 达成（回落态） |
| 原全局语义 + 对照域保持 | 达成 |
| 持久源可核 | 达成（Merge.yaml） |
| PID/命令/时间/备份/恢复记录 | 达成 |

## 6. blocking_findings（保留，不自行豁免）

**DV-04-R6-BLOCK-1**：容器侧依赖回到 ALB hosts 回落（可轮换 IP、不跨容器重建）。实证链完整（filter 监听器生效/劫持路径版本级忽略/重启无效）；剩余可审路径（均超本轮授权）：①mihomo 升级 ②Verge DNS 覆盖全局监听 ③Docker Desktop 宿主 DNS 配置 ④root 重划前提边界接受回落。验收证据链不受影响；激活前须闭合或 root 显式接受。

内核**确已重启**（4456→53580，04:19:53+08），如实记录。停写，交原 Flash actual15。
