# MC-07B1 定点复审（MC-07B1-review-2）— verdict **pass**（两阻断闭合）

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`（CLOSED36 保留），本轮实际回合 **37**
- 作者会话：`session-5cb03aa6-a334-4544-8668-8f3db16b5a6b`，CLOSED **28**
- 报告：`docs/implementation/MC-07B1/revision2/execution_report.json`
  SHA256 `a458ea72f033a6022efd8d7f1675da353f95fdd6ca4c336d771be855b8c7a623`
- 停写清单：`docs/implementation/runtime/MC-07B1_stopped_manifest_r2.json`
  SHA256 `34dadce3…9e6150`——**13 项逐一实算 0 缺漏**；旧 2 源 manifest：`80f6e210…7942d62`
- **判定：pass（两阻断定点闭合）**。`m19_query_implemented=true`、`candidate_metrics_if_adopted=12`（若 root 采纳）、`local_default_metric_coverage=8/20`、`local_release_approved=false`、`production_deployment_required=false`、`full_project_complete=false`。机器可读版：同目录 `MC-07B1-review-2.json`（严格唯一键；指纹键为真实相对路径、24 项值全实算纯 64 hex）。

## 一、AST diff——复用条件成立（我方独立复核）

我方独立 AST 函数级 diff（旧归档字节 `docs/implementation/runtime/MC-07B1_revision2_source/…m19_query.py` vs 新源）：**changed_functions=['_verify_chain']**；非 _verify_chain 函数字符串常量（SQL 构造/参数/聚合/lineage/result）零变更——root 断言独立复核成立。**actual36 真值按 SHA 复用**（full 5,079/40,968、June 139/1,428/147、8 主题、跨月独立分母+空窗 NULL）——不重跑数值/事实 5,391 rowset/32/67/48。旧两源旧字节已归档——不说旧源当前未变，baseline 仅作 diff 旧字节见证。

## 二、BLOCK-1 闭合——零 live 写（实码+实测）

`TestBindingGuardsIsolated`：Temp fixture 镜像（字节副本 SHA 与真件一致）+`patch Q.REPO` 指向 fixture 根；**所有 write_bytes 目标均在 fixture 内**（逐行核验：规则篡改/journal 垃圾追加/截断/同长度翻转全部写 fixture 副本）；真实 `config/metrics/m19_complaint_rules_v2.json` 全程只读。我方独立运行 **22/22 OK**（17 旧+5 新 journal 回归），规则 SHA 运行前后实测不变（2127d8d5…）。历史越界如实保留（docstring：'不以字节恢复称从未越界'）；旧归档危险测试未跑。

## 三、BLOCK-2 闭合——全文精确 journal SHA（产品守卫实测）

我方隔离副本+受控 binding patch **实测产品 `_verify_chain` 本体**（非逻辑副本重写）：
- **原真实 journal → 通过**（real_journal_accepts=true；原 journal 全文 sha==adoption SHA 实测相符）；
- **垃圾追加 → 拒**（journal_sha_mismatch）；**截断 → 拒**；**修改 → 拒**——全部连接前拒绝（_verify_chain 为纯文件校验无 DB 连接）；
- current READY/run/source/父 manifest/rules/构建器检查保持（_verify_chain 其余核验段 AST 未变）。
证据：[product_guard_probe.json](Temp/mc_review/MC-07B1/review2/product_guard_probe.json)（脚本 `3d345aef…`/结果 `5ae4e4e2…`）

## 四、边界与保留

- journal 延伸兼容仍未授权——全文精确比较为当前正确实现；未来延伸须 root 显式批协议。
- 我方首版探针曾用绝对 journal 路径触发 `journal_path_invalid`（仓库内相对路径白名单拒穿越/绝对盘符——守卫额外实证）；修正后全矩阵通过；初版失败记录保留在档。
- 历史越界与未知请求影响不抹成『从未写入』（作者披露如实）；两 mock 旧字节事件/模拟污染 19 件沿前审保留。

## 局限

- 本 pass 不签：默认 20/20、KB 映射、engine/bridge 接线、全 V1；通过后 root 再采纳（candidate 11→12）。
- 更早已签链按 root 签名复用；无凭据/原评论输出。
- 写入仅 `docs/implementation/reviews/MC-07B1-review-2.{json,md}` 与 `Temp/mc_review/MC-07B1/review2/**`；JSON 程序生成、严格无重复键、指纹键为真实相对路径、值全实算纯 64 hex。

**verdict=pass，STOP WRITING，CLOSED** —— 待 root 实算指纹签收并采纳（candidate 11→12）；M19 query 供后续 engine/graph 接线批消费；默认 20/20 仍须集成路径；不称全项目完成。
