# MC-04 revision2 执行报告（人读版）——root 两项缺陷修复

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=14。
- 门：root 拒收（cbfc8582…）/单一路径授权（308efad4…，仅 engine.py）/开发机范围（d41056c6…，无生产机部署要求）复验一致；Flash23 数值 pass 与全部旧工件原字节保留。

## ROOT-MC04-1：M12 支撑精度（真实成因更正）

- **撤回错误归因**：旧『双精度月累计舍入』不成立——真因是 **DB 定点 scale4 截断**（SUM(秒)/86400.0 → 1211491.2034，总秒被截到 4 位小数）；旧报告原字节保留，本报告如实更正。
- **修复**：SQL 只回**原始整数支撑**（ts=总秒、natural=整数总天，无 DB 除法）；total_days 由应用层 Decimal 精确生成。
- **真实验证**：总秒 **104672839978** 精确返回；total_days=`1211491.203449074074074074074`（×8640 0==总秒 逐位相等）；月度 Σ整数秒/Σn/86400 vs scalar **rel_diff=4.18e-17**（紧容差 1e-12，非放宽——剩余差异只是 scalar 本身 double 表示）；natural 整数总天 1205571。value/n/total_days 字段兼容，新增精确支撑字段。

## ROOT-MC04-2：provenance 如实

- M12 空窗：value=NULL 保留，**coalesced=false** + 显式 `avg_null_retained=true`（真实空窗实调 ✓）。
- A 批真补零（M06 空窗→'0'）仍 **true**；五个 ratio 零分母：value=NULL + `zero_denominator_null=true`，coalesced 恒 false；分子补 0 与主值 NULL 分开。全部经真实 query 装配路径（受控 fake 连接）测试。

## 其它 root 澄清项落实

- **Path 身份**：str 传入归一 Path 后受控拒绝（不再 AttributeError）——TestPathIdentity。
- **历史原文 SQL 比较**（非仅可编译）：新测试对 MC-04 末轮 attempt 的 provenance.sql 逐条比较——A/B/M14/M17/M20 **逐字节不变**（≥10 样本），M12 预期变更且历史样本在场佐证范围。

## 验证

unittest **54/54**（旧 44 零改动——`_avg_row` 兼容旧 fixture 签名，C16 未改）+ revision2 真实 **9/9**（单 attempt 一次全绿，逐调用落盘）。未重放旧 19 条/53/48。

## 状态

已采纳候选仍 **6 项**（M03/05/06/07/08/09）；MC-04 四项**待终签**；local/legacy 覆盖均 **8/20**；production_deployment_required=false；integration_pending=true；local_release_approved=false；activation_approved=false；不推进 M18/M19。blocking_findings=[]。清单逐项实算后停写，交同 Flash actual24。
