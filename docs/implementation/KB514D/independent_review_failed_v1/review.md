# KB514D 独立审阅（KB514D-review-1）——真实 RF 发布失败核验

- reviewer: `session-f52127e1-da7c-4943-83d0-507080af42eb`（actual_turn=8，flash，yijing/glm-5.3-flash 由root在案）
- producer: `session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869`（nativePro actual7，停写）
- 冻结: `KB514D_stopped_manifest.json` `1d1d9db1…d12d54` 一致；11/11 件、39/39 witnesses；grant `068ed69a…4ef4fa` MATCH；真实 root approval 工件 sha==grant 绑定（authority=root）

## 裁决

| 项 | 值 |
|---|---|
| verdict | **fail**（真实发布失败——不把『安全停住』当发布可用） |
| kb_published / real_embedding / real_retrieval | false / false / false |
| 失败点 | 首条 entry add_chunks → 服务端 JSON **code=500** → CHUNK_ADD_FAILED；1 doc/0 chunk partial |
| 行为 | fail-closed 正确：1 次调用、0 重试/0 删除/0 fixup、无第二 publish、partial 保留原地、无 current/gate/激活 |
| flags | 8/20；chat20/runtime/本地发布/全项目 false；G4 未批 |

## 独立实测（观测时点 2026-12-15T01:20:05Z）

- **GET-only**（既有有界 client 公开清单；零 POST/DELETE/PUT/retrieve/embedding）8/8 全过：
- 目标 `92dbbfeae0744c30a1b65faed1b192e6` = commerce_kb_514_commerce-kb-514-v1：**1 doc / 0 chunk**（与作者 01:13:05Z 实测一致）
- 目标唯一 doc = content-addressed `kb514_metric__expansion__m01_monthly_…_364740d7fb43.md`；其 chunk 清单实测为空
- 旧 KB commerce_m5_knowledge_v1 **28/28**、M4 m4_review_corpus_v1 **800/800** 未动；其余 dataset 计数无漂移（vs 作者 before 基线 6 datasets → after 7）
- 本地 namespace：journal 恰 1 条 publish_start；无 current/gate/promoted/releases——与作者描述一致

## 失败分类（精确）

- **code=500 是 RAGFlow 响应 JSON 信封 code 字段**（publisher `_ensure_chunk_v2`: body.code!=0 → CHUNK_ADD_FAILED）；**HTTP 状态未被产品捕获**，不得表述为『HTTP 500』（作者 failure_detail 表述正确，root_cause 段措辞不精确已记录）
- 服务端 message 未保留 → **根因未知**（作者 hypothesis_only：疑似候选正文长度/内容，未验证）；根因研究由 Pro8 只读日志另行进行

## Blocking

- **BLK-REAL-PUBLISH-FAILED**：真实 RF 发布失败：首条 entry（metric:expansion:m01_monthly_goods_revenue_delivered_brl）add_chunks 被服务端 JSON code=500 拒绝，1 doc/0 chunk partial 状态；无激活/无发布/无 embedding/无检索。
  - 证据: 审阅者独立 GET 实测（观测 01:20:05Z）：target 1 doc/0 chunk，doc 名一致，chunk 清单空; 作者冻结件 publish_result/partial_state（01:10:22Z/01:13:05Z）同一状态
  - 后果: KB 未发布：embedding/检索未发生；candidate 不能视为已上线；root 需决定修复路径（Pro8 只读日志研究 code=500 根因；如需重发布须新 grant——本 grant 单次已消耗；不得对本 dataset DELETE）。
  - 修复路径: 由 Pro8 只读定位服务端 500 根因（疑似与候选正文长度/内容相关，仅假设）→ 修复或调整 → root 另发单次发布 grant 重试。

## Non-blocking

- **NB-FAILCLOSED-CORRECT**：失败行为安全正确：单次调用、无重试/无删除/无 fixup/无网络配置变更、无第二 publish、partial 保留原地、journal 仅 publish_start、无 current/gate——冻结协议在真实故障下未降级。
- **NB-HTTP-PHRASING**：作者 root_cause_assessment 措辞『HTTP code=500』不精确：500 是 RAGFlow 响应 JSON 信封 code 字段，HTTP 状态未被产品捕获；failure_detail 本身表述正确（add_chunks 返回 code=500）。审阅报告按 JSON code 分类。
- **NB-ROOT-CAUSE-UNKNOWN**：服务端 500 的具体 message 未被保留，现有 artifacts 无法判定根因；Pro8 只读日志研究另行进行，不影响本冻结。
- **NB-G4-STILL-OPEN**：grant 明示 G4_approved=false（本 grant 不批 G4）；应用只读凭据与 managed 接线仍 open。

## 局限

- live 验证仅 GET 公开清单（datasets/documents/chunks）；未调用 retrieve/POST/DELETE/embedding；未下载 doc 内容。
- 观测时点 01:20:05Z 与作者 01:13:05Z 不同——期间状态以公开计数为准（均为 1 doc/0 chunk），计数可能随他方操作变化已在 L7 核无漂移。
- 根因研究归 Pro8（只读日志）；本审不猜测根因。
- 49 draft/KB514C 内容/47 测试/800 证据按 SHA 复用；9CSV/5391/48 未触。
- 凭据仅在既有工厂内存使用；未打印/复制/哈希任何私密文件/DSN/认证。

## Root 后续

- R1: 授权 Pro8 只读研究 add_chunks code=500 根因（保留完整服务端响应/消息）
- R2: 根因修复或隔离 fixture 试验后，另发单次发布 grant（本 grant 已消耗）；不得对本 dataset DELETE，partial 保留待 root 决定
- R3: 发布成功后另批审 embedding/检索与 reader 验收；G4/managed 接线仍待后续

## 指纹

- 本JSON（kb514d_review_v1/review.json）与本MD真实SHA均不自填；root停写后核验。真实路径→64hex见本JSON `fingerprints`（冻结11件+grant+approval工件+journal+candidate/manifest+受信源+live实测件+自有脚本/MD）。

---
fail 按事实：真实发布失败。partial 安全保留，root 保留失败后决定；本审不自行补发 chunk。