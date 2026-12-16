# MC-06A 首审收尾（MC-06A-review-1）— verdict **fail**

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`（CLOSED26 保留）；探针实际回合 **27**，收尾文书 **actual_turn=28**
- 作者会话：`session-5cb03aa6-a334-4544-8668-8f3db16b5a6b`，**producer_actual_turn=18**
- 报告：`docs/implementation/MC-06A/revision2/execution_report.json`
  SHA256 `1105edf08554df73c59ab2481af4a9ae45b0438f10d4e40371db35565859261a`
- 停写清单：`docs/implementation/runtime/MC-06A_stopped_manifest_r2.json`
  SHA256 `f8d06c3f09b4bc720973fbd76d5c31452edc11fdedc54f24df83c99b074d3fcf`——**62 项逐项实算：60 项现字节相符；2 份 mock fixture 变更如实单列（62 冻结不可整体采纳为未变）**
- `m19_implemented=false`、`m19_ddl_executed=false`、`database_write_grant_issued=false`、`local_default_metric_coverage=8/20`、`local_release_approved=false`、`production_deployment_required=false` 不变。机器可读版：同目录 `MC-06A-review-1.json`（actual28 生成脚本 `gen_review_json_r28.py`，actual27 草稿 `gen_review_json.py` 保留；严格唯一键，41 项指纹值全实算纯 64 hex）。

## 一、如实更正（actual27 遗留）

1. **E1 类缺陷（我方）**：actual27 独立脚本 local `calls` 未赋给 `out.calls`（结果缺原始返回）——本收尾不编造找回；按 root 要求以现有足够证据完成 fail 文书。
2. **probe 误用分列**：首版 grant 探针字段不齐被拒=**probe 误用**，不构成产品授权测试通过；R1 FakeDb 得 rc5 非 READY、R3 换目录 bypass=false——『成功制造 READY 后换目录』**未复现**，BLOCK-2 的 READY 绑定缺口为**实码结构确认**（L503/L518），与未复现行为分列。
3. **sql_sha256**：我方逐条重算 3/3 相符（R5）——当前证据支持『已逐条校验』，非仅自报。

## 二、阻断（3 项）

### MC-06A-BLOCK-1：PREPARE/COMMITTED/NONE 下 CREATE/INSERT 盲重放（root 疑点坐实）
probe_round2 R4 实证：合法 grant + FakeDb prior=**PREPARE** → `create_replayed=true`/`insert_replayed=true`。代码仅 prior==VISIBLE 跳过 INSERT；最终 NOT_READY fail-closed、无数据损坏，但违背『先观测后写』。
**修复**：prior∈{PREPARE,COMMITTED,UNKNOWN_FORMAT} 仅观测/等待或显式 `--confirm-replay` 后才重放；仅 NONE/ABORTED/CANCELLED 自动重放；补零写语句负向单测。

### MC-06A-BLOCK-2：READY 仅绑定 args.journal_dir；grant 未绑定不可变输出路径/持久 run 状态
实码 L503/L518：READY 查表仅用 `args.journal_dir`——同 run/plan/grant 换新目录即绕过不可变检查（可重复发布 READY manifest；数据因 prior=VISIBLE 跳过 INSERT 不损坏）；恢复 READY 分支未完整核状态/rowset/版本。
**修复**：执行 grant 增列并校验固定 authoritative journal/输出目录；READY 恢复须完整核事务状态+rowset hash+8 主题+June+行级绑定+版本；补换目录负向单测。

### MC-06A-BLOCK-3：作者测试 fixture 硬编码冻结证据目录（过程阻断）
`test_m19_rules_build.FIX` 指向 revision2/testfixtures——直接运行 27 用例改写 journal.jsonl/ready_aaaabbbbcccc.json（审批期间变更；root incident `e3266f29…` 在档，冻结/观察双哈希披露；**触发链含我方 actual27 直接运行测试，如实记录不诿过**；MC-05 签收不受影响）。
**修复**：测试 scratch 迁出冻结证据区；运行测试不得更改送审工件；作者修复后绑定新停写清单逐项重算。

## 三、成立部分（独立复核）

- **dry-run 独立复算**：eligible=40,968 / labelled=5,079 / pairs=**5,391**（root 权威基线；计划 5,481 笔误原件保留不作门槛）/ June 资格=1,428；经产品 `R.match_all`+canonical 规则（**2127d8d5… 逐字节相同**，无扩词）机械等价成立。
- **grant/path 守卫**：execute_requires_grant / path_not_in_workspace / grant_binding_mismatch（逐项列缺失字段）均连接前拒绝。
- **write_plan 形状与 sql_sha**：3 条语句 SHA 逐条重算相符；目标=派生库 m19v1.dwd_rt_rc2_0a06c0ffee12；无省略号/任意写入口；MetricEngine SELECT-only 未触碰。
- Doris 4.1.5 探针与官方事务研究按首轮 SHA 引用；未测真实写入/原子故障恢复如实。

## 四、input mutation incident（如实披露）

root 独立比对：2 份 FakeDb mock 输出变更（journal.jsonl 冻结 `5b41cf15…`→观察 `478d77d4…`；ready_aaaabbbbcccc.json 冻结 `c674c7f9…`→观察 `89b95b27…`）；业务源/config/真实 dry-run/首轮 39 未观察变化；纯 mock 变更非真实 Doris 写；原字节未恢复、不伪造恢复；**MC-05 签收不受影响**；触发链含我方 actual27 直接运行作者测试（如实记录）。

## 局限

- fail 仅限构建器执行安全与测试过程；业务值/dry-run/负向经独立复核成立；M18/前阶段签收不受影响。
- 我方 FakeDb 未达 VISIBLE→READY 端到端（fake 行集边界），READY 恢复完整核验的行为复现留待作者修复后复审。
- 零真实写入/DDL/DML/网络/重启/重嵌；实库仅显式候选库 SELECT；无凭据/原评论输出。
- 写入仅 `docs/implementation/reviews/MC-06A-review-1.{json,md}`、`Temp/mc_review/MC-06A/review1/**`（新增收尾脚本 `gen_review_json_r28.py`；actual27 草稿保留）。

**verdict=fail，STOP WRITING，CLOSED** —— 交同一原生 Pro（actual19）按三阻断修复后由我复审；root 签收前不推进 MC-06B/后续。
