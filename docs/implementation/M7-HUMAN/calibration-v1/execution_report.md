# execution_report — m7_human_calibration_v1

- status: **ready_for_review** · stopped_writing: True · self_review: not_self_reviewed_passed（本 agent 不自审通过；待独立原生 Flash 只读核）
- 身份：human_confirmed=False · gold_status=AWAITING_HUMAN_INPUT · agent_prepared=True · exposed_cases=True · counts_as_heldout=False
- agent: name=lead · session_id=session-bd57f5c9-1a7c-4b81-a7d6-e77d0b5944b6 · provider=None · model=None · tier=None · actual_turn=None
  - session_id/profile 来自宿主环境变量 DSH_*（已核）；provider/model/tier/actual_turn 未经参数传入时为 null，由 root 根据 job 记录填写，不伪造。
- 选择计数：items=12 · pairs=4 · per_pair={'P1': 3, 'P2': 3, 'P3': 3, 'P4': 3} · 译文=12 · 截断=0 · 掩码=0
- 输入 SHA：构建前后一致=True · finalize 复核一致=True
- 检查：CSV 人工字段全空=True · CSV BOM=True · packet.json 人工字段全 null=True · 旧判断泄露检查通过=True（比对 87 条 judgment.reason 与 0 条非引用原文的 judgment.evidence；另 30 条 evidence 为评论原文逐字引用，与白名单正文重合，不作比对）
- 边界：本包是已暴露校准样例确认包，不是独立留出集/盲评；后续真正未暴露留出集另建。；本包不含任何人工标签；人工确认须由实际人员回复，由后续 root 记录原文/时间/包 SHA。；本包不含任何新 SQL 数值 gold；SQL 数值正确性属于独立源 oracle。；本包不代表 V1/M7 完成或通过；human_gold 尚不可用。

输出字节与 SHA 见 evidence_manifest.json（execution_report 自身由 evidence_manifest 记录）。
