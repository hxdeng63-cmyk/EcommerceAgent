# MC-07B2/revision3 执行报告 — B1 日期格式守卫定点修 + 探针断言修正

- stage：`MC-07B2/revision3`；producer_session：`session-b99909a4-f626-4589-ad20-0b92c54829a8`；actual_turn：2
- provider/model：yijing / glm-5.4（取 root 拒收记录 producer_native_model）；tier：null（会话内不可核）
- self_approved=false；ready_for_review=true；stopped_writing=true；等待同独立 Pro 备审 actual2 定点复核
- 范围 4 文件 SHA 全部匹配（审查 e3676371… / root 拒收 2c5ccbac… / scope 21dcc8b5… / 归档源 2c1301d5…）；两份当前源在修前与 root 归档旧字节一致
- 停止清单 36 件：2 件本批编辑、34 件 SHA 未变；revision2 冻结探针/阻断证据/报告未动（见 evidence_manifest.json）

## 1. 失败史（如实）
- **revision2 → 备审 verdict=fail**（125 检查 124 过）：唯一阻断 **B1 WINDOW_FORMAT_GUARD_FAIL_OPEN**——`_validate` 仅靠 `date.fromisoformat`（Py≥3.11 另接受 `YYYYMMDD`/`YYYY-Www(-D)`），原始串拼入 SQL；星期日期 Doris 不可转换→谓词 NULL→静默 NULL/空集；`2018-W01-1`（=月初）绕过月对齐→M10 泄漏 `ValueError`、M11 空集。root 拒收 `root_adopted=false`。
- **N1（非阻断）**：我方 revision2 探针两条断言对真实数据过约束——六月无 `translated_flag=0` 类目（全窗仅 2017-04/05/06、2018-02/05/07/08）；share 为 Doris DECIMAL scale 10，65 行残差 3.1e-9 > 固定 1e-9。
- 本批：定点修 B1；新增回归；探针修正版在真实 Doris 执行受影响断言。

## 2. 精确改动
**`core8_cand_adapter.py`**（9a0f6ef8… → bc70c72d…）：唯一函数变化 `_validate`——在 `fromisoformat` 前加 `if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", v) is None: raise Core8Refused("window_invalid", ...)` + docstring；`re` 为既有导入；SQL 生成器零改动；真实日历（`2018-02-30`→`window_invalid`）、`start<end`（`calendar_invalid`）、月对齐码全部保留。
**AST 证明**（`ast_proof.py` vs root 归档旧字节）：适配器 38 个模块级节点，仅 `FunctionDef:_validate` 变化，其余 37 个逐字相同，无增删。
**测试**（8174c647… → 7f5a0e1c…）：原 25 测试与断言零改动；新增 4 测试（非规范 13 式作 start/end、M10/M11 合法 month 下前置拒绝、规范日期到达工厂正常对照、CLI exit 2）；fixture 重定向 `revision3/testfixture_identity`。

## 3. 测试
静态检查（运行前）：零网络/零 live DB，所有调用注入 `connect_fn`，唯一写路径为 revision3 隔离 fixture（tearDown 清理，无残留）。运行：**29/29 OK**（25 已有 + 4 新增）— `unittest_run.txt`。

## 4. 复用依据（不把对方验数说成本轮新实测）
除 `_validate` 外适配器 AST 不变 → 备审 `MC-07B2-review-recovery.json` 的 124 项通过结论复用：full/June 八指标数值与 ODS 层 oracle/已签锚逐字相等；M10 三 oracle 零差、三态、五月基期；M11 == 基表桥 oracle、== 已签 d07 视图 SQL 逐行、分母不缩、live 类目白名单 74 零违规；空窗 NULL 约定；半开加性；SQL 守卫 13 例零 execute；身份负向 12×8 factory0。
**M10 精度披露**（复审查 N2，未重测）：参考策略 SQL 字面在 Doris 的除法为 DECIMAL scale 6（截断）；已签 dws_sales_monthly_v1 为 decimal(38,10)；产品 mom_pct 为 Python float，与已签 DWS 逐月 10 位相等，与字面 scale-6 值最大差 9.44e-07——该差来自字面 SQL 的截断，不称高精度对比，不强迫产品降精度；产品未改。

## 5. 本轮新实测（真实 Doris，只读 SELECT；`real_probe_r3.py` 聚焦模式，13/13，exit 0）
1. **非规范 ISO 前置拒绝 factory0**：37 例全部连接前拒绝——`20180601/2018-W23/2018-W23-1/2018-W01-1/时间戳/空白/None/int/bytes` 各对 M01、M10 month、M11 month；M13/M15 星期串；`2018-02-30`→`window_invalid`；`start==end`→`calendar_invalid`；原 8 条负向。无未捕获 ValueError。
2. **规范日期真实 M01 六月**：`query_core8('M01','2018-06-01','2018-07-01','month')` → 1 行，856077.86 / 6099（= 备审已签值，未误拒）。
3. **修正断言真实执行**：
   - 六月 M11：65 行 == 已签 D07 SQL 逐行精确；month_total 856077.86 == M01；UNKNOWN(-1) 保留；未译 PT **无**（如实）；实测 scale=10，界 65×10⁻¹⁰=6.5E-9，残差 3.1E-9（oracle=adapter）。
   - 2017-04 M11：58 行 == D07 SQL 逐行精确；month_total 340669.68 == M01；UNKNOWN 保留；`pc_gamer` 259.98（flag=0）保留；界 58×10⁻¹⁰=5.8E-9，残差 2.7E-9；类目过滤分母不缩。
   - 容差依据：share 为 Doris DECIMAL 除法，实测 scale=10 → 每行误差上界 10⁻¹⁰，n 行上界 n×10⁻¹⁰（非固定 1e-9、非 =1）。
探针自检：`--full` 路径合成 sqlite 干跑 28 检查无 Python 级错误（干跑抓出并修正空窗 IndexError）；不作真实等价证据。

## 6. 阻断与待办
- blocking_findings：无新增。B1 已修并以单测 + 真实负向验证；等待独立 Pro 备审 actual2 窄复审。
- 失误披露：一次预跑单测输出短暂写到 `Temp/mc_author/_unittest_r3_pre.txt`（越出 revision3）并立即删除，净零残留。
- 未推进 registry20；未自行派审；未管理 omd 面板/记忆。

## 7. 默认入口状态（本批不改）
local_default_metric_coverage 8/20；catalog 11；M19 新增 12 已签、未接 engine；local_release_approved=false；production_deployment_required=false；full_project=false；core8_candidate_adapter_independent_approval_pending=true。
