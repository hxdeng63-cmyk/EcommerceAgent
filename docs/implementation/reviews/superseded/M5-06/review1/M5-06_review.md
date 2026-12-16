# M5-06 独立审批报告（M5-06-review-1）

- **verdict：`changes_requested`**（同源权威=同目录 M5-06_review.json）
- 审批时间（UTC）：2026-12-05T15:49:45Z
- 审批者：pro/glm-5.3-flash（yijing），session session-2d08f299-151d-4371-b623-cc84957bb5fd；身份仅取 root 真实回执 runtime/M5-06_pro_review_dispatch.json；非本阶段作者
- 前任 flash 审批（hub-21-mxakm26u/session-86a184a6…）服务端 500 失败未写 review；其公开发现（图表区两链均未渲染）本轮独立复现并保留，未洗掉
- 执行者绑定：session session-598c98bb-ded3-4fde-81e2-4d35d616ba7a（附着续办 CLOSED27，origin receipt=docs/implementation/runtime/M4_versioning_advisory_dispatch.json（hub-1-mx8glc7j；附着 session 续办，无新 spawn job））
- 当前执行报告 `docs/implementation/M5-06/execution_report.json` SHA256=`f23e5fa32c4d3412aec25858537cd0ba3a7491b826c5e75a9ea4f15101ef7c31`（实算匹配）

## 阻断发现（必须修复后重审）
### BF-1：图表区在两条链均整块未渲染（前端取键 charts.charts 与已批产物根键 chart_datasets 失配）；执行报告『CSS 条形渲染已核 datasets』声明与实拍不符

- **source_consumer**：api/static/commerce/commerce.js L520：renderReport(report, Array.isArray(charts) ? charts : (charts.charts || []))
- **source_producer**：services/commerce_facade.py L520 与 agent/commerce/graph.py L339 均写 {"chart_datasets": [...]}（M5-02/M5-04 已批后端，磁盘 15 个任务 charts.json 全部实测为 dict 根键 chart_datasets，无 .charts 键）→ 两分支恒得 []
- **live_network**：审批会话 GET /api/commerce/tasks/{id}/artifacts/charts.json → HTTP 200（ct_a8de24796fdf4964 #94、ct_6d5793305a3f4c28 #106），响应体为合法 chart_datasets 且数值与 report.json 同源（0.6056/0.0938/71/6025）——数据送达但 UI 未消费
- **live_dom**：审批会话两条链渲染后 result-body 无任何 chart 节点（快照 + Temp/m5_06_pro_review/rv_01_logistics_charts_missing.png、rv_03_monthly_dedup.png）
- **author_own_screenshots**：作者 v2_01_monthly_fixed.png 与 v2_02_logistics_fixed.png 全页实拍同样无图表区——execution_report.known_limitations『ECharts 未引入（CSS 条形渲染已核 datasets）』与 verification_browser_v2 流程注记与实拍不符，需在下一版报告中更正，不得静默沿用
- **flash_predecessor**：flash 审批公开发现『no chart section rendered in either chain』与其 Temp/m5_06_flash_review/check_charts_shape.py 形状探针，本轮独立重跑同结论（15/15 dict-root chart_datasets）
- **static_test_gap**：tests/commerce/test_commerce_ui_static.py 12/12 通过但无任何图表渲染/取键断言（本轮复跑 exit=0 实证）——解释为何静态门禁未拦截
- **复现**：浏览器打开 /static/commerce/index.html → 提交任一链问题（dedup 复用即可）→ 任务 succeeded 后观察分析结果区：无图表区块；同一时刻网络面板 charts.json=200。
- **最小修复**：commerce.js L520 改为消费实际根键（如 Array.isArray(charts) ? charts : (charts.chart_datasets || [])，或同时兼容两键）+ 为 test_commerce_ui_static.py 增加取键断言 + 用真实浏览器对两链复验图表渲染并更新截图与执行报告声明。渲染器内层字段（title/series[].points[].label/value/n_denominator/exploratory、source.dataset_ref）与已批 report_chart@1 契约逐字段匹配，修复后无需改后端。
- **影响范围**：仅 api/static/commerce/commerce.js（+可选测试断言与报告文字）；后端产物、数字、契约均不受影响。

### BF-2：KB 版本/seq4 未按 UI 字段展示：renderReport 清空 #versions 后只回填 3 行，index.html 静态『知识版本』行被销毁，kb_version/kb_release_seq=4/kb_manifest_sha256 无渲染路径

- **static_design**：api/static/commerce/index.html L55-60 #versions 预置 4 对 dt/dd（数据/语料/索引/知识版本）
- **consumer**：commerce.js renderReport L186-191：versions.textContent='' 后仅 kvRow 数据版本(d6_data_version)/语料版本(corpus_version)/索引版本(index_version)；全文件无任何 kb 字段读取
- **data_present**：三份已核 report.json data_versions 均含 kb_version=commerce-m5-kb-v1、kb_release_seq=4、kb_manifest_sha256（ct_95408e66538649b6 / ct_a8de24796fdf4964 / ct_6d5793305a3f4c28 实读）
- **live**：审批会话：8767 探针页未渲染报告前快照含『知识版本 暂无』行；8765 两链渲染后仅剩 3 行（快照）；作者 v2 两张全页截图同样仅 3 行——kb seq4 目前只出现在报告文本预览的原始 JSON 字符串里，非结构化展示
- **复现**：渲染任一 succeeded 报告后查看『数据范围、版本与局限』区：知识版本行消失；页面任何位置无 kb_release_seq 结构化字段。
- **最小修复**：renderReport 中补一行 kvRow（知识版本 = dv.kb_version +（dv.kb_release_seq 存在时附 /seq=4），缺失时按既有 empty 规则显示『暂无』，不得未知转 NULL 或漏映射掩盖）；随后浏览器复验。
- **影响范围**：仅 commerce.js 渲染段；一行级修复。列为阻断依据：root 指定核验项『当前 KB seq4 与全量/已索引证据覆盖分别展示』中覆盖分列已过、KB seq4 展示未过；且静态行被 JS 销毁属作者自设计回归。

## 非阻断发现
- **NB-1**：dedup 恢复触发冗余产物重拉——带 state 的历史 WS 事件逐条触发 GET_task_and_show→finalSync，观测约 7 轮重复 GET artifacts/report.json/charts.json/report.md（网络 #101-130）+ 终态后排轮询又拉 2 轮。全部幂等 GET、有 gen/taskId 守卫，无正确性影响；建议对已终态任务做单次 finalSync 去抖。
- **NB-2**：favicon.ico 404 console 噪音——全程唯一 console error 为 /favicon.ico 404（两 origin）。页面 JS 零错误；可在 app 层加 favicon 或忽略。作者『final_console_errors=0』口径未含 favicon，如实备注。
- **NB-3**：终态后连接徽标滞留『轮询模式』——WS close(1000) 走 else 分支 startPolling 后首个 tick 检测终态即 clearInterval，但徽标文本不回改（实测终态后网络已停、徽标仍显示轮询模式）。纯文案。
- **NB-4**：月度指标卡标签为『第 N 行』——月度链卡片按行序命名（第 1 行 856077.86 BRL），值正确但语义弱；建议以列名/指标名命名。MVP 非阻断。
- **NB-5**：真实业务 running 窗口取消未命中（如实保留）——作者 attempt A（真实 8765 新措辞提交→立即取消）1-2s 达终态未命中点击窗口、速度原因无法归因（无埋点），报告如实记录；本轮取消验证沿用已批注入 runner（分栏）。running 仅登记意向、节点边界生效的语义由 M5-05 契约与取消探针（6s 边界实测）支撑。不要求为窗口时间改生产后端。
- **NB-6**：interrupted 状态横幅未实测——当前库无 interrupted 任务可恢复；该横幅（『标记为中断』）经代码审读（commerce.js L104-107），未真实触发。M5-05 已验状态机；留待出现真实 interrupted 任务时顺带验证。

## 核验清单（25 项）

| id | 核验项 | 方法 | 结果 |
|---|---|---|---|
| C01 | 执行报告 SHA 绑定 | 脚本 Path.read_bytes→sha256 | **pass** |
| C02 | artifact_index 内嵌 16 项 path/sha/bytes 全量实算 | 逐项实算（外层正确≠内嵌正确，故逐项核） | **pass** |
| C03 | HTTP 服务静态资产==当前磁盘字节 | 独立 HTTP GET 三件 + sha256 对比 | **pass** |
| C04 | 月度链真实浏览器 dedup 渲染与数字核对 | POST 202 dedup_existing → ct_6d5793305a3f4c28（flash 真实新建非 dedup 任务复用） | **pass** |
| C05 | 物流链（2018-06）真实浏览器渲染与数字核对 | 刷新恢复 + dedup 验证 ct_a8de24796fdf4964 | **pass** |
| C06 | 作者 v2 主验任务（2017-11 物流 ct_95408e66538649b6）交叉核对 | 磁盘 report.json 实读 == 作者 v2_02 截图逐值 | **pass** |
| C07 | 比例 vs 百分点口径 | 实测 | **pass** |
| C08 | 全量统计 vs ≤800 已索引覆盖分列 | 实测 | **pass** |
| C09 | KB seq4 结构化展示 | 实测+源码 | **fail** |
| C10 | 图表渲染 | 实测+网络+源码 | **fail** |
| C11 | 来源抽屉字段一致性 | 实测点击 rk_012b61c7593e34f5_010934 | **pass** |
| C12 | MD 下载闭环（真实点击） | 点击 #btn-md → 落盘 → 三方+manifest 四方对比 | **pass** |
| C13 | 刷新恢复/断线语义（after_seq，POST 不重复） | 实测 reload | **pass** |
| C14 | 取消生命周期（真实点击；注入分栏） | 已批 create_app+慢 runner 探针 @127.0.0.1:8767（Temp 命名空间，probe_only，无真实 SQL/LLM） | **pass** |
| C15 | 危险评论文本安全 | dedup 复用含 <img onerror> 问句任务 | **pass** |
| C16 | 超范围/服务失败真实显示 | dedup 复用 failed 任务 | **pass** |
| C17 | 澄清路径真实显示 | dedup 复用 awaiting_clarification 任务 | **pass** |
| C18 | 窄屏可用性 | 390×844 实测 | **pass** |
| C19 | 静态测试复跑 | .venv python tests/commerce/test_commerce_ui_static.py | **pass** |
| C20 | console 错误面 | 全会话 console 收集 | **pass** |
| C21 | 安全/路由面 | 网络全程 + 静态断言 | **pass** |
| C22 | flash 部分证据承接 | 独立复算（不引用即通过） | **pass** |
| C23 | 真实事件时间线 | 实测 | **pass** |
| C24 | NULL 不转 0 / 未知不掩盖 | 实测+静态断言 | **pass** |
| C25 | 审批自身零污染 | 范围自检 | **pass** |

### 核验证据明细
- **C01 执行报告 SHA 绑定**：f23e5fa32c4d3412aec25858537cd0ba3a7491b826c5e75a9ea4f15101ef7c31 == root 指定值；Temp/m5_06_pro_review/fingerprint_verify.json
- **C02 artifact_index 内嵌 16 项 path/sha/bytes 全量实算**：16/16 sha+bytes 全等，0 mismatch（Temp/m5_06_pro_review/fingerprint_verify.json）；security_scan/publication_scan/execution_report.md 附加 3 件亦全等
- **C03 HTTP 服务静态资产==当前磁盘字节**：index.html 2fc6…d1451 / commerce.js?v=4 4bd4…62e7 / commerce.css 1564…bbe89 全等（页面确为当前源码渲染，非旧缓存）
- **C04 月度链真实浏览器 dedup 渲染与数字核对**：卡片 856077.86 BRL、8 列表格逐值==report.json（6099/full_in_sample/comparable=1/-0.1242570608/140.3636432202/comparability-policy-v2-conservative-tail）、SQL sha 5114eb39…；rv_03_monthly_dedup.png；MD 预览与 report.md 同源
- **C05 物流链（2018-06）真实浏览器渲染与数字核对**：60.56%(43/71,unrated 0)/9.38%(563/6001,unrated 24)/差值 51.1816 单位 percentage_points/全组 71、6025 单/覆盖 6078/47/ratio 0.00773280——与该任务 report.json/report.md 逐值一致
- **C06 作者 v2 主验任务（2017-11 物流 ct_95408e66538649b6）交叉核对**：64.71%(574/887,unrated 17)/9.84%(625/6350,unrated 34)/54.87pp/904、6384 单/7289/55/0.00754561/8 引用——作者修后数字真实成立（图表区除外，见 BF-1）
- **C07 比例 vs 百分点口径**：差评率卡=百分比主值+原始比例 rate_4dp+分子/分母；差值卡单位 percentage_points 显式（51.1816/54.87 未冒称 %）
- **C08 全量统计 vs ≤800 已索引覆盖分列**：『全量候选（含空正文）』与『已索引（≤800 样本内）』分列 + 覆盖率原始比例（7289/55、6078/47）；月度链无覆盖时显示『—』不冒称 0
- **C09 KB seq4 结构化展示**：BF-2
- **C10 图表渲染**：BF-1（charts.json 200 送达但两链均无图表 DOM）
- **C11 来源抽屉字段一致性**：葡语原文『Entregue antes do prazo』/review_key/订单号/评分 5/doc d1bd6a23…/chunk 22342c0c…/content_sha256 370cc19e…/索引·数据·脱敏版本/SQL sha——与 report.md 引用表逐字段一致；rv_02_source_drawer.png
- **C12 MD 下载闭环（真实点击）**：Playwright 实收 Downloaded report.md（副本 Temp/m5_06_pro_review/download_report_ct_a8de24796fdf4964.md，2857B, sha 754f2d6a…538a）==磁盘产物==独立 HTTP（attachment; filename="report.md"; text/markdown）==API manifest——非仅按钮启用
- **C13 刷新恢复/断线语义（after_seq，POST 不重复）**：刷新后同任务恢复、events?after_seq=0 补齐 seq1-8、复用横幅；网络全程恰一次 POST /tasks（dedup 链），无第二次业务提交；断线重连仅补历史逻辑经源码审读（wsOpen after_seq=state.lastSeq）
- **C14 取消生命周期（真实点击；注入分栏）**：审批会话：提交探针问句→queued/取消键启用→真实点击→POST cancel 202（网络 #22）→seq2 task_cancelled @lifecycle 15:45:47→状态 cancelled+横幅+按钮回禁用（rv_07_cancel_clicked.png）；且 8767 页恢复出作者 turn-27 取消任务 ct_19ebab6052b94089（seq1 15:27:07→seq2 15:27:13）独立印证作者证据；探针进程 25236 已停止（仅自有进程）
- **C15 危险评论文本安全**：澄清内容按纯文本渲染（textContent），无 alert 执行、无标签注入；抽屉葡语原文同理；全程 console 无页面 JS 错误；rv_05_danger_clarify_safe.png
- **C16 超范围/服务失败真实显示**：『退款率是多少』→ct_42fcd9b7aebd4bf5：横幅 任务失败：UNSUPPORTED_INTENT（decision_status=unsupported）+时间线 plan_rejected/task_failed +『执行未产出报告』；rv_06_failed_unsupported.png
- **C17 澄清路径真实显示**：seq2 plan_clarify + 澄清目录键文案渲染；横幅『任务等待澄清中…补充后为新请求』
- **C18 窄屏可用性**：输入/按钮可点、文本与时间线可读；月度宽表横向滚动为已声明 MVP 局限；rv_04_narrow_monthly.png
- **C19 静态测试复跑**：12/12 PASS exit=0（与作者一致）；但套件无图表断言（BF-1 根因之一）
- **C20 console 错误面**：仅 favicon 404（NB-2）；作者 console 实录暴露过 myGen 越界 ReferenceError 已在 v2 修复（renderReport md 回调 taskId 守卫，源码 L370 实读）
- **C21 安全/路由面**：全部请求仅 /api/commerce + 本地静态（无 legacy MySQL 直连/无 key/无私有模型思考透出）；产物下载仅走受控白名单 API（artifact_path 白名单+单段名+resolve 三重校验源码实读）
- **C22 flash 部分证据承接**：flash 新建月度 ct_6d5793305a3f4c28 三方一致（报告数字/MD sha 8702c8b1…603ccb/抽屉）本轮独立复现；其图表缺失发现保留为 BF-1；其失败回执（500，无 review 写入）如实记录
- **C23 真实事件时间线**：月度 seq1-7（15:35:21→15:35:34，无 retrieve_ok 与链型一致）、物流 seq1-8、失败 seq1-3，seq 单调、ts 真实
- **C24 NULL 不转 0 / 未知不掩盖**：月度缺失覆盖显示『—』而非 0；fmtNum null→『NULL（无数据）』有静态断言且实测口径一致；未评分取组内 unrated（17/34 修复成立），无未知→NULL 掩盖漏映射；探索性 badge 本轮数据未触发（exploratory=false，代码路径审读）
- **C25 审批自身零污染**：两条链均为 dedup 复用（无新业务执行/无模型重跑）；探针限 Temp/m5_06_work 命名空间（含一次错误解释器失败如实留痕 ct_9f32c7278a854ffc=ModuleNotFoundError 后以 .venv 重试成功）；两次 dedup POST 仅新增 crid 别名行（契约内幂等元数据）；未改作者任何冻结产物/生产/配置/KB

## 验证分类（未做/失败/模拟/真实/新跑/复用分列）

- **reverified_live_this_round**：C03；C04；C05；C07；C08；C11；C12；C13；C14(注入分栏)；C15；C16；C17；C18；C19；C20；C21；C23；C24
- **reused_unchanged_by_sha**：作者 v1/v2 冻结截图与产物（artifact_index 全量实算后引用）；ct_95408e66538649b6 数字组（磁盘 report.json == 作者截图 == flash MD 三角）
- **injected_simulation_separated**：C14 取消（probe_only runner；作者 attempt_a 真实窗口未命中如实分列）
- **real_service_this_round**：8765 真实 API/产物消费（dedup，零新业务执行）；8767 探针（隔离 Temp）
- **new_findings_this_round**：BF-1 复现升级为阻断三角证据（含作者截图反证报告声明）；BF-2 新发现
- **not_done_honestly**：WS 真实断线注入重连（代码审读+刷新路径实测替代）；interrupted 横幅实测（无现成任务）；探索性 badge 实测（本轮数据未触发）；24 小时准确率（属 07）；真实业务 running 窗口点击取消（窗口未命中，注入替代，NB-5）

## 指纹（36 项，脚本全量实算）

逐 Path.read_bytes()→sha256 自动生成，无手抄无省略；写盘后机械复检 36/36 为 64 位 hex 且等于当前实算。生成脚本：Temp/m5_06_pro_review/build_fingerprints.py。

| 路径 | SHA256 | bytes |
|---|---|---|
| docs/implementation/M5-06/execution_report.json | `f23e5fa32c4d3412aec25858537cd0ba3a7491b826c5e75a9ea4f15101ef7c31` | 10981 |
| docs/implementation/M5-06/screenshots/v2_01_monthly_fixed.png | `6e7dca527f235282ad25022fbd3f9f35fe752ff9cca80c5f2176d01fcb39c336` | 238274 |
| docs/implementation/M5-06/screenshots/v2_02_logistics_fixed.png | `f7371aabff67e3b47ac23748f45c9bae05b392732cb339ffd2759561be1476e3` | 191908 |
| docs/implementation/M5-06/screenshots/v2_09_cancel_injected.png | `9f480178af92cef141f8f2301bae15f71bb935e21412d3e085a4d128efd631f5` | 66889 |
| api/static/commerce/commerce.js | `4bd4fe86ae839f6505780be9dde9b0b9446a04d0bc95d1c2b61d8c0b498262e7` | 29428 |
| api/static/commerce/index.html | `2fc66498f881f004d801156851e97b1ffd74c1f349ad1ea00be4ba4b691d1451` | 3311 |
| api/static/commerce/commerce.css | `156405bf1301dbbbb00ed36f3a305d774a901e92c21d3cc478ce3b21435bbe89` | 4704 |
| services/commerce_facade.py | `1257ccbacd39f3c61199eeecd92477d55f600c3958620eb3422b76324a5614a8` | 28622 |
| agent/commerce/graph.py | `6565899fe6191786395d00ae6c46b5f50dd4f97104d536570cd3d18d7156305d` | 17965 |
| api/commerce_router.py | `44d0733159b2d03503a112ee2cc3bb94c777096c1569daa236120963fd3ba6cb` | 9936 |
| services/commerce_tasks.py | `8b1c326e47b6e9e6d50bc59d26b8a2858eae1b1516d794fd6efd8e4e2a300aaf` | 17075 |
| api/commerce_app.py | `c716ef6b64300f975354ef8ab99e5dca173e0093409198ba7a92a5cab8204ec3` | 5230 |
| tests/commerce/test_commerce_ui_static.py | `1a19dd68e5938412d9a31fe06826fcf290e007556626315f99779a7db321b2aa` | 3523 |
| scripts/smoke/commerce_ui_cancel_probe.py | `c1ab537ca83e42ea25f3d6b71833054dafce27bc668c4bf026245795869e2148` | 5044 |
| config/contracts/commerce_m5/report_chart.contract.json | `f69ca7fc0635b34a8ebf7c27ef7bf015b492092ee3be04a4dc879b5b6066c382` | 4003 |
| config/contracts/commerce_m5/api_envelope.contract.json | `b60ddfdc7fad4250403b859ef325ba7bbf3f1a75cdcb04d79d6dc048b144505d` | 5474 |
| output/commerce/ct_95408e66538649b6/report.json | `f37e732cf2b2de030308f4c1762217f9c8bd1fefd1b3a993e34f4d566f17040f` | 11407 |
| output/commerce/ct_95408e66538649b6/charts.json | `b83bd6a0cb7b1b2d725da1015eff5745e67bdf2ec428035a6976330fa965c461` | 1477 |
| output/commerce/ct_a8de24796fdf4964/report.json | `c60ee87f7ced6dfe4260eea30e032dedd5f8440b16de8774b7d8d951aec5fa8f` | 11021 |
| output/commerce/ct_a8de24796fdf4964/charts.json | `96b957851c465f37b05d7e2e99c96677718a8055f5e9e9f1b37b4ac42d91a296` | 1475 |
| output/commerce/ct_a8de24796fdf4964/report.md | `754f2d6a659e6bcc63ece535587a4fe22cdf4efbd8d105d58ea0fbec40f538a4` | 2857 |
| output/commerce/ct_6d5793305a3f4c28/report.json | `0461c86c7a498a03db5d935a224ed4093f4a87b59c5d0751fe1ce0ca1ecccc53` | 2902 |
| output/commerce/ct_6d5793305a3f4c28/charts.json | `fb5d9eb734e3d8c0bdedaf6a0bd7948f25a81c6b926ce1eb79db5e65021dc19f` | 708 |
| output/commerce/ct_6d5793305a3f4c28/report.md | `8702c8b10daeba86466eae2af049b3124131d282c4148d232b080e7f2b603ccb` | 1659 |
| output/commerce/ct_a7170ea32f2c4556/report.md | `7ab6e4fe57068a9a446523e3d8976136718855d216226b556f097d73d9317900` | 4121 |
| Temp/m5_06_pro_review/rv_01_logistics_charts_missing.png | `6f56ce6ed120743a015af2cfe0b2b37e0b3b9ab6fb4461f87484c2595b19d477` | 183272 |
| Temp/m5_06_pro_review/rv_02_source_drawer.png | `5b1b69cd6a2c0bc6a228551c96be6d26b4b4088e62f486432edf38356115ba13` | 32301 |
| Temp/m5_06_pro_review/rv_03_monthly_dedup.png | `21dda8cd16719ca8be5f8e60b9359f50050b8276b84f25497c2a0d081dfb019e` | 163545 |
| Temp/m5_06_pro_review/rv_04_narrow_monthly.png | `b312ccd5e19206ce85c0cd54b7c383fbcce04a51975aef0d683465a12043236f` | 56504 |
| Temp/m5_06_pro_review/rv_05_danger_clarify_safe.png | `8b2579e9fb7b5fca888978001dd5a1e83bba7b7e901dbab48845888cf6d118b0` | 107282 |
| Temp/m5_06_pro_review/rv_06_failed_unsupported.png | `a2977554a905318945daeff833627f1e138a413d54c67a0270c3a28d75078f40` | 102326 |
| Temp/m5_06_pro_review/rv_07_cancel_clicked.png | `a594c75b03d170585191c1d5f313434655e69a74d801ab0815acb77744df5869` | 74158 |
| Temp/m5_06_pro_review/fingerprint_verify.json | `1ba32041ee95ce42e23ccae8b488cf8cf7fa68374e7f27b9b9c0684c1230f6a2` | 7438 |
| Temp/m5_06_pro_review/cancel_probe_ready_rv2.json | `53a2ba04df44bf587e9327d8228781ddb2b1b3f81c21ebe1ae889dd9bf417cfa` | 143 |
| Temp/m5_06_pro_review/download_report_ct_a8de24796fdf4964.md | `754f2d6a659e6bcc63ece535587a4fe22cdf4efbd8d105d58ea0fbec40f538a4` | 2857 |
| Temp/m5_06_pro_review/verify_artifact_index.py | `6e8f46a490f93ce12e1a16926d1bbcff7b80cedfee419250e8dcb772a9aef345` | 3104 |

不绑定：M5_checklist / HANDOFF / leader / m5_status / currentpointer / 本轮状态回执 / 动态 ledger。身份回执与 flash 失败回执仅文本引用，不入指纹。

