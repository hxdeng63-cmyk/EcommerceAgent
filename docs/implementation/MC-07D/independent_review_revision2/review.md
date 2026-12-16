# MC-07D 修订2 独立评审（review_id: MC-07D-review-2）—— 仅闭合 NB-3 描述块守恒
- verdict: **pass**（NB-3 闭合确认；通过范围不变：MC-07D 新组件离线可装配图链；不含默认 chat8/20、KB 兼容/发布、完整 V1）
- reviewer_session: session-3e229c1a-c0bf-4d73-8565-145bd3d6c726（yijing/glm-5.3-flash/flash，actual_turn=4）
- producer_session: session-b99909a4-f626-4589-ad20-0b92c54829a8（nativePro，actual_turn=5，CLOSED 停写）
- r2 冻结锚：execution_report 535018c4...1fe64；stopped_manifest_r2 9e0020de...10b7a（41 件）；scope 0c5037e2...2a8ea；旧2源 manifest 7f70458a...c370a
- original_business_evidence_reused_from：首审 review.json（f07833e2...ba31f，reviewer_actual_turn=3）；root 拒收记录保留（04c86feb...4a00）

## 一、根主张独立复核
- 4 个冻结件精确字节匹配；r2 manifest 41 件 + 562 immutable witnesses 全字节匹配。
- r1 301 冻结集保持：除恰好 2 个被改源（metric_graph.py / test_metric_chain_integration.py，其 r1 旧字节在 revision2_source 归档且 SHA 与旧2源 manifest 相符）外零漂移；首审 51 指纹中 49 个仍现场验证通过、2 个漂移项有归档；首审 review.json 本体字节未动。
- **AST 精确 delta**：metric_graph.py 19 个既有函数全部相同，仅 validate_metric_surface 重写；新增模块级私有纯函数 _same（严格递归相等）且仅被该函数调用；零删除、imports/常量/docstring 不变——真值与 SQL 未扩改。测试文件纯新增 6 个守恒测试，零改删。

## 二、NB-3 攻击重放（43 例，深拷贝隔离）
- M19 块 13 例：source→human_gold/rules_v1、measure/theme/rules_sha/run_id/binding_sha/multi-label/statement 篡改、缺块/缺键/多余键、env provenance source/rules 篡改 → DESC_BLOCK_MISMATCH/DESC_BLOCK_MISSING/DESC_BLOCK_MISSING_KEY/DESC_BLOCK_UNKNOWN_KEY/M19_PROVENANCE_IDENTITY_INVALID 全部 fail-closed。
- M10 块 8 例：policy/base_period_ym/series_window/min_orders 篡改、缺块/缺键/多余键、env policy 漂移 → 同类拒绝（M10 常量交叉核对 core8 签收值）。
- M11 同类守恒已实现 4 例：denominator/d07_sha/多余键/env d07 篡改 → 拒绝（d07 引用与签收文件 SHA 现场核对）。
- 伪注入 5 例：非对应 metric 注入 m19/m10/m11 块 → DESC_BLOCK_NOT_ALLOWED_FOR_METRIC。
- 正向 9 例：真实形状（含 M19 theme=None、非对应块=None）全部通过，未一刀切拒绝；原始 pin 不弱化（env source/registry sha/rows 篡改仍被原检查拒绝）。
- 纯度 9/9：注入后快照→调用→比较，validator 不改任何输入。
- Markdown 字段守恒覆盖：report 渲染使用的 m19{measure,source,statement,theme} 与 m10{policy,base_period_ym,series_window} 全部落在守恒键集内；期望块由 env.params/raw provenance/签收常量衍生（不从 surface 复读）。

## 三、本轮自有真实 SQL（3 例新图）与复用区分
- M10 2018-06 / M19 theme_share 2018-06 / M19 coverage 2018-06 经修后链真实运行：complete_verified、描述块守恒、report/projection/guard 全过、markdown 标签正确、checkpoint 重开成功；theme_share 和 1.0683453237410072 与 MC-07C/actual3 已签值相等；coverage 278/2672/0.10404191616766467 相等；M10 min_orders=30 == 签收 core8 常量。
- 复用（作者 r2 报告测量 + 首审已签 env 作攻击基底）与本轮新 SQL 严格区分；未把重放标为新 DB。

## 四、测试与终态
- 作者更新后集成测试 21/21 通过（FIXTURE 进程内改到本 cwd revision2/f；含 6 个新守恒测试；旧 75 套件未跑；旧测试零改删）。
- 终态完整性 607 项（4 冻结 + 41 件 + 562 见证）全部未变。

## 五、结论与边界
- NB-3 **闭合**（见 nb3_closure）；blocking=[]；non_blocking 保留 NB-1（MC-07C loader 未知参数缺口未改）与 NB-2（MC-07C 作者 manifest 坏引用未改）——不假称已修。
- local_default_metric_coverage=8/20；default_chat20_implemented=false；runtime_compatibility_approved=false；local_release_approved=false；production_deployment_required=false；full_project_complete=false。
- 只签实际窄修组件；完成即停写，root 签收后推进。
