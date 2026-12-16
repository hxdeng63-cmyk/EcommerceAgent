# DV-04 revision2 执行报告（定点修订）

- **producer_session**：`session-ae02baa3-0ea2-4dac-a43c-0837ffd42357`
- **actual_turn**：2（续接首轮 actual1；定点修订）
- **ready_for_review**：true；**stopped_writing**：true；**production_switch_executed**：false
- **blocking_findings**：`DV-04-R2-BLOCK-1`（真实向量检索受 embedding 端点阻断）

## 结论（对照 root 五点）

| 问题 | 结论 |
|---|---|
| 1. KB/M4 读门与检索未真实调用 | **部分闭合 + 阻断**：改用原函数直调 `m4_release.assert_*_readable` + KB load_state 三方一致判据（path-parameterized 复刻）+ 真实 RAGFlow 内容读取；**向量检索**（`CommerceKnowledge.query` / `rf.retrieve`）因 embedding 端点 `api.siliconflow.cn` 不可达而阻断，如实报告 |
| 2. publish 未比对 expected_active/plan_hash | **闭合**：`cmd_publish` 强制 `--expected-active` + `--expected-plan-hash`，写库前实查比对，缺失/漂移即拒（实测 fault 第二次 publish 被 active 漂移守卫拒绝）；plan_hash 改确定性；生产只读 preflight 实现并验证；生产写入本回合禁止 |
| 3. 空态回退非迁移回退 | **闭合**：用真实生产旧绑定完整字节作隔离旧态，old→candidate→fault/recover→rollback→old 全链通过（回退到 b1bc516f 旧已发布态，非空态）；首轮空态回退证据保留不覆盖 |
| 4. index_version 分层未实证 | **闭合**：实证行级版本契约（`m4_v_review_evidence.index_version=b80e9cc0` 内容身份 / `index_data_version=9b660bc6` corpus_version 稳定）+ RAGFlow doc 名 `m4r_rk_<review_key>.md` + `assert_index_readable` 只核 pointer 归档自证不跨核 map 表列 |
| 5. 切换对象/命令不精确 | **documented**：见 `switch_objects.md`（精确路径/对象/参数/回退命令/开门条件） |

## 关键派生值（确定性，未变）

- new corpus_version = `8c3f3c83…`；new index_version = `132d8670…`
- new corpus_manifest_sha256 = `b1104664…`；new index_manifest_sha256 = `37b4d1ec…`
- kb content_binding_sha256（复用）= `00068f18…`；doc_id_map_sha256（复用）= `a530e2b3…`

## 本轮实做 vs 复用

- **实做**：原函数直调 M4 读门（旧态/新态）；KB load_state 三方判据复刻 + `CommerceKnowledge.query` 直调（阻断记录）；真实 RAGFlow 内容读取；行级版本契约实证；旧已发布态隔离 + 全链迁移演练；`dv04_cli` 增 expected_active/plan_hash + 生产只读 preflight；新增 `dv04_read_adapter.py`。
- **复用（按 SHA）**：DV-03 已核基线；M4 800 文本/doc_id_map/RAGFlow dataset；KB 28 文档；首轮 rollback-空态 + fault/recover 证据（`DV-04_first_delivery_snapshot` 归档）；完整 48 例未跑（集中最终集成节点）。

## 阻断项（如实）

`DV-04-R2-BLOCK-1`：RAGFlow `/retrieval` 需 query embedding（SiliconFlow `BAAI/bge-m3`），端点 `https://api.siliconflow.cn/v1/embeddings` 从本环境不可达。因此「实际检索（相似度排序返回条目）」本轮无法完成；「SQL 读取」「受控测试」「版本/可读性（读门+内容读取）」已实做。不影响 M4/KB 绑定（身份公式/重派生/读门）本身。

详细见 `execution_report.json`、`switch_objects.md`、`evidence_manifest.json`。
