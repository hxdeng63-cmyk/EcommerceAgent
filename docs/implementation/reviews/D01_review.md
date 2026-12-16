# D01 独立审批（第 3 轮·增量复审）— 固定环境与执行基线（M0 前半）

> **判定：`pass`** ｜ review_id：`D01-review-3`（第 3 轮）｜ 复审时间：2026-12-03 12:20 (+08:00)
> 机器可读版：[D01_review.json](D01_review.json)（两文件同步同一判定；review1/review2 的 fail 与已关闭项完整保留在 JSON `history` 与 `closed_findings`）
> 本轮仅修 D01-review-2 的 B-06/B-07；未重跑模型、未重装锁；**未宣告 G0、未启动 D02**；未修改任何执行产物。

## 0. 审批者身份与本轮性质

| 字段 | 值 |
|---|---|
| 通道 / job id / session id | native flash / `hub-13-mx6xhki5` / `session-31740266-84c3-4edc-868a-870d97385d61` |
| tier / provider / model | `flash` / `yijing` / `MiniMax-M3.1-Flash`（收据 `D01_flash_review_dispatch.json`，sha256 `09FFD979…`；`D01_pro_review_dispatch.json` 不存在） |
| 本轮性质 | 同一审批会话的恢复回合；`D01_flash_review_completion.json`(status=done) 仅为**第 1 轮**结束标记，不代表本轮结束 |

## 1. 判定与理由

**verdict = pass**（第 3 轮）。D01 阶段验收五项全部达成，**无阻断项**；本轮重点三项均核对通过：

| 阶段验收项 | r1 | r2 | r3 |
|---|---|---|---|
| 环境清单能复核 | fail | pass | **pass** |
| 独立环境依赖无未解释冲突 | fail | pass | **pass** |
| 上游小任务真实完成 | fail | pass | **pass**（脚本 diff 仅元数据，行为沿用） |
| RAGFlow能检索测试文档 | pass | pass | **pass** |
| 已批源文件与既有修改未被改写 | pass | pass | **pass** |

- **B-06 关闭**：原业务默认路径与真实生效的 UUID 临时 checkpoint 语义分列；旧错误值以 erratum 保留（含真实更正时刻 11:59:02，未回填执行时刻）；磁盘实证 corroboration：canonical 临时库 `checkpoints_smoke.db` 65536B、mtime **2026-12-03T11:35:51**（早于更正时刻 ⇒ 属该 run 运行期产物），业务库 `data/checkpoints.db{,-wal,-shm}` 哈希/大小/mtime 仍为 2026-11-30 ⇒ **业务 checkpoint 确未被写入**。
- **B-07 关闭**：canonical run 锁定 2026-12-03T11:36:11 / `d01_up_sqlite_sc4cviog` / `78ee5f65…`，源路径 + 产物 **592B / `f2444320…`** 在 json·md·baseline·log·留存副本五处一致；产物本体与带 provenance footer 的副本（893B / `72b6e262…`）分列说明；旧 run 975B / `a07e81c4…`（11:34:58）明确标 **superseded**、实物保留并全量归档。
- **脚本差异**：unified diff 仅 3 处元数据采集新增，图逻辑 / guard 双钩 / 成功判据 / 产物写入逻辑**零改动** ⇒ 第 2 轮独立复跑结论按未变哈希沿用，无需重跑。

## 2. 本轮重点核对（期望 / 实际 / 结果 / 证据分列）

| id | 期望 | 实际（审查者只读独立核对） | 结果 | 证据 |
|---|---|---|---|---|
| C-16 | 原业务路径 vs 真实生效 UUID 临时 checkpoint 语义分列；旧错值/erratum 保留；业务 checkpoint 未用的证据真实 | log(sqlite trial) 具备 `checkpoint_db`=实际临时路径、`checkpoint_db_path_before_patch_original_value`=业务路径原值、`checkpoint_db_actual`、`checkpoint_db_actual_verified`(exists/65536B/mtime 11:35:51)、`checkpoint_db_erratum`（原误记原因 + 更正时刻）；顶层 `erratum_note` 声明仅更正元数据、不重跑、不回填执行时刻。磁盘复核：canonical 目录临时库实测 65536B/`0EFC542F…`/mtime 11:35:51；业务库三文件 `CFF9293F…`/`C7F442F6…`/`B300FE0C…` 与 mtime 2026-11-30 全部与第 1/2 轮一致；json `fixes.B-06` 分列原值与实际值并附业务库哈希/mtime；`b06_b07_forensics.json` 保留更正前原值 | pass | `upstream_smoke_log.json`、`execution_report.json`、`b06_b07_forensics.json`、磁盘只读复核 |
| C-17 | 同一 canonical run 的 json/md/baseline/log/留存副本源路径·时间·bytes·hash 一致；主体与带 footer 副本分列；975B 旧 run 明确 superseded | canonical=11:36:11 / `d01_up_sqlite_sc4cviog` / `78ee5f65…` / 592B / `f2444320…`（磁盘复核在位，mtime 11:35:50）；json `fixes.B-07_run_alignment`（canonical_run + retained_copy{893B,`72b6e262…`} + note「副本含 provenance footer，故与产物本体 hash 不同」+ superseded_runs）、md §B-01、baseline §4 三处同指；留存副本正文 = canonical 产物正文（前缀匹配 True）+ footer（内含 canonical sha256 与 11:36:11 时间戳，复核 True）且哈希与第 2 轮一致（未被重新生成）；旧 run 在 json 列 superseded、md/baseline 显式标 superseded，`upstream_runs_archive.json` 全量 16 目录归档且 canonical 字段锁定 | pass | `upstream_smoke_log.json`、`execution_report.json`、`execution_report.md`、`baseline.md`、`upstream_smoke_result.md`、`upstream_runs_archive.json`、磁盘复核 |
| C-18 | 脚本差异只改元数据采集路径语义，不波及已验证图逻辑/guard/成功判据 | unified diff（共 38 行、3 hunk）：①`BUSINESS_CHECKPOINT_DEFAULT = str(ma.checkpoint_db_path)`；②ev1 增 `before_patch` 与 `checkpoint_db_actual`；③ev2 增 `before_patch`/`actual_inherited`/`actual_note`；另 2 处为我第 2 轮临时副本 L26/L34 回退。guard 双钩、wrapper 注入、checkpoint 重定向、astream 循环、success 判据、产物校验与 md 复制逻辑**均未出现在 diff** | pass | 审查者 diff 脚本 `%TEMP%\d01_rr_diff.py`（对比第 2 轮我实际复跑副本与当前脚本）；当前脚本 sha `61CF379D…` |
| C-19 | 第 2 轮结论可沿用（相关文件/行为未变） | 双锁（`97fc5f7a…`/`31b8aa3b…`）、environment_report（`76a5683f…`）、supplement v2（`b24907e7…`）、input_sources（`53bc1319…`）、ragflow 产物（`0e966729…`）、ops/dsh（`F9E561F5…`/`C31557F5…`）、留存副本（`72b6e262…`）均未变；第 2 轮 log/报告原件在 `review2_snapshot/`（哈希 `27ba9686…`/`3b1ff5b8…`/`72b6e262…` 与我第 2 轮指纹逐字节一致） | pass | fingerprints + 两份 snapshot 哈希比对 |
| C-20 | 本轮现场未被污染 | git porcelain 17 行未变；5 个他人修改文件哈希与第 1/2 轮逐一相同；26 项已批源重哈希 checked=26、mismatch=[]、missing=[]；业务 checkpoint 三文件哈希/mtime 不变；**本轮未执行正式 smoke**（未覆写 canonical 证据），全部核验为只读或系统临时副本 | pass | git status、Get-FileHash × 5、`%TEMP%\d01_rr_sources.py`、data/checkpoints.db* |
| C-21 | 边界：未宣告 G0、未改全局文档/模型绑定/业务数据、未启动 D02、未自批 | D01 产物无 G0 宣告；status=ready_for_review 未自批；catalog/reviews、HANDOFF.md（mtime 08:57:01）、.env（mtime 2026-11-30 14:16:33）、模型绑定未改；无 D02 产物；本轮仅写 reviews/ 两个文件，临时文件全在 %TEMP% | pass | `execution_report.json` status/approval、Get-Item mtime、git status |

第 2 轮的 15 项检查（含 C-01..C-15）按未变哈希与未变行为沿用，全部 pass。

## 3. 阻断项状态

**本轮 blocking_findings = 空。** 历轮阻断项全部关闭：

| id | 开启轮 | 关闭轮 | 结论与关闭证据 |
|---|---|---|---|
| B-01 | r1 | r2 | 经原 get_main_agent → 真实 deepagents 图 → 原 generate_markdown 产物（第 2 轮审查者独立复跑）；r3 脚本 diff 未触及图逻辑/guard/成功判据 |
| B-02 | r1 | r2 | 两锁纯 ASCII，第 2 轮两个干净 venv install/pip check/import 全 exit 0；锁哈希未变 |
| B-03 | r1 | r2 | 双锁分离（14/141 包），传递依赖对齐原 .venv，边界表述收回 |
| B-04 | r1 | r2 | 模板存在且已完整读取，报告已更正（字节/行数表述陈旧见 N-17，不影响结论） |
| B-05 | r1 | r2 | docker_root 块已删、docker_data.vhdx 36.49 GiB(C:) 正确指认、Ubuntu vhdx 单列、17 容器 Mounts + 双口径预算 |
| B-06 | r2 | r3 | 语义四字段分列 + 磁盘实证（临时库 mtime 11:35:51 早于更正时刻；业务库 2026-11-30 未动）+ 旧错值保留（C-16） |
| B-07 | r2 | r3 | canonical run 五处一致 + 主体/副本分列 + 975B run 明确 superseded 且实物保留归档（C-17） |

## 4. 非阻断项（non_blocking_findings，本轮 8 条）

| id | 事项 | 建议 |
|---|---|---|
| N-16 | 报告轮次标识仍停在第 2 轮（json `round=2`/prior_review→D01-review-1；md 标题「第 2 轮—D01-review-1 fail 后定点退修」；baseline 标题「第 2 轮·turn18」），本轮实为第 3 轮、回应 D01-review-2；json 仅有 `fixed_at=11:59:02` 可辨技术更正时刻 | 收口时统一为第 3 轮、prior_review 指向 D01-review-2（保留 review1/2 历史链）；不影响技术事实 |
| N-17 | baseline §0 与 md B-04 段仍写模板「3,484B / 17 行」，实际现为 3,828B / 19 行（root 11:06 追加段后） | 按 sha `01b16997…` 更新表述 |
| N-18 | `upstream_runs_archive.json` 归档 %TEMP% 全量 16 个 run 目录，未标注归属（执行者 turn17/18/19 与审查者第 2 轮复跑目录混列，如 `d01_up_sqlite_g2htjgjv` 929B/11:46:06） | 条目加 provenance 便于对账；canonical 已由 log 锁定 |
| N-19 | log 的 sqlite trial 计数仍 2/2（跨 trial 污染，承接 N-08），本轮未动计数逻辑 | 下轮每 trial 独立计数器 |
| N-20 | guard 与 checkpoint 后端耦合（N-07：MemorySaver 变体 guard 不触发）+ request.tools 弃用告警（N-09） | 交 root 排期业务侧加固；D01 内不要求 |
| N-21 | 第 1 轮旧证据文件 `environment_report_docker_supplement.json`（含被 B-05 推翻的结论）与 `integrity_verification.json`（09:05:55）仍在交付目录未标 superseded（N-14 延续） | 加 superseded 标注或移入 review1_snapshot/ |
| N-22 | canonical log 就地注释（executed_at 仍 11:36:11、更正时刻已记、未回填），第 2 轮原件存 review2_snapshot 可对账 | 后续按 run-id 分文件归档，避免同名覆盖 |
| N-23 | 模型产物内「日期：2025-06-10」与运行日 2026-12-03 不符（N-12 延续），属模型输出质量 | 固定任务不要求模型生成当前日期，由脚本注入 |

## 5. 本轮边界与证据

- 写入范围：仅 `docs/implementation/reviews/D01_review.json` 与本文件；临时文件全在系统临时目录（`%TEMP%\d01_rr_diff.py` 等）。
- **未执行正式 smoke**（避免覆写 canonical 证据）、未重装锁、未重跑模型、未新建 RAGFlow 测试库；核验均为只读或临时副本。
- 未改执行产物、`.venv`/`.env`/业务代码/模型绑定/全局 HANDOFF/catalog/reviews；未做 DDL/重启复查；未触碰原 MySQL/RAGFlow/Dify 业务事实；未宣告 G0、未启动 D02、未宣告项目上线。
- 判定绑定本轮文件哈希（见 JSON `fingerprints`）：D01 任何交付物变更后本 pass 不自动沿用，须由同一独立审查者按新哈希复审。

## 6. 下一阶段要求（交 root）

1. D01 阶段验收通过；建议收口前由执行者按 N-16/N-17 做纯文字修正（无需重跑、无需复审核验）。
2. N-20（guard 与 checkpoint 后端耦合、弃用告警）交 root 排期，不在 D01 内改业务代码。
3. D02 由 root 依序派发；D01 基线（双锁、docker_data.vhdx 36.49 GiB/C 盘 + E 盘 bind 双口径、canonical 上游 run 与归档路径）可被 D02 引用，但 D02 产物须另按新哈希独立审批。

## 7. 历次判定历史（完整明细见 JSON `history`）

| 轮次 | review_id | 判定 | 阻断项 | 时间 |
|---|---|---|---|---|
| 1 | D01-review-1 | **fail** | B-01 上游未走原入口；B-02 锁未实际安装/本机 pip 失败；B-03 子集锁被标整项目可复现；B-04 模板存在性断言不实；B-05 Docker 数据盘与 E 盘代替预算 | 2026-12-03 10:28 |
| 2 | D01-review-2 | **fail** | B-06 checkpoint 路径字段取值错误；B-07 产物尺寸/hash 跨运行混用（B-01..B-05 已 resolved） | 2026-12-03 11:55 |
| 3 | D01-review-3 | **pass** | 无（B-01..B-07 全部关闭；遗留 8 条非阻断） | 2026-12-03 12:20 |