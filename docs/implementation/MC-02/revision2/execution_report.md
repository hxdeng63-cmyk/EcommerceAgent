# MC-02 revision2 执行报告（人读版）——root 预检缺口修复

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=11。
- 门：first_delivery_snapshot（117699e5…）复验一致；root 3 findings 全量接收；首轮报告/证据原字节保留。

## 修复 1：版本身份（root case 1/2 + 改指/枚举集合）

**根因**：旧 `_verify_bindings` 是"catalog 自称 == 文件实际"的自洽比对——篡改 data_version/physical_db 照样通过，且编译器据篡改值生成主库 SQL。
**修复**（[catalog.py](../../../services/commerce_metric_expansion/catalog.py) v2）：
- 固定不可变身份常量 `EXPECTED`（库/dv/manifest sha+路径/上游合同 sha+路径）——来自已签上下文，**catalog 不可改指**；
- 三方一致：catalog 值 == 固定期望 == 引用文件真实字节；
- **真实 manifest 内容交叉核对**（读入顶层 `db`/`data_version` 比对——不再拿 catalog 自己比自己）；
- 上游合同结构核对（三个 metric_id_draft 必须实际在已批合同中）；
- 运行时枚举集合与已批集合**全等**（非仅格式合法）。
- 引擎侧 `__init__` 二次复核（纵深防御）。全部拒绝发生在建连接前。

**root 三 case 测试闭环**：dv 全 0 → `identity_mismatch`；`commerce_dw` → 装载即拒+引擎不可构造（主库 SQL 编译路径不存在）；改指旧 base 当上游 → 拒；枚举集合扩张 → `enum_set_mismatch`。

## 修复 2：真实日历守卫（root case 3）

`datetime.date` 严格解析：2017-02-30/2017-13-01/2019-02-29（非闰）/2017-00-10/2017-06-31 → `date_calendar_illegal`；非字符串类型 → 拒；start<end 按**解析后有效日期**比较；严格格式+参数绑定保持。全部负向断言 **factory 零调用**（数据库拒绝不算执行前拒绝）；合法闰日 2020-02-29 通过。

## 受影响面定点验证（源冻结后）

- 变更仅 catalog.py/engine.py/tests（hash 冻结在 [revision2_freeze.json](../../../Temp/mc_author/MC-02/revision2/revision2_freeze.json)）；catalog json 与 cli.py 同首轮逐字节一致。
- unittest **14/14 OK**（8 新增）。
- **SQL 不变性**：新引擎重编译首轮全部 14 条正向真实查询——**逐字节相同、sql_sha256 全等** → 首轮真实结果复用（源码变、SQL 与数据版本不变）。
- **1 次真实 M03 smoke**：2017-06=3489 ✓，端到端过硬化的固定身份/manifest/合同核对链。
- 未重跑整组 CLI/53/48/旧 8 指标。

## runs_note 更正（如实）

首轮"3 次收集轮非重试业务查询"表述误导：每轮在失败点前**已执行完全部 17 条 CLI**——收集器 bug 导致 identical 命令集整组重复执行 3 轮（重复≠新增覆盖）；第 1/2 轮原始输出未持久化（证据文件被末轮覆盖，仅会话工具结果可见），不重构伪造；首轮报告不改，本更正以 revision2 补充。

## 状态

candidate_metrics_implemented=3/3（业务定义/数值不变）；**production_metric_coverage=8/20**；integration_pending=true；activation_approved=false；blocking_findings=[]。清单逐项实算后停写，交原 Flash actual20 首次正式审查。
