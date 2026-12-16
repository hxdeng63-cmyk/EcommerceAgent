# DV-04 复审补正文书（DV-04-review-2-corrected）

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`（reviewer 实际 **CLOSED15**），本补正 **actual_turn=16**
- 作者会话：`session-5cb03aa6-a334-4544-8668-8f3db16b5a6b`（模型故障后恢复的新会话），实际 **CLOSED6**（producer_actual_turn=6；首版复审 MD 误写「CLOSED21」系 DV-03 旧上下文回合误带入，本件更正）
- 报告：`docs/implementation/DV-04/revision8/execution_report.json`
  SHA256 `ee59ec98c39b3f6cb4fc3ef838eb27c9f87fa4bb119d4d11368b24d711bba560`
- 停写清单：`docs/implementation/runtime/DV-04_stopped_manifest_r2.json`
  SHA256 `d6c818e2a627c5d1d99a036280e913c85f0aac4b8ffda8642f7251bf2678bddd`——**224 项逐一实算 0 缺漏**
- **判定：pass（scoped：P1/P2/P3 原任务工件范围，与原 review-2 判定一致）**
- `approval_scope=original_interface_binding_and_rehearsal_deliverables`；`activation_approved=false`；`candidate_activated=false`
- 机器可读版：同目录 `DV-04-review-2-corrected.json`（严格 JSON：唯一 release_blockers 键，object_pairs_hook 复核通过；31 项 fingerprints 全实算纯 64 hex）

## 对原 review-2 的三项补正（原件 `c8fbe5f6…`/`7b0727f9…` 保留不覆盖；root 格式拒收件 `d47136ec…` 在档）

1. **顶层 release_blockers 键重复**：原 JSON 该键出现 2 次，严格解析失败、default 解析静默覆盖。本件仅用唯一键并经严格解析验证（诊断脚本与输出：`Temp/dv_review/DV-04/review2/correction/check_duplicate_keys.py`）。
2. **「CLOSED21」回合错误**：producer 实际 **CLOSED6**、reviewer 实际 **CLOSED15**、本补正 actual_turn=16——原 MD 所写 CLOSED21 为 DV-03 旧上下文回合误带入。
3. **第二处重复列表含无证旧模板文字**（「发布器联调未演练/生产 CLI 包装与 --state-dir 守卫未完成」作为 P1/P2/P3 工件缺失）——与已验证证据矛盾（CLI 生产入口已实现+15 项受控测试+受控演练 `78963c90…`；journal 共存审计；M4/KB 双绑定真实读取 `7857da63…`）。本件按证据重列：`release_blockers` 仅保留确切未闭合项，已验证实现移出；真实生产切换执行/最终 48 例列为后续集成工作。

## 结论维持：pass（scoped）

P1/P2/P3 三项工件结论**维持不变**（源码零变更，`verification_receipt.json` 逐项 hash 复核）：
- **P1** 双绑定真实读取：drill `7857da63…`（新绑定 seq=5/`5144…63f0`/index `132d8670…`、旧绑定 seq=4/`b1bc516f…`/`b80e9cc0…`、KB 口径+评论检索+SQL 行级身份 800:`b1122c09…` 双侧相等）。
- **P2** journal 兼容+故障恢复/回退：`production_mode_drill.json` `78963c90…` + 首审 C5。
- **P3** CLI+写边界/命名空间/版本/计划守卫：`dv04_cli.py` `dce9bdb8…` + 15 项受控测试。
本轮无新增范围内缺陷，无未证保留旧文字 → 维持 pass。

## release_blockers（唯一键；激活前必闭合）

1. **DV-04-RB-1（DNS，确切未闭合）**：容器侧 embedding DNS 静态 ALB hosts 依赖——Plan A 已按授权执行并被**证伪**（`plan_a_falsification.json` `d50cc77a…`：runtime `5ecbe3f2→2586adc2`、Merge `58105cd3→52651e03` 后，hosts 移除态容器原生路径→198.18.0.16 fake）；产出者未定论（rev7 已排除 mihomo dns 服务，中间层嫌疑未取证）。闭合路径（经 root hold 澄清 `93842c23…` 修正）：①中间层取证后处置（须 root 单独授权）②root 显式重划前提边界（**单独决定+独立证据，不得凭作者措辞推断豁免**）。
2. **DV-04-RB-2（生产 M4/KB 发布器 gate/journal 联调未演练）**：真实组合集成阻断——DV-01-review-3 §G 沿革+作者 still_open_before_activation 清单一致；属激活前真实集成步骤，非 P1/P2/P3 工件缺失。

## pending_post_activation_or_integration_work（后续工作，非当前工件缺失）

- 真实生产切换执行（命令/参数见 `docs/implementation/DV-04/revision4/switch_objects.md` §1；须 root 已审计划/许可）。
- 最终 48 例（精简约定集中于集成发布候选节点）。
- 生产 CLI 包装实现与 --state-dir 守卫生产目录联调（入口函数已实现并受控演练；生产目录写入属激活阶段本身）。

## author_blocker_dispositions

`DV-04-R4-BLOCK-1`（DNS 条目）→ **agree_non_blocking_for_acceptance / blocking_for_activation**：双绑定真实读取证据不依赖 embedding API（内容身份复用+回落态检索 code=0+审批者独立只读核验），故对 DV-04 scoped 验收非阻断；激活阶段若触发重嵌入/KB 重生成则必需——保持为激活前必闭合（作者置于 blocking_findings 但称不阻断：两表述均成立，结构上应列 release_blockers）。

## 非阻断发现（维持）

- 当前态独立复核：演练库 9 视图、`m4_v_review_evidence` 99,224/800/800；生产 99,441/98,673/14,494、99,224 行；KB/corpus/index 回旧绑定 seq4/seq1/seq2、gate open。
- Mihomo 补丁全局 nameserver 变更超出精确域最小范围（nameserver-policy 未尝试）——可逆、备份完备（`.dv04bak` `166cd818…`；当前 runtime 与 `.dv04bak2` 同为 `5ecbe3f2…` 实算在档），治理定稿须补评估。
- Plan A 证伪后容器原生路径仍 fake、产出者未定论；容器 A 路径现被 hosts 掩蔽，终局确认须内核重启后复核。
- 「revision2 已签模块」表述已在 rev5 更正为「冻结未签收模块」（`ff671e98…`），本报告沿用。

## 局限

- 本 pass 仅覆盖 scoped 工件范围；生产激活/DNS 持久就绪/完整 V1.0 不在授权内。
- 本轮未重跑源码零变更的 53 项回归与双绑定查询（SHA 绑定复用）；未重放任何会写库命令；实库仅只读 SELECT/SHOW/getent。
- rev3 归档 manifest `b40fd486…` 为用户给定值未复验（沿用 rev4 报告申报）。
- 写入仅 `docs/implementation/reviews/DV-04-review-2-corrected.{json,md}` 与 `Temp/dv_review/DV-04/review2/correction/**`；原 review-2 与全部历史工件未动；无写 SQL、无服务启停、无 commit、无凭据输出。

**verdict=pass（scoped），STOP WRITING，CLOSED** —— 待 root 实算指纹签收；DNS 阻断保持激活前必闭合，不得凭作者措辞推断豁免。
