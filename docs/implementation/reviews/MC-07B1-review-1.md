# MC-07B1 首次独立审（MC-07B1-review-1）— verdict **fail**（root 送审前两项坐实；数值/负向独立成立）

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`（CLOSED35 保留），本轮实际回合 **36**
- 作者会话：`session-5cb03aa6-a334-4544-8668-8f3db16b5a6b`，CLOSED **27**
- 报告：`docs/implementation/MC-07B1/execution_report.json`
  SHA256 `e25961a5ae317042bb4f9ddfff8443fe4cc5d7e4658d7ca12ac49610d851e5ce`
- 停写清单：`docs/implementation/runtime/MC-07B1_stopped_manifest.json`
  SHA256 `6526233720eee71c46803a839ebaba4ad39ebd5cda9607e65ece79061dde7fd4`——**14 项逐一实算 0 缺漏**
- scope：`c292506d…ff53`（唯一源=新 m19_query.py+test_m19_query.py）；binding：`67078697…5b32`
- **判定：fail（2 项阻断，root 送审前发现由我独立复验坐实）**。`m19_query_implemented=true`（作者交付且数值/负向经我方独立验证成立）、`candidate_metrics_if_adopted=12`（若 pass）、`local_default_metric_coverage=8/20`、`local_release_approved=false`、`production_deployment_required=false`、`full_project_complete=false`。机器可读版：同目录 `MC-07B1-review-1.json`（严格唯一键；指纹键为真实相对路径、26 项值全实算纯 64 hex）。

## 一、产品实现——数值/守卫/负向独立成立（不豁免两阻断）

- **独立事实复核**（非抄作者 JSON）：8 主题 3279/1196/344/149/114/42/199/68 ✓、classified 5,079 ✓、eligible 40,968 ✓、June 139/1,428/147 ✓、行级绑定 distinct=1（rules_sha 2127d8d5…/source rules_v2/run 0b5eedc0ffee）✓。
- **产品 query 四形状真实调用**：full share 8 主题精确（分母 distinct=['5079']）；full coverage 5,079/40,968=0.123974…；June 139/1,428=0.097339…；**跨月 2017-05/06/07 各月独立分母**（169/1536、139/1428、140/1504——非全窗分母）+右开边界；空窗 coverage NULL；theme 过滤不缩分母（149/5079）；provenance 完整（binding_sha 67078697…/rules/run/父 DV/manifest/READY/sql+sha/lineage 双守卫/empty_conventions/**非 gold+未命中≠无投诉+不归一化不饼图声明**）；签名 `query_m19(measure,start,end,group,theme,source,connect_fn)` 实读。
- **负向 8 case**：全部具体错误码拒绝（measure/group/calendar/window/source_unavailable×2/theme/注入）且 **factory_calls_total=0**（连接前）。
- 证据：[independent_verify.json](Temp/mc_review/MC-07B1/review1/independent_verify.json)（脚本 `32de9737…`/结果 `269b3546…`）

## 二、阻断 1（MC-07B1-BLOCK-1：ROOT-TEST-SCOPE 坐实）

`TestBindingGuards`（tests/commerce_metric_expansion/test_m19_query.py）源码实核：**直接 write_bytes 生产 `config/metrics/m19_complaint_rules_v2.json` 后 tearDown 恢复**——超出两新文件权限边界；当前规则 SHA 已恢复（2127d8d5…）但期间请求影响不明；未来 discovery 会再次污染受保护规则。作者 17/17 自报保留原件（按 root 指示禁止直接重跑）。
**修复要求**：改为自身隔离副本或受控 patch（临时目录/mock），绝不写生产 config；保留原版本与自报历史；修复后新测试版本重审。

## 三、阻断 2（MC-07B1-BLOCK-2：ROOT-JOURNAL-EXACT 坐实）

`_verify_chain` journal 延伸核验源码实读：**逐行前缀哈希==journal_sha256_at_adoption 即接受**。我方合成隔离副本探针（scratch 在我 review1 目录，**真实 canonical journal 未触碰**）：adoption 前缀命中后追加 TAMPERED_INJECTION 行——**前缀仍命中（prefix_matched_in_tampered_file=true）而全文 sha != adopted sha**——任意后缀被接受，违反 root binding 精确哈希要求；本批未授权 journal 延伸兼容。
**修复要求**：改为 journal 全文精确 sha256==journal_sha256_at_adoption；如需延伸兼容须 root 显式授权并定义可检验协议（如逐行链式 hash）——默认拒绝延伸。作者修后以新查询版本重审。
证据：[journal_prefix_probe.json](Temp/mc_review/MC-07B1/review1/journal_prefix_probe.json)（脚本 `c7d52609…`/结果 `76fa0ca5…`）

## 局限

- 本 fail 不签：默认 20/20、KB 兼容已批准、engine/bridge 接线（范围外）；`m19_query_implemented=true` 仅指实现交付且数值/负向独立成立——**采纳待两阻断修复+重审**；实际 adopted 仍 11。
- 未跑旧 32/67/48；已签事实不复算全部 5391 行集（聚合+行级绑定核）；旧源指纹按签名复用。
- 实库仅 SELECT/SHOW 目标派生表与父候选；零 DDL/DML/execute/服务/KB 发布/写 READY 或 canonical 目录/git；探针全合成隔离副本（真实 canonical journal/READY 未触碰）。
- 无凭据/原评论输出（仅聚合+provenance）。
- 写入仅 `docs/implementation/reviews/MC-07B1-review-1.{json,md}` 与 `Temp/mc_review/MC-07B1/review1/**`；JSON 程序生成、严格无重复键、指纹键为真实相对路径、值全实算纯 64 hex。

**verdict=fail，STOP WRITING，CLOSED** —— 交原作者定点修两阻断（不代作者改产品）；修复后由我重审（数值/负向证据按本轮 SHA 复用）；root 采纳前 candidate 仍 11。
