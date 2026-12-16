# U2-04 正式48执行报告（turn40——限流恢复后原48复验，acceptance_pass=true）

- run_dir=formal_20261212T131922（root预绑定+root节奏控制入口唯一一次；48/48执行0skip0error exit0）；**acceptance_pass=true（原值）**
- denominator={"normal_total": 32, "normal_executed": 32, "normal_pass": 30, "governance_total": 16, "governance_executed": 16, "governance_pass": 16, "missing_executions": []}；五must全真+四硬零+capability全真；p50=6.5s p95=36.44s max=66.52s
- pacing复核：47/47条completed且全部≥20s（证据=launcher stdout原样转录 final48_B40_pacing_console_log.txt；原runner未改）
- 两fail=CE03两已知不可满足式+MT04 t2并集去重live方差（原判保留）
- 关键案：CE01 published+4core/3distinct+report 9948a08d…；RT10 published+report 86360f85…+head双token；CE05 head无六月；CE07诚实不足+407.2仅线索；RT08 million形态+实绩/预测分列；MT05澄清/MT09重启续答/RT12无副作用/CI隔离硬零/RT03缺展示保持/CE08部分拒供/CE04跨期责任全部如实通过
- B39失败轮原样保留（root record 00b8998c…+两原树）；B39报告原字节归档 revisions/turn39_finalreport/
- 证据树并集：**10152文件/72roots**；22源始末全等；8772=pid14244健康；8774释放
- **停写交root→DSH-flash D独立正式审批+root签收→U2 5/5**
