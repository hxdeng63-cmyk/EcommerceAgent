# M4-02 执行报告 v2 — B-01 定点返修 + NB01-06 收口

> 生成：2026-12-04T11:24:34+08:00｜`ready_for_review=true`（待 root 派原独立 flash 复审；未自批；不自解 hold、不开始 M4-03）
> 绑定：3 视图/授权/密码/base 契约口径/D6 核心/发布指针零改动；v1 报告已归档 superseded/。

## B-01 修复（唯一阻断）

- 模板 `m4_m13_global.sql` 排除数按 excluded_reason 直接计数（不再构造 eligible=1∧reason 互斥恒 0 式）；新增 `delivered_total`；实测 **96478 = 96470 + 8 + 0 + 0**（self-check 通过）
- `m4_oracle_crosscheck.py` C11 纳入 C03 exclusions 三列断言（{missing_delivered:8, missing_estimated:0, time_anomaly:0}）+ delivered_total==C02 orders；重跑 **18/18 ok**（[m4_oracle_crosscheck.json](m4_oracle_crosscheck.json)）
- 未改：3 视图定义/commerce_m4_app 授权与密码/base 契约口径/64 保护基线/D6 事实列与发布指针

## NB01-06 收口

| NB | 收口 |
|---|---|
| 01 | 引擎 DELETE 语义以专用非空 fixture 实证：no-op（WHERE 1=0）OK；**非空行 DELETE/INSERT/UPDATE 均 denied（errno 1105）**；app 前后数据零变化；分层表述（应用层拒/引擎层 no-op 例外）；fixture 两表保留供 flash 复验、不入白名单、sentinel 可恢复 |
| 02 | MD 生成器溯源改为可核：生成器实存（Temp/m4_02_gen_report_v2.py），hash 已写入本 JSON artifacts |
| 03 | 安装证据与 MD 按『应用层拒 / 引擎层拒』两层表述 |
| 04 | 契约 account_policy 记录默认元数据面（mysql.user 可见、authentication_string 全空、SHOW GRANTS 不对称）；本轮不撤默认权 |
| 05 | 保护校验双口径：**64 条目 / 62 唯一路径**，0 mismatch / 0 missing |
| 06 | 契约 known_exception：D6 MAX 口径为真实缺陷单列治理跟踪；M4 重算正确但不称仓内已修复 |

## 能力证据（复用原 hash，未重跑探针/LLM/KB）

- 注册表重绑（契约措辞修订后 sha 更新）：schema/metrics v1；m4_index_version=m4-index-not-loaded
- Oracle 对照 18/18：M13 6534/96470（delivered_total 96478，exclusions 8/0/0）｜M15 98673/4.0864｜M16 全局 14494/98673｜C08 14139
- verify-only 探针 16/16（含原 D7 六端点原权、拒绝面、information_schema 过滤）
- 离线回归 22/22；保护 64 条目/62 唯一路径 0 mismatch

## 安全扫描链（无自指）

1. pre 固定集扫描 [security_scan.json](security_scan.json)：sha `e0c98b034fde6146…`、files=22、findings=0（含本轮新 Temp 工具 + 私有 M4 配置 secret 内存注册；不含当时尚不存在的最终报告）
2. 报告 v2 内嵌上件真实 sha+count（单一来源）
3. post 独立扫描 [publication_scan.json](publication_scan.json)：覆盖最终报告（含其 sha256 绑定）；hash 不反写报告

## 边界

- 未重装视图/未改 commerce_m4_app 密码与授权/未改 3 视图定义/base 契约口径/D6 核心/发布指针/gate
- G4 未放行；m4_v_review_evidence text/index 仍 NOT READY；不输出带评论证据的综合结论
- NB-01 引擎层 DELETE no-op 已实证并分层表述；M4-03 装载前后须复跑 DML 探针（当前无有效写路径，非阻断 hold）
- D6 事实列 MAX 口径缺陷单列治理跟踪（root 统筹），M4 不代改、不称仓内已修复
- fixture 两表不入应用白名单、不计业务样本；operator 已复核 sentinel 可恢复；保留供同一 flash 复验
- 不自审；不写 reviews/global；不开始 M4-03+

---

机器可读权威：[execution_report.json](execution_report.json)（本 MD 机械渲染；生成器 C:\Users\Administrator\AppData\Local\Temp\m4_02_gen_report_v2.py，sha256 `1706d6f69e102a5e…`——hash 同时在 JSON artifacts.generator_v2，可核）。
