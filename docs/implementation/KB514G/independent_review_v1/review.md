# KB514G 独立审查 review-1 —— resume 真实发布（53 条知识 → RAGFlow dataset）

- stage `KB514G` · review_id `KB514G-review-1` · **verdict: `pass`**
- reviewer_session `session-5acea025-f364-45a7-a811-3fa812d4afc4`（真实独立原生 Pro 替补；同一会话 CLOSED1 后 actual_turn `2`）· native_tier `pro` · yijing/glm-5.4 · 身份文件 `reviewer_identity_turn2.json` 只读，SHA256 `bd7508e9afdb9b62ad131982de1eb52882acad8806b0c2fe5fa59b20bc6da78f`（投递前已建，未等待）
- producer_session `session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869` · producer_actual_turn `10`（已 CLOSED 停写，与本人不同）
- report_sha256 `e6b19d0abbed018e623098e26c658810dba12b059903e0f0974a9f82d5d96f69` · stopped_manifest_sha256 `f62fe6d4619fb5f6916a7f3a97716839bb31daea5c16fd63340aab186902e22a` · grant_sha256 `8ea2fb0b81f4a76346d0e85ad1c82ee20c4452f3102b2a0f747960ca874469d5`
- 观测 2026-12-15T06:17Z–06:33Z；写域仅 `C:\...\kb514g_pro_review_v1\**`；E 盘零写入；RF 仅 GET（55 次）与 **恰好 6 次 `/retrieval` POST**（传输层守卫：非检索 POST/PUT/PATCH/DELETE 一律抛错）；无 publish/rollback/DB/ACL/profile/源码/hosts/网络/代理/服务/真实会话/默认激活/git 改动；凭据仅经既有有界工厂内存使用，未输出/复制/哈希。

## 1. 结论（按事实）

| 字段 | 值 | 依据 |
|---|---|---|
| **publication_approved** | **true** | 单次 `publish(allow_create=False)` status=published seq=1；53/53 条目与 immutable candidate 逐字节核合；promoted/current/gate/journal 绑定链全通 |
| **kb_published** | **true** | dataset `92dbbfeae0744c30a1b65faed1b192e6` 实测 53 doc/53 chunk（独立 GET） |
| **real_embedding** | **true** | 53 次 add_chunks 全 HTTP 200/JSON 0（每次 687–1188 ms，与同步 embedding 往返一致）+ 本人纯向量检索（关键词权重 0）命中语义正确条目（向量相似度 0.75–0.82）。**无上游 success 日志，不声称看到 embedding POST IP** |
| **real_retrieval** | **true** | 本人 6 题（产品混合 3/3 + 纯向量 3/3）全部 expected entry 在有效返回集、header/doc/sha/provenance 全过；作者 8 题集合命中 8/8 |
| default_chat20_implemented | false | — |
| local_default_metric_coverage | `8/20` | promoted manifest `default_chat20="8/20"` |
| local_release_approved | false | — |
| full_project_complete | false | MC 接线仍在修；默认组合联调需 root 另签 |
| default_activation | false | grant `allow_live_conversation_or_default_activation=false`；gate reason=publish，非 default |

成功仅表示 **此 namespace（kb514 seq1 / manifest 83ec4d1f…）** 可被后续默认组合消费；旧 index800 不是新全量。

## 2. 独立核验（32 项 checks 全 pass；明细见 `review.json` / `out/*.json`）

**冻结与绑定（C03–C14）**：3 件指名 SHA 全中；stopped_manifest 24/24；immutable 85/85 且与 grant witness 集逐项相同（含 KB514F_root_adoption `5db60a59…`、source_before manifest `430693bd…`、journal 归档 `4d89…`）；evidence_manifest 24/24 条 SHA+bytes、报告 evidence_files 10/10。
**journal（C08）**：归档 154 B SHA `4d89ad18…` == `historical_live_file_substitutions.old_sha256` == archive_sha == grant `required_journal_prefix_sha256`；当前 journal 17083 B（SHA `a959…`，与 manifest 同）**前 154 字节逐字节等于归档**、首行字节相等；4 行 = `publish_start@01:10:22Z（旧失败）` / `publish_start@05:57:01Z` / `remote_done@05:58:00Z` / `activated@05:58:00Z`，seq 全为 1（旧次未完成，追加语义正确）。
**候选/晋升/指针（C09–C14）**：candidate manifest `aa057a63…` released=false / dataset_id=null / publish_ready=true，等于 grant witness；promoted `83ec4d1f…` == `releases/0001__83ec4d1f.*` == gate.bound_manifest_sha256 == current.manifest_sha256，released=true、dataset `92dbbfea…`、seq 1、approval `root-approval-KB514C-aa057a638ecd0f3b`、promoted_from=candidate、promoted_at 05:58:00Z；promoted entries/chunks 字节 == immutable candidate（`04c88a91…`/`39f86ecf…`，53/53）；current released/open/seq1/entry_count 53/rolled_back null，bindings 53 条 doc/chunk/name 全唯一且 entry 集合 == manifest；approval 文件 manifest_sha256 == candidate。
**发布证据（C15–C19）**：真实出站只读 obs 269 条 = GET 164 + POST 105；POST 105 = 52 文档上传 + 53 add_chunks（53 个不同 doc），0 dataset create，0 其它，全 200/JSON 0，0 异常（unknown 未发生），记录仅 method/path/status/json_code/ms（无 headers/body）。obs 起止 05:57:01Z–05:58:00Z（59.03 s）与 journal/gate 时刻吻合。`docker logs` 窗口 0 行；容器内 `ragflow_standalone.log` 在发布窗（13:56–13:58 本地）亦 0 行——当日唯一 `add chunk failed` 为 09:xx 本地（01:10Z 旧失败）。
**独立 RF 实测（C20–C22）**：7 dataset；target 53/53、name/id 唯一一致；旧 KB 28/28；M4 800/800；53 doc 列表 == bindings；**53/53 条目全项核合**：每 doc 恰 1 chunk、chunk_id == binding、产品 header（entry_id/ktype/kb_version/content_sha256）、body sha == content_sha256、body == entry body、**完整 content == immutable candidate chunk**；metric 21 / schema 27 / method 5；55 GET / 0 POST。
**产品读链（C23–C24）**：`load_bundle` 53 条；`authoritative_tuple` dw `commerce_dw_cand_g514423729791`（dv `514423729791a8eb…`、parent `bba39105…`）/ kb seq1 `83ec4d1f…` / index `b80e9cc0…` dataset `162c16d3…`；`verify_pin_strong` 正例通过；**7 个负例 pin 全部拒绝**（PIN_KB/DW/INDEX/NAMESPACE 各码）；promoted manifest 自称 dw514_parent/index_reference == 权威；KB dataset ≠ index dataset。
**真实检索（C25–C27，恰好 6 次 POST）**：

| 题 | 模式 | 类型 | 问题（节选） | expected entry | 名次 | 相似度 |
|---|---|---|---|---|---|---|
| P1 | 产品混合(0.3) | metric | M13 配送超时率 m13_delivery_late_rate_naturaldays 自然日… | metric:expansion:m13_delivery_late_rate_naturaldays | **1** | 0.429 |
| P2 | 产品混合 | schema | 候选 514 表 dws_sales_monthly_v1 月度销售汇总… | schema:dwd514:dws_sales_monthly_v1 | **1** | 0.380 |
| P3 | 产品混合 | method | 全量候选 vs 已索引候选分母纪律 candidate_indexed_scope… | method:kb514:candidate_indexed_scope | **1** | 0.413 |
| V1 | **纯向量(1.0)** | metric | 订单从下单到送到客户手上平均要花多少天？ | metric:expansion:m12_avg_delivery_duration | **1** | vec 0.807 / term 0.03 |
| V2 | 纯向量 | schema | 按月统计的物流超时订单数、基准订单数和超时率原始值的汇总表 | schema:dwd514:dws_logistics_monthly_v1 | 2 | vec 0.772（top1=legacy_d07_endpoint_mapping，其正文即述 dws_logistics_monthly 替代关系） |
| V3 | 纯向量 | method | 差评率的分母有哪几种口径？全状态订单和合格交付订单怎么区分？ | method:kb514:m16_cohort_caliber | **1** | vec 0.824 |

每条返回均核：doc ∈ 该类型 bindings、header entry == binding entry、kb_version、content_sha256、sha(body)、body == entry body、ktype；产品题另核 provenance（seq1/dataset/kb_version/manifest/index_reference/dw514_parent == 权威元组，index dataset ≠ KB dataset）。目标全在作者 8 题之外；未借旧 KB/SQL。本人分母 6：集合命中 6/6，top-1 5/6；三类各有产品题与纯向量题各 1 通过，无空命中、无错来源。
**网络复验（C28）**：容器 `/etc/hosts` 仍 `dcd3d085…`；Id/Image/StartedAt 不变；getent → `47.238.75.100`；AliDNS 223.5.5.5 / DNSPod 119.29.29.29 均含候选 IP（CNAME → cn-hongkong ALB）；宿主 TLS 与容器 openssl 握手均通过。

## 3. 发现

**blocking_findings：无。**

**non_blocking_findings：**
- N1 作者 obs 观察器仅包装 get/post/delete，客户端另有 put/patch 未包装；经代码检视 `services/` 零 `.put(`/`.patch(` 调用点，覆盖完整属"代码推断"而非观测；建议后续观察器包装全部 5 个方法。
- N2 作者原始 `retrieval_results.json` 在其严格 top-1+术语判据下为 `all_pass=false`/`each_type_at_least_one=false`（schema 0/2）；报告如实并列两种判据（集合命中 8/8、strict 6/8）。本人独立：产品 3/3 top-1；纯向量 2/3 top-1（V2 第 2，落后于语义相关的 D07 映射条目）。
- N3 作者"真实向量检索"用的是产品混合权重 0.3 且问题内嵌精确 code（关键词主导），单独不足以证明 embedding；本轮纯向量探针补齐该缺口。
- N4 promoted manifest 保留候选期自述 `actual_published=false`、`real_retrieval_verified=false`（同时 released=true）——陈旧标志；**不得原地改**（会改变已绑定 SHA），应在下一 manifest 版本处理。
- N5 发布成功无上游日志：应用日志不记每条成功；证据链为 add_chunks 200/JSON 0 + 延迟形态 + 纯向量检索质量；未观察到亦不声称 embedding POST IP。
- N6 journal 两条 seq=1 `publish_start`（旧失败 + 新）属追加语义正确结果；消费方读 journal 须容忍重复 seq 的 publish_start。
- N7 metric 条目正文含候选期语句"检索/发布未执行。"，发布后已过时；属 immutable 内容，留待下一候选修订。
- N8 作者容器 curl 探针 `http_code=404 ssl_verify_result=0`：TLS 已验，404 为 API 根路径预期响应，无问题。

## 4. 局限
- 无上游 embedding success 日志；embedding 为间接证据（200/JSON 0 + 延迟 + 纯向量质量）。
- 检索验收为 6 题（本人）+ 8 题（作者）小样本，**不是**正式 M7 Recall@K/准确率。
- 仅检索本 KB dataset，未对照旧 KB/SQL（按授权）。
- 48/9CSV/M19/20 numeric 按 SHA 复用未重跑；恢复/切换 mock 与固定源字节按 SHA 复用，本轮未做真实故障注入/rollback/publish。
- MC14 线程/DW pin/coverage 修复与 2 个 metric verifier/test 变更不属本 grant 输入，未评；默认组合联调需 root 另签。

## 5. 默认组合联调前须落实
1. 以 `verify_pin_strong`（非仅 manifest sha）校验 DW+KB+index 全元组后再消费；重验 current/gate/journal 字节（`4dfe…`/`73de…`/`a959…`）与 promoted `83ec4d1f…`。
2. 消费方处理 journal 重复 seq=1 的 publish_start；仅以 `activated` 行与 current.json 为准。
3. 默认入口激活须另签 grant（本 grant 禁止 live conversation/default activation）。
4. 保留容器 hosts 映射（`dcd3…`）供后续 re-publish；容器 recreate 会丢失。
5. 陈旧标志（N4）与过时语句（N7）在下一候选/manifest 版本修正，不原地改。

## 6. 产物（仅 C 写域）
`scripts/`：verify_freeze.py · analyze_obs.py · list_entries.py · inspect_probe_targets.py · schema_columns.py · verify_rf_measure.py · retrieval_probe.py · product_chain.py · network_logwindow.py · dns_applog.py · applog_format.py · write_review.py；`out/`：freeze_check.json · obs_analysis.json · entries_list.json · rf_measure.json · retrieval_probe.json · product_chain.json · network_logwindow.json（其 named_udp 段因解析器 bug 无效，以 dns_applog.json 为准）· dns_applog.json · applog_format.json；`review.json`（32 项 checks + fingerprints）。fingerprints 为真实绝对路径→64hex（冻结件 / 完整发布输出关键件 / 自有脚本与结果 / review.md），无 secret，不自引 JSON。

**完成停写。** 待 root 核原生身份/bytes 签收后方可默认组合联调。
