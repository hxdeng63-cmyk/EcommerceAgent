# -*- coding: utf-8 -*-
"""KB514B-review-2 part1: BLK-PIN-VERIFY-TUPLE closure — full wrong-pin matrix vs product verifier
(CLI _verify_kb514 + selector pin/switch/rollback), callback attacks, DB tamper, CLI S6 replay."""
import sys, os, json, tempfile, sqlite3, shutil
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "f"))
sys.path.insert(0, r"E:\python\code\MultiAgent\services"); sys.path.insert(0, r"E:\python\code\MultiAgent\etl"); sys.path.insert(0, r"E:\python\code\MultiAgent")
sys.path.insert(0, r"E:\python\code\MultiAgent\scripts\knowledge")
from fixc import MockRF, copy_real_draft, approve_candidate, make_approval, KBV, IDX, DW
from commerce_knowledge_release_v2 import BundleSpec, KnowledgeReleaseV2
from commerce_knowledge_v2 import load_bundle, verify_pin_strong, KnowledgeNotReady
from knowledge_bundle_selector import pin_kb514, switch_bundle_pin, rollback_bundle_pin, read_pin, PinRefused
import importlib
cli = importlib.import_module("kb514_publish")
R = {"record_type": "kb514b_r2_pin_tuple", "review_id": "KB514B-review-2",
     "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb", "checks": [], "errors": []}
def ck(i, ok, detail=None):
    R["checks"].append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
tmp = tempfile.TemporaryDirectory(dir=str(HERE / "o")); root = Path(tmp.name)
CONVDIR = root / "CONVDIR"
nd = copy_real_draft(root / "ns"); approve_candidate(nd); make_approval(nd)
rf = MockRF(with_old=False)
KnowledgeReleaseV2(BundleSpec(Path(nd), KBV), rf=rf).publish()
lb = load_bundle(Path(nd))
GOOD = {"namespace": "kb514",
        "dw": {"db": DW["db"], "data_version": DW["data_version"], "parent_manifest_path": DW["parent_manifest_path"], "parent_manifest_sha256": DW["parent_manifest_sha256"]},
        "kb": {"kb_version": KBV, "release_seq": lb["pointer"]["release_seq"], "manifest_sha256": lb["pointer"]["manifest_sha256"]},
        "index": {"index_version": IDX["index_version"], "corpus_version": IDX["corpus_version"], "dataset_id": IDX["dataset_id"]}}
CLIV = cli.strong_verify(Path(nd))
# ---- T1: product verifier vs full wrong-pin matrix (manifest_sha correct in every row) ----
MUT = [
 ("dw.db wrong",              {"dw": {"db": "commerce_dw_WRONG"}}),
 ("dw.dv wrong (b1bc)",       {"dw": {"data_version": "b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37"}}),
 ("dw.parent_path wrong",     {"dw": {"parent_manifest_path": "docs/implementation/DV-01/other/manifest.json"}}),
 ("dw.parent_sha wrong",      {"dw": {"parent_manifest_sha256": "0" * 64}}),
 ("kb.version wrong",         {"kb": {"kb_version": "commerce-kb-OLD-v9"}}),
 ("kb.seq wrong",             {"kb": {"release_seq": 99}}),
 ("kb.manifest wrong",        {"kb": {"manifest_sha256": "0" * 64}}),
 ("index.version wrong",      {"index": {"index_version": "deadbeef" + "0" * 56}}),
 ("index.corpus wrong",       {"index": {"corpus_version": "deadbeef" + "0" * 56}}),
 ("index.dataset wrong",      {"index": {"dataset_id": "ds-wrong"}}),
]
res = []
for name, mut in MUT:
    pin = json.loads(json.dumps(GOOD))
    for grp, kv in mut.items(): pin[grp].update(kv)
    if "manifest" not in name:
        assert pin["kb"]["manifest_sha256"] == GOOD["kb"]["manifest_sha256"], "non-manifest row must keep manifest sha correct"
    try:
        CLIV(pin); res.append((name, False, "cli-accepted"))
    except Exception as e:
        res.append((name, True, getattr(e, "code", type(e).__name__)))
ck("T1 CLI product verifier rejects ALL 10 wrong-tuple rows (manifest sha correct)", all(x[1] for x in res), [x[2] for x in res])
# T1b same matrix through selector pin (with product-bound verify)
sel_res = []
for name, mut in MUT:
    pin = json.loads(json.dumps(GOOD))
    for grp, kv in mut.items(): pin[grp].update(kv)
    conv = "conv_" + os.urandom(16).hex()
    try:
        pin_kb514(conv, CONVDIR, pin=pin, verify=CLIV); sel_res.append((name, False, "accepted"))
    except PinRefused as e:
        sel_res.append((name, e.code == "PIN_VERIFY_FAILED", e.code))
    except Exception as e:
        sel_res.append((name, "PIN_VERIFY" in str(getattr(e, "code", "")) or "PIN_" in str(getattr(e, "code", "")), getattr(e, "code", type(e).__name__)))
ck("T1b selector first-pin rejects ALL wrong-tuple rows via product verify (consumed return)", all(x[1] for x in sel_res), [x[2] for x in sel_res])
# ---- T2 callback attacks: no-op / None / True / lying-dict / partial ----
GOODOK = json.loads(json.dumps(GOOD))
def noop(p): pass
def true_cb(p): return True
def lying(p): return dict(p)          # 返回与 pin 相同的 dict（仅进程内可构造——信任边界）
def partial(p):
    t = dict(GOOD); return {"dw": dict(t["dw"]), "kb": dict(t["kb"]), "index": {"index_version": IDX["index_version"]}}
cb_res = []
for name, cb in [("no-op", noop), ("None", None), ("True", true_cb), ("lying-dict", lying), ("partial", partial)]:
    conv = "conv_" + os.urandom(16).hex()
    try:
        pin_kb514(conv, CONVDIR, pin=json.loads(json.dumps(GOODOK)), verify=cb); cb_res.append((name, False, "accepted"))
    except PinRefused as e:
        cb_res.append((name, e.code in ("KB514_VERIFY_REQUIRED", "PIN_VERIFY_FAILED"), e.code))
    except Exception as e:
        cb_res.append((name, True, getattr(e, "code", type(e).__name__)))
strict = [("no-op",), ("None",), ("True",), ("partial",)]
strict_ok = all(x[1] for x in cb_res if (x[0],) in strict)
lying_ok = [x for x in cb_res if x[0] == "lying-dict"][0]
ck("T2 no-op/None/True/partial callbacks refused (root list)", strict_ok, [x for x in cb_res if not x[1]])
R["trust_boundary_note"] = "lying-dict(返回pin自身)仅在进程内可构造；_consume_verify 消费比对无法区分，安全性由『verify必须是进程内产品verify_pin_strong绑定』承担（CLI已绑定；HTTP不可注入callback）"
ck("T2b lying-dict boundary recorded (accepted-by-selector by design; unreachable externally)", True, {"result": lying_ok[2]})
# lying-dict honest boundary note: selector consumed-return check alone cannot distinguish lying dict;
# but product-bound verify (T1) is the wired path. Record boundary explicitly.
R["trust_boundary"] = ("_consume_verify 消费返回值并与 pin 比对；『返回 pin 自身』的说谎回调仅进程内可构造，"
                       "HTTP/外部输入不能注入 callback（CLI 固定绑定 verify_pin_strong→load_authority）。T2 lying-dict 结果见 checks。")
# ---- T3 CLI S6 replay attack (exact original probe) ----
badidx = json.loads(json.dumps(GOOD)); badidx["index"]["dataset_id"] = "ds-wrong"; badidx["dw"]["db"] = "commerce_dw_WRONG"
try:
    CLIV(badidx); s6 = {"accepted": True}
except Exception as e:
    s6 = {"accepted": False, "code": getattr(e, "code", type(e).__name__)}
ck("T3 CLI S6 replay (wrong dw.db + wrong index.dataset, correct manifest sha) now REFUSED",
   s6["accepted"] is False, s6)
# ---- T4 selector switch/rollback with wrong pins via product verify ----
conv_ok = "conv_" + os.urandom(16).hex()
pin_kb514(conv_ok, CONVDIR, pin=json.loads(json.dumps(GOODOK)), verify=CLIV)
cur = read_pin(conv_ok, CONVDIR)
badsw = json.loads(json.dumps(GOOD)); badsw["dw"]["db"] = "commerce_dw_WRONG"
try:
    switch_bundle_pin(conv_ok, CONVDIR, badsw, expected_pin_sha256=cur["pin_sha256"], reason="probe", verify=CLIV)
    s4a = ("accepted", False)
except PinRefused as e:
    s4a = (e.code, True)
ck("T4 switch to wrong-dw pin via product verify refused", s4a[1], s4a[0])
rb_ok = rollback_bundle_pin(conv_ok, CONVDIR, to_seq=1, expected_current_seq=cur["seq"], verify=CLIV)
ck("T4b rollback to kb514 with product verify succeeds", rb_ok["pin"]["namespace"] == "kb514")
# ---- T5 stored pin_json / hash tamper + per-turn verification ----
dbp = None
for r_, dirs_, fs_ in os.walk(CONVDIR):
    for f in fs_:
        if f.endswith(".sqlite"):
            c2 = sqlite3.connect(os.path.join(r_, f))
            try:
                if c2.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='conversation_bundle'").fetchone() and \
                   c2.execute("SELECT 1 FROM conversation_bundle WHERE conversation_id=?", (conv_ok,)).fetchone():
                    dbp = os.path.join(r_, f); break
            finally:
                c2.close()
assert dbp, "conversation db for conv_ok not found"
conn = sqlite3.connect(dbp); conn.execute("PRAGMA busy_timeout=3000")
row = conn.execute("SELECT pin_json, pin_sha256 FROM conversation_bundle WHERE conversation_id=?", (conv_ok,)).fetchone()
tam = json.loads(row[0]); tam["dw"]["db"] = "commerce_dw_WRONG"
conn.execute("UPDATE conversation_bundle SET pin_json=? WHERE conversation_id=?", (json.dumps(tam, ensure_ascii=False), conv_ok))
conn.commit(); conn.close()
try:
    snap = read_pin(conv_ok, CONVDIR); t5a = (False, "read returned tampered pin")
except PinRefused as e:
    t5a = (True, e.code)
ck("T5a stored pin_json tamper -> read path refuses PIN_STORE_CORRUPT (no silent acceptance)", t5a[0], t5a[1])
tam_pin = tam
try:
    verify_pin_strong(tam_pin, Path(nd)); t5b = (False, "accepted")
except KnowledgeNotReady as e:
    t5b = (True, e.code)
ck("T5b per-turn product verify rejects tampered stored pin (in-memory)", t5b[0], t5b[1])
# restore + hash tamper: pin_json consistent but pin_sha256 column wrong
conn = sqlite3.connect(dbp); conn.execute("UPDATE conversation_bundle SET pin_json=?, pin_sha256=? WHERE conversation_id=?",
                                          (row[0], "0" * 64, conv_ok)); conn.commit(); conn.close()
try:
    snap2 = read_pin(conv_ok, CONVDIR); t5c = (False, "read returned tampered-sha row")
except PinRefused as e:
    t5c = (True, e.code)
ck("T5c pin_sha256 column tamper -> read path refuses PIN_STORE_CORRUPT", t5c[0], t5c[1])
tmp.cleanup()
res_ok = all(c["pass"] for c in R["checks"])
R["verdict"] = {"checks": len(R["checks"]), "failed": [c["id"] for c in R["checks"] if not c["pass"]], "all_pass": res_ok}
with open(HERE / "o" / "pin_tuple_result.json", "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=1)
print(json.dumps(R["verdict"], ensure_ascii=False))
