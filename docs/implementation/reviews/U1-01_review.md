# U1-01-review-2（root记录性拒绝后的完整重录 · pass）

- reviewer: C · session-39801f0a-6649-41a9-829c-9761c8871f5c · flash · actual_review_turn=7
- 前次: U1-01-review-1（turn6, verdict=pass）被 root 判 rejected_record——REVIEW-FP-TYPE（fingerprints 含说明性 note 而非 path->64hex）与 REVIEW-TREE-COVERAGE（26 真实树文件缺 24 个直连SHA）。两个事实均保留：review-1 技术pass为已记录独立发现、root记录拒绝成立；原字节 1d57d6ae94d8cb3a94ec6452aba16b43796b9375af80da310ffee7981893900c 未动，本版不追溯放行旧版。
- 修复（仅记录本体，A4报告/生产/真实证据不变）:
  1. FP-TYPE → fixed：fingerprints 现为纯 path->64hex 映射，程序化从磁盘实测装载，说明移入 review_kind/limitations/evidence 字段
  2. TREE-COVERAGE → fixed：26 个真实树文件（DB/charts/events/checkpoints/reports）与 21 条 changed_files 全部直连实测 SHA（共 64 条）
- 执行者: session-0ff5c6be CLOSED turn4 · 报告 rev2 未变 sha=ffb3d39eba977d2e5ea781a3364abad5ff9874bc12862800ae3f03f613628c0e（本回合实算）
- 技术结论（沿用 turn6 未变 SHA 证据，不重跑）: B1/B2 闭合（13+17 checks）、真实桥接两会话各自成功、ID可追溯、容量2/FIFO/去重隔离独立复现、无绕持久层
- blocking=0；non-blocking=3（NF1 分母累加：2已核成功之外另2被探针中断任务应累加披露，不能总体冒称2/2，本轮统计限定=仅2条证据完整+1条归档A3可核；NF2 INTERRUPTED_ON_STARTUP 复用原因在掩码消息，U1-05 必须透出且不改冻结源；NF3 历史A3作者自报局限）
- 明细: U1-01-review-2.json（20219B；与 U1-01_review.json 等字节自检通过）
- written_at: 2026-12-07T11:07:02+08:00

—— Reviewer C · flash · turn7 · 停写
