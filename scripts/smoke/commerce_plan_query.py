"""M5-02 结构化 QueryPlan CLI（结构化入口成功 ≠ NL 准确率；不做 LLM 规划）。

用法：
  python -X utf8 scripts/smoke/commerce_plan_query.py --plan <plan.json> [--out DIR] [--overwrite]
  python -X utf8 scripts/smoke/commerce_plan_query.py --selftest-negative
默认输出 Temp/m5_02_runs/<UTC时间戳>/；已存在目标默认拒绝覆写。
事件流：lifecycle→（plan_ok|plan_clarify|plan_rejected）→sql→retrieve→analysis→validate→report。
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

OUT_DEFAULT = Path(r"C:\Users\Administrator\AppData\Local\Temp\m5_02_runs")


class OverwriteRefused(Exception):
    pass


def _ensure_target(out_dir: Path, overwrite: bool) -> None:
    if out_dir.exists() and any(out_dir.iterdir()) and not overwrite:
        raise OverwriteRefused(f"目标非空（默认不覆写）：{out_dir}")


def main() -> int:
    ap = argparse.ArgumentParser(prog="commerce_plan_query")
    ap.add_argument("--plan", required=True, help="QueryPlan JSON 文件（00 契约 v1.2）")
    ap.add_argument("--out", default=None, help="输出目录（默认隔离 Temp 时间戳目录）")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--seed", default=None, help="同 plan 不同任务的隔离种子（可选）")
    a = ap.parse_args()
    plan_dict = json.loads(Path(a.plan).read_text(encoding="utf-8"))
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out_dir = Path(a.out) if a.out else OUT_DEFAULT / f"run_{ts}"
    try:
        _ensure_target(out_dir, a.overwrite)
    except OverwriteRefused as e:
        print(json.dumps({"cli": "OVERWRITE_REFUSED", "detail": str(e)[:120]}, ensure_ascii=False))
        return 7

    from commerce_facade import CommerceCancelled, CommerceRuntime, run_plan

    runtime = CommerceRuntime.create()

    def cancel_check() -> bool:
        return False  # CLI 无取消源；任务层（05）注入真实检查

    events_holder: list[dict] = []
    t0 = datetime.now(UTC)
    try:
        result = run_plan(
            plan_dict,
            runtime,
            {},
            out_dir=out_dir,
            task_seed=a.seed,
            observer=events_holder.append,
            cancel_check=cancel_check,
        )
    except CommerceCancelled as e:
        print(json.dumps({"cli": "CANCELLED", "code": e.code}, ensure_ascii=False))
        return 8
    except Exception as e:  # noqa: BLE001  （fail-closed：不出成功报告）
        code = getattr(e, "code", None) or type(e).__name__
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "FAILED.json").write_text(
            json.dumps(
                {
                    "record_type": "M5-02 CLI 运行失败（fail-closed；无成功报告输出）",
                    "code": code,
                    "error_type": type(e).__name__,
                    "detail_masked": str(e)[:240],
                    "at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
                },
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )
        print(
            json.dumps(
                {"cli": "FAILCLOSED", "code": code, "failed_file": str(out_dir / "FAILED.json")}, ensure_ascii=False
            )
        )
        return 6
    finished = datetime.now(UTC)
    payload = {
        "cli": "ok",
        "status": result["status"],
        "task_id": result["task_id"],
        "out_dir": result["out_dir"],
        "elapsed_s": round((finished - t0).total_seconds(), 1),
        "events_n": len(events_holder),
    }
    rp = Path(result["out_dir"]) / "report.json"
    if rp.exists():
        payload["report_sha256"] = hashlib.sha256(rp.read_bytes()).hexdigest()
    print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
