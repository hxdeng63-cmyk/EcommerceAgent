# MC-05 revision2 M19 建设方案（人读版）——三 BLOCK 逐条闭合

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=16。
- 状态：**PLAN_REVIEW_PENDING_NOT_EXECUTED**（零 DDL/DML/建库/导入）；首轮 plan/mention 试算原字节保留；本轮仅新增 revision2 文件。

## BLOCK-1 投诉语义（[rules_v2](../../../Temp/mc_author/MC-05/revision2/m19_complaint_rules_v2.json)）

- **M19 有效事实=有投诉信号的规则标签**（不更名/不缩资格）；mention 裸提及仅诊断分列（旧 8783/21.44% 按原 SHA 保留，不冒充投诉版）。
- 结构：require（负向短语）+ **require_groups**（组间 AND 共现：包装=包装词∧损坏词；退款=退款词∧负面标记）+ exclude（**仅本主题域**：sem atraso/sem defeito/bem embalado/ótimo atendimento/frete grátis…）；**'não recebi/não funciona' 本身是投诉信号**（否定例外）；不用全局 'não'——分域排除保同句其它真实投诉（fixture 验证）。评分不作资格过滤（不缩低分；高分配投诉信号不排除）。
- **fixture 16 条**：root 五反例全含（不生成投诉）+命中例+多主题/混合褒贬/否定例外/仅标题/空白（资格边界）——语义自检 **14/14 过**；合成非金标。
- **真实只读试算 v2**（全部重算）：全窗 40968 资格（=M20 primary）/**投诉 labelled 5079/coverage 12.40%**；**June 1428（正文口径，非 3440）**/139/9.73%；8 主题分布+pairs 5481 行；每主题 ≤1 条**脱敏真实样例**（≤90 字符/掩码/sha12 键，标机器规则分析非 gold）。

## BLOCK-2 构建/版本协议（可检验）

- **导入**：单条同步 INSERT INTO **每 build 不可变新表** SELECT（谓词=rules JSON 机械展开，展开器在案）；**原子性=DOC-CLAIMED**（官方口径）本地未测，不以 UNIQUE KEY 推断——故障恢复列 UNTESTED 留建设批。
- **命名公式**：派生库 `commerce_dw_cand_g514423729791_m19v1`；表 `dwd_rt_<ver>_<run12>`（≤64/合法字符）；行级绑定列 source/rules_version/**rules_sha256/build_run_id/upstream DV+manifest sha**——严格不可混版；root 的 stale-key 反例经"新 run 新表"消解（模拟验证）。
- **状态机**：BUILDING→IMPORTED→VERIFIED→**READY**（journal/manifest flip；表可见≠查询面允许）；UNKNOWN（超时）不可查→复核恢复；FAILED 保留证据不混查；同 run 重试同键覆盖幂等。
- **计划 CLI**（模块 PLANNED 未实现）：`--rules --mode dry_run|execute|verify --run-id --journal-dir`，默认 dry_run，derived-db 由公式计算不接受任意值——无省略号命令。
- **回退**：仅 DROP journal 证明属本批该 run 的派生表；证据保留；不碰原候选/其它版本/人工标签。

## BLOCK-3 canonical SQL（[完整 SQL 文件](../../../Temp/mc_author/MC-05/revision2/m19_canonical_sql_plan.sql)，非伪代码）

- S1/S2 share（scalar/month：月分母=窗口∩该月独立计算）+ S3/S4 coverage（分母=r 侧资格 DISTINCT 不被 join 缩；资格 0→NULL、分类 0→0.0）——r_elig 七重过滤 t_fact join 施窗；**无 40968 硬编码**（双窗实测 40968/1428）。
- **受控模拟**（sqlite 同构+纯内存状态机，与真实库严格分列）：R1{a,b}/R2{a}/R3 无标签→**a=100%/b=50%/和=150%；coverage=2/3** ✓；协议 6/6 ✓。

## 审批门与边界

Flash26 复核 M19 差异 → root 绑定 DDL/命名空间 → 另批建设。rules_v2 不称人工金标/无 accuracy 主张；M19 仍未实现不计 20/20。
