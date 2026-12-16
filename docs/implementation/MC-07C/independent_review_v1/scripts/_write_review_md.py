# -*- coding: utf-8 -*-
import io, os
md = """# MC-07C 独立评审（review_id: MC-07C-review-1）

- verdict: **pass**（仅统一只读面 registry20/query20；不是默认 chat20、不是 KB 新版本、不是完整 V1）
- stage: MC-07C / native_tier: flash / actual_turn: 1
- producer_session: session-b99909a4-f626-4589-ad20-0b92c54829a8（nativePro yijing/glm-5.4，actual_turn 3，已 CLOSED 停写）
- reviewer_session: 01a234d9-68b8-72f3-9b26-3458367cb12e（取自本 DSH 会话工作区路径；内核无自省 API，root 签收时请复核）
- 冻结锚：stopped_manifest 275949016d6d1dff...74293（18 文件）；scope 7a289a502930da86...c36152c；execution_report 149bdd15e235973a...7f28df

## 一、冻结核验（独立、精确字节）
- 3 个冻结文件 SHA256 精确匹配。
- stopped_manifest 内 18 个文件逐字节 SHA 全匹配；76 个 immutable witnesses 逐字节 SHA 全匹配（含 core8 bc70c72d...、engine a2ffcb7e...、catalog 3e7fd7b5...、m19_query 3b13988d...、M19 fact binding 67078697...、父 514 manifest bba39105...、MC-07A 正确引用 d692b367...）。
- 评审结束后终态复验 97 项（3+18+76）全部未变：本评审未改动任何 live 文件。

## 二、作者引用缺陷披露（非阻断）
作者 evidence_manifest 的 reused_references 含 1 条无效引用：`docs/implementation/MC07A/revision3/metric_wiring_matrix.json`（缺连字符）且 sha256=null。作者其余 15 条 reused_references、16 条 own_artifacts、5 条 new_files 全部 64hex 且字节匹配（37 条引用中 1 条无效，不能假称作者 metadata 全部 64hex 有效）。root 仅按 scope reference_clarifications 的唯一正确路径 `docs/implementation/MC-07A/revision3/metric_wiring_matrix.json`（SHA d692b3675dbc330796fbd02a8a38834bedc14a778fe7a42664d709c250622dd3，在 76 witnesses 内已核）解析。影响范围：该错误引用是纯引用，运行时源（registry20.py/query20.py）零处引用 evidence_manifest，不构成运行时 authority；已作非阻断发现披露，原作者件未改。

## 三、registry20 注册面独立审计（不依赖 loader 自检）
- 20 条唯一 code M01..M20，metric_id 唯一，backend 计数 8 core8 + 11 engine_v4 + 1 m19_query。
- 独立交叉三后端常量：core8（METRICS/GROUP_OK/UNIT）、catalog PROFILE_METRIC_SETS[v4] 与 EXPECTED_ENUM_SETS、m19（MEASURES/ALLOWED_SOURCE=rules_v2/UNAVAILABLE=rules_v1+human_gold/GROUPS/binding themes）——零漂移。
- 口径规则逐项确认：M07=m07_order_cancel_rate（取消率，ratio 非百分比）；M10/M11 默认 month（显式 group=scalar 被拒，绝不悄悄变月）；M15/M16 仅 scalar（显式 month 被拒）；M19 唯一 m19_query 入口；窗口契约 YYYY-MM-DD 右开 [start,end)。
- 信任根：代码内固定常量 ROOT_ADOPTED（scope/backends+adoptions/fact binding/父 514 manifest），注册表自称 SHA 不作信任依据（篡改自称 SHA 被拒）；不读 MC_ROOT_NEXT（源码仅 docstring 声明，无代码引用）；父 514 manifest 内容 vs binding parent 双向核对；m19 READY/journal 守卫由未变 m19_query.py SHA 复用并在实测中 fail-closed（lineage_mismatch 拒绝）。

## 四、隔离篡改拒绝（真实产品 load_registry20，副本在本 cwd）
16 例：clean 副本必须能载入（通过）；删指标/仅改 count/code 重复/M10 默认组改 scalar/M15 放开 month/M01 单位漂移/M19 source 加 rules_v1/后端 SHA 自称改/scope 自称改/加 M21 第二 m19/M19 theme 漂移/不可解析/文件缺失等全部以明确 Registry20Error 码拒绝。
**缺口（非阻断）**：向 core8/M19 条目 params 注入未知新参数名（如 "sql"）时 loader 不拒（param_enum_drift 只覆盖 SIGNED_ENUMS 内参数名；engine 条目由 EXPECTED_ENUM_SETS 交叉保护）。运行时影响：query20 _dispatch 对 core8 仅转发 M11 category、对 m19 仅转发 measure/theme/source，未知参数被静默丢弃，engine 条目另由后端自身枚举校验拒绝；live 注册表该参数面干净。已记为非阻断发现。

## 五、真实 DB 正向实测（31 例，非模拟）
- 20 个统一 facade 默认口径真实调用（2018-06 窗口）+ 9 个 variant（M19 coverage/theme/month、M03/M01/M13/M18 month、M11 category=UNKNOWN、M05 all_status、M12 natural_day）+ M19 双月。
- 每例同参直连后端（query_core8 / MetricEngine(profile=v4).query / query_m19）精确比较（仅剔时间/耗时字段）：31/31 完全相等；31/31 envelope JSON 可序列化（无 default= 兜底）；每次 facade 调用工厂建连恰好 1 次（逐调用透传）。
- 数值形状：Decimal 字符串保留（M05 "1012090.68"、M07 "0.002918...282147" 等）；NULL 约定保留（M01 denominator=null）；ratio 非百分比（M07 0.00291...）；M10 raw 环比带基期（prev_ym=2018-05，prev_amount=977544.69，comparable/full_in_sample 标志，mom_pct=-0.124257...）；M11 65 行分母恒为月总额 856077.86（筛行不减分母）；M18 scalar 4 行全保留（份额和恰为 1.0）；M19 scalar 8 行（2018-06）/7 行（2017-06）不切第一行；M19 coverage scalar 值在 coverage 键、rows=0 不伪造。
- 对照：2018-06 与作者已冻结探针逐值一致（coverage 278/2672/0.10404191616766467）；M19 2017-06 对照已签 M19_ADOPTED_FACT_BINDING_V1 june 真值 eligible=1428、labelled=139、coverage=0.09733893557422969 完全一致（旧签 June 真值是 2017-06 而非 2018-06，按双月分别核验）；多标签 sum>1 实证：2017-06 theme_share 和=147/139=1.0575539568345325（与 binding pairs=147 精确吻合），2018-06 和=1.0683453237410072，与已签后端 provenance 声明 multi_label_sum_may_exceed_one=true 一致。
- M19 语义：source 仅 rules_v2（rules_v1/human_gold 被拒 source_unavailable）；coverage 不当投诉率、规则未命中不当非投诉、不用人类 gold——后端 provenance 声明与 facade 单位标注一致。

## 六、负向与受控形状（42 负向 + 受控 6 例）
- 42 例负向全部拒绝且每例工厂调用数=0（校验先于连接）：周日期/紧凑/空/非法日/月串/斜杠/非字符串/None/倒序窗口/等值窗口、未知 code（M21/任意串/路径串/未知 metric_id）、未知参数（db/table/path/sql）、参数非 dict、M10/M11 scalar、M15/M16 month、M01 week/非串 group、M05/M12/M06/M19 枚举非法与注入、M11 category 注入与非白名单、factory=None/str/int。
- 后端拒绝映射：以 <backend>:<原码> 映射三类已验证（engine_v4:status_scope_illegal / m19_query:theme_invalid / core8_cand_adapter:window_invalid），非后端异常不映射原样传播。注：干净注册表下 facade 预校验与后端校验镜像一致，无法经 facade 自然触发后端映射拒绝；宽窗口（2018-01 至 2018-07，M03 month）被正常接受 6 行，已如实记录。
- 异常不吞为空成功：抛 RuntimeError 的工厂使 RuntimeError 原样传播（非空成功、非转 Refused）。
- 受控 DB-API 形状（合成连接，未标称真 DB）：M19 eligible=0 时 coverage 为 null、labelled=0 时 coverage 为 0.0（与已签空约定一致）、lineage 计数非 0 时 lineage_mismatch fail-closed、facade 信封如实呈现零 eligible coverage；M18 4 支付类型份额和=1.0；M11 全 65 行分母恒定。

## 七、加载/列举/CLI
- load_registry20 + list_codes + get_entry 零连接（工厂计数 0）；作者测试含 import 级守卫（装载期间禁 mysql/socket/requests/http import、factory 不得被调用）。
- CLI（venv python -B -m services.commerce_metric_expansion.query20）：--list exit0 计 20；M05 正向 exit0 带 provenance/raw_backend_result；M10 --group scalar exit2 refused=group_not_supported_for_metric；M19 --param source=rules_v1 exit2 refused=source_unavailable。
- 作者新 24 测试在进程内改 FIXTURE 到本 cwd 后 24/24 通过（首次 1 错为本评审 cwd 路径超过 Windows MAX_PATH 260 的环境限制：长 FIXTURE 路径 write_bytes ENOENT，缩短至 fx 目录后消失；与产品/测试无关，作者环境路径短不受影响）。

## 八、结论
- 通过范围：版本化 registry20（20 指标注册与机器校验）+ 统一只读 query20 facade（含 CLI），真实 DB 证据与已签后端逐值一致。
- local_default_metric_coverage 仍为 8/20；registry20_query_facade_implemented=true；default_chat20_implemented=false；local_release_approved=false；production_deployment_required=false；full_project_complete=false。
- blocking_findings：无。non_blocking_findings：2（loader 参数面缺口、作者 manifest 单条无效引用）。
- 本评审不重派任务、不改原作者件、不运行旧大套件；全部脚本/聚合结果/fixture 在本 cwd。
"""
with io.open(os.path.join(os.path.dirname(__file__), "..", "review.md"), "w", encoding="utf-8") as f:
    f.write(md)
print("review.md bytes:", os.path.getsize(os.path.join(os.path.dirname(__file__), "..", "review.md")))
