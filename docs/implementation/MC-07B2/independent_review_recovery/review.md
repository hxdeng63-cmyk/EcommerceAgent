# MC-07B2 独立复审（替补 · 原生 DSH-pro）—— review_id `MC-07B2-review-recovery`

**verdict = FAIL**（125 项检查 124 过；1 条阻断 B1，影响面小、修法 2 行）。8 指标数值/口径/元数据/身份/参数/SQL 守卫/live 类目白名单均已对真实 Doris 核过；按“遇真缺陷正常 fail”裁决，未签任何对象。

- 复审会话：`session-cb43a812-8eb3-4d34-9993-3f1dd86506cc`（actual_turn 1，native_tier pro，provider null / model glm-5.4 为 harness 声明，待 root 核填）
- 作者会话：`session-b99909a4-f626-4589-ad20-0b92c54829a8`（actual_turn 1）
- 原报告 SHA256 `0512ddbe26914374b6b4b3b04ffe44e7a7d5312f78a5b3c59237063bd61ce9f9`；停止清单 SHA256 `b65be284f19db471d6a4b9778d4984d59a807da3545a0c2378676c1f4913cb72`；冻结 36 件逐件实算全等，收尾复核仍未变

## 已核事实（真实候选库 `commerce_dw_cand_g514423729791`，51 次公开 API 真实调用 + 独立 oracle）

| 项 | 适配器实测 | 独立 oracle / 已签锚 |
|---|---|---|
| M01 全期 | `13221498.11`（repr 精确） | ODS 层 `13221498.11`；dq10 `13221498.11` |
| M02 全期 | 96478 | ODS 层 96478 |
| M04 全期 | 137.0415857501192 = 13221498.11/96478 | 先聚合再除 |
| M10 | 23 行；三态 ['full_in_sample', 'sparse', 'tail_coverage_unverified']；可比 18 月；六月单查 prev=2018-05 amount=977544.69 mom=-0.12425706082041116 | 策略 Python 复刻逐月等；参考策略 SQL 在 Doris 字面执行（三态/可比/金额全等，mom 差≤scale-6 截断）；已签 dws decimal(38,10) 逐月 10 位等 |
| M11 | 六月 65 行，month_total=856077.86=M01 六月；top health_beauty share=0.1246916022；UNKNOWN(-1) 保留 | 桥表基表 oracle；已签 d07 视图 SQL 字面执行 65/65 精确等；全期 Σamount=13221498.11（Decimal 精确）；23 个月分母=M01 月序列 |
| M13 全期 | 96470/96478/8/0/0/6534 | 基表派生（合格/超时从原始列重算）全期/六月/按月全等 |
| M15 全期 | 98673 / `4.086386346822333` | 两路评分 oracle（dwd 列 / review 表 ROW_NUMBER） |
| M16 全期 | 99441/98673/768/14494 | 基表 oracle；旧 max 口径会是 14437（差 113 单 rep<max），未沿用 |
| live 类目白名单 | 74 个类目 0 违规，公开 API 全部接受 | 零网络哨兵 |

- 负向：参数 52 例 factory0；未知参 8 例 TypeError 不吞；身份 12×8 指标 factory0（物理+内容：缺件/篡改字节/错 DB/错 DV/错 manifest sha/错路径/非只读）；SQL 守卫层 13 例（跨库/非白名单/三段名/多语句/写/SHOW/零引用）显式码且 execute=0。
- 作者 25 单测复跑 25/25（FIXTURE 重定向到复审目录，写/删零越界，仓库零 pyc）。
- 作者 probe 复跑 exit=1：22 检查 20 过 2 败（均为探针侧过约束，见 N1）。

## 阻断发现

### B1 · WINDOW_FORMAT_GUARD_FAIL_OPEN（阻断 · 影响低 · 修法 2 lines + 4 test cases）

- **位置**：services/commerce_metric_expansion/core8_cand_adapter.py _validate() L130-L139（仅 date.fromisoformat 判合法）；原始串直接拼入 SQL：_win() L165-L166、_m10_series_sql() L202；星期日期越界路径触发 _prev_ym() L119-L121 int() 异常
- **问题**：窗参数守卫对合同外日期格式 fail-open：Python>=3.11 的 date.fromisoformat 额外接受基本格式 YYYYMMDD 与星期日期 YYYY-Www / YYYY-Www-D，这些串未经规范格式校验即进入 SQL 谓词。星期日期在 Doris 不可转换→谓词为 NULL→静默返回空/NULL 指标值（与合法空窗的合同 NULL 无法区分）；当星期日期恰为当月 1 号（如 2018-W01-1=2018-01-01）时 M10 泄漏非守卫 ValueError、M11 返回空集。
- **真实公开 API 证据**：
  - `query_core8("M01","2018-W23","2018-07-01")` → 未拒绝，rows=1，value=None，SQL 含字面量 `'2018-W23'`=True（规范同窗：{'revenue': 856077.86, 'orders': 6099, 'value': 856077.86}）
  - `query_core8("M13","2018-W23","2018-07-01")` → 未拒绝，rows=1，value=None，SQL 含字面量 `'2018-W23'`=True
  - `query_core8("M15","2018-W23","2018-07-01")` → 未拒绝，rows=1，value=None，SQL 含字面量 `'2018-W23'`=True
  - `query_core8("M11","2018-W01-1","2018-02-01")  # =2018-01-01，day==1 绕过月对齐` → 未拒绝，rows=0，value=None，SQL 含字面量 `'2018-W01-1'`=True
  - `query_core8("M10","2018-W01-1","2018-02-01")` → **未捕获 ValueError**：invalid literal for int() with base 10: 'W0'
  - `query_core8("M01","20180601","20180701")` → 未拒绝，rows=1，value=856077.86，SQL 含字面量 `'20180601'`=True（数值正确，但 provenance.window 为非规范串）
  - `query_core8("M10"|"M11","2018-W23-1","2018-07-01")  # =2018-06-04` → 拒绝 `window_not_month_aligned` / 拒绝 `window_not_month_aligned`（仅因 day!=1 被 window_not_month_aligned 偶然拒绝）
- **为何阻断**：与本批负向标准直接冲突：非法 calendar 输入须在拼 SQL 前以显式守卫码拒绝（factory0），不得借偶然异常作守卫。此处为 fail-open 的静默错值（NULL/0/[]）+ 一条非守卫异常泄漏，属适配器对外公开 API 的真实可复现缺陷。
- **最小修法（复审方未代改）**：
  - `services/commerce_metric_expansion/core8_cand_adapter.py _validate() 循环内：d = _dt.date.fromisoformat(v) 之后增加`
  - `    if d.isoformat() != v:  # 仅接受规范 YYYY-MM-DD`
  - `        raise Core8Refused("window_invalid", f"{name}={v}")`
  - `tests/commerce_metric_expansion/test_core8_cand_equivalence.py TestParamGuards 增补 4 例：20180601 / 2018-W23 / 2018-W01-1 / 2018-W23-1 → window_invalid 且 factory0`
- **复审范围**：窄复审：仅 _validate() 与新增用例；本审全部数值等价/元数据/身份/SQL 守卫结论不受影响（SQL 生成与行整形代码未动）。

## 非阻断发现

- **N1 AUTHOR_PROBE_ASSERTIONS_MISPECIFIED_FOR_REAL_DATA**（Temp/mc_author/MC-07B2/revision2/real_probe.py（冻结证据））：环境恢复后复跑 exit=1：22 检查 20 过 2 败。① M11_june_unknown_and_untranslated_kept——探针假定 2018-06 窗内必有 translated_flag=0 行；真实数据六月无此类目（全窗 2 个：['pc_gamer', 'portateis_cozinha_e_preparadores_de_alimentos']，出现月 ['2017-04', '2017-05', '2017-06', '2018-02', '2018-05', '2018-07', '2018-08']，适配器均正确保留）。② M11_june_share_sums_to_1——容差 1e-9；Doris DECIMAL 除法 share 仅 10 位小数，65 行舍入残差 3.1e-9。两条均为探针侧过约束，独立 oracle 证明适配器行为正确。 建议：探针改在有 flag=0 的窗（如全窗或 2017-04）断言未译保留；Σshare 容差放宽到 1e-8 或改为与 d07 视图 SQL 字面值逐行相等。
- **N2 M10_DERIVED_FIELDS_BINARY_FLOAT**（services/commerce_metric_expansion/core8_cand_adapter.py _m10_rows() L295-L305）：numerator/mom_pct 在 Python float 上计算：numerator 呈二进制噪声（如 124975.44999999998）；mom_pct 为全精度，与参考策略 SQL 字面执行值（Doris DECIMAL scale=6 截断）最大差 9.44e-07，与已签 dws_sales_monthly_v1 decimal(38,10) 逐月 10 位相等。金额/订单/三态/可比判定与参考 SQL 完全一致。 建议：无需修改；如需整洁可对 numerator 保留 2 位或用 Decimal 相减。
- **N3 M11_SHARE_ENGINE_DECIMAL_SCALE**（services/commerce_metric_expansion/core8_cand_adapter.py _build_sql() M11 分支）：share 由 Doris DECIMAL 除法给出（10 位小数）；六月 Σshare=0.9999999969（残差 3.1e-9）。与已签 d07 视图 SELECT 体字面执行逐行精确相等（65/65）。 建议：无需修改。
- **N4 SQL_GUARD_RUNS_AFTER_CONNECT**（services/commerce_metric_expansion/core8_cand_adapter.py query_core8() L375-L377）：sql_guard.validate_sql 在 connect_fn() 之后、execute 之前执行：13 条跨库/非白名单/多语句/写语句/SHOW 用例全部显式 SqlGuardError 且 execute=0，但连接已建立（connect=1）。只读性依赖静态 AST 守卫+钉死模板；连接账户为 root（沿已批 DV-02 候选客户端 m4_doris_client_cand.read_cfg 模式）。 建议：本批不要求修改；后续 engine 装配时可考虑数据库层只读授权作为纵深。
- **N5 M11_CATEGORY_FILTER_IN_JOIN_ON**（services/commerce_metric_expansion/core8_cand_adapter.py _build_sql() L184,L194）：类目过滤被拼入 JOIN 的 ON 子句（ON mt.ym = base.ym AND base.category = '…'）；内连接下语义等价，分母不缩已实证。 建议：可读性：改为 WHERE。
- **N6 UNIT_TEST_WINDOW_FORMAT_GAP**（tests/commerce_metric_expansion/test_core8_cand_equivalence.py TestParamGuards.test_window_bad_and_path）：未覆盖基本格式/星期日期串（与 B1 相关）。 建议：随 B1 补 4 例。
- **N7 RATIO_NOT_PERCENT_NAMING**（M10.mom_pct / M11.share 命名与 UNIT）：mom_pct 为比值（非 ×100 百分数），与已签参考 SQL 同名同式；unit 字符串如实为 mom_pct_or_null / share_of_month_category_amount。 建议：消费方注意；无需修改。

## 局限

- 旧 11342 件/旧 8 中断工件/2 源旧字节/此前 M19 签收按 STOPPED baseline 签名见证复用，未重新哈希；本审实算范围=冻结 36 件+停止清单+原报告+澄清权威文件。
- 复审方原生路由（provider/model）会话内不可观测：provider=null，model 取 harness 系统提示声明值，由 root job 核填。
- live Doris 为 root 恢复的既有开发 Docker（FE 协议版本串 5.7.99，Doris 4.1.5 见冻结 root JSON）；仅触达固定候选库 commerce_dw_cand_g514423729791，未触生产/active 库。
- 身份负向夹具位于本复审目录并使用 \\?\ 长路径前缀（cwd 深层致父 manifest 相对路径超 MAX_PATH）；12 例中 8 例受控 patch 绑定 sha 钉值以逼出内容层校验，钉值层本身由 binding_bytes_tampered（真实钉值）覆盖。
- 作者 probe 复跑件=作者脚本逐字节拷贝+仅 REPO 一行改指 E 仓，与复审方独立 oracle 脚本严格区分；作者合成 dryrun 未作证据。
- 运行时 Windows + 仓内 .venv Python 3.12.2（python -B）；date.fromisoformat 行为随 Python 版本变化（>=3.11 接受额外 ISO 形式），B1 在该钉定运行时复现。
- 未做 git 操作；除冻结 36 件与跨文档自洽外，无法独立证明仓内其他既有文件未被改动，沿用停止清单 existing_legacy_source_modifications=[] 的声明。
- 停止清单 reviewer_native_model（glm-5.3-flash）指原 Flash 复审（陷插件管理循环，未做业务验核）；本审为替补，未接触其文件或结论。

## 产物（均在复审目录，E 仓只读未改）

完整检查清单 125 条与各项证据见 `review.json` / `verify_result.json`；独立脚本：verify.py（总装）、verify_identity_neg.py、verify_live.py、verify_oracle.py、verify_oracle2.py、verify_iso.py、vcommon.py、hash_frozen.py、run_unittest.py；作者 probe 拷贝件 real_probe.py（仅 REPO 一行差异）→ real_probe.json；指纹 evidence_manifest.json。

**签署范围**：本审仅针对 core8 候选只读适配器（固定 514 候选）；verdict=fail → 未签任何对象；不签默认 20 聊天/KB/V1。
