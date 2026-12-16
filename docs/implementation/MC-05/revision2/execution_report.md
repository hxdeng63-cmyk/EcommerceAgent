# MC-05 revision2 执行报告（人读版）——M19 方案三 BLOCK 闭合

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=16。
- 门：首审（34ada33c…，m18_runtime=pass/m19_plan=fail）+ root 拒收（b3737acc…）+ 停写清单（331ff029…）+ 受控反例（092cf455…）+ 开发机范围（d41056c6…）复验一致。
- **零源演进**：M18/package/catalog/tests/首轮工件全部现字节保持；不重跑 M18 实库与 67 测试（证据按 Flash25 通过的固定 SHA 复用）。

## BLOCK-1（投诉语义）✅ 闭合

[rules_v2](../../../Temp/mc_author/MC-05/revision2/m19_complaint_rules_v2.json)：require+**组共现**+**分域排除**+否定例外（'não recebi/não funciona' 即投诉）+评分不缩资格；root 五反例全过（fixture 16 条，自检 14/14）。**真实只读试算 v2 全部重算**：全窗 40968/**5079/12.40%**；June **1428**（正文口径）/139/9.73%；mention 旧层（8783/21.44%）原 SHA 保留为诊断。脱敏真实样例（≤90 字符/掩码/sha12，机器分析标注）。

## BLOCK-2（构建协议）✅ 闭合

每 build **不可变新表**（stale-key 反例消解）；命名公式+行级 rules_sha/run/upstream 绑定列；状态机（先核查再 READY；表可见≠manifest 生效；UNKNOWN 复核恢复；FAILED 证据保留）；原子性 **DOC-CLAIMED**（UNTESTED 留建设批）；完整计划 CLI 参数（无省略号）；精确回退。协议模拟 6/6。

## BLOCK-3（canonical SQL）✅ 闭合

[完整 SQL 文件](../../../Temp/mc_author/MC-05/revision2/m19_canonical_sql_plan.sql)：S1-S4 四形状（share/coverage×scalar/month）+构建 DDL/INSERT 展开/回退；r_elig 七重过滤、月分母独立、coverage 不被 join 缩、**无 40968 硬编码**。sqlite 同构模拟：**a=100%/b=50%/和=150%、coverage=2/3** ✓（受控合成，与真实库严格分列）。

## 过程缺陷（如实）

rules v1→v2 三处语义缺陷被 fixture/试算捕获修复（embalagem 组共现重设计+裸 quebrado 归属对齐 root 原判；anuncio 补词；pagamento 实测稀少后改组共现=199）；trial 脚本一处缩进事故运行前修复。

## 状态

**m19_implemented=false / m19_ddl_executed=false**；M18 不变（首审 pass）；累计候选 11；local/legacy **8/20**；production_deployment_required=false；integration_pending=true；local_release_approved=false；activation_approved=false；blocking_findings=[]。清单逐项实算后停写，同 Flash actual26 复核 M19 差异，不启动建设。
