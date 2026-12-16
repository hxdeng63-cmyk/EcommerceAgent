# DV-04 定点复审（DV-04-review-2，scoped acceptance）

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`，实际回合 **15**（公开边界采样佐证）
- 作者会话：`session-5cb03aa6-a334-4544-8668-8f3db16b5a6b`（模型故障后恢复的新会话），实际停写回合按 root 绑定 CLOSED **21**（报告 actual_turn=6 为新会话内部回合计，以 root 为准）
- 报告：`docs/implementation/DV-04/revision8/execution_report.json`
  SHA256 `ee59ec98c39b3f6cb4fc3ef838eb27c9f87fa4bb119d4d11368b24d711bba560`
- 停写清单：`docs/implementation/runtime/DV-04_stopped_manifest_r2.json`
  SHA256 `d6c818e2a627c5d1d99a036280e913c85f0aac4b8ffda8642f7251bf2678bddd`——**224 项逐一实算 0 缺漏**
- **判定：pass（scoped：P1/P2/P3 原任务工件范围）**。`approval_scope=original_interface_binding_and_rehearsal_deliverables`、`activation_approved=false`、`candidate_activated=false`。首审 fail（`74e02424…`）与 root 拒收原件完整保留，本 scoped pass 不改写其结论。机器可读版见同目录 `DV-04-review-2.json`。

## 一、范围与保留核验

- root 边界文件（`DV-04_scoped_acceptance_boundary.json` `6234ec5f…`）：P1/P2/P3 为 pass 范围；生产激活/DNS 韧性/完整 V1.0 不在范围；`activation_authorized=false`。
- **root hold 澄清（`93842c23…`）已核并采纳**：**无静态 ALB hosts 豁免**——作者 release_blockers[0].candidate_resolution_paths ②「boundary 预留裁量」为无效推断；DNS 阻断保持激活前必闭合；scoped pass 不授予激活或豁免。
- 保留核验：首审 review-1（`74e02424…`）与 root 拒收件在档；首审 53/53 回归 log（`18dc12df…`）、双绑定 drill（`7857da63…`）、我首审独立当前态（`8f0cd1fd…`）SHA 不变；199 项首版冻结件保持；rev1–rev7 停写归档在档。

## 二、BLOCK-1（诊断别名）与 BLOCK-2（已签表述）复核

- 首审两阻断（DNS 前提B 表述 + 「revision2 已签」）处置：rev5 已将 3 处「已签」更正为「冻结未签收模块（SHA `ff671e98…` 冻结+独立核验）」——本报告沿用更正口径，`dv04_read_adapter.py` 当前 SHA 实算相符。
- DNS 前提B：Plan A 已按授权执行并被**证伪**（见下），阻断转入 release_blockers（激活前必闭合），不在 scoped pass 内。

## 三、Plan A 执行与证伪核验（本回合真实动作）

- `plan_a.py/plan_a_patch.json`：fake-ip-filter/nameserver-policy 追加 `+.api.siliconflow.cn`（runtime `5ecbe3f2…→2586adc2…`、Merge `58105cd3…→52651e03…`，备份 `.dv04bak2`）；pyyaml 校验通过；单次 PUT 热加载 204；**mihomo PID 53580 全程未变（实查当前进程相符）**。
- **证伪**：host sanity pass（定向 198.18.0.2：api→真实公网、baidu→fake、子域探针 NXDOMAIN）；移除 ALB hosts 后容器原生路径→**198.18.0.16 fake**——filter 形态假说被证伪；es01→172.24.0.2 正常。
- **回滚已执行**：两配置恢复原字节（本轮实算 runtime=`5ecbe3f2…`、Merge=`58105cd3…` 相符）+热加载 204；ALB hosts 回落重应用；回落态真实检索全绿（`verify_final_retrieval.json`：M4 3 chunks assert_pass、KB seq4/`b1bc516f…` provenance assert_pass）。

## 四、事故与重启记录核验

- **rev5 resolv 事故**：容器 resolv→198.18.0.2 致内部服务名解析失效约 90 秒、4 次只读 /retrieval ES EOF；**其它请求影响未确证（如实保留，不称全程无影响）**；无数据变异（dataset 800/800、KB 28 不变）；根因=作者操作；已原生化恢复。
- **rev6 单次授权内核重启**：POST /restart 原生入口、**PID 4456→53580**（本轮实查当前 PID=53580 相符）、2 秒恢复；对劫持路径现象无效——**确已重启，不称从未重启**。
- rev6「版本级缺陷需升级」已在 rev7 撤回（v1.19.15 源码 21 官方源在案）；真实未定论点=中间层产出者。

## 五、当前态独立只读复核

演练库 `commerce_dw_dv04_rehearsal` 9 视图 + `m4_v_review_evidence` 99,224/800/800；生产 `m4_v_order_scope` 99,441/98,673/14,494、99,224 行；KB manifest data_version=旧绑定 `b1bc516f…`；corpus/index pointer seq1/seq2 released（d6=active）；KB gate open seq4；容器 hosts ALB 条目在位、A 路径由 hosts 应答（native 路径 fake 为证伪结论，hosts 移除态下成立）。

## 六、释放阻断（release_blockers，激活前必闭合）

1. **DV-04-RB-1**：容器侧 embedding DNS 静态 ALB hosts 依赖——Plan A 证伪后产出者未定论（中间层嫌疑）；闭合=中间层取证（须 root 单独授权）或 root 显式重划边界（单独决定+独立证据）；**无静态 ALB 豁免**。
2. **DV-04-RB-2**：生产 M4/KB 发布器 gate/journal 联调未演练。
3. **DV-04-RB-3**：生产 D06 journal 兼容实测 / 生产 CLI 包装与 --state-dir 守卫 / 完整 48 例未完成。

## 局限

- 本 pass 仅覆盖 scoped 工件范围；生产激活不在授权内；未重跑源码零变更的 53 项回归与双绑定查询（SHA 绑定复用）；未重放任何会写库命令；实库仅只读 SELECT/SHOW/getent。
- rev3 归档 manifest `b40fd486…` 为用户给定值未复验（报告同申）。
- 写入仅 `docs/implementation/reviews/DV-04-review-2.{json,md}` 与 `Temp/dv_review/DV-04/review2/**`；无凭据输出；不执行热加载/配置恢复/重启/缓存清除。

**verdict=pass（scoped），STOP WRITING，CLOSED** —— 待 root 实算指纹签收；DNS 阻断保持激活前必闭合，不得凭作者措辞推断豁免。
