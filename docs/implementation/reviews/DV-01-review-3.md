# DV-01 定点复审（DV-01-review-3）

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`，实际回合 **10**（公开边界采样佐证）
- 作者会话：`session-417bdda1-37df-4c0c-a0fb-7da141c99185`，CLOSED **17**
- 报告：`docs/implementation/DV-01/revision4/execution_report.json`
  SHA256 `dc2788a4c359c9cbc1cb197c1aace909158293de80fba1a8db0e0f5597f6da66`
- 停写清单：`docs/implementation/runtime/DV-01_stopped_manifest_r3.json`
  SHA256 `60bede56a3279666aece16795c9cdfb564cf01ede48c924180f87424b434fe11`（4 项逐一实算相符）
- **判定：pass（无阻断）**——review2 唯一阻断 BLOCK-4 修复成立；基线与全部前轮负面结论按 SHA 绑定保持。本审批**不批准候选切换/激活**。

## 一、BLOCK-4 修复核验（通过）

1. **ReleaseExecutor 全仓 0 处**（etl/+services/ 实测），addendum §A 订正说明之外无残留引用。
2. **§B 实有符号清单逐一比对实码相符**：35 个顶层符号/行号（ReleaseError L97 … assert_target_writable L1120）与 `etl/d06_release.py`（`a2d41b65…`）实查一致；模块常量 STABLE_VIEWS=5 / SWITCH_VIEWS=4 / FOLLOW_VIEWS / PHYSICAL_23 / `CAND_DB_RE=^commerce_dw_cand_g[0-9a-f]{12}(_r01)?$` 实查一致。
3. **§C「不可直接复用」声明全部属实（实码抽查）**：
   - `_classify`(L647) 硬编码遍历 SWITCH_VIEWS(4)；
   - `plan_new_defs`(L300) 硬编码 4+1 且改写后引用 ∉ internal/cand_db/PHYSICAL_23 即 ReleaseError；
   - `apply_switch`(L436) 硬编码 SWITCH_VIEWS 且**内部直接置 `journal["state"]="released"` 并写 active dv/physical_db**——即旧 run_publish「切换即开门」的内部时序，实证存在；
   - `restore_from_journal`(L418) 硬编码 STABLE_VIEWS、仅视图+pointer；
   - `converge_closed`(L675) 默认 fetch_view_defs(5)+_classify(4)，unknown 拒覆盖。
   因此新协调器不复用 run_publish/run_recover/run_rollback、新写 `_ext` 系列的方案与实码约束一致。
4. **§D 逐步分叉正确**：`apply_switch_ext` 只切视图不改 state（修正旧内部开门时序）；released/pointer_write/gate_open 仅在 S6「gate 仍关」核验（9 视图依赖图、八项指标 must-equal、DWD-vs-D04 diff==0、index_ready=800、四 gate bound 字段）全部通过后执行；journal 备份全部旧字节原文；独立 state_dir 不写 D06 目录。旧 run_publish 对旧 manifest 行为不变。
5. **§F root 决策纳入**：物理致变器（load_ext 字节、渲染 DDL 结果字节）进 dv_ext 键集；implementation_inputs 每键必须存在且==当前文件实际 SHA、与整套预期键集逐项相等（**不能把键存在当字节相符**）；九源精确全集（键集==precheck 9 表名、逐表 sha==big_data csv==precheck actual，多/少/不符即拒）；GENERATIONS 维持不增。

## 二、保持核验

- review1（fail，BLOCK-1/2/3）与 review2（fail，BLOCK-4）两次负面审批**原字节未动**（0c6f4689…/f5fd35d0…，作者引用与实算一致）。
- 作者首版工件、revision2 8 件（preflight `6ef25c6f…`）、revision3 关键件全部 SHA 保持；前轮复算按 SHA 绑定复用（`independent_dv01_recompute.py` `69fdfb92…` / `.json` `8055d4d6…`），本轮未新增查询、未重复未变基线。
- 基线数字引用保持（99,441/98,673/768；113 全部 rep<MAX；14,494 vs 14,437；57；547；M13 96,470/6,534）。

## 三、结论与边界

- **候选构建（DV-02，仅隔离构建）**：设计前提（版本化新增实现、写前锁定扩展身份、旧入口不可达、隔离命名空间与注册表方案、九源/真表强校验）在 revision3+revision4 设计层已闭合，可按 DV-02 执行。
- **发布/激活**：§G 五项演练阻断（_ext 系列未实施、corpus/index/KB 重绑定未演练、9 视图跨依赖切换与门关核验未演练、回退核验与业务入口复验未演练、碰撞/停机/重跑未演练）**全部为发布阻断**——禁止激活与任何生产视图/pointer 写入，直至演练闭合并另行复审。
- 非阻断遗留：别名 multi_orders 命名、score_valid 语义标注、NULL 分支未实测（沿用前轮记录）。

## 收尾

- 写入仅 `docs/implementation/reviews/DV-01-review-3.{json,md}` 与 `Temp/dv_review/DV-01/review3/**`；未改作者报告/脚本/旧证据/门禁/前两次审批；无写 SQL、无服务启停、无 git 提交、无覆盖旧输出命令。
- fingerprints 全部实算纯 64 hex（含作者全部停写工件、停写清单、独立复算 .py/.json）。
- **verdict=pass，STOP WRITING，CLOSED** —— 待 root 实算指纹签收；本通过不等于候选切换或生产上线批准。
