p = r".\scripts\08_factref_verify.py"
s = open(p, encoding="utf-8").read()

old1 = 'neg("cross_task_report", base_ref(p01, "t_m18"), "WRONG_CHILD_TASK_ID")'
new1 = ('neg("cross_task_report_existing_file", base_ref(p01, "t_m18"), "TASK_ID_MISMATCH")\n'
        'neg("missing_report_wrong_child_task", base_ref(F / "no_such_report.json", "t_x"), "WRONG_CHILD_TASK_ID")')
assert old1 in s
s = s.replace(old1, new1)

old2 = '''def m_prov(rep):
    rep["metric_surface"]["rows"][0]["value"] = 1.0
rp = synth("t_m01", m_prov, "prov")
neg("provenance_not_conserved", base_ref(rp, "t_m01"), "PROVENANCE_NOT_CONSERVED", check_live=False)'''
new2 = '''def m_prov(rep):
    rep["metric_surface"]["rows"][0]["value"] = 1.0   # declared value synced below; raw envelope kept original
rp = synth("t_m01", m_prov, "prov")
neg("provenance_not_conserved", base_ref(rp, "t_m01", value="1.0"), "PROVENANCE_NOT_CONSERVED", check_live=False)'''
assert old2 in s
s = s.replace(old2, new2)
open(p, "w", encoding="utf-8").write(s)
print("patched 08")
