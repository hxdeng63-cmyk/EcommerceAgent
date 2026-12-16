# D02 独立审批记录 — D02-review-4（第 4 轮 · 纯报告订正增量复审）

> 判定：**PASS** ｜ 阶段验收：6/6 项成立 ｜ 本轮阻断 0 项 ／ 非阻断 9 项
> 审查者身份（原生收据）：job `hub-14-mx73emir` ／ session `session-58deb456-d2a7-4224-868e-98174e32285d` ／ tier `flash` ／ provider `yijing` ／ model `MiniMax-M3.1-Flash`
> 身份来源：docs/implementation/runtime/D02_flash_review_dispatch.json（sha256 E568E5736FABC5285FB022FAE2272C7DDEF194DE35D883D85983764949B4BCF3；id=hub-14-mx73emir，tier=flash，provider=yijing，model=MiniMax-M3.1-Flash）
> 身份交叉核对：D02_pro_review_dispatch.json 不存在 → 非 pro 通道；底层模型名按原生收据为 MiniMax-M3.1-Flash，未以通道名代替模型名；未使用其他失败通道的收据冒充本次身份
> 轮次说明：本轮为同一独立审批会话的第 4 轮（增量复审，上一轮 D02-review-3）；本轮范围为 review-3 指定的纯报告订正复核
> 机器可读版：[D02_review.json](D02_review.json)（两文件同源同步，本判定与 fingerprints 绑定）

---

## 0. 判定摘要

本轮为 review-3 指定的纯报告订正增量复审，判定 pass。先比对未变指纹：D02-review-3 绑定的 26 个文件中仅 execution_report.json/.md 变更，其余 24 项（脚本、compose、fe/be.conf、示例配置、.gitignore、三轮冒烟证据、归档响应、FE 探测头、脱敏记录与两个已脱敏 cfg、review1_snapshot 四件、D01 审批记录、本次原生收据）全部逐字节未变，故第3轮已独立通过的功能与安全证据（1FE/1BE 存活、FE→BE 307 跳转与自有 BE 落点、label 往返一致、commerce_dw 内专用探针表只读拒写与真实 GRANT、重启后数据保留、交付脚本连续 3 次重跑稳定、argv 无凭据、仓库凭据清零）按未变证据复用，未重跑环境/导入/重启，也未新增无关功能验收。B-08 已闭合：报告与证据现存唯一一条执行路线 via_fe_307（fixes.B-02.path/route、key_results.route 与 evidence.path/route 全等，跨报告+证据的不同路线取值为 1），fe_proxy_observation、其不成立的『已移除』标记、旧 note/root_compact_route 与顶层 compact_addendum 均已物理删除，『fixed_direct_be』字面出现 0 次，5 处『代理』提及全部处于否定/作废语境，并新增 fe_behavior_conclusion 与 execution_steps 写实两步路径。B-09 已闭合：归档响应的 sha256=33f37ad9… 与磁盘实测及 evidence.response_sha256 三方一致、bytes=447 一致、18 项 fields 集合与真实响应键集完全相等、fields_count=18、label 与 TxnId 相符，第2轮旧哈希随 superseded 副本留档。N-01 已闭合：fixes.B-05 的 runs 数组移除并由 n_items.N-01_run_archive_mapping.runs 作为唯一权威，5 轮（1 失败轮 + 4 通过轮）的 started/finished/overall 逐条回读归档文件相符，失败轮明确标注『不用于最终验收』，最终验收对象唯一为 r3_final（当前 evidence）。N-02 已闭合：prior_review 已指向 D02-review-3（verdict fail、blocking [B-08,B-09]、closed_in_advance B-06/B-07，并声明本轮为纯报告订正）。历史 superseded 隔离完整：订正前报告以 execution_report.review3_pre_correction.json/.md 原样留档，其 sha256 与本方第3轮指纹逐字节一致、字节数相符，并有 execution_report.review3_superseded_marker.json 显式标注 superseded；review1_snapshot 四件与三轮 evidence 文件全部未变。凭据面无回归：全树 93 文件复扫明文口令 0、可解码为 user:pass 的令牌 0，本轮三个新增/改写文件 0 命中。综上，D02 全部 7 条阻断（第1轮 B-01..B-05、第2轮 B-06/B-07、第3轮 B-08/B-09）均已闭合并经独立复验，无实质阻断，判定 pass。遗留 7 项非阻断事项（N-03..N-09）不影响本阶段验收，交 D06 关注；G0 是否宣告与 D03 派发由 root 决定，本审批不宣告 G0、不启动 D03。

**判定范围说明**：环境、凭据、链路、取证、账号分工与交付报告字段一致性全部通过；本判定与本轮 fingerprints 绑定，任一受审文件变更后不自动沿用。

---

## 1. 历轮阻断项关闭总表

| ID | 轮次 | 问题 | 状态 | 关闭轮 | 关闭证据 |
|---|---|---|---|---|---|
| B-01 | 第1轮 | 导入证据 label 非服务端实际 label | **CLOSED** | 第1轮 | 第3轮证据 sent_label==server_label==d02_smoke2_135932a801；本轮该证据文件哈希未变，结论继续有效 |
| B-02 | 第1轮 | backend_address_used 承载 TwoPhaseCommit 值 | **CLOSED** | 第1轮 | 字段现为真实 BE 地址；第4轮报告路径字段与证据一致（via_fe_307） |
| B-03 | 第1轮 | 交付物『导入响应』未留档 | **CLOSED** | 第1轮 | 18 字段响应留档；第4轮报告 B-03 的 sha/bytes/fields 已与磁盘一致 |
| B-04 | 第1轮 | backends_alive_after_restart 为 null | **CLOSED** | 第1轮 | 报告与证据均为 1 |
| B-05 | 第1轮 | 交付冒烟脚本在已交付环境不可重跑 | **CLOSED** | 第1轮 | 第2/3轮各经连续 3 次副本运行复验全部通过；本轮脚本哈希未变 |
| B-06 | 第2轮 | 仓库残留可鉴权 ETL 凭据且报告称无令牌落盘 | **CLOSED** | 第3轮 | 脱敏 + 轮换#2 + 本轮全树 93 文件复扫：明文 0、可解码 user:pass 令牌 0；脱敏前 hash 与第2轮指纹一致 |
| B-07 | 第2轮 | 报告关于 FE stream load 行为的结论与归档物/实测矛盾 | **CLOSED** | 第3轮 | 行为与取证层已闭合（FE 307 实测、六项校验、userinfo 剥离）；本轮报告侧亦已清除旧结论字段（见 B-08） |
| B-08 | 第3轮 | 报告并存新旧 FE 结论与两条互斥路径，且『已移除』标记为假 | **CLOSED** | 第4轮 | path/route/key_results.route 与证据同为唯一 via_fe_307；fe_proxy_observation、其 removed 标记、旧 note/root_compact_route、顶层 compact_addendum 均已物理删除；『fixed_direct_be』字面 0 次；5 处『代理』提及全部处于否定/作废语境；新增 fe_behavior_conclusion 与 execution_steps |
| B-09 | 第3轮 | 归档响应哈希绑定陈旧且 fields 未回填 | **CLOSED** | 第4轮 | sha256=33f37ad9… 与磁盘及 evidence.response_sha256 三方一致；bytes=447 一致；18 项 fields 集合与真实响应键集相等、fields_count=18；label/TxnId 一致 |

---

## 2. 本轮改动面比对（先比对未变指纹，据此复用已通过证据）

| 项 | 结果 |
|---|---|
| 第3轮绑定文件总数 | 26 |
| 本轮未变（逐字节一致） | 24 |
| 本轮变更 | `docs/implementation/D02/execution_report.json`, `docs/implementation/D02/execution_report.md` |
| 功能/环境/凭据/证据面未变 | **True** |

> 故第3轮已独立通过的功能与安全证据（SA-1..SA-6、FE 307 跳转、label 往返、只读拒写、重启持久化、可重复运行、凭据清零）按未变证据复用，不重跑环境/导入/重启；未新增无关功能验收

---

## 3. 阶段验收（沿用第3轮独立实测 + 本轮只读复核）

| 门禁 | 要求 | 实际 | 结果 | 证据 | 复用 |
|---|---|---|---|---|---|
| SA-1 | 1 FE / 1 BE 实际存活 | 沿用第3轮独立实测（1FE/1BE Alive=true、Version=doris-4.1.5-release-917b20be838、RepoDigest 未变）；本轮只读复核 FE Alive=1 / BE Alive=1 | **pass** | 第3轮 R3-C-10 / 本轮 R4-C-01、R4-C-08 | 是 |
| SA-2 | SQL 和小批导入可复现 | 沿用第3轮独立实测（脚本副本连续 3 次 exit 0、8/8 相位 pass、每次 5 行、label 逐次唯一；独立导入 Success/label 一致）；本轮脚本与证据哈希未变 | **pass** | 第3轮 R3-C-04/R3-C-09/R3-C-11；本轮 R4-C-01 | 是 |
| SA-3 | 专用探针写入被只读账户拒绝 | 沿用第3轮独立实测（两张 commerce_dw 专用探针表均 DENIED；commerce_app 仅 Select_priv、无 GlobalPrivs） | **pass** | 第3轮 R3-C-12 | 是 |
| SA-4 | 重启后数据保留 | 沿用第3轮独立实测（3 次连续运行内含 compose restart fe be，每次 5 行俱在且 backends_alive=1）；本轮未重启 | **pass** | 第3轮 R3-C-09/R3-C-13 | 是 |
| SA-5 | 既有服务未受破坏 | 沿用第3轮独立实测（17 个非 commerce-doris 容器全部 Up）；本轮只读复核仍 17 个且全部 Up | **pass** | 第3轮 R3-C-14；本轮 R4-C-08 | 是 |
| SA-6 | D01 仍成立 | 沿用第3轮独立实测（D01-review-3 pass，24 项指纹零漂移）；本轮 D01_review.json 哈希未变 | **pass** | 第3轮 R3-C-15；本轮 R4-C-01 | 是 |

> 六项阶段验收门槛成立；其中 5 项沿用第3轮独立实测（本轮相关文件哈希未变，仅做只读复核），SA-1/S2/S3/S4/S5/S6 的证据链完整可追溯。

---

## 4. 本轮独立检查明细（期望 / 实际 / 结果 / 证据路径）

### R4-C-01 — 本轮改动面（先比对未变指纹）  →  **PASS**

- **期望**：纯报告订正：脚本/环境/凭据/证据/产物不得改动
- **实际**：{'round3_bound_files': 26, 'unchanged': 24, 'changed': ['docs/implementation/D02/execution_report.json', 'docs/implementation/D02/execution_report.md'], 'functional_surface_unchanged': True, 'unchanged_critical': ['scripts/smoke/doris_smoke.py', 'deploy/doris/docker-compose.yml', 'deploy/doris/conf/fe.conf', 'deploy/doris/conf/be.conf', 'config/doris.example.yaml', 'deploy/doris/.gitignore', 'docs/implementation/D02/doris_smoke_evidence.json', 'docs/implementation/D02/doris_smoke_evidence.prev.json', 'docs/implementation/D02/doris_smoke_evidence.run1.json', 'docs/implementation/D02/artifacts/d02_streamload_resp_be_direct.json', 'docs/implementation/D02/artifacts/d02_fe_probe_headers.txt', 'docs/implementation/D02/artifacts/d02_be_cfg_wire.cfg', 'docs/implementation/D02/artifacts/d02_be_cfg_wire2.cfg', 'docs/implementation/D02/b06_residue_redaction_record.json', 'docs/implementation/D02/b06_rescan_after.json', 'docs/implementation/reviews/D01_review.json', 'docs/implementation/runtime/D02_flash_review_dispatch.json']}
- **结果**：`pass`
- **证据路径**：本轮以 D02-review-3.fingerprints 逐文件 sha256 复算对比（26 项）
- **说明**：故第3轮已独立通过的功能与安全证据（SA-1..SA-6、FE 307 跳转、label 往返、只读拒写、重启持久化、可重复运行、凭据清零）按未变证据复用，不重跑环境/导入/重启；未新增无关功能验收

### R4-C-02 — B-08 关闭核验：唯一 FE 路线  →  **PASS**

- **期望**：报告与证据只应存在一条执行路线；陈旧字段须物理清除
- **实际**：{'distinct_route_values_across_report_and_evidence': 1, 'route_value_prefix': 'via_fe_307（Location 六项校验通过；userinfo 服务端行为已剥离；重建无认证 BE URL 后直连加载）', 'fixes.B-02.path_matches_evidence': True, 'fixes.B-02.route_matches_evidence': True, 'key_results.route_matches_evidence': True, 'fe_proxy_observation_field_present': False, 'fe_proxy_observation_removed_flag_present': False, 'stale_note_field_present': False, 'stale_root_compact_route_present': False, 'compact_addendum_present': False, 'fixed_direct_be_literal_occurrences': 0, 'proxy_mentions_all_negated': True, 'proxy_mention_count': 5, 'fe_behavior_conclusion_present': True, 'execution_steps_present': True}
- **结果**：`pass`
- **证据路径**：docs/implementation/D02/execution_report.json#fixes.B-02_backend_address；#key_results.route；docs/implementation/D02/doris_smoke_evidence.json#phases.etl_streamload.path/route
- **说明**：陈旧字段与不成立的『已移除』标记均已物理删除（报告中不再存在任何关于旧 FE 结论的正向断言）；新增 fe_behavior_conclusion 与 execution_steps 写实两步路径

### R4-C-03 — B-09 关闭核验：归档响应 sha/bytes/18 字段  →  **PASS**

- **期望**：报告声明的归档哈希与字节须与磁盘一致；字段清单须为真实响应字段
- **实际**：{'report_sha256': '33f37ad9…', 'actual_sha256': '33F37AD9…', 'equal_ignoring_case': True, 'equal_to_evidence_response_sha256': True, 'report_bytes': 447, 'actual_bytes': 447, 'bytes_match': True, 'fields_count_declared': 18, 'actual_field_count': 18, 'fields_set_equals_actual': True, 'label_matches': True, 'txn_id_matches': True, 'archive_status': 'Success', 'archive_rows': 5, 'old_round2_hash_voided_and_archived': True}
- **结果**：`pass`
- **证据路径**：docs/implementation/D02/execution_report.json#fixes.B-03_response_archived；docs/implementation/D02/artifacts/d02_streamload_resp_be_direct.json（磁盘重算）；doris_smoke_evidence.json#phases.etl_streamload.response_sha256
- **说明**：哈希/字节/字段集合/label/TxnId 四者一致；第2轮旧哈希随 superseded 副本留档

### R4-C-04 — N-01 关闭核验：run 映射单一权威且与归档一致  →  **PASS**

- **期望**：runs 映射须唯一权威，且每轮 started/finished/overall 与其归档文件真实值相符
- **实际**：{'fixes_B05_runs_array_removed': True, 'fixes_B05_runs_reference_points_to': 'n_items.N-01_run_archive_mapping.runs', 'authoritative_flag': True, 'runs_count': 5, 'all_rows_match_archives': True, 'rows': [{'run_id': 'r1_smoke_fail', 'overall': 'fail', 'archive': 'review1_snapshot/doris_smoke_evidence.prev.review1.json', 'matches': True, 'marked_not_for_acceptance': True}, {'run_id': 'r1_smoke_pass', 'overall': 'pass', 'archive': 'review1_snapshot/doris_smoke_evidence.review1.json', 'matches': True}, {'run_id': 'r2_run1', 'overall': 'pass', 'archive': 'doris_smoke_evidence.run1.json', 'matches': True}, {'run_id': 'r2_run2', 'overall': 'pass', 'archive': 'doris_smoke_evidence.prev.json', 'matches': True}, {'run_id': 'r3_final', 'overall': 'pass', 'archive': 'doris_smoke_evidence.json', 'matches': True}], 'final_acceptance_run_only': 'r3_final', 'final_acceptance_is_current_evidence': True, 'duplicate_mapping_sections': 0}
- **结果**：`pass`
- **证据路径**：docs/implementation/D02/execution_report.json#n_items.N-01_run_archive_mapping.runs（逐条回读各归档文件的 started_at/finished_at/overall 比对）
- **说明**：失败轮保留并明确标注『不用于最终验收』；最终验收对象唯一 = r3_final = 当前 evidence

### R4-C-05 — N-02 关闭核验：prior_review 指向正确  →  **PASS**

- **期望**：prior_review 须指向 D02-review-3 并列出本轮关闭项
- **实际**：{'prior_review_id': 'D02-review-3', 'prior_verdict': 'fail', 'prior_blocking': ['B-08', 'B-09'], 'closed_in_advance': ['B-06', 'B-07'], 'this_round_scope_declared': True, 'stale_review1_pointer_removed': True}
- **结果**：`pass`
- **证据路径**：docs/implementation/D02/execution_report.json#prior_review
- **说明**：第1轮遗留的 D02-review-1 指针已清除

### R4-C-06 — 历史 superseded 隔离  →  **PASS**

- **期望**：订正前的报告版本须原样留档并可与第3轮指纹对账
- **实际**：{'pre_correction_json_sha256': '7CE8786E…', 'matches_round3_fingerprint': True, 'matches_round3_history': True, 'pre_correction_md_sha256': '8CE5CE39…', 'bytes_match_round3': True, 'marker_lists_historical_copies': True, 'marker_status_marks_superseded': True, 'review1_snapshot_intact': True, 'evidence_chain_files_unchanged': True}
- **结果**：`pass`
- **证据路径**：docs/implementation/D02/execution_report.review3_pre_correction.json/.md 与 D02-review-3.fingerprints 逐字节比对；execution_report.review3_superseded_marker.json
- **说明**：旧结论以副本形式保留并显式标注 superseded，未覆盖式删除

### R4-C-07 — 凭据无回归  →  **PASS**

- **期望**：本轮新增/改写文件不得引入凭据；仓库凭据面维持清零
- **实际**：{'files_scanned': 93, 'literal_password_hits': {'etl': 0, 'app': 0, 'root': 0}, 'base64_token_hits_total': 2, 'tokens_decoding_to_user_pass': 0, 'tokens_matching_current_etl': 0, 'new_files_token_hits': 0}
- **结果**：`pass`
- **证据路径**：全树复扫（docs/implementation/D02、reviews、deploy/doris、config、scripts、ops、技术文档）93 文件；新增 3 个文件单独核验
- **说明**：2 处 token 命中仍为第1轮失败响应中的英文措辞，不解码为 user:pass

### R4-C-08 — 轻量环境复核（只读，未重启未导入）  →  **PASS**

- **期望**：确认本轮未扰动运行环境
- **实际**：{'fe_alive': 1, 'be_alive': 1, 'fe_version': 'doris-4.1.5-release-917b20be838', 'be_version': 'doris-4.1.5-release-917b20be838', 'executor_probe_rows': 5, 'other_containers': 17, 'other_containers_all_up': True}
- **结果**：`pass`
- **证据路径**：SHOW FRONTENDS / SHOW BACKENDS / COUNT(*) commerce_dw.d02_acceptance_probe；docker ps 全量
- **说明**：按本轮范围不重跑环境/导入/重启，仅做只读确认

统计：共 8 项，pass 8，fail 0，blocked 0。

---

## 5. 阻断项

**本轮无阻断项**（D02 全部 7 条阻断已在第 1–4 轮闭合并经独立复验）。

---

## 6. 非阻断项（不阻断本阶段，交 D06 关注）

| ID | 状态 | 类别 | 标题 | 说明 | 建议 |
|---|---|---|---|---|---|
| N-01 | closed | N-01（原报告索引）已关闭 | fixes.B-05_reproducible.runs 旧指针与漏列轮次 | runs 数组已移除并由 n_items.N-01_run_archive_mapping.runs 作为唯一权威；5 轮（失败轮 + 4 通过轮）逐条与归档文件真实 started/finished/overall 相符；最终验收对象唯一 = r3_final | 无需再处理 |
| N-02 | closed | N-02（prior_review）已关闭 | prior_review 仍指向 D02-review-1 | 已更新为 D02-review-3（verdict fail，blocking [B-08,B-09]，closed_in_advance B-06/B-07，并声明本轮为纯报告订正） | 无需再处理 |
| N-03 | open | 轮换可验证性（延续，未变） | 『旧口令已失效』仍未能由审查者独立复验 | 第2轮旧口令在本方记录中仅以布尔值留存、未落盘明文，且已脱敏，磁盘上不可还原；Doris 侧无审计表/FE 日志的 ALTER USER 痕迹可查 | D06 前可要求执行方以可复验方式补证（脱敏前口令哈希比对或 ALTER USER 回执摘要）；暴露面已闭合的结论不受影响 |
| N-04 | open | 加固（延续，未变） | root@'%' 与 admin@'%' 仍为空口令且持 Admin/Node 权限 | DORIS_ROOT_PASSWORD 仍为空；本轮仅 localhost 绑定，风险受限 | 共享主机/多人使用前设置口令并同步示例注释 |
| N-05 | open | 凭据卫生（延续，未变） | Doris 307 的 Location 携带 userinfo | 第3轮实测 carries_userinfo=true；脚本已在归档前剥离，归档头经扫无凭据；本轮新增文件亦 0 命中 | 后续 FE 取证继续先剥离 userinfo 再落盘 |
| N-06 | open | 工程脆弱性（延续，未变） | BE 目标硬编码 172.20.0.3（六项校验亦以此为基准） | compose 静态 IP 若变更，307 校验将失败并回退到失效目标 | 建议 D06 前改为由 SHOW BACKENDS 读取 BE Host/HttpPort 后再校验拼接 |
| N-07 | open | 交付面整洁（延续，未变） | artifacts/ 仍留旧中间件 | 含 d02_be_cfg.cfg、d02_be_cfg_full.cfg、d02_sample_direct_be.csv、d02_streamload_fe_headers.txt、d02_streamload_fe_probe_headers.txt 及 d02_streamload_resp_fe.json（59B FAILED 信封，与 307 结论并列易误读） | 清理或标注为过程件；旧 FAILED 信封建议标注已被 307 证据取代 |
| N-08 | open | 审批方遗留物 | 审批专用探针表留在 commerce_dw | d02_review3_probe(3)、d02_review3_runprobe(5)、d02_review2_probe(3)、d02_review2_run_probe(5)、d02_review_probe(3)；执行者探针表 d02_acceptance_probe 保持 5 行 | 执行者可自行 DROP |
| N-09 | open | 来源可复验边界（延续，未变） | 官方发布页声明离线不可复验 | 本机无外网；镜像级来源已本地复验（RepoDigest 与运行时 Version 一致） | 维持既有口径：版本一致性以 digest 与运行时 Version 为准 |

---

## 7. 指纹绑定（reviewed_artifact_version / fingerprints）

绑定规则：本判定与 fingerprints 内全部哈希绑定；任何 D02 交付物或所审证据变更后本 pass 不自动沿用，须由同一独立审查者按新哈希复审并递增 review_id。

| 文件 | sha256 | bytes |
|---|---|---|
| `docs/implementation/D02/execution_report.json` | `6083451864BFC3451CCDD3AA41446C67B88979BE67B679FD99C3223B6E3D59C9` | 13471 |
| `docs/implementation/D02/execution_report.md` | `7AD3B97051DB408ED5F8218DEDEA3F473C9BD6812338596ED57CDE8AFC4B1BCA` | 2438 |
| `docs/implementation/D02/execution_report.review3_pre_correction.json` | `7CE8786EF95293840E1B6AA577114B12333AA1CF2C7274F2C620497840CD3885` | 12602 |
| `docs/implementation/D02/execution_report.review3_pre_correction.md` | `8CE5CE391C74EF16BDA276BA1E12E90692E36E4B227C034E7CB0D94A51793053` | 3285 |
| `docs/implementation/D02/execution_report.review3_superseded_marker.json` | `95D9000BACBDA8011AB81EA9E67A240F406A51621A2C3DCD7D07DB2231B0B3A0` | 419 |
| `docs/implementation/D02/doris_smoke_evidence.json` | `42F137971834A3BA32AD725E699FB29117C45E1D76473C454BE2CDECFEBE9C09` | 7531 |
| `docs/implementation/D02/doris_smoke_evidence.prev.json` | `960006269AFC3EA3F2008047E072E85E1FEEC201D304F99BBC61B40C626E9AE3` | 6412 |
| `docs/implementation/D02/doris_smoke_evidence.run1.json` | `CB10F0555F0420F555E9F48948A4F2ECFBA417D67D20BC125117C0D36C44C67C` | 5978 |
| `docs/implementation/D02/precondition_and_resources.json` | `359AA6401B881A1C92053C5ABF8C42263C643A41D2870BF9F85DF11501619CDF` | 1736 |
| `docs/implementation/D02/b06_residue_redaction_record.json` | `7566DCC377DA4B141D7A8A99D8F466395330EF1B7A77F07DB29BF661C6BF9A69` | 798 |
| `docs/implementation/D02/b06_rescan_after.json` | `223FC13355572A96D15C4B613A06E5D6DE366F78C0C4D44A9B2D276624F546E2` | 422 |
| `docs/implementation/D02/artifacts/d02_sample.csv` | `CFBCB0EFEC836461F6BC30F911DAA973E8F54C631206F256A9EEF68DA7F5EA46` | 233 |
| `docs/implementation/D02/artifacts/d02_streamload_resp_be_direct.json` | `33F37AD900F7D9DD9840052B079CEBF41F6DEFD66ADA7895040AEBC307903D78` | 447 |
| `docs/implementation/D02/artifacts/d02_streamload_resp_fe.json` | `54FF8D5AA30565888840452A099402C833F01EE75EF9C32E656E1EE567841C28` | 69 |
| `docs/implementation/D02/artifacts/d02_fe_probe_headers.txt` | `D69FC4A45AAA5FBA371E6C9FF8862010720CCF241330C5D5C8084670ADC400F0` | 303 |
| `docs/implementation/D02/artifacts/d02_be_cfg_wire.cfg` | `12154D13F774E5785DCB4BA4F00402B82DA58B7E856B1FC7DF938BF23891412C` | 272 |
| `docs/implementation/D02/artifacts/d02_be_cfg_wire2.cfg` | `CD695C586774F8A75C2462C77894C6179139C0F75D9FDA0C20B03F34D675D4E3` | 273 |
| `docs/implementation/D02/review1_snapshot/execution_report.review1.json` | `9E49C0081B1FF9E8630BBB239F257C59C89D6EDC3781CD4F822DC44376A66EB5` | 5724 |
| `docs/implementation/D02/review1_snapshot/execution_report.review1.md` | `BC9B81349485DDA3AACC42BCA52BCE99F5615E09EAA5E60C0AF0CBEFAE83A33D` | 4540 |
| `docs/implementation/D02/review1_snapshot/doris_smoke_evidence.review1.json` | `8BE29C658F2B42C4B096D75D5B5DF8FDBE28F3378B717DFBA75A3547BEF98C97` | 5157 |
| `docs/implementation/D02/review1_snapshot/doris_smoke_evidence.prev.review1.json` | `73A04B1C64A8BBF088C25CD2B027F6C4408A4F7B37757DE78D2A9579EF9398EE` | 4674 |
| `deploy/doris/docker-compose.yml` | `02E27024D5EE857447C0004147A8D139D77E6C73C7FF4A9C803C7A4B52CDB79A` | 2055 |
| `deploy/doris/conf/fe.conf` | `DBBF5B2911FC44BEE170004C7802F50FDC20149FD4420B2A6D8CF4B6EAF2D00D` | 7536 |
| `deploy/doris/conf/be.conf` | `3F54184CCB0D322E7C30124C63217852EFE19392452683C4DBAFD92B984ADC2D` | 9926 |
| `deploy/doris/.gitignore` | `10EDF395121888B825269FF19C83F8531DC38DF96C5927B2E09A6CFC6E86D06A` | 11 |
| `config/doris.example.yaml` | `47BF91A655812A596285C7610EF377646F2EAB3F9AFEC89F24F85A0521E3D74A` | 926 |
| `scripts/smoke/doris_smoke.py` | `2539ED769731C2B90186F30DA99CDB3B2928F8F05BEA329067B22FEEEA15B490` | 19787 |
| `docs/implementation/reviews/D01_review.json` | `BD137DE0B7F5ED14D30FD5F66058AF59AD4A9A4E05D51F6D8B66DCFBEE5F2A75` | 32646 |
| `docs/implementation/runtime/D02_flash_review_dispatch.json` | `E568E5736FABC5285FB022FAE2272C7DDEF194DE35D883D85983764949B4BCF3` | 254 |

---

## 8. 范围边界（本审批做了什么 / 没做什么）

**只读**：`docs/implementation/D02/**`、`deploy/doris/**`、`config/doris.example.yaml`、`scripts/smoke/doris_smoke.py`、`docs/implementation/reviews/D01_review.json`、`技术文档/**`

**本审批写入**：`docs/implementation/reviews/D02_review.json`、`docs/implementation/reviews/D02_review.md`

**对本项目 Doris 的副作用**：
- 本轮为只读复核：仅执行 SHOW FRONTENDS / SHOW BACKENDS / COUNT(*) 与 docker ps，未导入、未重启、未改任何表或文件
- 沿用第1–3轮审批专用探针表（d02_review_probe / d02_review2_probe / d02_review2_run_probe / d02_review3_probe / d02_review3_runprobe）

**未触碰**：`根目录 docker-compose.yml`、`RAGFlow / Dify / MySQL 容器及其数据`、`17 个非 commerce-doris 容器`、`执行者探针表 commerce_dw.d02_acceptance_probe（仍 5 行）`、`docs/implementation/D02/ 下任何执行产物、证据、脱敏记录与 superseded 副本`、`D01 及此前任何阶段的交付物`、`原 MySQL 业务库与业务事实数据`

**明确未做**：`未重跑环境/导入/重启（按本轮范围与未变指纹复用第3轮结论）`、`未运行执行者脚本的仓库版本`、`未修改任何执行产物或 superseded 历史副本`、`未代为订正报告字段`、`未启动 D03 / 未推进下一阶段`、`未宣告 G0 或整体上线`

---

## 9. 后续与交接

D02 阶段判定 pass，无待退修项。后续 D06 开工前建议处理 N-03（旧口令失效的可复验留证）、N-04（root/admin 口令）、N-06（BE 目标改为由 SHOW BACKENDS 推导），并注意 N-07 旧 FAILED 信封的误读风险。

D06 开工前须注意：
- label 幂等语义未验证（重复 label 的拒绝/覆盖行为）——D06 不得默认具备（B-01 idempotency_note）
- commerce_etl 仅 SELECT_PRIV+LOAD_PRIV，无 INSERT_PRIV——导入路径固定为 Stream Load
- Stream Load 的 label 必须显式发送并落盘服务端回显；FE→BE 走 307 跳转后须校验并剥离 userinfo 再落地任何记录
- D02 的认证结论限于 1 FE+1 BE 开发环境，不得外推为分布式/高可用能力

---

## 10. 历次评审历史

### 第 1 轮 — D02-review-1 — `fail`

- 时间：2026-12-03T13:25+08:00
- 理由：SA-1..SA-6 六项阶段验收经独立重算全部达成；因交付证据 5 处字段/留档/脚本可重跑性问题（B-01..B-05）判 fail，均属定点更正类
- 阻断 5 项（B-01, B-02, B-03, B-04, B-05）；非阻断 8 项（N-01, N-02, N-03, N-04, N-05, N-06, N-07, N-08）
- 检查：pass 20 ／ fail 5
- 审查者：job `hub-14-mx73emir` ／ session `session-58deb456-d2a7-4224-868e-98174e32285d` ／ tier `flash` ／ provider `yijing` ／ model `MiniMax-M3.1-Flash`
- 结果：fail → 交 root 处置；执行者定点修正 B-01..B-05 后重跑并产出 D02-review-2。G0 未宣告；本审批不启动 D03。
- 独立证据：
  - docker compose config 复跑 exit 0；解析后端口仅 127.0.0.1:8030/9030/8040；镜像 tag 无 latest
  - docker image inspect 取得 RepoDigest fe=bd0149d7…305c / be=10d282e1…9a11，与执行报告逐字节一致
  - SHOW FRONTENDS/SHOW BACKENDS 实测各 1 个 Alive=true，Version=doris-4.1.5-release-917b20be838
  - 本轮以唯一 label d02_review_6b05037a 从同网络 ETL runner 独立 Stream Load：Status=Success、NumberLoadedRows=3、TxnId=1007、服务端 Label 原样回显
  - 307 响应头 Location 指向 172.20.0.3:8040（= 本项目 commerce-doris-be 容器 IP），凭据仅发往自有 BE（凭据已打码）
  - commerce_app 对 d02_review_probe 与 d02_acceptance_probe 的 INSERT 均被拒（errCode=2 LOAD command denied），CREATE TABLE 亦被拒；SHOW GRANTS 仅 Select_priv
  - compose restart fe be 后 3+5 行俱在；再经 down（不加 -v）+ up -d 容器重建后 3+5 行仍俱在，卷内 83.6M/504K 实际落盘
  - 凭据明文扫描 51 个文件 0 命中；git check-ignore 确认 .env.local 被忽略；示例配置三项口令为空
  - 17 个非 commerce-doris 容器全部 Up 25h；D01-review-3 的 24 项指纹零漂移
  - 留档失败轮响应 Label=480992cc-e08f-4fe0-b121-045bb3e38dd2（UUID）与记录值 d02_smoke_20261203123935 互证 B-01
  - 在审批专用 DUPLICATE KEY 探针表以新 label 导入 1 行，COUNT(*) 3→4 后删除复原为 3，实证 B-05

### 第 2 轮 — D02-review-2 — `fail`

- 时间：2026-12-03T14:05+08:00
- 理由：第1轮 B-01..B-05 全部关闭且独立复跑验证；SA-1..SA-6 六项再次全部达成；因第2轮新增 B-06（仓库残留可鉴权 ETL 凭据，报告称『无真实令牌落盘』）与 B-07（FE 行为结论与自带归档物 FAILED 及实测 307 矛盾）判 fail
- 关闭：B-01, B-02, B-03, B-04, B-05
- 阻断 2 项（B-06, B-07）；非阻断 8 项（N-01, N-02, N-03, N-04, N-05, N-06, N-07, N-08）
- 检查：pass 15 ／ fail 3
- 审查者：job `hub-14-mx73emir` ／ session `session-58deb456-d2a7-4224-868e-98174e32285d` ／ tier `flash` ／ provider `yijing` ／ model `MiniMax-M3.1-Flash`
- 结果：fail → 交 root 处置；执行者定点更正 B-06/B-07（并一并处理 N-01/N-02）后重跑并产出 D02-review-3。G0 未宣告；本审批不启动 D03。
- 独立证据：
  - 执行者本轮新脚本以系统临时目录副本（输出目录改写至临时目录、探针表改名为 d02_review2_run_probe）连续运行 3 次：全部 exit 0、8/8 相位 pass、每次写入 5 行、每次 label 唯一且 sent==server、每次 restart_persist 5 行且 backends_alive=1、每次只读拒写成立 → B-05 关闭
  - 独立导入（http.client 直连 BE，不使用 curl，不复用其固定样本 label）：Status=Success、label 回显一致、3 行、响应 18 字段
  - FE 行为 raw socket 实测（仅请求头）：带 Expect: 100-continue → 307 + Location 主机/端口/路径均指向自有 BE（172.20.0.3:8040）、Location 携带 userinfo；不带 Expect → 200 + 59 字节 FAILED 信封；其自带归档 d02_streamload_resp_fe.json 内容同为 FAILED
  - argv 凭据卫生静态核查：-e AUTH_HEADER / -e MYSQL_PWD / MYSQL_PWD / -H Authorization 均为 0 处；auth 仅经 curl --config stdin（2 处）；location-trusted 0 处
  - 全仓 88 文件凭据扫描：明文口令 0 命中；base64 令牌命中 2 处（d02_be_cfg_wire.cfg / d02_be_cfg_wire2.cfg），解码后等于当前 ETL 口令且以该口令连接 commerce_dw 成功（仅输出布尔值）
  - 旧证据链：review1_snapshot 4 个文件 sha256 与 D02-review-1.fingerprints 逐字节一致；执行者三轮证据 run1(13:30:40 pass) / final(13:34:43 pass) / prev(13:34:17 fail) 均在盘
  - 阶段验收复算：SHOW FRONTENDS/BACKENDS 各 1 Alive=true、版本 doris-4.1.5-release-917b20be838；镜像 RepoDigest 未变；compose 仅 127.0.0.1 绑定、固定 tag；commerce_app 在 commerce_dw 两张探针表 INSERT 均 DENIED 且 GRANT 仅 Select_priv；17 个既有容器 Up；D01-review-3 的 24 项指纹零漂移

### 第 3 轮 — D02-review-3 — `fail`

- 时间：2026-12-03T14:40+08:00
- 理由：第2轮 B-06（凭据落盘）与 B-07（FE 结论/取证）的实质部分闭合并经独立复验；SA-1..SA-6 六项再次全部达成、脚本副本 3 次重跑全通过；因交付报告字段层存在 2 处硬矛盾（B-08 报告 path 与证据矛盾且并存旧 FE 结论并带不成立的『已移除』标记；B-09 归档响应哈希绑定陈旧）判 fail，均为纯文档订正类
- 关闭：B-01, B-02, B-03, B-04, B-05, B-06, B-07
- 阻断 2 项（B-08, B-09）；非阻断 9 项（N-01, N-02, N-03, N-04, N-05, N-06, N-07, N-08, N-09）
- 检查：pass 15 ／ fail 1
- 审查者：job `hub-14-mx73emir` ／ session `session-58deb456-d2a7-4224-868e-98174e32285d` ／ tier `flash` ／ provider `yijing` ／ model `MiniMax-M3.1-Flash`
- 结果：fail → 交 root 处置；执行者仅需订正执行报告字段（B-08/B-09，并一并处理 N-01/N-02）后产出 D02-review-4，无需重建环境或重跑功能验证。G0 未宣告；本审批不启动 D03。
- 独立证据：
  - 全仓 128 文件凭据扫描：明文口令命中 0；base64 'Basic' 命中 2 处且均不解码为 user:pass（第1轮失败响应的英文措辞）；交付物树内无任何可鉴权令牌
  - 脱敏链：d02_be_cfg_wire.cfg / d02_be_cfg_wire2.cfg 的脱敏前 hash（998d45e2… / 0b234f85…）与我方 D02-review-2 指纹逐字节一致，当前文件含 [REDACTED] 且无 Basic 块；当前 ETL/App 凭据连接成功
  - FE 独立复现（raw socket，仅发头）：307 + Location，六项校验全过，目标=自有 BE 172.20.0.3:8040、路径精确匹配、query/fragment 为空、携带 userinfo；沿该目标经宿主已发布映射导入 → Success / label 回显一致 / 3 行 / 响应 18 字段
  - 无-Expect 对照组：200 + 59 字节 FAILED 拒绝信封，body sha256 = 1b62c3c4… 与第2轮测量完全一致 → 订正后的 FE 结论可复现
  - 执行者本轮新脚本以系统临时目录副本连续 3 次运行：全部 exit 0、8/8 相位 pass、每次 5 行、label 逐次唯一、fe_probe_status=307、route=via_fe_307、raw_location_persisted=false、重启后 5 行且 BE 存活、只读拒写成立；执行者探针表复核后仍 5 行
  - argv 静态核查：-e AUTH_HEADER / -e MYSQL_PWD / -H Authorization / --location-trusted 均 0 处；认证仅经 curl --config stdin（2 处）
  - 归档 FE 探测头经扫描无 userinfo/凭据；原始 Location 未落盘
  - 证据链对账：review1_snapshot 4 文件 sha256 与 D02-review-1 指纹一致；b06 脱敏记录 pre-redact hash 与 D02-review-2 指纹一致；第2轮绑定的 9 个文件变更全部落在执行者声明的改动面内
  - 报告↔证据字段一致性矩阵：2 处硬矛盾（fixes.B-02.path vs 证据 path；fixes.B-03.sha256 vs 当前文件与证据 response_sha256），另 fe_proxy_observation_removed=true 而字段仍在、compact_addendum 与 failures_and_iterations_this_round 留旧结论、prior_review 仍指 D02-review-1
  - 阶段验收复算：1FE/1BE Alive=true、版本 doris-4.1.5-release-917b20be838、RepoDigest 未变、compose 仅 127.0.0.1、固定 tag；commerce_app 在 commerce_dw 两张专用探针表 INSERT 均 DENIED 且 GRANT 仅 Select_priv；17 个既有容器 Up；D01-review-3 的 24 项指纹零漂移

### 第 4 轮 — D02-review-4 — `pass`

- 时间：2026-12-03T15:05+08:00
- 理由：纯报告订正增量复审：先比对未变指纹（26 项中仅 execution_report.json/.md 变更，功能/环境/凭据/证据面全未变），据此复用第3轮已独立通过的功能与安全证据并按范围不重跑环境/导入/重启；B-08（唯一 FE 路线 + 陈旧字段与不成立标记清除）、B-09（归档响应 sha/bytes/18 字段三方一致）、N-01（run 映射单一权威且 5 轮逐条与归档相符）、N-02（prior_review 指向 D02-review-3）全部闭合；superseded 副本与第3轮指纹逐字节一致、凭据面无回归；7 条阻断全部闭合，无实质阻断，判 pass
- 关闭：B-01, B-02, B-03, B-04, B-05, B-06, B-07, B-08, B-09
- 阻断 0 项（无）；非阻断 9 项（N-01, N-02, N-03, N-04, N-05, N-06, N-07, N-08, N-09）
- 检查：pass 8 ／ fail 0
- 审查者：job `hub-14-mx73emir` ／ session `session-58deb456-d2a7-4224-868e-98174e32285d` ／ tier `flash` ／ provider `yijing` ／ model `MiniMax-M3.1-Flash`
- 结果：pass → D02 阶段验收通过（7 条阻断全部闭合）；G0 是否宣告与 D03 派发由 root 决定，本审批不宣告 G0、不启动 D03。若任何受审文件再变更，本 pass 不自动沿用。
- 独立证据：
  - 改动面比对：D02-review-3.fingerprints 的 26 项逐文件 sha256 复算 → 24 项完全一致，仅 execution_report.json（60834518…）与 .md（7AD3B970…）变更；脚本/环境/凭据/证据/产物零改动
  - B-08：报告与证据的路线取值集合大小=1（via_fe_307）；fixes.B-02.path/route、key_results.route 与 evidence.path/route 全等；fe_proxy_observation 及其 removed 标记、旧 note/root_compact_route、顶层 compact_addendum 均已不存在；『fixed_direct_be』字面 0 次；5 处『代理』提及全部处于否定/作废语境
  - B-09：报告 sha256=33f37ad9… 与磁盘实测 33F37AD9… 及 evidence.response_sha256 三方一致（大小写无关）；bytes 447=447；fields 集合与真实响应键集完全相等、fields_count=18；label=d02_smoke2_135932a801、TxnId=8014 相符
  - N-01：fixes.B-05.runs 数组已移除（仅剩 runs_reference 指向 n_items 唯一权威）；5 轮 run 的 started/finished/overall 逐条回读归档文件全部相符；失败轮存在且标注『不用于最终验收』；final_acceptance_run_only=r3_final 且其归档即当前 evidence
  - N-02：prior_review.review_id=D02-review-3、verdict=fail、blocking=[B-08,B-09]、closed_in_advance={B-06,B-07}、this_round_scope 已声明；第1轮遗留指针已清除
  - superseded 隔离：execution_report.review3_pre_correction.json/.md 的 sha256 与字节数与本方第3轮指纹完全一致；marker 列出历史副本并标注 superseded；review1_snapshot 四件与三轮 evidence 文件哈希未变
  - 凭据复扫 93 文件：明文口令命中 0；base64 token 命中 2 处均为第1轮失败响应英文措辞（不解码为 user:pass）；本轮新增/改写 3 个文件 token 命中 0
  - 只读环境复核：FE Alive=1 / BE Alive=1、Version=doris-4.1.5-release-917b20be838、commerce_dw.d02_acceptance_probe 仍 5 行、17 个既有容器全部 Up

---

## 11. 证据路径索引

**本审批记录**：`docs/implementation/reviews/D02_review.json`、`docs/implementation/reviews/D02_review.md`

**审查者临时核验产物**（系统临时目录，不入库）：
- `round4`：`C:\Users\ADMINI~1\AppData\Local\Temp\d02_review\r4_evidence.json`
- `round4_corrections`：`C:\Users\ADMINI~1\AppData\Local\Temp\d02_review\r4_corrections.json`
- 脚本：`C:\Users\ADMINI~1\AppData\Local\Temp\d02_review\verify_r4_diff.py`
- 脚本：`C:\Users\ADMINI~1\AppData\Local\Temp\d02_review\verify_r4.py`
- 脚本：`C:\Users\ADMINI~1\AppData\Local\Temp\d02_review\verify_r4b.py`

**受审产物**：
- `docs/implementation/D02/execution_report.json`
- `docs/implementation/D02/execution_report.md`
- `docs/implementation/D02/execution_report.review3_pre_correction.json`
- `docs/implementation/D02/execution_report.review3_pre_correction.md`
- `docs/implementation/D02/execution_report.review3_superseded_marker.json`
- `docs/implementation/D02/doris_smoke_evidence.json`
- `docs/implementation/D02/doris_smoke_evidence.prev.json`
- `docs/implementation/D02/doris_smoke_evidence.run1.json`
- `docs/implementation/D02/precondition_and_resources.json`
- `docs/implementation/D02/b06_residue_redaction_record.json`
- `docs/implementation/D02/b06_rescan_after.json`
- `docs/implementation/D02/artifacts/d02_sample.csv`
- `docs/implementation/D02/artifacts/d02_streamload_resp_be_direct.json`
- `docs/implementation/D02/artifacts/d02_streamload_resp_fe.json`
- `docs/implementation/D02/artifacts/d02_fe_probe_headers.txt`
- `docs/implementation/D02/artifacts/d02_be_cfg_wire.cfg`
- `docs/implementation/D02/artifacts/d02_be_cfg_wire2.cfg`
- `docs/implementation/D02/review1_snapshot/execution_report.review1.json`
- `docs/implementation/D02/review1_snapshot/execution_report.review1.md`
- `docs/implementation/D02/review1_snapshot/doris_smoke_evidence.review1.json`
- `docs/implementation/D02/review1_snapshot/doris_smoke_evidence.prev.review1.json`
- `deploy/doris/docker-compose.yml`
- `deploy/doris/conf/fe.conf`
- `deploy/doris/conf/be.conf`
- `deploy/doris/.gitignore`
- `config/doris.example.yaml`
- `scripts/smoke/doris_smoke.py`
- `docs/implementation/reviews/D01_review.json`
- `docs/implementation/runtime/D02_flash_review_dispatch.json`

**凭据处理**：真实口令只存在于被 git 忽略的 deploy/doris/.env.local；本记录与临时证据仅以布尔值/计数描述凭据状态，未写入任何令牌、口令或含 userinfo 的 Location 原文。

---

*仅审 D02；未修改执行产物；未启动 D03；未宣告 G0。本审批不宣告 G0，不启动下一阶段，不代表整个项目上线。*
