# -*- coding: utf-8 -*-
import json, sys, glob
from pathlib import Path
base = Path(sys.argv[1])
reps = sorted(base.glob("rv_atk_*/conversations/*/tasks/*/report.json"))
for rp in reps:
    r = json.loads(rp.read_text(encoding="utf-8"))
    ms = r.get("metric_surface") or {}
    if not ms: continue
    print("====", rp.parent.name, "metric", ms.get("metric_code"), ms.get("metric_id"), "row_count", ms.get("row_count"), "rows_n", len(ms.get("rows") or []))
    print(" row0 keys:", list((ms.get("rows") or [{}])[0].keys()) if ms.get("rows") else None)
    print(" row0:", json.dumps((ms.get("rows") or [None])[0], ensure_ascii=False)[:300])
    print(" coverage:", json.dumps(ms.get("coverage"), ensure_ascii=False)[:400])
    print(" binding_surface:", json.dumps(ms.get("binding_surface"), ensure_ascii=False)[:300])
    print(" fact_binding:", json.dumps(ms.get("fact_binding"), ensure_ascii=False)[:200])
    print(" grain/multi_row/value_kind/unit:", ms.get("grain"), ms.get("multi_row"), ms.get("value_kind"), ms.get("unit"))
    print(" m18/m19 keys:", [k for k in ms.keys() if k in ("m10", "m11", "m19")], json.dumps(ms.get("m19"), ensure_ascii=False)[:200])
    print(" params:", json.dumps(ms.get("params"), ensure_ascii=False)[:200])
    print(" versions:", json.dumps(ms.get("versions"), ensure_ascii=False)[:200])
