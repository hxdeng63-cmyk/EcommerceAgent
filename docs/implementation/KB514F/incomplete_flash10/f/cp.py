import io
p = r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514f_review_v1\f\cm.py"
t = io.open(p, encoding="utf-8").read()
old1 = 'img, rc1 = dinspect("{{.Image}} {{.State.Status}} {{.State.StartedAt}}")'
new1 = 'img = dinspect("{{.Image}} {{.State.Status}}")'
old2 = 'rc2, started = dinspect("{{.State.StartedAt}}")[:2]'
new2 = 'started = dinspect("{{.State.StartedAt}}")'
old3 = 'cid, rc3 = dinspect("{{.Id}}")'
new3 = 'cid = dinspect("{{.Id}}")'
assert old1 in t and old2 in t and old3 in t
t = t.replace(old1, new1).replace(old2, new2).replace(old3, new3)
io.open(p, "w", encoding="utf-8").write(t)
print("patched3")
