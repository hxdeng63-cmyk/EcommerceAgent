# DV-01 修订 3：闭合 root 预检——旧 loader / resolver 调用计划不可执行

- stage：DV-01（revision 3）　producer_session：session-417bdda1-37df-4c0c-a0fb-7da141c99185（glm-5.4 / pro）
- actual_turn：16（前轮实际 CLOSED15；会话公开采样「preparing turn 16」；以 root 公开 CLOSED 回合核验为准）。
- ready_for_review：true（未自批）。已停写。机器可读版：[execution_report.json](execution_report.json)；方案：[design_proposal.json](design_proposal.json)；指纹清单：[evidence_manifest.json](evidence_manifest.json)。

## 本修订做了什么、没做什么

- **只修订设计**。未执行任何新路径（revision2 也没有）。未写 SQL、未触碰 D06 文件、未起停服务、未提交 git。
- **复用、未重跑**：首版 13 条真实基线与独立复算（22/22）、revision2 的 M13 补证与 live DDL，SHA 原样复用。
- **新只读采证**：M4 corpus/index 的 pointer/gate/journal、KB gate、kb_manifest、m4/d07 注册表的本地文件（脱敏、记 bytes 与 SHA）；真实 Doris 一条聚合确认 M4 索引已上线。
- 旧目录原字节全部保留：revision2 的 8 个停写文件与 root 预检记录逐一相符。

root 预检指出两点：冻结的旧 loader 在写库前就自行派生旧目标；冻结的 resolver 要求 manifest 等于旧 identity。所以 revision2 的「装载后补 manifest」不可行，本版撤回。

## 一、冻结调用链的事实

- **loader** `etl/d06_load_doris.py` main：`check_root_hold` → `candidate_target` 派生旧 db/dv（L206，写库前）→ `--schema` 不等即拒 → `assert_target_writable`（连接前）→ root 建库/GRANT/复制主库 DDL → batch = raw16 + loader 自身字节 → 分 chunk `stream_load` → manifest 落盘。旧 CLI 不能接受外部 dv_ext；旧 manifest 的 identity 恒为旧 11 键。
- **resolver** `identity_d06.resolve_loaded_target`：要求 manifest.db / data_version 等于旧派生。拿 dv_ext manifest 调它必被拒。
- **DQ10** `d06_dq10.run_dq10`：`_bind` 走 `bind_manifest`，再用 subprocess 调旧 loader / transform CLI。

## 二、新 load_ext 入口：调用顺序与契约

文件 `etl/dwd_rep_d04/load_ext.py`（新）。先锁定三元组，再门禁，最后同一三元组贯穿装载、DDL、transport：

1. `check_root_hold`（复用）
2. 解析 `--generation`（枚举 primary / rehearsal_b）；不接受 `--schema` / `--db`
3. `identity_ext` 算出 dv_ext
4. `derive_generation_db(dv_ext, gen)` 锁定 target；断言匹配 `CAND_DB_RE`
5. **连接前门禁**：非主库；`assert_target_writable`；release state 合法；dv_ext ≠ active dv；候选库已存在且其 manifest 的 dv ≠ dv_ext → 判 dv12 碰撞拒绝
6. 三元组锁定为不可变
7. root 建库 / GRANT；22 个物理对象复用主库 live DDL，**dwd_fact_order 除外**——用候选 DDL 片段
8. batch = raw16 + sha(load_ext)[:8]；run_id 独立
9. 逐表 `convert_chunk` → `stream_load(db=target)`（复用）
10. manifest 由本链直接产生并原子写：target / dv_ext / generation / 11+3 identity 键（引用第 3 步结果，不重算）/ implementation_inputs / 九源 sha / label / chunk sha

旧 loader 字节不变、其 main 不被调用；不替换旧模块全局；不声称旧 main 能收外部目标。同源重跑：同 dv_ext → 同 target → 旧 label 幂等跳过。

## 三、identity_ext 与 verify_manifest_ext

`identity_ext.compute_data_version_ext`：取 `semantic_inputs` 的 11 个继承键，raw_snapshot 按旧规则，追加 3 个新键（新 transform / DDL 片段 / identity_ext 自身的真实字节 SHA）。15 键 vs 旧 12 键，同源同继承语义下新 dv 必不等于旧 dv。产物不进任何 identity 输入，无自引用。

`verify_manifest_ext(repo, manifest_path, *, expect_generation=None, cur_factory=None) -> VerifiedTarget`。只用允许复用的纯函数 `semantic_inputs` / `precheck_sources` / `derive_generation_db`，不调 `resolve_loaded_target` / `candidate_target` / `bind_manifest` / `_bind`，不造假旧 manifest。检查：代次合法；db == derive(dv_ext, gen)；data_version == dv_ext；缺键拒、未知键拒、逐键不等拒；九源实际 SHA；implementation_inputs 齐全；（可选连接后）PHYSICAL_23 真实落表；db ≠ active。

验收 9 项：同源新转换通过；旧 manifest（缺 3 新键）拒；缺任一键拒；多余键拒；关联错目标拒；假冒 active 目标拒（version_mismatch / missing keys / target_is_active）；九源漂移拒；确定性；落表不齐拒。

## 四、dq10_ext 与 release_ext

`dq10_ext.run_dq10_ext`：`verify_manifest_ext` → 复用 `select_physical_23` / `snapshot_all` / `diff_snapshots` / `key_metrics` / `run_subprocess` → **两次装载与两遍转换用 subprocess 明确指向新入口** `load_ext.py` 与 `transform_dwd_rep_d04.py`（不调 `loader_rerun_args` / `transform_pass_args` / 旧 CLI）→ 新增 DQ-DWD-REP 两项（候选 DWD 与 D04 差异 = 0；MAX 列与旧 active 原样一致）→ 产物写新路径，不进 identity。

`release_ext`：编排而非重写。复用 d06_release 的状态机、`rewrite_def_to_cand`、`fetch_view_defs`、recover 分类。只两处显式注入：bind → `verify_manifest_ext`；candidate → `derive(dv_ext, gen)` + `CAND_DB_RE`。

transform / DDL 片段 / identity_ext 的字节 SHA 进 dv_ext；load_ext / dq10_ext / release_ext 与渲染 SQL 的 SHA 记 implementation_inputs，不进产物哈希链。

## 五、M4 / KB 真实状态（订正 revision2）

revision2 说 M4 corpus/index 是 not-loaded / NOT READY——**错误**。本回合只读采证：

| 对象 | 真实状态 | 绑定 |
|---|---|---|
| corpus_pointer / gate | released / open，seq 1 | corpus_version `9b660bc6…`，text_rows 800，d6 dv = active |
| index_pointer / gate | released / open，seq 2 | index_version `b80e9cc0…`，binding `57ab2c07…`，800/800/800，d6 dv = active |
| KB gate / kb_manifest | open seq 4 | data_version = active；m4_index_observed = `b80e9cc0…` |
| live 视图 | index_ready 800 / text_ready 800，单一 index_version | — |

`m4_schema_registry.m4_index_version = 'm4-index-not-loaded'` 是过时静态字段，不能作依据。

版本链 d6_data_version → corpus_version → index_version → kb_manifest.m4_index_observed 全部绑定 active dv。这些都纳入切换验证列单（D06 五视图、M4 三视图、d07 视图与注册表、m4 注册表、corpus/index pointer+gate、KB gate+manifest）。任一无法重绑定，gate 保持 closed。

## 六、切换与回退

**切换 S0–S8** 全程 gate closed：预生成候选副本并对账 → gate 关 → journal **备份全部旧字节原文**（9 视图 live 定义、3 注册表、corpus/index pointer+gate、kb_manifest+gate、active_data_version）→ 切 4 直接视图 → 切 M4 三视图与 d07 → 写注册表与 pointer 新版 → **gate 仍关时**运维只读核 9 视图、八项指标、DWD-vs-D04、四个 gate 的 bound 字段 → 全部通过才写 pointer、released、gate 开 → 业务入口回归。

**回退 R1–R5**：按旧字节原文恢复（不由 hash 反推）；live 定义分类 old / new / unknown，unknown 拒覆盖；rolled_back → gate 开。核验全部相等才算「整套可读状态已还原」：9 视图 sha、11 个状态文件 sha、pointer sha、gate bound 字段、八项指标与 index_ready=800。旧绑定在回退核验通过前保持 closed，实际业务入口通过后才宣布恢复。

新 gate / marker 变更若影响旧 signed 状态，须后续另行精确授权，旧快照保留，本回合不触碰。

## 七、数字与指标

与 revision2 一致，本版不改：99,441 / 98,673 / 768；113 差异（全部 rep < MAX）；14,494 vs 14,437；bad_d04_good_max=57；547 多评论订单；M13 M4 资格 96,470 / 6,534 与 DWS 逐月一致；八项指标权威查询、粒度、误差边界见 revision2 方案 §4。

## 八、未执行、未覆盖

- 本版与 revision2 均未实际运行任何新路径；碰撞 / 停机 / 重跑 / 切换 / 回退为可测试设计。
- corpus/index 在 dv 切换下是重生成 pointer 还是需重建索引（800 条）未实测，列为阻断条件。
- NULL-answer-last / score_valid 语义分支未覆盖。
- 本回合 live 只读仅 1 条聚合查询；未重跑基线。

## 九、待 root 定稿

- load_ext / dq10_ext / release_ext 字节是否纳入 dv_ext（本设计：不纳入，仅记 implementation_inputs）
- corpus/index 重绑定方式
- GENERATIONS 是否扩展；候选验证客户端与候选模板副本是否可接受为新增旁路文件

## 收尾

写完即停。未写 SQL、未触碰 D06 文件、未起停服务、未提交 git。root 将送同一 DSH-flash 复审。
