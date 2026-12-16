# MC-07D/revision2 执行报告 — 闭合 ROOT-DESC-01（描述块精确守恒）

- stage：`MC-07D/revision2`；producer_session：`session-b99909a4-f626-4589-ad20-0b92c54829a8`；actual_turn：5；yijing / glm-5.4 / pro（按正式任务声明；内核不可自核）
- self_approved=false；ready_for_review=true；stopped_writing=true
- 范围：scope 0c5037e2… / root 拒收 ade26264… / 旧源归档 7f70458a…（归档字节==改前 live）全部匹配；562 项不可变见证全部未变；只改 2 个获准文件；只另写 `docs/implementation/MC-07D/revision2/**` 与 `Temp/mc_author/MC-07D/revision2/**`

## 1. 缺口与修法
原 `validate_metric_surface` 只核原始 provenance，从不核 `surface.m19/m10/m11` 描述块：把 `m19.source` 改成 `human_gold` 或改 `m10.policy` 文字，validate 零问题、Markdown 可误标来源/口径。

修法（仅该函数体）：期望描述块由 **`env.params` + `raw_backend_result.provenance` + 签收常量**衍生（绝不从 surface 复读），与 surface 块逐键严格比对：
- **M19**：measure/theme/source ← `env.params`；rules_sha256/run_id ← 已签 `M19_ADOPTED_FACT_BINDING_V1.json`（文件 SHA 复核后读取）；binding_sha256；multi_label=True；statement=本模块常量。原始面先核：source==rules_v2、measure∈MEASURES、theme∈绑定 themes、prov.rules/run/binding 与绑定文件一致、multi_label is True（否则 `M19_PROVENANCE_IDENTITY_INVALID`；绑定文件缺失/SHA 不符 `M19_BINDING_DRIFT`）。
- **M10**：base_period_ym 由窗口派生（起月上月）；series_window={base_ym-01, end, right_open}；policy/min_orders_both_sides ← 签收 core8 常量（与 policy 文字交叉核对）；prov 四项逐项相等。
- **M11**：d07 引用路径 + 实际文件 SHA + prov.denominator（不拓新口径）。
- 拒绝码：`DESC_BLOCK_MISSING` / `DESC_BLOCK_MISSING_KEY` / `DESC_BLOCK_UNKNOWN_KEY` / `DESC_BLOCK_MISMATCH` / `DESC_BLOCK_NOT_ALLOWED_FOR_METRIC`（非对应 metric 伪注入）/ `*_PROVENANCE_IDENTITY_INVALID` / `M19_BINDING_DRIFT`。严格比较：None≠值、bool≠int（True→1 拒）、'30'≠30、dict/list 递归（series_window.right_open True→1 拒）；int/float 数值等价允许。正常 M10、M19 theme_share/coverage/theme、M11、M01 全部零问题。

## 2. 证明与测试
- **AST 证明**（标准库 `ast`，`ast_proof.py` → `ast_proof.json` verdict=pass）：`metric_graph.py` 18 命名顶层节点不增不减，仅 `validate_metric_surface` 变化，匿名节点/import 零增删，SQL 字符串常量集合不变；测试文件全部旧节点 AST 原样，仅 FIXTURE 重定向（revision2 隔离副本）、增 `copy`/`validate_metric_surface` 导入、增 `ARCHIVED_TASKS`、新增一个测试类。
- **单测 21/21 OK**（原 15 保留 + 新 6；fixture 只在 `revision2/testfixture_chain`，tearDown 删除、无残留）：描述块回归对 MC-07D 归档真实报告**只读深拷贝**后调用 actual `validate_metric_surface`（不复制 validator）；覆盖 M19 8 键、M10 4 键、M11 2 键逐项篡改、缺块/缺键/多余键、非对应 metric 伪注入、env+surface 同时深改、原始 provenance 篡改、validator 不改输入。冒烟矩阵 36 用例（6 正常全过、30 篡改全部明确码）。
- **3 个真实新图调用**（真 Doris 候选 514 只读；`real_desc_probe.py`）：M10（−0.124257…，prev 2018-05 comparable）、M19 theme_share（8 行 24 事实）、M19 coverage（278/2672=0.10404…，3 事实）均 complete_verified、5 节点、各 1 连接、actual validate 零问题、投影+专用 guard 30/30、Markdown 含对应 statement/policy、checkpoint 重开一致；新篡改（human_gold / policy 文字 / env rules_sha）全部拒绝。真实模型 charged_attempts=0。

## 3. 复用（非重测）
MC-07D 作者4 的 22 测试/29 真实图链/304 事实与独立 Flash3 真实业务实测（原 verdict=pass）按原 SHA 复用；SQL/后端/registry/bridge/planner/projection/guard 与其余 graph 函数 AST 不变，数值真值不受影响；未重跑旧 75/48/9CSV/全部 20 图链。

## 4. 如实披露（非阻断）
M19 theme 以绑定文件固定 themes 为域（新主题需 binding 演进）；M10 series_window.end 取 env.window.end（后端合同变更将 fail-closed）；M11 denominator 仍以已核 d07 的 prov 为源；描述块回归依赖 MC-07D 原 tasks 归档（显式 `ARCHIVED_TASKS`，移动即显式失败）；smoke_desc.py 为开发期冒烟，正式证据以 unittest/real_desc_probe/ast_proof 为准。

## 5. 状态
blocking_findings：无。default_chat20_implemented=false；local_default_metric_coverage=8/20；runtime_compatibility_approved=false；local_release_approved=false；full_project_complete=false；managed 旧 guard 未改；compose_response 未接。待 root 交同一独立 Flash 下一 actual 4 定点复审后再签；作者不派任务，已停写。
