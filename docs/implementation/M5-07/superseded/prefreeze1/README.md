# M5-07 grader_v1（正式判分绑定层）

状态：**已封存待 root 机械核验**（非成绩/非审批/不含任何逐例实际结论）。核验入口：
`evaluation/commerce/bindings/grader_v1/validate_grader.py`（exit 0=全过）。

## 本目录文件

| 文件 | 说明 |
|---|---|
| `binding.json` | 40 项字段与状态判据映射 v1：U1/U2/U3/U5/U6 落实、比较规则、逐例策略（先于得分冻结）、fault 期望码 |
| `grader.py` | 正式判分器：读 run bundle → 逐例四维机械核对 → 汇总（≥22/24、硬阻断） |
| `validate_grader.py` | 机械校验器（A-E 组：映射完整性/证据覆盖/pin 一致/manifest 全量 SHA/自测可导入） |
| `column_probe.py` | 冻结前列形状探针（12 intent 真实引擎列；只读 LIMIT≤2） |
| `column_shapes_evidence.json` | 探针证据（2026-12-05T16:12:27Z；含 row0 形状锚；不可重写） |
| `resolution.json` | api_v1 binding 遗留 pending 面（harness/grader/U1-U6）的落实记录 |
| `harness_resolution.json` | 8 个故障/边界案例的冻结问句、flavor/护栏、生命周期编排 |
| `freeze_manifest.json` | 首回合封存 manifest（全层 SHA/bytes；无自指） |
| `freeze_manifest_gen.py` | manifest 生成器（已生成后不可覆盖） |

## 判分器用法（正式运行轮）

```powershell
# runner 产出证据束后：
.venv\Scripts\python.exe -X utf8 evaluation/commerce/bindings/grader_v1/grader.py --run-dir output/commerce/formalrun40/<run_id>
#  → <run_dir>/grader_verdicts.json（逐例四维+汇总；exit 0）
```

run bundle 契约：`<run_dir>/run_manifest.json`（cases/harness/instances/shared_evidence）+
`artifacts/<case_id>/<artifact_id>` 产物副本。manifest 内 artifacts 条目记
`{sha256, bytes, path}`（绝对或相对 run_dir 路径；判分器逐一复算 SHA）。

## 关键冻结决策（详见 binding.json）

1. **U3 先于得分冻结**：complete_verified 不自动正确；L-12（冻结零月）partial 为正确候选；
   L-02..L-11 partial 诚实但不计分子；错误成功报告一例即硬阻断（R10）。
2. **cohort 面差异**（`cohort_surface_divergence_finding`）：L-01/L-10 的 pinned refs
   （C01 全部源订单 / C08 delivered_valid 并集）与已批 02-06 报告面（m13 合格 split）不可通约，
   判 **不可判分**（不计分子、非硬阻断），须 root 在正式运行前裁决。
   L-02..L-09/L-11 用**同一冻结 oracle 记录**的 m13 split 字段作报告面断言集（零数值发明）。
3. **列形状**：12 intent 全部以真实引擎探针证据冻结；首轮逐例复核，漂移=mapping_broken 不计分子。
4. **期望独立性**：全部期望值来自冻结 oracle 文件（运行时核 SHA）；判分器绝不调用被测
   facade/SQL/检索生成期望。

## 已知边界（如实）

- 判分器覆盖 API 产物面（task DTO/events/artifacts）；UI 链（浏览器两链/刷新恢复/下载联验）
  为正式运行观测活动，不在判分器职责内。
- F-03 辅面（logistics 三方快照）为 guard 级证据（真实 `_require_same_snapshots` + 副本漂移对），
  端到端主面=monthly `execute_approved` VersionDrift（经 connect 包装在 SQL 窗口改副本 pointer）。
