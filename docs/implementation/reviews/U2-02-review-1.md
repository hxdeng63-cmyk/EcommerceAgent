# U2-02-review-1（CE-03 品类贡献/月份范围/完整数字回复 · verdict: **fail**）

- reviewer: C · session-39801f0a-6649-41a9-829c-9761c8871f5c · flash · actual_review_turn=20
- executor: session-a7d460d9 真实 CLOSED13 · 报告 16768B sha=138c9129f7d635823fdd596cf7f53ef18acb9c8603ac17386e1eb460c0fcf7c3（实算一致）
- **blocking=1（U2-02-R1-B1）：verify_fact 未强制 category 身份与单位-行类型绑定——派发四专项负控全部放行（复现于真实最终套件报告 ce03_run1）**：
  1. 品类身份改 health_beauty→health_care（同行同值同 locator）→ ok=True
  2. amount 行 106745.72 声明 ratio → ok=True（金额以占比发布获守卫背书）
  3. share 行 0.1247 声明 BRL → ok=True（占比小数以金额发布获守卫背书）
  4. share 0.1247 直接贴 % （未 ×100 换算）→ ok=True
  - FactRef.category 已新增但 verify_fact 从不与 source_field 定位行的 category 列比对；CANONICAL_UNITS[m11]={share,ratio,%,BRL} 仅查宽集合无行类型纪律；作者 20 探针无此类负控。证据：evidence/neg_control_result.json（all_dispatch_negatives_rejected=false）
  - 修复面：**全部在既有五路径授权+新 helper 内**（fact_guard 定位行对象比对 CATEGORY_MISMATCH+单位与行语义一致；response/projection 不预填验证盲区），无需新增授权；修后四负控须被拒并复跑 CE03/MT05/RT01
- **修复主体真实且经独立双面核验**（不因 B1 否定）：
  - 范围：目录键 category_month_2018_06（month_pair_compare a=b 同月收敛，零新SQL）；plan d07=category_month_2018_06 3/3；新报告无 7 月值（无越范围执行、无事后删行）
  - 守恒：HTTP 133 行全 verification_ok，65 m11 BRL 行 Decimal 和==856077.86 精确（×3）；133/133 HTTP 行对盘 locator Decimal 同源比对 0 mismatch；投影 conservation exact_match=True
  - HTTP 数字可见：guard.core_numbers 携带 category/source_field/child/report_sha/verification_ok（router 授权申请判定=本轮无需动 API，NF2）
  - 原失败报告负控：scope_expanded=True 如实、零 7 月绑定、pair refs PERIOD 拒
  - MT05 澄清门未退化（我 E2E T1 awaiting→T2 真实任务）；RT01 数值面未退化（4 行 published）
- **known_scorer_gaps 独立确认**（评分器侧，如实申报不改判）：walker 于原失败报告=120705943.60 精确复现；于新单月报告=113002277.52=856077.86×132（month_total 列被深求和）→ parts_equal_total 在 walker 语义下数学不可满足（除非删列改写原报告=禁止）；rate4 12.4692 两报告均缺（分数形态 share，×100 形态需动冻结 M5 格式=所有权外）——评分口径修订归 root
- 分母账（NF1）：三树各 5 run=6 turn-records（最终 6/6 绿；T162806 4 败、T163300 3 败如实保留）——作者"11"与树内容不符，树为准
- baseline 645+9 exit 0 本轮；fingerprints=272 纯路径全对盘（24 changed_files+三树 231 文件+5 归档+本轮全部原始证据）
- written_at: 2026-12-10T16:57:04+08:00

—— Reviewer C · flash · turn20 · 停写
