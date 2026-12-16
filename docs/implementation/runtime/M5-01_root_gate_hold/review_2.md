# M5-01 独立复审（review-2，B-1 修复验证）

- review_id：**M5-01-review-2**（权威=同目录 M5-01_review.json；本 MD 同源）
- 审定时间：2026-12-04T19:57:30Z；绑定本轮报告 execution_report.json = `1d4657b8f1142dc0f5e18ba5a929b76cb6627cb7353d65ec850bb3573964aeea`（17807B，==root 指定值）
- 审批者：同回执 hub-11-mx9dudsw / session-49fd7827… 续审（无新 spawn job）；作者=执行者 session-598c98bb…（closed turn=23）；review-1 原字节已入 `reviews/history/M5-01_review_1.*`（字节等同）

## verdict：**pass**（B-1 真实关闭，无剩余真实阻断）

## B-1 关闭的独立实核（非仅采作者改字串）
1. **源级分离**：`m5_build_entries.py`（9dfe41dc…）对 readiness 条目渲染为【历史状态——截至 registry captured_at=2026-12-04T12:59:40+08:00】+【当前事实（pointer seq=2/b80e9cc0…/800 含 source sha、实时只读观测带 observed_at、G4/交付状态含 M4-06 992f0827… 与 delivery summary 9f213b73…）】+显式禁令行；versions 增加 `registry_captured_at`；构建器内置护栏——实测 index_ready/text_ready ≠ pointer 期望 800 即 exit 1（不是只改文案）。
2. **远端唯一替换**：journal seq4（v1 三行字节级前缀保真）=1 stray 删+1 chunk 增、0 docs/datasets；current binding 同 doc（9ad8b4a0…）新 chunk（a129390f…）新 sha（dc19600e…）。
3. **回读实测**：本审真实检索 readiness 定义问题 → top1=该条目，返回正文 body sha==manifest==binding 三重一致；逐行扫描确认『NOT READY/空表/G4 未放行』仅存在于显式历史语境行。
4. **现实独立确认**：本审只读实测 `index_ready=1→800、text_ready=1→800`（19:55:19Z），与 pointer（1dd2efcd…零漂移，expected 800）、M4-06 `g4_all_pass=true`（9/9）、M4 交付 summary 全 pass 一致。

## 修复精确性与不变面
- **28 条目恰 1 条变更**（readiness），其余 27 条 content sha 与 v1 逐条相同；binding `00068f18…` 复算吻合；manifest `6fc93719…`==current==journal seq4。
- **变更范围**：before_repair 快照 37 件 vs 当前=恰 18 件修复域变更，其余 19 件零漂移（reader 未动、00 三契约+样例、冻结 cases/oracles 全部原样）。
- **v1 原字节双保留**：`Temp/m5_01_repair_v2/archive_v1/`（18 件+archive_index，绑定 9 件逐一吻合）+root 快照 `M5_snapshots/M5-01/before_repair_review1`；journal v1=新 journal 字节级前缀；新旧事实零混用。
- **状态机**：seq 1→4 单调；current/gate/manifest/binding 交叉一致；修复后重发布 already_current（remote_mutations=0）；旧 5 dataset+M4 800/800 与 turn21 逐项一致；baseline93 零漂移。
- **受影响验证**：离线 **12/12** 独立复跑（含 NB-3 新用例：多 good → CHUNK_RECONCILE_FAILED 不删不加）；新真实检索 3 问全 sha 回核（不跑正式 40）；未变源核 SHA 复用。
- **安全**：远端变更全列（POST chunks=1/DELETE=1/其余 0）；一次 body 形态错的 DELETE 被回读捕获 fail-closed（真实史实，恰证机制有效）；security 0 findings；publication_scan 绑定当前报告。

## NB 处置
- NB-1/NB-2/NB-3/NB-4 **closed_verified**（措辞订正与实测一致；代理读 n==800 且强度声明如实；多 good 用例真实拒绝；采样语义注明）。
- NB-5 维持原级 informational（current→gate 窗口 fail-closed，安全方向）。
- 新增 NB-6（low，装饰性）：契约样例 record_type 注释仍写 seq=3/19:31Z（权威 provenance 已是 seq=4）；v2 观测时间戳 19:48:44（命令行）与 19:49:01（manifest）为多轮运行记账差异、数值一致。不阻断，建议下次再生成顺手订正。

## 分列
- 本审真实调用：Doris 只读 SELECT 2 + 检索 3 问（零变更）；模拟仅离线 12 测试；新跑=变更件全算+复跑，复用（核 SHA 后）=review-1 未变项/turn21/M4 冻结锚/baseline93/00 契约/冻结 cases。只写了隔离 Temp（m5_01_pro_review_r2）与 reviews（history 归档+本审文件），未触作者产物/远端数据。

—— 独立审批者（hub-11-mx9dudsw / session-49fd7827…），2026-12-04T19:57:30Z；完成与放行由 root 裁定。
