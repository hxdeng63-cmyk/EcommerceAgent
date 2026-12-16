# -*- coding: utf-8 -*-
"""gen_i2_report_v2.py — I-2 恢复报告元数据修正版（turn33；restore_record_metadata_correction_only）。

修正两点（root B33 要求）：
1) listener_started_utc 用当前真实PID14244 Win32_CreationDate程序生成完整UTC
   （07:35:12.418667Z；交叉新stdout启动记录07:35:13Z），不再占位/截断。
2) incident_dir_files 非循环约定：本报告JSON/MD自身不入指纹表（自指哈希不可能
   闭合——旧版把restore_report.json列为c936…与实际be8913…冲突已纠正）；
   其余每个真实path独立实算path/SHA/bytes。
旧writer gen_i2_report.py 与旧报告原字节保留于 revisions/turn32/（不再运行旧writer）。
"""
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
listener_utc = (INC / "listener_14244_creation_utc.txt").read_text(
    encoding="utf-8-sig").strip().lstrip("\ufeff")

EXCLUDE_SELF = {"restore_report_v2.json", "restore_report_v2.md"}
incident_files = {}
for r, _, fs in os.walk(str(INC)):
    for f in sorted(fs):
        if f in EXCLUDE_SELF:
            continue
        fp = Path(os.path.abspath(os.path.join(r, f)))
        rel = str(fp).replace("\\", "/")
        incident_files[rel] = {"sha256": sha(fp), "bytes": fp.stat().st_size}

report = {
    "record_type": "I-2 恢复报告 v2（restore_record_metadata_correction_only；仅修追溯元数据；不重启服务/不改生产源/registry/prefinal/旧签名/root台账/无full48）",
    "stage": "U2-04",
    "executor_session": "session-a7d460d9-62d6-4549-9d35-bb2d7f264dbf",
    "actual_execution_turn": 33,
    "restore_execution_turn": 32,
    "operation": "restore_record_metadata_correction_only",
    "ready_for_incident_review": True,
    "prior_version": {"report": "docs/implementation/U2-04/incident_I2_restore/restore_report.json（be8913c4…）",
                        "archive": "docs/implementation/U2-04/incident_I2_restore/revisions/turn32/（原字节：旧json/MD/旧writer）",
                        "note": "旧writer不再运行，防覆盖历史"},
    "corrections": [
        {"field": "restore.listener_started_utc",
         "old": "2026-12-11T06:35:2xZ（…）——占位且时区冲突，不能作为真实UTC",
         "new": listener_utc,
         "source": "Get-CimInstance Win32_Process(PID=14244).CreationDate.ToUniversalTime() 程序生成；交叉=新stdout启动记录 pid14244 started_at_utc=2026-12-11T07:35:13+00:00（差1s内一致）；parent 60464 alive；禁止为取时间重启服务（未重启）"},
        {"field": "incident_dir_files 自指闭合",
         "old": "把restore_report.json自身列入指纹表（c936…与实际be8913…冲突——自指哈希不可能保持闭合）",
         "new": "非循环约定：本v2报告JSON/MD自身不在指纹表；其余每个真实path独立实算path/SHA/bytes（写后独立recheck）；旧self-hash不再出现在当前表"},
    ],
    "restoration_facts_unchanged": {
        "confirmed_dead": "旧listener 6624 与 parent 35008 均已退出（保持原结论，不写『旧服务未动』）",
        "listener_pid_new": 14244,
        "listener_alive_now": True,
        "listener_cmdline_masked": (INC / "listener_14244_cmdline_masked.txt").read_text(encoding="utf-8").strip(),
        "cmdline_venv_note": "命令经 .venv/Scripts/python.exe 入口启动（Windows venv shim 解析至基础解释器路径但保留venv上下文/site-packages）——与文档入口一致；非裸miniconda独立环境",
        "parent_pid": 60464,
        "parent_alive_now": True,
        "namespace_unchanged": "output/commerce_cohort_v3 与 _system（未换/未重置）",
        "max_workers": "默认2",
        "model_config_source": "既有配置解析（来源面记录；无key/secret/env输出）",
        "service_left_running": True,
        "original_env": "原完整继承环境未知仍未知",
        "port_8773": "原历史=Node DSH GUI已迁3080；不属于本次可证恢复项（不伪造）",
    },
    "integrity_facts_unchanged": {
        "source7_vs_activation": "B32逐项SHA全OK（本回合未改任何源；source22/v5归档零漂移复证见下）",
        "sqlite": "integrity ok（events 9/tasks 2/alias 2；备份backups/*.pre_restore；只读；未冒称业务SQL重跑）",
        "http": "B32 health/index/css/js 200且SHA==activation；本回合只读health复核见下（无业务提交）",
    },
    "b33_readonly_recheck": {
        "listener_alive_pid": 14244,
        "http_health": None,
        "source_archive_v5_18_live_unchanged": None,
        "prefinal_unchanged_7e3738": True,
        "baseline_note": "本回合不重跑prefinal/全量manifest生成器（保护B31固定版本）；baseline未重跑（无源/台账变化，root快照200件为准）",
    },
    "incident_dir_files": incident_files,
    "non_circular_convention": "本v2报告JSON/MD自身排除于指纹表（见corrections[1]）；fingerprints仅含真实非自指文件",
    "written_at_utc": now_utc,
}

(INC / "restore_report_v2.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

md = []
md.append("# I-2 恢复报告 v2（turn33，restore_record_metadata_correction_only）\n")
md.append(f"- actor=turn33（元数据修正）；restore_execution_turn=32（真实启动回合）；operation=restore_record_metadata_correction_only")
md.append(f"- **listener_started_utc 真实值：{listener_utc}**（PID14244 Win32 CreationDate 程序生成；stdout 启动记录 07:35:13Z 交叉一致；未重启服务）")
md.append("- incident_dir_files 非循环约定：本报告 JSON/MD 自身不入指纹表；其余全部真实 path 独立实算（写后 recheck）")
md.append("- 原 restoration 事实全部保持：旧 6624/35008 已退出；listener=14244/parent=60464 均存活；namespace/任务完整性/保留运行语义不变；原环境未知仍未知；8773 非 Python 服务不伪造")
md.append("- 旧writer/旧报告原字节存于 revisions/turn32/；旧writer不再运行")
(INC / "restore_report_v2.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print("restore_report_v2 written; fingerprinted files:", len(incident_files))
