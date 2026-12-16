# D07 独立审批记录 — D07-review-2（第 2 回合增量复审）

- 判定：**pass**（阻断项 0，非阻断/状态项 8）
- 审查时间：2026-12-04T04:28:53+08:00
- 被审版本：report_version=3（生成于 2026-12-04T04:23:44+08:00）
- 上一轮所审版本：report_version=2（sha 505baed7…）＝D07-review-1 所审版本；已归档为 history/execution_report_v2_superseded.json/.md（字节一致）
- 唯一 current 权威指针：docs/implementation/D07/execution_report.json（report_version=3）+ docs/implementation/D07/history/superseded_index.json（sha 87557820…，列 v1+v2 为 superseded）

## 判定含义

D07 第 2 回合增量复审：对 q1 的 6 项 non-blocking 中 NB01/NB02/NB03/NB04 逐项独立复验为真实闭环（NB01 建模 UDTF 按 exp.UDTF 真实继承 API 拒绝、零来源亦拒，正常 SUM/CAST/窗口/CTE 保留；NB02 provenance 精确区分两件逐字节相符与 oracles 时间戳差异；NB03 registry_used 来自实际加载校验路径/字节/条目、替代路径正向追溯成立、负向漂移仍 fail-closed；NB04 guard 36 与 golden 37=12+12+13 分列且旧 30/36 不再自称 current）；NB05/NB06 按 root 指示保留为已接受边界、未假装修复。阻断项 0。本次发现并如实记录 1 项新的非阻断报告一致性缺陷（NB-07：execution_report.md 头部仍自称『执行报告 v2 / 报告版本：2』，与 JSON report_version=3 不一致，且归档说明只列 v1 未列 v2）——属标签级、可机械修正，不影响任何已核实的计数/数值/哈希/范围/授权/版本门禁事实，故不阻断本阶段，但须在 G3 放行前按 NB-07 修正。本判定仅覆盖 D07 当前版本；不代表 M3 完整知识检索、自然语言 SQL、六库重建或 M4 完成，也不代表整个项目上线。

## 评审身份（原生收据为准；同会话第 2 回合，未新建 job）

| 项 | 值 |
|---|---|
| dispatch_receipt | `docs/implementation/runtime/D07_flash_review_dispatch.json` |
| job_id | `hub-24-mx7znpb4` |
| session_id | `session-5b81bc6f-fdbc-46d6-9fee-958fee4aeba7` |
| tier | `flash` |
| provider | `yijing` |
| model | `MiniMax-M3.1-Flash` |

- 身份仍以 root 保存的 D07_flash_review_dispatch.json 为准（hub-24-mx7znpb4 / session-5b81bc6f-… / tier=flash / provider=yijing / model=MiniMax-M3.1-Flash）。本次为同一原生 flash 会话的第 2 回合（q1 turn 已 done）；按 root 指示未新建 job、未虚构新 job/session 身份。runtime/D07_pro_review_dispatch.json 不存在，未借用任何其他通道收据，未把原生 pro 通道名当作底层模型名。
- 被审执行者：session `session-d51472b8-38a8-4c2d-af53-d91cbf630cad`（tier=pro，D07 主执行者（root 述：session d514 已真实 closed turn5）；不是审批者。）
- 独立 oracle 产出者 session `session-86b6899c-b980-44b9-a3c4-14d926e65792`（tier=pro）——辅助产物提供方，不具审批权。

## 被审版本锚点

| 项 | 值 |
|---|---|
| report_version | `3` |
| report_generated_at | `2026-12-04T04:23:44+08:00` |
| active_data_version | `b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37` |
| physical_db | `commerce_dw_cand_gb1bc516f5a49_r01` |
| gate_state | `open` |
| schema_registry_version | `d07-schema-registry-v2` |
| metrics_registry_version | `d07-metrics-registry-v2` |
| metrics_config_sha256 | `e869e9d567ffe377fe5761fb99e9d7f60fbbf0d2a977713741585caec32b96a4` |
| parser_pin | `30.37.0` |
| owned_new_view | `commerce_dw.ads_v_category_monthly_d07` |
| owned_new_view_live_definition_sha256 | `0c9dbb78a6509ad2112e6ec6fe97ca9b9de9de7e9f63eff6e22f55266496ced0` |

- 本判定绑定上述 reviewed_artifact_version 与 fingerprints；被审文件变更后旧 pass 不自动沿用；q1（D07-review-1）结论不自动沿用至本次变动源码。

## 顶层 fingerprints（相对路径 → 实际 SHA256）

| 文件 | sha256 |
|---|---|
| `docs/implementation/D07/execution_report.json` | `9c5eefa95e0b443f6374aaf86f24304f5a55ed39593cb35f4fd76db5a76bd636` |
| `docs/implementation/D07/execution_report.md` | `30079ea8825f6862736e4e0989a9faa34b9b4de5f860385f969f3c8306729ee3` |
| `docs/implementation/D07/d07_ads_view_install.json` | `a2d21fe1f8ae48ca4e1389f20951e381ff5e906e8764163d53b44f7902ce8f5f` |
| `docs/implementation/D07/d07_view_oracle_check.json` | `b7e2e1d448f83149b29a65ca5e4bf9d8399a7aeb3de5b341396eb164a34d4e79` |
| `docs/implementation/D07/nl_intent_eval.json` | `81b7c802cef4270e6962241e6b3f6101b112bcffa09384a65e595dd86315358a` |
| `docs/implementation/D07/history/superseded_index.json` | `87557820c838f27bfb67d5f8f5be7e3d37d7e34953ee2be32df5ec4a8833e477` |
| `docs/implementation/D07/history/execution_report_v2_superseded.json` | `505baed7832d7aa9b93b44ad5ced8bb4035142c557df2ad5f278813ea82a177f` |
| `docs/implementation/D07/history/execution_report_v2_superseded.md` | `d318d7c58c376d254f4d0def6478e6dce1500a402f04cb18fe88b04d9d8f81db` |
| `docs/implementation/D07/independent_oracles/source_oracles.py` | `34cad05c9542edfd4dec65253f3269cb8f76542361c565459f1d4a28f885a72e` |
| `docs/implementation/D07/independent_oracles/oracles.json` | `31b8d595e27f8bfeef3254d6dd332afb111694ad4b2420cb10df66aed184e77c` |
| `docs/implementation/D07/independent_oracles/brief.md` | `a35a0708a4b5d066d4a7e9c07e3d06c5cc31cd2c15eafbb11e23eb2d97b5941c` |
| `knowledge/generated/d07/d07_schema_registry.json` | `147213afc352bb84b5745b2ede72c2d69d5fe6ef69b845d6a686a511922277f3` |
| `knowledge/generated/d07/d07_metrics_registry.json` | `17ba7a05348a3fa26bfba20f5360cad151c0f6c9455196c2c26548aea1f30dfe` |
| `knowledge/generated/d07/schema_metrics_doc.md` | `63e43a659346cc70d208491612de916bd2168d81ad2bc338cc9fb291286e1d72` |
| `services/sql_guard.py` | `69056fd58f8939d95e318e4a627cd4efa47aefc694dca222e26c968750f83799` |
| `services/doris_client.py` | `215f6aaa9fd63c8216ae77492b04149569f4c11b365be22c47273f1cd92426e3` |
| `services/monthly_analysis.py` | `a54b93a6b4dc27228304f46195736be58e291d125b7e8af30e32ce54c2d143a2` |
| `services/sql/d07_category_monthly.sql` | `c424b0f005c165fd19d14d41ae9bcd2a684bb5bef9550964d6177de1b54da14e` |
| `scripts/smoke/monthly_query.py` | `d104c99e40e5f414c0cb19c605dc05157e88a01086f9a86cefdd20dd6ba44cb3` |
| `scripts/smoke/d07_install_category_view.py` | `3a704beb821aa9ae7fa68835a6c685aab4e993fe916eb3a9106775f64f469a07` |
| `tests/sql_guard/test_sql_guard.py` | `c815bf3c0b3c3645d54bcb456f1e0a4d075764ccaa900a665b7552ee646b59e6` |
| `tests/monthly_analysis/test_golden.py` | `8b92c6184f6e6ce0c6f554300b32bf6160198dd0a5aa9170414f2cdee743dd04` |
| `requirements-d07.lock.txt` | `c3994e5f99fa140dffd645404d1781c179f52f68f99d4b8fc7fca40ac87982e3` |
| `docs/implementation/reviews/history/D07_review_1.json` | `0677836c7eb0a6cba5b13362c4b2c5803ebefccad6cb0795a2e63f1fc8bf2ff5` |
| `docs/implementation/reviews/history/D07_review_1.md` | `1b5af7ec0cc646a57d5e74d21514cc6761d6ea234d9578b06732982031886e66` |

- 顶层 fingerprints 以相对路径 docs/implementation/D07/execution_report.json 为键，值为该文件当前实际 SHA256（9c5eefa95e0b443f6374aaf86f24304f5a55ed39593cb35f4fd76db5a76bd636，19729 bytes），由本轮独立计算。history/D07_review_1.json|.md 为 q1（D07-review-1）字节不变归档（0677836c… / 1b5af7ec…），与 root 快照 runtime/D07_pre_hardening_review1_snapshot 中 q1 副本逐字节相同。

## 逐条检查（期望 / 实际 / 判定 / 证据路径）

### R2-C01 第 2 回合身份不虚构（同一原生 flash job，非新 job） → **pass**

- **期望**：身份仍以 root 保存的 D07_flash_review_dispatch.json 为准；原 spawn job 于 q1 已 done，本次同会话 turn2，不得虚构新 job/session
- **实际**：沿用同一收据 hub-24-mx7znpb4 / session-5b81bc6f-fdbc-46d6-9fee-958fee4aeba7 / tier=flash / provider=yijing / model=MiniMax-M3.1-Flash；未新建 job、未虚构身份；runtime/D07_pro_review_dispatch.json 实测仍不存在，未借用其他通道收据
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_01.py; docs/implementation/runtime/D07_flash_review_dispatch.json`

### R2-C02 当前报告 SHA 与 root 交付值一致（评审绑定的是当前字节） → **pass**

- **期望**：被审当前报告 SHA256 = 9c5eefa95e0b443f6374aaf86f24304f5a55ed39593cb35f4fd76db5a76bd636
- **实际**：独立复算 docs/implementation/D07/execution_report.json sha256 = 9c5eefa95e0b443f6374aaf86f24304f5a55ed39593cb35f4fd76db5a76bd636（19729 bytes，report_version=3，generated_at 2026-12-04T04:23:44+08:00）——与 root 述值逐字符相同
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_01.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_13.py`

### R2-C03 q1 原字节不可变 + v2 报告已归档为 superseded（q1 绑定可追溯） → **pass**

- **期望**：q1 记录不得被改写；v2 报告须显式 superseded 归档，且与 q1 所绑 hash 字节一致
- **实际**：D07_review.json/.md 旧字节已原样存入 docs/implementation/reviews/history/D07_review_1.json|.md，sha 0677836c7eb0a6cb… / 1b5af7ec0cc646a5…，与 root 快照 runtime/D07_pre_hardening_review1_snapshot 中 q1 副本逐字节相同；v2 报告已归档为 history/execution_report_v2_superseded.json|.md，sha 505baed7832d7aa9… / d318d7c58c376d25…，与 D07-review-1 fingerprints 所绑 v2 hash 完全一致；superseded_index.json（sha 87557820…）已同时列出 v1 与 v2 并指明 current_authority
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_14.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_21.py`

### R2-C04 【NB-01 闭环】建模 UDTF 全拒（含与批准视图混合/CTE/子查询/UNION/LATERAL） → **pass**

- **期望**：原 UNNEST 漏拒与同类建模表函数须全拒；正常 SUM/CAST/窗口/CTE 继续放行；不得靠字符串特判或 SQL 注释绕过
- **实际**：源码改为按真实继承 API 检测：guard 在全树节点扫描中加 isinstance(node, exp.UDTF)（30.37.0 实测 Unnest/Explode/Posexplode 的 mro 均为 …→Func→Condition→UDTF），并把 Lateral 加入显式拒绝名表，另加『语句必须至少引用一个批准视图』（NO_APPROVED_REFERENCE）兜底。本人自建 27 例独立对抗 27/27 符合预期：裸 UNNEST / UNNEST 混合批准视图 / UNNEST 在 CTE / 在子查询 / 在 UNION 分支 / 裸 EXPLODE / EXPLODE 混合 / POSEXPLODE / FLATTEN（含混合）/ EXPLODE_OUTER 混合 / GENERATE_SERIES 混合 / TABLE() / LATERAL VIEW explode / LATERAL 子查询 / LATERAL FLATTEN / 零来源常量 全部拒绝；SUM+CAST+窗口 / 纯 CTE / CTE+窗口+GROUP BY / 派生表 / UNION 两批准视图 / 列别名 AS unnest / 字面量 'UNNEST(ARRAY(1))' / 注释 /* UNNEST */ / COUNT+SUM 全部放行——证明是 AST 结构判定而非字符串硬编码
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_adv.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_08.py; services/sql_guard.py`

### R2-C05 【NB-01 闭环】新增定向回归真实存在且套件独立复跑通过 → **pass**

- **期望**：新增最小针对性回归，证明具体发现被拒且不会读基表；新 guard 套件实际 36/36
- **实际**：tests/sql_guard 新增 6 例：test_nb01_bare_unnest_rejected / unnest_mixed_with_approved_view / unnest_inside_cte / lateral_udtf / zero_source_constant_query（拒，NO_APPROVED_REFERENCE）/ window_and_cte_still_allowed（放行）；套件 36 = 30 原例 + 6 新增。本人独立复跑 exit 0、{'total':36,'passed':36,'failed':0}
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_sqlguard.txt; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_11.py`

### R2-C06 【NB-03 闭环】registry_used 来自实际加载并校验的注册表（路径/字节/条目） → **pass**

- **期望**：schema/metrics hash 必须来自本次真实加载并校验的路径与字节，不得固定读默认目录；version/gate/契约校验不得被绕过
- **实际**：源码 load_registries 新增返回 registry_dir_used / paths{schema,metrics} / sha{schema,metrics}（对实际读取的文件字节计算）/ schema_entries（view+fq_name+d07_role）/ metric_entries（7 个 metric_id），execute_approved 的 registry_used 全部取自该结构，不再引用 D07_DIR。独立验证：注入同语义、字节不同的替代注册表目录后查询真实执行成功（dws_logistics_monthly count=23），registry_used 记录 registry_dir_used=替代目录、registry_paths=替代文件路径、schema_registry_sha256=该替代文件字节 hash（8dfb60cf…）且 ≠ 默认文件 hash（147213af…），schema_entries=6 含 ads_v_category_monthly_d07、metric_entries=7
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_nb03.py; services/doris_client.py`

### R2-C07 【NB-03 闭环】旧负向漂移在替代路径下仍 fail-closed（未绕过版本门禁、未给权限） → **pass**

- **期望**：现有负向漂移仍拒；替代注册表路径不得成为绕过版本/契约门禁的通道
- **实际**：独立注入 8 条负向（全部在替代路径下）：DV 不符→SCHEMA_VERSION_MISMATCH；物理库不符→SCHEMA_DB_MISMATCH；视图集缺新视图→SCHEMA_VIEWSET_MISMATCH；指标契约 sha 漂移→METRICS_CONFIG_MISMATCH；metrics 空→METRICS_REGISTRY_EMPTY；条目 columns 空→SCHEMA_ENTRY_INCOMPLETE；schema 文件缺失→SCHEMA_REGISTRY_MISSING；metrics 文件缺失→METRICS_REGISTRY_MISSING——8/8 拒绝。放行路径使用同一 app 只读账户，未新增任何授权、未提升权限
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_nb03.py`

### R2-C08 【NB-02 闭环】provenance 精确区分『两件逐字节相符』与『oracles 时间戳不同』 → **pass**

- **期望**：source_oracles.py 与 brief.md 逐字节匹配原 pro 收据；oracles.json 因重算时间戳与收据不同，当前快照 hash 由报告绑定、16 case 语义全等；不得再称三文件 SHA 全同
- **实际**：逐条核验：source_oracles.py 实际 34cad05c9542edfd… 与收据逐字节相符；brief.md 实际 a35a0708a4b5d066… 与收据逐字节相符；oracles.json 当前快照 31b8d595e27f8bfe… ≠ 收据 b9eda11d6f425792…（仅时间戳重算差异）；报告 golden_gate.oracle_source 三件 sha 与实际文件逐一相符且绑定当前快照。本人 Temp 副本独立重算：source9_ok=true、16 case、crosscheck_diff_count=0，与持久快照深比较差异仅 /metadata/started_at 与 /metadata/finished_at 两项——16 case 语义全等。repo 内 oracles.json sha 未变（未原地重算）
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_24.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_25.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/oracle_rerun_r2/oracles.json`

### R2-C09 【NB-04 闭环】两套件计数分列，旧 30/36 历史不冒作 current → **pass**

- **期望**：guard 套件例数与治理/安全套件例数分列；修后新增回归据实填写；旧 30/36 不得继续自称 current
- **实际**：报告分列：tests/sql_guard 拒绝矩阵 36/36（30 原例 + NB01 定向 6 例）、tests/monthly_analysis 37/37 = 业务金标 12 + 治理/安全/追溯 12（含新增 S10）+ 独立 oracle 交叉 13。实测方法数与之一一对应：golden 37 = 12 个 test_G + 12 个 test_S（S1–S8b/S9/S10）+ 13 个 test_X；guard 36 = 30 + 6 个 test_nb01_*。报告与 MD 中已无『11 项』混列措辞、无『30/30』或『36/36』旧值冒作当前（『30 原例』仅作为 36 例的构成说明出现）
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_11.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_13.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_16.py`

### R2-C10 【NB-04 闭环】report JSON / MD / 结果 / 指纹一致（并如实记录唯一残留分歧） → **pass-with-defect**

- **期望**：reportJSON/MD/结果/指纹一致；关键值与文件 hash 来自同一机器结果
- **实际**：逐项核验通过：MD 与 JSON 的 data_version、physical_db、live 定义 sha、sqlglot 30.37.0、oracle 三件 sha、13221498.11/170726.63/13591643.70、36/36、37/37、12+12+13、calls=0 全部一致；MD 的 9 个未执行项与 JSON not_executed_not_claimed 键集完全对应（缺 0）；MD 的 8 条命令与 JSON executed_real_commands 一一对应；报告 18 项 deliverable + 4 项附加哈希全部可复现（0 不符）。唯一不一致：MD 头部仍称『执行报告 v2 / 报告版本：2』而 JSON report_version=3（另：MD 归档说明只列 v1，未列 v2 亦已归档）——已如实记为 NB-07
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_16.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_23.py`

### R2-C11 12 份 canonical 结果与本轮独立复跑逐份一致（结果未被覆盖/污染） → **pass**

- **期望**：12 受控 CLI 结果须为当轮真实产出且与独立复跑一致；测试/CLI 输出隔离到 Temp
- **实际**：本人以独立 out-dir（Temp/reports_rerun_r2）复跑 --all：12/12 status=ok、exit 0；与 docs/implementation/D07/reports/ 12 份 canonical JSON 逐份深比较（忽略 elapsed_ms 与 generated_at）全部 identical_ignoring_ms=True。canonical 侧 mtime 04:21:38（v3 轮重生成），本人输出写入 Temp，未覆盖 canonical
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/reports_rerun_r2/; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_12.py`

### R2-C12 M11 月度品类贡献语义仍与独立 oracle 全等（回归未劣化） → **pass**

- **期望**：保持 q1 已核实的 June 65 行 / July 67 行完整键集合、金额、占比、flag
- **实际**：本轮独立复跑 compare_2018_06_07：June 65 行、July 67 行，键集合与 oracle C11/C12 完全一致（missing=0/extra=0），逐键金额 mismatch=0、占比 mismatch=0（≤5e-7）；month_total 856077.86 / 867953.46；live category_totals_m11 = total 13221498.11 / unknown 170726.63 / 74 品类，与 oracle C07/C13 一致；metrics_used 含 m11_category_sales_contribution
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_19.py`

### R2-C13 真实 6 view-only GRANT 与新视图目标未变（未因 hardening 扩权） → **pass**

- **期望**：app 真实权限限制到批准对象；新视图仍只读投影到已批物理库；候选库 23 物理表不变
- **实际**：app 账户实测：6 个批准视图 SELECT 全部成功；commerce_dw.dwd_fact_order 与 commerce_dw_cand_gb1bc516f5a49_r01.bridge_order_category 均 1105 拒绝；SHOW CREATE VIEW 仍 1105 拒绝；app 可见非系统对象仍恰为 6 个。root 侧 SHOW ALL GRANTS：commerce_app@% 表级权限仍恰为 6 条 commerce_dw 视图 SELECT + information_schema/mysql Select_priv（与 q1 相同，无新增）。候选库 commerce_dw_cand_gb1bc516f5a49_r01 仍 23 BASE TABLE / 0 VIEW；新视图 live 定义 sha 仍 0c9dbb78a6509ad2…、定义内仍指向 commerce_dw_cand_gb1bc516f5a49_r01
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_20.py`

### R2-C14 D06 冻结工件与受保护基线零改动（root 述『D06 原 28 hash 不变』实测） → **pass**

- **期望**：D06 已批工件/证据/发布态与用户既有 5 文件不得被本阶段改写
- **实际**：按 D06_review.json 的 fingerprints 逐项复验 28 项被审 D06 工件：0 不符（含 d06_results.json、release_gate.json 577d10e7…、active_data_version.json 60ac1c35…）；D07_pre_dispatch_protected_hashes.json 6 项全部 UNCHANGED；docs/implementation/D06 目录自 04:09 起 0 文件被修改
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_18.py`

### R2-C15 模型理解测试仍独立分列且未被冒称通过 → **pass**

- **期望**：模板测试与模型理解测试分列；未重复调用模型；未通过不得写成通过
- **实际**：nl_intent_eval.json 未变（sha 81b7c802cef4270e…）：status=failed、calls=0、accuracy=null、model_ref=glm-5.3-flash；12 份 canonical 结果 model_invoked 全为 false、调用链唯一显式；报告 golden_gate.model_vs_template 仍分列两栏；本轮未做任何 LLM 调用
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_21.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_12.py`

### R2-C16 【NB-05/NB-06】保留为已接受边界，未假装修复，且陈述仍属实 → **pass**

- **期望**：NB05（元数据默认权）/NB06（live DDL 管理侧核验）为已接受边界，保留不扩改；不得声称已修复
- **实际**：报告新增 not_executed_not_claimed.nb05_nb06_accepted_boundary 明确二者为 D07-review-1 独立实测确认的已接受边界（保留、不扩改），并在 MD 同节列示；本轮实测确认其陈述仍属实：app 可见非系统对象恰为 6 批准业务视图、候选物理库/主库基表/历史库不可见；app 无 SHOW_VIEW_priv；live DDL 管理侧 6/6 definition hash 一致。未撤销元数据默认权、未新增 SHOW_VIEW 权
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_20.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_13.py`

### R2-C17 未执行边界与不冒称清单保持诚实，且未越界宣称 → **pass**

- **期望**：RAGFlow/向量检索、完整 M3、任意自然语言 SQL、完整前端/任务系统、M4、六库重建 仍须列为未执行
- **实际**：报告 not_executed_not_claimed 9 键全在 MD 对应出现（缺 0）；本轮未发现任何相反表述；D07 阶段范围未被扩大（未新增功能面，仅修 guard/registry 追溯与文档）
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_13.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_16.py`

## 阻断项（blocking_findings）

- **无**。本轮 17 条检查全部通过（含 1 条带缺陷记录，见 NB-07），未发现阻断项。

## 非阻断项与状态（NB-01..NB-06 闭环/保留，NB-07/08 新增）

### NB-01 — SQL Guard 拒绝节点名表未覆盖被 sqlglot 建模的表函数节点 exp.Unnest

- **状态**：`resolved-in-review-2`（severity：medium-non_blocking (原)）
- 原发现：guard 拒绝名表含 Anonymous（未建模调用回退形态）但不含 Unnest；`SELECT * FROM UNNEST(ARRAY(1,2)) LIMIT 1` 曾被 validate_sql 接受（零对象引用，无数据泄露/写入路径）。
- **本轮闭环情况**：已闭环。改为按真实继承 API 检测：全树 isinstance(node, exp.UDTF)（30.37.0 实测 Unnest/Explode/Posexplode mro 含 UDTF）+ Lateral 显式拒绝 + NO_APPROVED_REFERENCE 兜底；新增 6 例定向回归；套件 36/36。
- **本人独立复验**：本人自建 27 例独立对抗 27/27 符合预期（裸/混合/CTE/子查询/UNION 分支/EXPLODE/POSEXPLODE/FLATTEN/EXPLODE_OUTER/GENERATE_SERIES/TABLE()/LATERAL VIEW/LATERAL 子查询 全拒；SUM+CAST+窗口/纯 CTE/CTE+窗口+GROUP BY/派生表/UNION 两批准视图/别名 AS unnest/字面量 'UNNEST(ARRAY(1))'/注释 /* UNNEST */ 全放行）。别名/字面量/注释均放行可证『非字符串特判、非注释绕过』。
- 残留：无（FLATTEN 走 exp.Table 非 Identifier 路径 → TABLE_FUNCTION 拒绝，非 UDTF 继承路径；覆盖完整）。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_adv.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_08.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_sqlguard.txt`

### NB-02 — 执行报告 provenance 措辞与 oracles.json 实际哈希不严格相符

- **状态**：`resolved-in-review-2`（severity：low-non_blocking (原)）
- 原发现：provenance 称『文件 SHA 与圈定本逐字节相符』；实测 source_oracles.py/brief.md 相符，但 oracles.json 当前 31b8d595… 与收据 b9eda11d… 不同（仅时间戳变动）。
- **本轮闭环情况**：已闭环。报告与 MD 改为精确事实：source_oracles.py（34cad05c…）与 brief.md（a35a0708…）与收据逐字节相符；oracles.json 当前快照 31b8d595… 因重算时间戳与收据 b9eda11d… 不同，本报告绑定当前快照 hash，16 case 经独立源复算语义全等；不再称三文件 SHA 全同。
- **本人独立复验**：逐条事实核验通过；本人 Temp 副本重算 source9_ok=true/16 case/diff=0，与持久快照深比较仅 /metadata.started_at 与 /metadata.finished_at 两项差异（16 case 语义全等）；repo 内 oracles.json sha 未变（未原地重算）。
- 残留：无。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_24.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_25.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/oracle_rerun_r2/oracles.json`

### NB-03 — registry_used 记录的注册表 hash 取自默认目录而非实际被校验的文件

- **状态**：`resolved-in-review-2`（severity：low-non_blocking (原)）
- 原发现：execute_approved 的 registry_used 固定读默认 knowledge/generated/d07/ 下文件计算 sha，注入 registry_dir 时记录的不是本次实际加载校验的文件。
- **本轮闭环情况**：已闭环。load_registries 新增返回 registry_dir_used / paths / sha（对实际读取字节计算）/ schema_entries / metric_entries，execute_approved 全部改用该结构；保留全部 version/gate/契约校验；新增 S10 正向追溯回归。
- **本人独立复验**：本人独立注入同语义、字节不同的替代注册表目录：查询真实执行（count=23），registry_used 记录替代目录/替代文件路径/替代文件字节 hash（8dfb60cf… ≠ 默认 147213af…）/schema_entries 6 条含新视图/metric_entries 7 条；同时 8 条负向漂移在替代路径下 8/8 fail-closed，未绕过版本门禁、未新增权限。
- 残留：无。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_nb03.py; services/doris_client.py`

### NB-04 — 报告把两类不同套件的拒绝项混列于『11 项』表述

- **状态**：`resolved-in-review-2`（severity：low-non_blocking (原)）
- 原发现：governance_security 写作『11 项真实被拒』，但枚举内容混入了 tests/sql_guard（30 例）的 guard 子类与 tests/monthly_analysis 的 S 系列（11 例）。
- **本轮闭环情况**：已闭环。报告分列：tests/sql_guard 拒绝矩阵 36/36（30 原例 + NB01 定向 6 例）；tests/monthly_analysis 37/37 = 业务金标 12 + 治理/安全/追溯 12（含 S10）+ 独立 oracle 交叉 13；『11 项』措辞与『11 项』计数在 JSON/MD 中均已消失。
- **本人独立复验**：独立统计测试方法数与报告声明一一对应（12 个 test_G、12 个 test_S、13 个 test_X、6 个 test_nb01_*）；报告与 MD 中无 30/30、无 36/36 旧值冒作当前。
- 残留：无。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_11.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_16.py`

### NB-05 — app 账户保留 internal.information_schema / internal.mysql 的 Select_priv（元数据可枚举）

- **状态**：`retained-accepted-boundary (未修复，按 root 指示保留)`（severity：low-non_blocking (原)）
- 原发现：app 持有内建 system 元数据 Select_priv；可枚举对象名。
- **本轮状态**：按 root 指示保留为已接受边界，本轮未扩改、未撤销权限（报告 not_executed_not_claimed.nb05_nb06_accepted_boundary 已如实标注，不假装修复）。
- **本人独立复验**：陈述仍属实：app 实测 information_schema.tables 中非系统对象恰为 6 个批准业务视图（候选物理库/主库基表/历史库不可见）；root 侧 SHOW ALL GRANTS 显示 commerce_app@% 仍为 6 条视图 SELECT + information_schema/mysql Select_priv，与 q1 完全一致（无新增权限）。
- 整改/闭环要求：（保留项，不要求本阶段整改）若后续要求最小化元数据面，可评估回收 internal.information_schema/internal.mysql 的 Select_priv。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_20.py`

### NB-06 — 运行时不做 live DDL 校验（受 app 权限约束的已接受边界）

- **状态**：`retained-accepted-boundary (未修复，按 root 指示保留)`（severity：low-non_blocking (原)）
- 原发现：app 无 Show_view_priv，运行时无法取 live view 定义；definition_sha256 由管理侧捕获，app 侧只做条目/版本比对。
- **本轮状态**：按 root 指示保留为已接受边界，本轮未扩改（未新增 SHOW_VIEW 权），报告已如实标注。
- **本人独立复验**：陈述仍属实：app 侧 SHOW CREATE VIEW 实测 1105 拒绝；管理侧 6/6 视图 definition_sha256 与 schema 注册表逐字节一致（0c9dbb78…/6be58482…/856B/591B/899B/959B）；运行时以 SHOW FULL COLUMNS 字段/类型 + 版本校验兜底。
- 整改/闭环要求：（保留项，不要求本阶段整改）后续若引入视图变更流水线，应把『管理侧重算 definition_sha256 并 fail-closed』写成常规门禁步骤。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_20.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_13.py`

### NB-07 — 【本轮新发现】execution_report.md 头部仍自称 v2 / 报告版本：2，与 JSON report_version=3 不一致；归档说明未列 v2

- **状态**：`open-new-in-review-2`（severity：medium-non_blocking）
- 详情：docs/implementation/D07/execution_report.md 当前 sha 30079ea8825f6862…，首行标题为『# D07 执行报告 v2（ready_for_review，未自批；v1 已归档 history/ 标 superseded）』，第二行写『报告版本：2』；而同一报告的 JSON 为 report_version=3（generated_at 2026-12-04T04:23:44+08:00，MD 同）。MD 正文内容确为 v3（36/36、37/37=12+12+13、NB02 精确 provenance、NB05/06 边界），且 MD 的『保护边界』只说『旧 D07 报告/结果/5 视图阶段探针已归档 history/’，未点名 v2 报告本身亦已归档为 history/execution_report_v2_superseded.json|.md（superseded_index.json 已列 v1+v2）。
- **为何不阻断**：本项为标签级文档一致性缺陷，不触及任何已核实事实：18 项 deliverable + 4 项附加哈希全部可复现；12 份 canonical 结果与独立复跑逐份一致；MD 与 JSON 的 data_version、physical_db、live 定义 sha、sqlglot、oracle 三件 sha、13221498.11/170726.63/13591643.70、36/36、37/37、12+12+13、calls=0、9 个未执行项、8 条命令全部一致；MD 的两个 64 位 token 均可追溯到 JSON。机器可读权威侧唯一且正确：JSON report_version=3 + superseded_index.json（sha 87557820…）同时列 v1/v2 为 superseded 并指明 current_authority，不存在第二个 current 指针。读者虽会看到『v2』标题，但 MD 正文已明确写出 NB01–NB04 的修复内容与新计数，不会误判实质结论；q1 所绑 v2 字节已不可变归档，可追溯性未丢。
- 整改/闭环要求：G3 放行前修正并由同一机器结果重生成 MD：标题与『报告版本』改为 v3/3（直接取 JSON 的 report_version，不得手工另写）；归档说明补列 v2 报告已归档为 history/execution_report_v2_superseded.json|.md（sha 505baed7…/d318d7c5…）。修正后重算 MD sha 并更新报告/本记录指纹。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_16.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_23.py; docs/implementation/D07/execution_report.md`

### NB-08 — 【本轮新发现】执行报告『真实命令链』未逐轮标注哪些命令在本轮重跑、哪些为前轮证据复用

- **状态**：`open-new-in-review-2`（severity：low-non_blocking）
- 详情：v3 报告 executed_real_commands 共 8 条，与 v2 同。其中 d07_install_category_view.py（安装证据 mtime 03:59:38）、--capture-schema/--capture-metrics/--gen-docs（注册表 captured_at 04:04:42）、Temp/d07_verify_view.py（d07_view_oracle_check.json mtime 04:07:17）、--selfcheck（d07_selfcheck_v2.txt，与 q1 同 sha 3de65ea4…）、--nl-eval（nl_intent_eval.json mtime 03:51:12，exit 4）均为前轮产出；本轮实际重跑的是 guard 套件（日志 d07_sqlguard_v3.txt）、golden 套件（日志 d07_golden_v6.txt）、monthly_query --all（canonical reports mtime 04:21:38）。
- **为何不阻断**：root 本轮明确指示『不重新跑 D06 ETL/不再 LLM 调用/不重复安装 view』且『未改的 DDL/注册表/sourceoracle/权限可复用 q1 绑定并核 SHA』，故复用前轮命令证据并附可复现 sha 属被授权做法；所引全部产物 sha 仍逐一可复现（18/18 deliverable + 4 附加 + 各日志），不存在失效或伪造引用；未执行项亦未因此被写成通过。
- 整改/闭环要求：建议下版在命令链逐条标注『本轮重跑 / 前轮复用（sha + 轮次）』，使 exit 实录的归属可逐条追溯；不要求本阶段整改。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_22.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_13.py`

## 未核实 / 本阶段范围外（不得据此宣称完成）

- NB07（MD 头部版本标签与 JSON report_version=3 不一致、归档说明未列 v2）为本轮唯一新增残留项，已如实记录为非阻断并给出机械修正要求；未假装修复。
- NB05/NB06 按 root 指示保留为已接受边界，未扩改、未撤销权限、未新增 SHOW_VIEW；不冒称已修复。
- RAGFlow Schema/Metrics 上传与向量检索、完整 M3 知识检索：仍未做，报告如实列未执行；本判定不得被解读为 M3 完成。
- 任意自然语言 SQL / 模型理解链路：未开放；模型理解测试仍 failed(calls=0)，未并入门禁；模板 12/12 通过不等于模型理解通过。
- 完整前端/任务系统重构、既有数据库 Agent 三入口（执行/列表/预览）与仍写 MySQL 提示词的改造：仍未做（root 豁免）。
- M4（物流差评、500-1000 条评论硬过滤）、六库全量重建与完整分层字典：仍未做。
- 本轮未重跑 D06 ETL/装载/发布，未重放 d07_install_category_view.py，未调用 LLM；D06 冻结性以 D06_review.json 的 28 项指纹 + 受保护基线 6 项 + D06 目录 mtime 扫描复核。
- D06 非阻断 6 项与 runtime/D06_downstream_evidence_policy.json 所列边界属已接受依赖，未冒称已修复。
- 本判定仅覆盖 D07 当前版本（report_version=3）；q1 结论不自动沿用至本轮变动源码；不启动下一阶段。

## 历次历史（保留各轮结论与阻断闭环摘要）

### 第 2 轮 — D07『打通首条经营问答』独立增量复审第 2 回合：核验 q1 6 项 non-blocking 的定点修复（NB01/NB02/NB03/NB04 闭环，NB05/NB06 保留边界），并对变动后的源码/测试/报告独立重判

- 时间：2026-12-04T04:28:53+08:00
- 评审/执行方：/root 派发的独立 DSH flash 子 Agent（同一原生 flash 会话第 2 回合；job hub-24-mx7znpb4 / session-5b81bc6f-fdbc-46d6-9fee-958fee4aeba7 / tier=flash / provider=yijing / model=MiniMax-M3.1-Flash；q1 turn 已 done，本轮未新建 job、未虚构身份）
- 判定：**pass**（阻断 0，非阻断 8）
- 方法：逐项独立重算与实跑：当前报告 18+4 项哈希复现；q1 与 root 快照逐字节比对；v2 归档与 q1 绑定 hash 字节一致核验；本人自建 27 例 UDTF/正常形态对抗 + 27 例套件例数统计；tests/sql_guard 与 tests/monthly_analysis 独立复跑（36/36、37/37）；NB03 替代注册表路径正向追溯 + 8 条负向漂移注入；oracle Temp 副本独立重算与持久快照深比较；12 CLI 以独立 out-dir 复跑并与 canonical 逐份比对；app/root 侧真实授权、元数据面、候选库对象数、新视图 live 定义实探；D06 28 项指纹 + 基线 6 项 + 目录 mtime 扫描；MD↔JSON 系统性交叉核对。
- 受审对象：docs/implementation/D07/execution_report.json (report_version=3, sha 9c5eefa9…, 19729 B)；docs/implementation/D07/execution_report.md (sha 30079ea8…)；services/sql_guard.py (sha 69056fd5…，较 q1 改)；services/doris_client.py (sha 215f6aaa…，较 q1 改)；tests/sql_guard/test_sql_guard.py (sha c815bf3c…，较 q1 改)；tests/monthly_analysis/test_golden.py (sha 8b92c618…，较 q1 改)；knowledge/generated/d07/*（v2 三件，未改）；docs/implementation/D07/reports/（12 份 v3 轮重生成）；docs/implementation/D07/independent_oracles/*（未改，sha 同 q1）；docs/implementation/D07/history/*（v1+v2 均已 superseded）；Doris live：commerce_dw 6 视图、候选物理库 23 基表、commerce_app@% 真实授权；D06 权威发布态三件 + D06_review.json 绑定的 28 项指纹 + 受保护基线 6 项
- 说明：本轮未修改任何执行产物；写入 docs/implementation/reviews/D07_review.json|.md（当前轮），并将 q1 原字节另存 docs/implementation/reviews/history/D07_review_1.json|.md（sha 0677836c…/1b5af7ec…，与 root 快照一致）作为不可变历史；核验脚本与明细留在系统临时目录 C:/Users/Administrator/AppData/Local/Temp/d07_review_flash。

### 第 1 轮 — D07 阶段独立审批第 1 轮（被审版本=report_version=2，sha 505baed7…，现已归档为 history/execution_report_v2_superseded.json）

- 时间：2026-12-04T04:16:05+08:00
- 评审/执行方：/root 派发的独立 DSH flash 子 Agent（job hub-24-mx7znpb4 / session-5b81bc6f-… / tier=flash / provider=yijing / model=MiniMax-M3.1-Flash）
- 判定：**pass**（阻断 0，非阻断 6）
- 不可变归档：docs/implementation/reviews/history/D07_review_1.json (sha 0677836c7eb0a6cba5b13362c4b2c5803ebefccad6cb0795a2e63f1fc8bf2ff5)；docs/implementation/reviews/history/D07_review_1.md (sha 1b5af7ec0cc646a57d5e74d21514cc6761d6ea234d9578b06732982031886e66)；docs/implementation/D07/history/execution_report_v2_superseded.json (sha 505baed7832d7aa9b93b44ad5ced8bb4035142c557df2ad5f278813ea82a177f)
- 说明：q1 结论：20 项检查全 pass、0 阻断、6 项 non-blocking（NB01 UDTF 漏拒 / NB02 provenance 措辞 / NB03 registry_used 取默认目录 / NB04 计数混列 / NB05 元数据默认权 / NB06 运行时无 live DDL 校验）。q1 原字节不可变保留于 docs/implementation/reviews/history/D07_review_1.json|.md 与 root 快照 runtime/D07_pre_hardening_review1_snapshot；NB01-04 已在本轮由执行者定点修复并经本人独立复验闭环，NB05/06 按 root 指示保留。

### 第 0 轮 — D07 阶段内部迭代 v2→v3：按 D07-review-1 的 NB01/NB02/NB03/NB04 定点修复（guard UDTF 继承检测 + NO_APPROVED_REFERENCE；doris_client registry_used 取实际加载路径；provenance 精确化；两套件计数分列；新增 6 例 guard 回归与 S10 正向追溯回归），并按 root 指示保留 NB05/NB06 边界

- 时间：2026-12-04T04:23:44+08:00
- 评审/执行方：D07 主执行者（native DSH pro，会话 session-d51472b8…；root 述已真实 closed turn5）
- 判定：**非审批（执行者自述 ready_for_review=true，review_status=awaiting independent reviewer，未自批）**
- 已取代归档：docs/implementation/D07/history/execution_report_v2_superseded.json/.md（v2 报告，字节与 q1 所绑一致）；docs/implementation/D07/history/execution_report_v1_superseded.json/.md；docs/implementation/D07/history/readonly_grant_probes_5view_superseded.json；docs/implementation/D07/history/reports/（旧 20 件）
- 说明：归档索引见 docs/implementation/D07/history/superseded_index.json（sha 87557820…，已同时列 v1 与 v2 并指明 current_authority）。

## 核验工件位置

- 目录：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash`
- 索引：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/evidence_r2/verification_index.json`（sha256 `b3c961a0b27ecb0bf63219c831eb31afbf6283a8d01a48a2cc81422ffa58333f`）
- 核验脚本与明细留在系统临时目录；本轮仅写 docs/implementation/reviews/D07_review.json|.md（当前轮）与 docs/implementation/reviews/history/D07_review_1.json|.md（q1 字节不变归档），未改动任何 D07/D01-D06 执行产物。
  - `r2_adv.py`：本人自建 27 例 UDTF/正常形态独立对抗（裸/混合/CTE/子查询/UNION/LATERAL/FLATTEN/EXPLODE + SUM/CAST/窗口/CTE/别名/字面量/注释 放行对照）
  - `r2_nb03.py`：NB03 正向替代注册表路径追溯 + 8 条负向漂移 fail-closed 注入
  - `r2_11.py`：套件例数分列统计（guard 36；golden 37=12 G+12 S+13 X）
  - `r2_12.py`：12 份 canonical 结果 vs 本轮独立复跑逐份比对 + registry_used 实际路径/字节/条目核验
  - `r2_13.py`：v3 报告 18 项 deliverable + 4 项附加哈希复现、superseded 历史、NB05/06 边界条目
  - `r2_15.py / r2_16.py`：v3 报告 MD 全文与 JSON/MD 一致性逐项扫描
  - `r2_18.py`：D06 冻结工件（review 绑定 28 项指纹 + 受保护基线 6 项 + D06 目录 mtime）复验
  - `r2_19.py`：M11 月度 65/67 键集合/金额/占比 vs 独立 oracle 复算
  - `r2_20.py`：app 账户真实授权/元数据面/候选库对象数/新视图 live 定义 实探
  - `r2_21.py`：q1 不可变性、v2 归档字节一致、nl_intent_eval failed/calls=0、oracle 三件 SHA
  - `r2_23.py`：MD↔JSON 系统性交叉核对（含版本标签分歧定位）
  - `r2_24.py / r2_25.py`：NB02 provenance 逐条事实核验 + oracle 独立重算深比较
  - `oracle_rerun_r2/`：source_oracles.py 的 Temp 副本独立重算（source9_ok=true,16 case,diff=0；仅 metadata 时间戳差异）
  - `reports_rerun_r2/`：本轮 --all 独立复跑 12 题（写入 Temp，未覆盖 canonical results）
  - `r2_sqlguard.txt / r2_golden.txt / r2_cli.txt`：两套件独立复跑日志与 12 CLI stdout

## 评审边界

- 未修改任何 D07/D01-D06 执行产物、报告、注册表、canonical results、已发布 manifest、pointer、gate、源 CSV 或业务事实。
- 未重跑 D06 ETL/装载/发布；未重放 d07_install_category_view.py（会 CREATE VIEW/GRANT 并重写安装证据）；未调用 LLM（模型理解记录沿用 q1 已绑定的 failed/calls=0 证据，SHA 未变）。
- source oracle 脚本与 --all CLI 一律使用 Temp 副本/可配置 out-dir，未覆写冻结 oracles/results/report/生成时间。
- 写权限/DDL 拒绝仅以只读探针复核既有结论，未新建探针对象、未改任何授权；Doris 侧仅做只读查询与元数据读取。
- q1 记录不修改：原字节另存 docs/implementation/reviews/history/D07_review_1.json|.md（sha 与 root 快照一致），当前轮写入 D07_review.json|.md。
- 本判定只覆盖 D07 当前阶段；不启动下一阶段，不宣告整个项目上线。

---

*本记录只覆盖 D07 当前版本；q1 结论不自动沿用至本轮变动源码。root 接手后续阶段；不自行宣告整个项目上线。*
