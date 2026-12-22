"""M4-05 物流差评联合分析 CLI（05 所有权；独立 CLI/薄服务）。

子命令：
  --list-cases           列出冻结 10 case（只读元数据）
  --validate             离线校验：全部 case 过滤解析 + 生成 SQL 过 sql_guard（零 DB/网络）
  --run-case P1 [--out PATH]           单 case 隔离运行（起止三方快照强检；异常 failclosed）
  --run-report [--out DIR] [--overwrite] 全量业务报告（10 case + 9 边界 + 交叉核对）

输出纪律（root 补正项 4）：
- 默认输出到隔离 Temp（不无提示覆写已冻 docs/implementation 报告）；
- 目标已存在 → OverwriteRefused（非 0 退出），除非显式 --overwrite；
- 任何失败 → 隔离 *.FAILED.json（新输出位置），不出成功载荷，退出码非 0。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))
sys.path.insert(0, str(REPO / "scripts/data_collection"))

import m4_query_filters as qf  # noqa: E402
from m4_doris_client import M4_VIEWS as M4_VIEWS_V2  # noqa: E402
from sql_guard import validate_sql  # noqa: E402

OUT_DIR = REPO / "docs/implementation/M4-05"
TEMP_DIR = Path(r"C:\Users\Administrator\AppData\Local\Temp\m4_05")
FROZEN_CASES = REPO / "docs/implementation/runtime/M4_semantic_label_support/cases.json"
FAILCLOSED_EXC = None  # 运行时填充（避免模块级重复 sys.path）


def _load():
    from logistics_review_analysis import load_frozen_cases

    return load_frozen_cases()


def _failclosed(exc: Exception, out_path: Path) -> int:
    """fail-closed 出口：分类记录 + 隔离 FAILED 文件 + 非 0 退出（无成功载荷）。"""
    code = getattr(exc, "code", None) or type(exc).__name__
    out_path = Path(out_path)
    failed = out_path.with_name(out_path.stem + ".FAILED.json")
    failed.parent.mkdir(parents=True, exist_ok=True)
    failed.write_text(
        json.dumps(
            {
                "record_type": "M4-05 CLI 运行失败（fail-closed；无成功报告输出）",
                "code": code,
                "error_type": type(exc).__name__,
                "detail_masked": str(exc)[:240],
                "at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    print(json.dumps({"cli": "FAILCLOSED", "code": code, "failed_file": str(failed)}, ensure_ascii=False))
    return 6


def cmd_list_cases() -> int:
    cases, meta = _load()
    rows = []
    for c in cases:
        spec = qf.EvidenceFilterSpec.from_structured_filter(c["structured_filter"])
        rows.append(
            {
                "pair_id": c["pair_id"],
                "filter": c["structured_filter"],
                "score_values": spec.score_values,
                "frozen_candidates": len(c["candidate_keys"]),
                "relevant": len(c["relevant_keys"]),
                "theme_head": c["theme"][:30],
            }
        )
    print(
        json.dumps(
            {
                "policy_version": meta.get("policy_version"),
                "human_confirmed": meta.get("human_confirmed"),
                "corpus_version_binding": (meta.get("input_binding") or {}).get("corpus_version"),
                "cases": rows,
            },
            ensure_ascii=False,
            indent=1,
        )
    )
    return 0


def cmd_validate() -> int:
    cases, _ = _load()
    results = []
    ok_all = True
    for c in cases:
        entry = {"pair_id": c["pair_id"], "ok": False, "checks": {}}
        try:
            spec = qf.EvidenceFilterSpec.from_structured_filter(c["structured_filter"])
            entry["checks"]["parse"] = "ok"
            for name, sql in (
                ("candidate_keys", qf.candidate_keys_sql(spec)),
                ("indexed_keys", qf.indexed_keys_sql(spec)),
                ("candidate_counts", qf.candidate_counts_sql(spec)),
            ):
                g = validate_sql(sql, allowed_views=M4_VIEWS_V2)
                entry["checks"][name] = {"guard": "ok", "type": g.statement_type}
            entry["ok"] = entry["checks"].get("parse") == "ok" and all(
                v.get("guard") == "ok" for v in entry["checks"].values() if isinstance(v, dict)
            )
        except Exception as e:  # noqa: BLE001
            entry["error"] = f"{type(e).__name__}: {getattr(e, 'code', '')} {str(e)[:80]}"
        ok_all &= bool(entry["ok"])
        results.append(entry)
    print(json.dumps({"validate": "ok" if ok_all else "FAILED", "cases": results}, ensure_ascii=False))
    return 0 if ok_all else 4


def _resolve_out(value: str | None, default: Path) -> Path:
    if not value:
        return default
    p = Path(value)
    if p.suffix.lower() in (".json", ".md"):
        return p
    return p / default.name  # 目录 → 目录/默认文件名


def cmd_run_case(pair_id: str, out: str | None, overwrite: bool) -> int:
    from logistics_review_analysis import OverwriteRefused, run_case_isolated

    default = TEMP_DIR / f"case_{pair_id}.json"
    target = _resolve_out(out, default)
    try:
        ok, path = run_case_isolated(pair_id, target, overwrite=overwrite)
    except OverwriteRefused as e:
        return _failclosed(e, target)
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    print(
        json.dumps(
            {
                "run_case": "ok" if ok else "FAILCLOSED",
                "pair_id": pair_id,
                "path": str(path),
                "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
                "citations": len(payload.get("result", {}).get("citations", [])) if ok else None,
            },
            ensure_ascii=False,
        )
    )
    return 0 if ok else 6


def cmd_run_report(out: str | None, overwrite: bool) -> int:
    from logistics_review_analysis import OverwriteRefused, run_report_isolated

    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    default_dir = TEMP_DIR / "report" / ts
    out_dir = Path(out) if out else default_dir
    try:
        ok, json_path, md_path = run_report_isolated(out_dir, overwrite=overwrite)
    except OverwriteRefused as e:
        return _failclosed(e, Path(out_dir) / "m4_05_analysis_report.json")
    print(
        json.dumps(
            {
                "run_report": "ok" if ok else "FAILCLOSED",
                "json": str(json_path),
                "md": str(md_path),
                "sha256": hashlib.sha256(Path(json_path).read_bytes()).hexdigest() if ok else None,
            },
            ensure_ascii=False,
        )
    )
    return 0 if ok else 6


def main() -> int:
    global FAILCLOSED_EXC
    ap = argparse.ArgumentParser(prog="logistics_review_query")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--list-cases", action="store_true")
    g.add_argument("--validate", action="store_true")
    g.add_argument("--run-case", metavar="PAIR_ID")
    g.add_argument("--run-report", action="store_true")
    ap.add_argument("--out", default=None, help="输出文件（run-case）或输出目录（run-report）；默认隔离 Temp")
    ap.add_argument("--overwrite", action="store_true", help="显式允许覆写已存在目标（默认拒绝）")
    a = ap.parse_args()
    if a.list_cases:
        return cmd_list_cases()
    if a.validate:
        return cmd_validate()
    if a.run_case:
        return cmd_run_case(a.run_case, a.out, a.overwrite)
    return cmd_run_report(a.out, a.overwrite)


if __name__ == "__main__":
    sys.exit(main())
