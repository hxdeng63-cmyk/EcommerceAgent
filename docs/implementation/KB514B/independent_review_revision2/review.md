# KB514B revision2 独立审阅（KB514B-review-2）

- reviewer: `session-f52127e1-da7c-4943-83d0-507080af42eb`（actual_turn=6，flash，yijing/glm-5.3-flash 由 root 在案）
- producer: `session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869`（nativePro actual5，CLOSED 停写）
- 冻结: r2 清单 `57da3a40…4c58f13` 一致；10/10 件、83/83 witnesses；旧源 manifest `9947d512…` 7/7 归档精确保存（root 按 7 旧源归档）；前序 15 件未变；KB514B-review-1 原审 `f5455959…` 已由 root 字节归档

## 裁决

| 项 | 值 |
|---|---|
| verdict | **pass**（前轮 BLK + root 三项追加要求全部独立实测闭合） |
| 审阅者独立检查 | 47/47 全过（pin 10 / authority 12 / approval 6 / cas 5 / 回归 4 / CLI 4）+ 作者 65 测试隔离通过 |
| flags | 8/20；chat20 未实现；runtime/本地发布/生产要求/全项目 false；app_readonly_user_created=false；real_application_profile_written=false；G4_closed=false |

## 四项闭环（全部独立实测）

1. **BLK-PIN-VERIFY-TUPLE 10/10**：产品级 verify_pin_strong 逐项比对 DW(4键)/KB(3键)/index(3键)；10 行错元组（含 manifest_sha 正确行）经 CLI 与 selector 双路径全部拒绝；no-op/None/True/partial 回调全部拒；首审 S6 攻击原样重放被拒；已存 pin_json/pin_sha256 篡改→读路径 PIN_STORE_CORRUPT（每 turn 读即验证）
2. **ROOT-LIVE-SOURCE 12/12**：load_authority 以 MC-07C 已签字节→source map→registry20→parent manifest→M4 pointer↔manifest↔binding 三互证；bundle 侧自称值（manifest 与 current 各自独立）逐项比对；自洽重算两文件自称 sha 仍拒；字节漂移逐一拒绝；过时 authority 检索前拒绝
3. **ROOT-CAS-ATOMIC 5/5**：真实跨进程（独立 OS 进程×2 + 有界屏障）：switch/rollback 竞争恰一胜另一 PIN_CAS_FAILED，history [1,2]/[1,2,3] 连续无跳无重；并发首 pin 恰一历史行；源码审计：_write_in_txn 单 BEGIN IMMEDIATE 内 CAS→seq→current+history→COMMIT（事务内 ROLLBACK+PIN_CAS_FAILED），三入口均经之；进程内 _LOCK 已移除
4. **ROOT-CANDIDATE-APPROVAL 6/6**：自称 flags+重算 hash 不构成授权——真 49 draft 副本（修 flags/pending/头格式后）无 approval → APPROVAL_MISSING 零 RF；合成 root approval（authority=root、root-approval-*、绑定 manifest/entries/chunks/binding/dw/index/源映射）过 preflight→publish→released；7 变体（authority/ID/entries/binding/dw/index/source）逐一拒绝；dataset bootstrap 由 ensure_dataset 创建（无预建 ID 循环）；真 draft 原件未改

## 信任边界（如实说明）

- verify 必须是**进程内产品代码**（CLI/应用绑定 verify_pin_strong→load_authority）；HTTP/外部输入不能注入 callback。selector 的 _consume_verify 消费返回值并与 pin 比对——『返回 pin 自身』的说谎回调仅在进程内可构造，已记录为边界而非漏洞。
- 跨进程正确性仅依赖 sqlite 写锁（进程内 _LOCK 已移除，仅文档提及）；竞争实验为受控注入，非真实断电/网络。

## 回归与复用

- 受影响回归 4/4：r2 发布→reader→query provenance 绑定、crash@entry 恢复 49 docs 无重复、rollback 单历史正确拒绝
- CLI 4/4：--help/status 零网络、候选缺失 exit2、publish 本批未授权拒绝
- 作者 65 测试隔离通过；49 draft/800/MC07C/registry20/parent/M4 按 SHA 复用；9CSV/5391/48/28 矩阵未触

## Non-blocking

- **NB-HEADER-SEAM-PRESERVED**：KB514A 49 draft 头格式桥接仍 PRESERVED（作者与审阅方一致）：本轮未改 builder/draft；未来 candidate 转换批必须重建 [commerce_kb] 头、解决 11 pending 与 ADS 重绑、经独立 Flash 审 + root approval 固定路径签发后方可 publish。
- **NB-TRUST-BOUNDARY**：selector _consume_verify 消费返回值比对可被『返回 pin 自身』的进程内说谎回调满足（T2 记录）；安全边界=verify 必须进程内产品 verify_pin_strong 绑定（CLI 已绑定；HTTP 不可注入 callback）。managed 接线批须复用同一绑定，不得自造回调。
- **NB-REAL-RF-UNTESTED**：真实 RAGFlow/embedding/检索仍未测（无 HTTP 权限）；全部为忠实 mock + 本地文件。
- **NB-G4-MANAGED-OPEN**：G4 应用只读凭据、managed 消费者接线（conversation/adapter/specialists/router 未改）仍 open；app_readonly_user_created=false、real_application_profile_written=false、G4_closed=false。
- **NB-DRAFT-UNPUBLISHED**：原 49 draft 未发布、原件 flag 未改；CLI publish 本批禁用（未授权拒绝）。

## 局限

- CAS 跨进程竞争为受控注入实验（子进程+屏障文件），非真实断电/网络故障；mock 中断不冒充真实故障。
- approval artifact 为审阅者合成（明确标注 synthetic），真实 root 签发程序与固定路径属 root 权限；本批不签发任何真实 approval。
- 800/49 draft/MC07C/registry20/parent/M4 等事实按 SHA 复用未重跑；9CSV/5391/48/旧大矩阵未触。
- author 65 测试覆盖其声明面；审阅者 47 项独立检查针对三类修复与关键反例，非全量等价重放。
- provider/model 身份由 root 在案提供（非自证）。

## Root 后续

- R1: root 按 r2 修复签发 BLK 闭合确认；后续 managed 接线批须复用进程内 verify_pin_strong 绑定
- R2: candidate 转换批（头格式重建+11 pending+ADS 重绑+独立审批件）后方可进入真实发布批（G4/G5 门）
- R3: 默认chat20(8/20)、六类覆盖、真实检索验收仍待后续批与 root 授权

## 指纹

- 本JSON（kb514b_review_r2/review.json）与本MD真实SHA均不自填；root停写后核验。全部真实路径→64hex见本JSON `fingerprints`（r2冻结10件+scope/report/旧源manifest/root rejection/前审peer SHA+draft 5件+受信源+自有脚本/聚合/本MD）。

---
pass 仅签：本轮组件修复与协议实现按实测闭合。真实RF/embedding/发布、G4凭据、managed接线、candidate转换批、默认chat20(8/20)仍待后续批与root授权。