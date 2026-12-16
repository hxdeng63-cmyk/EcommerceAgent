# MC-07C 执行报告 — 版本化 20 指标注册表 + 统一只读查询入口

- stage：`MC-07C`；producer_session：`session-b99909a4-f626-4589-ad20-0b92c54829a8`；actual_turn：3
- provider/model：yijing / glm-5.4（root 在 MC-07B2 root_rejection 记录的 producer_native_model）；tier：null（内核不可核，待 root 补证）
- self_approved=false；ready_for_review=true；stopped_writing=true；registry20_count=20；query20_implemented=true
- 只签「registry20 + 统一只读 query20」，不称默认聊天 20 / KB 新版本发布 / 全 V1
- 范围 3 文件 SHA 全部匹配（MC-07B2 adoption b874b19f… / MC-07C scope 7a289a50… / MC-07B1 adoption 4762e854…）
- 仅新增 5 文件；scope 的 76 项不可变见证全部未变（engine/catalog/cli/`__init__`/core8/m19 未动）；无 DB 写/服务/网络/激活/git；未自行派审

## 1. 装配前核真实签名（不猜）
- core8：`query_core8(metric, start, end, group='scalar', category=None, connect_fn=None)`（bc70c72d…）
- engine_v4：`MetricEngine(catalog_path=None, connection_factory=default_connection_factory, profile='v4').query(metric_id, *, start, end, grouping='scalar', params=None)`——构造仅装载已签 catalog（不连库），`_factory()` 在 query 内逐调用（engine a2ffcb7e… / catalog 3e7fd7b5…）
- M19：`query_m19(measure, start, end, group='scalar', theme=None, source='rules_v2', connect_fn=None)`（`services/commerce_metric_expansion/m19_query.py` 3b13988d…）；coverage scalar 的值在 `coverage` 键（rows=[]）

## 2. 新文件
| 文件 | SHA256 | 作用 |
|---|---|---|
| services/commerce_metric_expansion/registry20.py | a62ce028… | 装载+机器校验（零 DB）；信任根=代码常量 ROOT_ADOPTED |
| config/metrics/commerce_metric_registry20_v1.json | c5828d11… | 20 项：code/metric_id/后端/签名/group/默认/参数枚举/单位/返回形状/来源合同+真实 SHA |
| services/commerce_metric_expansion/query20.py | aec991fb… | `query_metric(...)` 统一入口 + CLI `python -m …query20` |
| tests/…/test_registry20.py | 3f986f2e… | 11 测试 |
| tests/…/test_query20.py | 54afa487… | 13 测试（合成 DB-API 替身） |

**registry20**：20 = 8 core8 + 11 engine_v4 + 1 m19_query（不重复计算）；信任根为 root 已签常量（scope/两份 adoption/M19 fact binding/父 514 manifest），装载时三方一致（JSON 自称 == 常量 == 实际字节；后端 SHA 须在 scope 见证内；父 manifest 内容与绑定一致），并与已签后端常量交叉（core8 METRICS/GROUP_OK/UNIT；catalog v4 集合与 EXPECTED_ENUM_SETS；m19 MEASURES/ALLOWED_SOURCE/themes）。MC_ROOT_NEXT 不读。默认 group 逐项明确（M10/M11=month；M15/M16=scalar）；M07=取消率；M18 payment_type 固有多行；M19 measure∈{theme_share,coverage}、source 仅 rules_v2（rules_v1/human_gold 不可用）。core8 8 项不被要求出现在 MC-01 的 12 份新合同中。

**query20**：`query_metric(metric_code, start, end, grouping=None, params=None, connection_factory=None)`——装载/身份→解析→结构预校验（group、ASCII 窗口+真实日历、参数名/枚举、工厂必须显式）→ 后端（工厂逐调用透传）→ 信封（metric_code/metric_id/backend/grain/window/params/rows/summary/provenance + 完整 raw_backend_result）。不伪造统一 value；Decimal/str/float 与 ratio（非 percent）单位原样；M18/M19 scalar 多行不切第一行；M19 coverage scalar 值在 summary.backend_coverage。拒绝全部先于连接：facade 码 + 后端映射 `'<backend>:<原码>'`；无关异常不吞。

## 3. 测试
静态检查：零 live 文件写（仅 MC-07C 隔离 fixture，tearDown 清理）、零网络/零 DB（import 守卫证明装载/列表不触驱动）。**24/24 OK**（registry20 11 + query20 13）：恰 20 唯一项与 8/11/1；逐项形状/默认；root 常量==字节；隔离篡改 6 类全拒；三后端路由与工厂恰一次；Decimal 字符串守恒；M18 多行；M19 多行/coverage 另报/lineage 同连接；默认 group 与显式非法拒绝；16 类负向 factory0；后端映射；异常不吞；CLI 默认工厂返回函数本身（CLI 层不连库）；CLI `--list` exit 0 / 拒绝 exit 2。旧 core8 套件 29/29 未受影响。

## 4. 本轮新实测（真实 Doris 只读；`real_query20_probe.py` 176 行）
- 连接 ok（已签 `engine.default_connection_factory`，逐调用透传）。
- **20/20** 六月（2018-06）最小调用经 facade == 同参直接后端（剔除 elapsed/generated_at）。关键值：M01 856077.86 / M02 6099 / M04 140.3636… / M05 '1012090.68' / M10 2018-06 mom −0.124257…（五月基期）/ M11 65 行 / M12 '9.2392…' / M13 71/6096=0.011647 / M15 4.27747… / M16 662/6167=0.10735 / M18 4 行 payment_type（scalar 多行）/ M19 8 主题行 / M20 '0.39791…'。
- **12/12 变体**：M19 coverage scalar（2018-06 rows 0，backend_coverage labelled 278/eligible 2672=0.10404）、M19 month+theme、M03/M01/M18/M13 month、M11 category=UNKNOWN（仅筛行）、M05 all_status、M12 natural_day、M19 显式 source；**M19 已签 June 基线窗口 2017-06**：coverage 139/1428 精确匹配、theme_share 分母 ['139']（当月 7 主题有标注行，8 主题为全窗口径）。
- **16/16 负向 factory0**：含 `engine_v4:status_scope_illegal`、`m19_query:theme_invalid`、`engine_v4:duration_caliber_illegal` 映射与注册表篡改隔离副本拒绝。
- **CLI 端到端真实**：`--metric-code M19 --param measure=coverage` rc 0；`--metric-code M10` rc 0（2018-06 comparable）；`--metric-code M15 --group month` rc 2 `group_not_supported_for_metric`（`cli_smoke_*.txt`）。
- 如实披露：本批自查发现并修复一个 CLI 缺陷——默认工厂曾把 `engine.default_connection_factory()` 调用成连接对象传入（不可调用且违反"拒绝前不连库"），修为返回已签函数本身并补单测；修复后 CLI 两正向 rc 0、拒绝 rc 2。

## 5. 复用依据
三后端源 SHA 未变 → core8（MC-07B2 审查 125 项+采纳）、M19（MC-07B1 采纳+fact binding）、v4（已签 MC-01..04 测试/数值）按 SHA 复用；未重跑旧 67/32/48、9CSV、M19 全行 hash。M19 多标签 >100%/coverage 语义、M11 分母不缩、M10 基期/NULL/三态均原样透传。

## 6. 状态与待办
- blocking_findings：无。
- 待独立新 Flash 会话审（不可用时按用户授权由不同 Pro 备审）；root 核身份/指纹/保护链再签。
- 默认入口不变：local_default_metric_coverage 8/20；旧 catalog 11；M19 新增 12 已签；registry20 20（非默认入口）；default_chat20/KB 发布/full V1 均 false。
- 后续批（未做）：metric 契约/独立 graph app、owner 预算模型、FactRef+guard、会话版本钉住、KB 映射。
