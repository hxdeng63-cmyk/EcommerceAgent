# D06 生命周期实现：真正发布 CLI + DQ10 真实驱动（本回合交付说明）

- 性质：**代码交付 + 隔离回归（ready_for_integration）**。真实发布/DQ10 两遍/9metric 实跑全部未执行、未宣称；由原 pro 下一回合按本文集成后真实演练。
- 机器权威：`docs/implementation/D06/lifecycle_implementation.json`（同目录，含完整 hash/接口/测试证据）。

## 1. 交付文件（SHA256）

| 文件 | sha256 | 变更范围 |
|---|---|---|
| `etl/d06_release.py` | `10adbd79712b96432bef38b5c4d260818d705e5fb8551573ddd2c46c17b0a1e2` | 骨架→真正 CLI+fail-closed 状态机 |
| `etl/d06_dq10.py` | `302a0506d90ffc8b3da457208c5a86482391a5c1e9f8cf94e998accfce2f0315` | 骨架→真正驱动 CLI |
| `tests/etl/test_d06_lifecycle.py` | `787af807f576fe0b0c4803f0e4efff3a524bc0fd56642b5af6d5d7ce9e778c4f` | 新建（83 项隔离回归） |
| `tests/etl/test_transport_security.py` | `f4c1050799109fc5e3b7ddf503b593ed254d0f0505ba83da6e75bdc5e9539dab` | 仅 T11 发布 mock 段（API 兼容）；其余 49 项未动 |

## 2. 准确 CLI（复制即用；解释器=项目 venv）

```text
# 发布（门禁全过才动 DDL；任何缺失 exit 2 并逐条列出）
E:/python/code/MultiAgent/.venv/Scripts/python.exe -X utf8 etl/d06_release.py publish \
  --manifest data/warehouse_runs/<batch>/<run>/manifest.json \
  --results docs/implementation/D06/d06_results.json \
  --dq10-result docs/implementation/D06/dq10_result.json

# 受控演练（两参数必须成对；STEP ∈ gate_close/journal_write/view:<4视图名>/graph_verify/pointer_write/gate_open）
... d06_release.py publish --manifest M --results R --fail-after view:v_order_logistics --rehearsal

# 半切换收敛（默认 rollback；forward 必须带 --manifest/--results 重新过全部门禁）
... d06_release.py recover --direction rollback
... d06_release.py recover --direction forward --manifest M --results R --dq10-result P

# 发布后显式回退（允许 journal=released；先关入口再恢复旧定义+旧 pointer）
... d06_release.py rollback

# 状态（只读；--live 附加实库依赖图检查）
... d06_release.py status [--live]

# DQ10（loader 重跑 + transform 两遍 + 23 对象全字段多重集深比较）
... d06_dq10.py run --manifest data/warehouse_runs/<batch>/<run>/manifest.json \
    [--out docs/implementation/D06/dq10_result.json] \
    [--merge-results docs/implementation/D06/d06_results.json]
... d06_dq10.py snapshot --manifest M          # 只快照不重跑
```

退出码（两模块）：`0` 成功；`2` 拒绝（缺参/门禁未完成/校验失败/候选对象不符/未知子命令）；`3` 半切换需 recover；`4` 执行失败（已 fail-closed）；`5` 恢复遇 unknown 定义拒绝覆盖。任何不支持/缺参/门禁未完成一律非零，无占位 exit 0。

## 3. 关键语义（与 ADR-003/readonly design 对齐的工程决策）

1. **切换范围 = 4+1**：直接引用主库物理表的 4 个稳定视图改定义指候选（`dws_sales_monthly`/`dws_logistics_monthly`/`v_order_logistics`/`ads_v_category_ranking`）；`ads_v_sales_overview` 定义引用的是主库**视图** `dws_sales_monthly`（2026-12-03 实库 SHOW CREATE 采样证实）——定义不改，经传递依赖跟随候选。发布后校验：5 视图传递解析终点全部 ∈ 同一候选库 23 物理表，拒绝残留主库物理表/探针/他库/非 internal catalog/环。
2. **持久状态**（默认 `docs/implementation/D06/`，`--state-dir` 可改）：`release_gate.json`（入口先 closed 后 open）、`release_journal.json`（旧 5 视图完整 SHOW CREATE+sha、旧完整 pointer、计划新定义、steps_done 每步 DDL 成功即持久）、`active_data_version.json`（最后写）、`dq10_result.json`。全部 temp+os.replace 原子写；D07 只读 client 直接消费这四个文件。
3. **失败语义**：任一步失败→恢复旧定义（仅 live==new 的视图；unknown 一律拒绝覆盖并标 `rollback_failed`）→恢复旧 pointer（首发无旧 active 则删除 pointer 文件，不冒充 old active）→gate 保持 closed。半切换（journal=switching）时新 publish 直接 exit 3。
4. **门禁复核**（绝不补 true/只看 ready 字样）：manifest 与当前 identity 全等（db/DV/九源 sha/identity_inputs 逐键）；DQ01-07 全 ok；registry∩oracle_map 的 9 个 metric_id 逐项 `match is True` **且两侧证据非 None**（防 `None=="None"` 假通过——现状 m10 即此陷阱，见 §5 IF1）；DQ10 独立实测 pass 且绑定一致。
5. **DQ10 深比较**：每表 SELECT * 全列流式→行 canonical（Decimal 定点/日期 isoformat/NULL 显式）→行 sha 排序=多重集摘要（行序无关）；审计豁免清单当前为空（23 表无运行时间戳列），豁免不作用于业务/追溯列。loader 重跑用原 label 幂等（无 TRUNCATE ODS、不换随机 label），复核重跑 manifest 全 events ok + loaded_sum==source_logical_rows。
6. **安全**：凭据仅进程内读 ignored `deploy/doris/.env.local`（同 loader cfg_read），不入 argv/产物；subprocess 参数列表调项目 venv、固定超时、错误净化（敏感行打码+截尾）；`--gate-table` 默认关闭（启用会在主库新建对象，须登记 D05 指纹）。

## 4. 回归证据（全部隔离，零真实 Doris/loader/transform）

```text
python -X utf8 tests/etl/test_d06_lifecycle.py     → 83/83 PASS
python -X utf8 tests/etl/test_transport_security.py → 53/53 PASS（49 原项未动 + T11a-d 新语义）
```

详细输出留 Temp：`%TEMP%/d06_lifecycle_out.txt`（sha256 `82e3b25d0c9dbdacfde6ae622b1e118f0f5e352b3c94806e64d101195a62bfca`）、`%TEMP%/d06_t_transport_out.txt`（sha256 `8e5db178bc50a10ccbdc478f79bc2b5548657a20c1e39550031405d9a413a849`）。
覆盖：9metric 缺项/假通过陷阱/DQ fail/版本错拒发布；发布 happy 全序列；首发部分失败 closed；旧 active 完全回退；恢复真实读磁盘 journal（篡改验证）；unknown 定义拒绝；恢复 DDL 失败保持 closed 可重试；混代图/探针/他库/环拒绝；候选对象恰 23 校验；DQ10 驱动命令真实构造/同 count 业务变检出/loader 重跑 ODS 变检出/豁免不掩盖业务变化/多重集行序无关；**现状真实 d06_results 只读门禁演练=如实拒绝（不假 PASS）**。

## 5. 原 pro 需集成的接口（subreport 摘要；全值见 json `integration_interfaces_for_original_pro`）

- **IF1（m10）**：现 transform 无 m10 计算分支 → 对账 doris=None；oracle_map m10 mysql json_path 含中文注解不可解析 → `None=="None"` 假 match。发布门禁已按证据缺失拒绝。需 transform 侧产出 m10 真实实测结构（或结构化声明旁路核验）。
- **IF2（m01_monthly json_path）**：`"$.v1.m01_monthly_goods_revenue_delivered_brl[0..22]（ym/…）"` 非 `jp()` 可解析 → 解析出 None 后走 `Decimal("None")` 预计 InvalidOperation 崩溃（该路径 turn43 未实跑过，冻结重载后 transform 首跑即触达）。需 transform/omap 侧修复。
- **IF3**：release/dq10 的 manifest 绑定强制 `identity_inputs` 逐键全等（比 transform 严）——冻结重载必须用新 loader 生成的 manifest；旧代次 manifest 被拒。
- **IF4**：本回合改动改变 release/dq10 语义 hash → DV 变化 → 冻结后需重载新代次候选库再真实演练。
- **IF5/IF6**：dq10 `--merge-results` 合并时机由原 pro 决定；`--gate-table` 如启用须登记 D05 指纹。

## 6. 未执行/未宣称（下一回合真实验收清单）

真实 partial 中断演练（新代次候选 `--fail-after`→recover→收敛）；CREATE OR REPLACE VIEW 跨库语法 scratch smoke（本轮仅元数据格式实证，语法可执行性 pending）；DQ10 两遍实测；9 metric 实跑（IF1/IF2 后）；geo Decimal 终验；RSS 采样；最终单一 d06_results+execution_report。**G2/D06 审批未通过、未宣称。**
