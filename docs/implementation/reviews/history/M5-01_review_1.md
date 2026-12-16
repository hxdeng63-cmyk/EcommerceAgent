# M5-01 独立审批（review-1）

- review_id：**M5-01-review-1**（权威=同目录 M5-01_review.json；本 MD 同源）
- 审定时间：2026-12-04T19:43:30Z；绑定报告 execution_report.json = `9bbe3aaa01393666e34f0da921a8a47f9133fc0af13296c39cc4153e9c24b586`（13452B，==root 指定值）
- 审批者身份：root 真实回执 `runtime/M5-01_pro_review_dispatch.json` = hub-11-mx9dudsw / session-49fd7827-9321-442e-b62d-5888863d7a33，tier=pro，glm-5.3-flash（yijing）；作者=执行者 session-598c98bb…（origin hub-1-mx8glc7j，closed turn=22），会话真实分离。flash 前轮 hub-10-mx9dtzyc 真实失败 quota_exhausted 未写审批；runtime/M5-01_review_completion.json 为该失败回执复制件，不构成有效完成回执。

## verdict：**changes_requested**（1 项真实阻断 B-1）

## B-1（阻断）：`metric:m4:m4_review_evidence_readiness` 条目以过期静态 registry 文本冒充当前状态
- KB 正文宣称：『本阶段为空表 → index_ready=false、text_ready=false，如实标注 NOT READY；**G4 未放行**』——来源为 M4 v2 registry（captured_at=2026-12-04T12:59:40+08:00，早于 M4-05 索引发布 14:58:12+08:00）。
- 本审批者只读实测（19:41:29Z，Temp/m5_01_pro_review_r1/doris_probe_results.json）：`m4_v_review_evidence` **index_ready=1 → 800 行、text_ready=1 → 800 行**；M4-06 冻结报告 `g4_all_pass=true`（9/9 gates）、M4 交付 summary 全 pass、pointer 800/800 released（1dd2efcd… 零漂移）。三条状态声明全部过期。
- 正是任务书『静态旧 readiness 不当当前状态』所禁形态；不修复则 M5-03 Planner 会把 NOT READY/G4 未放行当现行 KB 结论消费。
- 复现：只读 `SELECT COUNT(*) FROM commerce_dw.m4_v_review_evidence WHERE index_ready=1` → 800；`CommerceKnowledge().query('metric','评论证据索引就绪状态')` 返回含 NOT READY 正文。
- 最小修复：构建器对该类 captured_at 时点状态文渲染为『历史状态（截至 captured_at）』+ 追加以 M4 pointer 为准的当前事实行（不虚构数值）→ 重建 manifest → publish（幂等机制已证，产生新 binding/seq4）→ smoke 重跑 → 报告/扫描/指纹全部重算重绑。影响面：仅本 KB namespace 状态与报告重绑，不触碰旧 KB/M4/生产/契约。

## 真实通过面（本轮逐项实核，非复述作者）
- **内外层 SHA**：外层报告==root 指定值；artifact_index **16/16** path/sha/bytes 实算全一致；security/publication 扫描绑定核验一致；MD 同源。
- **预审冻结快照**（M5_snapshots/M5-01/review1，36 件）与当前文件逐 SHA 一致——无生成后漂移，旧绑定有效。
- **baseline93**：root pre_dispatch_snapshot 93/93 零漂移零缺失（旧 core 源码零漂移）。
- **来源链**：manifest 9 来源绑定与当前文件一致；m4 pointer=1dd2efcd… 与 M4-06 冻结绑定一致；28 条目 content sha 全复算一致；content_binding=82c64859… 复算吻合；journal seq1/2/3 单调自洽。
- **数据语义**：12/11/5 条目逐一核对；d07/m4 前缀分离、m13 双条目独立、原编码与 metric ID 分列（m01_monthly 标注扩展 ID、M4-EV 为证据 flag）；排除项落实（无评测题/答案/oracle、无 M4-05 案例、无旧 MySQL/9CSV）；DWD MAX 仅诊断列、明令禁止当口径；KB 粒度数字（96478/96476/96470/missing_delivered=8）经当前 Doris 只读实测全部相符；视图列集 7/7、17/17 与 manifest 全等。
- **真实检索（独立 4 新问题，非 silver）**：全部真实命中且每条目 body sha==content_sha==manifest 三重回核；范围外问题仅返回本 KB 条目（零旧库泄漏）；输入负例 BAD_KNOWLEDGE_TYPE/EMPTY_QUESTION/BAD_TOP_K 显式拒绝。
- **故障注入**：离线 11/11 独立复跑通过（fake transport，零真实网络/零生产写入）；未知 outcome 三面『回读唯一确证→采用，否则 fail-closed 不盲发』代码审读一致；幂等 already_current remote_mutations=0；rollback-drill 仅同内容回指、seq 单调、NO_PRIOR_BINDING 如实；reader 四重拒绝链+越界 fail-closed、无旧 KB 兜底路径。
- **隔离与不变**：turn21 清单 5 旧 dataset ↔ post 完全一致（M4 800/800）；测试 tempdir+monkeypatch 零生产写入；所有权内新增、00 三契约未改；M5-00 前置 pass 绑定核验（32e4cd4e…）。

## 非阻断发现
- NB-1『similarity 恒 0』表述与实测矛盾（同一调用路径实测 0.215-0.415 非零；契约样例本身记录 0.449/0.445）——正确性由 sha 回核不受影响，建议随修复一并改措辞。
- NB-2 verify-views 对两张 operator 表的投影代理检查 `ok=bool(rows)` 对聚合 COUNT 恒真（未读 n、未比 800），实际仅证 v2 视图可查询；建议读 n 并对 pointer 期望 800 核对（探针已证可行）。
- NB-3 多对象 fail-closed（同名>1 / 多 good）代码存在但离线测试未显式覆盖；建议补用例。
- NB-4 pre_publish_datasets.json 采集于 rebind 前（非首次发布前），命名易误导；零漂移链条仍成立（与 turn21 清单逐项一致）。
- NB-5（informational）publish 先写 current 后写 gate 的窗口内 reader 按 seq 不一致 fail-closed——安全方向，记录在案。

## 分列声明
- **真实服务调用（本轮审批者）**：RAGFlow 只读检索 4+负例 3（零变更）；Doris 只读 SELECT 9 条。
- **模拟注入**：仅离线 11 测试（fake transport）——不冒称远端机制实测；远端机制由真实回执+journal+状态文件交叉核证。
- **新跑 vs 复用**：新跑=全部探针/复跑/实算；复用（核 SHA 后采纳）=turn21 清单、M4-06 冻结绑定、作者 verify/smoke 文件、M5-00 前置 pass。
- **未做**：未重放任何真实 POST/DELETE（避免远端变更）；未重跑 147 全套/ETL（无关）；RAGFlow 原生 metadata_condition 未实测（本 KB 设计不依赖、任务书禁假定）。
- **前轮字节**：M5-00 review 及全部 history 原字节已先备份至 `Temp/m5_01_pro_review_r1/prior_reviews_backup/`；本审写入为新文件，零覆写。

## 结论
除 B-1 外，本阶段机制、版本链、幂等、fail-closed、隔离、安全与接口契约在本轮证据下真实成立。B-1 修复并重发重绑后，由 root 再派独立复审；是否放行 M5-02 由 root 决定。

—— 独立审批者（hub-11-mx9dudsw / session-49fd7827…），2026-12-04T19:43:30Z
