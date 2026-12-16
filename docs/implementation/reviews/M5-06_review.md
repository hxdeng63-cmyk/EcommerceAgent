# M5-06 独立审批报告（M5-06-review-2）

- **verdict：`pass`**（同源权威=同目录 M5-06_review.json）
- 审批时间（UTC）：2026-12-05T16:02:17Z
- 审批者：同一独立会话续审（与前轮 M5-06-review-1 同一独立审批会话续审（同会话续办，不虚构新 spawn job）；身份同前轮回执 runtime/M5-06_pro_review_dispatch.json（hub-22-mxakub19 / session-2d08f299-151d-4371-b623-cc84957bb5fd / pro / glm-5.3-flash / yijing）；非本阶段作者）
- 前轮：M5-06-review-1（verdict=changes_requested，原字节已留史：docs/implementation/reviews/superseded/M5-06/review1/，JSON sha256=85a878d184f1101110ff0aeff7be02dbdc7554a90040756adea418327c006f7d、MD sha256=09190862d3dbbcd233151fe74e5e41b82d764fdb6597ba95e73efcb729c0c53b，留史副本逐字节等值）
- 执行者绑定：session session-598c98bb-ded3-4fde-81e2-4d35d616ba7a（CLOSED28）
- 当前执行报告 `docs/implementation/M5-06/execution_report.json` SHA256=`d399f2b5fbf1ece3ae111d376579749feb5351514d82b08baf4ca9143586a181`（实算匹配）

## 范围声明

本轮只审 BF-1（图表根键+历史声明更正）与 BF-2（知识版本展示）修复及必要受影响回归；未重复全仓、未新跑任何 LLM 业务——两链均为 dedup 恢复既有已核产物（reuse 非 newrun，网络证据：本轮恰一次 POST=物流 dedup，月度链为刷新恢复零 POST）。已核真实且当前 SHA 未变的后端/任务数字/下载/取消证据按 SHA 复用。未改生产/输入/配置/服务/权限/KB/global；探针与对照全部在 Temp/m5_06_pro_review 独立输出；未覆写作者产物；fingerprints 只绑稳定实际字节，不绑 root 动态状态/HANDOFF/checklist/m5_status/currentpointer/回执。

## 阻断发现

无（review-1 BF-1/BF-2 已修复并实证闭合；本轮 blocking_findings 为空）。

## BF-1/BF-2 闭合证据（要点）

- **R2-C05 BF-1 修复（月度对比链）**：3 图非空（2+12+12 点）；Temp/m5_06_pro_review/rv2_dom_vs_source.json：count_match=true all_match=true——逐图 title 前缀+source.dataset_ref、label、fmtNum(value)、逐点全对齐 chart_datasets；rv2_01_monthly_charts.png
- **R2-C06 BF-1 修复（物流链）**：2 图非空且按 type 分渲染：bar『M16 差评率…（report.json#stats）』late 0.6471（n=887）/on_time 0.0984（n=6350）；table『订单数…（report.json#stats.orders）』904/6384；rv2_dom_vs_source.json all_match=true；rv2_02_logistics_charts.png；作者 v3_02 截图与本轮实测一致
- **R2-C07 BF-2 知识版本结构化展示**：『知识版本：commerce-m5-kb-v1 / seq=4 / manifest 6fc93719e881b5d1…』为第 4 行结构化渲染（月度+物流均验证）；源码 L192-197 缺失走既有 empty 规则不转 NULL
- **R2-C10 历史声明更正核实**：claim_correction_honest 如实承认 v1/v2『CSS 条形渲染已核 datasets』被实拍证伪，并分离『源数据正确（v1/v2 即成立）』与『UI 渲染成功（本版首次成立）』；known_limitations 新措辞以 v3_01/v3_02+本轮 DOM 对照支撑，非复发旧措辞

## 非阻断发现

- **NB-1**：dedup 恢复冗余幂等 GET（未修，作者如实保留）——本轮复现：物流 dedup 后约 4-5 轮重复 artifacts/report.json/charts.json/report.md GET（网络 #15-44）。幂等、有守卫、无正确性影响；维持 review-1 结论。
- **NB-2**：favicon.ico 404 console 噪音（未修）——本轮全程唯一 console error 仍为 /favicon.ico 404；页面 JS 零错误。
- **NB-3**：终态徽标滞留——已修（本轮实测）——GET_task_and_show 终态路径设『已结束（succeeded）』，dedup 提交流程实测生效（DOM conn 字段实读）；commerce.js L522-524。
- **NB-4**：月度卡『第 N 行』——已修（本轮实测）——月度对比链卡片实测为『2018-06 · revenue』『2018-07 · revenue』（值 856077.86/867953.46 BRL 不变）；commerce.js L268-273。
- **NB-5**：真实业务 running 窗口取消未命中（维持注入分栏结论）——与 review-1 相同：注入 runner 取消已验证、真实窗口未命中如实记录；commerce.js 取消路径本轮未改动（SHA 复用面）。
- **NB-6**：interrupted 横幅与探索性 badge 未真实触发（维持）——现库无该数据；代码路径审读+05 状态机背书，作者 v3 known_limitations 如实保留。
- **NB-7**：新增（化妆级）：刷新恢复终态任务时徽标显示『未连接』——init() 恢复路径不经 GET_task_and_show，不触发 NB-3 的『已结束』文案（本轮月度刷新恢复实测徽标=未连接，报告渲染本身正常）。纯文案，不影响任何功能与数据；留待下次 UI 触碰时顺带修，不构成本轮放行条件。
- **NB-8**：CLOSED28 聊天摘要口误甄别（非源错）——作者 CLOSED28 公开摘要把 2017-11 物流准时差评率分母写成 6001；权威面（charts.json.chart_datasets n_denominator=6350、report.json 625/6350、v3 execution_report.charts_mechanical_match=6350、本轮实际 DOM『on_time0.0984 （n=6350）』）全部一致为 6350。6001 是另一任务 ct_a8de24796fdf4964（2018-06）的 rated 分母（563/6001，review-1 C05 实测）。属非绑定聊天口误：不要求改现行源、不重跑；以实际 DOM/JSON 6350 为准，本条仅留痕。

## 核验清单（16 项）

| id | 核验项 | 方法 | 结果 |
|---|---|---|---|
| R2-C01 | 新执行报告 SHA 绑定 | 实算 | **pass** |
| R2-C02 | v3 artifact_index 全量实算 | 逐项实算 14 件 path/sha/bytes | **pass** |
| R2-C03 | review-1 原字节留史 | 复制留史+SHA 对账 | **pass** |
| R2-C04 | 新资产生效/无旧 JS 缓存 | DOM script src + 独立 HTTP hash | **pass** |
| R2-C05 | BF-1 修复（月度对比链） | dedup 复用 ct_a7170ea32f2c4556 + 只读 DOM 读回 vs charts.json 机械对照 | **pass** |
| R2-C06 | BF-1 修复（物流链） | dedup 复用 ct_95408e66538649b6 + 机械对照 | **pass** |
| R2-C07 | BF-2 知识版本结构化展示 | DOM versions 行实读（两链） | **pass** |
| R2-C08 | 数字/口径无退化 | dedup 复用实测 | **pass** |
| R2-C09 | 6350 vs 6001 口误甄别 | 实际 DOM/JSON/v3 报告三方实读 | **pass** |
| R2-C10 | 历史声明更正核实 | v3 报告文本 + 本轮实证 | **pass** |
| R2-C11 | 来源抽屉无退化 | 实点 rk_012b61c7593e34f5_025519（作者本轮未回归的路径，审批补验） | **pass** |
| R2-C12 | 下载按钮无退化 | 真实点击 + 四方对比 | **pass** |
| R2-C13 | reuse 非 newrun（本轮零新业务执行） | 网络全程 | **pass** |
| R2-C14 | console/静态测试 | console 收集 + 套件复跑 | **pass** |
| R2-C15 | NB 处置如实 | 对照 v3 报告 review_1_binding.non_blocking_taken | **pass** |
| R2-C16 | security_scan v3 | 实读 | **pass** |

### 核验证据明细

- **R2-C01 新执行报告 SHA 绑定**：d399f2b5fbf1ece3ae111d376579749feb5351514d82b08baf4ca9143586a181 == root 指定值
- **R2-C02 v3 artifact_index 全量实算**：14/14 全等 0 mismatch
- **R2-C03 review-1 原字节留史**：superseded/M5-06/review1/ 副本与原件逐字节等值（85a878d1…/09190862…）；review-1 结论未被丢弃
- **R2-C04 新资产生效/无旧 JS 缓存**：页面加载 commerce.js?v=5；served hash 3e11ef93…1efc == artifact_index == 磁盘（31365B）
- **R2-C05 BF-1 修复（月度对比链）**：3 图非空（2+12+12 点）；Temp/m5_06_pro_review/rv2_dom_vs_source.json：count_match=true all_match=true——逐图 title 前缀+source.dataset_ref、label、fmtNum(value)、逐点全对齐 chart_datasets；rv2_01_monthly_charts.png
- **R2-C06 BF-1 修复（物流链）**：2 图非空且按 type 分渲染：bar『M16 差评率…（report.json#stats）』late 0.6471（n=887）/on_time 0.0984（n=6350）；table『订单数…（report.json#stats.orders）』904/6384；rv2_dom_vs_source.json all_match=true；rv2_02_logistics_charts.png；作者 v3_02 截图与本轮实测一致
- **R2-C07 BF-2 知识版本结构化展示**：『知识版本：commerce-m5-kb-v1 / seq=4 / manifest 6fc93719e881b5d1…』为第 4 行结构化渲染（月度+物流均验证）；源码 L192-197 缺失走既有 empty 规则不转 NULL
- **R2-C08 数字/口径无退化**：未评分 17/34（组内字段）、64.71%+原始比例 0.6471+574/887、9.84%+0.0984+625/6350、差值 54.87 单位 percentage_points、全组 904/6384 单、覆盖 7289/55/ratio 0.00754561——逐项与 review-1 基线一致
- **R2-C09 6350 vs 6001 口误甄别**：三方法定面均=6350（详见 NB-8）；6001 不在任何绑定产物中，仅聊天摘要口误，不要求改源/重跑
- **R2-C10 历史声明更正核实**：claim_correction_honest 如实承认 v1/v2『CSS 条形渲染已核 datasets』被实拍证伪，并分离『源数据正确（v1/v2 即成立）』与『UI 渲染成功（本版首次成立）』；known_limitations 新措辞以 v3_01/v3_02+本轮 DOM 对照支撑，非复发旧措辞
- **R2-C11 来源抽屉无退化**：葡语原文/review_key/订单 50aff4b8…/评分 4/doc c23df122…/chunk 6c753af7…/content_sha256 9c47aae9…/版本/SQL sha 与 report.json cite0 全等（rv2_drawer_regression.json）
- **R2-C12 下载按钮无退化**：点击落盘 report-3.md（副本 Temp/m5_06_pro_review/rv2_download_report_ct_95408.md）==磁盘==独立 HTTP==manifest（3262B，d5a91a0f…7348）
- **R2-C13 reuse 非 newrun（本轮零新业务执行）**：恰一次 POST /tasks（物流 dedup 202）；月度链为刷新恢复（GET only，零 POST）；无任何模型/SQL/RAG 新执行
- **R2-C14 console/静态测试**：console 仅 favicon 404；tests/commerce/test_commerce_ui_static.py 15/15 PASS exit=0（新增 chart_root_key_consumed/chart_no_charts_only/kb_version_backfilled 三断言——静态断言仅作辅助，本轮放行依据为实际浏览器呈现）
- **R2-C15 NB 处置如实**：NB-3/NB-4 已修并实测；NB-1/NB-2/NB-5/NB-6 如实保留未冒称修复；本轮新增 NB-7（化妆级）与 NB-8（口误留痕）如实记录
- **R2-C16 security_scan v3**：findings_count=0（767a5a59…6dd0，扫描 2 前端文件）

## 验证分类（未做/失败/模拟/真实/新跑/复用分列）

- **reverified_live_this_round**：R2-C04；R2-C05；R2-C06；R2-C07；R2-C08；R2-C09；R2-C11；R2-C12；R2-C13；R2-C14；R2-C15
- **reused_unchanged_by_sha**：commerce.css/后端五文件/取消探针/两契约（当前实算与 review-1 指纹同值）；ct_a8de24796fdf4964 与 ct_6d5793305a3f4c27 链证据（本轮未触碰，产物 SHA 未变）；取消注入分栏结论（commerce.js 取消路径未改动）
- **injected_simulation_separated**：无新增；取消仍以 review-1 注入分栏结论为准
- **real_service_this_round**：8765 真实 API + 已核产物 dedup 消费（零新执行）
- **not_done_honestly**：未重复全仓/ETL/模型；未实测探索性 badge 与 interrupted 横幅（现库无数据）；未修 NB-1/NB-2/NB-7（如实保留）；07 总准确率未开始（不适用）

## 指纹（31 项，脚本全量实算）

逐 Path.read_bytes()→sha256 自动生成，无手抄无省略；写盘后机械复检 31/31 为 64 位 hex 且等于当前实算。生成脚本：Temp/m5_06_pro_review/rv2_build_fingerprints.py。

| 路径 | SHA256 | bytes |
|---|---|---|
| docs/implementation/M5-06/execution_report.json | `d399f2b5fbf1ece3ae111d376579749feb5351514d82b08baf4ca9143586a181` | 11129 |
| docs/implementation/reviews/superseded/M5-06/review1/M5-06_review.json | `85a878d184f1101110ff0aeff7be02dbdc7554a90040756adea418327c006f7d` | 26124 |
| docs/implementation/reviews/superseded/M5-06/review1/M5-06_review.md | `09190862d3dbbcd233151fe74e5e41b82d764fdb6597ba95e73efcb729c0c53b` | 21785 |
| api/static/commerce/commerce.js | `3e11ef93d195914b0c028da0c6d16aac95beb2badb64431de0833c49732d1efc` | 31365 |
| api/static/commerce/index.html | `c72d0525189e26b3fc05eac05740a1d39c2175bf8b255a070cbdff3b40dddd47` | 3311 |
| api/static/commerce/commerce.css | `156405bf1301dbbbb00ed36f3a305d774a901e92c21d3cc478ce3b21435bbe89` | 4704 |
| tests/commerce/test_commerce_ui_static.py | `b2e203fc91284ac23f725e7d60c25cfb11e77527920267758c3c8f226b2847f3` | 4011 |
| services/commerce_facade.py | `1257ccbacd39f3c61199eeecd92477d55f600c3958620eb3422b76324a5614a8` | 28622 |
| agent/commerce/graph.py | `6565899fe6191786395d00ae6c46b5f50dd4f97104d536570cd3d18d7156305d` | 17965 |
| api/commerce_router.py | `44d0733159b2d03503a112ee2cc3bb94c777096c1569daa236120963fd3ba6cb` | 9936 |
| services/commerce_tasks.py | `8b1c326e47b6e9e6d50bc59d26b8a2858eae1b1516d794fd6efd8e4e2a300aaf` | 17075 |
| api/commerce_app.py | `c716ef6b64300f975354ef8ab99e5dca173e0093409198ba7a92a5cab8204ec3` | 5230 |
| scripts/smoke/commerce_ui_cancel_probe.py | `c1ab537ca83e42ea25f3d6b71833054dafce27bc668c4bf026245795869e2148` | 5044 |
| config/contracts/commerce_m5/report_chart.contract.json | `f69ca7fc0635b34a8ebf7c27ef7bf015b492092ee3be04a4dc879b5b6066c382` | 4003 |
| config/contracts/commerce_m5/api_envelope.contract.json | `b60ddfdc7fad4250403b859ef325ba7bbf3f1a75cdcb04d79d6dc048b144505d` | 5474 |
| output/commerce/ct_a7170ea32f2c4556/report.json | `616474d61a1376025a584038cccccd6224c5851e6aca5147f2f65c5d367feb79` | 21566 |
| output/commerce/ct_a7170ea32f2c4556/charts.json | `5f2fdf86510e57f433d552fa2a7206c390bff186e1db6acee12402ac7be23f77` | 6554 |
| output/commerce/ct_a7170ea32f2c4556/report.md | `7ab6e4fe57068a9a446523e3d8976136718855d216226b556f097d73d9317900` | 4121 |
| output/commerce/ct_95408e66538649b6/report.json | `f37e732cf2b2de030308f4c1762217f9c8bd1fefd1b3a993e34f4d566f17040f` | 11407 |
| output/commerce/ct_95408e66538649b6/charts.json | `b83bd6a0cb7b1b2d725da1015eff5745e67bdf2ec428035a6976330fa965c461` | 1477 |
| output/commerce/ct_95408e66538649b6/report.md | `d5a91a0fc4271cd01f6ce7b0a517554fce0c53f1b3085fc1ceb7fa1e09734834` | 3262 |
| docs/implementation/M5-06/screenshots/v3_01_monthly_charts.png | `b98161552781796f21541ce557815481cac7064c0e81805072c1a6b7daeb27ed` | 357515 |
| docs/implementation/M5-06/screenshots/v3_02_logistics_charts.png | `8054ade5ffc3afda55e0442893c0842843c3aa46a05991e843ed5c6f8b30a43b` | 216920 |
| Temp/m5_06_pro_review/rv2_01_monthly_charts.png | `1c10232653bb42e36ebc163355924fcdd4a081fb58c260c074f190de94bbd567` | 351431 |
| Temp/m5_06_pro_review/rv2_02_logistics_charts.png | `8054ade5ffc3afda55e0442893c0842843c3aa46a05991e843ed5c6f8b30a43b` | 216920 |
| Temp/m5_06_pro_review/rv2_dom_charts_monthly.json | `d6161a4a3d084959aac41bc4a00b74ce95e7505fb4a42bb4b33b3f37aa933951` | 2405 |
| Temp/m5_06_pro_review/rv2_dom_charts_logistics.json | `a9b56c55e027417d1791ecb05f24e365e8efa356499d25e8d1230f6c5e6b04e8` | 1679 |
| Temp/m5_06_pro_review/rv2_dom_vs_source.json | `a512b19cc2cf9647f0547d7abdf8d11fa82ff134851be5313f0a0687223a3749` | 8782 |
| Temp/m5_06_pro_review/rv2_drawer_regression.json | `b84dcf4290719d347547572d3a040cd9f082613b2e7b7a3433771a62f979a7fe` | 743 |
| Temp/m5_06_pro_review/rv2_download_report_ct_95408.md | `d5a91a0fc4271cd01f6ce7b0a517554fce0c53f1b3085fc1ceb7fa1e09734834` | 3262 |
| Temp/m5_06_pro_review/rv2_compare_dom_vs_source.py | `05bb3a2a1787a3e13794a342c40748ad635ae3771c4ccece5fd2306c89aebd39` | 4197 |

不绑定：M5_checklist / HANDOFF / leader / m5_status / currentpointer / 本轮状态回执 / 动态 ledger / root 动态状态。

