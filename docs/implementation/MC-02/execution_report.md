# MC-02 执行报告（人读版）——交易 3 指标新增独立实现

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=10。
- 门：MC-01 root adoption（f2885e75…）/Flash19（4bf7c079…）/合同（eb25ee54…）/范围（0f47e647…）四 SHA 复验一致；5 个所有权路径派发前全部 absent（无覆盖）。

## 交付

| 件 | 路径 | 说明 |
|---|---|---|
| catalog | [commerce_metric_expansion_v1.json](../../../config/metrics/commerce_metric_expansion_v1.json) | catalog_version=v1；warehouse_binding（库/dv/manifest bba39105…）与 catalog 版本**分列**；载入即机器校验+上游合同 SHA 绑定 |
| 服务 | services/commerce_metric_expansion/{catalog,engine,cli}.py | 白名单编译+参数绑定+终局防线+溯源 |
| 测试 | tests/commerce_metric_expansion/ | unittest 6 用例（12 例负向矩阵零连接） |
| 证据 | Temp/mc_author/MC-02/ | 源冻结+真实验证+CLI 全记录 |

**最小能力**：scalar+month；M05 `status_scope∈{delivered,all_status}`（机器 enum，无 "all"）；M06 `freight_caliber∈{order_freight,item_freight}`。**category/seller/customer_state 请求即拒（零连接）**——合同允许≠运行时能力，不冒称。

## 安全模型

窗口值绑定参数（`YYYY-MM-DD` 严格+start<end）；metric/granularity/参数全白名单；分组标识符映射固定 SQL 片段；库/表/列来自冻结 catalog 常量；终局防线=单 SELECT/无分号注释写动词/**每个表引用必须带冻结候选库限定**；不接收任意 SQL/库名/表名；M05 无分摊的 category/seller 不在白名单（无笛卡尔扇出路径）。连接复用 MC-01 已核 env+mysql.connector 模式；connection_factory 可注入（负向测试），**真实验证全走实际 Doris**。

## 真实验证（源冻结后；对账 MC-01 基线）

- **6/6 对账相等**：M03 110197/3489；M05 delivered 15422461.77、all_status 16008872.12；M06 双口径均 2198275.64。
- **一致性**：月Σ==标量 4 组全等（m06 23 个月行）；空窗 2019-01：M03=0（COUNT）、M05/M06 raw NULL→按合同 returns_0 服务层 coalesce（标记保留）。
- **CLI 真实命令**（3 例）：
  - `python services\commerce_metric_expansion\cli.py --metric m03_goods_unit_sales_delivered --start 2017-06-01 --end 2017-07-01 --group scalar`
  - `… --metric m05_payment_value_sum --start 2016-01-01 --end 2019-01-01 --status-scope all_status`
  - `… --metric m06_freight_amount_delivered --start 2016-01-01 --end 2019-01-01 --group month`
- **溯源**：physical_db/dv/manifest sha/catalog 版本+sha/合同 sha/sql sha/窗口/粒度/单位——金额 Decimal 字符串不预舍入。
- **负向**：CLI 实调 5/5 拒（engine_refused 3+argparse 层 2，均先于连接）+单测 12 例零连接矩阵。
- **runs 如实**：验证脚本 3 轮收集（前 2 轮失败在证据组装层——JSON 解析假设/argparse stderr 截断；业务命令集三轮一致），末轮 all_ok。

## 边界与状态

- **candidate_metrics_implemented=3/3；production_metric_coverage=8/20**（候选实现≠生产上线）；integration_pending=true；activation_approved=false；DNS RB-1 与生产组合 hold 不豁免。
- 未接入默认 Planner/旧 API/旧注册表；protected645/m4 BASE_CONTRACT 零触碰；Doris 零 DDL/DML；KB/active/GRANT/网络零写；未重跑 53/48/旧 8 指标。
- 整合阶段最小文件清单（另派授权）保留 MC-01 rev2 九接入点。

**blocking_findings=[]**。清单逐项 hash 核对后停写，交原 Flash 独立审批。
