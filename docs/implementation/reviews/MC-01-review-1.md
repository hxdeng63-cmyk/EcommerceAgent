# MC-01 独立审批（MC-01-review-1）

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`，实际回合 **17**
- 作者会话：`session-5cb03aa6-a334-4544-8668-8f3db16b5a6b`，CLOSED **7**
- 报告：`docs/implementation/MC-01/execution_report.json`
  SHA256 `ab8533985aeceeaaff16ed20174d220f7b9d080214b1263dd42a70111ae805e3`
- 停写清单：`docs/implementation/runtime/MC-01_stopped_manifest.json`
  SHA256 `1b12533b82dce9768bc6e95485c8685b255f968c2e01c295cf1eb1ffd744e6d5`——**15 项逐一实算 0 缺漏**
- **判定：fail（1 项阻断：M12 证据归因错误）**——11 项指标定义与主值经独立复算全部成立；M19 缺口如实申报成立（列为数据建设前提而非质量缺陷）；fail 由 M12 自然日均值的总体归因错误导致。implemented_metric_coverage 维持 **8/20**；`activation_approved=false`；DV-04 release hold（RB-1/RB-2）不变。

## 一、通过的部分（独立实证）

- **主值复算 26/26 全符**（自有 SQL，只读候选库）：M03 110,197/2017-06 3,489+桥护栏 112,650 双向实测相等；M05 delivered 15,422,461.77/全状态 16,008,872.12/fact↔明细金额 0 差异；M06 双路 2,198,275.64 相等；M07 16/3,245；M08 93,358/3,076+**跨品类不可加 95,789>93,358（重叠 2,431）实测**；M09 58/3,076；M12 小时口径 301.3972h（96,470 单）=12.5582 天、负时长 0/null 8；M14 89,936/6,534/96,470（与 M13 同分母、互补恒等）；M17 提交日 452/3,440 vs 下单归属 3,250（差 190 实测）；M18 credit 12,101,094.88/boleto 2,769,932.58；M20 40,968/99,224+2017-06 1,428/3,440。证据：[independent_mc01_recompute.json](Temp/mc_review/MC-01/review1/independent_mc01_recompute.json)
- **M19 缺口如实成立**（author BLOCK-1 disposition=agree_blocking_keep）：全库 information_schema 扫描仅主库 `d02_acceptance_probe` 等 3 张探针表存在 `label` 列，实查值为合成探针标签（acceptance-alpha/beta/…），与投诉主题无关；候选 26 表无分类事实表；800 条 sanitized 索引文本是内容不是分类。**不强迫伪造 M19 数据**——缺口如实列为 `data_construction_prerequisites`，不作为工件质量缺陷。仅一处精度建议：报告注明 d02 probe label 列的辨析，杜绝后续误引。
- **M20 契约对照成立**：文本形态实测（空 58,247/空白 9/仅标题 1,729/有正文 40,968，合计 99,224 自洽）；title-only 排除为**显式申报的业务选择**（business_choice_declared），未静默换定义、未把索引 800 覆盖混入评论覆盖；字段日期归属（提交日）明确。
- **口径映射与不虚增**：registry（`e869e9d5…`）实有 9 metric_id；12 项全部保持设计工件口径，11 真实 SQL+M19 缺口声明保持，未虚增 20 上线。
- **28 条 SQL canonical 链**：run→fixups→final 三层原件保留；被替代的 M12 无状态过滤查询原样在档（恰构成本轮 fail 的证据链）。

## 二、阻断发现

### MC-01-BLOCK-2：M12 自然日均值 12.4973 的总体归因错误
- 报告 M12 `main_real` 声明 population=delivered AND delivered 非空 AND delivered>=purchase（96,470 单），并记『预计算自然日列均值 **12.4973**』，且将 12.5582 vs 12.4973 之差**全部**归因『自然日截断 vs 时间戳精确』。
- **作者自证矛盾**：同 population SQL（`metrics_run.json` `e0004b60…`）实际返回 **12.496848…**；`12.497336…` 实际来自**无状态过滤**的更宽总体（`metrics_fixups.json` `86d521f7…`，含取消等非 delivered 行）。
- 我方双口径独立复算（delivered+delivered 非空 / 排除集口径）均 = **12.4968**（96,470 行）——截断效应 ≈0.0614 天；12.4973 相对 12.4968 的 ≈0.0009 差是**未声明的总体差异**成分。属『用不同比较总体声称口径成立』。
- **最小修复**：M12 更正为双口径精确声明——①timestamp 口径 301.3972h=12.5582 天（96,470 单）；②自然日列 population 一致值 **12.4968**；12.4973 如保留须显式标注为『全状态独立变体』并单列；重述差值分解（截断≈0.0614 + 变体总体≈0.0009）；同步修正 batch C 验收基线值。

## 三、非阻断发现（随 BLOCK-2 同批订正）

1. **护栏数字总体标注缺失**：M05 voucher 5775/3866 与 M18 重叠 2,246 均为**全状态**总体（delivered 口径实测 5,493/3,679 与 2,182）——护栏语义成立，注册时须逐数字标注 population。
2. **M19 probe 表辨析**：见上。
3. **M20 建议补参考口径列**：『有任意评论（title 或正文）=42,697』供消费端选择。
4. **实施计划『纯追加』表述须补强**：追加即改 `commerce_metrics_v1.json` 整体 SHA——须旧字节见证+新版本生成（同 DV-04 state_pre 模式）；指标注册表在数据版本/派生知识/doris_client 白名单/Planner/API 的逐文件接入点须显式列出（当前泛称 registry/ads/dws）；每批验收顺序已列但基线值须随 BLOCK-2 更正。

## 局限

- 本审批不覆盖上线/生产激活；`activation_approved=false`；DV-04 release hold 不变；未开始 MC-02。
- 未重跑 53/48/既有 8 指标基线（SHA/数据版本一致按引用复用：DV-04 root adoption `54329d3f…`、review-2-corrected `bd607fc1…`、DV-02 候选 manifest `bba39105…`）。
- 只读真实数据库（显式库名）；未执行作者任何 setup/DDL/DML；无原评论内容/个人信息/凭据输出。
- 写入仅 `docs/implementation/reviews/MC-01-review-1.{json,md}` 与 `Temp/mc_review/MC-01/review1/**`；JSON 程序生成并经 object_pairs_hook 严格校验（无重复键、31 项指纹全实算纯 64 hex）。

**verdict=fail，STOP WRITING，CLOSED** —— 交作者按 MC-01-BLOCK-2 最小修复（M12 归因更正+护栏总体标注+计划文本补强）后复审；M19 数据建设须 root 另批授权，不因缺口本身否定其余 11 项工件。
