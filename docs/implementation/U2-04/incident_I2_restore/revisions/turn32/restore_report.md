# I-2 恢复报告（turn32，restore_only）

- executor：session-a7d460d9…（本B）；operation=restore_only；ready_for_incident_review=true（据实，交root另派freshflash D独立审）
- **旧6624/35008 已退出**（本回合核无此PID）；8772 FREE 确认后恢复
- **新 listener PID=14244**（parent 60464 alive；启动UTC见JSON written_at/restore段）；服务**保持运行**（不像临时8774停掉）
- 命令：`.venv\Scripts\python.exe -B -X utf8 scripts\smoke\commerce_api_serve_cohort_v3.py --host 127.0.0.1 --port 8772`（文档venv入口+-B；默认max-workers=2；namespace原 output/commerce_cohort_v3 未动）
- 源7项 vs activation 全SHA一致；SQLite 只读 integrity ok（events 9/tasks 2/alias 2 原样）；备份至 backups/
- HTTP：health 200；index/css/js 200 且 SHA==activation（c72d0525…/156405bf…/3e11ef93…）
- 未知项：原进程完整继承环境未留存（按现有配置解析）；8773=Node GUI 已迁 3080 非本项
- 未改任何生产源/registry/作者prefinal(7e3738…)/旧report/原manifest/root台账；baseline 645+9 收尾复跑通过
