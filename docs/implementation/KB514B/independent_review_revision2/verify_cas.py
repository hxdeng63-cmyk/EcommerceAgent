# -*- coding: utf-8 -*-
"""KB514B-review-2 part4: ROOT-CAS-ATOMIC — true cross-process races (subprocess workers), seq/history continuity."""
import sys, os, json, time, subprocess, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "f"))
sys.path.insert(0, r"E:\python\code\MultiAgent\services"); sys.path.insert(0, r"E:\python\code\MultiAgent")
PYV = r"E:\python\code\MultiAgent\.venv\Scripts\python.exe"
from fixc import MockRF, copy_real_draft, approve_candidate, make_approval, KBV, IDX
from commerce_knowledge_release_v2 import BundleSpec, KnowledgeReleaseV2
from commerce_knowledge_v2 import load_bundle
from knowledge_bundle_selector import read_pin, history, pin_sha256, pin_kb514 as _pin_kb514, PinRefused
import importlib as _il
sys.path.insert(0, r"E:\python\code\MultiAgent\scripts\knowledge")
sys.path.insert(0, r"E:\python\code\MultiAgent")
_cli = _il.import_module("kb514_publish")
def pin_kb514(conv, root, *, pin, verify, reason="seed"):
    return _pin_kb514(conv, root, pin=pin, verify=verify, reason=reason)
R = {"record_type": "kb514b_r2_cas", "review_id": "KB514B-review-2",
     "reviewer_session": "session-f52127e1-da7c-4943-83d0-507080af42eb", "checks": [], "errors": []}
def ck(i, ok, detail=None):
    R["checks"].append({"id": i, "pass": bool(ok), **({"detail": detail} if detail is not None else {})}); return bool(ok)
tmp = tempfile.TemporaryDirectory(dir=str(HERE / "o")); root = Path(tmp.name)
nd = copy_real_draft(root / "ns"); approve_candidate(nd); make_approval(nd)
rf = MockRF(with_old=False)
KnowledgeReleaseV2(BundleSpec(Path(nd), KBV), rf=rf).publish()
lb = load_bundle(Path(nd))
CONVS = str(root / "convs")
CONV = "conv_" + "a" * 32
GOODB = json.dumps({"namespace": "kb514",
                    "dw": {"db": "commerce_dw_cand_g514423729791", "data_version": "514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0",
                           "parent_manifest_path": "docs/implementation/DV-02/revision2/warehouse_runs/b_8f61fb4d2d721259_69d11b9c/run_3bafae84d0fb/manifest.json",
                           "parent_manifest_sha256": "bba39105016521ce3846fc10e0b9511dc76942710bb7c6075ebe7dbad98533b2"},
                    "kb": {"kb_version": KBV, "release_seq": lb["pointer"]["release_seq"], "manifest_sha256": lb["pointer"]["manifest_sha256"]},
                    "index": {"index_version": IDX["index_version"], "corpus_version": IDX["corpus_version"], "dataset_id": IDX["dataset_id"]}})
GO = str(root / "go")
ENV = {k: os.environ.get(k, "") for k in ("SystemRoot", "PATH", "TEMP", "TMP")}
ENV["TMP"] = ENV["TEMP"] = str(HERE / "o" / "tmp")
def worker(payload):
    payload = dict(payload); payload["go"] = GO
    return subprocess.Popen([PYV, "-B", "-X", "utf8", str(HERE / "f" / "cas_worker.py"), json.dumps(payload, ensure_ascii=False)],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=ENV)
def collect(ps):
    outs = []
    for p in ps:
        o, e = p.communicate(timeout=120)
        try: outs.append(json.loads(o.strip().splitlines()[-1]))
        except Exception: outs.append({"status": "unparsed", "out": o[-160:], "err": e[-160:]})
    return outs
def shoot(payloads):
    for f in (GO,):
        if os.path.exists(f): os.remove(f)
    ps = [worker(x) for x in payloads]
    time.sleep(0.6)              # workers parked on barrier
    open(GO, "w").close()        # release simultaneously
    return collect(ps)
# ---- R1: cross-process switch race on same expected sha ----
# seed: first pin kb514 (seq1) via single process; then two processes switch to legacy with same expected sha
pin = json.loads(GOODB)
SV = _cli.strong_verify(Path(nd))
r = pin_kb514(CONV, CONVS, pin=pin, verify=SV)
seed_sha = r["pin_sha256"]
LEG = {"namespace": "legacy", "dw": {"db": "commerce_dw_cand_gb1bc516f5a49_r01", "data_version": "b1bc516f5a49736daabc4b3da6393d178c6fdd0e95be7d7ee1ae9a1606b8aa37"},
       "kb": {"kb_version": "commerce-m5-kb-v1", "release_seq": 4, "manifest_sha256": "6fc93719e881b5d137a0ecf840ad28d2fd0afd3cb72c51e505914312bad50ab7"},
       "index": {"index_version": IDX["index_version"], "corpus_version": IDX["corpus_version"], "dataset_id": IDX["dataset_id"]}}
outs = shoot([{"mode": "switch", "conv": CONV, "root": CONVS, "pin": LEG, "expected": seed_sha, "reason": "p1"},
              {"mode": "switch", "conv": CONV, "root": CONVS, "pin": LEG, "expected": seed_sha, "reason": "p2"}])
oks = [o for o in outs if o.get("status") == "ok"]
cas = [o for o in outs if o.get("status") == "refused" and o.get("code") == "PIN_CAS_FAILED"]
h1 = history(CONV, CONVS)
ck("R1 cross-process switch race: exactly one wins, other PIN_CAS_FAILED; history [1,2] continuous no gap",
   len(oks) == 1 and len(cas) == 1 and [h["seq"] for h in h1] == [1, 2], {"outs": outs, "hist": [h["seq"] for h in h1]})
cur1 = read_pin(CONV, CONVS)
# ---- R2: cross-process rollback race on same expected seq ----
outs = shoot([{"mode": "rollback", "conv": CONV, "root": CONVS, "to_seq": 1, "expected_current_seq": cur1["seq"], "ns": str(Path(nd))},
              {"mode": "rollback", "conv": CONV, "root": CONVS, "to_seq": 1, "expected_current_seq": cur1["seq"], "ns": str(Path(nd))}])
oks = [o for o in outs if o.get("status") == "ok"]
cas = [o for o in outs if o.get("status") == "refused" and o.get("code") == "PIN_CAS_FAILED"]
h2 = history(CONV, CONVS)
ck("R2 cross-process rollback race: exactly one wins, other CAS_FAILED; history [1,2,3] continuous",
   len(oks) == 1 and len(cas) == 1 and [h["seq"] for h in h2] == [1, 2, 3], {"outs": outs, "hist": [h["seq"] for h in h2]})
# ---- R3: cross-process first-pin race: exactly one history row ----
CONV2 = "conv_" + "b" * 32
outs = shoot([{"mode": "firstpin", "conv": CONV2, "root": CONVS, "pin": json.loads(GOODB), "ns": str(Path(nd)), "reason": "p1"},
              {"mode": "firstpin", "conv": CONV2, "root": CONVS, "pin": json.loads(GOODB), "ns": str(Path(nd)), "reason": "p2"}])
h3 = history(CONV2, CONVS)
ck("R3 cross-process first-pin race: exactly one history row (one winner, loser existing/no-op)",
   len(h3) == 1, [o.get("status") for o in outs] + [h["seq"] for h in h3])
# ---- R4: txn structure: no ROLLBACK-then-reinsert pattern (source audit) ----
src = open(r"E:\python\code\MultiAgent\services\knowledge_bundle_selector.py", encoding="utf-8").read()
i = src.find("def _write_in_txn")
body = src[i:i+2200]
_b = src.split('def _write_in_txn')[1].split('def ')[0]
_entry_ok = all('_write_in_txn(' in src.split('def ' + fn)[1].split('def ')[0] for fn in ('pin_kb514', 'switch_bundle_pin', 'rollback_bundle_pin'))
ck('R4 source audit: _write_in_txn single BEGIN IMMEDIATE txn, in-txn ROLLBACK+PIN_CAS_FAILED, all 3 entry points route through it',
   _b.count('"BEGIN IMMEDIATE"') == 1 and '"COMMIT"' in _b and '"ROLLBACK"' in _b and 'PIN_CAS_FAILED' in _b and _entry_ok)
ck("R5 no in-process lock variable (only docstring mention); correctness via sqlite write lock",
   "_LOCK =" not in src and "threading.Lock" not in src and "_LOCK" in src)
tmp.cleanup()
res_ok = all(c["pass"] for c in R["checks"])
R["verdict"] = {"checks": len(R["checks"]), "failed": [c["id"] for c in R["checks"] if not c["pass"]], "all_pass": res_ok}
with open(HERE / "o" / "cas_result.json", "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=1)
print(json.dumps(R["verdict"], ensure_ascii=False))
