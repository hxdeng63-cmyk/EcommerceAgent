raw = open(r".\scripts\08_build_review.py", "rb").read()
text = raw.decode("utf-8-sig")
lines = text.splitlines()
for ln in (16, 17, 18):
    b = lines[ln - 1].encode("utf-8")
    print("line", ln, "bytes", len(b))
    print("   ", b[:200])
non_ascii = [(i + 1, l) for i, l in enumerate(lines) if any(ord(ch) > 127 for ch in l) and i < 25]
print("non-ascii lines (first 25):", non_ascii)
