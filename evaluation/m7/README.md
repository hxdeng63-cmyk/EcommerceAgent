# M7 · R2 离线评估工具（evaluation/m7）

纯标准库 Python CLI + 可复用函数，实现 R2 评估与性能章节中**可独立于真实系统**的统计部分。
只用合成数据与自带开发样例；不连接 DB / RAGFlow / 网络，不改运行服务，不读取留出题、答案或私有配置，
不产出留出金标，不把历史 M4/M5/U3 开发集当作新留出。**不要实现真实连接器**，真实数据接入在审核后另行进行。

- 入口：`evaluation/m7/m7_eval.py`（单文件，≈1000 行，无第三方依赖，Python ≥ 3.10）
- 样例：`evaluation/m7/samples/*.json`（全部 `synthetic: true`，所有 id/文本/实体均为编造）
- 测试：`tests/m7/`（标准 `unittest`，不改包根文件）
- 工作记录：`Temp/mc_root/M7_R2_offline_work/`（`run_round.ps1`、`logs/round{1,2,3}.log`、`execution_report.json`）

## 1. 运行

```bash
# 在仓库根目录
python evaluation/m7/m7_eval.py proportion --k 16 --n 20 --name sql_result_accuracy_dev
python evaluation/m7/m7_eval.py proportion --input evaluation/m7/samples/proportion_dev.json
python evaluation/m7/m7_eval.py recall      --input evaluation/m7/samples/recall_dev.json --seed 7 --n-boot 2000
python evaluation/m7/m7_eval.py paired      --input evaluation/m7/samples/paired_dev.json --restricted-out-dir <受限目录>
python evaluation/m7/m7_eval.py feedback    --input evaluation/m7/samples/feedback_dev.json --min-count 3
python evaluation/m7/m7_eval.py benchmark-schedule --input evaluation/m7/samples/benchmark_schedule_dev.json
python evaluation/m7/m7_eval.py benchmark-samples  --input schedule.json --seed 1        # 合成延迟，仅供 CLI 验证
python evaluation/m7/m7_eval.py benchmark-summary  --samples samples.json --verification verification.json --schedule schedule.json
python evaluation/m7/m7_eval.py equivalence --input evaluation/m7/samples/equivalence_dev.json --max-detail 5
```

- 成功：结果 JSON 打到 **stdout**，退出码 0。
- 输入/校验错误：**stderr** 输出 `{"error": {"code": "...", "message": "..."}}`，退出码 2。
- 反馈泄漏自扫描拒绝输出：退出码 3（stdout 为空）。
- argparse 参数错误（如 `--n 2.5`）：退出码 2，stderr 为 usage 文本。

测试（必须用 discover；`tests.m7` 是常规包，`python -m unittest tests.m7` 只会加载 `__init__`）：

```bash
python -m unittest discover -s tests/m7 -t . -p "test_m7_*.py" -v
```

## 2. 四项功能的契约

### 2.1 计数型比例：分子/分母校验 + 双侧 95% Wilson 区间

`wilson_interval(k, n, z=1.959964)` / `proportion_report(item)`，`item = {"name", "numerator", "denominator"}`。

- 校验：分子分母必须为 `int`（`bool` 拒绝）、`0 ≤ k ≤ n`、`n ≥ 0`；缺字段 → `MISSING_FIELD`，越界 → `NUMERATOR_EXCEEDS_DENOMINATOR` / `NEGATIVE_DENOMINATOR` 等。
- `n = 0` → `status: "undefined"`，`rate`/区间为 `null`，`reason: "denominator_is_zero"`——绝不输出 0 或 1。
- 区间：`(p + z²/2n ± z·√(p(1−p)/n + z²/4n²)) / (1 + z²/n)`，`sides: "two_sided"`，`confidence: 0.95`。
- 闭式核对值：16/20 → **[0.583983, 0.919342]**（中心 0.751662、半宽 0.167680；R2 章节引用约 58.4% / 91.9%）；20/20 → **[0.838875, 1.0]**（下界 = n/(n+z²)）；k=0 → 上界 `z²/(n+z²)`。

### 2.2 题级平均 Recall@k + 模板组整群重采样（禁止 Wilson）

`recall_at_k_report(spec, seed, n_boot)`，`spec = {"k", "questions": [{"question_id", "template_group", "relevant_count", "hits_at_k", "status"}]}`。

- 题级 recall = `hits_at_k / relevant_count`；`status = failed` 的题必须 `hits = 0`，**留在分母**计 0。
- `macro_recall_at_k` = 题级 recall 的平均；`micro_recall_at_k` = Σhits/Σrelevant，二者分别报告。
- 区间：以**模板组为整群、有放回**抽 `n_groups` 组，重算合并后的题级平均，`n_boot` 次，取 2.5% / 97.5% 分位（线性插值 `(n−1)·q`）。
- 输出披露 `n_groups`、`group_sizes`、`seed`、`n_boot`、`resample_unit: "template_group"`。报告中**不存在任何 Wilson 字段**。
- 注意：组数很少时（样例只有 4 组 → 4⁴ 个支撑点）不同 seed 的分位区间可能相同，这是离散性而非 bug；seed 敏感性在 `bootstrap_replicates` 的重采样序列层面断言。

### 2.3 同题二元消融：配对赢/平/输、净变化、精确双侧 McNemar

`paired_ablation(spec)`，`spec = {"baseline": {"config", "results"}, "treatment": {"config", "results"}}`，`results = [{"question_id", "template_group", "success"}]`（`success` 为 bool；`template_group` 是题目所属模板组，用于判断题目独立性）。

- 一致性检查（任一失败即拒绝）：两臂 `question_set_id` / `data_version` / `model` / `prompt_version` / `permission_set` / `temperature` 必须相同（`CONFIG_MISMATCH` / `CONFIG_KEY_MISSING`），题集 id 相同（`QUESTION_SET_MISMATCH`），题 id 集合完全一致、无重复（`DUPLICATE_QUESTION_ID` / 缺题 → `QUESTION_SET_MISMATCH`），每题 `template_group` 相同（`GROUP_MISMATCH`），`success` 必须为 bool（`NOT_BOOL`）。被消融的组件（如 `planner`）允许不同并列在 `other_config_keys_differing`。
- 必需配置键的**值**也要有效（`CONFIG_VALUE_INVALID`，退出码 2）：`None` / 空白字符串 / 空列表·元组·集合·字典 一律拒绝，两臂同为空也不算"已固定"；`temperature` 必须是有限数值（bool、`"0"`、NaN、inf 均拒绝）。检查先于一致性比较。
- 输出：`wins / losses / ties`（ties 再分 `ties_both_pass` / `ties_both_fail`）、`net_change = wins − losses`、`net_change_rate`、两臂通过率；输出 `schema` 为 `m7_r2_offline_v2`。
- `mcnemar_exact_two_sided(wins, losses)`：`n = wins + losses`，`p = min(1, 2·Σ_{i=0}^{min(wins,losses)} C(n,i) / 2ⁿ)`，以 `p_value_fraction` 给出精确分数（如 10/2 → 158/4096 = 79/2048 ≈ 0.0386）；无 discordant 对时 `p = 1` 并注明。
- **推断条件（r3）**：`inference` 块披露 `template_group_count`、`questions_per_template_group_max` 与含多题的模板组清单。只有每题各自独占一个 `template_group` 时 `condition_satisfied: true`，`mcnemar.significant_at_0.05` 才给出布尔值（b=0, c=5 → p = 1/16 = 0.0625 → false；b=6, c=0 → 1/32 → true）。任一模板组含多题（同模板题相关）时 `significant_at_0.05` 为 `null`、`significance: "withheld"`：逐题赢/平/输、净变化与精确 `p_value` 照常给出，但只作描述统计，**不得据此下显著结论**；本工具不提供分组检验方法。
- 逐题行（含题 id）**只**在给定 `--restricted-out-dir` 时写入该目录下 `per_question.json`；stdout 汇总不含任何题 id。
- `--restricted-out-dir` **只指定写入位置**，不是访问控制：该目录的 ACL/权限由调用者自行配置，工具不检查也不设置。后续真实留出评估必须把逐题输出放到独立的限权目录中，不要复用开发用的工作目录。

### 2.4 开发反馈：仅预定义大类计数

`build_feedback(items, min_count=3)`，预定义大类：`route / computation / retrieval / citation / refusal`。

- 输出只允许固定键：`schema, generated_by, total_items, min_count, predefined_categories, merged_predefined, categories`；`validate_feedback_schema` 强制。
- 非预定义标签**一律合并**进 `other_merged`（只给 `count` 与 `merged_distinct_labels`，不给标签名）；低于 `min_count` 的预定义标签也合并，但因其名称来自固定词表，在 `merged_predefined` 中列出。
- **默认 `min_count = 3`**（`DEFAULT_MIN_COUNT`，r3 起对应 R2 的稀有类别合并；CLI `--min-count` 省略即为 3，输出的 `min_count` 字段披露实际生效值）。显式 `--min-count 1` 可保留全部预定义标签，但该取值只属于开发自检，不在受验证的默认行为之内。
- **数据流边界**：开发端只接收本命令的输出（大类计数）。Recall@k 报告与逐题配对结果（含题 id）留在评分侧（`recall` 输出 / `paired --restricted-out-dir`），不得转给开发端；模板配置与真实目录权限由调用方管理，工具不检查也不设置。
- 不复制 `question_id / question_text / entities / months / free_text / expected / actual / sample / template_group` 等任何输入字段；输出前对序列化文本做**自扫描**，命中输入中的任何 token（长度 ≥ 3）即 `FORBIDDEN_CONTENT_LEAK`，退出码 3。

## 3. 基准排程、汇总与等价对账

### 3.1 可复现交错排程 `benchmark_schedule(spec)`

`spec = {"sql_ids", "engines", "warmup", "steady_reps", "seed"}`。阶段严格分层：`first_run`（每个 (sql, engine) 对 1 次）→ `warmup` × N → `steady` × R；**每一轮重复都是一次对全部 (sql, engine) 对的 seed 洗牌遍历**，因此两个引擎交错执行、不会各自成块。`seed` 固定 → 输出逐字节可复现；`--seed/--warmup/--steady-reps` 可覆盖。样例 12 sql × 2 引擎、warmup 3、steady 20 → 576 步（first_run 24 / warmup 72 / steady 480）。`plan_conforms_to_r2` 披露 warmup 3、steady 20–30、sql 10–15 是否满足。

### 3.2 合成样本 `synthesize_samples(schedule, seed, failure_rate)` 与汇总 `benchmark_summary(samples, verification, schedule)`

- 合成样本仅供验证 CLI 汇总链路，`synthetic: true`；首测偏慢、含随机失败。
- 汇总：**只用稳态样本**算 P50/P95（`percentile_phase: "steady_only"`），失败样本剔除并单独计数 `failure_count`、`percentile_sample_count`；首测/预热各自单列且 `included_in_steady_percentiles: false`。
- 首测标注 `cache_state: "unwarmed_uncontrolled"`，**不称冷缓存**（缓存状态未受控、未经输入验证）。
- `--verification` 必填：`normalize_verification` 把模型 / 硬件 / Doris `enable_sql_cache`·`enable_query_cache`·读回验证 / MySQL 版本 / 应用结果缓存旁路 的**状态作为输入**，逐项列 `comparability_conditions`，全部满足才 `comparable_across_engines: true`，否则 warnings 列出未满足项。
- `--schedule` 可选：交叉核对样本覆盖（缺失步 / 多余样本 / 阶段或目标不符）。

### 3.3 Doris/MySQL 结果等价对账 `equivalence_report(spec, max_detail)`

- 行按**无序多重集**比较（重复行多重性必须一致），`only_in_doris` / `only_in_mysql` 给出差异（`--max-detail` 截断并标记 `detail_truncated`）。
- `decimal_columns` 用 `Decimal` **精确**比较：`"123.450" == 123.45`，`100.00 ≠ 100.01`，`9007199254740992.01 ≠ 9007199254740992.03`。CLI `equivalence` 把 JSON 数字**原文**直接读成 `Decimal`（`_load_json(..., exact_decimals=True)`），不先转二进制 float，报告 `decimal_input_precision.mode = "exact_decimal"`。作为库调用传入 Python `float` 时精度已在上游丢失，只能按 `Decimal(repr(v))` 比较，报告以 `mode = "float_repr_mixed"` 明示且**无法复原**。非 decimal 列的小数仍按 float 语义（类型严格）；差异明细里 decimal 列的值以精确字符串输出。
- NULL 只等于 NULL，**不等于** `0`、`"0"`、`"0.00"`、`0.0`、`""`（空串在 decimal 列 → `BAD_DECIMAL`）。
- 其他列类型严格：`1 ≠ 1.0 ≠ True ≠ "1"`。
- `sort_contract`（如 `[["order_date","asc"], ["price","desc"]]`）存在时两侧都必须满足，否则 `ordering.satisfied` 标出违规侧；NULL 在 asc 下排最前；平局顺序自由。`equivalent = multiset_equal ∧ (无契约 ∨ 两侧均满足)`。

## 4. 可复用函数

`wilson_interval`, `proportion_report`, `bootstrap_replicates`, `recall_at_k_report`, `mcnemar_exact_two_sided`, `paired_ablation`, `build_feedback`, `validate_feedback_schema`, `forbidden_tokens`, `scan_forbidden`, `benchmark_schedule`, `synthesize_samples`, `normalize_verification`, `benchmark_summary`, `percentile`, `equivalence_report`。所有函数只接收 dict / list，不做 I/O；文件读写与退出码只在 `cmd_*` 与 `main` 中。

## 5. 验证记录（详见 `Temp/mc_root/M7_R2_offline_work/`）

| 轮次 | 日志 | 结果 | 处置 |
|---|---|---|---|
| 1 | `logs/round1.log` | CLI 17/17 符合预期；unittest 加载 0 个用例 | `tests.m7` 是包 → 改用 discover；派生输入文件名与 stdout 捕获同名被截断 → 改名 |
| 2 | `logs/round2.log` | CLI 17/17；unittest 47：34 过 / 2 败 / 11 错 | 修 `_check_sorted` 升降序判断反了（真实 bug，CLI 的 `equivalent` 随之修正）；`run()` 未解包；Wilson 期望值改闭式 0.584/0.919；反馈加 `merged_predefined` |
| 3 | `logs/round3.log` | CLI 17/17；unittest 47：**46 过 / 1 败** | 唯一失败为测试侧误报：`assertNotIn("wilson", 全文)` 命中 `scope_note` 的说明文字；已改为结构化键检查 |
| r3 复现 | `r3_fix/logs/repro.log` | 修复前经正常 CLI 复现 4 项缺陷观察：A 共享模板组仍 `significant_at_0.05=true`（20 题 / 3 组）；A2 两臂同为空的配置放行（退出 0）；B `9007199254740992.01` vs `.03` 判等价；C 默认 `min_count=1` 不合并。结论行 `REPRO_INCOMPLETE` 仅因脚本对空数组的检查串写法，观察值已在日志 | 先存 `r3_fix/baseline_sha256.json`（151 文件）再改源码 |
| r3 验证 1 | `r3_fix/logs/verify.log` | py_compile 0；新增单测 16/16；定点 CLI 8/8；全量 **63/63**（47 基础 + 16 新增）；常规 CLI 18/18 | 同一最终版本通过，无尾改；详见 `r3_fix/execution_report.json` |

**披露**：第 3 轮后对 `tests/m7/test_m7_cli.py` 的上述修正**未再本地重跑**（3 轮上限已用尽），仅经静态阅读确认语法与断言目标；审核方应完整重跑一次 `unittest discover`。r3 补修改动了 2 处基础断言（`significant_at_0.05` 对共享模板组样例由布尔改为 `None`，属设计变更），已在 r3 验证 1 的全量 63 用例中同一版本通过。

## 6. 待真实数据评估的界限

以下在本工具中**只有合成/开发样例覆盖**，需在接入真实评估时另行验证，当前不得据此下结论：

1. Wilson / bootstrap / McNemar 的数值正确性已用闭式与手算核对，但真实题集的模板组数量与组内相关性未知，区间宽度是否够用需真实数据评估。
2. 排程参数（warmup 3、steady 20–30、sql 10–15）只是 R2 计划的映射，真实引擎的首测/预热/稳态分界是否成立、P50/P95 是否稳定，需真机测量。
3. 验证门控（模型、硬件、Doris 查询缓存读回、应用结果缓存旁路）只做状态输入与判定，**没有也不应有**连接器去读回真实状态。
4. 等价对账的 decimal 列、排序契约需按真实查询的列类型与 `ORDER BY` 逐一声明；本工具不推断契约。
5. 反馈分类依赖上游给出正确的 `error_category`；本工具不分类、不读题。
