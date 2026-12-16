import io
p = r"C:\Users\Administrator\.codex\visualizations\2026\12\02\01a234d9-68b8-72f3-9b26-3458367cb12e\kb514f_review_v1\f\cm.py"
t = io.open(p, encoding="utf-8").read()
t = t.replace('img, rc1 = dinspect("{{.Image}} {{.State.Status}} {{.State.StartedAt}}")',
              'img = dinspect("{{.Image}} {{.State.Status}}")')
io.open(p, "w", encoding="utf-8").write(t)
print("patched-final")
