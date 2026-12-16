# U2-02 执行报告 rev8：最终字段一致性修正（turn20）

- 执行者：session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf，**actual_execution_turn=20**（前次 CLOSED19；B18 44/35 系最终probe JSON观察子集，root持久化台账实锤 46/36）；仅记录纠正——源/raw/冻结case/scorer全不改、零新增SQL/LLM/HTTP；非自审批。

## 勘误（逐条版本化）
- **E1**：B13/B15漏计独立真实套件T164500（6 turn-record） → B13-era实为四套件24条；38/31为旧阶段观察子集口径
- **E2**：B15 retained_attempt_trees 含注记后缀非真实路径（root机械门拒） → rev4起六真实目录串+独立annotation字段
- **E3**：失败run-record数与失败检查数曾混用（4/3 vs 10/3/3） → 两口径分列
- **E4**：rev4会话计数18仅计顶层ce03_run记录 → rev5改嵌套全量提取（其时31）；rev7持久化台账36
- **E5**：business_retries_to_green=0无证断言 → rev5起撤回为unknown+可观测timeline
- **E6**：缺plan时品类行period回退整体最大月（root实锤） → rev6改report自身fixed_params×块序权威+PERIOD_UNVERIFIABLE
- **E7**：B18 rev6分母44/35系最终probe根JSON观察子集——实际持久化台账46 turn/36 conv：T172700实际7conv/10turn（旧MT01期望表更正引发整两轮API复跑，先轮2turn/1conv仍在SQLite与报告），B18漏计 → 独立复算（persisted_turn_audit_rev7.py，ro&immutable逐库遍历）逐数吻合root观察；勘误链：38/31（旧阶段观察子集）→40/32；44/35→46/36；persisted-only子集HTTP响应=unknown
- **E8**：旧'18'曾被用于会话总量表述——实为原六树顶层命名CE03主记录子集；全量CE03=20 conv/20 turn → 分类按raw_question独立统计：CE03 20/20、MT01 8turn/4conv、MT05 12turn/6conv、RT01 6turn/6conv（合计46/36）；零unclassified

## 持久化台账（独立逐库只读遍历，46/36）
- **46 turn / 36 conv**；分类（按raw_question）：CE03 20turn/20conv、MT01 8turn/4conv、MT05 12turn/6conv、RT01 6turn/6conv；零unclassified；逐库SHA留证。
- **覆盖分列**：final-JSON覆盖 44 turn；persisted-only 2 turn/1 conv（r3旧MT01复跑前轮，HTTP响应**unknown**）；run-record 38+8、turn 46、conv 36 三口径分列。

## 口径澄清
- rev3最终8=6根JSON文件覆盖8turn（r3树）；另r3旧MT01真处理2 turn（HTTP unknown）——不再声称该版本全部请求一次执行；期望映射更正确有API复跑、产品source当时未改、失败属探针断言。
- business_retries_to_green=unknown（维持撤回；timeline：r6首套元数据检查失败→补字段→复跑3turn如实）。
- 旧'18'=原六树顶层命名CE03主记录子集，含本轮全部CE03后不再18（全量20）。

## Checks（全部 pass）
- **missing_plan_authority_probe**：14/14：A缺plan（May OK新basis/冒标拒/June双向）/B坏plan/C错key/D合成unverifiable+三形态投影逐月守恒（a=b/05-06/06-07）
- **prior_probe_regressions**：rev2负控15/15+投影20/20+rev3配对25/25全保持（B1身份单位保护/行ym绑定/范围诚实未回退）
- **rev6_minimal_real**：CE03单月×1+MT01两轮（真实glm-5.4+Doris，自有8774）：逐条公开FactRef核对period与来源行/报告a/b执行序；两棵树如实保留——T181000首跑1项检查失败（projection审计面缺months_bound字段→runtime补字段）T181200复跑全过
- **six_tree_audit_extended**：8树44 turn-record/35独立会话（ce03顶层18+其余17含rev6新增4）；591文件逐件SHA合并manifest
- **persisted_turn_audit**：逐库只读遍历8树全部conversations/*/_system/unified_turns.sqlite（mode=ro&immutable=1；逐库SHA留证）：46 turn/36 conv（CE03 20/20、MT01 8/4、MT05 12/6、RT01 6/6、零unclassified）；covered-by-final-JSON=44 turn、persisted-only=1conv/2turn（r3旧MT01复跑前轮，HTTP响应unknown如实）；独立复算与root观察逐数吻合
- **u2_gate_baseline**：exit 0（stdout留盘u2_gate_baseline_stdout_rev6.txt，不入changed_files防自指）
- **u2_report_preflight**：exit 0（591 raw逐件SHA；留盘u2_report_preflight_stdout_rev6.txt）

## 演进
- **源字节零变**：六授权路径+helper+adapter+conversation 与 B18 指纹逐一比对零漂移；B18已测source C22可按SHA复用；本轮零新增业务测试。
- B18 原字节归档 `revisions/turn18/`（1e0b5d7e…）；8树591 raw逐件SHA manifest不变覆盖。

## 勘误 E9（本次）
- B19 rev7 coverage_split=44 与 final_probe覆盖数=46 矛盾已修（独立只读核实33文件/44turn/46·36）；四口径命名分列；rev3'8条run-record'改'6根JSON文件覆盖8turn'。

## 语义边界
CE03四表达式原样判定；两已知假式继续failed；不改grader/不在runtime读gold；25/32+16/16=41/48、acceptance_pass=false历史不改；非正式48成绩；原C21'32'等历史签名原样保留。

- PERIOD_UNVERIFIABLE为新增诚实拒绝码（参数缺失/不足/块数不对应时）；正常a=b/单月/05-06/06-07形态全部可derive
- 投影同参数冗余执行块按月取首块（a=b双块完全相同查询；首块完整代表当月贡献；冗余块计数入conservation_detail.duplicate_category_execs_skipped）
- persisted-only子集（1conv/2turn，r3旧MT01）HTTP原响应不在树内→unknown；不凭state=succeeded反推HTTP200
- business_retries_to_green维持unknown（累计无证；可观测timeline：r6首套元数据检查失败→补字段→复跑3turn）
- rev6树record为rev6_minimal_real.json（3轮合并记录；conversation_id自turn.response提取）
