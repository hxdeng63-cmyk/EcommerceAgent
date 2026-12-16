# U1 48例验收案例设计说明（支持B草案 v3）

- 作者：支持B（原生DSH-pro独立会话，session-a8ce6509-8933-459b-9de3-fd83699f41ef；v1=第1回合，v2=第2回合，v3=第3回合root定点修订）
- 状态：**Temp草案v3，非冻结/非采用/非审批/非人工金标**。root复核采用后落盘 `evaluation/unified/cases/` 并以 freeze_manifest 冻结。
- 独立性：与实施A的契约/机制探针互不参照；契约语义映射只读自A已落盘契约文件（未按实现改业务真值）。正式采用前允许版本化定点修订并保留旧稿（v1：`revisions/pre_revision_1/`；v2：`revisions/pre_revision_2/`，均逐字节核对）。
- 依据：`技术文档/CommerceAgent_U1_统一主Agent与多轮编排推进方案_V1.0.md`（SHA 1d57e59c…）、`docs/implementation/reviews/U1-PLAN_review-2.json`（SHA f26f7968…）、`docs/implementation/runtime/U1-00_support_B_pre_adoption_findings.json`（root两轮反馈）、M5已批验收集与oracle、commerce_m5 KB（3类28条）、d07/m4注册表、truck-strike/webshoppers 一手来源KB、`agent/unified/contract.py`+`contract_legacy_compat.py`（A契约，只读）。

## 修订史
- **v1→v2（第2回合）**：MT-10重设计（planner独立锚位实证）；新增 `oracle/semantic_status_mapping.json`（13状态→契约DTO predicate+specialist映射）；引用审计（match_mode显式/Python源码code_symbol/FactRef注册表basis）；CI-07按legacy契约真字段{status,thread_id}修正。详见 dev/change_log.md。
- **v2→v3（第3回合，additional_findings CE04/CE07）**：
  1. CE04改真实research联网官方帮助：knowledge工具面本批=3类28条+registry（staging帮助卡已采集未接入）；判据=运行期实际取得版本/日期>2018且不认定2018制度；2025快照仅过去版本证据；不硬编码2025-11-30为运行期必过值。
  2. CE07冻结前固定双分支判据（insufficient/verified_with_source七项举证），移除运行期改题许可；旧快照unverified_excluded仅过去背景；语义核验标agent-assisted独立来源复核。
  3. COMPAT（CI-07）第2回合已解决，本回合确认。分母32/16、5硬通过项、其余46例业务真值不变。

## 1. 分母与阈值（固定）

| 组 | 数量 | 类别 | 阈值 |
|---|---|---|---|
| routing | 12 | 正常 | 合计≥30/32 |
| multi_turn | 12 | 正常 | （同上） |
| cross_capability_evidence | 8 | 正常 | （同上） |
| fault_lifecycle | 8 | 治理 | 必须16/16 |
| compatibility_isolation | 8 | 治理 | （同上） |

硬通过项（不可被30/32容差掩盖，逐例必须真通过）：
- **U1B-RT-01 / RT-04 / RT-07**：commerce / knowledge / research 三能力各至少1例真实端到端成功（方案§7、review-2 N5）。
- **U1B-CE-01**：混合请求（commerce数字+research带源背景）真通过。
- **U1B-MT-09**：已完成上下文跨进程重启追问真通过。

## 2. 覆盖矩阵（对方案§7/§3.2/§3.4要求的映射）

| 要求点 | 覆盖案例 |
|---|---|
| 路由三能力+混合 | RT-01..03（commerce）、RT-04..06（knowledge）、RT-07..08（research）、RT-09/10（混合）、RT-11/12（边界负例，仅2/12，不堆叠拒绝题） |
| 多轮：继承 | MT-02（分组继承+月覆盖）、MT-04（过滤扩展）、MT-08（跨能力追问同会话） |
| 多轮：覆盖 | MT-01（月份对覆盖）、MT-03（品类覆盖）、MT-12（月份覆盖） |
| 多轮：澄清 | MT-05（缺月份→澄清→补齐执行） |
| 多轮：冲突 | MT-06（连续修正，最后显式条件生效） |
| 多轮：指代 | MT-07（"这个月的环比"）、MT-09（重启后"环比呢"） |
| 多轮：重启已完成上下文 | MT-09（硬通过） |
| 同会话去重/无nonce逃逸 | MT-11、CI-03 |
| 数字守恒/FactRef | CE-02（七字段结构）、CE-03（分部=整体）、RT-01/02/03、MT-01..06/12 |
| KB来源有效期 | CE-04（现代帮助文档≠2018制度）、CE-06（3类28条范围诚实） |
| 网络来源官方性/发布日期 | RT-07（ABIN官方回顾性质）、RT-08（行业口径）、CE-05（发布日期纪律）、CE-07（未核实数字待证）、CE-08（全文不可得显式化） |
| 部分失败不伪成功 | CE-08、FL-06、FL-07 |
| 取消 | FL-03 |
| 回合截止 | FL-04 |
| 模型/SQL不可用 | FL-01、FL-02 |
| 预算耗尽 | FL-05 |
| 重启中断不重放 | FL-08 |
| 两会话同题独占tasks+events库 | CI-01（含R2-N1成对库）、CI-02（归属拒绝） |
| 旧M5并存不迁移借用 | CI-04 |
| 全局Graph≤2 + 同会话FIFO | CI-05 |
| runner真退出/终态后许可释放 | CI-06、CI-08 |
| 旧API兼容+8772不受影响 | CI-07 |
| 单进程/单worker/活跃计数 | CI-08 |

## 3. 判分原则（机械、非措辞、非prompt）

- **不以答案措辞相同判分**：knowledge/研究类按结构化引用（entry_id+content_sha256）与定义要点冲突检查（fail_if列明禁用表述，如"声称含运费"）。
- **不以prompt当oracle**：一切数字/日期/URL绑定既有冻结文件的具体JSON指针值。
- 数字口径继承M5已批canonical_rules：计数int精确、率canonical高精度+4dp展示、金额2dp展示容差≤0.005、三粒度（96478/96476/96470）不得互充。
- 正常32全为 `boundary.mode=real`：必须经统一API+真实模型/专业能力/真实SQL/真实search；模型/SQL/search不可用=该例失败，**fixture/旧SHA复用不得冒充正常成功**（fail_if逐例写明）。
- 治理16逐例标注机制：`fixture`（fixture_mechanism必填）或 `real_lifecycle`。
- 每例 `conversation_policy=single_dedicated_conversation_per_case`：独立conversation隔离测试，多turn不换库。多turn例分母仍1，`measurement_plan` 另记turn数与HTTP/chat请求预算（commerce≤2/knowledge≤1/research≤1/toolcall≤12/chat≤12/180s/connect5/read30）。
- 静默丢过滤条件=失败：RT-11/MT-10用 `anti_values`（oracle真值）机械检测"丢弃维度后以无过滤答案报成功"。

## 4. oracle绑定策略与SHA

引用文件30个，构建时全部实算SHA256（`oracle/source_hashes.json`），与既有M5 manifest、U1-PLAN review-2指纹零漂移。绑定形式四类（validator草稿逐条机械核对）：
1. `json_pointer`（match=exact）：标量/精确dict/list逐字节比对（如M4 C08并集14139、Top10列表）。
2. `json_pointer`（match=subset）：dict部分键比对（如monthly_table含unrounded列，断言只需display列+coverage）。
3. `text_substring`：JSON指针处字符串含指定子串（引用review-2的语义不变量，如"执行总并发<=2"）。
4. `code_symbol`：代码文件（实算SHA）内符号存在（如 `QUESTION_CATALOG`、`不自动重放`）。

数值锚点自洽已独立验证（validator第5节）：2018-06 m04=m01/m02；m11月度Σ品类=总额=m01；C08 5495+8647−3=14139。**未编造任何新数字**；所有期望值均来自：
- `evaluation/commerce/cases/oracle/results/m5_source_oracles.json`（baa0a7fc…，独立源算、M5已冻结对齐）
- `docs/implementation/runtime/M4_independent_oracles/oracles.json`（178957a7…，M4 G4已批）
- `knowledge/generated/commerce_m5/kb_manifest.json`（6fc93719…，3类28条）
- `knowledge/staging/**`（truck-strike/webshoppers/help-center一手来源卡：URL/发布日期/抓取时间/快照SHA采集期已核验）
- d07/m4注册表与受控目录源码（仅作能力边界与SQL身份引用）。

## 5. 网络题有效期原则

不硬编码未来搜索排名、不断言动态全文。research类期望绑定=采集期一手官方快照的（URL、发布者、发布日期、事件期间、快照SHA），运行期由真实Tavily/抓取给出与锚一致的官方来源或按同一规则新核验来源；来源缺失/不可达=该例失败。特别纪律：事件日期与发布日期分离（RT-07 ABIN回顾性质）；未核实数字（R$407.2M）维持 `unverified_excluded`（CE-07）；报告全文不可再分发显式化（CE-08）。

## 6. 开放项（来源与未知，详见support_report.json）

1. ~~MT-10（月份×州组合）~~ **已按root反馈解决（v2）**：month×state为planner独立锚位可承接；MT-10改为seller_state维度不支持（真实目录/锚位/视图列边界），2turn多轮。
2. **状态token**：已由 `oracle/semantic_status_mapping.json` 映射到A契约DTO predicate（源SHA实读）；两处缺契约可观察字段如实open_item（跨会话拒绝token→U1-05、SQL不可用专用错误码→U1-01），待root/A落定。
3. ~~CI-07旧字段表~~ **已解决（v2，COMPAT确认于v3）**：按 `contract_legacy_compat.py`（SHA abf325e8…）真字段{status,thread_id}与COMPAT_REQUIREMENTS五条落定。
4. **KB条目数组指针**（/entries/N）位置敏感：validator断言该位置的entry_id+content_sha256，KB若重排将失败并触发版本化修订（大声失败，不静默错判）。
5. FL-03/CI-05/CI-06/FL-08的观测窗口使用受控慢child（fixture机制已标注），取消/调度/重启/许可路径本身为真实路径。
6. ~~CE-07运行期改题许可~~ **已移除（v3）**：双分支判据冻结前固定（insufficient/verified_with_source七项举证）；旧快照unverified_excluded仅过去背景。CE-04亦改research联网+“运行期实际取得版本/日期>2018且不认定2018制度”判据（v3）。

## 7. 交付物与校验

| 文件 | 说明 |
|---|---|
| `cases.json` | 48例v2（id/group/specialists/question|steps/precondition/expected/oracle/scoring/boundary/capability_tags/stage_binding/measurement_plan） |
| `oracle/oracle_bindings.json` | 逐例oracle解析表（构建时实算SHA；match_mode显式） |
| `oracle/source_hashes.json` | 33个引用文件SHA实测表（含A契约两件与planner.py） |
| `oracle/semantic_status_mapping.json` | 抽象状态→A契约DTO predicate映射+specialist映射+legacy API映射（root反馈2交付物） |
| `case_schema.json` | 字段schema与禁止实践清单 |
| `manifest_draft.json` | 冻结清单草稿（逐例canonical SHA；含mapping文件；manifest不自指） |
| `revisions/pre_revision_1/` | v1完整副本+hashes.json（root反馈修订前存档） |
| `dev/validator.py` + `dev/validator_run.json` | validator草稿v2与实跑记录（0 error） |
| `dev/build_cases.py`、`dev/patch1-4.py`、`dev/change_log.md` | 构建/补丁脚本与修订日志（dev，不计48） |

逐例hash算法：`sha256(UTF-8 json.dumps(case, sort_keys=True, ensure_ascii=False, separators=(',',':')))`；manifest不含自身hash。

### 修订史补充（恢复回合 v3→v4-recovery，恢复会话session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf；原B turns5/6工具中断未完成，不作为任何终稿）
- A最终契约CLOSED（contract.py=7e4b8078…，rev2；legacy=abf325e8…未变）：候选源SHA、语义映射、CI-07契约绑定刷新；两契约原字节快照落oracle/spec_snapshots/，source_resolution_map恰两条，冻结规范源与runtime源身份分列。
- CI-06补两个真实已收口澄清任务fixture控制（EXECUTION_SETTLED语义：runner真退出∪awaiting_clarification释放、不占死容量2；未退出仍拒释放；clarification_pending不锁会话）——治理分母仍8、case分母仍48/32/16，不新增case。
- FL-05预算故障前置对齐rev2角色桶（CHAT_BUDGET_BY_ROLE knowledge=2预扣注入，同锁原子先分桶后总额，拒绝零副作用）。
- 全部业务真值、48分组12+12+8/8+8、30/32+16/16阈值、5硬通过项、CE04/CE07/MT10判据零改动；两快照与映射均为机制fixture，非48业务成绩。
