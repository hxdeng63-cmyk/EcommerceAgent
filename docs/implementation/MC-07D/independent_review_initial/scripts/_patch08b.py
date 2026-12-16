p = r".\scripts\08_factref_verify.py"
s = open(p, encoding="utf-8").read()
old = '''def base_ref(report_path, task, **kw):
    rp = str(report_path)
    d = dict(metric_id="m01_monthly_goods_revenue_delivered_brl", value="856077.86", unit="BRL",
             period="2018-06", filters={"group": "month", "window": {"start": "2018-06-01", "end": "2018-07-01"}},
             source_field="metric_surface_v1.rows[0].value", child_task_id=task, report_sha=sha(rp),
             report_path=rp, display="raw", category="", claim_type="data_fact", component="")'''
new = '''def base_ref(report_path, task, **kw):
    rp = str(report_path)
    try:
        rsha = sha(rp)
    except (FileNotFoundError, OSError):
        rsha = "0" * 64
    d = dict(metric_id="m01_monthly_goods_revenue_delivered_brl", value="856077.86", unit="BRL",
             period="2018-06", filters={"group": "month", "window": {"start": "2018-06-01", "end": "2018-07-01"}},
             source_field="metric_surface_v1.rows[0].value", child_task_id=task, report_sha=rsha,
             report_path=rp, display="raw", category="", claim_type="data_fact", component="")'''
assert old in s
s = s.replace(old, new)
open(p, "w", encoding="utf-8").write(s)
print("patched base_ref")
