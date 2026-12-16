# D06 transform 修复替换稿——集成说明（短）

- 位置：`C:/Users/Administrator/AppData/Local/Temp/codex-collection-workflow/D06_transform_patch/`
- 内容：`d06_transform_dq.py`（完整 drop-in 替换稿，CLI/连接/转换语义不变，A1–A11 全修复）、
  `test_d06_transform_patch.py`（隔离纯函数测试）、`integration_notes.json`（契约细节）、本文件。
- **测试结果（真实命令与输出）**：`python -X utf8 test_d06_transform_patch.py` → **35 PASS / 0 FAIL, exit=0**。
  系统解释器即可跑（纯函数）；真实 ETL 必须项目 venv（main() 对缺驱动强制拒绝）。
- 唯一权威结果 schema：`reconciliation.metric_checks[9×canonical_metric_id]={actual,expected,match,evidence}`；
  旧字段（m01/m02/m04/monthly_vs_oracle/m10_2018_08）保留为兼容镜像，不作门禁。
- 门禁：`gate.publish_allowed = all_dq_ok && 9项全match && !dq10_pending`——pending 恒 False（T7a 实测）；
  exit：0=全过（可 pending）/2=任一失败缺项/1=身份·manifest·active 拒绝。driver 以 publish_allowed 为唯一依据。
- release 接口契约（给另一 pro）：可选状态文件 `docs/implementation/runtime/D06_release_state.json`
  `{state, active_db, published_candidate_dbs[], window_id}`；transform 拒绝：主库、非当前代次候选、
  WINDOW_OPEN/PUBLISHING、active_db、已发布候选（T9a–f 实测）。字段定名后回改 `check_active_protection` 单点。
- dq10 移交字段：`res["dq10"]["handoff"]={db,data_version,batch_id,manifest}`；dq10 模块同快照两遍实测。
- 身份不变式：`identity_d06` 未改；替换稿改变 transform 语义 hash → 新 dv → 新候选代次 → 需真实重载
  （resolve_loaded_target 拒旧混用，无绕过）。
- **mock 边界（如实）**：隔离测试证明比较/门禁/拒绝逻辑，不证明 SQL 语义（M15 ROW_NUMBER CASE 排序、
  分厘守恒、geo DECIMAL(20,15) 边界等）——集成冻结后须实库跑 + 独立 Doris 对账；任何实库 DQ/对账失败
  非零退出拒发布。
- 未宣称：实库通过/D06 完成/G2/任何 reviews 或全局文档变更；未触碰 workspace、shared .venv、DB。
