# D07 执行报告 v3（ready_for_review，未自批）

- 生成：2026-12-04T04:23:44+08:00；**报告版本：3（当前唯一 current；v1 与 v2 均已归档 history/ 并标 superseded）**
- 数据版本：`b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37`；物理库：`commerce_dw_cand_gb1bc516f5a49_r01`；gate：`open`
- 端点：5 个当前发布态稳定视图 + D07 自有只读投影 ads_v_category_monthly_d07（root 授权唯一新增；delivered 口径 M11 真实投影）；候选物理库/主库基表/历史库不可查
- 自有投影：`commerce_dw.ads_v_category_monthly_d07`（delivered 口径 M11；live 定义 sha `0c9dbb78a6509ad2…`；所有权=created；安装证据=`docs/implementation/D07/d07_ads_view_install.json`）
- Schema 注册表：`d07-schema-registry-v2`（sha `147213afc352bb84…`，绑定 DV `b1bc516f5a49736d…`）；Metrics 注册表：`d07-metrics-registry-v2`（sha `17ba7a05348a3fa2…`；契约 sha `e869e9d567ffe377…`）；M11 端点=ads_v_category_monthly_d07（delivered 口径真实投影）
- 解析器：30.37.0（requirements-d07.lock.txt；本机锁定实测；版本不符 fail-closed）

## 缺陷与修复（root 只读核验确认）

- **发现**：root 只读核验确认：monthly_analysis 与 metrics 注册表曾将已批 M11（delivered、price>0/M01 分母口径）映射到 ads_v_category_ranking（该视图只汇总 bridge_order_category 全期×全状态）；UNKNOWN 差 8808.65 不是允许误差；首版仅以不等断言+边界注记处理不足以通过
- **修复**：按收口指令实施最小 D07 应用读投影：新增自有视图 ads_v_category_monthly_d07（delivered 口径，语义严格取自冻结 transform m11 实算 L218-226 + bridge 定义 L632-643）；M11 全链路（注册表/模板/金标/markdown）改映真实投影；旧 ranking 改记独立诊断指标，不借用 m11 ID；旧报告/结果/探针归档 history/ 并标 superseded
- **防复发**：G12 误标回归金标：凡 metrics_used 含 m11 的意图，SQL 必须走新投影、绝不引用 ads_v_category_ranking；注册表端点=ads_v_category_monthly_d07

## review-1 增量硬ening（NB01-04 已闭环；NB05/06 保留边界）

- **NB01**：按真实继承 API 检测：30.37.0 实测 Unnest mro=Unnest→Expression→Func→Condition→exp.UDTF——全树 isinstance(exp.UDTF) 即拒（覆盖 Unnest/Explode/Posexplode/Flatten 等建模 UDTF 及未来新增）；Lateral 载体显式拒；另加受控约束「语句必须至少引用一个批准视图」（零来源构造一律 NO_APPROVED_REFERENCE）。非字符串特判/注释绕过；正常 SUM/CAST/窗口/CTE 经定向回归继续放行
  - 回归：tests/sql_guard 新增 6 例定向回归：裸 UNNEST、与批准视图混合、CTE 内嵌、LATERAL FLATTEN、零来源常量查询（拒）+ 窗口/CTE 正常形态（放行）；套件 36/36
- **NB02**：provenance 修订为精确事实：source_oracles.py（34cad05c…）与 brief.md（a35a0708…）与 runtime/D07_oracle_ready.json 收据逐字节相符；oracles.json 当前持久快照 31b8d595… 因重算时间戳与收据 b9eda11d… 不同，本报告绑定当前快照 hash，16 case 经独立源复算语义全等（D07_oracle_recompute_note 口径）
- **NB03**：execute_approved.registry_used 的 schema/metrics hash、路径、条目列表全部来自本次真实加载并校验的注册表（registry_dir or default），不再固定读默认目录；version/gate/契约校验保留未绕过；新增 S10 正向追溯回归（合法替代路径：同语义、字节不同→记录该路径与字节 hash 且查询放行），既有负向漂移（DV 不符/契约漂移）仍拒
- **NB04**：报告分列两套件计数：tests/sql_guard 拒绝矩阵 36 例（含 NB01 新增 6 例）；tests/monthly_analysis 37 例 = 业务金标 12 + 治理/安全/追溯 12（含新增 S10） + 独立 oracle 交叉 13。均为当轮实际运行输出（36/36、37/37），非沿用旧 30/36

## 真实命令链（exit 实录）

- `.venv/Scripts/python.exe -X utf8 scripts/smoke/d07_install_category_view.py` → exit 0；ownership=created；live_definition_sha256=0c9dbb78a6509ad2
- `.venv/Scripts/python.exe -X utf8 services/doris_client.py --capture-schema / --capture-metrics / --gen-docs` → exit 0
- `Temp/d07_verify_view.py（只读核验，经 guard+治理全链）` → exit 0；ALL_PASS=True
- `.venv/Scripts/python.exe -X utf8 scripts/smoke/monthly_query.py --all --out-dir docs/implementation/D07/reports` → exit 0
- `.venv/Scripts/python.exe -X utf8 tests/sql_guard/test_sql_guard.py` → exit 0；36/36 PASS（30 原例 + NB01 定向 6 例）
- `.venv/Scripts/python.exe -X utf8 tests/monthly_analysis/test_golden.py` → exit 0；37/37 PASS（业务金标 12 + 治理/安全/追溯 12 含 S10 + 独立 oracle 交叉 13）
- `.venv/Scripts/python.exe -X utf8 services/doris_client.py --selfcheck` → exit 0
- `（先前轮保留）--nl-eval LLM 意图理解测试` → exit 4

## 金标门禁（两套件分列，当轮实际输出；NB04）

- guard 拒绝矩阵（tests/sql_guard）：**36 例**——含 NB01 新增 6 例：裸 UNNEST/混合视图/CTE 内嵌/LATERAL FLATTEN/零来源拒绝 + 窗口/CTE 放行
- 12 项 100% 通过：可比月对（含两月品类金额/占比真实查询证据+Δshare 展示）、tail 月金额保留/mom NULL、缺月、稀疏月、UNKNOWN/未译 PT+flag 语义、粒度纪律（96476/96478/96470 分列）、M11 全期合计=13221498.11、证据形态、G12 误标回归
- tests/monthly_analysis 治理/安全/追溯 **12 例**（S1-S11：状态副本拒绝、注册表漂移拒、版本漂移丢弃、参数/未知问题、真实探针、S10 替代注册表路径正向追溯）——与 guard 套件计数分列（NB04）
- 13 项：C01/C02/C03/C04/C06 月度 headline、C05 缺月、C07/C08 全期标量、X07 UNKNOWN=170726.63+flag、C14 可比链 18 月、C15 23 月 coverage、X11 June 65 行/X12 July 67 行逐键金额占比、X13 全期正向核对
- oracle 溯源（NB02 精确事实）：精确事实：source_oracles.py（34cad05c…）与 brief.md（a35a0708…）与 runtime/D07_oracle_ready.json 收据逐字节相符；oracles.json 当前持久快照 31b8d595e27f8bfe… 因重算时间戳与收据 b9eda11d… 不同，本报告绑定当前快照 hash，16 case 经独立源复算语义全等（runtime/D07_oracle_recompute_note.json 口径）——不再称三文件 SHA 全同
- 复算边界：复算在本执行者证据目录副本上执行：source9_ok=true、16 case、crosscheck_diff_count=0；16 case 与收据版逐字节相同（仅 metadata 时间戳）；原始冻结副本未原地重算
- 不可由端点表达 case：C09/C10（M15/x01 两粒度——reviews 未由批准视图暴露）、C16（源行级）如实列边界（X10）
- NB05/06 已接受边界：NB05/NB06 为 D07-review-1 独立实测确认的已接受边界（保留，不扩改）：Doris 内建 system 元数据 Select_priv 存在（默认面，非 D07 引入），但 app 视角可见非系统对象恰为 6 个批准业务视图（候选物理库/主库基表/历史库不可见）；app 无 SHOW_VIEW_priv，live DDL 由管理侧核验 6/6 definition hash 逐字节一致；运行时以 SHOW FULL COLUMNS 字段/类型 + 版本校验兜底。未撤销元数据默认权，未新增 SHOW_VIEW 权

## 模板 vs 模型理解（分列）

- 模板：全部 model_invoked=false，调用链显式
- 模型理解：--nl-eval failed（端点不可达，calls=0）——独立分列保留，未通过也未冒称，不并入门禁；未重复调用

## 归档（superseded；机械取自 JSON superseded_history 及其引用 index）

- 原因：M11 误映射修复；旧 5 端点报告/结果/探针不再自称 current
- index：`E:\python\code\MultiAgent\docs\implementation\D07\history\superseded_index.json`（sha `87557820c838f27b…`，与 JSON 引用一致）
- 已归档（v1 与 v2 均在内，共 6 条）：
  - `history/execution_report_v1_superseded.json`
  - `history/execution_report_v1_superseded.md`
  - `history/readonly_grant_probes_5view_superseded.json`
  - `history/reports/`
  - `history/execution_report_v2_superseded.json`
  - `history/execution_report_v2_superseded.md`
- current 唯一权威：`docs/implementation/D07/execution_report.json`（本 MD 由该 JSON 机械生成；JSON sha `9c5eefa95e0b443f…`）

## 未执行/不冒称

- **ragflow_upload_vector**：未做 RAGFlow 上传/向量检索——本轮=「本地注册表/Schema 接入的受控闭环」；完整 M3 知识检索未完成
- **natural_language_sql**：未开放任意自然语言 SQL；模型未接入查询生成链
- **full_agent_chain**：未重构完整前端/任务系统；未接线现有数据库 Agent（后续接线须核对执行/列表/预览三入口与仍写 MySQL 的提示词）
- **m4_items**：物流差评与 500-1000 条评论硬过滤属 M4，未冒称
- **nl_eval**：LLM 意图理解 failed（端点不可达，calls=0）——分列保留，未重复调用
- **minimum_grant_reverification**：6 视图收窄态已实测（安装证据 11 探针 all_match）；information_schema/SHOW TABLES/SHOW VIEWS 形态未逐项实测（前置调研同标注）
- **six_kb_rebuild**：未全量重建六库
- **old_ranking_view_status**：ads_v_category_ranking 保持 D06 发布态原样可查，仅作独立诊断（全期×全状态，合计=13591643.70 为 DQ03 full 事实），不映射 m11 ID

## 保护边界

- D01-D06 已批源码/执行证据/manifest/pointer/gate/原 5 视图及其 23 物理表零编辑（仅消费）；源 9 CSV 与 D06 dataVersion 不改；原 MySQL/RAGFlow/Dify/17 服务/5 个用户 M 文件/reviews-global-HANDOFF-catalog/模型绑定零改动
- 未重跑任何 ETL/装载/发布；新增视图为只读投影，不修改候选物理数据
- 仅增授新视图 SELECT；不授候选基表、不恢复全库、无 SHOW_VIEW/管理权、无服务端 root fallback
- 故障注入全部 Temp 副本/依赖注入
- 本报告不构成审批；G3/D07 由 root 派独立 flash 裁决（review-1/review-2 均为独立 flash，非 root/辅助 oracle 生成者）。

## 交付件与证据（sha256 见 execution_report.json deliverables/evidence）

- services：`sql_guard.py`、`doris_client.py`、`monthly_analysis.py`、`d07_category_monthly.sql`
- cli：`monthly_query.py`、`d07_install_category_view.py`
- knowledge：`d07_schema_registry.json`、`d07_metrics_registry.json`、`schema_metrics_doc.md`
- tests：`test_sql_guard.py`、`test_golden.py`
- lock：`requirements-d07.lock.txt`
- evidence：`d07_ads_view_install.json`、`d07_view_oracle_check.json`、`nl_intent_eval.json`、`source_oracles.py`、`oracles.json`、`brief.md`

> NB08 命令逐轮来源注记为非阻断记录，保留原样（本轮不扩改，JSON 未动）。
