# MC-04 独立审批（MC-04-review-1）— 候选 v3 的 M12/M14/M17/M20

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`（CLOSED22 保留），本轮实际回合 **23**
- 作者会话：`session-5cb03aa6-a334-4544-8668-8f3db16b5a6b`，CLOSED **13**
- 报告：`docs/implementation/MC-04/execution_report.json`
  SHA256 `8ede1eea6451fc651ac7536bf63abadc09c293034c92ff5b9d723a48f8f00e06`
- 停写清单：`docs/implementation/runtime/MC-04_stopped_manifest.json`
  SHA256 `c4af1d3f25b7b07af0282abc43841f82e96bacda6484ec65bb3e3c939ffb4a89`——**67 项逐一实算 0 缺漏**
- **判定：pass（本批候选实现）**。`local_default_metric_coverage=8/20`、`legacy production_metric_coverage=8/20`、`production_deployment_required=false`、`integration_pending=true`、`local_release_approved=false`、`activation_approved=false`——不称本机 18/20 或全项目完成；不覆盖生产部署/DNS 长期韧性。
- `candidate_metrics_implemented=["m12_avg_delivery_duration","m14_ontime_delivery_rate","m17_review_record_bad_rate","m20_review_comment_coverage"]`（逐项独立真实库调用验证）。

## 一、独立最小正向集（真实 API 直调，11 次，provenance 全=cand_g514423…+full DV）

- **M12**：ts=12.5582170980…/natural=12.4968487612…，n 均 **96,470**（同总体；宽总体 12.497336…/96,476 未混入）；June ts 在档；空窗 value=NULL/n=0（合同空集→NULL）。
- **M14**：**89,936/96,470**，value==1−6534/96470（与 M13 同分母互补实测）；月划分 Σ 分子=89,936（加性）。
- **M17**：full **14,575/99,224**（新真值）、June **452/3,440**（提交日语义）。
- **M20**：body **40,968/99,224**、any **42,697/99,224**、June body **1,428/3,440**；空窗 NULL；与 DS02 资格(42,687)/索引(800)/M19 分类三重分列保持。
- 旧指标真实 smoke 仅 1 次（M03 June=3,489 ✓）；A14 重编译逐字节相等 14/14（SQL 双 hash/params/窗口/full DV 持久化）；B 既有签收 SQL 编译不变。

## 二、root 两个预读疑点——独立核算结论（均确认，非阻断列缺陷）

1. **M12 月加权差成因（作者归因有误）**：精确整数总秒=**104,672,839,978**（n=96,470，总量精确）；精确均值=12.558217098051975，engine scalar 差≈5.2e-16（仅双精度表示限）→ scalar 值可信。**engine total_days 返回固定 4 位小数**（1,211,491.2034 vs 精确 1,211,491.203449074…，截断 4.9e-5 天）→ 月加权差 1.19e-8 = **Doris DECIMAL 除法固定 scale 截断的月累计**，非作者所称『双精度累计舍入』。最小修复：total 改返回整数总秒（SUM 不除）或显式高精度表达式；报告成因表述更正。
2. **provenance 标记不真实**：M12 空窗实际 value=NULL（不 coalesce），provenance 却输出 `empty_set_coalesced_per_contract=true`——业务数值不受影响（合同本即 NULL），但为虚假元数据。最小修复：标记按合同与实际行为输出（M12=false 或改命名；ratio 类空集才 true）。

两项均列为非阻断（MC-04-NB-1/NB-2）并附最小修复；不抹掉实际通过的业务数值。

## 三、负向与边界

- **9/9 独立负向全拒且 factory 调用=0**（case 数与 factory 计数分列）：v1/v2 请求 C×2、未知 profile v4、M12 非法单位 hours、M14 状态变体、未实现维度 category、注入/目标库、非法日历、spoofed warehouse 身份（自有目录 fixture，预连接拒绝）——新增 profile/参数安全全部实测。
- v1/v2 catalog、A/B 测试字节保持；受保护 645/旧入口/注册表/Planner/API 零触碰；作者 3 attempt 保留（重跑如实披露）。
- 单测 C 16/16 OK；u3 保护链由 root verify_mc04.py 绑定。

## 局限

- 本审批仅覆盖候选 v3 四指标运行时工件；本机默认入口 20/20、真实检索、版本组合与回退仍必做；生产部署/DNS 长期韧性非本机版本前置；DV-04 RB-1/RB-2 hold 不变。
- 未重跑 53/48/MC-01 全探针/旧 A28+BB28 数值（SHA 引用）；实库仅显式候选库 SELECT；无凭据/原评论输出；未改他人文件。
- 写入仅 `docs/implementation/reviews/MC-04-review-1.{json,md}` 与 `Temp/mc_review/MC-04/review1/**`；JSON 程序生成、严格无重复键、29 项指纹全实算纯 64 hex。

**verdict=pass，STOP WRITING，CLOSED** —— 待 root 实算指纹签收；MC-04-NB-1/NB-2 最小修复随下批或整合前闭合；签收前不推进后续批次。
