raw = open(r".\scripts\08_build_review.py", "rb").read()
text = raw.decode("utf-8-sig")
lines = text.splitlines()
for i in range(0, 17):
    print(i + 1, repr(lines[i])[:130])
