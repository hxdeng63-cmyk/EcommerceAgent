# KB514B 独立审阅（KB514B-review-1）

- reviewer: `session-f52127e1-da7c-4943-83d0-507080af42eb`（actual_turn=5，native_tier=flash，provider/model=yijing/glm-5.3-flash 由root在案）
- producer: `session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869`（nativePro actual4，CLOSED 停写）
- 冻结: `KB514B_stopped_manifest.json` `07d835c8…ca4c5` 一致；10/10 件、65/65 witnesses、KB514A 前 15 件、旧 live-slot/645/M4 release 全部逐字节未变；49 draft/800/旧套件按 SHA 复用未重跑

## 裁决

| 项 | 值 |
|---|---|
| verdict | **fail**（单点：BLK-PIN-VERIFY-TUPLE） |
| 其余组件 | reader 19/19、flow 13/13、selector 15/16、CLI 5/5、作者测试 51/51 全过 |
| flags | 8/20；chat20 未实现；runtime/本地发布/生产要求/全项目 全 false |

## Blocking（与 verdict 一致）

- **BLK-PIN-VERIFY-TUPLE**：pin_kb514 的 verify 未满足 root 明确要求『检查传入 pin 与真正 reader 已验证 DW/KB/index tuple 逐项相符；不能任意成功回调就接受错库/错DV/错dataset』。实证：CLI _verify_kb514 仅比对 pin.kb.manifest_sha256==磁盘 manifest；构造 manifest_sha 正确但 index.dataset_id='ds-wrong' 且 dw.db='commerce_dw_WRONG' 的 pin → verify 放行（o/selector_result.json S6 wrong_index_and_dw_accepted_by_cli_verify=true）。selector 层仅校验 verify 为 callable，任意 no-op 回调即可通过首 pin/switch/rollback 门。
  - 实证: services/knowledge_bundle_selector.py pin_kb514/switch/rollback verify 调用点（verify 返回值被忽略）; scripts/knowledge/kb514_publish.py _verify_kb514 仅 manifest_sha256 比对
  - 后果: 错库/错DV/错dataset 的 pin 可被持久化并在会话 provenance 显示错误身份；当前无 managed 消费者接线（G 门未开），无运行时数据破坏，但该门是后续接线的前置正确性条件，不修复不得接线。
  - 最小修复: 精确小修 _verify_kb514：load_bundle 后逐项比对 pointer.dataset_id/index_reference(index_version,corpus_version,dataset_id) 与 registry20 已签 dw 常量（审阅方已用同形 strong_verify 实证可行性，selector 15/16 中的 15 项全过）；selector 可选：verify 返回值并入比对。

## 通过面（实测摘要）

- **RF 公开面准确性**：ragflow_sdk retrieve 关键字签名 + Chunk 字段与 SDK 源码逐项核对；transport get/post/POST /retrieval 同形；mock 未发明假接口
- **reader**：全链校验 + 查询期头/体/版本/绑定逐 chunk 核验；跨dataset/伪头/漂移/版本错→FAILCLOSED；网络失败非空成功；空类型=本地空零请求；查询中漂移丢弃结果
- **publisher**：真 49 draft 零 HTTP 前拒绝（11 pending）；0 delete；作用域=自有 dataset（请求路径级证明，非计数）；旧 28/800 文档集合逐项不变；republish already_current 增量仅 GET；未知结局回读确证；FOREIGN_CHUNK 拒绝不删
- **flow**：crash@start/entry/remote_done/gate_closed/current ×新实例恢复全部成功；49 docs 无重复、seq 不跳号、gate 无半开；rollback CAS/ABA/目标非法/历史字节漂移拒绝；回滚后 reader 定位历史 manifest+body
- **selector**：legacy 零记录快照逐字段精确（b1bc/seq4/6fc93719/b80e9cc0）、缺 truth 拒绝；并发首 pin 恰一胜者；已 pin 忽略 requested；在途快照不可变；非法 convID 零副作用；draft 不可 pin；CAS/reason 必须；存储与 unified_turns 并存
- **CLI**：--help/status 零网络；候选缺失 exit2；发布未授权拒绝（本批）
- **作者测试**：51/51 OK（TEMP 重定向至审阅者 f/ 短目录，复制隔离；live 会话库未开；未运行写冻结 E 的探针）

## Non-blocking

- **NB-HEADER-SEAM**：KB514A 冻结 draft 的 chunks.json 头行为无标签『entry_id: …』式（旧构建器格式），而 KB514B publisher/reader 按签收计划要求『[commerce_kb] k=v』头——审阅者构造的获批 candidate（真draft内容）在 CHUNK_VERIFY_FAILED 被正确拒绝（fail-closed 行为正确），但意味着真实内容进入发布前必须一次头格式重建/适配（现无该桥接代码）。作者报告未披露此缝。 draft 本就 publish_ready=false + 11 pending，属后续发布批的必做项；新组件拒绝行为正确。
- **NB-MOCK-SCOPE**：全部发布/检索验证基于忠实内存 mock（对照真实 SDK/transport 公开面逐项核对）；真实 RAGFlow 网络未连通、真实 embedding/检索未测（本批无权限），mock 中断不冒充真实网络/断电。 
- **NB-CREDENTIAL-G4**：本轮零真实 SQL/HTTP；G4 应用只读凭据与 managed 会话接线仍未闭门。 
- **NB-DRAFT-UNPUBLISHED**：原 49 draft 复制件按协议走 preflight/publish 流程（拒绝为正确行为）；原件 publish_ready=false 未改；发布仍需后续批 + root 授权。 

## 局限

- 本批为组件级验证：无真实 HTTP/embedding/发布；reader/publisher/selector/CLI 的正确性在注入 mock + 审阅者本地 release 文件上证明。
- selector 存储验证在自有 sqlite 副本（conversations_root 指向审阅者目录）；未打开 live 会话库，无 SHM/WAL 写。
- pin-verify 的『任意回调』风险由调用方绑定真实 reader 链缓解，selector 自身不改；已列为 blocking 待精确修复。
- 49 draft/800 证据/旧数值全部按 SHA 复用，未重跑；9CSV/5391 M19 行集未触。
- reviewer 第一轮独立断言中的键名/形状错误已在迭代中修正；最终 54 项独立检查全部可复现（脚本与聚合结果在 fingerprints）。

## Root 后续

- R1: 精确修复 _verify_kb514（逐项 DW/KB/index 比对；可选 selector 侧并入 verify 返回值）→ 复审仅需重跑审阅者 selector+probe 脚本
- R2: 后续发布批前：为 49 draft 建立 [commerce_kb] 头格式桥接（重建 chunks 或适配器），并解决 11 pending + ADS 重绑
- R3: G4 应用只读凭据、真实 RAGFlow/embedding/检索验收、managed 接线（G3）与恢复演练仍待后续批 + root 授权

## 指纹

- 本JSON（kb514b_review_v1/review.json）与本MD真实SHA均不自填；root停写后核验。全部真实路径→64hex见本JSON `fingerprints`（冻结10件+scope/report+采纳件+draft原件+transport+自有脚本/聚合结果/本MD）。

---
fail 为单点精确判定（pin-verify 元组缺口），修复范围小且已由审阅者对照实现证明可行；其余组件/流程全部实测通过。不批准默认chat20、KB发布、运行时兼容、本地发布或完整V1。