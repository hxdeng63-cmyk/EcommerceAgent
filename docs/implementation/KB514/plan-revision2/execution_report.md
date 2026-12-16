# KB514 实施计划修复执行报告（revision2，只规划，未实施）

- 身份：`producer_session=session-d86e7fc2-a459-49f8-b118-5dc2ad5d6869`；`actual_turn=2`；`provider/model/tier=null`（无法自核，待 root job 补证）。
- 状态：`planning_only=true`、`self_approved=false`、`ready_for_review=true`、`stopped_writing=true`、`product_files_changed=false`、`runtime_compatibility_approved=false`、`local_release=false`、`full_project=false`。
- 合规：只写 `revision2/**`；原 10 文件与 review 4+2 文件未改、未重跑原脚本；E 仓只读；无 DDL/DML、HTTP、模型 API、服务网络/hosts/代理、发布重嵌、git；未打印 .env/凭据；core8 未冻结代码未读。`evidence_manifest.json`（`plan_verify.py` 最后实算）给出逐项核对，`all_pass`/`checks` 以它为准。

## 结论

按 root 已裁定路线重写实施计划：新版本目录 `knowledge/generated/commerce_kb_514/` + 新 reader/publisher/selector + 受管入口后续演进；原 645、旧 `commerce_m5` live-slot 三文件、旧 9 视图、legacy v2 全部不动。五个执行阻断在计划层全部给出处置，但运行时兼容仍未批准，发布仍被六道执行门挡住。

## 五个阻断

| 阻断 | 状态 | 依据 |
|---|---|---|
| BLK-AUTH-645 | 计划已闭合；执行仍需授权 | 新命名空间在 645 之外；受管入口演进需 source_evolution_authorization |
| BLK-RUNTIME-DV04 | 计划立规；运行时未批准 | 11 条 REUSE_EXACT 只是正文 chunk；core8 八指标在 514 无已签可运行面 |
| BLK-M07-TRUTH | 已由派生矩阵闭合 | `wiring_matrix20.json`（M07=取消率）；MC-07A 错误行原件未改 |
| BLK-113-RETRIEVAL-PENDING | 已由实测闭合（仅 800 键） | `index800_check.json` 12/12 |
| BLK-V2-VIEW-MIXED | 已由 D8 裁决闭合；provider 为计划 | legacy-only；16 列映射已给；运行期凭据面未签 |

## 800 评论索引对账（只读实测）

- 固定源 `DESCRIBE/SHOW/SELECT`，800 个 manifest `review_key` 有界；连接经已批准惰性工厂 `services/m4_doris_client_cand.read_cfg()`，配置值未打印；库范围=候选 514、旧 b1bc、主库 M4 索引元数据与 legacy v2 视图。
- 旧 b1bc 与新 514 的 `dwd_fact_review`：800 键全在，raw title/message sha 与评分逐键全等（800 比较 / 800 相等 / 0 差异），规范化行集 hash 两侧相同；与 manifest 记录的 raw sha 800/800 相等（精确规范化）。
- 主库索引映射 800 行，键集、index_version、corpus_version、dataset 与 pointer/binding 一致，live 行集 hash 等于本地备份；脱敏文本 sha 与 manifest 记录 800/800 相等。
- 797 条代表评分记录在候选 `m4_v_order_scope` 全等。
- 被实测推翻的旧说法：DV-02 报告称候选视图 `index_ready=0`，实测为 800/800（候选视图引用主库已钉索引元数据表）。
- 未覆盖：800 以外的评论未对账；未扫 9CSV 或 99,224 行。

## 新发现的缺口

- 候选库应用只读凭据面未签：`CandClient` 现用 root 配置，provider 运行期不可用。
- 3 个证据版本列依赖已钉的 legacy v2 视图。
- registry20 / query facade 未签收，新 20 docs 不能生成；默认入口仍 8/20。

## 交 root

1. 由独立 Flash3 审 `revision2` 的方案差异与新对账；本产出者不派任务、不启动实施。
2. 通过后归档精确源并复制入 E；G1–G6 逐门裁定后才派实施。
