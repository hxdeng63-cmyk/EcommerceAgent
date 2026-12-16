# MC-07A 执行报告（人读版）——20/20 只读盘点与可实施方案（planning_only）

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=24。
- 门：MC-06B 签收（`aa794efe…`）+Flash33（`c392222f…`）+**M19_ADOPTED_FACT_BINDING_V1（`67078697…`）**+scope（`f5322b22…`）复验一致。**零源演进、零 DB 写、零服务/网络/KB 触碰。**

## 交付（四件套）

[plan.md](plan.md)/[plan.json](plan.json)（六节+任务包 T1-T6）｜[metric_wiring_matrix.json](metric_wiring_matrix.json)（20 行接线+统一契约+M19 设计）｜[source_ownership_proposal.json](source_ownership_proposal.json)（演进/新增/不改三类+字节见证）｜[readonly_probes](../../../Temp/mc_author/MC-07A/readonly_probes.json)。

## 实际入口（实测/源读）

8772 cohort v3（`commerce_api_serve_cohort_v3.py`→`commerce_production_v3.py`）**监活 pid=33352**（回退基线；路由面实施批枚举）；统一面 8774（`api/unified_app.py` 绑定 fail-closed→`unified_runtime` spaces）=本批目标；候选 11 CLI `--help` 实测。**8/20 根因**：8772 仅 core8、候选 11 独立、M19 缺查询层。

## 方案要点

- **M19**：`m19_query.py` 绑定唯一事实 tuple（SHA 校验、不 glob READY）；S1-S4+空约定+溯源+非 gold 声明；条形/表。
- **core8**：新 DW 等价复用（engine 重写对 514 库，与 cohort 旧值等价验收）。
- **统一契约**：engine SELECT-only 不弱化；20 项真实路由出指标卡/SQL 溯源才算 20/20。
- **数据/KB**：父库固定 514（禁混 b1bc）；KB 按 DV-04 采纳最小复用；hosts 条件使用+恢复手册；新 bundle 独立进程联调+受控切换/回退（8772 不动）。
- **边界**：不塞 Funnel/补采/HA/复杂前端/人工金标。

## 状态

planning_only=true；implementation_started=false；候选 11；默认 8/20；blocking_findings=[]。清单逐项实算后停写，交同 Flash34 核真实接口/覆盖/回退/验收完整性；root 归档演进文件后派 Pro25 实施。
