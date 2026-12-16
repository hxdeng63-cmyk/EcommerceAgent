# KB514E-DIAG 独立审阅（KB514E-DIAG-review-1）——诊断与容器 DNS 修复方案评估

- reviewer: `session-f52127e1-da7c-4943-83d0-507080af42eb`（actual_turn=9，flash，yijing/glm-5.3-flash 由root在案）
- producer: `session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869`（nativePro actual8，CLOSED 停写）
- 冻结: `KB514E_DIAG_stopped_manifest.json` `26dd5fc1…9d75bf` 一致；10/10 件、50/50 witnesses；失败原件与真实 partial 本轮复核未变；53 内容/47+65 测试/800 按 SHA 复用

## 裁决

| 项 | 值 |
|---|---|
| verdict | **pass**（诊断 + 容器-only DNS 修复方案，approval_scope 限定） |
| approval_scope | diagnosis and proposed container-only DNS repair plan only |
| 实施授权 | 本轮无网络改动/无 publish；实施须 root 另发精确 grant 且 DNS/TLS 原样重验通过 |
| flags | kb_published/real_embedding/real_retrieval/chat20/runtime/本地发布/全项目 全 false；8/20 |

## 诊断分层审阅（CONFIRMED/INFERENCE/UNRESOLVED 诚实分层）

- **C1 实证**：容器日志 ragflow_standalone.log @01:10:23.485Z（publish_start 后 1.5s，捕获窗内）——add_chunks 触发 embedding POST api.siliconflow.cn/v1/embeddings 解析为**非公网 198.18.0.13** 被 RAGFlow 自身公网地址守卫拒绝；捕获窗/镜像（7b19d2fa…）/脱敏内存捕获（297B）核验相符；诊断轮零追加写
- **C2 收窄采纳**：JSON code500=业务码（HTTP 200 包体）确认；**原失败 POST HTTP status 未保留**；后续 GET 200 不证明原 POST 200——root 限定被采纳，无越界声明
- **C3 限定**：仅证明本 failures 实际原因=地址守卫；不保证 DNS 修复后无其它内容/provider 错误；内容长度假设被驳（1390B vs min522/中位1276/max2451）；NSS/resolver/Mihomo 历史=INFERENCE；guard 源码=UNRESOLVED（404/401 如实记录，不虚构）
- **C4-C7 自洽**：容器 NSS fake-IP 分裂（198.18.0.13 vs 真实 47.238.75.100）、宿主 Mihomo TUN fake-IP 池、partial 状态与『embedding 从未发生』一致、dataset/doc 创建不触发 embedding

## 方案硬前置——审阅者独立验证（本轮实测）

| 前置 | 结果 |
|---|---|
| 两独立可信公共 DNS 一致返回候选 IP | ✅ AliDNS 223.5.5.5 与 DNSPod 119.29.29.29 均返回 47.238.75.100（另 47.83.139.152；CNAME→阿里云 HK ALB）；本机系统通道同返回真实 IP |
| 候选 IP TLS 主机名/证书链/有效期 | ✅ 47.238.75.100:443 SNI=api.siliconflow.cn：TLSv1.3、CN=*.siliconflow.cn、DigiCert 链系统信任通过、有效期 2026-12-13~2027-06-29 |
| 结论 | **方案硬前置当前可满足**；实现时必须按 root 方案原样重验（DNS/TLS 结果具时效性），冲突即停 |

## 方案边界（approved_proposal 重申）

- 仅容器 docker-ragflow-cpu-1（镜像==7b19d2fa…核验）的 /etc/hosts 追加**单域标记临时映射** api.siliconflow.cn→47.238.75.100；其余字节/属主/mode 不变；已有冲突映射或工具不具备→停
- 归档旧字节+metadata；失败仅当 afterSHA==期望时精确恢复 before；禁 Mihomo 重启/重载、Windows hosts/代理/DNS、容器重启重建、共享 model/provider/baseURL、源码变更；应用公网地址/SSRF/TLS 校验保持
- 开发机临时依赖须写失效/恢复/容器重建限制；不因方案通过而把本机 embedding 失败写成通过

## 后续（须另发精确 grant）

- resume publish：仅对已存在唯一 dataset 92dbbfea…（allow_create=False、复用首 doc、零 DELETE、旧单条 journal 先归档再追加——失败 SHA 按旧字节见证保留）
- 真实 53 doc/chunk 与 metric/schema/method 三类非空检索验收为后续实测，本轮不预判
- G4 连接器签收后 MC07E 可并行装配；本知识服务未真可用只阻挡最终新 bundle 启用，无额外串行门禁

## Non-blocking

- **NB-IMPL-TIME-REVALIDATE**：DNS/TLS 结果具时效性（TTL/证书窗口/ALB 轮换）；root 方案已要求实现时重验——审阅者本轮验证不替代实现时重验。
- **NB-MESSAGE-OBSERVABILITY-DEFERRED**：『保留 add_chunks message』源码可观测性增强未实施且不在本修复范围；未来源码变更需新的 current 字节精确归档，旧 source-before 归档不可替代。
- **NB-GUARD-SOURCE-UNRESOLVED**：守卫官方源码文件/函数/版本行未捕获（出口受限 404/401）；证据=镜像内二进制 grep 命中+日志原文。不虚构；如需源码级确认须另批授权出口。
- **NB-MIHOMO-HISTORY-INFERENCE**：C4 第二解析路径与 NSS fake-IP 分裂的容器侧 resolver 细节、Mihomo 配置历史为推断；私有 profile 非本批范围。
- **NB-DEV-ONLY-SCOPE**：该 /etc/hosts 映射是开发机临时依赖：须带失效/恢复/容器重建限制；不以生产 DNS 韧性标准阻断开发机范围；本机 embedding 实际失败仍为失败，不因方案通过而写成通过。

## 局限

- 容器内文件（/etc/hosts）现状与实施后状态本轮未读（无 exec 授权；实现批须按前置条件核）。
- 真实网络改动、resume publish、真实 53 doc/chunk 与三类非空检索验收均未执行（须另发精确 grant 且 DNS/TLS 重验通过）。
- MC07E 代码装配可由 root 在 G4 连接器签收后并行；与本诊断无串行依赖（不捏造额外门禁）。
- 50 witnesses/53 内容/47+65 测试/800 按 SHA 复用；9CSV/5391/48 未触。

## 指纹

- 本JSON（kb514e_review_v1/review.json）与本MD真实SHA均不自填；root停写后核验。全部真实无secret路径→64hex见本JSON `fingerprints`（冻结10件+root options+diagnosis 证据件+journal+approval+受信源+自有脚本/聚合/本MD）。

---
pass 限定 approval_scope：诊断与容器-only DNS 修复方案。停写待 root 签发实施 grant。