# D07 执行报告（ready_for_review，未自批）

- 生成：2026-12-04T03:56:00+08:00
- 数据版本：`b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37`；物理库：`commerce_dw_cand_gb1bc516f5a49_r01`；gate：`open`
- 端点：仅 5 个批准稳定 ADS/DWS 视图；app 账户已真实收窄为逐视图 SELECT（9/9 探针全 match）
- 解析器：sqlglot 30.37.0（requirements-d07.lock.txt；本机实装实测；版本不符 fail-closed）

## 真实命令链（exit 实录）

- `.venv/Scripts/python.exe -m pip install sqlglot==30.37.0` → exit 0
- `.venv/Scripts/python.exe -X utf8 services/doris_client.py --capture-schema` → exit 0
- `.venv/Scripts/python.exe -X utf8 services/doris_client.py --capture-metrics` → exit 0
- `.venv/Scripts/python.exe -X utf8 services/doris_client.py --gen-docs` → exit 0
- `Temp/d07_narrow_grants2.py（root 明确授权的收窄操作）` → exit 0
- `.venv/Scripts/python.exe -X utf8 scripts/smoke/monthly_query.py --all --out-dir docs/implementation/D07/reports` → exit 0
- `.venv/Scripts/python.exe -X utf8 tests/sql_guard/test_sql_guard.py` → exit 0
- `.venv/Scripts/python.exe -X utf8 tests/monthly_analysis/test_golden.py` → exit 0
- `.venv/Scripts/python.exe -X utf8 services/doris_client.py --selfcheck` → exit 0
- `.venv/Scripts/python.exe -X utf8 scripts/smoke/monthly_query.py --nl-eval --out docs/implementation/D07/nl_intent_eval.json` → exit 4；failed

## 金标门禁（100% 通过）

- 受控经营金标 **11/11**（期望=已批工件 d06_results/D04 coverage，非模板自产）：可比月对、tail 月金额保留/mom NULL、缺月、稀疏月、UNKNOWN+未译 PT、粒度纪律（96476/96478/96470 分列）、share 和=1、AOV raw、证据形态
- 治理/安全真实拒绝 **11/11**：guard 非白名单（基表/候选库/主库表/系统对象/大小写/裸名/CTE 穿透/UNION 混入/递归 CTE/表函数/占位符）、gate closed、journal switching、注册表 DV 不符、指标契约漂移、版本漂移丢弃结果、非法参数、未知问题、真实授权探针
- 独立 oracle 交叉 **10/10**：C01-C08/C13-C14/C15 视图可消费子集逐 case 相等（金额分/4dp/coverage/可比链 18 月）；C09/C10/C11/C12/C16 如实列端点边界
- oracle 溯源：`docs/implementation/runtime/D07_oracle_ready.json`（producer turn8 closed）——三件副本（`docs/implementation/D07/independent_oracles/`）SHA 逐一相符；本机重算 source9_ok=true/16 case/**crosscheck_diff_count=0**，16 case 内容与 root 核验版逐字节相同（仅运行时间戳）；expected 未调用任何 D07 模板

## 模板 vs 模型理解（分列）

- 模板测试：全部 model_invoked=false，调用链显式（guard→治理→app 执行→前后快照）
- 模型理解（--nl-eval）：**failed（LLM 端点不可达，calls=0）**——如实记录，未通过也未冒称，不并入门禁

## 真实发现（本机实测修正静态调研）

- **本机 sqlglot 30.37.0 实测与静态调研差异：WITH RECURSIVE 解析为普通 Select 且 with.recursive 标志在 with_ 节点（静态结论照抄会漏检）；SHOW 解析为 Show 节点而非 Com…** → guard 全部按本机实测实现（with_.recursive 显式拒 + CTE 自引用双检测 + Show/Describe/Use/Set/Kill/Command 全拒）；30/30 隔离回归
- **ads_v_sales_overview 将环比列重命名为 m10_mom_pct（首次模板列名错误 EXECUTE_FAILED，受控失败非静默）…** → 模板修正并重跑
- **ads_v_category_ranking 实为全期×全状态聚合（合计=DQ03 full 13591643.70 已证），与 oracle C13 的 m11 delivered 口径（UNKNOWN 170726.63）数值不等（视图…** → 金标改为口径边界断言（不等性+范围证明）；metrics 注册表 scope_note 记录真实口径；逐月/delivered 品类贡献列未执行边界
- **mysql-connector 对 'SELECT 1; SELECT 2' 仅执行首条——同库探针的 app 层多语句测试不构成 Doris 级证据…** → 该探针如实 reframed（verdict=reframed_connector_semantics，保留原文）；多语句拒绝权威=sql_guard parse 长度>1/Block（30/30）+客户端单语句发送契约

## 未执行/不冒称

- **ragflow_upload_vector**：未做 RAGFlow 上传/向量检索——本轮=「本地注册表/Schema 接入的受控闭环」；完整 M3 知识检索未完成（D01 小型检索 smoke 不冒充）
- **natural_language_sql**：未开放任意自然语言 SQL；模型未接入查询生成链（nl-eval 失败且与链路解耦）
- **full_agent_chain**：未重构完整前端/任务系统；未接线现有数据库 Agent（若后续接线须核对执行/列表/预览三入口与仍写 MySQL 的提示词——本轮未触碰，无旧入口绕过风险被引入）
- **m4_items**：物流差评与 500-1000 条评论硬过滤属 M4，未冒称
- **monthly_category_contribution**：逐月/delivered 品类贡献需未来批准 ADS 视图（当前端点不可表达）——示例问题中品类贡献以全期视图口径提供并显式声明
- **nl_eval**：LLM 意图理解测试端点不可达 failed（calls=0）——分列记录，未并入门禁
- **minimum_grant_reverification**：收窄后视图查询/基表拒绝已实测（探针 9/9）；information_schema/SHOW TABLES/SHOW VIEWS 形态未在收窄后逐项实测（前置调研亦标注未验证）
- **six_kb_rebuild**：未全量重建六库（按派发为小规模接入）

## 保护边界

- D01-D06 已批源码/证据/manifest/pointer/gate 零编辑（仅消费）；开工前 D06 28 指纹核验零漂移；未重跑 ETL；治理故障注入全部 Temp 副本/DI，真实 gate 零改动。
- 本报告不构成审批；G3/D07 由 root 派独立 fresh flash 裁决。

## 证据文件（sha256 见 execution_report.json）

- `knowledge/generated/d07/{d07_schema_registry,d07_metrics_registry,schema_metrics_doc}`
- `docs/implementation/D07/{readonly_grant_probes,nl_intent_eval,independent_oracles_snapshot}` + `reports/`（10×2）
- 回归：tests/sql_guard 30/30；tests/monthly_analysis 32/32（Temp 全量输出留档）
