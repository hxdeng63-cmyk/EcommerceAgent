# MC-07B2 revision3 续接要求（root协调记录，非审批）

- 当前作者 `session-b99909a4-f626-4589-ad20-0b92c54829a8` actual2 正在执行已唯一派发的 `MC-07B2_iso_repair_request.json`，不要重复派发。报告仅写 `MC-07B2/revision3`；先收实际停写/CLOSED2。
- 上次不同 Pro 备审 `session-cb43a812-8eb3-4d34-9993-3f1dd86506cc` actual1 已停写，125检查124通过、B1规范日期失效导致总体fail。真实业务核验可在非守卫AST不变时复用；下一次为该独立Pro actual2窄复审。
- 旧Flash38渠道已作废；原历史有效审批保持。是否仍运行以公共boundary为准，不声称已自动停止，不采用其本批结果。
- 原36冻结和89个备审指纹已签核于 `MC-07B2_recovery_review_root_verification.json`；原JSON缺顶层fingerprints，root以其artifacts及外部evidence_manifest实际指纹补证，原件不改。备审48份字节相同文件归档于 `docs/implementation/MC-07B2/independent_review_recovery`，另有reviews正式拷贝。
- 唯一源码演进权限为 `_validate` 的规范日期守卫及测试；修改前两源旧字节在 `MC-07B2_revision3_source/manifest.json`（SHA `2c1301d5ef8fabf700002f23acbe3d4efddb88bb5ee9ab7750b9b3c4c82f68ba`）。核历史36/89时，两条源码路径用这份精确旧字节见证，其他文件当前实核，不将已授权新源码差异误判为历史污染，也不 blanket 放行。
- 新源应除 `_validate` 与必要doc外AST相同，SQL/聚合/lineage/数值输出不改。原模块旧SHA `9a0f6ef8cf0ae1b948f23f19a588f7debc0f63f4c5748ebfebc9a75170bd9575`，旧测试 `8174c64730d6b52e06a63441ed2703f58849ffc96531bcb208434a086fc6d1b6`。
- 新负向核至少星期/紧凑ISO、M10/M11合法month形状，具体拒绝码且factory0，规范日期正常对照；复审只验受影响路径，不重跑51次业务矩阵/旧32/67/48。
- 原作者probe的六月未译PT假设和share合计1e-9阈值在新revision3修正；旧脚本/blocked结果原样保留。六月65行share总和0.9999999969来自Doris scale10，按原D07字面SQL/行数误差界核，不泛称浮点误差；M10参考SQL字面scale6截断不同于已签DWS10位，不能强迫产品降精度。
- 旧 `verify_mc07b2.py` 和 `verify_core8_recovery_review.py` 的live回合断言针对旧作者1/备审1，不能直接当revision3新门禁。应适配当前author2/reviewer2和精确旧字节见证后再冻结/派审；历史根签名与真实业务证据可复用。
- `adopt_core8_dispatch_registry20.py` 仍是未执行的旧草案。修复与独立审批通过前不得执行；通过后须适配新最终签收及回合再使用，不能从旧fail直接推进。
- 下一实现批建议新增registry20/query20组合已签8core+11v4+M19，旧engine/catalog/cli不改；这仍只是20只读面，默认聊天、FactGuard、KB版本和会话钉住另批。当前新增12查询已签、catalog11、default8/20，localrelease=false。
