# U2-03 执行报告 rev3：I-1 supersession处置+语义回归（turn23；unblock）

- 执行者：session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf，**actual_execution_turn=23**（前次 CLOSED22；I-1 经 C23 独立 PASS 的 reviewed-evidence supersession 正式处置：adopted a1c04729…→39149597…，reviewSHA 144dcd42…，baseline exit0 恢复；原字节永久loss如实）；非自审批。

## ✅ I-1 处置（rev3）：resolved_by_reviewed_evidence_supersession
- resolution.json adoption=adopted；C23独立fresh 20/20（仅tmp_root异）；old hash/签名永久保留；checker零放宽；baseline exit0（645+9）。原字节未找回=永久loss局限如实。

## ⚠️ I-1 B22态（历史，原样保留）
- 搜索链6源+可行性分析见 recovery_candidate.json（M4先例时间戳枚举对mkdtemp 62^8不可行；无候选交root）；原路径未写回；baseline维持exit 1。

## ⚠️ 事故 I-1（B21原始陈述，原样保留）
本轮守卫回归重跑 ledger 绑定探针 probe_u2_01_clarify_gate.py 时原地覆写其绑定证据文件 docs/implementation/U2-01/probes/evidence/clarify_gate_result.json（绑定SHA a1c0472951d72e8cd705d762bca586f66c79db500c7f4ab2b346207fe1ca6132 → 当前 391495972eba…；该JSON含随机tmp_root字段，原字节无法本地重建）

- 原因：探针输出含易变字段（tmp_root）且复跑覆盖绑定路径——探针重跑纪律缺陷（应写新输出路径）
- 处置：如实升级root：不伪造字节、不改ledger；ops/dsh/u2_gate.py baseline exit 1（Unreleased U1 source change: …clarify_gate_result.json）——需root从其收口时权威归档恢复或裁定处置；869绑定项中仅此1项失配（另2项runtime/specialists为已授权U2-03演进态）

## 渲染完成（rev2新增）
- 7 PNG：WS36物理页1/8/9+WS38物理页1/8/11/12（pypdfium2经root bundled runtime；页总数45/39复证；逐PNG SHA入 render/render_manifest.json；完整整页未裁剪未OCR；物理页/印刷页口径区分）。
- **registry语义修正**：IBGE PMS表头=Volume|Receita Nominal——−3,8/+6,6 均为Volume指数环比（标题同证），rev1误标nominal已改；并列列−3,7/6,4为名义收入环比不得混标；Webshoppers实绩vs预期vs 1S期别已分列。

## 渲染完成（rev2新增）
- 7 PNG：WS36物理页1/8/9+WS38物理页1/8/11/12（pypdfium2经root bundled runtime；页总数45/39复证；逐PNG SHA入 render/render_manifest.json；完整整页未裁剪未OCR；物理页/印刷页口径区分）。
- **registry语义修正**：IBGE PMS表头=Volume|Receita Nominal——−3,8/+6,6 均为Volume指数环比（标题同证），rev1误标nominal已改；并列列−3,7/6,4为名义收入环比不得混标；Webshoppers实绩vs预期vs 1S期别已分列。

## 原件核验（7/7）
7/7实物SHA+bytes重算即核（ABIN 264339B/797740b5…、IBGE maio 63972B/80429323…、junho 66596B/05acf8b1…、ipca 112330B/b5a49d38…、iab页 107694B/c3ecb55d…、WS36 1,959,518B/a87327d1…45页、WS38 1,948,954B/9872e7d3…39页）

日期字段：JSONLD datePublished=2024-12-23T18:20:28+00:00 / dateModified=2026-10-26T09:14:54+00:00（页面内嵌结构化字段，offset留证）；p.data发布行13/07/2018 09h00；对比表Maio18/Abril18*=-3,8（offset留证）；junho=6,6@14/08/2018；IPCA 3,75%@11/01/2019；WS36/38/iab published_at=unknown如实。渲染缺口：PNG渲染缺口：venv无PyMuPDF/pdfplumber/pdftoppm（仅pypdf+pillow），按指令不新增依赖——页级证据=pypdf文本+原采集逐页提取JSON（extraction/*.pages.json）

## 生产集成
- registry 7 docs + 白名单helper + specialists确定性路由/pack级引用 + runtime research模式sources直达HTTP（RT07/RT08/CE05/CE07实证）；fact_guard/response零改。

## Checks（全部 pass）
- **originals_verification**：7/7 SHA+bytes+页数；日期字段自原件定位；unknown如实
- **guard_regressions_zero_network**：U2-01澄清门20/20+U2-02 B1负控15/15+期权威25/25+缺plan权威14/14全保持（clarify gate/B1/行级期/缺plan不猜最大月）
- **real_ce03_guard_anchor**：单月原题1轮：guard published 133行全verification_ok、m11 BRL 65行Decimal和==856077.86（U2-02保护在U2-03代码下保持）
- **real_research_suite**：RT07✓(ABIN+IPCA本地引用+web)/RT08✓(WS38+WS36)/CE05✓(-3,8%+发布日期+IBGE源)/CE07✓(核验+细节差异诚实)/CE04✓(无专门指引页如实说明=缺证不退化)/CE03锚✓；RT10/CE01混合案三次尝试：首两次mode=conversation误路由纯commerce（1空答1failed如实保留）→按formal原形态mode=supervisor复跑→双agent正确路由+2000字合成答（结构化sources透传见局限）

## 分母
12次真实HTTP尝试（12×200、1次产品failed态如实）；混合mode勘误按formal原形态修正（先前尝试保留）；retries=unknown。

## rev3 语义回归
- RT07（formal原形态）+CE01（supervisor）最小回归：attempt1 发现真实缺陷（registry事实未入叙述白名单→verification_failed）→runtime白名单纳入local_sources（授权内）→attempt2 RT07 published+CE01 published 4行（真实Doris ReportSHA/FactRefs守卫通过）。两棵树+全部迭代保留。
- **SQLite对齐（实现事实）**：14次真实HTTP尝试 vs unified_turns仅3行/16conv——research/supervisor模式不落turn store（如实）；HTTP响应JSON 14/14为主要记录。
- 根JSON文件/覆盖turn/持久化turn/conv四口径分列沿用；旧阶段46/36与本阶段14独立不混。

## blocked 状态（已解除）
- rev3：I-1 supersession处置完成、baseline exit0、ready=true；原48完整复验留待本项有效pass之后。

## rev3 语义回归
- RT07（formal原形态）+CE01（supervisor）最小回归：attempt1 发现真实缺陷（registry事实未入叙述白名单→verification_failed）→runtime白名单纳入local_sources（授权内）→attempt2 RT07 published+CE01 published 4行（真实Doris ReportSHA/FactRefs守卫通过）。两棵树+全部迭代保留。
- **SQLite对齐（实现事实）**：14次真实HTTP尝试 vs unified_turns仅3行/16conv——research/supervisor模式不落turn store（如实）；HTTP响应JSON 14/14为主要记录。
- 根JSON文件/覆盖turn/持久化turn/conv四口径分列沿用；旧阶段46/36与本阶段14独立不混。

## blocked 状态（已解除）
- rev3：I-1 supersession处置完成、baseline exit0、ready=true；原48完整复验留待本项有效pass之后。

## 局限
- supervisor混合路径结构化sources透传未达（子层ToolMessage summary不含pack形态）——research-mode已全通；混合答文内引用来源（2000字合成答），结构化面待后续演进
- PDF关键页PNG渲染缺口（无渲染器；不新增依赖）——页级证据以pypdf文本+既有逐页提取JSON承载
- WS36/WS38/iab的published_at未定位→unknown如实
- I-1事故致baseline exit1——本阶段不能声称门禁exit0；修复依赖root恢复权威字节
- 旧本地快照与live截短HTML非同版本纪律保持；历史快照读取未冒充本轮HTTP成功


---
record_fix_rev2.py 生成；changed_files/SHA 见 JSON（含渲染PNG逐件、recovery_candidate、turn21归档16件）。


---
record_fix_rev2.py 生成；changed_files/SHA 见 JSON（含渲染PNG逐件、recovery_candidate、turn21归档16件）。


---
record_fix_rev3.py 生成；I-1 resolution/review/proposal SHA 与新旧源演进见 JSON。
