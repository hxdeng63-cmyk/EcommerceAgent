# M5-01 执行报告 v2（B-1 修复版）

- 报告版本：**2**（权威=execution_report.json；本 MD 由 v2 生成器从当前 JSON 权威字段渲染）；generated_at_utc=2026-12-04T19:51:42Z
- ready_for_review=**True**；NOT self-approved；等原独立 pro 复审；未开始 M5-02
- 执行者：原生 DSH pro 执行者 B（同会话续办修；origin receipt=hub-1-mx8glc7j/session-598c98bb…；无新 spawn job）

## 修复历史（诚实）
- M5-01-review-1 verdict=changes_requested（唯一真实阻断 B-1；NB-1..NB-5 非阻断），报告绑定 9bbe3aaa…(13452B)——原字节已归档（root 快照 M5_snapshots/M5-01/before_repair_review1 与本侧 Temp/m5_01_repair_v2/archive_v1 双保留）
- v1 曾把 m4_review_evidence_readiness 的 registry 时点文本（空表/NOT READY/G4 未放行，captured_at=2026-12-04T12:59:40+08:00，早于索引发布）当现行事实发布——真实过期知识，本 v2 真实修复，不倒写历史
- v2 修复：readiness 条目历史断言标注 captured_at 语境 + 当前事实（pointer seq=2/b80e9cc0…/800 与实时只读观测 index_ready=1→800、text_ready=1→800，observed_at=2026-12-04T19:48:44Z）+ G4/交付工程状态引用；远端旧 chunk 按 stray 协议删除、新 chunk 唯一回读确证

## 当前状态
- KB：28 条目（schema12/metric11/method5）；manifest `6fc93719…`；current seq=**4**（gate open；journal seq 1/2/3/4 单调）；binding `00068f18…`
- 验证：views **12/12**（operator 表代理读 n==pointer 800）；smoke **4/4**（含 readiness 历史/当前分离）；离线 **12/12**（NB-3 新增用例）；重发布 already_current；旧 KB/M4 与 pre/turn21 逐项一致

## 命令（v2 回合）与退出码
- `归档 v1 原字节 18 件+archive_index（Temp/m5_01_repair_v2/archive_v1/）` → exit 0；
- `python scripts/knowledge/m5_build_entries.py（含 index_ready/text_ready 只读观测，≠800 即失败）` → exit 0；manifest 6fc93719…；观测 index_ready=1→800、text_ready=1→800（observed_at=2026-12-04T19:48:44Z）（迭代1 AttributeError（g4_gates 为 str 列表）/迭代2 ModuleNotFoundError（services 路径）/迭代3 g4_gates 实为 dict（bool 值）→ 改 dict 计数后过；readiness 正文渲染三次迭代如实）
- `python scripts/knowledge/m5_publish_kb.py publish` → exit 0；seq4：readiness doc stray 删 1+新加 1；其余 27 复用；新 binding 00068f18…（迭代1 CHUNK_RECONCILE_FAILED good=0/stray=1——DELETE body 形态错误（裸列表；服务端期望 chunk_ids）被 fail-closed 拦截（gate 未动），修 body 后干净成功——fail-closed 语义实战有效）
- `python tests/commerce/test_knowledge_release.py` → exit 0；12/12（NB-3 新增多 good fail-closed 用例）（DELETE body 修正同步 fake 后全过）
- `python scripts/knowledge/m5_publish_kb.py publish（重跑）` → exit 0；already_current remote_mutations=0
- `python scripts/knowledge/m5_publish_kb.py smoke` → exit 0；4/4（含 readiness 历史/当前分离断言）（历史语境校验两轮迭代（历史定义行/禁令行放行）——校验器bug非KB内容问题）
- `python scripts/knowledge/m5_publish_kb.py verify-views` → exit 0；12/12（NB-2 强化：代理读 n 对照 pointer 800）（首轮 2 表 count=99224≠800——IS NOT NULL 口径错，改 index_ready=1 后匹配）
- `python scripts/knowledge/m5_publish_kb.py postcheck` → exit 0；旧 KB/M4 计数与 pre/turn21 完全一致
- `重建契约样例 knowledge_query.example.json（当前 seq4 实况检索回读）` → exit 0；

## 远端调用（v2 回合）
- 变更型：POST chunks=1、DELETE stray=1、POST datasets/docs=0——零未确证变更；一次 DELETE 未删（body 形态错）被回读捕获 fail-closed（真实史实）
- 读取类：datasets/documents/chunks 列表（类别级如实描述）+ retrieve 4 次（只读）

## 已知限制（NB-1 订正）
- NB-1 订正：smoke 当时 similarity 读数为 0；其他实测可为非零（本审 v2 复测 readiness 命中 similarity=0.438，review-1 实测 0.215-0.415）——字段视实际响应，缺值 null 不写恒 0；映射待 M5-05 复核
- documents/chunks 列表 page_size 上限 100/50：当前 28 条目余量充足
- operator 表无 app 直查授权（设计）：代理核验证明强度=v2 视图可查且计数==pointer 期望，非直查基表完整 Schema
- rebind/rollback-drill 仅本 KB namespace 状态机演练
- pytest 包未装：测试经等价直接 runner（12/12）
- M5-00 NB-D 标签清理（00 所有权）仍未动

- 安全扫描 findings=**0**；artifact_index 16 件实算 + v1 归档 9 件绑定
- publication_scan 于本 MD 之后独立生成（绑定本报告 sha，无自指）
