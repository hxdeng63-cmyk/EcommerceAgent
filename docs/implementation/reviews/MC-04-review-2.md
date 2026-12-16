# MC-04 修订复审（MC-04-review-2）— ROOT-MC04-1/2 修复定点复核

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`（CLOSED23 保留），本轮实际回合 **24**
- 作者会话：`session-5cb03aa6-a334-4544-8668-8f3db16b5a6b`，CLOSED **14**
- 报告：`docs/implementation/MC-04/revision2/execution_report.json`
  SHA256 `420a3f0ba821e96abbcc2b4612195398f67a75fcc2738f0faba53e4382f5ca65`
- 停写清单：`docs/implementation/runtime/MC-04_stopped_manifest_r2.json`
  SHA256 `04eceb1dc13821e2f4f69a43b00907b547fe12d10c4b14f3857413e30b7a14ee`——**86 项逐一实算 0 缺漏**
- **判定：pass（修复差异定点复核）**。首审数值 pass（actual23）原件保留；本批 M12/M14/M17/M20 待 root 终签后计入候选（当前 adopted=6 项）。`local_default_metric_coverage=8/20`、`production_metric_coverage=8/20`、`production_deployment_required=false`、`integration_pending=true`、`local_release_approved=false`、`activation_approved=false` 全部不变。机器可读版：同目录 `MC-04-review-2.json`（严格唯一键，34 项指纹全实算纯 64 hex）。

## 一、ROOT-MC04-1（M12 精确支撑）修复——独立 Decimal 逐位复核

- **自有 SQL 独立取得整数总秒=104,672,839,978 / n=96,470 / 整数自然日总天=1,205,571**（不经 /86400.0）。
- 新引擎真实调用：M12 full ts **total_seconds=104,672,839,978（整数，与我独立 SQL 逐位相等）**；total_days=1211491.203449074074…（应用层 Decimal 全精度）；**Decimal 精确往返：total_days×86400==总秒（逐位相等）**；natural 整数总天精确。
- **月加权 Decimal 重聚合**：Σ月整数秒/Σ月n/86400 vs scalar 相对差 **4.18e-17**（紧容差 1e-12 内，非放宽容差）；SQL 不含 DB 端除法（单测断言）；成因归因已更正为『DB DECIMAL 固定 scale 截断』并撤回『双精度累计舍入』（旧报告原字节保留）。
- batch C 验收基线改为双口径分列（ts 12.5582…/自然日 12.4968…，96,470）；宽总体 12.4973… 仅诊断变体不入验收。
- 证据：[independent_mc04_r2_verify.json](Temp/mc_review/MC-04/review2/independent_mc04_r2_verify.json) E_m12_precision 段。

## 二、ROOT-MC04-2（NULL 标记三族）修复——真实调用核验

- **M12 空窗**（真实 2019-01）：value=NULL / n=0 / total_days='0' / `empty_set_coalesced_per_contract=false` / `avg_null_retained=true` ✓。
- **ratio 零分母**（M07 空窗）：value=NULL / `zero_denominator_null=true` / coalesced=false ✓——ratio 未被谎标 coalesced。
- **A 批 SUM 真补零**（M06 空窗）：value='0' / coalesced=true ✓（真实补零如实）。
- 受控 cursor fixture 经真实 query/_avg_row 装配路径（非复制算法唯一验证）。

## 三、上轮证据澄清处置

1. **wrong_warehouse_identity 签名误用**：本轮先建自有 spoofed v3 fixture（physical_db=commerce_dw），**传 Path 与 str 两种形态**+计数 factory——均 `REFUSED CatalogError:identity_mismatch`（str 已归一 Path，不再 AttributeError；新增 TestPathIdentity）；**负向期间 factory=0**。上轮 9 用例分列为：8 个真实业务拒绝（独立拒绝码在档）+1 个签名误用（不计守卫证明）。
2. **历史 SQL 逐字节**：无 DB 直接读取 MC-02 cli_log（14 条 stdout JSON 含 provenance.sql）与 MC-03 最终 B 调用 attempt（stdout provenance.sql），与当前适用 profile 重编译**逐条比对 SQL 原文/hash/params/窗口**并持久化——**25/25 逐字节相等**、changed=[]、无空档；作者修复仅 M12 SQL 变更（历史样本在场佐证），A/B/M14/M17/M20 模板不变；不把非空当不变。

## 四、测试与边界

- 54/54 单测 OK（旧 44 原样 + 新 10：精确支撑 Decimal 往返/月加权精确/SQL 无 DB 除法/natural 整数/空窗 provenance 三族/历史原文比较/Path 身份）；旧 C16 零改动靠 `_avg_row` 兼容签名通过。
- revision2 真实 9/9 单 attempt 全绿；本轮仅复核受影响值（M12 双口径+month+空窗、M07/M06 空窗），其余按 SHA 引用。
- 变更面=engine.py 单一路径（旧字节见证 308efad4…）+新测试文件+revision2 文档；v1/v2/v3 catalog、旧 A/B/C 测试、protected645/注册表/入口零触碰。

## 局限

- 本 pass 限 revision2 修复差异；MC-04 数值 pass 原件保留；M12/M14/M17/M20 待 root 终签后计入候选。
- `integration_pending=true`、`local_release_approved=false`、`activation_approved=false`——默认入口 20/20、真实检索、版本组合与回退仍必做；DV-04 release hold 不变；生产部署/DNS 韧性非本机版本前置。
- 历史 M09 NULL 组潜在缺陷继续按固定 DV 空键 0 限制（MC-03 supplement 记录的未来数据前提）；本批不谎称通用 NULL 排除。
- 未重跑旧 53/48/28/首审 19 调用（SHA 引用）；实库仅显式候选库 SELECT；负向 fixture 全内存/自有目录；无凭据/PII 输出。
- 写入仅 `docs/implementation/reviews/MC-04-review-2.{json,md}` 与 `Temp/mc_review/MC-04/review2/**`。

**verdict=pass，STOP WRITING，CLOSED** —— 待 root 实算指纹签收后再下一批。
