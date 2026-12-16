# KB514C 独立审阅（KB514C-review-1）

- reviewer: `session-f52127e1-da7c-4943-83d0-507080af42eb`（actual_turn=7，flash，yijing/glm-5.3-flash 由root在案）
- producer: `session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869`（nativePro actual6，CLOSED 停写）
- 冻结: `KB514C_stopped_manifest.json` `8fc7c20e…da3e18` 一致；12/12 件、25/25 witnesses；前次 publisher/test 旧源归档 2/2；reader/selector/CLI/provider/builder/49 draft 按 SHA 未变；前轮 47 检查+65 测试+800 实测按同 SHA 复用

## 裁决

| 项 | 值 |
|---|---|
| verdict | **pass**（offline candidate + 两项 publisher 修复） |
| candidate_ready | true（53 条离线候选事实） |
| kb_published | false（真实 RF 发布未执行） |
| flags | chat20 未实现(8/20)；runtime/本地发布/全项目 false |

## Candidate 内容审计 19/19（逐项独立实测）

- 计数取自实际条目集合：**53 = 21 metric + 27 schema + 5 method**，ID 全唯一；manifest 自洽（entries/chunks 规范 sha）
- **旧 28 逐 ID**：3 LEGACY_ONLY 留旧（candidate 缺席）；14 REGENERATE 全部真实去向（5 旧 ADS/DWS→legacy_d07_endpoint_mapping 诚实退役+替代（query_core8×5+真实表名，无伪造物理表）；3 m4 视图→cand514 条目；3 条按现行实现重生：readiness（pointer/binding sha+800 事实）、kb_scope_and_limits（registry20 签收/8-20/fail-closed 边界）、query_catalog_boundary（合法 group/旧 12 键目录取代））——**无删除 pending/无重命名消失**
- **11 REUSE vs 3 byte-reuse 区分明确**：3 method 正文逐字节复用（LF-join sha 相等）；7 metric 由新 doc 取代（正文为新文本，非 literal 复用）；ads_v_sales_overview（signed REUSE）→ RETIRED 处置诚实记录
- **20 指标**：code 与已签 registry20 一致唯一；M07=取消率；schema 23 表+3 视图列集真实
- **chunk 头**：53/53 统一 `[commerce_kb] k=v` 可解析；body sha==entry sha；无 secret；旧 dataset 名未冒充新版；provenance 引用字节实存匹配 + 记录 49 draft 输入 SHA

## Publisher 两项修复 11/11

- **A bootstrap**：dataset_id=None/released=false/publish_ready=true + approval → ensure_dataset 真实创建唯一名 → 实际 ID 绑定 promoted manifest+current（released=true/gate open）→ reader 53 entries → strong pin 通过
- **B 错显式 ID 写前拒**：CANDIDATE_DATASET_ID_MISMATCH，零 doc/chunk POST；candidate 自称 released=true → CANDIDATE_ALREADY_RELEASED；无 approval → APPROVAL_MISSING 零 RF；同名复用不重复
- **协议不降级**：authority 字节漂移拒绝、rollback CAS 守卫完好（r3 代码实测）

## 测试

- 作者 47/47 OK（finalizer 14 + publisher 33；TEMP 重定向审阅者 f/；未开 live db）

## Non-blocking

- **NB-NOT-PUBLISHED**：candidate_ready=true 按 offline 事实（53 条已审+内容自洽+发布协议就绪）；kb_published=false——真实 RF 发布需 root approval 签发 + G4 凭据 + 授权批。
- **NB-ADS-RETIRED-DOC**：ads_v_sales_overview（signed=REUSE_EXACT）以 RETIRED_ENDPOINT_MAPPING_DOC 处置并指向替代 mapping 文档——正文未复用（其视图在 514 不存在），处置诚实；root 若期望保留原文可另批归档。
- **NB-SIX-TYPES-OPEN**：六类知识覆盖/评论扩容/真实检索/G4/managed 接线仍 open；本 candidate 按 metric/schema/method 三真实类型报告。
- **NB-APPROVAL-SYNTHETIC**：流程验证中的 approval 均为审阅者/作者合成件（明确 synthetic），真实 approval 只能 root 签发于固定路径；本轮未写真实 approvals/。

## 局限

- 全部为 mock + 本地文件验证；无真实 HTTP/embedding/发布；mock 中断不冒充真实故障。
- candidate 计数与去向基于本轮实测条目集合；报告数字未盲信（逐项复核一致）。
- reader/selector/CLI/provider/builder/49 draft 按 SHA 复用前轮签收结论，本轮未重审。
- provider/model 身份由 root 在案提供（非自证）。

## Root 后续

- R1: root 签发真实 approval（固定路径）+ 发布授权批（真实 RF publish → G4 凭据面 → 检索验收）
- R2: managed 会话接线批（conversation/adapter/specialists 绑定 verify_pin_strong）
- R3: 默认chat20(8/20)、六类覆盖、评论扩容仍待后续批

## 指纹

- 本JSON（kb514c_review_v1/review.json）与本MD真实SHA均不自填；root停写后核验。全部真实路径→64hex见本JSON `fingerprints`（冻结12件+scope/report/source_before+关键未变组件+draft/candidate关键件+受信源+自有脚本/聚合/本MD）。

---
pass 仅签：offline candidate 事实与两项 publisher 修复。真实发布需 root approval 签发+发布授权批；不批准运行时兼容/默认chat20/完整V1。