p = r".\revision2\scripts\r1_freeze_context.py"
s = open(p, encoding="utf-8").read()
s = s.replace('FROZEN["stopped_manifest_r2"][1]', 'FROZEN["stopped_manifest_r2"][0]')
s = s.replace('FROZEN["old2src_manifest"][1]', 'FROZEN["old2src_manifest"][0]')
s = s.replace('FROZEN["scope_r2"][1]', 'FROZEN["scope_r2"][0]')
s = s.replace('FROZEN["report_r2"][1]', 'FROZEN["report_r2"][0]')
open(p, "w", encoding="utf-8").write(s)
print("patched")
