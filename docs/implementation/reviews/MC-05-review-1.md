# MC-05 独立审批（MC-05-review-1）— M18 运行时 + M19 建设方案

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`（CLOSED24 保留），本轮实际回合 **25**
- 作者会话：`session-5cb03aa6-a334-4544-8668-8f3db16b5a6b`，CLOSED **15**
- 报告：`docs/implementation/MC-05/execution_report.json`
  SHA256 `2cb3cffb5ec82fe32ca93eb83899ccb8120fc50b005e1d98b3f2b236d9daa600`
- 停写清单：`docs/implementation/runtime/MC-05_stopped_manifest.json`
  SHA256 `331ff02965031926ebc24eb065d229f06a13a8b537f7c1643d8d114c4f282f29`——**42 项逐一实算 0 缺漏**
- **总体判定：fail**（component_verdicts：**m18_runtime=pass / m19_plan=fail**）。`local_default_metric_coverage=8/20`、`legacy production_metric_coverage=8/20`、`production_deployment_required=false`、`integration_pending=true`、`local_release_approved=false`、`activation_approved=false` 不变；`m19_implemented=false`、`m19_ddl_executed=false`。机器可读版：同目录 `MC-05-review-1.json`（严格唯一键，35 项指纹全实算纯 64 hex）。
- M18 数值 pass 证据可复用——修订仅补 m19_plan 受影响部分；不因 M19 未执行本身 fail（本批只要求方案），但方案不可执行/语义不符 → fail。未通过不授权 DDL 或下一批；不换人绕过。

## 一、M18 v4 候选运行时——pass（独立实测 17/17）

经真实接口直调（先读实码 `_build_payment_share_sql(grouping, params)` 与 `_share_row` 装配）：
- **full delivered**：4 类型全行（scalar 多行保留，`rows[:1]` 对 M18 显式豁免）；分母 **15,422,461.77**==我方 M05 同口径 SQL 交叉；Σ分子==分母（Decimal 精确）；占比和≈1（≤1e-24）；credit_card 12,101,094.88/boleto 2,769,932.58/voucher 343,013.19/debit_card 208,421.12 逐类 Decimal 相符。
- **full all_status**：5 类型、分母 **16,008,872.12**；**not_defined 3 行 0 金额仅在 all_status 总体**（我方独立 COUNT 实测 3 行/0.00；delivered 总体 4 行无该类型）——两总体分别核验不混。
- **June**：分母==M05 同窗同口径；**month**（2016-01~2019-01）：每月占比和≈1、分母未按 payment_type partition、跨月重聚合 Σ==15,422,461.77。
- **空窗**：rows=[] + empty_window_no_rows=true（不返回伪 100%/伪 0）。
- 每调用完整 rows/provenance（physical_db/full DV/catalog/manifest/upstream SHA）即时落盘；**Decimal 不预舍入**（value 全精度 fraction）。
- **负向**：6 engine 层 case（v3 请求 M18/非法 scope 'all'/跨指标参数/维度 category/注入日期/payment_type 展示筛选参数）+spoofed identity（先建自有 fixture 后传 Path）——全部拒绝且 **factory=0**；未知 profile/未知 metric 由 CLI/argparse 层拒绝（作者 attempt 在档），分列记录不混计。
- 单测 M18 批 13/13 OK；u3 保护链 root verify_mc05.py 绑定。
- 证据：[independent_m18_verify.json](Temp/mc_review/MC-05/review1/independent_m18_verify.json)（脚本 `0ee82d98…`/结果 `d392f7db…`）

## 二、M19 建设方案——fail（3 项阻断，方案/语义层）

数值层独立复算**全符**（我方 Python 规则匹配实现，读 trial 内 rules 定义）：资格 **40,968** ✓、labelled DISTINCT review_key **8,783** ✓、主题行合计 **9,652** ✓、逐主题计数全符（atraso 3,896/frete 1,466/embalagem 1,346/defeituoso 892/pagamento 334/anuncio 663/produto_errado 326/atendimento 729）——数仅为规则输出，不称人工金标/准确率。证据：[independent_m19_recount.json](Temp/mc_review/MC-05/review1/independent_m19_recount.json)

### MC-05-BLOCK-1：规则语义=主题提及而非投诉（mention≠complaint 未分列）
- 受控葡语正向合成样本 3 例（『produto **bem embalado**…』『ótimo **atendimento**, recomendo』『**frete grátis**…』）**全部被规则命中为投诉主题**（embalagem/atendimento_sac/frete_envio）；规则为裸子串匹配（embalag/atendimento/frete…），无否定/语境/排除/正向白名单，无脱敏真实样例佐证『投诉』语义。
- 指标名=投诉主题占比，而规则产出=主题提及——直接建表算 share 属语义偷换。
- **退修**：mention/complaint 两级分列（complaint 需排除策略或与低评分交叉的显式声明——**不得擅自把全部总体改成低评分偷换 M19 合同**）；或更名主题提及占比并声明边界；补脱敏真实样例证据；重新提交方案审批。

### MC-05-BLOCK-2：构建协议不可检验（跨 run 残留 + 表级绑定缺失）
- 『无部分提交窗口（表级原子导入）』宣称但**导入/事务方式未实际选定**；UNIQUE KEY(review_key,theme,source) 只保证同键覆盖——**规则变更后不再命中的旧 valid 行会残留**（新 run 与旧规则行混杂），『或以 valid=0 停用』无具体协议。
- 表列仅 build_run_id，**缺 rules_sha/rules_version/upstream DV 绑定列**；表可覆盖/同名多 build 时无法从数据本身证明来源/规则/构建版本——journal 不能替代行级绑定。
- **退修**：选定实际导入方式；同一 rules sha 幂等、规则变更后全量替换或显式停用旧行的可检验协议；表增加 rules_sha/rules_version/upstream DV 列（或每 build 不可变命名空间+staging/journal+单次原子导入+验证后 manifest 发布）；删除无依据的原子性宣称。

### MC-05-BLOCK-3：future share SQL 形状与 join 契约不一致
- plan 的 share SQL 直接 FROM t 且分母=全表 DISTINCT review_key：**未实施 r 侧文本资格联接（M20 primary 40,968）/提交日时间窗/每月分母**，与 join_contract 叙述（分母回 r 侧）不一致；June 覆盖率不能用全窗 40,968 硬当分母。
- **退修**：给出真实可编译完整主 SQL 形状——r（M20 primary 资格+提交日窗口）JOIN t（source/valid 过滤），share 分母=有效已分类 DISTINCT review_key（同 source/run/window），coverage 分母=r 侧按月分列。

## 三、方案已成立部分（记录）

独立派生命名空间（不混入已冻结 manifest）方向正确；DDL 未执行如实标注；review_key varchar(64) 与实 schema 相符、UNIQUE KEY 参数有依据；禁用 review_id 去重正确；human_gold 严格分列；模块/命令标 planned 未运行不虚报；回退仅限自有派生物；三道审批门结构合理。

## 局限

- 总体 fail 仅因 m19_plan 三项阻断；M18 运行时 pass 证据完整可复用（修订仅补受影响部分）。
- 本轮零 DDL/DML；M19 建设未执行；未通过不授权 DDL 或下一批；不换人绕过。
- 本机默认入口 20/20、真实检索、M6/M7 与版本恢复仍须完成；integration_pending=true、local_release_approved=false、activation_approved=false；DV-04 release hold 不变。
- 实库仅显式限定候选库只读；葡语正向样本为受控合成；无凭据/原评论全文输出（仅脱敏必要审查）。
- 写入仅 `docs/implementation/reviews/MC-05-review-1.{json,md}` 与 `Temp/mc_review/MC-05/review1/**`；JSON 程序生成、严格无重复键、35 项指纹全实算纯 64 hex。

**verdict=fail（m19_plan 3 阻断；m18_runtime=pass），STOP WRITING，CLOSED** —— 交作者按三阻断修订 M19 方案后复审；root 最终采纳前不推进下一批。
