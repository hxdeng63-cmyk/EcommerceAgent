# M5-06 执行报告 v3（review-1 BF-1/BF-2 修复版）

- 报告版本：**3**（权威=execution_report.json；MD 由 v3 生成器渲染）；generated_at_utc=2026-12-05T15:55:44Z
- ready_for_review=**True**；NOT self-approved；等 M5-06-review-1 同独立审批会话复审；未开始 07
- 执行者：原生 DSH pro 执行者 B（同会话续办 CLOSED27→28；origin receipt=hub-1-mx8glc7j/session-598c98bb…；无新 spawn job）

## 声明更正（诚实）
- **v1/v2 报告『CSS 条形渲染已核 datasets』声明被实拍证伪：v1/v2 截图（含作者自摄 v2_01/v2_02 与审批者 rv_01/rv_03）两链均无任何图表 DOM；根因=renderReport 取键 charts.charts 与已批产物根键 chart_datasets 失配 → 恒 []。历史声明为过度核验，本版不沿用旧措辞**
- 源数据正确（charts.json 200 送达且与 report.json 同源，review-1 实证）与 UI 渲染成功（本版新证据）分开记录：前者 v1/v2 即成立，后者本版首次成立

## BF 修复与实证
- **BF-1**：根键改消费权威 `chart_datasets`；按 ChartDataset.type 分渲染（bar/line 条形、table 表格）；静态套件新增 2 条取键断言。实证：月度 **3 图**/物流 **2 图**（bar+table 分渲染）非空，逐图 title/label/value/n_denominator 与 charts.json 机械对照一致（见 artifact JSON dom_vs_source）
- **BF-2**：版本区补『知识版本』行 → 浏览器 DOM 读回 **commerce-m5-kb-v1 / seq=4 / manifest 6fc93719…**（4 行不再销毁）
- NB-3：终态徽标改 已结束(state)；NB-4：月度卡改『<ym> · <列名>』

## 回归（未退化）
- console error **0**；未评分 17/34；比例/百分点口径；覆盖 7289/55；来源抽屉/下载（v2 三方全等证据 SHA 复用）/刷新恢复 dedup 零重复业务执行

## 命令（v3 回合）
- `归档 v2 字节 10 件（Temp/m5_06_work/archive_v2/）` → exit 0
- `commerce.js BF-1 根键/BF-2 KB 回填/type 分渲染/NB-3·NB-4 + node --check` → exit 0
- `python tests/commerce/test_commerce_ui_static.py（+3 新断言）` → exit 0；15/15
- `MCP Playwright：月度 dedup 渲染 + DOM vs chart_datasets 机械对照` → exit 0；3 图非空、逐值一致、KB seq=4 行渲染
- `MCP Playwright：物流 dedup 渲染 + 机械对照 + 未评分/百分点/覆盖回归` → exit 0；2 图非空（bar+table 分渲染）、未评分 17/34
- `console 复核 + 截图 v3_01/v3_02 + browser close` → exit 0

## 已知限制
- NB-1 dedup 恢复冗余幂等 GET（有守卫无正确性影响；单次 finalSync 去抖未做——留待 05 面同意后）
- favicon 404 console 噪音（NB-2，忽略）
- 探索性 badge/中断横幅仍未真实触发（现库无该数据；代码路径审读+05 状态机背书）
- 取消运行中窗口未命中（NB-5 维持注入分栏结论）；相似度字段按实际响应呈现
- 月度比较表列窄栏横向滚动（MVP）
- ECharts 未引入（CSS 条形/表格渲染已核 chart_datasets——本版有渲染实证截图，区别于 v1/v2 失败声明）

- 安全扫描 findings=**0**；artifact_index 14 件 + v2 归档 7 件绑定（root 动态状态文件未纳入）
- publication_scan 于本 MD 后独立生成（绑定本报告 sha，无自指）
