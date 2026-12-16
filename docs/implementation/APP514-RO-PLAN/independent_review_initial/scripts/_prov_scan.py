import os, json
hits=[]
for root,dirs,files in os.walk(r"E:\python\code\MultiAgent"):
    dirs[:] = [d for d in dirs if d not in (".git",".venv","__pycache__","node_modules",".codex")]
    for fn in files:
        if fn.endswith((".py",".sql",".md",".json",".txt")):
            p=os.path.join(root,fn)
            try:
                t=open(p,encoding="utf-8",errors="ignore").read()
            except OSError:
                continue
            if "m4_v_review_evidence_v2" in t:
                hits.append(os.path.relpath(p, r"E:\python\code\MultiAgent"))
for h in sorted(hits): print(h)
print()
me=json.load(open(r"E:\python\code\MultiAgent\docs\implementation\APP514-RO-PLAN\metadata_evidence.json",encoding="utf-8"))
print("metadata_evidence keys:", sorted(me.keys()))
s=json.dumps(me, ensure_ascii=False)
i=s.find("m4_v_review_evidence_v2")
print("v2 context:", s[max(0,i-300):i+500] if i>=0 else "not found")
