# MC-05 修订复审（MC-05-review-2）— M19 三 BLOCK 修订定点复核

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`（CLOSED25 保留），本轮实际回合 **26**
- 作者会话：`session-5cb03aa6-a334-4544-8668-8f3db16b5a6b`，CLOSED **16**
- 报告：`docs/implementation/MC-05/revision2/execution_report.json`
  SHA256 `39b7eb58e969fe0611d0d62ed770e5c9ca65adc402608b9c2f6385d0e6a160d1`
- 停写清单：`docs/implementation/runtime/MC-05_stopped_manifest_r2.json`
  SHA256 `4a1bd2f375dad461c3d801c950ba56acc234ac698892676a8d7cf0979ae4aae4`——**58 项逐一实算 0 缺漏**
- **判定：pass**。`component_verdicts={"m18_runtime":"pass","m19_plan":"pass"}`；`m18_runtime` 按 SHA 复用（reused=true，首审 `34ada33c…` 及独立验证件 `d392f7db…` 原件保留）；`m19_implemented=false`、`m19_ddl_executed=false`；`local_default_metric_coverage=8/20`、`production_metric_coverage=8/20`、`production_deployment_required=false`、`integration_pending=true`、`local_release_approved=false`、`activation_approved=false` 不变。机器可读版：同目录 `MC-05-review-2.json`（严格唯一键，38 项指纹全实算纯 64 hex）。
- M19 过审后仍须 root 精确绑定实际建设范围才执行；不启动建设/不称已上线。

## 一、BLOCK-1（mention≠complaint 语义）闭合——独立 fixture 实证

我方**独立实现 rules_v2 匹配语义**（读 rules_v2 定义自行编码，非复制作者 sim 代码）12 例受控葡语 fixture：
- **正向/中性不命中**：『produto **bem embalado**…』『ótimo **atendimento**, recomendo』『**frete grátis** e chegou antes do prazo』→ 全部 [] ✓
- **排除生效**：『sem atraso』『produto sem defeito』『embalado sem problemas』→ 不命中 ✓
- **投诉命中**：『embalagem veio **rasgada**』→ embalagem+produto_defeituoso 双标签；『veio **quebrado**』；『ainda **não recebi**』→ atraso（显式例外信号）；『não funciona』→ produto_defeituoso ✓
- **混合两例**：『embalagem veio rasgada, mas chegou **sem atraso**』→ embalagem 命中 + atraso 被排除（**同文褒贬不全局抹掉另一真实投诉**）；『**frete caro** e o produto veio **com defeito**』→ frete_envio+produto_defeituoso 双命中 ✓
- score_policy=评分不作资格过滤（不缩总体）；mention 诊断层按原 SHA 保留不冒充 complaint。
- 证据：[independent_semantics_recount.json](Temp/mc_review/MC-05/review2/independent_semantics_recount.json)（脚本 `b47a2594…`/结果 `84e3f37f…`）

## 二、BLOCK-2（构建协议）闭合

每 build 不可变新表+命名公式；行级来源列（rules_sha/run/upstream DV+manifest）；状态机 BUILDING/IMPORTED/VERIFIED/READY/UNKNOWN/FAILED（**先核查再 READY**，表可见≠manifest 生效）；stale-key 反例消解（不再靠 UNIQUE KEY 同键覆盖假称删除旧行）；DOC-CLAIMED 原子性边界与 UNTESTED 清单如实；完整 CLI 参数无省略号；精确回退仅限自有派生物；协议模拟 6/6 在档。

## 三、BLOCK-3（canonical SQL 形状）闭合

`m19_canonical_sql_plan.sql`（`9ab10458…`，8,257 字节）四形状实读核查：r_elig 七重过滤（score_valid+TRIM 正文+review_creation_date [start,end) 等）、facts t 同 source/run/rules/parent/valid、COUNT(DISTINCT review_key) 主题分子/已分类分母、coverage 分母 r 侧全部资格不被 join 缩、**无 40968 硬编码**、month 形状在档；sqlite 同构模拟（份额 a=100%/b=50%/和=150%、coverage=2/3）与状态机模拟在档；future 派生表未建未执行（如实分列静态 SQL/受控 fixture/真实试算）。

## 四、complaint 试算独立复算（我方规则匹配实现）

eligible=**40,968** ✓；complaint labelled=**5,079** ✓（我方逐条匹配复现）；pairs=5,391；**June 分母=1,428（M20 primary）✓、June 分子=139** ✓（非全窗 40,968/非 3,440）；逐主题计数在档。rules_v2 sha256 绑定；来源枚举演进经 root 决定（`6a14f22d…`）绑定采纳；mention 诊断层（40968/8783/9652）按原 SHA 保留不冒充。

## 五、M18 复用与零演进

67 清单全部现字节保持（engine/catalog/cli/四版 catalog/全部旧 tests 无演进）；本轮 unittest 全家 67/67 OK（引用性回归不计新覆盖）；M18 全部通过证据按 SHA 复用（首审 `34ada33c…` + `d392f7db…`）。

## 局限

- rules_v2 require 短语精确子串无词形还原（『mal acondicionada』『frete estava caro』等形态不命中，我方 fixture 两例实测）——已在 rules limitations 申报，属未来语料迭代非本批缺陷。
- M19 过审后仍须 root 精确绑定实际建设范围才执行；试算数为当前固定 DV 只读快照。
- 本审批不含生产部署/DNS 韧性/DV-04 hold 处置；未开始其它新批次。
- 写入仅 `docs/implementation/reviews/MC-05-review-2.{json,md}` 与 `Temp/mc_review/MC-05/review2/**`；旧 review1/supplement 目录与全部历史工件原字节保持。
- 本轮零写库零 DDL/DML；实库仅显式候选库 SELECT；无凭据/原评论输出（fixture 全合成）。

**verdict=pass（component_verdicts 均 pass），STOP WRITING，CLOSED** —— 待 root 实算指纹签收；签收后按 root 精确授权推进 M19 建设批/后续。
