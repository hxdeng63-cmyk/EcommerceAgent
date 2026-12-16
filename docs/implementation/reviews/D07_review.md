# D07 独立审批记录 — D07-review-3（第 3 回合·仅 MD 文档确认）

- 判定：**pass**（阻断项 0，非阻断/状态项 8）
- 审查时间：2026-12-04T04:37:04+08:00
- 被审版本：report_version=3（生成于 2026-12-04T04:23:44+08:00）
- 变更范围：仅 execution_report.md 重生成（NB-07 机械同步）；execution_report.json 字节未变
- JSON sha：`9c5eefa95e0b443f6374aaf86f24304f5a55ed39593cb35f4fd76db5a76bd636`（字节未变）
- MD sha：`7ca6ac4e213c8fc35d2be49f498529593837830a612bee5dd6b63bbf7ed0037d`（上一轮 `30079ea8825f6862736e4e0989a9faa34b9b4de5f860385f969f3c8306729ee3`）
- 唯一 current 权威指针：docs/implementation/D07/execution_report.json（report_version=3，sha 9c5eefa9…）+ docs/implementation/D07/history/superseded_index.json（sha 87557820…，列 v1+v2 为 superseded）

## 判定含义

D07 第 3 回合【仅 MD 文档确认】：本次只核实 NB-07 的机械文档同步（execution_report.md 标题/报告版本改为取自 JSON report_version=3；归档段改为机械取自 JSON superseded_history 及其引用 index，v1 与 v2 均列入），并核对其余被审对象原指纹未变。结论：MD 与同一 JSON（sha 9c5eefa9…）在标题/版本/归档段/关键事实/指纹/边界上完全一致；q2 绑定的 25 项指纹中 24 项逐字节未变，唯一变化即 execution_report.md（30079ea8…→7ca6ac4e…），与 root 述一致。阻断项 0。D07 当前版本整体 pass/0 阻断。本回合仅做只读文档与指纹核对：未重跑任何测试/CLI/ETL/LLM，未执行数据库探针，未修改任何执行文件；q2 的数据/业务/安全结论按原指纹复用，不在本回合重新主张。本判定仅覆盖 D07 当前版本；不代表 M3 完整知识检索、自然语言 SQL、六库重建或 M4 完成，也不代表整个项目上线。

## 评审身份（原生收据为准；同会话 turn3，未新建 job）

| 项 | 值 |
|---|---|
| dispatch_receipt | `docs/implementation/runtime/D07_flash_review_dispatch.json` |
| job_id | `hub-24-mx7znpb4` |
| session_id | `session-5b81bc6f-fdbc-46d6-9fee-958fee4aeba7` |
| tier | `flash` |
| provider | `yijing` |
| model | `MiniMax-M3.1-Flash` |

- 身份仍以 root 保存的 D07_flash_review_dispatch.json 为准（hub-24-mx7znpb4 / session-5b81bc6f-fdbc-46d6-9fee-958fee4aeba7 / tier=flash / provider=yijing / model=MiniMax-M3.1-Flash）。本次为同一原生 flash 会话的第 3 回合（q1 turn 已 done）；按 root 指示不新建 job、未虚构新 job/session 身份。runtime/D07_pro_review_dispatch.json 不存在，未借用任何其他通道收据，未把原生 pro 通道名当作底层模型名。
- 被审执行者：session `session-d51472b8-38a8-4c2d-af53-d91cbf630cad`（tier=pro，D07 主执行者（root 述：原 pro 已真实 closed turn6，本回合仅重生成 execution_report.md）；不是审批者。）
- 独立 oracle 产出者 session `session-86b6899c-b980-44b9-a3c4-14d926e65792`（tier=pro）——辅助产物提供方，不具审批权。

## 被审版本锚点

| 项 | 值 |
|---|---|
| report_version | `3` |
| report_generated_at | `2026-12-04T04:23:44+08:00` |
| report_json_sha256 | `9c5eefa95e0b443f6374aaf86f24304f5a55ed39593cb35f4fd76db5a76bd636` |
| report_md_sha256 | `7ca6ac4e213c8fc35d2be49f498529593837830a612bee5dd6b63bbf7ed0037d` |
| report_md_previous_sha256 | `30079ea8825f6862736e4e0989a9faa34b9b4de5f860385f969f3c8306729ee3` |
| change_scope | `仅 execution_report.md 重生成（NB-07 机械同步）；execution_report.json 字节未变` |
| active_data_version | `b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37` |
| physical_db | `commerce_dw_cand_gb1bc516f5a49_r01` |
| gate_state | `open` |
| schema_registry_version | `d07-schema-registry-v2` |
| metrics_registry_version | `d07-metrics-registry-v2` |
| metrics_config_sha256 | `e869e9d567ffe377fe5761fb99e9d7f60fbbf0d2a977713741585caec32b96a4` |
| parser_pin | `30.37.0` |
| owned_new_view | `commerce_dw.ads_v_category_monthly_d07` |
| owned_new_view_live_definition_sha256 | `0c9dbb78a6509ad2112e6ec6fe97ca9b9de9de7e9f63eff6e22f55266496ced0` |

- 本判定绑定上述 reviewed_artifact_version 与 fingerprints；MD 再变更后本 pass 不自动沿用。q1（D07-review-1）与 q2（D07-review-2）结论不自动沿用至本回合变动对象；q2 结论仅在原指纹未变处复用（24/25 未变，唯一变化为本回合已核的 MD）。

## 顶层 fingerprints（相对路径 → 实际 SHA256）

| 文件 | sha256 |
|---|---|
| `docs/implementation/D07/execution_report.json` | `9c5eefa95e0b443f6374aaf86f24304f5a55ed39593cb35f4fd76db5a76bd636` |
| `docs/implementation/D07/execution_report.md` | `7ca6ac4e213c8fc35d2be49f498529593837830a612bee5dd6b63bbf7ed0037d` |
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
| `docs/implementation/reviews/history/D07_review_2.json` | `c966f6fd25855c13fa5a79f36c99680f4f11499595cee384a6d7f25b9e675e41` |
| `docs/implementation/reviews/history/D07_review_2.md` | `8dd4b9242c0abb155d0417463ed036f49e7f171b3f90b4cb52b45e29efd6b955` |

- 顶层 fingerprints 以相对路径 docs/implementation/D07/execution_report.json 为键，值为该文件当前实际 SHA256（9c5eefa95e0b443f6374aaf86f24304f5a55ed39593cb35f4fd76db5a76bd636，19729 bytes，JSON 本回合字节未变）；同表含 execution_report.md 新 sha 7ca6ac4e213c8fc35d2be49f498529593837830a612bee5dd6b63bbf7ed0037d（上一轮绑定 30079ea8825f6862736e4e0989a9faa34b9b4de5f860385f969f3c8306729ee3，唯一变化项）与全部 q2 绑定指纹复核结果。history/D07_review_2.json|.md 为 q2（D07-review-2）字节不变归档（c966f6fd… / 8dd4b924…），q1 归档保持 0677836c… / 1b5af7ec… 不变。

## 逐条检查（期望 / 实际 / 判定 / 证据路径）

### R3-C01 本回合身份不虚构（同会话 turn3，未新建 job） → **pass**

- **期望**：沿用同一原生 flash 收据；不新建 job、不虚构 session/身份
- **实际**：hub-24-mx7znpb4 / session-5b81bc6f-fdbc-46d6-9fee-958fee4aeba7 / tier=flash / provider=yijing / model=MiniMax-M3.1-Flash；q1 turn 已 done，本回合同会话 turn3；runtime/D07_pro_review_dispatch.json 实测仍不存在，未借用其他通道收据
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r3_01.py`

### R3-C02 被审 JSON 字节未变、MD 为新字节，且均与 root 交付值逐字符相同 → **pass**

- **期望**：JSON sha 9c5eefa9… 完全不变；MD 新 sha 7ca6ac4e…
- **实际**：独立复算：execution_report.json sha=9c5eefa95e0b443f6374aaf86f24304f5a55ed39593cb35f4fd76db5a76bd636（19729 B）——与 q2 绑定值及 root 述值三者全同；execution_report.md sha=7ca6ac4e213c8fc35d2be49f498529593837830a612bee5dd6b63bbf7ed0037d（10944 B）——与 root 述值逐字符相同（上一轮为 30079ea8…）
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r3_01.py`

### R3-C03 【NB-07 闭环·机械同步】MD 标题与报告版本取自 JSON report_version=3 → **pass**

- **期望**：MD 不得再自称 v2；标题/报告版本应与 JSON report_version 一致
- **实际**：MD 首行='# D07 执行报告 v3（ready_for_review，未自批）'；正文『生成：2026-12-04T04:23:44+08:00；**报告版本：3（当前唯一 current；v1 与 v2 均已归档 history/ 并标 superseded）**』；与 JSON report_version=3 一致；全文再无『执行报告 v2』『报告版本：2』残留，也无『只列 v1』的旧措辞
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r3_03.py`

### R3-C04 【NB-07 闭环·机械同步】归档段机械取自 JSON superseded_history 及其绑定 index（v1/v2 均列） → **pass**

- **期望**：归档条目须与 index.superseded 集合一致；index 须为 JSON superseded_history.index 所绑定的那一份；v1 与 v2 均列入
- **实际**：MD 新增『## 归档（superseded；机械取自 JSON superseded_history 及其引用 index）』段：index 路径 docs/implementation/D07/history/superseded_index.json，sha 87557820c838f27b…——与 JSON superseded_history.index.sha256 逐字符一致且与实际文件实测一致；列出 6 条：v1_superseded.json/.md、readonly_grant_probes_5view_superseded.json、history/reports/、v2_superseded.json/.md，与 index.superseded 集合全等（差集为空）；6 条实物均存在（history/reports/ 实测 20 件），且 MD 明确『current 唯一权威：docs/implementation/D07/execution_report.json（本 MD 由该 JSON 机械生成；JSON sha 9c5eefa95e0b443f…）』
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r3_03.py`

### R3-C05 MD 重要事实/指纹/边界与同一 JSON 完全一致 → **pass**

- **期望**：MD 的关键值、哈希、边界、未执行清单、命令链须与同一 JSON 一致且可追溯
- **实际**：逐项扫描 0 缺失：data_version、physical_db、gate=open、schema/metrics 注册表版本与 sha（147213afc352bb84… / 17ba7a05348a3fa2…）、指标契约 sha e869e9d567ffe377…、自有视图 fq_name 与 live sha 0c9dbb78a6509ad2…、ownership=created、安装证据路径、sqlglot 30.37.0、M11 端点；边界/计数 36/36、37/37、12+12+13、13221498.11、170726.63、13591643.70、calls=0、模型 failed、6 视图；oracle 三件 sha（34cad05c…/a35a0708…/31b8d595…）与收据 b9eda11d…、index sha 87557820…；MD 全部 16+ 位 hex token 均可追溯到 JSON 或 live 事实（唯一『CHECK』项 9c5eefa95e0b443f… 为 MD 引用 JSON 自身 sha，自指不可内含，属正常）。未执行清单 JSON 9 键中 8 个键名在 MD 出现，第 9 键 nb05_nb06_accepted_boundary 的键名未在 MD 未执行段出现，但其完整内容已在『金标门禁』段以『NB05/06 已接受边界』显式保留（无信息丢失，属人读视图分段差异）
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r3_04.py`

### R3-C06 q2 绑定指纹逐项复核：唯一变化为 execution_report.md，其余 24 项逐字节未变 → **pass**

- **期望**：其余 SUT/代码/数据/视图/授权/注册表/测试/SQL/结果未变；唯一允许变化为 MD
- **实际**：对 q2（D07-review-2）fingerprints 全部 25 项逐项复算：24 项逐字节未变，1 项变化为 docs/implementation/D07/execution_report.md（30079ea8…→7ca6ac4e…）；非预期变化数=0。另复核：superseded_index.json 87557820…、v2_superseded.json/.md 505baed7…/d318d7c5…、q1 归档 0677836c…/1b5af7ec…、D06 权威三件 fb16b8d6…/577d10e7…/60ac1c35… 均未变
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r3_07.py`

### R3-C07 本回合未重跑任何测试/CLI/ETL/LLM，未修改执行文件 → **pass**

- **期望**：本回合只做文档与指纹核对；不得冒称新跑数据/业务测试
- **实际**：本回合实际执行的仅：读取 MD/JSON/index 内容、按 q2 绑定逐项复算 SHA256（含 25 项 q2 指纹、6 个归档对象、MD↔JSON 交叉扫描）。未运行 tests/sql_guard、tests/monthly_analysis、monthly_query --all、doris_client、install 脚本、source_oracles.py；未连接数据库、未发任何 SQL；未调用 LLM；未写入任何执行产物目录
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r3_01.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r3_03.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r3_04.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r3_07.py`

### R3-C08 四个代码/报告 NB（NB01-04）闭环保持，不因文档改动回退 → **pass**

- **期望**：NB01-04 的修复与证据须在当前版本仍然成立
- **实际**：services/sql_guard.py（sha 69056fd5…）、services/doris_client.py（sha 215f6aaa…）、tests/sql_guard/test_sql_guard.py（sha c815bf3c…）、tests/monthly_analysis/test_golden.py（sha 8b92c618…）四项 q2 绑定指纹逐字节未变——即 q2 已独立复验通过的 UDTF 继承检测/NO_APPROVED_REFERENCE、registry_used 实际路径追溯、provenance 精确化、两套件计数分列在本回合仍然成立；本回合仅确认其文档侧描述同步（MD『review-1 增量硬ening（NB01-04 已闭环；NB05/06 保留边界）』段与 JSON review1_hardening_nb_closures 一致）
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r3_07.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r3_04.py`

### R3-C09 NB-08（非阻断）逐轮命令来源注记保留且未扩改 → **pass**

- **期望**：NB08 保留为非阻断记录，不扩大到新工作
- **实际**：MD 末行保留『> NB08 命令逐轮来源注记为非阻断记录，保留原样（本轮不扩改，JSON 未动）。』；JSON 未增删 NB08 相关字段（executed_real_commands 仍为 8 条、含原有『（先前轮保留）--nl-eval』标注）；未新增执行、未改写命令链
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r3_04.py`

### R3-C10 NB-05/NB-06 accepted 边界保留，未假装修复 → **pass**

- **期望**：NB05/NB06 为已接受边界，保留不扩改、不声称已修复
- **实际**：MD 金标门禁段保留『NB05/06 已接受边界』整段（内建 system 元数据 Select_priv 存在但 app 仅可见 6 批准业务视图、app 无 SHOW_VIEW_priv、live DDL 管理侧核验 6/6、运行时字段/类型+版本校验兜底、未撤销元数据默认权、未新增 SHOW_VIEW 权）；MD 保护边界段保留『仅增授新视图 SELECT；不授候选基表、不恢复全库、无 SHOW_VIEW/管理权、无服务端 root fallback』；JSON not_executed_not_claimed.nb05_nb06_accepted_boundary 条目未改动。两项状态仍为 retained-accepted-boundary（非 resolved）
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r3_04.py`

### R3-C11 未执行/不冒称清单保持诚实，未越界宣称 → **pass**

- **期望**：RAGFlow/M3/自然语言 SQL/完整前端任务系统/M4/六库重建 仍须列未执行
- **实际**：MD 未执行段逐条保留 ragflow_upload_vector、natural_language_sql、full_agent_chain、m4_items、nl_eval、minimum_grant_reverification、six_kb_rebuild、old_ranking_view_status；模型理解仍『failed（端点不可达，calls=0）——独立分列保留，未通过也未冒称，不并入门禁；未重复调用』；本回合未新增任何完成性表述
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r3_04.py`

### R3-C12 q1/q2 记录不可变，本回合只新增历史 → **pass**

- **期望**：不改历史原判定；q2 字节保留 history
- **实际**：q2 原字节已原样存入 docs/implementation/reviews/history/D07_review_2.json|.md（sha c966f6fd25855c13… / 8dd4b9242c0abb15…，与写入前逐字节相同）；q1 归档 reviews/history/D07_review_1.json|.md 保持 0677836c7eb0a6cb… / 1b5af7ec0cc646a5… 未变；两轮原判定（q1 pass/0 阻断、q2 pass/0 阻断）原文保留于本记录 history 数组
- **证据路径**：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r3_07.py`

## 阻断项（blocking_findings）

- **无**。本轮 12 条检查全部通过，阻断项 0。

## 非阻断项与状态（NB-01..04 闭环保持，NB-05/06 边界保留，NB-07 本轮闭环，NB-08 保留）

### NB-01 — SQL Guard 拒绝节点名表未覆盖被 sqlglot 建模的表函数节点 exp.Unnest

- **状态**：`resolved-in-review-2`（severity：medium-non_blocking (原)）
- 原发现：guard 拒绝名表含 Anonymous（未建模调用回退形态）但不含 Unnest；`SELECT * FROM UNNEST(ARRAY(1,2)) LIMIT 1` 曾被 validate_sql 接受（零对象引用，无数据泄露/写入路径）。
- **第2回合闭环情况**：已闭环。改为按真实继承 API 检测：全树 isinstance(node, exp.UDTF)（30.37.0 实测 Unnest/Explode/Posexplode mro 含 UDTF）+ Lateral 显式拒绝 + NO_APPROVED_REFERENCE 兜底；新增 6 例定向回归；套件 36/36。
- **第2回合独立复验**：本人自建 27 例独立对抗 27/27 符合预期（裸/混合/CTE/子查询/UNION 分支/EXPLODE/POSEXPLODE/FLATTEN/EXPLODE_OUTER/GENERATE_SERIES/TABLE()/LATERAL VIEW/LATERAL 子查询 全拒；SUM+CAST+窗口/纯 CTE/CTE+窗口+GROUP BY/派生表/UNION 两批准视图/别名 AS unnest/字面量 'UNNEST(ARRAY(1))'/注释 /* UNNEST */ 全放行）。别名/字面量/注释均放行可证『非字符串特判、非注释绕过』。
- **第3回合状态**：本回合保持闭环：相关代码/测试/注册表/报告字段指纹逐字节未变（q2 绑定指纹复核 24/25 未变，唯一变化为 MD），闭环不因本次文档同步而回退。
- 残留：无（FLATTEN 走 exp.Table 非 Identifier 路径 → TABLE_FUNCTION 拒绝，非 UDTF 继承路径；覆盖完整）。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_adv.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_08.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_sqlguard.txt`

### NB-02 — 执行报告 provenance 措辞与 oracles.json 实际哈希不严格相符

- **状态**：`resolved-in-review-2`（severity：low-non_blocking (原)）
- 原发现：provenance 称『文件 SHA 与圈定本逐字节相符』；实测 source_oracles.py/brief.md 相符，但 oracles.json 当前 31b8d595… 与收据 b9eda11d… 不同（仅时间戳变动）。
- **第2回合闭环情况**：已闭环。报告与 MD 改为精确事实：source_oracles.py（34cad05c…）与 brief.md（a35a0708…）与收据逐字节相符；oracles.json 当前快照 31b8d595… 因重算时间戳与收据 b9eda11d… 不同，本报告绑定当前快照 hash，16 case 经独立源复算语义全等；不再称三文件 SHA 全同。
- **第2回合独立复验**：逐条事实核验通过；本人 Temp 副本重算 source9_ok=true/16 case/diff=0，与持久快照深比较仅 /metadata.started_at 与 /metadata.finished_at 两项差异（16 case 语义全等）；repo 内 oracles.json sha 未变（未原地重算）。
- **第3回合状态**：本回合保持闭环：相关代码/测试/注册表/报告字段指纹逐字节未变（q2 绑定指纹复核 24/25 未变，唯一变化为 MD），闭环不因本次文档同步而回退。
- 残留：无。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_24.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_25.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/oracle_rerun_r2/oracles.json`

### NB-03 — registry_used 记录的注册表 hash 取自默认目录而非实际被校验的文件

- **状态**：`resolved-in-review-2`（severity：low-non_blocking (原)）
- 原发现：execute_approved 的 registry_used 固定读默认 knowledge/generated/d07/ 下文件计算 sha，注入 registry_dir 时记录的不是本次实际加载校验的文件。
- **第2回合闭环情况**：已闭环。load_registries 新增返回 registry_dir_used / paths / sha（对实际读取字节计算）/ schema_entries / metric_entries，execute_approved 全部改用该结构；保留全部 version/gate/契约校验；新增 S10 正向追溯回归。
- **第2回合独立复验**：本人独立注入同语义、字节不同的替代注册表目录：查询真实执行（count=23），registry_used 记录替代目录/替代文件路径/替代文件字节 hash（8dfb60cf… ≠ 默认 147213af…）/schema_entries 6 条含新视图/metric_entries 7 条；同时 8 条负向漂移在替代路径下 8/8 fail-closed，未绕过版本门禁、未新增权限。
- **第3回合状态**：本回合保持闭环：相关代码/测试/注册表/报告字段指纹逐字节未变（q2 绑定指纹复核 24/25 未变，唯一变化为 MD），闭环不因本次文档同步而回退。
- 残留：无。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_nb03.py; services/doris_client.py`

### NB-04 — 报告把两类不同套件的拒绝项混列于『11 项』表述

- **状态**：`resolved-in-review-2`（severity：low-non_blocking (原)）
- 原发现：governance_security 写作『11 项真实被拒』，但枚举内容混入了 tests/sql_guard（30 例）的 guard 子类与 tests/monthly_analysis 的 S 系列（11 例）。
- **第2回合闭环情况**：已闭环。报告分列：tests/sql_guard 拒绝矩阵 36/36（30 原例 + NB01 定向 6 例）；tests/monthly_analysis 37/37 = 业务金标 12 + 治理/安全/追溯 12（含 S10）+ 独立 oracle 交叉 13；『11 项』措辞与『11 项』计数在 JSON/MD 中均已消失。
- **第2回合独立复验**：独立统计测试方法数与报告声明一一对应（12 个 test_G、12 个 test_S、13 个 test_X、6 个 test_nb01_*）；报告与 MD 中无 30/30、无 36/36 旧值冒作当前。
- **第3回合状态**：本回合保持闭环：相关代码/测试/注册表/报告字段指纹逐字节未变（q2 绑定指纹复核 24/25 未变，唯一变化为 MD），闭环不因本次文档同步而回退。
- 残留：无。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_11.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_16.py`

### NB-05 — app 账户保留 internal.information_schema / internal.mysql 的 Select_priv（元数据可枚举）

- **状态**：`retained-accepted-boundary (未修复，按 root 指示保留)`（severity：low-non_blocking (原)）
- 原发现：app 持有内建 system 元数据 Select_priv；可枚举对象名。
- **第2回合状态**：按 root 指示保留为已接受边界，本轮未扩改、未撤销权限（报告 not_executed_not_claimed.nb05_nb06_accepted_boundary 已如实标注，不假装修复）。
- **第2回合独立复验**：陈述仍属实：app 实测 information_schema.tables 中非系统对象恰为 6 个批准业务视图（候选物理库/主库基表/历史库不可见）；root 侧 SHOW ALL GRANTS 显示 commerce_app@% 仍为 6 条视图 SELECT + information_schema/mysql Select_priv，与 q1 完全一致（无新增权限）。
- **第3回合状态**：本回合保持原样（保留为已接受边界，未扩改、未撤销权限、未新增 SHOW_VIEW；不声称已修复）；陈述在当前版本仍成立。
- 整改/闭环要求：（保留项，不要求本阶段整改）若后续要求最小化元数据面，可评估回收 internal.information_schema/internal.mysql 的 Select_priv。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_20.py`

### NB-06 — 运行时不做 live DDL 校验（受 app 权限约束的已接受边界）

- **状态**：`retained-accepted-boundary (未修复，按 root 指示保留)`（severity：low-non_blocking (原)）
- 原发现：app 无 Show_view_priv，运行时无法取 live view 定义；definition_sha256 由管理侧捕获，app 侧只做条目/版本比对。
- **第2回合状态**：按 root 指示保留为已接受边界，本轮未扩改（未新增 SHOW_VIEW 权），报告已如实标注。
- **第2回合独立复验**：陈述仍属实：app 侧 SHOW CREATE VIEW 实测 1105 拒绝；管理侧 6/6 视图 definition_sha256 与 schema 注册表逐字节一致（0c9dbb78…/6be58482…/856B/591B/899B/959B）；运行时以 SHOW FULL COLUMNS 字段/类型 + 版本校验兜底。
- **第3回合状态**：本回合保持原样（保留为已接受边界，未扩改、未撤销权限、未新增 SHOW_VIEW；不声称已修复）；陈述在当前版本仍成立。
- 整改/闭环要求：（保留项，不要求本阶段整改）后续若引入视图变更流水线，应把『管理侧重算 definition_sha256 并 fail-closed』写成常规门禁步骤。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_20.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_13.py`

### NB-07 — 【本轮新发现】execution_report.md 头部仍自称 v2 / 报告版本：2，与 JSON report_version=3 不一致；归档说明未列 v2

- **状态**：`resolved-in-review-3`（severity：medium-non_blocking）
- **第3回合闭环情况**：已闭环（机械文档同步）。执行者（root 述：原 pro 已真实 closed turn6）仅重生成 execution_report.md，未动 JSON、代码、数据、视图、授权、注册表、测试、SQL 或结果。本人独立复核：MD 标题='# D07 执行报告 v3（ready_for_review，未自批）'、正文『报告版本：3（当前唯一 current；v1 与 v2 均已归档 history/ 并标 superseded）』，与 JSON report_version=3 一致；新增『## 归档（superseded；机械取自 JSON superseded_history 及其引用 index）』段——index sha 87557820c838f27b… 与 JSON superseded_history.index.sha256 逐字符一致且与实际文件一致；归档 6 条目与 index.superseded 集合全等（差集为空），v1 与 v2 均列入，6 条实物均存在（history/reports/ 实测 20 件）；MD 另注『current 唯一权威：…execution_report.json（本 MD 由该 JSON 机械生成；JSON sha 9c5eefa95e0b443f…）』。全文无残留 v2/报告版本：2 标签。
- **第3回合独立复验**：MD↔JSON 全量交叉扫描 0 缺失：15 项关键事实（data_version/physical_db/gate/注册表版本+sha/指标契约 sha/视图 fq_name+live sha/ownership/安装证据路径/sqlglot/M11 端点）全部一致；边界与计数（36/36、37/37、12+12+13、13221498.11、170726.63、13591643.70、calls=0、模型 failed、6 视图）全部一致；oracle 三件 sha 与收据 b9eda11d… 对照关系完整；未执行清单 9 键中 8 个键名在 MD 出现；8 条命令链齐备；MD 全部 16+ 位 hex token 可追溯到 JSON 或 live 事实。q2 绑定 25 项指纹复核：24 项逐字节未变，唯一变化为 execution_report.md（30079ea8…→7ca6ac4e…），非预期变化数 0。
- **第3回合范围声明**：本回合仅确认 NB-07 的文档机械同步；未重跑任何测试/CLI/ETL/LLM，未主张新跑数据或业务测试证据。
- 残留：无（机械同步类，已闭环）。
- 详情：docs/implementation/D07/execution_report.md 当前 sha 30079ea8825f6862…，首行标题为『# D07 执行报告 v2（ready_for_review，未自批；v1 已归档 history/ 标 superseded）』，第二行写『报告版本：2』；而同一报告的 JSON 为 report_version=3（generated_at 2026-12-04T04:23:44+08:00，MD 同）。MD 正文内容确为 v3（36/36、37/37=12+12+13、NB02 精确 provenance、NB05/06 边界），且 MD 的『保护边界』只说『旧 D07 报告/结果/5 视图阶段探针已归档 history/’，未点名 v2 报告本身亦已归档为 history/execution_report_v2_superseded.json|.md（superseded_index.json 已列 v1+v2）。
- **为何不阻断**：本项为标签级文档一致性缺陷，不触及任何已核实事实：18 项 deliverable + 4 项附加哈希全部可复现；12 份 canonical 结果与独立复跑逐份一致；MD 与 JSON 的 data_version、physical_db、live 定义 sha、sqlglot、oracle 三件 sha、13221498.11/170726.63/13591643.70、36/36、37/37、12+12+13、calls=0、9 个未执行项、8 条命令全部一致；MD 的两个 64 位 token 均可追溯到 JSON。机器可读权威侧唯一且正确：JSON report_version=3 + superseded_index.json（sha 87557820…）同时列 v1/v2 为 superseded 并指明 current_authority，不存在第二个 current 指针。读者虽会看到『v2』标题，但 MD 正文已明确写出 NB01–NB04 的修复内容与新计数，不会误判实质结论；q1 所绑 v2 字节已不可变归档，可追溯性未丢。
- 整改/闭环要求：G3 放行前修正并由同一机器结果重生成 MD：标题与『报告版本』改为 v3/3（直接取 JSON 的 report_version，不得手工另写）；归档说明补列 v2 报告已归档为 history/execution_report_v2_superseded.json|.md（sha 505baed7…/d318d7c5…）。修正后重算 MD sha 并更新报告/本记录指纹。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_16.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_23.py; docs/implementation/D07/execution_report.md`

### NB-08 — 【本轮新发现】执行报告『真实命令链』未逐轮标注哪些命令在本轮重跑、哪些为前轮证据复用

- **状态**：`open-non_blocking (保留，按 root 指示不扩改)`（severity：low-non_blocking）
- **第3回合状态**：本回合原样保留、未扩改：MD 末行保留『NB08 命令逐轮来源注记为非阻断记录，保留原样（本轮不扩改，JSON 未动）』；JSON executed_real_commands 仍为 8 条、未增删。
- 详情：v3 报告 executed_real_commands 共 8 条，与 v2 同。其中 d07_install_category_view.py（安装证据 mtime 03:59:38）、--capture-schema/--capture-metrics/--gen-docs（注册表 captured_at 04:04:42）、Temp/d07_verify_view.py（d07_view_oracle_check.json mtime 04:07:17）、--selfcheck（d07_selfcheck_v2.txt，与 q1 同 sha 3de65ea4…）、--nl-eval（nl_intent_eval.json mtime 03:51:12，exit 4）均为前轮产出；本轮实际重跑的是 guard 套件（日志 d07_sqlguard_v3.txt）、golden 套件（日志 d07_golden_v6.txt）、monthly_query --all（canonical reports mtime 04:21:38）。
- **为何不阻断**：root 本轮明确指示『不重新跑 D06 ETL/不再 LLM 调用/不重复安装 view』且『未改的 DDL/注册表/sourceoracle/权限可复用 q1 绑定并核 SHA』，故复用前轮命令证据并附可复现 sha 属被授权做法；所引全部产物 sha 仍逐一可复现（18/18 deliverable + 4 附加 + 各日志），不存在失效或伪造引用；未执行项亦未因此被写成通过。
- 整改/闭环要求：建议下版在命令链逐条标注『本轮重跑 / 前轮复用（sha + 轮次）』，使 exit 实录的归属可逐条追溯；不要求本阶段整改。
- 证据：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_22.py; C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/r2_13.py`

## 未核实 / 本阶段范围外（不得据此宣称完成）

- 本回合为【仅 MD 文档确认】：未重跑 tests/sql_guard、tests/monthly_analysis、monthly_query --all，未重跑 ETL/装载/发布，未调用 LLM，未执行任何数据库探针；不冒称新跑数据/业务测试。
- q1（D07-review-1）与 q2（D07-review-2）的数据/业务/安全结论按原指纹复用：相关指纹逐字节未变方适用；本回合未重新主张这些结论的证据强度。
- NB08 仍为非阻断记录（逐轮命令来源未逐条标注），按 root 指示保留原样、不扩改。
- NB05/NB06 仍为已接受边界（app 内建 system 元数据 Select_priv 保留、运行时不做 live DDL 校验），保留不扩改，不冒称已修复。
- RAGFlow Schema/Metrics 上传与向量检索、完整 M3 知识检索：仍未做，报告如实列未执行；本判定不得被解读为 M3 完成。
- 任意自然语言 SQL / 模型理解链路：未开放；模型理解测试仍 failed(calls=0)，未并入门禁；模板 12/12 通过不等于模型理解通过。
- 完整前端/任务系统重构、既有数据库 Agent 三入口与仍写 MySQL 提示词改造：仍未做（root 豁免）。
- M4（物流差评、500-1000 条评论硬过滤）、六库全量重建与完整分层字典：仍未做。
- D06 非阻断 6 项与 runtime/D06_downstream_evidence_policy.json 所列边界属已接受依赖，未冒称已修复。
- 本判定仅覆盖 D07 当前版本（JSON sha 9c5eefa9… / MD sha 7ca6ac4e…）；MD 再变更后本 pass 不自动沿用；不启动下一阶段。

## 历次历史（保留各轮结论与阻断闭环摘要）

### 第 3 轮 — D07 第 3 回合【仅 MD 文档确认】：核实 NB-07 机械同步（MD 标题/报告版本取自 JSON report_version=3；归档段机械取自 JSON superseded_history 及其绑定 index，v1/v2 均列），并核对其余被审对象原指纹未变

- 时间：2026-12-04T04:37:04+08:00
- 评审/执行方：/root 派发的独立 DSH flash 子 Agent（同一原生 flash 会话第 3 回合；job hub-24-mx7znpb4 / session-5b81bc6f-fdbc-46d6-9fee-958fee4aeba7 / tier=flash / provider=yijing / model=MiniMax-M3.1-Flash；q1 turn 已 done，本回合未新建 job、未虚构身份）
- 判定：**pass**（阻断 0，非阻断 8）
- 方法：只读核对：MD/JSON 实际 SHA256 与 root 交付值逐字符比对；MD 标题与报告版本对 JSON report_version 的机械一致性；MD 归档 6 条目与绑定 index.superseded 集合全等性、index sha 与 JSON 引用一致性、归档对象实物存在性；MD↔JSON 关键事实/边界/计数/未执行清单/命令链/hex token 可追溯性全量交叉扫描；q2 绑定 25 项指纹逐项复算；q1/q2 归档与 D06 权威三件复核。
- 受审对象：docs/implementation/D07/execution_report.json (report_version=3, sha 9c5eefa9…，19729 B，本回合字节未变)；docs/implementation/D07/execution_report.md (sha 7ca6ac4e…，10944 B，本回合唯一变化对象；上一轮 30079ea8…)；docs/implementation/D07/history/superseded_index.json (sha 87557820…，未变)；docs/implementation/D07/history/* 6 个归档对象（v1/v2/探针/reports 20 件，未变）；q2 绑定的其余 24 项指纹（代码 4 / 测试 2 / 注册表与文档 3 / lock 1 / 证据 6 / D06 权威 3 / 归档与 q1 记录 5）；docs/implementation/reviews/history/D07_review_1.json|.md（q1，未变）
- 说明：本回合未修改任何执行产物，未运行任何测试/CLI/ETL/LLM，未连接数据库；仅写 docs/implementation/reviews/D07_review.json|.md（当前轮）与 docs/implementation/reviews/history/D07_review_2.json|.md（q2 字节不变归档，sha c966f6fd… / 8dd4b924…）；核验脚本与明细留在系统临时目录 C:/Users/Administrator/AppData/Local/Temp/d07_review_flash。NB07 由 open 转为 resolved；NB01-04 闭环保持；NB05/06 保持 accepted 边界；NB08 保持非阻断且未扩改。

### 第 2 轮 — D07 独立增量复审第 2 回合：核验 q1 六项 non-blocking 的定点修复（NB01/02/03/04 闭环，NB05/06 保留边界），并对变动后的源码/测试/报告独立重判

- 时间：2026-12-04T04:28:53+08:00
- 评审/执行方：/root 派发的独立 DSH flash 子 Agent（同会话第 2 回合；job hub-24-mx7znpb4 / tier=flash / provider=yijing / model=MiniMax-M3.1-Flash）
- 判定：**pass**（阻断 0，非阻断 8）
- 不可变归档：docs/implementation/reviews/history/D07_review_2.json (sha c966f6fd25855c13fa5a79f36c99680f4f11499595cee384a6d7f25b9e675e41)；docs/implementation/reviews/history/D07_review_2.md (sha 8dd4b9242c0abb155d0417463ed036f49e7f171b3f90b4cb52b45e29efd6b955)
- 说明：q2：17 项检查全 pass、0 阻断、8 项非阻断/状态项（NB01-04 resolved、NB05/06 retained-accepted-boundary、NB07 open-new=MD 头部版本标签与 JSON 不一致、NB08 open-new=命令链未逐轮标注）。q2 原字节不可变保留于 docs/implementation/reviews/history/D07_review_2.json|.md（sha c966f6fd… / 8dd4b924…）及 root 快照；q2 所绑 25 项指纹在本回合复核：24 项未变，唯一变化为本回合已核的 execution_report.md。

### 第 1 轮 — D07 阶段独立审批第 1 轮（被审版本=report_version=2，sha 505baed7…，现归档为 history/execution_report_v2_superseded.json）

- 时间：2026-12-04T04:16:05+08:00
- 评审/执行方：/root 派发的独立 DSH flash 子 Agent（job hub-24-mx7znpb4 / tier=flash / provider=yijing / model=MiniMax-M3.1-Flash）
- 判定：**pass**（阻断 0，非阻断 6）
- 不可变归档：docs/implementation/reviews/history/D07_review_1.json (sha 0677836c7eb0a6cba5b13362c4b2c5803ebefccad6cb0795a2e63f1fc8bf2ff5)；docs/implementation/reviews/history/D07_review_1.md (sha 1b5af7ec0cc646a57d5e74d21514cc6761d6ea234d9578b06732982031886e66)；docs/implementation/D07/history/execution_report_v2_superseded.json (sha 505baed7832d7aa9b93b44ad5ced8bb4035142c557df2ad5f278813ea82a177f)
- 说明：q1：20 项检查全 pass、0 阻断、6 项 non-blocking（NB01 UDTF 漏拒 / NB02 provenance 措辞 / NB03 registry_used 取默认目录 / NB04 计数混列 / NB05 元数据默认权 / NB06 运行时无 live DDL 校验）；q1 原字节不可变保留于 docs/implementation/reviews/history/D07_review_1.json|.md（sha 0677836c… / 1b5af7ec…）与 root 快照 runtime/D07_pre_hardening_review1_snapshot。

### 第 0 轮 — D07 阶段内部迭代 v2→v3：按 D07-review-1 的 NB01/NB02/NB03/NB04 定点修复（guard UDTF 继承检测 + NO_APPROVED_REFERENCE；doris_client registry_used 取实际加载路径；provenance 精确化；两套件计数分列；新增 6 例 guard 回归与 S10 正向追溯回归），NB05/NB06 按 root 指示保留边界；其后仅重生成 MD 完成 NB-07 机械同步

- 时间：2026-12-04T04:23:44+08:00
- 评审/执行方：D07 主执行者（native DSH pro，会话 session-d51472b8…；root 述：原 pro 已真实 closed turn6，本回合仅重生成 execution_report.md）
- 判定：**非审批（执行者自述 ready_for_review=true，review_status=awaiting independent reviewer，未自批）**
- 已取代归档：docs/implementation/D07/history/execution_report_v2_superseded.json/.md；docs/implementation/D07/history/execution_report_v1_superseded.json/.md；docs/implementation/D07/history/readonly_grant_probes_5view_superseded.json；docs/implementation/D07/history/reports/（旧 20 件）
- 说明：归档索引见 docs/implementation/D07/history/superseded_index.json（sha 87557820…，同时列 v1 与 v2 并指明 current_authority）。

## 核验工件位置

- 目录：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash`
- 索引：`C:/Users/Administrator/AppData/Local/Temp/d07_review_flash/evidence_r3/verification_index.json`（sha256 `03c663bfc794bbbd666871da2a45410caca9b600a86c62c05ce09f9d8d635a98`）
- 本回合核验脚本与明细留在系统临时目录；仅写 docs/implementation/reviews/D07_review.json|.md（当前轮）与 docs/implementation/reviews/history/D07_review_2.json|.md（q2 字节不变归档）；未改动任何 D07/D01-D06 执行产物，未运行任何测试/CLI/ETL/LLM。
  - `r3_01.py`：当前 MD/JSON 实际 SHA256 与 root 交付值逐字符比对
  - `r3_03.py`：MD 标题/报告版本取自 JSON report_version；归档段 6 条目与绑定 index.superseded 集合全等、index sha 与 JSON 引用一致、归档对象实物存在
  - `r3_04.py`：MD↔JSON 关键事实/边界/计数/未执行清单/命令链/hex token 追溯扫描
  - `r3_07.py`：q2 绑定 25 项指纹逐项复核（24 未变、仅 MD 变）＋ q2/q1 归档、D06 权威三件复核

## 评审边界

- 本回合仅只读文档与指纹核对：未重跑 tests/sql_guard、tests/monthly_analysis、monthly_query --all，未重跑 ETL/装载/发布，未调用 LLM，未执行数据库探针。
- 未修改任何执行产物、报告、注册表、canonical results、已发布 manifest、pointer、gate、源 CSV 或业务事实。
- q2 的数据/业务/安全结论按原指纹复用（指纹未变即结论仍适用），未在本回合重新主张新跑证据。
- q1 与 q2 记录不修改：q2 原字节另存 reviews/history/D07_review_2.json|.md（sha c966f6fd… / 8dd4b924…），q1 归档保持 sha 0677836c… / 1b5af7ec… 不变。
- 不扩大到新工作：NB08 仍为非阻断记录（按 root 指示保留原样，不扩改）；NB05/NB06 仍为已接受边界（保留，不扩改）。
- 本判定只覆盖 D07 当前版本；不启动下一阶段，不宣告整个项目上线。

---

*本记录只覆盖 D07 当前版本（JSON 9c5eefa9… / MD 7ca6ac4e…）；MD 再变更后本 pass 不自动沿用。不启动下一阶段；不自行宣告整个项目上线。*
