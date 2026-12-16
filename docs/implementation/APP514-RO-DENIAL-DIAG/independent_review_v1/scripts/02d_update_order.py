import json, os
REPO = r"E:\python\code\MultiAgent"
BASE = REPO + r"\Temp\app514_ro_author\denial_diag\official_src"
u = open(os.path.join(BASE, "fe__fe-core__src__main__java__org__apache__doris__nereids__trees__plans__commands__UpdateCommand.java"), encoding="utf-8", errors="ignore").read().splitlines()
res = {"update_L270_290": ["L%d: %s" % (i, u[i - 1].strip()[:130]) for i in range(270, 291)]}
with open(r".\results\02d_update_order.json", "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
for l in res["update_L270_290"]: print(l[:150])
