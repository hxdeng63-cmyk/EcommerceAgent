# -*- coding: utf-8 -*-
"""KB514 pure-file verifier (script 2/2): stdlib only, E repo READ-ONLY, writes only evidence_manifest.json beside itself.
Independently re-derives every checkable claim from file bytes (no DB/HTTP/git). Exit 0 only when all checks pass."""
import hashlib, json, os, pathlib, sys, datetime
R = pathlib.Path(r"E:\python\code\MultiAgent"); O = pathlib.Path(__file__).resolve().parent
rd = lambda p: json.loads((R / p).read_text(encoding="utf-8-sig"))
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
sha_r = lambda p: sha(R / p) if (R / p).is_file() else "MISSING"
sha_t = lambda t: hashlib.sha256(t.encode("utf-8")).hexdigest()
ld = lambda n: json.loads((O / n).read_text(encoding="utf-8"))
C = []
def ck(name, ok, detail=None):
    C.append({"check": name, "pass": bool(ok), **({"detail": detail} if detail not in (None, [], {}) else {})}); return bool(ok)
# ---- A: live KB slot (commerce_m5, seq 4) ----
KB = "knowledge/generated/commerce_m5/"; RT = "docs/implementation/runtime/"
man, cur, gate = rd(KB + "kb_manifest.json"), rd(KB + "release/current.json"), rd(KB + "release/gate.json"); E = man["entries"]
ms = sha_r(KB + "kb_manifest.json"); ids = [e["entry_id"] for e in E]
ck("A1 manifest sha == pointer.manifest_sha256", ms == cur["manifest_sha256"], ms)
ck("A2 current released + gate open + seq equal", cur["state"] == "released" and cur["gate"] == "open" and gate["state"] == "open" and gate["release_seq"] == cur["release_seq"] == 4)
ck("A3 kb_version manifest == pointer", man["kb_version"] == cur["kb_version"])
ck("A4 28 entries, content_sha256 == sha256(body_lines)", len(E) == 28 and all(sha_t("\n".join(e["body_lines"])) == e["content_sha256"] for e in E))
ck("A5 pointer bindings == entries (doc/chunk/content/ktype)", sorted(cur["bindings"]) == sorted(ids) and all(
    cur["bindings"][e["entry_id"]]["content_sha256"] == e["content_sha256"] and cur["bindings"][e["entry_id"]]["ktype"] == e["ktype"] for e in E))
ck("A6 content_binding_sha256 recomputed", sha_t(json.dumps([{"eid": e["entry_id"], "csha": e["content_sha256"]} for e in E], ensure_ascii=False, sort_keys=True)) == cur["content_binding_sha256"])
ck("A7 staging entries == manifest entries", rd(KB + "staging/entries_staged.json")["entries"] == E)
ck("A8 source_bindings sha == actual", all(v["sha256"] == sha_r(v["path"]) for v in man["source_bindings"].values()))
ck("A9 builder sha == actual", man["builder"]["sha256"] == sha_r(man["builder"]["path"]))
ck("A10 every entry source_sha256 == actual source file", all(e["source_sha256"] == sha_r(e["source_path"]) for e in E))
# ---- B: deliverables vs sources ----
ENUM = ("REUSE_EXACT", "REGENERATE", "LEGACY_ONLY", "BLOCKED")
mx, sn, pl, rp, dec = (ld(n) for n in ("compatibility_matrix.json", "current_snapshot.json", "implementation_plan.json", "execution_report.json", "entry_decisions.json"))
rows = mx["entries"]
ck("B1 matrix rows == manifest ids/ktypes, dispositions in enum", [r["entry_id"] for r in rows] == ids and all(r["ktype"] == e["ktype"] for r, e in zip(rows, E)) and all(r["disposition"] in ENUM for r in rows))
summ = {k: sum(1 for r in rows if r["disposition"] == k) for k in ENUM}
ck("B2 disposition summary consistent", summ == mx["headline"]["dispositions"] == sn["disposition_summary"] and sum(summ.values()) == 28, summ)
ck("B3 decisions: one per entry, same order, same disposition", [d["entry_id"] for d in dec] == ids and all(d["disposition"] == r["disposition"] for d, r in zip(dec, rows)))
ck("B4 matrix current_doc == pointer bindings", all(r["current_doc"] == {k: cur["bindings"][r["entry_id"]][k] for k in ("doc_id", "doc_name", "chunk_id", "content_sha256")} for r in rows))
ck("B5 matrix subject binds live manifest/seq/dv", mx["subject"]["manifest_sha256"] == ms and mx["subject"]["release_seq"] == 4 and mx["subject"]["data_version"] == cur["data_version"])
ck("B5b report by-ktype and id lists == matrix", rp["disposition_by_ktype"] == mx["headline"]["by_ktype"] and all(
    sorted(r["entry_id"] for r in rows if r["disposition"] == d) == sorted(rp["entries_by_disposition"][d]) for d in ENUM) and rp["disposition_summary"] == summ)
acc = []
def quoted(o):  # every {path, sha256} evidence quote anywhere in the two generated files
    if isinstance(o, dict):
        if isinstance(o.get("path"), str) and isinstance(o.get("sha256"), str) and (R / o["path"]).is_file(): acc.append((o["path"], o["sha256"]))
        for v in o.values(): quoted(v)
    elif isinstance(o, list):
        for v in o: quoted(v)
quoted(mx); quoted(sn); quoted(pl); quoted(rp)
bad = sorted({p for p, s in acc if sha_r(p) != s}); ck("B6 quoted evidence sha == actual bytes", not bad, {"quotes": len(acc), "mismatch": bad})
ck("B7 denominators 28 vs 800 distinct", sn["datasets_denominators"]["kb_knowledge"]["chunk_count"] == 28 and sn["datasets_denominators"]["m4_review_corpus"]["chunk_count"] == 800
    and sn["datasets_denominators"]["kb_knowledge"]["dataset_id"] != sn["datasets_denominators"]["m4_review_corpus"]["dataset_id"])
ck("B7b snapshot chunk_mapping == pointer bindings; per-row evidence_refs resolve to the evidence registry",
   sn["kb_live_slot"]["chunk_mapping"] == {k: {"doc_id": v["doc_id"], "chunk_id": v["chunk_id"]} for k, v in cur["bindings"].items()}
   and all(set(r["evidence_refs"]) <= set(mx["evidence"]) and r["evidence_refs"] for r in rows))
rl = sn["dv04_kb_relabel_evidence"]
ck("B8 relabel evidence: bodies reused, labels changed", rl["all_body_lines_identical"] and rl["all_content_sha256_identical"] and rl["derived_dataset_id_same_as_live"]
    and "data_version" in rl["manifest_top_level_fields_changed"] and rl["derived_current"]["release_seq"] == 5 and rl["derived_current"]["data_version"] != cur["data_version"])
ck("B9 active DV is still b1bc (candidate not activated)", sn["active_dv"]["active_data_version"]["active_data_version"] == cur["data_version"] and sn["active_dv"]["production_release_backups_dir_exists"] is False)
# ---- C: integrity lists + plan file scope ----
led, prot, u3, sc = rd(RT + "u1_status.json"), rd(RT + "U1_pre_dispatch_snapshot/manifest.json"), rd(RT + "u3_status.json"), rd(RT + "MC-07B2_scope_and_ownership.json")
P645 = {r["path"]: r["sha256"].lower() for r in prot["files"]}; LEG = set(led["current_source_bindings"])
MAN = {s for a in [u3["source_evolution_authorization"]] + u3.get("source_evolution_authorizations", []) for s in a["scope"]}
def guard(p): return (["PROTECTED645" + ("" if P645[p] == sha_r(p) else ":BYTE_DIFFERS")] if p in P645 else []) + (["LEGACY_BINDING"] if p in LEG else []) + (["U3_MANAGED"] if p in MAN else []) or ["UNBOUND_IN_3_LISTS"]
ck("C1 protected manifest sha == ledger binding", sha_r(led["baseline_manifest"]) == led["baseline_manifest_sha256"])
ck("C2 integrity counts 645 / 11342 / 12", len(P645) == 645 and len(LEG - MAN) == 11342 and len(MAN) == 12)
drift = sorted(p for p, s in P645.items() if not (R / p).is_file() or sha_r(p) != s)
ck("C3 protected645 byte-identical to signed baseline (whole repo, now)", not drift, drift[:20])
fs = pl["file_scope"]; new = [f for f in fs if f["action"] == "ADD_NEW"]; old = [f for f in fs if f["action"] != "ADD_NEW"]
ck("C4 ADD_NEW files do not exist in E", all(not (R / f["path"]).exists() and f["sha256"] is None for f in new), [f["path"] for f in new if (R / f["path"]).exists()])
wrong = [f["path"] for f in old if not (R / f["path"]).is_file() or f["sha256"] != sha_r(f["path"]) or sorted(f["guard"]) != sorted(guard(f["path"]))]
ck("C5 existing file_scope: sha256 + guard recomputed", not wrong, wrong)
ck("C6 every protected file in scope is DO_NOT_MODIFY or gated by a protected-release grant", all(f["action"] in ("DO_NOT_MODIFY", "OVERWRITE_ONLY_AFTER_PROTECTED_RELEASE_GRANT") for f in fs if "PROTECTED645" in f["guard"]),
   [f["path"] for f in fs if "PROTECTED645" in f["guard"] and f["action"] not in ("DO_NOT_MODIFY", "OVERWRITE_ONLY_AFTER_PROTECTED_RELEASE_GRANT")])
extra = sorted({v["path"] for v in rp["verified_facts"]} | {s["path"] for f in fs for s in f.get("signed_sources", [])})
ck("E1 report verified_facts + plan signed_sources sha == actual", all(sha_r(p) == s for p, s in [(v["path"], v["sha256"]) for v in rp["verified_facts"]] + [(s["path"], s["sha256"]) for f in fs for s in f.get("signed_sources", [])]))
mm = sorted(k for k, v in sc["immutable_source_witnesses"].items() if not (R / k).is_file() or sha_r(k) != v.lower())
ck("E2 MC-07B2 frozen witnesses unchanged", not mm, mm)
ck("E3 parent manifest sha == root-adopted value", sha_r(mx["target"]["parent_manifest"]["path"]) == "bba39105016521ce3846fc10e0b9511dc76942710bb7c6075ebe7dbad98533b2")
# ---- D: report flags / read-only proof ----
ck("D1 report flags + real session id + actual_turn 1", rp["ready_for_review"] is True and rp["stopped_writing"] is True and rp["self_approved"] is False and rp["planning_only"] is True
    and rp["local_release"] is False and rp["full_project"] is False and rp["producer_session"] == os.environ.get("DSH_SESSION_ID") and rp["actual_turn"] == 1)
ck("D2 provider/model/tier are null (not self-verifiable)", all(rp[k] is None for k in ("provider", "model", "tier")))
anchor = (O / "kb514_build.py").stat().st_ctime  # first file written in this workspace
late = sorted({p for p, _ in acc if (R / p).stat().st_mtime > anchor})
ck("D3 no cited E file modified since this workspace started writing", not late, late)
mds = [(n, s) for n, s in (("execution_report.md", "producer_session"), ("implementation_plan.md", "planning_only"))]
ck("D4 md deliverables exist, non-empty, name the session", all((O / n).is_file() and (O / n).stat().st_size > 200 and rp["producer_session"] in (O / n).read_text(encoding="utf-8") for n, _ in mds))
# ---- evidence manifest (real SHA; this file is written last and cannot contain its own hash) ----
paths = sorted({p for p, _ in acc} | {v["path"] for v in rp["verified_facts"]} | {f["path"] for f in old} | {RT + "u1_status.json", RT + "U1_pre_dispatch_snapshot/manifest.json", RT + "u3_status.json", RT + "MC-07B2_scope_and_ownership.json"})
line = lambda p: len(p.read_text(encoding="utf-8").splitlines())
out = {"record_type": "kb514_evidence_manifest", "generated_by": "inventory.py (stdlib file reads only; no DB/HTTP/git)", "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
       "repo_readonly": str(R), "workspace": str(O), "producer_session": os.environ.get("DSH_SESSION_ID"), "all_pass": all(c["pass"] for c in C), "check_count": len(C), "failed": [c["check"] for c in C if not c["pass"]],
       "checks": C, "evidence_files": [{"path": p, "sha256": sha_r(p), "bytes": (R / p).stat().st_size} for p in paths],
       "deliverables": [{"path": q.name, "sha256": sha(q), "bytes": q.stat().st_size, **({"lines": line(q)} if q.suffix == ".py" else {})} for q in sorted(O.iterdir()) if q.is_file() and q.name != "evidence_manifest.json"],
       "not_in_manifest": ["evidence_manifest.json (self)", "core8 unfrozen code (services/commerce_metric_expansion/core8_cand_adapter.py + its test) intentionally not read"]}
(O / "evidence_manifest.json").write_bytes(json.dumps(out, ensure_ascii=False, indent=1).encode("utf-8") + b"\n")
print(json.dumps({"all_pass": out["all_pass"], "checks": len(C), "failed": out["failed"], "evidence_files": len(paths), "deliverables": len(out["deliverables"]), "lines": line(O / "inventory.py")}, ensure_ascii=True))
sys.exit(0 if out["all_pass"] else 1)
