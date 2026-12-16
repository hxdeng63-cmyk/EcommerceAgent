# MC-07F revision3 执行报告 — 闭合 review2 F-B4r + root 升级 F-N2/F-N1，非空旧 alias 候选资格

- stage：`MC-07F/revision3`；producer_session：`session-b99909a4-f626-4589-ad20-0b92c54829a8`；actual_turn=19；self_approved=false；ready_for_review=true；stopped_writing=true
- scope `1b79a958…`（candidate grant，allow_final=false）/拒收件 `24f498b1…`/前字节 `a42f5559…` 匹配；9 existing 中 **7 改 2 不改**、无新文件；不可变见证零漂移；**root 独占 registry/adoption 文件均不存在，worker 未创建**；实际旧 5 alias/4 turn、原 v1 marker `fbd00b23…` 字节一致；R1/R2/oldC/root/KB 组件/两 guard/原 645/16 外部/原 48/U3 ledger/正式 inactive config 只读。
- **三列分报**：代码实现 ✅ ／ 候选真实资格 ✅ ／ **正式 default_activation=false**（默认 8/20）。F-B1/B2/B3 大部分/B5 按 SHA 复用独立证实。

## F-B4r（marker 是历史快照，不是整库不变量）
- **根因**：marker 以整库 alias DB SHA 作 live 校验 → 任何合法新 thread/alias 插入 → 全部 `CUTOVER_MARKER_ALIAS_DB_DRIFT`。
- **修复**：**谱系 marker v2**（独立命名 `default_bundle_cutover_lineage_v2.json`；冻结 v1 原样保留）：`alias_lineage`={thread→conv} 快照 + 旧 conv 目录；校验=旧映射**不被改变/丢失**、旧 conv 存在、roots==真实参数、config 绑定 v2 字节；**新增 alias 允许**；缺失/改旧映射/错 roots/绑定漂移→写入前拒；已 pin 恒旧 tuple。CLI：inventory 生成 v2（v1 缺才写、永不覆盖；幂等仍确保 v2；--reinventory 留档）；activate/dry-run 绑定 v2。
- **证据**：真实 API 单测——非空旧 alias 开局→旧 thread legacy；3 连续新 thread default pin 514；同 thread 下一 turn seq1；旧 pin/历史不变；故意改旧 mapping→`LINEAGE_ALIAS_MAPPING_CHANGED` 且未创建 conv；恢复后继续。负向：v2 缺失/篡改 roots/绑定 sha 不符→拒；v1 不改写。**live**：非空旧 alias 开局 A 20/20；old-thread 普通句 legacy succeeded；重启后 pin 恢复、old-thread pin 不变、新 thread kb514；alias 行 1→24。

## F-N2（root 升级为激活前条件）
- **根因**：legacy owner 下 signed parser 原生命中（客单价/aov_month/订单数/差评率/物流超时率/取消率）仍判 metric → DW_OWNER_MISMATCH。
- **修复**：`classify(owner_namespace)`：legacy owner 仅显式 `Mxx` 判 metric（旧 pin 下按已审 B2 拒）；其它普通词→原 legacy 支持路径（旧契约/真实任务链）。kb514 语义不变（显式 20+简单别名；M17/日期/params/forbidden 保真）。
- **证据**：7 个旧普通句经真实任务→legacy 链无 MISMATCH 无 alias_applied；显式 M01→failed（码在 task_status）。live old-thread 句 legacy succeeded。

## F-N1（最终 final 的 root 独占登记）
- **修复**：`validate_grant(final)`：verdict=='pass'、flags、final_tuple==ADOPTED、**final_source_bindings 完整覆盖 10 个 production runtime 源**、independent_review/scope path+sha256 真实、且 **`MC-07F_root_approval_registry.json` approvals 含该 grant canonical path+sha 的 pass entry**（绑定 scope/review/tuple/sources 一致）；避免自哈希循环；registry_path 仅 fixture 注入；可信边界=本机 root 操作员固定审批文件。
- **证据**：verdict refused+flags true→拒；未登记→拒；源缺 1→拒；review sha 不实→拒；登记绑定不一致→拒；生产 registry 不存在→拒；fixture 正向→final；真实 candidate scope→candidate（root_approved=false、8/20）。

## CAS 锁恢复
`_stale`：mtime 超 ∧ 持有者 pid 不可证存活 才回收；活持有者旧 mtime 不删（构造 mtime 反例）；不可证死保守视为存活。两子进程严格 parent/child 入口（child 在任何可能改 sys.argv 的 import 前判别并 sys.exit；≤2 子进程、timeout ≤30s）：B 赢 A 拒 final=赢家。

## 测试
cutover r3 **8/8**；isolation 8 + assembly 12 + selector 12 → owned **50/50**；受影响 legacy+coverage **95/95**；numeric/9CSV/M19/index800/39/原 48/工具 loop 按 SHA 引用。冻结 cold（E r3 7 + F r1 3 + F r2 3）字节一致；BATCH=revision3（guard 拒绝 MC-07E/implementation/revision2）。

## 候选真实资格（8774 本项目单进程，三次 start/stop 均释放）
非空旧 alias 开局 → inventory（v1 缺才写+v2）→ CLI activate（grant body+v2+CAS）→ **20 default-auto 20/20**（零模型；M18/M19 多行）→ old-thread 普通句 legacy → kb514 alias succeeded → 同 thread 下一 turn seq1 → **重启**同 roots：pin 恢复、old-thread legacy pin `4350b2c8…` 不变、新 thread kb514 → **1 次真实知识：model 1/1、retrieve 1/1**（历史 7/3+1/1 不抹，累计 9/5）→ recover→inactive（pins_rewritten=0）。mixed 旧复合经营仍待 M6-B5/RC，不假称成功。

## root 命令（本批未执行最终）
`inventory`（停写时；v1 不覆盖；生成 v2）／`dry-run`／`activate --final --root-grant …MC-07F_final_default_adoption.json --expected-sha256 <sha>`（需 root 先生成 final adoption + 审批登记）／`recover`（仅回 inactive）。

## 状态
code_implementation（F-B4r/N2/N1/CAS）=true；candidate=A 20/20+old-thread+restart+knowledge ok；**default_activation=false**；default_coverage 8/20；local_release=false；full_project=false。已停写，交同独立 Pro actual7；不自发最终审批登记/全局激活/进入 M6。
