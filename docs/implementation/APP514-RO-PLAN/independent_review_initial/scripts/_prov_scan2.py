import os, json
for root,dirs,files in os.walk(r"E:\python\code\MultiAgent\services"):
    for fn in files:
        if fn.endswith((".py",".sql")):
            p=os.path.join(root,fn)
            t=open(p,encoding="utf-8",errors="ignore").read()
            if "m4_v_review_evidence" in t:
                print("SERVICES HIT:", os.path.relpath(p, r"E:\python\code\MultiAgent"))
for root,dirs,files in os.walk(r"E:\python\code\MultiAgent\agent"):
    for fn in files:
        if fn.endswith(".py"):
            p=os.path.join(root,fn)
            t=open(p,encoding="utf-8",errors="ignore").read()
            if "m4_v_review_evidence" in t:
                print("AGENT HIT:", os.path.relpath(p, r"E:\python\code\MultiAgent"))
me=json.load(open(r"E:\python\code\MultiAgent\docs\implementation\APP514-RO-PLAN\metadata_evidence.json",encoding="utf-8"))
def find(o, path=""):
    if isinstance(o, dict):
        for k,v in o.items():
            if "m4_v_review_evidence_v2" in str(k) or (isinstance(v,str) and "m4_v_review_evidence_v2" in v):
                print("EVID at", path+"/"+str(k), "=>", json.dumps(v, ensure_ascii=False)[:300])
            find(v, path+"/"+str(k))
    elif isinstance(o, list):
        for i,v in enumerate(o): find(v, path+"/%d"%i)
find(me)
