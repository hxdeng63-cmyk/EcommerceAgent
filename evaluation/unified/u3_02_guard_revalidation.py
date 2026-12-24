"""U3-02 v3：用当前生产 verify_fact 对 v2 已存证的真实 API/页面数字引用逐项重验。

- 读取真实原 report.json 文件与其 SHA（不 mock load_report，不修改任何原件）；
- 每个 (metric_id, component, value, unit, source_field, 完整 scope, period,
  child_task_id, 报告 SHA) 重建 FactRef 并调用当前 services/unified_fact_guard.verify_fact；
- 记录当前 guard 源码 SHA 与每项结果；另做「改指非 cohort 来源」的对照重验。
说明：v2 的真实页面/API 运行于 guard 旧版；本脚本只证明同一批真实工件在当前
新版 guard 下仍通过/仍拒绝，不声称 v2 运行的是新版 guard。

用法：python evaluation/unified/u3_02_guard_revalidation.py <out_dir>
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from unified_fact_guard import FactRef, verify_fact  # noqa: E402

V2 = REPO / "output/u3_02/v2"
SOURCES = [V2 / "real/attempt1/api/api.result.json", V2 / "real/attempt1/page2/page.result.json"]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=False)
    guard_sha = sha(REPO / "services/unified_fact_guard.py")
    items = []
    for src in SOURCES:
        doc = json.loads(src.read_text(encoding="utf-8"))
        if "turns" in doc:  # api.result.json
            turns = [
                (t, x.get("conversation_id"), x.get("core_numbers"), x.get("task_id")) for t, x in doc["turns"].items()
            ]
        else:  # page.result.json
            turns = [
                (
                    f"page.turn{i}",
                    (r.get("accepted") or {}).get("conversation_id"),
                    (r.get("submission") or {}).get("core_numbers"),
                    (r.get("submission") or {}).get("task_id"),
                )
                for i, r in enumerate(doc.get("requests") or [], 1)
            ]
        for tag, conv, rows, _task_id in turns:
            for i, r in enumerate(rows or []):
                rp = V2 / "conversations" / conv / "tasks" / r["child_task_id"] / "report.json"
                rep_raw = rp.read_bytes()
                rec = {
                    "source_file": src.relative_to(REPO).as_posix(),
                    "turn": tag,
                    "row": i,
                    "metric_id": r["metric_id"],
                    "component": r.get("component") or "",
                    "value": r["value"],
                    "unit": r["unit"],
                    "period": r["period"],
                    "filters": r["filters"],
                    "source_field": r["source_field"],
                    "child_task_id": r["child_task_id"],
                    "report_path": rp.relative_to(REPO).as_posix(),
                    "artifact_report_sha256": hashlib.sha256(rep_raw).hexdigest(),
                    "api_row_report_sha256": r["report_sha"],
                    "sha_consistent": hashlib.sha256(rep_raw).hexdigest() == r["report_sha"],
                    "original_guard_status_at_v2": (r.get("verification") or {}).get("ok"),
                }
                ref = FactRef(
                    metric_id=r["metric_id"],
                    value=r["value"],
                    unit=r["unit"],
                    period=r["period"],
                    filters=dict(r["filters"]),
                    source_field=r["source_field"],
                    child_task_id=r["child_task_id"],
                    report_sha=r["report_sha"],
                    report_path=str(rp),
                    component=r.get("component") or "",
                )
                v = verify_fact(ref)
                rec["current_guard"] = {"ok": v.ok, "code": v.code, "checks": [c.get("check") for c in v.checks]}
                rep = json.loads(rep_raw.decode("utf-8"))
                decoy = ((rep.get("stats") or {}).get("all_orders_global") or {}).get("row") or {}
                dv = str(decoy.get("rated_orders") or "999999")
                forged = dataclasses.replace(ref, source_field="stats.all_orders_global.row.rated_orders", value=dv)
                fv = verify_fact(forged)
                rec["noncohort_source_control"] = {"ok": fv.ok, "code": fv.code}
                rec["pass"] = bool(v.ok and not fv.ok and rec["sha_consistent"])
                items.append(rec)
    by_turn: dict = {}
    for it in items:
        d = by_turn.setdefault(it["turn"], {"rows": 0, "pass": 0})
        d["rows"] += 1
        d["pass"] += int(it["pass"])
    res = {
        "kind": "u3_02_guard_revalidation_on_real_v2_artifacts",
        "taken_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "guard_source_sha256_current": guard_sha,
        "statement": "v2 真实页面/API 运行于 guard 旧版；此处为同一批真实报告工件在当前新版 guard 下的重验，未重跑模型/SQL/浏览器。",
        "inputs": [{"path": p.relative_to(REPO).as_posix(), "sha256": sha(p)} for p in SOURCES],
        "per_turn": by_turn,
        "items": items,
        "all_rows_pass": all(it["pass"] for it in items),
        "rows": len(items),
        "turns": {t: d["rows"] for t, d in by_turn.items()},
    }
    (out / "guard_revalidation.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(
        json.dumps(
            {"rows": res["rows"], "all_rows_pass": res["all_rows_pass"], "per_turn": by_turn}, ensure_ascii=False
        )
    )
    return 0 if res["all_rows_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
