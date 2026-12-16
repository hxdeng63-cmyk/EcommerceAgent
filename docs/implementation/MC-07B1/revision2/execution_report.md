# MC-07B1 revision2 执行报告（人读版）——两阻断定点修复（已停写）

- 身份：session-5cb03aa6-a334-4544-8668-8f3db16b5a6b（lead，pro，yijing/glm-5.3）。actual_turn=28。
- 门：review-1 fail（`08939468…`）+root 拒收（`b5c9734e…`）+两源归档（`80f6e210…`，当前文件=归档原件 `f8fcd601…`/`3d534175…` **实核相等后才动手**）+原 14 冻结（`65262337…` 未覆盖）复验一致。四形状真 SQL/分母/8 负向通过证据（Flash36）保留不重跑。

## B1（测试 live 写）✅ + 诚实披露

旧版 TestBindingGuards **确曾临时写真实规则文件**（篡改+tearDown 恢复）——越界如实承认；当前 SHA 已还原（`2127d8d5…`）但期间影响未知，不以字节恢复称从未越界。新 `TestBindingGuardsIsolated`：[revision2/testfixture](../../../Temp/mc_author/MC-07B1/revision2) 镜像根（字节副本相对路径树）+`patch Q.REPO`——**全部篡改仅在 fixture，零 live 写（含 tearDown）**；执行前源扫描证明（write/rmtree 目标全在 fixture 根）；运行后真件指纹保持。

## B2（journal 严格相等）✅

`_verify_chain`：journal **全文 sha256 严格等于** adoption SHA——不接受前缀命中/合法样子追加/垃圾追加/截断/同长篡改（错误码 `journal_sha_mismatch`，连接前 factory=0 四负向实测）；真实 canonical journal 只读（`0ae8a9a7…`=adoption 实测——正常路径仍过）；追加兼容须 root 另行版本化决定（本轮不做）。

## SQL 零变化证明

[function_diff_proof.json](../../../Temp/mc_author/MC-07B1/revision2/function_diff_proof.json)：AST 函数级源段 SHA vs 归档原件——**唯一变更函数=_verify_chain**（授权）；SQL 构造链 `_month_expr/_build_sqls/_run/query_m19` 双侧逐一相同。新文件 SHA `3b13988d…`。

## 测试与边界

仅本模块修复后 **22/22**（17 原语义+5 新：镜像 happy path 到达连接层/规则隔离篡改/journal 四负向）；未跑 32/67/48；数值按 Flash36 SHA 复用。**状态**：independent_approval_pending=true、m19_query_adopted=false、候选 11、默认 8/20、blocking_findings=[]。清单实算后停写，同 Flash37 只审两修复与受影响路径。
