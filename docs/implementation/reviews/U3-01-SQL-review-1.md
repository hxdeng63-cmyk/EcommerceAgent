# U3-01 SQL 专项补审（U3-01-SQL-review-1）

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`，实际回合 **3**（与 root 绑定一致）
- 专项作者：`session-417bdda1-37df-4c0c-a0fb-7da141c99185`，actual_closed_turn **3**；核心报告 actual_turn **2**（未混淆）
- 范围：**仅 SQL 订正追加（sql_corrective_addendum_only）**；不推翻/替代旧功能审批
- **判定：pass（无阻断项）**。机器可读版见同目录 `U3-01-SQL-review-1.json`。

## 实际动作与结果

1. **旧审批 45 指纹复核**：逐一重算旧 `U3-01-review-1` 全部 45 个指纹——45/45 一致；原 `execution_report.json` 仍为 `205b5bc5…`，6 个演进源、旧探针（`check_known_risks.py` `532dad3f…`）、真实 HTTP/page 原件、4 份 report 均未改动。
2. **root 专项绑定核对**：旧审批 `bd36d26f…`、追加 `24e871d0…`、新停写清单 `7463901c…` 均相符；新清单内 25 个文件（新脚本、追加、3 个 attempt result、8 个 replay.json）逐一重算一致。
3. **订正语义审读**：追加准确区分四类值——`sql_template_sha256`（模板原文 `46744fa4…`）、`executed_statement_sha256`（现在回放实际发送语句 SHA）、`original_report_sql_token`（report 内既存 token：June `5114eb39…`、July `88d92a7d…`）、`wrong_outer_double_hash`（原 e2e 对 token 再哈希：`de8795b7…`/`def78537…`）。原报告 A2/A3、`evidence_manifest`、`page/api.result` 内 `task_evidence.sql[].sha256` 确为 hash-of-hash，订正指向正确；v1 原件不改、不宣称回放；全文未宣称恢复原始 SQL 字节（`present_readonly_replay_not_original_bytes`）。
4. **新脚本审计**（`evaluation/unified/u3_01_sql_evidence.py` `057bd44d…`）：无 mock（生产 `MonthlyAnalyzer.answer`→`execute_approved` 真实 mysql.connector）；连接代理只记录实际发送语句并原样透传，password 键过滤、user 仅记 sha256 前 12 位；语句为受控 SELECT+LIMIT（guard Select）；仅写传入独立新目录（`exist_ok=False`）；失败照存；不启停服务、不发模型请求。
5. **独立真实 Doris 回放**（新目录 `Temp/u3_review/U3-01/sql_independent/attempt1`）：
   - June（ct_a9f836…）：`WHERE o.ym = '2018-06'`，token/exec/values 全 true；返回 `856077.86000000 / 6099 / 140.3636432202` 与原 report 全等（report sha `0ccc368b…`）。
   - July（ct_cd10c1…）：`WHERE o.ym = '2018-07'`，全 true；返回 `867953.46000000 / 6159 / 140.9244130540` 全等（report sha `eeea3022…`）。
   - 目标确为 Doris 只读 app 账户 127.0.0.1:9030；版本快照 before==after；`model_invoked=false`。
6. **指纹语义不混淆**：token 一致性由双重证明（渲染文本 SHA == report token，且连接代理捕获语句 SHA == token），非把指针一致当 SQL 文本一致。
7. **源绑定与回合**：追加声明 6 个源 + d07 registry + 新脚本 SHA 全部重算相符；attempt1/attempt2 失败原件保留（目录键未注册 / 相对路径错，均属回放接线问题）；`actual_turn=3` 与 root 绑定一致。

## 局限

- 回放为现在时只读重查：生产期实际发送语句文本未保存，token 相等依据同一源码路径下重建语句哈希相等（追加已如实声明）。
- 仅覆盖 month_overview 链三个任务；B1（late_rate_month）与 v1 运行未回放，不外推。
- 本专项不替代功能审批；不改写旧审批/作者已存证文件/root 台账。

## 收尾

- 写入仅 `docs/implementation/reviews/U3-01-SQL-review-1.{json,md}` 与 `Temp/u3_review/U3-01/sql_independent/**`；复跑用全新 attempt1 目录，未写回作者已存证目录。
- 未起停服务、未改权限/provider、无数据库写操作、未读取凭据明文。
- **verdict=pass，STOP WRITING，CLOSED**。待 root 同时核验旧功能审批与本专项审批后放行下一项。
