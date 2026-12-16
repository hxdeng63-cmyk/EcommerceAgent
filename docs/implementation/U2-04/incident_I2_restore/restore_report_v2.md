# I-2 恢复报告 v2（turn33，restore_record_metadata_correction_only）

- actor=turn33（元数据修正）；restore_execution_turn=32（真实启动回合）；operation=restore_record_metadata_correction_only
- **listener_started_utc 真实值：2026-12-11T07:35:12.418667Z**（PID14244 Win32 CreationDate 程序生成；stdout 启动记录 07:35:13Z 交叉一致；未重启服务）
- incident_dir_files 非循环约定：本报告 JSON/MD 自身不入指纹表；其余全部真实 path 独立实算（写后 recheck）
- 原 restoration 事实全部保持：旧 6624/35008 已退出；listener=14244/parent=60464 均存活；namespace/任务完整性/保留运行语义不变；原环境未知仍未知；8773 非 Python 服务不伪造
- 旧writer/旧报告原字节存于 revisions/turn32/；旧writer不再运行
