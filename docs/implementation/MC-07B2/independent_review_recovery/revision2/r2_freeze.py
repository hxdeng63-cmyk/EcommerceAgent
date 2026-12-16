# -*- coding: utf-8 -*-
"""MC-07B2 复审 r2（actual2）：冻结面实算 + 两源 AST 独立复核 + 新测试静态安全扫描。只读 E 仓；结果只落 revision2。"""
import ast
import difflib
import hashlib
import json
import re
import sys
from pathlib import Path

REPO = Path("E:/python/code/MultiAgent")
HERE = Path(__file__).resolve().parent
R1 = HERE.parent  # 第一轮产物目录（只读，不改）
PFX = "\\\\?\\"
EXP_MAN = "92ef5dc367512fd5829f3b5175df09de8e5a8ac54a3dac6709154513a5fa6837"
EXP_REP = "67b93612c62fec9655e485b4d7375c8319b9e3b3e4c29ce40c0edd2fcd7fdf69"
SRC = ["services/commerce_metric_expansion/core8_cand_adapter.py", "tests/commerce_metric_expansion/test_core8_cand_equivalence.py"]
TOK = ("_real_connect", "mysql", "socket", "subprocess", "requests", "write_text", "write_bytes", "rmtree", "open(")
NOFACTORY = re.compile(r"query_core8\((?![^()]*connect_fn=)[^()]*\)")  # 未注入 connect_fn 的调用
M3 = "docs/implementation/runtime/MC-07B2_stopped_manifest_r3.json"
ARCH = REPO / "docs/implementation/runtime/MC-07B2_revision3_source"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def keyed(src):
    """模块级节点 → 稳定键：(dump, node)；docstring/If 等按类型序号。"""
    d, cnt = {}, {}
    for n in ast.parse(src).body:
        t = type(n).__name__
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            k = f"{t}:{n.name}"
        elif isinstance(n, ast.Assign):
            k = "Assign:" + ",".join(getattr(x, "id", ast.dump(x)) for x in n.targets)
        elif isinstance(n, ast.ImportFrom):
            k = f"ImportFrom:{n.module}:{n.level}"
        elif isinstance(n, ast.Import):
            k = "Import:" + ",".join(a.name for a in n.names)
        else:
            cnt[t] = cnt.get(t, 0) + 1
            k = f"{t}#{cnt[t]}"
        d[k] = (ast.dump(n, include_attributes=False), n)
    return d


def classes(tree):
    return {c.name: c for c in tree.body if isinstance(c, ast.ClassDef)}


def methods(c):
    return {m.name: m for m in c.body if isinstance(m, ast.FunctionDef)}


def scan(seg):
    return {"forbidden_tokens": [t for t in TOK if t in seg], "query_core8_without_factory": len(NOFACTORY.findall(seg))}


out, C, fp = {}, [], {}
chk = lambda n, ok, d="": C.append({"name": n, "ok": bool(ok), "detail": str(d)[:400]})  # noqa: E731
man = load(REPO / M3)
out["r3_manifest"] = {"abs": str(REPO / M3), "sha256": sha(REPO / M3)}
chk("r3_stopped_manifest_sha", out["r3_manifest"]["sha256"] == EXP_MAN)
rows = []
for rel, exp in sorted(man["files"].items()):
    got = sha(REPO / rel) if (REPO / rel).is_file() else None
    rows.append({"path": rel, "match": got == exp, "sha256": got})
    fp[str((REPO / rel).resolve())] = got
out["r3_files"] = {"count": len(rows), "all_match": all(r["match"] for r in rows), "mismatched": [r["path"] for r in rows if not r["match"]]}
chk("r3_frozen_32_files_sha", len(rows) == 32 and out["r3_files"]["all_match"], out["r3_files"]["mismatched"])
out["r3_report"] = {"abs": str(REPO / man["report"]), "sha256": sha(REPO / man["report"])}
chk("r3_report_sha", out["r3_report"]["sha256"] == EXP_REP == man["report_sha256"])
m1 = load(REPO / "docs/implementation/runtime/MC-07B2_stopped_manifest.json")  # 旧 36 清单
old_ok = [r for r in m1["files"] if r not in SRC and sha(REPO / r) == m1["files"][r]]
out["old36_now"] = {"non_source": len(m1["files"]) - 2, "non_source_unchanged": len(old_ok), "sources_now": {r: sha(REPO / r) for r in SRC}}
chk("old34_non_source_frozen_unchanged_now", len(old_ok) == len(m1["files"]) - 2 == 34)
chk("archived_two_source_bytes_eq_round1_frozen_and_witness",
    all(sha(ARCH / s) == m1["files"][s] == w["sha256"] for s, w in zip(SRC, man["baseline"]["exact_source_witnesses"])))
for s in SRC:
    fp[str((ARCH / s).resolve())] = sha(ARCH / s)
em = load(R1 / "evidence_manifest.json")
bad = [e["abs_path"] for e in em["review_outputs"] if sha(PFX + e["abs_path"]) != e["sha256"]]
out["round1_outputs"] = {"n": len(em["review_outputs"]) + 1, "changed": bad, "evidence_manifest_sha256_now": sha(R1 / "evidence_manifest.json")}
chk("round1_47_outputs_plus_manifest_unchanged", not bad and len(em["review_outputs"]) == 47, bad)
# ---- 适配器 AST：除 _validate 外模块级节点逐字相同 ----
a_old, a_new = (ARCH / SRC[0]).read_text(encoding="utf-8"), (REPO / SRC[0]).read_text(encoding="utf-8")
o, n = keyed(a_old), keyed(a_new)
ast_r = {"module_nodes": len(n), "changed": sorted(k for k in o if k in n and o[k][0] != n[k][0]),
         "added": sorted(set(n) - set(o)), "removed": sorted(set(o) - set(n))}
out["adapter_ast"] = ast_r
chk("adapter_ast_only_validate_changed", ast_r["changed"] == ["FunctionDef:_validate"] and not ast_r["added"] and not ast_r["removed"], ast_r)
vo, vn = (ast.get_source_segment(s, d["FunctionDef:_validate"][1]) for s, d in ((a_old, o), (a_new, n)))
diff = [l for l in difflib.unified_diff(vo.splitlines(), vn.splitlines(), lineterm="", n=0) if l[:1] in "+-" and l[:3] not in ("+++", "---")]
out["validate_diff_lines"] = diff
chk("validate_ascii_fullmatch_precedes_fromisoformat_codes_kept",
    vn.index('re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", v)') < vn.index("_dt.date.fromisoformat(v)")
    and "calendar_invalid" in vn and "window_not_month_aligned" in vn and len(vo) < len(vn))
# ---- 测试文件：原 25 方法 AST 零改动 + 新增 4 测试 + 新增代码静态安全 ----
t_old, t_new = (ARCH / SRC[1]).read_text(encoding="utf-8"), (REPO / SRC[1]).read_text(encoding="utf-8")
to, tn, ko, kn = ast.parse(t_old), ast.parse(t_new), keyed(t_old), keyed(t_new)
rep, old_n, new_n = {}, 0, 0
for name, c in classes(to).items():
    mo, mn = methods(c), methods(classes(tn)[name])
    same = [k for k in mo if k in mn and ast.dump(mo[k]) == ast.dump(mn[k])]
    newm = sorted(k for k in mn if k not in mo)
    rep[name] = {"old_methods": len(mo), "unchanged": len(same), "changed": sorted(k for k in mo if k in mn and k not in same),
                 "removed": sorted(k for k in mo if k not in mn), "new_methods": {k: scan(ast.get_source_segment(t_new, mn[k]) or "") for k in newm},
                 "fixture_assign": [ast.get_source_segment(t_new, x) for x in classes(tn)[name].body if isinstance(x, ast.Assign)]}
    old_n += sum(k.startswith("test") for k in mo)
    new_n += sum(k.startswith("test") for k in newm)
added_cls = {k: scan(ast.get_source_segment(t_new, kn[k][1]) or "") for k in kn if k not in ko and k.startswith("ClassDef")}
out["tests_ast"] = {"module_changed": sorted(k for k in ko if k in kn and ko[k][0] != kn[k][0]), "added": sorted(set(kn) - set(ko)),
                    "removed": sorted(set(ko) - set(kn)), "classes": rep, "added_classes": added_cls, "old_tests": old_n, "new_tests": new_n}
scans = [s for r in rep.values() for s in r["new_methods"].values()] + list(added_cls.values())
chk("tests_old_25_ast_unchanged_plus_4_new", old_n == 25 and new_n == 4
    and all(not r["changed"] and not r["removed"] for r in rep.values())
    and {k for r in rep.values() for k in r["new_methods"] if k.startswith("test_")} and not out["tests_ast"]["removed"], out["tests_ast"]["module_changed"])
chk("new_test_code_zero_network_zero_write_static", all(not s["forbidden_tokens"] and not s["query_core8_without_factory"] for s in scans),
    [s for s in scans if s["forbidden_tokens"] or s["query_core8_without_factory"]])
out["checks"], out["fingerprints"] = C, fp
(HERE / "r2_freeze_result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({"ok": all(c["ok"] for c in C), "n": len(C), "failed": [c for c in C if not c["ok"]], "adapter_ast": ast_r,
                  "validate_diff": diff, "tests": out["tests_ast"]}, ensure_ascii=True)[:5000])
sys.exit(0 if all(c["ok"] for c in C) else 1)
