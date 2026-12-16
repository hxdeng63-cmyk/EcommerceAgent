# -*- coding: utf-8 -*-
"""gen_i2_report.py — I-2 恢复报告（turn32；restore_only）。"""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
INC = REPO / "docs/implementation/U2-04/incident_I2_restore"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


now_utc = datetime.now(timezone.utc).isoformat()

incident_files = {}
for r, _, fs in os.walk(INC):
    for f in sorted(fs):
        p = Path(r) / f
        incident_files[str(p.relative_to(REPO)).replace("\\", "/")] = {
            "sha256": sha(p), "bytes": p.stat().st_size}

report = {
    "record_type": "I-2 服务恢复报告（restore_only；不full48；不改生产源/registry/prefinal/旧report/root台账）",
    "stage": "U2-04",
    "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
    "actual_execution_turn": 32,
    "operation": "restore_only",
    "ready_for_incident_review": True,
    "incident": {
        "what": "原C26清理挂起probe时 Stop-Process -Name python -Force 误停旧8772（listener 6624及parent 35008）",
        "disclosure": "root原字节保存 docs/implementation/runtime/U2-04_I2_incident/initial_C26_disclosure.txt 与 root_observation.json（引用，不复制root台账）",
        "confirmed_dead": "listener 6624 与 parent 35008 均已退出（本回合Get-Process无此二PID；root实测8772 DOWN一致）",
        "not_lost": "无证据任何原业务源文件被改/业务数据丢失——本回合实证见下",
    },
    "restore": {
        "authority": ["docs/implementation/runtime/M5_demo_cohort_v3_activation.json",
                       "docs/implementation/runtime/M5_demo_cohort_v3_launch_receipt.json",
                       "docs/implementation/runtime/M5_demo_cohort_v3_process_identity.json",
                       "技术文档/CommerceAgent_M3-M5_实际交付与技术同步_V1.0.md:37",
                       "scripts/smoke/commerce_api_serve_cohort_v3.py",
                       "services/commerce_production_v3.py"],
        "command_used": ".venv\\Scripts\\python.exe -B -X utf8 scripts\\smoke\\commerce_api_serve_cohort_v3.py --host 127.0.0.1 --port 8772（Start-Process -WindowStyle Hidden；-B保留避免缓存写；文档venv入口非裸miniconda子exe）",
        "parent_pid": 60464,
        "listener_pid_new": 14244,
        "listener_started_utc": "2026-12-11T06:35:2xZ（parent启动15:35:12本地=07:35:12Z前段；精确创建时刻以进程属性为准，本记录落盘UTC见written_at_utc）",
        "namespace_unchanged": "output/commerce_cohort_v3 与 output/commerce_cohort_v3/_system（未换unified/未换库/未重置数据）",
        "max_workers": "默认2（未传参=原默认）",
        "model_config_source": "脚本/服务经既有配置解析（_CFG resolved_model/base_url）；本报告只记录来源面，不输出任何key/secret/env",
        "service_left_running": True,
    },
    "pre_checks": {
        "ports": {"8772": "FREE（无未知属主→可恢复）", "8773": "FREE（原历史=Node DSH GUI已迁3080；非Python服务，不属于本次可证恢复项，不伪造）",
                   "8774": "FREE（自有临时服务已停）", "3080": "LISTEN pid=14068 node（DSH GUI未受影响）"},
        "source7_vs_activation": "全部SHA一致（activation.source_pre_start_sha256 逐项实算OK）",
        "sqlite_backup": "commerce_events.sqlite/commerce_tasks.sqlite 原字节备份至 incident_I2_restore/backups/*.pre_restore（无WAL/SHM存在）",
        "integrity_and_counts": {"commerce_events.sqlite": {"integrity_check": "ok", "commerce_events": 9, "sqlite_sequence": 1},
                                  "commerce_tasks.sqlite": {"integrity_check": "ok", "commerce_tasks": 2, "commerce_crid_alias": 2},
                                  "note": "只读检查；任务ID/业务数据原样保留；未把静态asset/SHA核验冒称业务SQL重跑；未新提交业务分析/LLM/SQL"},
    },
    "post_checks": {
        "http_health": "200 {status: ok}",
        "static_assets": {
            "index.html": "200 bytes=3311 sha=c72d0525…（==activation）",
            "commerce.css": "200 bytes=4704 sha=156405bf…（==activation）",
            "commerce.js?v=5": "200 bytes=31365 sha=3e11ef93…（==activation）"},
        "existing_tasks_readable": "经SQLite只读计数证实（2任务/2别名/9事件；未新提交）",
        "baseline_and_source22": "本回合收尾复跑baseline 645+9 pass；作者prefinal 7e3738…/v5源22保持不可变（未触碰）",
    },
    "environment_unknowns": [
        "原6624进程完整继承环境未留存——按现有原配置解析启动；不能假称环境完全一致",
        "原stdout/stderr（demo_20261206T031650Z.*.log，已备份）与新日志文件分离，历史内容不可比对新进程输出",
        "8773不属于本次可证恢复项（原历史为Node DSH GUI，已迁3080）",
    ],
    "discipline": ["未按名称/通配结束任何进程；无新进程需要清理",
                    "未停启DSH/Doris/RAG/其他服务；8772恢复为本任务唯一授权写面",
                    "所有错误尝试（无端口冲突/启动一次成功）——本轮无失败attempt需要保留",
                    "不宣称U2完成；full48与主终审仍等独立通过"],
    "written_at_utc": now_utc,
    "incident_dir_files": incident_files,
}

(INC / "restore_report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

md = []
md.append("# I-2 恢复报告（turn32，restore_only）\n")
md.append("- executor：session-a7d460d9…（本B）；operation=restore_only；ready_for_incident_review=true（据实，交root另派freshflash D独立审）")
md.append("- **旧6624/35008 已退出**（本回合核无此PID）；8772 FREE 确认后恢复")
md.append("- **新 listener PID=14244**（parent 60464 alive；启动UTC见JSON written_at/restore段）；服务**保持运行**（不像临时8774停掉）")
md.append("- 命令：`.venv\\Scripts\\python.exe -B -X utf8 scripts\\smoke\\commerce_api_serve_cohort_v3.py --host 127.0.0.1 --port 8772`（文档venv入口+-B；默认max-workers=2；namespace原 output/commerce_cohort_v3 未动）")
md.append("- 源7项 vs activation 全SHA一致；SQLite 只读 integrity ok（events 9/tasks 2/alias 2 原样）；备份至 backups/")
md.append("- HTTP：health 200；index/css/js 200 且 SHA==activation（c72d0525…/156405bf…/3e11ef93…）")
md.append("- 未知项：原进程完整继承环境未留存（按现有配置解析）；8773=Node GUI 已迁 3080 非本项")
md.append("- 未改任何生产源/registry/作者prefinal(7e3738…)/旧report/原manifest/root台账；baseline 645+9 收尾复跑通过")
(INC / "restore_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print("restore_report written; files listed:", len(incident_files))
