# MC-07B1 执行报告（人读版）——M19 只读查询模块真实实现（已停写送审）

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=27。
- 门：root 有限采纳（`491f13c2…`，仅 T2 独立施工）+scope（`c292506d…`）+唯一绑定（`67078697…`）复验一致。**本轮零改任何既有源/DB/服务**（仅两个新文件+MC-07B1 文档/Temp）。

## 公开接口（[m19_query.py](../../../services/commerce_metric_expansion/m19_query.py)）

`query_m19(measure∈{theme_share,coverage}, start, end, group∈{scalar,month}, theme?, source="rules_v2", connect_fn?)`；CLI `python -m services.commerce_metric_expansion.m19_query …`（实测 rc0/负向 rc2）。结果：share 行 `{result_index,theme,count,numerator,denominator,ratio}`+coverage 单列+完整 provenance（SQL 原文+sha/绑定元组/grain/window/filters/unit/空约定/非 gold 声明）。导入零连接。

## 语义与守卫

S1-S4 按已签合同（多标签和>100%、月分母独立、coverage 单列不用 join 子集、提交日右开窗）；空约定（空窗 NULL/labelled=0→0.0/share 分母 0 零行/月组契约）。**连接前全链守卫**：绑定 SHA 现算/父 manifest 字节+内容/规则 SHA/构建器 as-built/READY 精确内容/journal append-only 延伸（逐行前缀哈希复算）；参数层 Path/坏 str 均具体错误码；rules_v1/human_gold→`source_unavailable`；**不 glob READY/不收任意 SQL/db/table/path**；查询前 lineage 双守卫 fail-closed（同质+孤儿=0）。

## 验证（两层，数值全真实 SQL 现算）

- **单测 17/17**：守卫（计数器=0 证连接前拒；绑定篡改+原字节恢复）+合成 sqlite（R1{atraso,produto}/R2{atraso}/R3 未分类→**100%/50%/150%、coverage 2/3**；theme 不缩分母；空窗 NULL；0.0；lineage fail-closed——**声明合成非金标**）。
- **真实四形状全绿**（[real_probe_results.json](../../../Temp/mc_author/MC-07B1/real_probe_results.json)）：full 8 主题精确 **3279/1196/344/149/114/42/199/68**÷5079；coverage **5079/40968**；June **139/1428**+月主题对和 **147**；跨月 05/06/07 独立分母+右开边界；空窗 NULL；theme 过滤 **149/5079**。

## 过程缺陷（3 处如实）

sqlite 方言映射/9 列 INSERT 形状/coverage NULL 分支 float(None)/CLI 子进程参数笔误——全部修正记录。

## 状态

**m19_query_implemented（作者交付）=true；independent_approval_pending=true**；engine/bridge/默认入口接线未做（范围外）；候选 11 保持；local_default 8/20；blocking_findings=[]。清单逐项实算后停写，交同 Flash36 独立审（真实 SQL/数学分母/负向）——不先替自己审批。
