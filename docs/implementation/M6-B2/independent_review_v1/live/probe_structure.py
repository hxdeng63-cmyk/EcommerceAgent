# -*- coding: utf-8 -*-
"""Structure probe for M6-B2 authority JSON files: key names / types / counts / small scalars only.
No large witness maps are dumped. Read-only. Writes nothing."""
import json
import sys

ROOT = r"E:\python\code\MultiAgent"
T = {
    "SCOPE": ROOT + r"\docs\implementation\runtime\M6-B2_scope_and_ownership.json",
    "MANIFEST": ROOT + r"\docs\implementation\runtime\M6-B2_stopped_manifest_r1.json",
    "REPORT": ROOT + r"\docs\implementation\M6-B2\implementation\execution_report.json",
}
MAXLIST = 14


def describe(o, depth=0, maxd=2, prefix=""):
    ind = "  " * depth
    if isinstance(o, dict):
        ks = list(o.keys())
        print(f"{ind}{prefix}dict[{len(ks)}]")
        if depth >= maxd:
            return
        for k in ks[:MAXLIST]:
            v = o[k]
            if isinstance(v, (dict, list)):
                describe(v, depth + 1, maxd, prefix=f"{k}: ")
            else:
                s = json.dumps(v, ensure_ascii=False)
                print(f"{ind}  {k} = {s[:230]}{'…' if len(s) > 230 else ''}")
        if len(ks) > MAXLIST:
            print(f"{ind}  … ({len(ks) - MAXLIST} more keys)")
    elif isinstance(o, list):
        print(f"{ind}{prefix}list[{len(o)}]")
        if o and depth < maxd:
            for x in o[:6]:
                if isinstance(x, (dict, list)):
                    describe(x, depth + 1, maxd, prefix="- ")
                else:
                    s = json.dumps(x, ensure_ascii=False)
                    print(f"{ind}  - {s[:230]}{'…' if len(s) > 230 else ''}")
            if len(o) > 6:
                print(f"{ind}  … ({len(o) - 6} more)")
    else:
        s = json.dumps(o, ensure_ascii=False)
        print(f"{ind}{prefix}{s[:230]}")


def main():
    if __name__ != "__main__":
        return 0
    for name, p in T.items():
        with open(p, "r", encoding="utf-8") as fh:
            d = json.load(fh)
        print("=" * 110)
        print(name, p)
        describe(d, 0, 2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
