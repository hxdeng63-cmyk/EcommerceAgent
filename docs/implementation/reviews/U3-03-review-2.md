# U3-03 正式复审（U3-03-review-2）

- 审批者会话：`session-a736fbed-11fa-490d-840c-f36d37b3afa3`，实际回合 **6**（与 root 绑定一致）
- 作者会话：`session-417bdda1-37df-4c0c-a0fb-7da141c99185`，producer_actual_closed_turn **9**（候选3；候选1/2 停写归档保留）
- 候选3 报告：`docs/implementation/U3-03/execution_report.json`
  SHA256 `d147e34ba783b093551447fd68bfb04287340708ab11f5ac0cc7b9980e99fa3d`（与 root 绑定一致）
- 停写清单：`docs/implementation/runtime/U3-03_review_stopped_candidate3/manifest.json`
  SHA256 `f319b99fcfe419baddfdfcf53d770e015df12b59280c06a424076c6fcaa3f564`（一致）
- **判定：pass（无阻断项）**——review1 三项阻断逐项重验修复成立。机器可读版见同目录 `U3-03-review-2.json`。

## review1 两处格式更正（附注；不改旧 review1）

1. review1 fingerprints 中 `ct_d0f9e60413554b82/report.json` 写作「见停写清单…c8db…」非纯 64 hex；实算值 = `c8db59eabb76552851011fd82479e83f5172923e423b8e87ef331ce4ecd26473`（本轮已实算确认）。
2. review1 `closed_at=05:00` 晚于 root 当时 04:49 的关闭核验——关闭时点以 root 公开核验为准。
   两项不影响 review1 的负面实证与 fail 结论，亦不继承为正式 pass 证据。

## 三项阻断逐项重验（全部通过）

1. **BLOCK-1（M13 身份来源域）**：重跑 review1 强旁路构造——原返回 OK 的「M13 无 component ratio 同值指向 U3-02 报告 M16 字段」现返回 **`M13_SOURCE_DOMAIN_TAMPERED`**；同值 decoy、字段缺失 decoy、带 component 改指 `cohort.rated_orders` 全部显式来源域拒绝（非因字段不存在或数不等）；合法 monthly M13 与真实 M16 cohort 引用不受影响。root `check_u3_03_source_scope.py` 复跑 5/5（positive_valid_reference=true 且 forged_accepted=false）。零分母如实不可用、M13/M16 互不依赖（回归覆盖）；M13 904/7288/0.1240 正确。
   证据：[m13_bypass_strong.json](Temp/u3_review/U3-03/m13_bypass_strong.json)、[u3_03_scope_20261213T050818.json](Temp/u3_root/u3_03_scope_20261213T050818.json)
2. **BLOCK-2（全期正向身份）**：仅 n 且无 SQL 身份的合成块不再判全期；states/window/嵌套 months 额外 scope 全部不判全期；root `check_u3_03_query_identity.py` 复跑 5/5（真实全期接受；SQL 身份缺失/自洽但错/n 与语句不一致均拒绝）；A1 报告 token `7c6601e3…` 与受控模板按 n 重建相等。月度/跨月/类别来源/Top-N 分母语义保留。
   证据：[root_concern_reproduction.json](Temp/u3_review/U3-03/root_concern_reproduction.json)、[u3_03_query_identity_20261213T050819.json](Temp/u3_root/u3_03_query_identity_20261213T050819.json)
3. **BLOCK-3（74/1273 订正）**：新独立脚本实际成功运行入 recheck2（旧脚本原样保留）：Top10 与 v2 A1 报告逐一相等、COUNT(\*)=1273（品类×月行）/COUNT(DISTINCT)=74/总额 13221498.11 分列、top1 share 0.0933、M13 904/7288→0.1240，7/7 通过；候选3 报告已订正、候选1 原件归档未改。
   证据：[independent_doris_recheck2.json](Temp/u3_review/U3-03/recheck2/independent_doris_recheck2.json)

## 其它独立核验

- **页面 v2（run_b）**：真实默认页面显示 TopN 每行「品类（行）」身份（health_beauty 等）与 M13 904/7288/0.1240；4 条提交（两次运行）全部 published/succeeded；run_a 页面截图/DOM/REST 原字节确不可恢复、仅服务端状态可恢复——作者未声称全原件保留，首轮 verify 的 1 项 false 原样保留（诚实披露成立）。
- **混合轮**：候选2 真实 A3 含 非同期/不作同期依据/全国口径≠Olist/非平台口径/局限/不作因果 全部条目标签；旧总标题「仅作同期背景」确在 40 字截断之后（旧检查漏检属实，已修）。我复跑作者格式重验工具至 recheck2 新目录：10/10（旧标题被命中、新标题中性、条目标签不误拒、URL 保留、数字与 guard 不变、草稿未发布）——为当前格式代码对既有真实工件的受控重验，非新实测，区分如实。
- **纪律面**：候选1 真实工件在当前 guard（38a2ebb6）下 69 行重验 all_pass；v2 bind_before/after 证实业务成绩来自候选2 源（runtime 36f73a70/response 8688ca49），候选3 仅文案+工具改动并以重验覆盖；定量主文只来自已验证事实、错误草稿降级、partial/failed 如实、白名单未放宽。
- **完整性**：`u3_gate.py` pass（645/48/历史审批/授权演进链）；U3-03 15 + U3-02 15 + U3-01 20 = **50 项 OK**；全部指纹实算纯 64 hex。

## 复审者过程披露

重跑 review1 两个自有复现脚本时覆盖了我在 review1 的两个自有输出 JSON（`root_concern_reproduction.json`/`m13_bypass_strong.json`；作者/root 文件未动，脚本未改）。旧内容已在 review1 以文字留存；现文件为新结果（修复后全部拒绝）并按新指纹收录。特此声明，不影响判定。

## 局限

- 候选3 中性化完整主答复未再经真实模型/浏览器（按授权受控重验覆盖）；下次真实混合轮自然覆盖。
- 页面 UI 既有 400 字截断，长混合答复研究段页面上部分展示（完整答复见 API 原件）。
- Top-N share 分母=全部品类总额来自受控模板定义（conservation_ok=null 如实）；冻结 RT-03 fact_binding 形状不一致仍 fail 保留。
- 未跑 full48；零分母/部分交付分支仅控制性验证。

## 收尾

- 写入仅 `docs/implementation/reviews/U3-03-review-2.{json,md}` 与 `Temp/u3_review/U3-03/recheck2/**`（root 控制件复跑新增时间戳输出在 Temp/u3_root/，未改脚本/历史）。
- 未改 review1/生产/作者报告/旧审批/645/48/root 台账；未起停服务；Doris 仅只读；未用额外真实模型。
- **verdict=pass，STOP WRITING，CLOSED** —— 待 root 复算指纹签收后推进 U3-04。
