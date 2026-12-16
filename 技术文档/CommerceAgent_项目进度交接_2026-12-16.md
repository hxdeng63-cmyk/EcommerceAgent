# CommerceAgent 项目进度交接（2026-12-16）

快照时间：2026-12-16T00:51:29+08:00（Asia/Shanghai）。工作区：`E:\python\code\MultiAgent`。

**本窗口已完成 M6-B1 独立审批和 root 签收，按用户要求暂停。M6-B2 未派发。下一窗口收到用户继续指令后，从 B2 接续。**

本交接记录已经执行的成果和明确剩余范围。正式开发入口已达 20/20；完整 V1.0.0 尚未最终验收。

## 1. 当前节点与可用成果

| 主线 | 当前状态 | 边界 |
|---|---|---|
| 目标与部署 | Doris 为最终数仓；本机开发可用是本轮交付目标 | MySQL 为历史临时验证/后续引擎对照；无需生产机、生产 DNS、HA、多 BE |
| Doris 新版本 | 已构建、对账、依赖发布及实际只读应用消费 | 当前正式开发组合使用下列已签数据库身份；不因名称含 cand 而重建或等生产部署 |
| M01–M20 指标 | 后端、图链、守卫与默认新会话已正式 20/20 | 完整20真实候选资格及独审已签；root激活后另有真实M18、知识请求证据 |
| Agent 编排 | 统一入口、调度/执行owner、持久化任务/事件、指标链、知识消费者已落地 | M6新工具统一聊天接线与旧复合经营意图parity仍待B5 |
| 新版核心 KB | 53文档/53chunk，真实发布、embedding、检索已签收 | 主要是Schema/Metrics/方法，不等于六类知识覆盖完成 |
| 评论检索 | 已有800条旧评论索引继续保留 | 不是全量有效评论；多版本扩容待B3 |
| M6-B1 | **5个standalone工具正式通过**：RFM、客户留存Cohort、商品/品类/卖家ABC | 新工具尚未接默认聊天；与B2计划的3工具合计8工具，本轮只完成前5个 |
| M6-B2/B3/B4/B5 | 未完成，按依赖继续 | B2未派发；可选B2b不默认加入 |
| M7 | 人工校准包已准备/独审，但12条标签仍空白 | 未构成人工gold/独立留出集；独评、消融、引擎对照和最终交付待完成 |

本机服务在本次交接读取时仍运行：PID **51244**、单worker、模型 `glm-5.4`。本轮没有停服务，也没有创建后续轮询自动化。

入口：<http://127.0.0.1:8774/unified>。原5会话、4条历史turn、5条原alias映射及冻结v1 cutover marker均已保护；新会话用新版组合，旧会话保留旧组合。

## 2. 本轮 M6-B1 验收结果

- 作者：`session-c77b0dfa-e892-458b-9dc0-ae5e717486b6`，实施实际第 **2** 回合，已停写。
- 独立审批：`session-cc8eb927-dd3c-4f36-b519-df74dcfee266`，业务审批实际第 **1** 回合；追溯补正实际第 **2** 回合，均已停写。原生Pro，`yijing/glm-5.4`，不是作者会话。
- 作者针对性测试 **51/51**；独审复跑51项、零skip。独立真实DW检查 **149/149**，自写控制SQL **37条**，CLI stdout模式 **2个真实子进程**成功。
- Root核 **38冻结文件、2124不可变见证、16仓外原件、9新增源码**；逐项核验独审指纹后采纳。没有重复全20或最终48全集。
- 7项非阻断发现完整保留在独审与root采纳中，B5前置条件见第5节。

真实业务锚点（本批全历史参数为 `start=2016-01-01, as_of=2018-12-01`，金额为有效商品price、BRL）：

| 工具/校验 | 已核结果 |
|---|---|
| RFM | 93,350客户、96,470订单、金额13,220,248.93；逐客户R/F/M和分档零差异 |
| 送达可观察性 | 8条delivered订单送达timestamp为NULL，金额1,249.18，显式排除；13,220,248.93+1,249.18=已签M01 13,221,498.11，96,470+8=已签M02 96,478 |
| 时间边界 | 使用实际TIMESTAMP `< as_of 00:00:00`；2018-01-01 05:47:11那条送达被排除，as_of推一天恰多纳1条 |
| Lookback | effective_start取请求start与as_of-N的交集；窗口内/排除切片订单和金额守恒 |
| Cohort | 全历史首次可观察购买先于cohort过滤；校验窗口as_of=2018-01-01，39,964客户，逐单元格重算一致；右截尾NULL，月活/累计复购分开 |
| ABC | 商品32,214、品类74、卖家2,970个输出键；逐键金额/分档及三总额与同谓词控制一致；bridge.item_amount与price口径已用真SQL核实 |

真实数据中没有精确午夜、零金额客户、未知商品/卖家或负价实例的部分边界，由明确的合成fixture与守恒验证覆盖，不能称为真实样本覆盖。F维度97%客户同值造成分档塌缩已如实标注，不人为拆档。

本轮9个新增文件：

- [services/analysis_surface.py](E:/python/code/MultiAgent/services/analysis_surface.py)
- [services/sql/analysis_rfm.sql](E:/python/code/MultiAgent/services/sql/analysis_rfm.sql)
- [services/sql/analysis_customer_cohort.sql](E:/python/code/MultiAgent/services/sql/analysis_customer_cohort.sql)
- [services/sql/analysis_abc_product.sql](E:/python/code/MultiAgent/services/sql/analysis_abc_product.sql)
- [services/sql/analysis_abc_category.sql](E:/python/code/MultiAgent/services/sql/analysis_abc_category.sql)
- [services/sql/analysis_abc_seller.sql](E:/python/code/MultiAgent/services/sql/analysis_abc_seller.sql)
- [tests/test_analysis_surface.py](E:/python/code/MultiAgent/tests/test_analysis_surface.py)
- [tests/test_customer_analysis_tools.py](E:/python/code/MultiAgent/tests/test_customer_analysis_tools.py)
- [ops/analysis/run_analysis.py](E:/python/code/MultiAgent/ops/analysis/run_analysis.py)

原合同草稿未改；本轮最终合同在 `docs/implementation/M6-B1/implementation/contracts.json`。以后以最终合同/实现/独审为准。

## 3. 数据与权限身份

```json
{
  "dw": {
    "db": "commerce_dw_cand_g514423729791",
    "data_version": "514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0",
    "parent_manifest_path": "docs/implementation/DV-02/revision2/warehouse_runs/b_8f61fb4d2d721259_69d11b9c/run_3bafae84d0fb/manifest.json",
    "parent_manifest_sha256": "bba39105016521ce3846fc10e0b9511dc76942710bb7c6075ebe7dbad98533b2"
  },
  "kb": {
    "kb_version": "commerce-kb-514-v1",
    "release_seq": 1,
    "manifest_sha256": "83ec4d1f7375a0d4b75c7cd118ec4220f9889c2815123e5e2af75b2af1bd797f"
  },
  "index": {
    "index_version": "b80e9cc017a539b45734acf30163d13e4d8b812d4ec2e9da2fdb76eda8341cbe",
    "corpus_version": "9b660bc6b0aaac22e0c532d2acc8e2077842c4d235c8469fa204d35e43f90b9f",
    "dataset_id": "162c16d3d4de4b49b5b2ac6491170773"
  }
}
```

完整组合权威文件：[KB514_ADOPTED_BUNDLE_V1.json](E:/python/code/MultiAgent/docs/implementation/runtime/KB514_ADOPTED_BUNDLE_V1.json)。原始评论记录99,224；DS02旧pool eligible 42,687、M20 any_text 42,697、M19/body eligibility 40,968是不同定义。**B3最终分母必须由实际清洗/去重/脱敏接受集合生成**，不能直接填任一旧计数。

应用账号 `commerce_dev514_ro@172.20.0.1`，网络端点 `127.0.0.1:9030`，既有十对象SELECT。工厂 `services.commerce_metric_entry.readonly_factory()`，已签plan SHA：`f92a556224572d7b9e685c35faeceb706ec8596bba3a8ff894431359bc35ab33`。

只允许既有工厂/客户端在内部使用私有配置。禁止直接读取、打印、复制或hash凭据profile，禁止回退root/.env或给f92账号扩权。后续B3新元数据写入/发布需新精确scope和审批准入，不能沿用B1只读权限。

## 4. 下一窗口推进顺序

### 第一步：读取当前材料，核停写与源版本

先读本文件、HANDOFF/COMMANDER的**当前段落**、MC_ROOT_NEXT当前字段、B1 root采纳与M6 proposed_batches。历史通过且SHA/数据版本相同的证据直接复用。大见证映射用程序核hash，不整份dump；旧live SHA不符时先查演进归档，不恢复旧源码来迎合历史SHA。

### 第二步：M6-B2 运营分析工具

交付 `logistics_compare`、`anomaly_scan`、`sales_decomp`。基于已签B1真实API扩展analysis_surface，新增对应三SQL及针对性测试；物流小样本/Wilson区间、异常仅描述可观察变量、销售分解未舍入金额与残差守恒。继续用f92原十对象，品类使用真实bridge标签与翻译标志，不凭空补地理或维表权限。

Root先核实际API、确定精确既有/新增文件、逐字归档将演进的B1源、创建新scope/task/request，再派已验证作者的下一回合；作者停写后独立审核，通过才推进B3。CLI若须演进也列入scope并先归档。**本窗口没有创建或派发B2实施任务。**

### 第三步：M6-B3 有效评论扩容与多版本authority

从真实DS02 → corpus_common/sample → corpus_load → build_index流水线推进，不用KB53 publisher替代评论管线。明确review_id/内容重复政策、冲突与排除计数、脱敏后非空条件、accepted_keys及每批chunk映射/SHA。

重点处理 `m4_corpus_load.py` 两处sanitized_text DELETE、`m4_build_index._load_index_map`的index_map替换、m4_release全局pointer，以及review_evidence/KB reader/selector的版本依赖；旧800行、旧dataset、旧pin必须继续可读。新版本全部完成验证后才写新pointer/gate，失败批不覆盖已发布状态。

Reader/selector属于当前默认组合已绑定源码。演进前要隔离候选或明确开发维护流程、归档旧字节，审核后由root发新组合授权；不要直接手改旧final grant/registry以掩盖source drift。

### 第四步：M6-B4 六类知识覆盖

六类为 Schema_KB、Metrics_KB、Business_KB、Analysis_KB、Reviews_KB、Reports_KB。依据既有审批素材与B1/B2实现生成新知识版本和覆盖报告，不覆盖已签53。年份/地区/来源/许可明确；自编规则标project_rule；内部历史报告与外部行业资料分开。文档数量服从真实覆盖和许可，不凑数。

### 第五步：M6-B5 统一接线与RC

接入全部M6工具及每turn DW–KB–index绑定、owner/取消/预算与FactRef守卫；修复第5节前置问题，补旧复合经营意图parity。先定位并绑定完整48清单/SHA，再在集成完成后的RC集中运行。本轮51测试或先前U3 48/48基线不等于当前新版最终RC通过。

### 第六步：M7 独立评估及最终交付

建立真正未暴露留出集，完成实际人工确认、SQL/RAG/Agent与安全评估、消融、同数据同口径Doris/MySQL对照、失败报告、恢复/启动说明、演示和贡献说明。已有12条是已暴露校准样例，标签仍空，不是heldout；只有实际人员确认才算人工gold。保留已签空模板，用副本提交真实标注，不由Agent代填。

Marketing Funnel新场景、持续外部补采、HA/多BE、复杂前端及生产部署是后续扩展，不作为本轮原V1收尾前置。可选B2b独立analytics身份/装饰维度不默认加入。

## 5. 留给后续的已知问题

| 问题 | 处理要求 |
|---|---|
| B1 NB-1：CLI文件模式只允许作者两个目录且可覆盖同名冻结证据 | 当前复跑用默认stdout、不要传`--out-dir`；B5文件模式复用前改为受控可配置输出并拒绝覆盖，按scope演进 |
| B1 NB-2：全局anchor文件未列进B1运行时DEPENDENCY_WITNESSES | 旧DV-02清单已钉住且当前漂移会拒绝；未来版本补精确SHA绑定 |
| B1 NB-3：注入connection_factory的fixture未在envelope标记 | CLI不可达；B5必须标注injected provenance或在真实入口拒绝，不能把合成fixture当真实DW |
| B1 NB-4：commands.json重复out-dir/quiet尾部 | 真实argv以证据`_cli.argv`为准；新版本修命令记录，不改已签原件 |
| B1 NB-5/6 | ABC可补订单grain防御；category_key实际为bridge原标签（英文/葡语/UNKNOWN），不是代理键，不假定语言统一 |
| 状态接口旧摘要 | `/api/unified/metrics`顶层仍旧8/20；嵌套default_bundle为真实final verified20/20，B5统一修正 |
| M18呈现 | 支付类型被摘要称“品类”，金额分子/分母继承ratio单位；原报告金额正确，B5修展示与事实单位 |
| runtime_dir布局 | 保持canonical output/unified两根；非canonical布局尚未干净支持 |
| 复合经营场景 | 候选期knowledge成功不等于commerce复合全部成功；B5/最终48必须补齐 |
| M7人工 | 12条空标注仍待真实人员；不能用继续指令、AI互审或计划同意冒充人工确认 |

NB-7是root在审查期间更新未冻结MC_ROOT_NEXT的记账观察，38/2124/16/9原件不变，不是产品漂移。

## 6. DSH会话与操作命令

| 角色 | 原生SID | 停止回合 | 后续用法 |
|---|---|---:|---|
| B1实施作者 | `session-c77b0dfa-e892-458b-9dc0-ae5e717486b6` | 2 | 下一实施回合应为3；先创建精确B2授权 |
| B1独立Pro | `session-cc8eb927-dd3c-4f36-b519-df74dcfee266` | 2 | 第1回合业务审批，第2回合只补指纹；下一审批回合应为3 |
| 旧合同作者 | session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869 | 13 | 本机工具选择/冷续接故障，零产品写入；勿重复派原13 |
| MC07F作者/独审 | session-b99909a4-f626-4589-ad20-0b92c54829a8 / session-c81703e8-ce92-46f6-961c-5dc4e3c10b33 | 19 / 7 | 已签历史证据，不重派MC07F |

当前原生工具：`node Temp/u3_root/call_configured.mjs REQUEST.json`。它连接本机DSH MCP并调用`dsh_session_prompt`；**不是**collaboration里名为ds-pro的另一种代理角色。Flash已有429/422不可用证据，按用户授权用不同Pro独审；不把Pro声称Flash。

在仓库根目录核公共状态（不读隐藏推理）：

```powershell
@'
import sys,json
sys.path.insert(0,'ops/dsh')
import m4_gate
for sid in ['session-c77b0dfa-e892-458b-9dc0-ae5e717486b6','session-cc8eb927-dd3c-4f36-b519-df74dcfee266']:
    print(sid,json.dumps(m4_gate.boundary(sid)))
'@ | .venv/Scripts/python.exe -B -X utf8 -
```

启动/停止开发服务使用既有launcher；先GET health确认状态，运行中不重复启动：

```powershell
Invoke-RestMethod http://127.0.0.1:8774/healthz
& ops/unified/start_unified.ps1 -Model glm-5.4
& ops/unified/stop_unified.ps1
```

B1只读CLI说明及stdout示例（不写冻结目录）：

```powershell
.venv/Scripts/python.exe -B -X utf8 ops/analysis/run_analysis.py --help
.venv/Scripts/python.exe -B -X utf8 ops/analysis/run_analysis.py --tool rfm_segment --start 2016-01-01 --as-of 2018-12-01 --max-rows 5 --quiet
```

以下只是**下一窗口**在scope/旧字节归档准备好后创建的B2请求模板，本窗口没有创建或执行它：

```json
{
  "name": "dsh_session_prompt",
  "arguments": {"session": "session-c77b0dfa-e892-458b-9dc0-ae5e717486b6", "task": "", "wait_seconds": 120, "handoff": false},
  "task_file": "Temp/mc_root/M6_B2_implementation_task.txt",
  "result_file": "Temp/mc_root/M6_B2_implementation_delivery.json",
  "output_fields": ["ok", "sessionId", "delivered", "done", "error"],
  "timeout_ms": 150000
}
```

运行相应请求文件：`node Temp/u3_root/call_configured.mjs Temp/mc_root/M6_B2_implementation_request.json`。必须先确认无在途turn；**不能**对忙会话调用prompt查状态，否则会排入新任务。每项派发一次，约150秒查公共状态；完成后收已有回执/worker_result，不重复派发。

新Pro显式standard预检job `hub-1-mxouzazb`只证明作者预检第1回合；实现第2回合由session_prompt回执+公共closed边界+报告SHA证明。独审job `hub-2-mxowe6vt`对应业务第1回合，指纹补正第2回合由单独prompt回执证明，不混淆job与turn。

若冷续接再次声称pwsh不可用，最多一次诊断就停；不要循环MCP resource。可新建显式standard原生Pro，仅只读运行一次pwsh/Python SHA预检；成功后由root重新绑定真实SID/回合/写域，保留旧失败，不改全局插件/网络设置。

## 7. 关键证据与入口

| 用途 | 文件 |
|---|---|
| 当前续接指针 | [MC_ROOT_NEXT.json](E:/python/code/MultiAgent/docs/implementation/runtime/MC_ROOT_NEXT.json) |
| 当前源码绑定/演进台账 | [u3_status.json](E:/python/code/MultiAgent/docs/implementation/runtime/u3_status.json) |
| 本轮B1 root采纳 | [M6-B1_root_adoption.json](E:/python/code/MultiAgent/docs/implementation/runtime/M6-B1_root_adoption.json) |
| 本轮独立审批 | [review.json](E:/python/code/MultiAgent/docs/implementation/M6-B1/independent_review_v1/review.json) |
| 指纹补正 | [amendment.json](E:/python/code/MultiAgent/docs/implementation/M6-B1/independent_review_v1/fingerprint_amendment/amendment.json) |
| B1实施报告 | [execution_report.json](E:/python/code/MultiAgent/docs/implementation/M6-B1/implementation/execution_report.json) |
| B1最终合同 | [contracts.json](E:/python/code/MultiAgent/docs/implementation/M6-B1/implementation/contracts.json) |
| B1停写清单 | [M6-B1_stopped_manifest_r2.json](E:/python/code/MultiAgent/docs/implementation/runtime/M6-B1_stopped_manifest_r2.json) |
| M6已签分批方案 | [proposed_batches.json](E:/python/code/MultiAgent/docs/implementation/M6-PLAN/revision2/proposed_batches.json) |
| M6方案root采纳 | [M6_PLAN_revision2_root_adoption.json](E:/python/code/MultiAgent/docs/implementation/runtime/M6_PLAN_revision2_root_adoption.json) |
| 默认入口激活验收 | [MC-07F_root_activation_verification.json](E:/python/code/MultiAgent/docs/implementation/runtime/MC-07F_root_activation_verification.json) |
| 默认入口最终授权 | [MC-07F_final_default_adoption.json](E:/python/code/MultiAgent/docs/implementation/runtime/MC-07F_final_default_adoption.json) |
| 默认入口审批登记 | [MC-07F_root_approval_registry.json](E:/python/code/MultiAgent/docs/implementation/runtime/MC-07F_root_approval_registry.json) |
| 新版知识真实发布签收 | [KB514G_root_adoption.json](E:/python/code/MultiAgent/docs/implementation/runtime/KB514G_root_adoption.json) |
| 应用只读连接器签收 | [APP514_RO_root_adoption.json](E:/python/code/MultiAgent/docs/implementation/runtime/APP514_RO_root_adoption.json) |
| 开发入口说明 | [DEVELOPMENT_ENTRY.md](E:/python/code/MultiAgent/docs/implementation/MC-07F/DEVELOPMENT_ENTRY.md) |
| 人工标注当前指针 | [M7_HUMAN_NEXT.json](E:/python/code/MultiAgent/docs/implementation/runtime/M7_HUMAN_NEXT.json) |
| 人工校准说明 | [review_packet.md](E:/python/code/MultiAgent/docs/implementation/M7-HUMAN/calibration-v1/review_packet.md) |
| 空白标注模板 | [annotation_template.csv](E:/python/code/MultiAgent/docs/implementation/M7-HUMAN/calibration-v1/annotation_template.csv) |
| 原V1.0技术方案 | [CommerceAgent_技术方案_V1.0.md](E:/python/code/MultiAgent/技术文档/CommerceAgent_技术方案_V1.0.md) |
| 开发机交付约定 | [CommerceAgent_V1.0.0_开发机交付与验收约定_2026-12-14.md](E:/python/code/MultiAgent/技术文档/CommerceAgent_V1.0.0_开发机交付与验收约定_2026-12-14.md) |
| 精简执行约定 | [CommerceAgent_V1.0_必做范围与精简执行约定_2026-12-13.md](E:/python/code/MultiAgent/技术文档/CommerceAgent_V1.0_必做范围与精简执行约定_2026-12-13.md) |
| 技术方案同步历史 | [技术方案同步记录.md](E:/python/code/MultiAgent/技术文档/技术方案同步记录.md) |

本轮root采纳SHA：`33f25ded0a1e131eefbcd4cb69a530218ad984890196826ef0a695444eaa3020`。原独审SHA：`28a688d4ee4c45a3ecd7491ca521f86b9dc68732a6cda1e07b6624f42e90102b`。追溯补正SHA：`68ce285c24ca0c9e3bf10e429f13483a305f09873652f7344b25d60d936ecce2`。

交接时运行面只读观测：[PROJECT_HANDOFF_2026-12-16_live_status.json](E:/python/code/MultiAgent/docs/implementation/runtime/PROJECT_HANDOFF_2026-12-16_live_status.json)。源码/数据版本相同的已核证据直接引用；变化部分再实测。完整48留最终RC。

## 8. 本轮追溯尾项与停止状态

业务独审PASS后，root发现`freeze_verify_result.json`有1条登记SHA与live不一致。独审第2回合只做追加补正：保留原review、复制当前probe字节、说明先登记后复跑导致`elapsed_sec`变化；62项指纹以追加文件纠正，业务/source未变，未重跑SQL/整套测试。原件、hold记录和补正均保留，不能把原报告当作被静默改正过。

原645历史原件及后续失败/审批通过归档链保留。已授权源码演进依据scope前置档案、独审、root采纳与u3当前绑定追溯；不得删除失败原件、覆盖旧审批、修改老KB53/评论800或重建已签DW来图省事。禁止git commit/push、Mihomo/Clash/全局DNS/代理重启变更。

**停止状态：当前作者closed2、独审closed2；M6-B1已签收，B2未派发，服务保留运行。下一窗口按用户继续指令创建B2精确scope后推进。**

## 9. 可直接发给下一窗口的续接指令

> 请读取 `E:/python/code/MultiAgent/技术文档/CommerceAgent_项目进度交接_2026-12-16.md`、HANDOFF当前段及MC_ROOT_NEXT。开发机默认20/20和M6-B1五工具已签收，上个窗口已按要求暂停，未派B2。继续原V1.0.0开发机收尾，从M6-B2开始：先核真实DSH作者/独审均closed2及当前源SHA，再为B2归档将改源码并生成精确scope/task/request。原生DSH-pro实施，独立Flash若仍不可用则不同Pro审批，通过才下一批；只读当前任务与变化部分，别重派MC07F/B1、别重复全20/48或KB发布。保留旧DW/KB53/评论800/所有pin与失败原件。B3评论多版本、B4六类知识、B5接线与最终RC、M7真实人工/独评/消融/引擎对照继续完成；生产部署不在范围，人工标签不能代填。
