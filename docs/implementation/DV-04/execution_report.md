# DV-04 执行报告（恢复任务 · 原生 DSH-pro）

- **producer_session**：`session-ae02baa3-0ea2-4dac-a43c-0837ffd42357`
- **actual_turn**：1（本会话为 DV-04 恢复任务的首个实际执行回合；不沿用旧台账 author actual22）
- **ready_for_review**：true；**stopped_writing**：true；**blocking_findings**：[]；**production_switch_executed**：false

## 结论

三个正式切换前提已闭合（隔离演练 + 真实联调），本阶段**不执行实际生产切换**。

| 前提 | 状态 | 一句话 |
|---|---|---|
| P1 M4 corpus/index/KB 发布器绑定 | ✅ closed | 身份公式实算自证；派生新 corpus_version/index_version/binding_sha256（内容复用 + identity.d6 重派生），闭合「仅改 d6 保留旧 identity」公式矛盾 |
| P2 D06 journal 兼容 | ✅ closed | read_release_state / snapshot_versions / M4-KB 读门在隔离状态目录（同文件名同结构）正确识别 released/rolled_back，拒绝半切换/混版本/ABA |
| P3 可执行命令入口 + 目标/路径守卫 | ✅ closed | dv04_cli 提供 preflight/status/publish/recover/rollback/setup；默认只读、写入需 --execute；目标/活动版本/计划hash/文件范围/命名空间逐项校验 |

## 关键派生值（确定性）

| 项 | 值 |
|---|---|
| 新 corpus_version | `8c3f3c83575ddcf564a4cc30dd2f25f252aa71eee02b10daab1b3e2fd1b47f0f` |
| 新 index_version | `132d86707257e31cb2df5a08eb5a3dc39eae1a6c594ed8f059baddbdd0338214` |
| 新 corpus_manifest_sha256 | `b11046644f34533b8dbfea6893da6a2dcf541251443e0441a4e8fc196f5777f5` |
| 新 index_manifest_sha256 | `37b4d1ecd1d6e54675aab8be9c0b0974663870a43984657a9862cb5d2c45e72e` |
| KB content_binding_sha256（复用不变） | `00068f186220a956447f881b95673ed8975c7eeb5509e01fec2d91517542af88` |
| doc_id_map_sha256（复用不变） | `a530e2b35848a4feffd2683905ae0739780dfd7813d77be970701063d96a6089` |

注：`binding_sha256`/`kb_manifest_sha256` 因 `bound_at`/`published_at`/`index_pointer.released_at` 时间戳随切换时刻计算（非确定性）；演练实例 binding_sha256=`5e9c827a…`。

## 完整组合演练（真实 Doris + RAGFlow 只读）

`旧态可读 → 门关 → 发布新绑定 → 读门协议+八指标/评论检索/KB 口径 → 中途故障与重启恢复 → 回退并验证旧态`

1. setup：建 `commerce_dw_dv04_rehearsal` + 9 视图（指向旧 active）
2. preflight：目标/版本/计划hash/文件范围全过（writes=none）
3. F1 publish → released（epoch=1，verify_ok、metrics_equal）
4. 读门：read_release_state blocked=false；doris snapshot_versions ok；m4 corpus/index readable；kb readable；评论检索 800；8 指标全等；RAGFlow KB 28/28 + M4 800/800
5. F3 rollback → rolled_back（pointer 删除，无旧 active）
6. F2a 故障注入 → fail_closed（gate=closed，journal=switching，半切换）
7. F2b recover → released_via_recover（epoch=2，verify_ok）
8. F3b rollback → rolled_back（pointer=null，旧态）

## 复用 vs 本轮实做

- **复用（按 SHA 引用）**：DV-03 revision2 已核（分类器 AST、诊断别名、DDL 守卫、80 项回归）；M4 800 文本/ID 映射；KB 28 文档；DV-02 候选 23 表；完整 48 例未跑（集中到集成发布候选节点）。
- **本轮实做**：身份公式实算自证；派生重绑定；新建隔离演练库+9 视图；真实发布/故障/恢复/回退演练；读门全链实测；8 指标/评论/KB 实际检索；新增 dv04_binding.py + dv04_cli.py + 演进 release_ext.py（首发回退 pointer 删除修复）；38 项测试全绿。

## 源码变更

- 新增：`etl/dwd_rep_d04/dv04_binding.py`、`etl/dwd_rep_d04/dv04_cli.py`、`tests/etl/test_dv04_binding.py`
- 演进（授权两文件）：`etl/dwd_rep_d04/release_ext.py`、`tests/etl/test_dv03_release_ext.py`（旧字节已归档）
- 其它已签源码/SQL/报告：未改

## 待激活对象清单 + 未决阻断

- 待激活对象清单：见 `docs/implementation/DV-04/evidence_manifest.json`（生产将变更的 6 注册表 + M4 corpus/index/KB 状态 + 归档 manifest/binding + 9 视图定义）。
- 未决阻断：无（三个前提已闭合）。生产切换须待同一 Flash 独立审批 + root 签收后执行。
- 非阻断备注：`m4_review_index_map.index_version` 列仍为内容身份 b80e9cc0…（复用），与派生 index_pointer.index_version=132d8670…（发布身份）分层不同；读门以 pointer 为准，生产切换阶段决策是否同步该列。

详细绑定图见 `docs/implementation/DV-04/material_binding_map.md`。
