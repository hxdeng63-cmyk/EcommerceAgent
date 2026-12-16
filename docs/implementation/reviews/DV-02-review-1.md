# DV-02 独立审批（DV-02-review-1）

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`，实际回合 **11**（公开边界采样佐证）
- 作者会话：`session-417bdda1-37df-4c0c-a0fb-7da141c99185`，CLOSED **19**（revision2；首版 CLOSED18 原件未改写）
- 报告：`docs/implementation/DV-02/revision2/execution_report.json`
  SHA256 `3dfddf142794ad5e83a42e023b49a3202f689b1fd2fb65f98bd8ab39e82ee0ac`
- 停写清单：`docs/implementation/runtime/DV-02_stopped_manifest.json`
  SHA256 `e8136c059170528a5d08420b00b6e30b4ec35fb35fc1555d97e5285fe83d2c7b`——**125 项逐一实算 0 缺漏**
- **判定：pass（无阻断）**。候选未激活；本审批不覆盖生产切换。

## 一、代码与运行边界

- **实现 SHA**：7 个 dwd_rep_d04/cand 实现文件当前 SHA 与 `final_candidate.implementation_inputs` 逐一相等（load_ext `69d11b9c…`、transform `ced814bd…`、identity_ext `12682ea6…`、verify_manifest_ext `0d2c27bb…`、dq10_ext `363bb389…`、cand client `a586e43c…`）；release_ext.py 不存在与 DV-01-review-3「未实施=发布阻断」一致（DV-02 无切换范围）。
- **运行 manifest**：`run_3bafae84d0fb/manifest.json`（`bba39105…`）db=`commerce_dw_cand_g514423729791`、dv_ext=`514423729791…63f0`（17 键扩展身份，≠active）、ddl_plan_sha=`001b2b14…`、sidecar `b0a85c6b…` 23 表（22 live SHOW CREATE + 1 候选渲染）。
- **负向路径**：rounds≠1 连接前拒绝（真实拒绝日志在档）；label=batch+dv12+table/chunk+chunk_sha16（同源不同转换/代次不误跳过）；INSTALL 全程 {TARGET_DB}=候选（SHOW 限定候选）；G10 建后复核实际拦下 3 次真实漂移；attempt4/5 作废件保留。
- **离线回归**：`tests.etl.test_dv02_isolated_build` **50/50 OK**（新输出目录）。

## 二、独立真实 Doris 对账（13/13，不同实现、既有运维只读连接、仅 SELECT）

- 对象 **26 = 23 物理 + 3 候选 M4 视图**；dwd_fact_order 唯一 99,441；dwd_fact_review（score_valid=1）review_key 全唯一。
- **候选 DWD rep_review_score(D04) vs active 视图 rep_review_score_d04：diff=0**；**新诊断列 rep_review_score_max vs active 旧 rep_review_score_dwd_max：diff=0**（读新列，无同字段自比较）。
- M16 **14,494 / 98,673**（orders 99,441）；M15 **98,673 / 4.0864**；M13 全期 **6,534 / 96,470**（2017-11 单月 904/7288/0.1240 亦在档）。
- **113 笔迁移**：rep_lower=113 / higher=0；方向 57/0。
- 业务子集：2018-06 6,167 / rep_ne_max=0；watches_gifts 非空子集一致。
- 证据：[independent_dv02_recompute.json](Temp/dv_review/DV-02/review1/independent_dv02_recompute.json)（SQL 原文+原始行+guard）

## 三、装载一致性与保留证明

- manifest 九源 logical=loaded=actual **逐表全等**（合计 1,550,922 行）；events 11/11 ok=true、loaded 为真实 FE 事务行数（无伪造 FINISHED）。
- active_data_version 未变（`b1bc516f…`/`gb1bc516f5a49_r01`）；**9 个 live 视图当前定义与 root prebuild 捕获规范化逐视图相同**、无一指向 DV-02 候选（ads_v_sales_overview 传递指向 active，报告直连/传递分列如实）。
- `u3_gate.py` pass（645/11342/approved U3-01..04）；DV-01 三次审批与 U3-04 adoption 在档。

## 四、root 预检四项关闭核验

F1 清单最后生成+逐项字节比对；F2 M11 直接对账 equal=true（1,273+74 行）并修正矛盾表述；F3 rounds 伪造回执分支删除+真实 FE 判定；F4 DDL 冻结计划+G10 强校验（实际拦 3 次漂移）。

## 非阻断与局限

- skip_reload 伪 ROW_COUNT_MISMATCH 标记如实申报（events.ok 为准）；是否后续修源留 root 定夺。
- 候选 m4_v_review_evidence index_ready=0（主库元数据表不在候选，仅用于 D04 对账）；commerce_etl GRANT 可见性留运维核查；NULL 分支由契约测试保证。
- 本审批不覆盖生产切换/激活/corpus-index 重绑定（DV-01-review-3 §G 演练阻断继续有效）。
- 写入仅 `docs/implementation/reviews/DV-02-review-1.{json,md}` 与 `Temp/dv_review/DV-02/review1/**`；未写库、未起停服务、未 commit、无凭据/PII 输出、未重放装载命令、未改既有输出。

**verdict=pass，STOP WRITING，CLOSED** —— 待 root 实算指纹签收。
