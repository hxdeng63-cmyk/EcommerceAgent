import json, sys, os, shutil
from pathlib import Path
REPO = Path(r"E:\python\code\MultiAgent")
CWD = Path(r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\mc07e_review_v1")
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "services"))
from unified_runtime import UnifiedRuntime
root = CWD / "f" / "dbg"
if root.exists(): shutil.rmtree(root, ignore_errors=True)
root.mkdir(parents=True)
rt = UnifiedRuntime(root / "conversations", root / "runtime", dispatcher_capacity=2)
out = rt.ask("M01 2018年6月按月", capability="commerce", deadline_seconds=120)
rr = out.get("result_ref")
print('result_ref type:', type(rr).__name__)
print('result_ref head:', str(rr)[:120].replace(chr(10),' | '))
st = rt.task_status(out.get("task_id"))
print('task_status keys:', sorted(st.keys()))
sr = st.get("result_ref")
print('status result_ref type:', type(sr).__name__, 'head:', str(sr)[:120].replace(chr(10),' | '))
print('report_sha256:', (out.get('report_sha256') or '')[:16])
print('metric_projection:', json.dumps(out.get('metric_projection'), ensure_ascii=False)[:200])
print('verified:', out.get('verified'), '| verification:', json.dumps(out.get('verification'), ensure_ascii=False)[:200])
rt.shutdown()
