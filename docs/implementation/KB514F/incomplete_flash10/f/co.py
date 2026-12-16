import io
p = r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514f_review_v1\f\cm.py"
t = io.open(p, encoding="utf-8").read()
t = t.replace('rc1 = rc1', 'rc1 = rc1')
t = t.replace('def dinspect(fmt):\n    p = subprocess.run(["docker", "inspect", "--format", fmt, CTR], capture_output=True, text=True, timeout=30)\n    return (p.stdout or "").strip(), p.returncode',
'def dinspect(fmt):\n    p = subprocess.run(["docker", "inspect", "--format", fmt, CTR], capture_output=True, text=True, timeout=30)\n    return (p.stdout or "").strip()')
t = t.replace('img, rc1 = dinspect("{{.Image}} {{.State.Status}}")', 'img = dinspect("{{.Image}} {{.State.Status}}")')
t = t.replace('rc2, started = dinspect("{{.State.StartedAt}}")[:2]', 'started = dinspect("{{.State.StartedAt}}")')
t = t.replace('cid, rc3 = dinspect("{{.Id}}")', 'cid = dinspect("{{.Id}}")')
io.open(p, "w", encoding="utf-8").write(t)
print("patched")
