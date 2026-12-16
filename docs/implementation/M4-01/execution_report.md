# M4-01 执行报告 v3 — NB01-07 定点收口（安全整改复审回合）

> 生成：2026-12-04T09:57:51+08:00｜`ready_for_review=true`（待 root 派同一独立 flash 做 NB 收口增量复审；未自批；不自解 hold）
> 仍仅 M4-01；v1/v2 报告已 superseded（见 superseded_reports/）；能力证据全部复用原文件 hash。

## Review 响应映射（M4-01-review-1）

| NB | 收口 |
|---|---|
| 01_PUBLICATION_ORDER | 已改为两遍式无自指链：pre 扫描固定集（固定运行产物+源码+全部自有 Temp 工具，Temp glob m4_01_*.py 含生成器各版与扫描脚本自身）→ security_scan.json 固定 → 报告 v3 引用其真实 sha256+files_scanned（取自文件单一来源）→ post 独立扫最终报… |
| 02_COUNT_SINGLE_SOURCE | 报告内 files_scanned/findings_count 直接取自 security_scan.json 文件内容，无手写常量 |
| 03_TEMP_GLOB | 扫描目标含 TEMP.glob('m4_01_*.py')（覆盖 gen_report v1/v2/v3 与扫描脚本自身）+ m4_*.sql |
| 04_ATTEMPTS_EVIDENCE | F3 重写：严格按 steps/p1_llm.json 可核字段（request_count=1）计本轮保留证据尝试=1；开发历史中另一次早期尝试（max_tokens=100 截断）产物已被同阶段重跑原地覆盖、无独立留存，不计入 attempts、不补跑不虚构；D07 calls=0=成功计数≠无尝试的限定保留 |
| 05_TERMINOLOGY | _sanitize 表述改为『JSON 类型约束 + string 键限定 + 敏感键名黑名单整键删除 + 未知对象固定占位』；正向字段提取为调用方逐字段显式实现（调用方白名单位点逐个标注：p2 盘点字段、p3 文档/chunk 字段、p4 doc-meta 已知键 getattr、_chunks_brief 检索字段… |
| 06_REGISTRY_PRECISION | SECRET_NAMED_KEY_RE 增配 NON_CREDENTIAL_KEY_RE 排除（limit/mode/timeout/budget/count/max_tokens/interval）——RERANK_TOKEN_LIMIT_MODE/MAX_TOKENS 不再注册；ACCESS_TOKEN/SERVI… |
| 07_BINARY_GREP_DIAGNOSTIC | 服务端二进制 grep 计数降级为诊断性观察（非能力权威），逐条给出命令原文与本方观测数，并并列记录审批者独立口径（9/23/36，NB-07）；权威版本证据=容器 VERSION 文件+image RepoDigest+live API 行为 |
| 08_BOUNDARY_KEPT | 凭据扫描固有限制原样保留（accepted-boundary），不宣称消除 |
| NB-08 | 固有限制保留（accepted-boundary），不宣称消除 |

## 出版扫描链（无自指）

1. **pre 固定集扫描** → [security_scan.json](security_scan.json)：sha256 `1cb3727f509349b0…`、files_scanned=20、findings=0、scanned_at=2026-12-04T09:57:50+08:00（不含最终报告——执行时尚不存在，如实声明）
2. **报告 v3** 内嵌上件真实 sha256+count（单一来源，无手写常量）
3. **post 独立扫描** → [publication_scan.json](publication_scan.json)：覆盖最终报告 json/md，内含其真实 sha256 供独立绑定；其 hash 不反写报告（报告只写路径）

## 核心能力结论（证据复用，未重跑）

| # | 结论 | 状态 |
|---|---|---|
| F1 | D07 URLError 根因=注册表系统代理(127.0.0.1:7897)拦截 urllib 致 TLS EOF | 定位（审批者 R4-C03 一致） |
| F3 | LLM 连通探针：保留证据尝试=1（p1_llm.json request_count=1，200+意图匹配）；早期截断尝试为开发历史未留存、不计入；D07 calls=0=成功计数≠未尝试 | verified(探针级) |
| F5 | 维度三类：目录声明(非本机证据) / 观测映射维度 1024 / 实际存储向量长度 1024（len-only）；中→葡跨语言向量语义 | verified |
| F6 | Reranker 未配置未执行（optional，不编成功） | not_executed |
| F7 | document_ids=doc 级真实有效；metadata_condition inconclusive（本 build 不能用于 review 级硬过滤） | 判定 |

## 安全整改状态：selftest 8 项 all_pass=True（含 NB-06 注册表精度回归）；pre 扫描 findings=0；最终报告 0 匹配由 post 独立扫描验证；保护 64 指纹 all_ok=True

## 边界

- 未自解 M4_security_hold；未开始 M4-02+；未写 reviews/global HANDOFF/catalog
- 未连业务 Doris/原 MySQL；未建业务 view/账号/全量索引
- 未重建 dataset/doc/chunk（probe KB 保留 2 doc/3 chunk）；未重跑 LLM/服务探针（NB 收口仅为元数据与私有内存扫描）
- 未重算既有 probe 结果（steps 原文件 hash 不变；probe_results.json 仅聚合 bookkeeping 重生成，已如实披露）
- reranker 未执行（optional）；metadata_condition inconclusive 如实分列；NB-08 固有限制保留不宣称消除
- 未修改任何 protected 文件/原 KB/原数据/第三方或 provider 配置（64 指纹复用 turn2 复检 all_ok）
- 不自审；本报告不构成审批；不自解 hold

---

机器可读权威：[execution_report.json](execution_report.json)（本 MD 由其机械渲染；生成器 Temp/m4_01_gen_report_v3.py，hash 见 artifacts_current）。
