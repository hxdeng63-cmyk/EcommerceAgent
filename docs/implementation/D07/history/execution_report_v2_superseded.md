# D07 执行报告 v2（ready_for_review，未自批；v1 已归档 history/ 标 superseded）

- 生成：2026-12-04T04:08:30+08:00；报告版本：2（v1 的 M11 误映射缺陷已修复，见下）
- 数据版本：`b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37`；物理库：`commerce_dw_cand_gb1bc516f5a49_r01`；gate：`open`
- 端点：5 个批准稳定视图 + D07 自有投影 `commerce_dw.ads_v_category_monthly_d07`（delivered 口径 M11；live 定义 sha `0c9dbb78a6509ad2…`；app 仅增授该视图 SELECT）
- 解析器：sqlglot 30.37.0（本机锁定实测）

## 缺陷与修复（root 只读核验确认）

- **发现**：root 只读核验确认：monthly_analysis 与 metrics 注册表曾将已批 M11（delivered、price>0/M01 分母口径）映射到 ads_v_category_ranking（该视图只汇总 bridge_order_category 全期×全状态）；UNKNOWN 差 8808.65 不是允许误差；首版仅以不等断言+边界注记处理不足以通过
- **修复**：按收口指令实施最小 D07 应用读投影：新增自有视图 ads_v_category_monthly_d07（delivered 口径，语义严格取自冻结 transform m11 实算 L218-226 + bridge 定义 L632-643）；M11 全链路（注册表/模板/金标/markdown）改映真实投影；旧 ranking 改记独立诊断指标，不借用 m11 ID；旧报告/结果/探针归档 history/ 并标 superseded
- **防复发**：G12 误标回归金标：凡 metrics_used 含 m11 的意图，SQL 必须走新投影、绝不引用 ads_v_category_ranking；注册表端点=ads_v_category_monthly_d07

## 真实命令链（exit 实录）

- `.venv/Scripts/python.exe -X utf8 scripts/smoke/d07_install_category_view.py` → exit 0；ownership=created；live_definition_sha256=0c9dbb78a6509ad2
- `.venv/Scripts/python.exe -X utf8 services/doris_client.py --capture-schema / --capture-metrics / --gen-docs` → exit 0
- `Temp/d07_verify_view.py（只读核验，经 guard+治理全链）` → exit 0；ALL_PASS=True
- `.venv/Scripts/python.exe -X utf8 scripts/smoke/monthly_query.py --all --out-dir docs/implementation/D07/reports` → exit 0
- `.venv/Scripts/python.exe -X utf8 tests/sql_guard/test_sql_guard.py` → exit 0
- `.venv/Scripts/python.exe -X utf8 tests/monthly_analysis/test_golden.py` → exit 0
- `.venv/Scripts/python.exe -X utf8 services/doris_client.py --selfcheck` → exit 0
- `（先前轮保留）--nl-eval LLM 意图理解测试` → exit 4

## 金标门禁（36/36，100% 通过）

- 受控经营金标 **12/12**（期望=已批工件+独立 oracle，非模板自产）
- 治理/安全真实拒绝 **11/11**（guard 非白名单/状态治理/版本漂移/参数/真实探针）
- 独立 oracle 交叉 **13/13**：月度 headline、缺月、全期标量、**X11/X12 月度品类 65/67 行逐键金额+share6dp**、**X13 全期 UNKNOWN=170726.63 与总额=13221498.11**、可比链 18 月、23 月 coverage
- oracle 溯源：D07_oracle_ready.json 三件 SHA 相符；本机重算 crosscheck_diff_count=0；expected 未调用任何模板

## 模板 vs 模型理解（分列）

- 模板：全部 model_invoked=false；compare 输出 June/July 品类金额/占比/Δshare 真实查询证据
- 模型理解（--nl-eval）：failed（端点不可达，calls=0）——独立分列保留，不并入门禁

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

- D06 已批源码/证据/manifest/pointer/gate/原 5 视图及其 23 物理表零编辑；未重跑 ETL；源 9 CSV 与 dataVersion 不改。
- 新增仅 1 个 D07 自有只读视图（管理侧 DDL/哈希；app 仅增授该视图 SELECT）；故障注入全 Temp 副本/DI。
- 旧 D07 报告/结果/5 视图阶段探针已归档 history/（superseded_index.json）。
- 本报告不构成审批；G3/D07 由 root 派独立 fresh flash 裁决。

## 证据文件（sha256 见 execution_report.json）

- `d07_ads_view_install.json`（所有权/授权/11 探针）、`d07_view_oracle_check.json`（ALL_PASS=true）、`independent_oracles/`三件、`history/superseded_index.json`
- v2 注册表/文档：`knowledge/generated/d07/`；回归：tests/sql_guard 30/30、tests/monthly_analysis 36/36
