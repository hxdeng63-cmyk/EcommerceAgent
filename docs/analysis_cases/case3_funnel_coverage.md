# 案例3 — 营销漏斗覆盖与卖家关联（本地 SQL + MySQL 只读核对）

- 业务问题：MQL→宣告成交→在册卖家的转化与渠道（origin）细分。
- 数据版本与粒度：DS-01 已批 CSV（mql 5537753b… / deals 1433f402…）；engine=sqlite3 3.41.2（in-memory 只读表，输入=DS-01 已批 CSV；非 MySQL/Doris）。
- 漏斗纪律：MQL 8,000（抽样）≠ declared 842 ≠ matched 卖家；**只有 matched 卖家可关联订单**。分母区分：MQL 8,000（抽样）≠ declared 842 ≠ matched 卖家；只有 matched 卖家可关联订单，不是全部 842 都有订单
- 结果：origin 细分转化见 results/case3__funnel_by_origin.json（对账 一致 ✓：各 origin MQL 合计=总量）；
  MySQL 卖家存在性核对（只读分块 IN）：declared seller_id 842 → 在册 380（45.1%）。
- 核心发现：漏斗各层分母严格区分后，可真实刻画渠道转化与卖家承接比例。
- 可执行建议：对高转化 origin 加大投放；对未承接 declared 卖家做激活排查（后续需运营数据支撑）。
- 局限：MQL 为官方声明随机抽样（非全量）；本 SQL 未在 MySQL/Doris 执行（engine 已明示）；无成本→不做 ROI。
