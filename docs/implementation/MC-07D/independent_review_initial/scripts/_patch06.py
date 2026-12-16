p = r".\scripts\06_router_budget.py"
s = open(p, encoding="utf-8").read()
H = "0123456789abcdef"
pairs = [("ct_det", H), ("ct_chg", "fedcba9876543210"), ("ct_rep2", "1111111111111111"),
         ("ct_zero", "2222222222222222"), ("ct_dl", "3333333333333333"), ("ct_forb", "4444444444444444"),
         ("ct_ovr", "5555555555555555"), ("ct_cancel", "6666666666666666"), ("ct_unsup", "7777777777777777")]
for old, h in pairs:
    s = s.replace('"%s"' % old, '"ct_%s"' % h)
open(p, "w", encoding="utf-8").write(s)
print("patched child ids")
