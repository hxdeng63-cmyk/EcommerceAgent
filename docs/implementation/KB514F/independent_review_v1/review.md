# KB514F 独立审查 review-1 —— 容器 /etc/hosts 单域映射（网络实施）

- stage: `KB514F` · review_id: `KB514F-review-1` · **verdict: `pass`**（`network_implementation_approved=true`，仅限本网络层）
- reviewer_session: `session-5acea025-f364-45a7-a811-3fa812d4afc4`（取自 `reviewer_identity.json`，只读；未改动该文件，SHA256 `92ae258e1137cb632d0efe050878b30c112c89bd32c49699423db56440d486db`）· actual_turn `1` · native_tier `pro` · provider `yijing` · model `glm-5.4` · authority `root` · `separate_from_both_authors=true`
- producer_session: `session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869` · producer_actual_turn `9`（已 CLOSED 停写）
- report_sha256 `41df81d327a0789d600cf317f3c9a234322c2493adf6cb5b03bd5b07f7a73785` · stopped_manifest_sha256 `77c28ad0de7c97a191ca63cc8535ffb71b77a5e2d1a89a11bdbc479c6489d0c9` · scope_or_grant_sha256 `0f825e9c0500fcf3d7ddb7751220201e3feac61fe77e6e291c163305e9de6ae9`
- 观测窗口：2026-12-15T05:22Z–05:41Z（北京时间 13:22–13:41）；写域仅 `C:\...\kb514f_pro_review_v1\**`；E 盘与容器零写入；无 RF POST/PUT/DELETE、无 embedding/retrieve/publish、无重启、无装包、无 DB/ACL/profile/gates/DNS/代理/Windows hosts 改动；私有凭据仅经仓库 legacy 工厂内存使用，未输出/复制/哈希。

## 1. 结论

**pass** —— 本批唯一实际变更（`docker-ragflow-cpu-1:/etc/hosts` 就地追加 70 字节单域映射 `47.238.75.100 api.siliconflow.cn`）在身份、冻结、字节、元数据、绑定、恢复、DNS/TLS 前置与后置、共享面未动八个方面全部由本人独立核验成立；**无阻塞发现**。`network_ready` 仅代表本网络层实测，不代表 publish/embedding/retrieval 已通过。

共享字段：`default_chat20_implemented=false` · `runtime_compatibility_approved=false` · `local_default_metric_coverage="8/20"` · `kb_published=false` · `real_embedding=false` · `real_retrieval=false` · `local_release_approved=false` · `full_project_complete=false`。`code_assembly_approved=false`（MC07E 不在本轮范围，未审）。

## 2. 独立核验（35 项 checks，全部 pass；明细与原始输出见 `review.json` 与 `out/*.json`）

| # | 项目 | 实测 |
|---|---|---|
| C03–C07 | 冻结 | 4 件 root 指名文件 SHA 全中；stopped_manifest 20/20；immutable witnesses 62/62 且与 grant 内 witness 集逐项相同；grant 指名输入 adoption `ff612966…`/options `87034ccc…` 中；evidence_manifest 18/18 条 SHA+bytes 中 |
| C08–C10 | 绑定 | before 249 B `d2b3a79f…85e4d0` 在 bin/plan/plan.container/meta/journal/report 七处一致；after 319 B `dcd3d085…38b78` 在 bin/plan/journal.sha_final/report 五处一致；前 249 字节逐字等于 before；追加 70 B 恰等于 grant `allowed_change_algorithm` 字面（`# CommerceAgent KB514F dev-temporary\n` + `47.238.75.100 api.siliconflow.cn\n`，before 已有尾 LF 故无补 LF）；after 内仅 1 条该域映射行；plan 01:37:55Z < apply 01:40:52–53Z |
| C11–C12 | 容器身份 | Id `c5240084…fb66e5`、Image `sha256:7b19d2fa…9551d5`、`infiniflow/ragflow:nightly`、running；StartedAt `2026-12-14T14:25:10.651503014Z` 与作者记录逐字相同且早于 apply 窗口。`RestartCount=8` 为生命周期计数（整栈 20 容器均在 14:24–14:25Z 同窗启动，无任一容器在 apply 窗口后启动）→ 本批未重启 |
| C13–C16 | 实时文件 | 容器内 `sha256sum`=`dcd3d085…`，319 B，与冻结 `hosts_after.intended.bin` 逐字节相同，前缀==before；`uid=0 gid=0 mode=644 inode=476621`；mtime 01:40:53Z 恰为 apply 步时刻（此后无人再写）；mountinfo：`/data/docker/containers/c524…/hosts → /etc/hosts rw`（bind-mount：restart 保留、recreate 丢失）；nsswitch `hosts: files dns`；`getent hosts/ahostsv4` 仅 `47.238.75.100`，无 198.18/15 |
| C17 | 容器 resolver 直查 | 以 perl 核心 Socket 向 `127.0.0.11`（ExtServers 192.168.65.7）发原始 UDP（绕过 /etc/hosts）：`api.siliconflow.cn` → CNAME + `47.238.75.100`/`47.83.139.152`（ttl 3，真实公网，**非 fake-IP**）。01:10Z 日志中的 `198.18.0.13` 阻塞具时效性；当前映射与 DNS 一致，映射对 fake-IP 回归起防护作用 |
| C18–C21 | 双源 DNS | grant 指名（root adoption L42）AliDNS `223.5.5.5` ×3 + DNSPod `119.29.29.29` ×3 全部含候选 IP；另 `8.8.8.8/1.1.1.1/9.9.9.9/208.67.222.222` 均含；Cloudflare DoH（走/不走系统代理）、Google JSON（走/不走）均含。DNSPod DoH 与 AliDNS JSON API 返回**上海池**（走/不走代理皆然）；`dns.alidns.com/resolve` RFC8484 端点 HTTP 400（请求格式产物，JSON API 正常）。CNAME 链：`api.siliconflow.cn → api-0x0x3c.siliconflow.cn →` ① `alb-ots641…cn-hongkong.alb.aliyuncsslbintl.com` → `47.238.75.100/47.83.139.152`；② `alb-b46aj…cn-shanghai.alb.aliyuncsslb.com` → `139.224.190.37/8.153.154.229`（另见 47.117.173.229/8.133.255.105/47.100.67.98/47.117.38.205） |
| C22–C25 | TLS | 宿主：`47.238.75.100:443` + SNI `api.siliconflow.cn`，`create_default_context`（check_hostname=True/CERT_REQUIRED）TLSv1.3 `TLS_AES_128_GCM_SHA256`，CN `*.siliconflow.cn`，DigiCert `Encryption Everywhere DV TLS CA - G2`，SAN `*.siliconflow.cn, siliconflow.cn`，有效期 2026-12-13～2027-06-29。**上海池 6 IP + 香港池姊妹 47.83.139.152 共 7 个 IP 全部呈现同一证书并通过 hostname 校验 → 同一服务、两地域池。** 反例：错误 hostname → `Hostname mismatch`。容器侧（镜像内 OpenSSL 3.0.13，`-verify_return_error -verify_hostname`，仅握手无 HTTP）`Verify return code: 0 (ok)`，证书同上；反例 `-verify_hostname example.invalid` → `62 hostname mismatch` |
| C26–C27 | 恢复脚本 | 静态：仅在容器/镜像/running 且当前 SHA==after 时，同 inode 截断写回 before 字节并 `chmod 644`；before 字节 SHA 漂移则 abort；否则拒绝覆盖。以 runpy 逐字节执行冻结脚本 `--dry-run`（SHA `cdaeb835…` 与 manifest 一致），进程内将 `Path.write_bytes` 对冻结目录重定向到 C：`DRY_RUN_ELIGIBLE`、`eligible=true`、唯一一次写入尝试（`restore_dryrun.json`）落到 `C\redirect\`；冻结目录 16 文件前后 SHA 全同（mtime 仍 01:42:13Z） |
| C28–C29 | RF 公开计数 + journal | GET `/datasets`：7 个数据集；target `92dbbfeae0744c30a1b65faed1b192e6` 1 doc/0 chunk；旧 KB `commerce_m5_knowledge_v1` 28/28；M4 `m4_review_corpus_v1` 800/800；GET documents：恰 1 篇 `kb514_metric__expansion__m01_monthly_goods_revenue_delivered_brl_364740d7fb43.md`。共 2 次 GET，0 POST/PUT/DELETE。`journal.jsonl` 154 B、单行 `publish_start` seq 1 @01:10:22Z，SHA `4d89ad18…` 与冻结 witness 一致 |
| C30–C35 | 容器盘点/共享面/其它 | C30 容器根文件系统（-xdev）按 mtime 盘点：批窗口 01:36–01:45Z 内仅 `/etc/hosts` 变化；append 之后仅 `/var/log/nginx/access.log`（活日志）。C31 Windows hosts mtime 2026-07-09（未动）；`clash-verge`/`verge-mihomo` 进程启动 2026-12-14T14:00:47/52Z（未重启）；`daemon.json`/`settings-store.json` 14:24:16Z；系统代理 `127.0.0.1:7897`（与作者出口说明一致），env 代理未设。C32 git 无 mode 变更；5 个 tracked 修改文件 mtime 为 11-30/12-02（先于本批，且不在 62 witness 内）。C33 FLASH10 root 记录：KB514F 原审 `incomplete_provider_error_not_approval`、`formal_review_json_exists=false`，本人未依赖其产物，关键事实全部自验。C34 作者前置时间线：两脚本 `proceed_allowed=false` → 01:40:22Z 只读补查（hosts 仍 before）→ 01:40:52Z apply。C35 审查者自身零违规动作（E/容器零写入、0 POST、0 重启/装包、0 凭据输出） |

## 3. DNS 争议独立判定

**判定：硬前置 #2 满足；DoH 分歧不构成实质冲突；无需以 fail 处理；但建议 root 在采纳记录中精确追认 "conflicting result" 的解读边界。**

事实链（全部本人实测）：
1. grant 未指名解析器；root adoption L42 指名方法为 AliDNS 223.5.5.5 + DNSPod 119.29.29.29，L45 要求"实现时原样重验；冲突即停"。两轮采样（相隔数分钟）两指名解析器共 12 次应答全部含 `47.238.75.100`。
2. 分歧本质是 **GSLB 地域分流**：同一主机名两条 ALB 链（cn-hongkong intl / cn-shanghai），两池 8 个 IP 全部通过同一证书 + hostname 校验。返回哪一池取决于递归解析器出口在 GSLB 眼中的地理位置，与本机代理无关。
3. 作者"doh.pub 经宿主代理出口 127.0.0.1:7897 拿到另一边缘池"的解释**不完整**：禁用代理后 doh.pub 与 AliDNS JSON 仍返回上海池。但作者结论（非权威冲突、不替换 IP）成立。
4. 作者流程：01:38:34Z / 01:39:32Z 两脚本均记 `any_conflict=true, proceed_allowed=false` → 停于写前 → 01:40:22Z 只读 `dns_variance.json`（6 家解析器，hosts 仍 == before）→ 01:40:52Z apply。未换 IP、未放开 SSRF/TLS、全部留痕。
5. 何种情形才是真冲突（届时应 fail）：指名两解析器任一不含候选 IP；或差异池 IP 对同一 SNI 不能通过证书校验（非同一服务）；或候选 IP TLS 失败。本批三者皆否。

## 4. 发现

**blocking_findings：无。**

**non_blocking_findings：**
- N1 报告 `execution_report.md` L27 "无解析器返回不含 grant IP 的答案 → 无冲突" 与作者自身 `net_preconditions*.json`（doh.pub 无候选 IP）及同文 L31 矛盾；应以 L31 的如实说明为准，L27 为措辞错误。
- N2 作者对 grant 歧义词 "conflicting result" 自行裁决后推进（覆盖自身脚本 `proceed_allowed=false`），未取得 root 裁定。鉴于停于写前、只读补查、零替换、完整留痕且本人实测前置成立，不构成授权实质缺口；建议 root 追认解读（见 §3）。
- N3 作者 `postconditions.json` 记 `only_verified_ip=false`、`resolved_ips` 含 `11:47.238.75.100` —— 为 `grep -n` 行号前缀解析产物；实时文件与 getent 仅一条映射（本人核）。原始后置证据存在内部不一致，冻结前应重生成。
- N4 作者称"容器内缺 python3/IO::Socket::SSL 故未做容器侧 TLS"——镜像内 **curl 与 openssl 均存在**，可做容器侧握手；本人已用 openssl 完成握手级验证（通过）。应用层 HTTP 客户端（CA bundle/verify 配置）与真实 embedding POST 仍未测。
- N5 `restore_hosts.py --dry-run` 会向冻结目录写 `restore_dryrun.json`；冻结后若原样再跑将覆盖证据文件。本人以进程内重定向执行；root 后续若需再跑应同样重定向或跳过。
- N6 `RestartCount=8` 为生命周期计数，非本批重启（StartedAt 不变）；报告"未重启"结论成立但未提及该计数器。
- N7 容器 resolver 当前对 `api.siliconflow.cn` 返回真实 IP（非 fake-IP）；原阻塞具时效性，静态映射现为"与 DNS 一致 + 防 fake-IP 回归"。A 记录 TTL 极低（UDP/容器 1–3 s，DoH JSON 60 s），SLB 池轮换风险真实存在；作者失效症状/恢复说明对开发机可执行。
- N8 `clash-verge` 配置文件 mtime 04:00:51–52Z，晚于作者停写（01:43Z），进程未重启，与应用自身定时 profile 刷新一致；在批窗口之外，不可归于作者。
- N9 5 个 tracked 修改文件（agent/llm.py、api/server.py、prompt/prompts.yml、tools/db_tools.py、tools/ragflow_tools.py）mtime 11-30/12-02，先于本批且不在 62 witness 内；本轮不评。
- N10 `docs/implementation/KB514F/incomplete_flash10/` 为 root 后置归档的 Flash 部分产物（05:20Z），在冻结 20 件之外、未改动任何冻结文件。

## 5. 局限（limitations）

- 容器内应用级 TLS（RAGFlow 自身 HTTP 客户端 CA/verify 配置）与真实 embedding POST 未测；宿主与容器 openssl 握手通过 ≠ embedding 成功。
- 容器根文件系统盘点为 `-xdev`；bind-mount 卷未扫（作者脚本仅含 /etc/hosts 操作与只读命令，未见卷写入）。
- DNS/TLS 结果具时效性（观测 05:3xZ）；resume 首请求前必须重验。
- 9CSV/M19 行集/48 全矩阵按 SHA 复用，未重跑；MC07E 不在本轮范围。
- 上海池 4 个直连 IP 与 doh.pub 走代理 2 个 IP 的差异成因未深究（不影响判定）。

## 6. resume 首请求须落实的验证（须写入新 grant）

1. 发第一个 embedding 请求前：容器 Id/Image/StartedAt 不变；容器内 `/etc/hosts` SHA 仍为 `dcd3d085…`（319 B）；`getent` 仅 `47.238.75.100`。
2. 重跑双源 DNS：`223.5.5.5` 与 `119.29.29.29` UDP 均须含 `47.238.75.100`；任一不含即停、不换 IP。
3. TLS 双侧：宿主 `create_default_context` + 容器内 `openssl s_client -verify_return_error -verify_hostname`（或 `curl --resolve`）对 `47.238.75.100:443` SNI `api.siliconflow.cn`。
4. 只读核 RAGFlow 应用 TLS/SSRF 守卫配置为默认开启（不 dump 私有 env）。
5. 首请求 = 单次有界 embedding（`maximum_normal_publish_calls=1`、`allow_create=false`、复用首 doc、零 DELETE），同时捕获容器日志窗：确认 embedding POST 解析到 `47.238.75.100`（非 198.18.x）并**保留 HTTP status**（上次未保留）。
6. 核 53 doc/chunk 精确绑定、三类非空检索、旧 28/800 不变；journal 旧单条 `publish_start` 先归档再追加。
7. 若出现 stale-IP 症状（向 47.238.75.100 连接错误）：按条件式恢复脚本还原（输出重定向）、凭新 grant 重新规划，禁止无 grant 原地改 IP。

## 7. 产物（全部在 C 写域）

`scripts/verify_freeze.py` · `verify_container.py` · `verify_container2.py` · `verify_dns_tls.py` · `run_restore_dryrun.py` · `rf_public_counts.py` · `verify_container_changes.py` · `write_review.py` · `final_validation.py`；`out/freeze_check.json` · `container_check.json`（inspect 模板引号错误，其余有效）· `container_check2.json` · `dns_tls_check_sample1_tlsparsebug.json`（DNS 有效、TLS 段解析错误）· `dns_tls_check2.json` · `restore_dryrun_wrapper.json` · `rf_public_counts.json` · `container_changes.json` · `final_validation.json`（终验：字段/冻结/身份复核）· `redirect/restore_dryrun.json`；`review.json`（含 35 项 checks 与 43 条 fingerprints）。fingerprints 为纯绝对路径→64hex（冻结件 / 本次网络实测与自有脚本结果），不含 secret，不自引 `review.json`/`review.md`。

**完成停写。** MC07E 未审；待 root 签后另发范围。
