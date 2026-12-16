# D07 独立 expected oracle（brief）

- 性质：**仅独立源 oracle 计算**——纯 stdlib 从 D03 已批 9 类 CSV 直接计算，未导入/调用 D07 实现/模板/SQL 生成器，未连 DB；**不自批 D07、不宣称链路完成**。G2/D06：`runtime/sequential_status.json` `approved_stages` 含 D06（root 放行），current_stage=D07 dispatching（executor session-d51472b8…）。
- 交付：`source_oracles.py`（可重跑：`python -X utf8 source_oracles.py`）、`oracles.json`（16 cases + 交叉核对）、本 brief。所有权目录：`Temp/codex-collection-workflow/D07_independent_oracles/`。

## 实际运行与验证
- 命令：`python -X utf8 source_oracles.py`（仓库根默认 `E:\python\code\MultiAgent`；started 03:28 后、finished 2026-12-04T03:31:59+08:00）。
- 结果：`source9_ok=true`（9 源 sha256 与 `data/manifests/table_manifests.json` 全 match）；**`crosscheck_diff_count=0`**——独立源计算与 D04 批准 oracle（v1_mysql_results / v1_source_independent / v1_source_m10 / m10_policy_v2 key_rows / monthly_coverage_status / UNKNOWN 170,726.63）逐项一致。
- 精度：金额分（0.01）；mom/rate/avg 4dp；share 6dp；quantize ROUND_HALF_UP（已在 JSON metadata 声明）。

## 16 个 case（键/精度/期望字段见 oracles.json `cases`）
1. `C01/C02` 2018-06/07 销售额 856077.86 / 867953.46、有效订单 6099/6159、月 AOV 140.36/140.92、M10 −0.1243/0.0139、coverage full_in_sample（max_day 30/30、31/31）。**仅样本内可比观察月对，非企业同期全量**。
2. `C03` 2018-08 金额 838576.64 保留、M10=NULL、`cur_tail_coverage_unverified`（max_day 29<31）。
3. `C04` 2016-09 首有效月（134.97/1 单）无前月分母 → M10 NULL `missing_prev_month`。
4. `C05` **真实无有效销售月 2016-11**（源内 delivered=0，月行不存在）+ 2016-12 M10 NULL `missing_prev_month`——不虚构数据。
5. `C06` 2016-10 sparse/tail（265 单、max_day 10<31）→ 不可比 `prev_sparse_below_threshold` 用于其后相邻对。
6. `C07` 全量标量 M01=13,221,498.11 / M02=96,478 / M04=137.04（delivered+has_valid_items；不含运费）。
7. `C08` M13 6534/96470=0.0677，排除 8（签收缺失）/0（预计缺失）/0（时间异常）/0（不可解析）。
8. `C09` M15 4.0864 @98,673 单代表（NULL-last→answer DESC→review_key[0 基序号] DESC）。
9. `C10` x01 4.0864 @99,224 全评价行 / 98,673 去重订单——与 M15 计数粒度分列。
10. `C11/C12` 2018-06/07 逐 (ym,category)：65/67 类（含 UNKNOWN 2,387.13/4,612.00），share 6dp。
11. `C13` 全期 UNKNOWN=170,726.63；未译 PT 两类 `pc_gamer`/`portateis_cozinha_e_preparadores_de_alimentos` flag=0。
12. `C14` M10 可比链 18 月（2017-02..2018-07）+ 5 个非可比月逐一 reason。
13. `C15` 23 个月 coverage 全表（状态/订单数/max_day/days_in_month）。
14. `C16` 防 fanout 基准：items 有效行 112,650（invalid 0/unmatchable 0）、有明细订单（全状态）98,666、先按单聚合再月聚合==直接月聚合 true、payments 103,886 行（valid 相同）、reviews 99,224 行；金额仅商品价款 price（不含运费）。

## 给主执行者的消费方式
- 以 `oracles.json.cases` 的键集合/精度/期望字段为受控金标；D07 实现输出的同粒度数字须逐 case 相等（金额分、比率 4dp、share 6dp）。
- `crosscheck_vs_d04.diff_count` 必须保持 0 的前提是源 CSV 与 registry/policy 未变（hash 见 `approved_hashes`/`source9`）；任一输入变更需重跑本脚本再对账。

## 边界（如实）
- 本轮自检修正两处实现小疵（coverage 取错 dict、布尔大小写伪差）后达成 0 diff——过程记录在脚本内，无基线改动。
- 未执行：DB 查询、D07 代码、真实发布；未调研版本、未派子代理；Oracle 仅覆盖 D04 批准口径（DQ08/09 等不在范围）。
