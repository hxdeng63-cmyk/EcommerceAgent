# U2-04 NF1 关闭证据（C24 非阻断项 1）

## 修复链（全部在已批三路径内）
1. `agent/unified/specialists.py`：`_sources_view(pack)`（本请求私有来源视图：local_verified=registry citation_view 全字段 + web 原样不升级）；research 单发终消息改为 JSON 信封 `{capability, ok, answer, sources}`（supervisor ToolMessage 可解析、合成模型与文本兼容；纯 research 出口由 runtime 解信封还原 answer）。零额外 LLM/tool/网络调用。
2. `services/unified_runtime.py`：
   - `_ask_research` 解信封还原 answer；`out["sources"]` 优先信封（answer+sources 同源）、回退 pack 构建（U2-03 形态）。
   - supervisor 混合路径：sub_summaries 解析信封 → `out["sources"]`（web 片段不升级 local_verified；未知字段 null）。
   - 叙述数字白名单纳入 `pack.local_sources` 事实值/locator/发布/更新/事件期 + results title/published_date（registry SHA 绑定事实与 fetch 同信任级；核心数字区纪律不变）。
   - **PART_FAILED 误判修复**：已交付结构化来源的分部不因叙述诚实短语（如"未获得"）判失败；子层失败或未交付来源+拒供标记仍判失败（CE08 语义保持）。
3. 路由补缺：`物流` → br_truck_strike_2018_start（2018-05/06 物流背景真源）+ ibge_ipca_2018。

## 真实验证（每 turn 唯一落盘，不覆盖）
- T002500：CE01 sources=3（全 web）——透传链通但路由缺『物流』映射（如实迭代）
- T003300：CE01 sources=5（local: br_truck_strike_2018_start + ibge_ipca_2018，has_sha）+RT07 published
- T004100：CE01 partial_failure（PART_FAILED 误判：答文诚实"未获得"触发拒供启发）→ 修复
- T005200：**CE01 published（4 行）+ 5 sources（2 local_verified 含 contentSHA）+ RT07 published** —— NF1 关闭终态
- 迭代树：output/unified/u2_04_20261211T002500 / T003300 / T004100 / T005200（全部保留）

## 纪律
- 零额外 LLM/tool/network 调用；无新 agent；预算/180s/deadline/FIFO/TaskStore/dedup/SSRF/GP 不变
- 本请求/本 turn 私有（envelope 随子层结果走），无跨会话串线；合法 dedup 未禁未伪造
- 核心 Olist 数字仍只来自 Doris 原 Report/FactRef；行业源不塞 core_numbers、不当 Olist 因果
- web 搜索片段不升级 local_verified；未知字段 null 如实
- 不能解析用户/模型自由文本或任意 web ToolMessage 凑来源；不按题面重查 registry 凑未用来源
