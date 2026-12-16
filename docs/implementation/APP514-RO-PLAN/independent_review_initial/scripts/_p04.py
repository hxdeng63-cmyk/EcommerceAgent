p = r".\scripts\04_plan_grant_tests.py"
s = open(p, encoding="utf-8").read()
s = s.replace("def execute(self, q, params=None): self.h[",
              "def execute(self, q, params=None): self.h.setdefault(\"qs\", []).append(q); self.h[")
s = s.replace('''rec("inspect_zero_write_select_only", fc.h["count"] > 0
    and all(q.strip().upper().startswith(("SELECT", "SHOW")) for q in
            ([fc.h["last"]] if False else []) or True), executed_last=fc.h["last"][:60])''',
'''qs = fc.h.get("qs") or []
rec("inspect_zero_write_select_only", len(qs) == fc.h["count"] and len(qs) > 0
    and all(q.strip().upper().startswith(("SELECT", "SHOW")) for q in qs),
    n_queries=len(qs), sample=[q[:50] for q in qs[:3]])''')
open(p, "w", encoding="utf-8").write(s)
print("patched inspect check")
