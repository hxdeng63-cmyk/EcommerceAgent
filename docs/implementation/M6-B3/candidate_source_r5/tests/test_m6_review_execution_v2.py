# -*- coding: utf-8 -*-
"""M6-B3 candidate tests (revision3): services/m6_review_execution_v2.py — REAL driver chain on isolated fake stores (SYNTHETIC).

标注：全部 SYNTHETIC（fake writer/reader/RF/profile stores + FixtureTrust）；不是真库、不是真 RF；无真实 authority/registry。
正向链走**实际 driver 代码**：load_execution_plan（文件 SHA + 子计划独立重算）→ build_load_plan（精确 keys）→ apply_load（writer executemany %s + reader 回读）
→ paginate_unique / verify_batch_subset / prove_one_chunk → release_payload / verify_release_against_authority。
负向：计划篡改/缺 keys/多 keys/SQL 漂移/占位符混用/读回错漏行错 SHA/同名不同 ID/过期每次 mutation/换 payload/binding/目录前缀冲突/原子失败/不可覆盖/恢复。
"""
from __future__ import annotations

import importlib.util as _ilu
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

CAND = Path(__file__).resolve().parents[1]
REPO = CAND.parents[3]
SCRATCH = REPO / "Temp/kb514_author/M6-B3/source25_r5_fresh_author2/unit_scratch/test_m6_review_execution_v2"   # source25 r5: scratch only inside the author's allowed output dir
SCRATCH.mkdir(parents=True, exist_ok=True)


def _tmp():
    return tempfile.TemporaryDirectory(dir=SCRATCH)


def _load(name, path):
    spec = _ilu.spec_from_file_location(name, str(path)); mod = _ilu.module_from_spec(spec); sys.modules[name] = mod; spec.loader.exec_module(mod); return mod


E = _load("m6_exec_t", CAND / "services/m6_review_execution_v2.py")
P = _load("m6_prov_t", CAND / "services/m6_review_provisioning_v2.py")
META = _load("m6_meta_t", CAND / "services/m6_review_metadata_v2.py")
AUTH = _load("m6_auth_t", CAND / "services/m6_authority_v2.py")
NOW = datetime(2026, 12, 16, 7, 0, tzinfo=timezone.utc)
EXP = "2030-01-01T00:00:00+08:00"
PARENT = {"db": "commerce_dw_cand_g514423729791", "data_version": "514423729791a8eb73e88c7bbfca4795405552728e42f1e0751e3bf9afc163f0", "manifest_path": "x", "manifest_sha256": "bba39105016521ce38c6fc10e0b9511dc76942710bb7c6075ebe7dbad98533b2"}
TARGET = {"db": META.NEW_DB, "tables": list(META.TABLES)}


def _k(i):
    return f"rk_012b61c7593e34f5_{i:06d}"


def _records(n, start=1):
    out = {}
    for i in range(start, start + n):
        txt = f"Bom {i}\nGostei {i}"
        out[_k(i)] = {"review_key": _k(i), "sanitized_text": txt, "sanitized_version": "m4san1_7548f8a6328430b99ff05fe5",
                      "hashes": {"sanitized_text_sha256": __import__("hashlib").sha256(txt.encode()).hexdigest()}}
    return out


def _batches(records, per=2):
    keys = sorted(records); out = []
    for i in range(0, len(keys), per):
        chunk = keys[i:i + per]
        out.append({"batch_index": i // per, "n_keys": len(chunk), "keys": chunk, "batch_sha256": E.digest(chunk), "key_first": chunk[0], "key_last": chunk[-1]})
    return out


def _plan(records, batches, *, cv="1" * 64, iv="2" * 64, raw="3" * 64, tamper=None):
    probe_keys = E.select_probe_keys(batches, 3) if batches else []
    plan = {"corpus_version": cv, "index_version": iv, "dataset_name": META.DATASET_NAME_V2, "new_db": META.NEW_DB, "tables": list(META.TABLES), "dataset_id": None,
            "load": {"batch_size": 2000, "n_batches": len(batches), "n_rows": len(records), "delete_statements": []},
            "index_actions": {"steps": [{"seq": 1, "action": "create_dataset", "mutation": True, "requires": "trusted grant action=create_dataset"},
                                        {"seq": 12, "action": "async_parse_documents", "mutation": True, "requires": "trusted grant action=parse"}], "pagination": {"completion": "short page"}},
            "rf_create_wire_contract": dict(E.RF_CREATE_WIRE_CONTRACT),
            "parser_wire_translation": dict(E.PARSER_WIRE_TRANSLATION),
            "parser_readback_rule": dict(E.PARSER_READBACK_RULE),
            "index_identity": {"index_rule": "m6-index-identity-v2", "corpus_version": cv, "index_manifest_sha256": "c" * 64, "dw_parent": PARENT, "dataset_name_planned": META.DATASET_NAME_V2,
                               "embedding_model": META.EMBEDDING_MODEL, "parser_config": dict(META.PARSER_CONFIG), "doc_naming": "m6r_<review_key>.txt"},
            "planned_statements": META.planned_statements(),
            "inputs": {"corpus_version": cv, "corpus_manifest_sha256": "c" * 64, "accepted_keys_sha256": "a" * 64, "sanitized_reviews_sha256": "s" * 64, "raw_source_data_version": raw,
                       "n_accepted": len(records), "n_batches": len(batches), "batches": [{"batch_index": b["batch_index"], "file": f"batches/batch_{b['batch_index']:04d}.json", "n_keys": b["n_keys"], "batch_sha256": b["batch_sha256"]} for b in batches]},
            "probe": {"n": len(probe_keys), "rule": E.PROBE_RULE, "keys": probe_keys, "batch_index": 0},
            "corpus_reuse": {"raw_source_data_version": raw}}
    if tamper:
        tamper(plan)
    plan["subplan_digests"] = E.subplan_digests(plan)
    return plan


def _write_plan(tmp: Path, plan: dict) -> Path:
    p = tmp / "execution_plan.json"; p.write_text(json.dumps(plan, sort_keys=True), encoding="utf-8"); return p


def _grant(plan_file_sha, *, iv, cv, actions=("load_text", "create_dataset", "upload", "parse", "load_index_map", "probe"), exp=EXP):
    return {"record_type": "m6-execution-grant", "authority": "root", "stage": "M6-B3", "execution_plan_sha256": plan_file_sha, "corpus_version": cv, "index_version": iv,
            "dataset_name": META.DATASET_NAME_V2, "target": TARGET, "allowed_actions": list(actions), "expires_at": exp}


# ------------------------------------------------------------------ fake stores (in-memory; mysql.connector %s semantics)
class FakeWriter:
    def __init__(self): self.rows = {}; self.calls = []; self.fail_on = None
    def __call__(self, sql, args):
        self.calls.append(("writer", sql))
        if self.fail_on == sql[:40]:
            raise RuntimeError("writer down")
        if sql.lstrip().upper().startswith("INSERT") and "%s" in sql:
            n = 0
            for a in args:
                self.rows[a[1]] = {"corpus_version": a[0], "review_key": a[1], "sanitized_text": a[2], "sanitized_version": a[3], "text_sha256": a[4], "source_data_version": a[5], "dw_parent_data_version": a[6], "batch_index": a[7]}
                n += 1
            return n
        raise AssertionError("writer got non-INSERT or non-%s SQL")


class FakeReader:
    def __init__(self, writer: FakeWriter): self.w = writer; self.calls = []; self.drop = 0; self.corrupt = None; self.filter = None
    def __call__(self, sql, args):
        self.calls.append(("reader", sql))
        assert "?" not in sql, "placeholder mix"
        cv, keys = args[0], set(args[1:])
        rows = [self.w.rows[k] for k in sorted(keys) if k in self.w.rows]
        if self.drop: rows = rows[:-self.drop]
        if self.corrupt: rows = [dict(r, **{self.corrupt: "bad"}) if r["review_key"] == rows[0]["review_key"] else r for r in rows]
        if self.filter: rows = [r for r in rows if self.filter(r)]
        return [dict(r) for r in rows]


# ------------------------------------------------------------------ plan binding (IC2)
class PlanBindingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = _tmp(); self.d = Path(self.tmp.name)
        self.records = _records(4); self.batches = _batches(self.records); self.plan = _plan(self.records, self.batches)
        self.p = _write_plan(self.d, self.plan); self.sha = E.file_sha256(self.p)

    def tearDown(self): self.tmp.cleanup()

    def test_parser_wire_translation_scoped_mapping_and_readback_verifier(self):
        """(revision16) flat plan keys -> component-scoped keys; unknown legacy keys refuse; readback verifier compares the OBSERVED config against the expected
        critical settings (missing/wrong -> parser_readback_mismatch; defaults alone are a mismatch)."""
        st = E.load_execution_plan(self.p, expected_file_sha256=self.sha); plan = st["plan"]
        self.assertEqual(E.scoped_parser_config(plan), {"GeneralChunker:SixApplesFall": {"chunk_token_size": 512, "delimiters": ["\n"]}})
        self.assertEqual(sorted(E.PARSER_WIRE_TRANSLATION["legacy_not_applicable"]), ["html4excel", "layout_recognize", "raptor", "task_page_size"])
        bad = json.loads(json.dumps(plan)); bad["index_identity"]["parser_config"]["unknown_knob"] = 1
        with self.assertRaises(E.ExecutionRefused) as cm: E.scoped_parser_config(bad)
        self.assertEqual(cm.exception.code, "parser_translation_incomplete")
        missing = json.loads(json.dumps(plan)); del missing["index_identity"]["parser_config"]["delimiter"]
        with self.assertRaises(E.ExecutionRefused) as cm: E.scoped_parser_config(missing)
        self.assertEqual(cm.exception.code, "parser_translation_incomplete")
        good = E.verify_parser_readback({"parser_id": "general", "GeneralChunker:SixApplesFall": {"chunk_token_size": 512, "delimiters": ["\n"], "overlapped_percent": 0, "children_delimiters": []},
                                         "Extractor:AutoExtractDefault": {"keywords": {"top_n": 0}, "questions": {"top_n": 0}, "tags": {"top_n": 0}, "summary": {"enabled": False}, "metadata": {"enabled": False}}})
        self.assertTrue(good["ok"]); self.assertEqual(good["digest"], E.digest(good["observed_subset"]))
        for label, obs in (("defaults_only", {"parser_id": "general"}), ("wrong_size", {"parser_id": "general", "GeneralChunker:SixApplesFall": {"chunk_token_size": 256, "delimiters": ["\n"], "overlapped_percent": 0, "children_delimiters": []}}),
                           ("missing_parser_id", {}), ("transform_on", {"parser_id": "general", "GeneralChunker:SixApplesFall": {"chunk_token_size": 512, "delimiters": ["\n"], "overlapped_percent": 0, "children_delimiters": []}, "Extractor:AutoExtractDefault": {"keywords": {"top_n": 3}, "questions": {"top_n": 0}, "tags": {"top_n": 0}, "summary": {"enabled": False}, "metadata": {"enabled": False}}})):
            with self.assertRaises(E.ExecutionRefused, msg=label) as cm: E.verify_parser_readback(obs)
            self.assertEqual(cm.exception.code, "parser_readback_mismatch", label)

    def test_rf_create_wire_contract_bound_and_drift_refused(self):
        """(revision15) the exact create wire contract is a plan field validated by load_execution_plan BEFORE any adapter; drift/absence -> rf_create_contract_mismatch."""
        st = E.load_execution_plan(self.p, expected_file_sha256=self.sha)
        self.assertEqual(E.rf_create_wire_contract(st["plan"])["parser_id"], "general")
        for label, mutate in (("drift", lambda pl: pl["rf_create_wire_contract"].__setitem__("parser_id", "naive")),
                              ("missing", lambda pl: pl.pop("rf_create_wire_contract")),
                              ("allowlist", lambda pl: pl["rf_create_wire_contract"]["allowlist"].append("avatar"))):
            plan = json.loads(json.dumps(st["plan"])); mutate(plan)
            d = self.d / ("t_" + label); d.mkdir(parents=True, exist_ok=True)
            pf = _write_plan(d, plan)
            with self.assertRaises(E.ExecutionRefused) as cm: E.load_execution_plan(pf, expected_file_sha256=E.file_sha256(pf))
            self.assertEqual(cm.exception.code, "rf_create_contract_mismatch", label)

    def test_load_plan_binds_file_sha_and_recomputes_subplans(self):
        st = E.load_execution_plan(self.p, expected_file_sha256=self.sha)
        self.assertEqual(st["plan_file_sha256"], self.sha); self.assertEqual(st["corpus_version"], "1" * 64); self.assertEqual(st["index_version"], "2" * 64)
        self.assertEqual(set(st["subplan_digests"]), {"load", "index_actions", "index_identity", "planned_statements", "inputs", "probe"})   # r4: inputs + probe are bound subplans
        with self.assertRaises(E.ExecutionRefused) as cm: E.load_execution_plan(self.p, expected_file_sha256="0" * 64)
        self.assertEqual(cm.exception.code, "plan_file_sha_mismatch")

    def test_plan_mutation_and_subplan_drift_refuse_before_connection(self):
        plan2 = _plan(self.records, self.batches); plan2["load"]["n_rows"] = 999           # tampered content → recorded subplan digest no longer matches
        p2 = _write_plan(self.d, plan2)
        with self.assertRaises(E.ExecutionRefused) as cm: E.load_execution_plan(p2, expected_file_sha256=E.file_sha256(p2))
        self.assertEqual(cm.exception.code, "plan_subplan_drift")
        plan3 = _plan(self.records, self.batches); plan3["subplan_digests"]["load"] = "f" * 64
        p3 = _write_plan(self.d, plan3)
        with self.assertRaises(E.ExecutionRefused) as cm: E.load_execution_plan(p3, expected_file_sha256=E.file_sha256(p3))
        self.assertEqual(cm.exception.code, "plan_subplan_drift")
        plan4 = _plan(self.records, self.batches); del plan4["index_actions"]
        with self.assertRaises(E.ExecutionRefused) as cm: E.load_execution_plan(_write_plan(self.d, plan4), expected_file_sha256=E.file_sha256(self.d / "execution_plan.json"))
        self.assertEqual(cm.exception.code, "plan_invalid")
        # mutable plan_sha field is never used as expected value: a plan carrying a bogus plan_sha still binds by FILE sha
        plan5 = _plan(self.records, self.batches); plan5["plan_sha256"] = "mutable"; p5 = _write_plan(self.d, plan5)
        self.assertEqual(E.load_execution_plan(p5, expected_file_sha256=E.file_sha256(p5))["plan_file_sha256"], E.file_sha256(p5))

    def test_build_load_plan_exact_keys_and_failures(self):
        st = E.load_execution_plan(self.p, expected_file_sha256=self.sha)
        lp = E.build_load_plan(st["plan"], self.batches, self.records)
        self.assertEqual(lp["n_rows"], 4); self.assertEqual([b["keys"] for b in lp["batches"]], [[_k(1), _k(2)], [_k(3), _k(4)]])
        for b in lp["batches"]:
            self.assertIn("%s", b["insert_sql"]); self.assertNotIn("?", b["insert_sql"]); self.assertIn(f"`{META.NEW_DB}`.`{META.TABLE_TEXT}`", b["insert_sql"])
            self.assertIn(f"IN ({', '.join(['%s'] * b['n_keys'])})", b["readback_sql"]); self.assertIn("corpus_version = %s", b["readback_sql"])
        self.assertEqual(lp["raw_source_data_version"], "3" * 64); self.assertEqual(lp["dw_parent"]["data_version"], PARENT["data_version"])
        # missing record → refuse before connection
        rec2 = dict(self.records); rec2.pop(_k(2))
        with self.assertRaises(E.ExecutionRefused) as cm: E.build_load_plan(st["plan"], self.batches, rec2)
        self.assertEqual(cm.exception.code, "batch_records_missing")
        # unexpected record not in any batch → refuse
        rec3 = dict(self.records); rec3[_k(99)] = _records(1, 99)[_k(99)]
        with self.assertRaises(E.ExecutionRefused) as cm: E.build_load_plan(st["plan"], self.batches, rec3)
        self.assertEqual(cm.exception.code, "plan_records_mismatch")
        # tampered batch keys (extra key) → refuse
        b2 = [dict(b) for b in self.batches]; b2[0] = {**b2[0], "keys": b2[0]["keys"] + [_k(5)], "n_keys": 3}
        with self.assertRaises(E.ExecutionRefused) as cm: E.build_load_plan(st["plan"], b2, {**self.records, **_records(1, 5)})
        self.assertEqual(cm.exception.code, "plan_load_drift")
        # wrong expected IV from plan vs grant → NB-R2-3: grant cannot self-supply IV
        g = META.Grant(_grant(self.sha, iv="9" * 64, cv="1" * 64)); fx = AUTH.FixtureTrust([], [_grant(self.sha, iv="9" * 64, cv="1" * 64)])
        with self.assertRaises(Exception) as cm: E.require_grant_for_plan(g, fx, plan_state=st, action="load_text", now=NOW)
        self.assertIn(getattr(cm.exception, "code", ""), ("grant_version_mismatch",))


    def test_inputs_witness_recomputed_before_connection_and_probe_selection(self):
        """r4：inputs（corpus_manifest/accepted_keys/sanitized_reviews/批文件字节 SHA）在连接前重算；任何漂移 → input_drift；probe keys 确定性（<=3，batch 0）。"""
        with _tmp() as d:
            cd = Path(d) / "corpus"; (cd / "batches").mkdir(parents=True)
            keys = sorted(self.records)
            (cd / "accepted_keys.txt").write_bytes(("\n".join(keys) + "\n").encode("utf-8"))
            with (cd / "sanitized_reviews.jsonl").open("w", encoding="utf-8") as f:
                for k in keys: f.write(json.dumps(self.records[k], sort_keys=True) + "\n")
            for b in self.batches: (cd / "batches" / f"batch_{b['batch_index']:04d}.json").write_text(json.dumps(b, sort_keys=True), encoding="utf-8")
            man = {"record_type": "m6_review_corpus_manifest", "corpus_version": "1" * 64, "n_accepted": len(keys), "raw_source_data_version": "3" * 64, "dw_parent": PARENT,
                   "accepted_keys_sha256": E.file_sha256(cd / "accepted_keys.txt"), "sanitized_reviews_sha256": E.file_sha256(cd / "sanitized_reviews.jsonl"), "batches": {"n_batches": len(self.batches)}}
            for b in self.batches: b["entries"] = [{"review_key": k, "order_id": "o", "doc_name": "m6r_" + k, "content_sha256": "e" * 64} for k in b["keys"]]; b["batch_sha256"] = E.digest(b["entries"])
            for b in self.batches: (cd / "batches" / f"batch_{b['batch_index']:04d}.json").write_text(json.dumps(b, sort_keys=True), encoding="utf-8")
            man["manifest_sha256"] = E.digest(man); (cd / "corpus_manifest.json").write_text(json.dumps(man, sort_keys=True), encoding="utf-8")
            inputs = E.describe_corpus_inputs(cd, raw_source_data_version="3" * 64)
            self.assertEqual((inputs["n_accepted"], inputs["n_batches"]), (4, 2)); self.assertEqual(E.verify_plan_inputs({"inputs": inputs}, cd), {"n_records": 4, "n_batches": 2})
            plan = _plan(self.records, self.batches); plan["inputs"] = inputs; plan["subplan_digests"] = E.subplan_digests(plan)
            self.assertEqual(E.verify_plan_inputs(plan, cd)["n_records"], 4)
            (cd / "accepted_keys.txt").write_bytes((cd / "accepted_keys.txt").read_bytes() + b"\n")     # drift: file sha != manifest-recorded
            with self.assertRaises(E.ExecutionRefused) as cm: E.verify_plan_inputs({"inputs": inputs}, cd)
            self.assertEqual(cm.exception.code, "corpus_input_mismatch")
            probe = E.select_probe_keys(self.batches, 3)
            self.assertEqual(len(probe), 2); self.assertTrue(set(probe) <= set(self.batches[0]["keys"])); self.assertEqual(probe, E.select_probe_keys(self.batches, 3))   # batch 0 has 2 keys → probe = min(3, 2)
            pb = E.probe_batch(self.batches, probe); self.assertEqual((pb["batch_index"], pb["n_keys"]), (0, 2))
            with self.assertRaises(E.ExecutionRefused) as cm: E.select_probe_keys(self.batches, 4)
            self.assertEqual(cm.exception.code, "probe_size_invalid")
        for section in ("inputs", "probe"):
            plan = _plan(self.records, self.batches); del plan[section]
            with self.assertRaises(E.ExecutionRefused) as cm: E.load_execution_plan(_write_plan(self.d, plan), expected_file_sha256=E.file_sha256(self.d / "execution_plan.json"))
            self.assertEqual(cm.exception.code, "plan_invalid", section)

# ------------------------------------------------------------------ apply + readback (IC3) — POSITIVE chain on actual driver code
class ApplyLoadTests(unittest.TestCase):
    def _chain(self, records, batches, *, fail_writer=False):
        tmp = _tmp(); self.addCleanup(tmp.cleanup); d = Path(tmp.name)
        plan = _plan(records, batches); p = _write_plan(d, plan); sha = E.file_sha256(p)
        st = E.load_execution_plan(p, expected_file_sha256=sha); lp = E.build_load_plan(plan, batches, records)
        g = _grant(sha, iv="2" * 64, cv="1" * 64); fx = AUTH.FixtureTrust([], [g])
        E.require_grant_for_plan(META.Grant(g), fx, plan_state=st, action="load_text", now=NOW)
        gate = E.MutationGate(META.Grant(g), fx, st, now_fn=lambda: NOW)
        w = FakeWriter()
        r = FakeReader(w)
        res = E.apply_load(lp, records, writer_exec=w, reader_exec=r, now=NOW, batch_guard=lambda cur: gate.allow("load_text"))
        return d, st, lp, w, r, res, gate

    def test_positive_full_chain_writer_insert_reader_readback(self):
        records = _records(6); batches = _batches(records, per=2)
        d, st, lp, w, r, res, gate = self._chain(records, batches)
        self.assertEqual(res["status"], "all_loaded_unpublished"); self.assertEqual(res["loaded_batches"], [0, 1, 2]); self.assertFalse(res["published"]); self.assertFalse(res["pointer_moved"])
        self.assertEqual(len(w.rows), 6); self.assertEqual([rc["rows_readback"] for rc in res["receipts"]], [2, 2, 2])
        self.assertTrue(all(rc["status"] == "loaded_unpublished" for rc in res["receipts"]))
        self.assertEqual(len(gate.log), 3)                                                      # r4: expiry checked once before EVERY batch mutation (3 batches)
        for row in w.rows.values():
            self.assertEqual(row["source_data_version"], "3" * 64); self.assertEqual(row["dw_parent_data_version"], PARENT["data_version"]); self.assertEqual(row["text_sha256"], __import__("hashlib").sha256(row["sanitized_text"].encode()).hexdigest())
        # writer SQL used %s only, reader used IN (%s...) with exact keys (r4: reader pre-reads for resume + readback per batch)
        self.assertTrue(all("%s" in sql and "?" not in sql for _, sql in w.calls)); self.assertEqual(len(r.calls), 6)
        self.assertTrue(all(rc["status"] == "loaded_unpublished" and rc["preexisting_verified"] == 0 for rc in res["receipts"]))

    def test_readback_missing_row_stops_unpublished(self):
        records = _records(4); batches = _batches(records, per=2)
        d, st, lp, w, r, res, gate = self._chain(records, batches)
        r.drop = 1
        res = E.apply_load(lp, records, writer_exec=w, reader_exec=r, now=NOW, batch_guard=lambda cur: gate.allow("load_text"))
        self.assertEqual(res["status"], "failed_readback"); self.assertEqual(res["loaded_batches"], []); self.assertFalse(res["published"])
        self.assertIn("count", res["failed"]["problems"][0]); self.assertIn("missing", " ".join(res["failed"]["problems"]))

    def test_readback_wrong_sha_or_version_refuses(self):
        records = _records(2); batches = _batches(records, per=2)
        d, st, lp, w, r, res, gate = self._chain(records, batches)
        for field in ("text_sha256", "corpus_version", "sanitized_version", "source_data_version", "dw_parent_data_version", "batch_index"):
            w2 = FakeWriter(); r2 = FakeReader(w2); r2.corrupt = field                 # fresh stores per field (r4 resume pre-reads existing rows)
            res = E.apply_load(lp, records, writer_exec=w2, reader_exec=r2, now=NOW, batch_guard=lambda cur: gate.allow("load_text"))
            self.assertEqual(res["status"], "failed_readback", field); self.assertTrue(any("content" in p for p in res["failed"]["problems"]), field)
        # r4 resume: a pre-existing row that differs from the record → resume_mismatch (never DELETE/replace/skip)
        w3 = FakeWriter(); r3 = FakeReader(w3); txt = records[_k(1)]["sanitized_text"]
        w3.rows[_k(1)] = {"corpus_version": "1" * 64, "review_key": _k(1), "sanitized_text": txt + "x", "sanitized_version": "v", "text_sha256": "f" * 64, "source_data_version": "3" * 64, "dw_parent_data_version": PARENT["data_version"], "batch_index": 0}
        with self.assertRaises(E.ExecutionRefused) as cm: E.apply_load(lp, records, writer_exec=w3, reader_exec=r3, now=NOW, batch_guard=lambda cur: gate.allow("load_text"))
        self.assertEqual(cm.exception.code, "resume_mismatch"); self.assertEqual(w3.calls, [])            # nothing mutated
        # r4 batch_guard is mandatory (no None bypass)
        with self.assertRaises(E.ExecutionRefused) as cm: E.apply_load(lp, records, writer_exec=w, reader_exec=r, now=NOW, batch_guard=None)
        self.assertEqual(cm.exception.code, "batch_guard_required")

    def test_expired_before_each_mutation_stops(self):
        """IC4：每次 mutation 前核 expiry；过期后不能再 mutation（已插入的批保留，状态 stopped/unpublished）。"""
        records = _records(4); batches = _batches(records, per=2)
        d, st, lp, w, r, res, gate = self._chain(records, batches)
        sha = E.file_sha256(d / "execution_plan.json")
        exp_g = _grant(sha, iv="2" * 64, cv="1" * 64, exp="2026-12-16T07:00:01Z"); fx = AUTH.FixtureTrust([], [exp_g])
        clock = [NOW]; gate2 = E.MutationGate(META.Grant(exp_g), fx, st, now_fn=lambda: clock[0])
        res = E.apply_load(lp, records, writer_exec=w, reader_exec=FakeReader(w), now=NOW, batch_guard=lambda cur: gate2.allow("load_text"))
        self.assertEqual(res["status"], "all_loaded_unpublished")                 # not expired → all batches
        w2 = FakeWriter(); clock2 = [NOW]; n = {"guard": 0}
        gate3 = E.MutationGate(META.Grant(exp_g), fx, st, now_fn=lambda: clock2[0])
        def guard3(cur):
            n["guard"] += 1
            if n["guard"] == 2:                                                   # one check per batch → the 2nd check precedes batch 1's mutation
                clock2[0] = datetime(2030, 1, 1, tzinfo=timezone.utc)              # past expiry
            gate3.allow("load_text")
        res = E.apply_load(lp, records, writer_exec=w2, reader_exec=FakeReader(w2), now=NOW, batch_guard=guard3)
        self.assertEqual(len(w2.rows), 2)                                          # only batch 0 inserted; batch 1 never mutated
        self.assertEqual(res["status"], "stopped_expired"); self.assertEqual(res["failed"]["batch_index"], 1); self.assertFalse(res["published"])
        # exact boundary: now == expiry → expired
        clock3 = [datetime(2026, 12, 16, 7, 0, 1, tzinfo=timezone.utc)]
        with self.assertRaises(Exception) as cm: E.MutationGate(META.Grant(exp_g), fx, st, now_fn=lambda: clock3[0]).allow("load_text")
        self.assertEqual(getattr(cm.exception, "code", ""), "expired")

    def test_b5_adapter_exception_in_later_batch_is_controlled_with_receipts(self):
        """review8 B-5：writer/reader 适配器异常与 guard 拒绝都在受控块内 → 返回带 receipts 的状态（已装批次保留、不发布），不再以原始异常逃逸。"""
        records = _records(6); batches = _batches(records, per=2)
        d, st, lp, w, r, res, gate = self._chain(records, batches)
        w2 = FakeWriter(); calls = {"n": 0}
        def boom_writer(sql, rows):
            calls["n"] += 1
            if calls["n"] == 2: raise RuntimeError("writer down")                # batch 1 (after batch 0 loaded)
            return w2(sql, rows)
        res = E.apply_load(lp, records, writer_exec=boom_writer, reader_exec=FakeReader(w2), now=NOW, batch_guard=lambda cur: gate.allow("load_text"))
        self.assertEqual(res["status"], "failed_batch"); self.assertEqual(res["loaded_batches"], [0]); self.assertFalse(res["published"])
        self.assertEqual([x["status"] for x in res["receipts"]], ["loaded_unpublished", "failed_batch"]); self.assertEqual(res["receipts"][1]["error_type"], "RuntimeError")
        self.assertTrue(res["receipts"][1]["mutation_attempted"]); self.assertEqual(len(w2.rows), 2)
        w3 = FakeWriter(); r3 = FakeReader(w3); k1 = set(lp["batches"][1]["keys"])
        def boom_reader(sql, args):                                               # reader fails on the pre-read of batch 1 (no mutation for batch 1); batches are told apart by keys (SQL text is identical)
            if set(args[1:]) == k1: raise RuntimeError("reader down")
            return r3(sql, args)
        res = E.apply_load(lp, records, writer_exec=w3, reader_exec=boom_reader, now=NOW, batch_guard=lambda cur: gate.allow("load_text"))
        self.assertEqual(res["status"], "failed_batch"); self.assertEqual(res["receipts"][1]["mutation_attempted"], False); self.assertEqual(res["receipts"][1]["rows_inserted"], 0)
        self.assertEqual(res["loaded_batches"], [0])

    def test_resume_verifies_existing_rows_never_deletes(self):
        records = _records(4); batches = _batches(records, per=2)
        d, st, lp, w, r, res, gate = self._chain(records, batches)
        existing = [{"review_key": _k(1), "corpus_version": "1" * 64, "sanitized_text": records[_k(1)]["sanitized_text"], "sanitized_version": records[_k(1)]["sanitized_version"], "text_sha256": records[_k(1)]["hashes"]["sanitized_text_sha256"],
                     "source_data_version": "3" * 64, "dw_parent_data_version": PARENT["data_version"], "batch_index": 0}]
        rr = E.verify_resume_rows(lp, records, lambda s, a: existing, cv_rows=existing)
        self.assertEqual(rr["verified"], 1); self.assertEqual(rr["by_batch"], {0: [_k(1)]}); self.assertEqual(rr["mismatch"], [])
        bad = [dict(existing[0], text_sha256="f" * 64)]
        rr = E.verify_resume_rows(lp, records, lambda s, a: bad, cv_rows=bad)
        self.assertEqual(rr["mismatch"], [_k(1)])                                 # mismatch → caller refuses; never DELETE/replace
        self.assertNotIn("DELETE", json.dumps(lp))


# ------------------------------------------------------------------ RF pagination (IC4)
class RFPaginationTests(unittest.TestCase):
    def test_unique_ids_and_duplicate_name_collision(self):
        docs = [{"id": f"d{i}", "display_name": f"m6r_{_k(i)}.txt"} for i in range(1, 251)]
        calls = []
        def page(page, page_size): calls.append(page); return docs[(page - 1) * page_size: page * page_size]
        r = E.paginate_unique(page, page_size=100, id_of=lambda d: d["id"], name_of=lambda d: d["display_name"], sort_key=lambda d: d["id"])
        self.assertEqual((r["n"], r["pages"], r["complete"]), (250, 3, True)); self.assertEqual(r["names"][f"m6r_{_k(7)}.txt"], "d7")
        # same display_name under two different IDs → collision (not dedup)
        dup = [{"id": "dA", "display_name": "m6r_x.txt"}, {"id": "dB", "display_name": "m6r_x.txt"}]
        with self.assertRaises(E.ExecutionRefused) as cm: E.paginate_unique(lambda page, page_size: dup, page_size=100, id_of=lambda d: d["id"], name_of=lambda d: d["display_name"], sort_key=lambda d: d["id"])
        self.assertEqual(cm.exception.code, "duplicate_name_collision")
        # same ID repeated across pages → idempotent, not a collision
        overlap = lambda page, page_size: docs[0:100] if page == 1 else (docs[99:199] if page == 2 else docs[199:250])  # noqa: E731 (page 2 overlaps one id; page 3 short)
        r2 = E.paginate_unique(overlap, page_size=100, id_of=lambda d: d["id"], name_of=lambda d: d["display_name"], sort_key=lambda d: d["id"])
        self.assertEqual((r2["n"], r2["pages"]), (250, 3))                           # 100 + 100 + 50 items, one id repeated across pages → 250 unique
        # stalled page (identical full page repeated) → refuse; cap → refuse
        with self.assertRaises(E.ExecutionRefused) as cm: E.paginate_unique(lambda page, page_size: docs[0:100], page_size=100, id_of=lambda d: d["id"], name_of=lambda d: d["display_name"], sort_key=lambda d: d["id"])
        self.assertEqual(cm.exception.code, "pagination_stalled")

    def test_batch_subset_vs_cumulative_and_one_chunk_proof(self):
        keys = [_k(i) for i in range(1, 5)]
        docs = {"ids": {f"d{i}": {"id": f"d{i}"} for i in range(1, 9)}, "names": {f"m6r_{_k(i)}.txt": f"d{i}" for i in range(1, 9)}}
        s = E.verify_batch_subset(docs, keys, doc_name_of_key=lambda k: f"m6r_{k}.txt")
        self.assertEqual((s["n_keys"], s["n_docs"]), (4, 4))
        with self.assertRaises(E.ExecutionRefused) as cm: E.verify_batch_subset(docs, keys + [_k(99)], doc_name_of_key=lambda k: f"m6r_{k}.txt")
        self.assertEqual(cm.exception.code, "batch_docs_missing")
        # one chunk per review: enumerate actual chunk IDs; content sha must match
        content = f"review_key={_k(1)}|order_id=o|review_score=5|sanitized_version=v\nBom 1"
        want = __import__("hashlib").sha256(content.encode()).hexdigest()
        one = lambda doc, page, page_size: [{"id": "c1", "content": content}] if page == 1 else []  # noqa: E731
        self.assertEqual(E.prove_one_chunk({"id": "d1"}, one, expected_content_sha256=want, content_of=lambda c: c["content"])["chunk_id"], "c1")
        two = lambda doc, page, page_size: [{"id": "c1", "content": content}, {"id": "c2", "content": content}] if page == 1 else []  # noqa: E731
        with self.assertRaises(E.ExecutionRefused) as cm: E.prove_one_chunk({"id": "d1"}, two, expected_content_sha256=want, content_of=lambda c: c["content"])
        self.assertEqual(cm.exception.code, "chunk_count_mismatch")
        with self.assertRaises(E.ExecutionRefused) as cm: E.prove_one_chunk({"id": "d1"}, one, expected_content_sha256="0" * 64, content_of=lambda c: c["content"])
        self.assertEqual(cm.exception.code, "chunk_content_sha_mismatch")

    def test_mutation_gate_every_rpc_including_parse(self):
        plan = {"seq": 12, "action": "async_parse_documents", "mutation": True, "requires": "trusted grant action=parse"}
        self.assertEqual(plan["requires"], "trusted grant action=parse")      # NB-R2-1: parse is gated like every other mutation
        g = _grant("a" * 64, iv="2" * 64, cv="1" * 64); fx = AUTH.FixtureTrust([], [g])
        st = {"plan_file_sha256": "a" * 64, "corpus_version": "1" * 64, "index_version": "2" * 64}
        clock = [NOW]; gate = E.MutationGate(META.Grant(g), fx, st, now_fn=lambda: clock[0])
        for act in ("create_dataset", "upload", "parse", "probe", "load_index_map"):
            gate.allow(act)
        with self.assertRaises(Exception) as cm: gate.allow("publish")
        self.assertEqual(getattr(cm.exception, "code", ""), "grant_action_forbidden")
        clock[0] = datetime(2030, 1, 1, 0, 0, 0, tzinfo=timezone(timedelta(hours=8)))      # now == expiry → expired
        with self.assertRaises(Exception) as cm: gate.allow("parse")
        self.assertEqual(getattr(cm.exception, "code", ""), "expired")


# ------------------------------------------------------------------ release authority (IC6)
class ReleaseAuthorityTests(unittest.TestCase):
    def _payload(self, dataset="ds_real_1", doc=None):
        doc = doc or {_k(1): "d1", _k(2): "d2"}
        return E.release_payload(corpus_version="1" * 64, index_version="2" * 64, dw_parent=PARENT, dataset_id=dataset, doc_map=doc, chunk_map={_k(1): "c1", _k(2): "c2"},
                                 metadata_binding={"db": META.NEW_DB, "map_table": META.TABLE_MAP, "rows": 2}, source_binding={"corpus_manifest_sha256": "917e43535634ef063bbeadd24997d3639249b97c6302aacfe37dc4f19ff0c17b", "accepted_keys_sha256": "7979c295b5fc0faa4f73dc9238a3a82c41c5bbf9f270e73d8e2f3ec887fb163d"})

    def test_positive_post_get_release_and_replay_refusals(self):
        payload = self._payload(); pd = E.release_payload_digest(payload)
        auth = {"record_type": "m6-release-authority", "authority": "root", "stage": "M6-B3", "kind": "index", "corpus_version": "1" * 64, "index_version": "2" * 64,
                "dataset_name": META.DATASET_NAME_V2, "target": TARGET, "expires_at": EXP, "release_payload_sha256": pd}
        fx = AUTH.FixtureTrust([auth], [])
        binding = {**payload, "release_payload_sha256": pd}                                      # r4: binding carries the whole payload (incl. cv/iv/parent/metadata/source)
        binding["binding_sha256"] = E.digest({k: v for k, v in binding.items() if k != "binding_sha256"})
        manifest = {"manifest_sha256": "m" * 64, "release_payload_sha256": pd, "dataset_id": "ds_real_1"}
        pointer = {"manifest_sha256": "m" * 64, "binding_sha256": binding["binding_sha256"]}
        ok = E.verify_release_against_authority(payload, authority=auth, trust=fx, binding=binding, pointer=pointer, manifest=manifest, now=NOW)
        self.assertTrue(ok["verified"]); self.assertEqual(ok["release_payload_sha256"], pd)
        # replay 1: substituted dataset ID in a self-consistent local binding/manifest/pointer → payload digest unchanged? no: payload comes from ACTUAL receipts; tamper payload → mismatch
        with self.assertRaises(E.ExecutionRefused) as cm:
            E.verify_release_against_authority(self._payload(dataset="ds_evil"), authority=auth, trust=fx, binding=binding, pointer=pointer, manifest=manifest, now=NOW)
        self.assertEqual(cm.exception.code, "release_payload_mismatch")
        # replay 2: binding swapped (different docs) but binding/pointer/manifest hashes self-consistent → binding payload digest != approved
        b2 = {**binding, "docs": {_k(1): "dEVIL", _k(2): "d2"}}
        b2["binding_sha256"] = E.digest({k: v for k, v in b2.items() if k != "binding_sha256"})
        p2 = {"manifest_sha256": "m" * 64, "binding_sha256": b2["binding_sha256"]}
        with self.assertRaises(E.ExecutionRefused) as cm:
            E.verify_release_against_authority(payload, authority=auth, trust=fx, binding=b2, pointer=p2, manifest=manifest, now=NOW)
        self.assertEqual(cm.exception.code, "binding_payload_mismatch")           # binding content (docs) ≠ approved payload, even with self-consistent hashes
        # replay 3: missing binding → refuse
        with self.assertRaises(E.ExecutionRefused) as cm:
            E.verify_release_against_authority(payload, authority=auth, trust=fx, binding={}, pointer=pointer, manifest=manifest, now=NOW)
        self.assertEqual(cm.exception.code, "binding_required")
        # replay 4: pointer binding drift
        with self.assertRaises(E.ExecutionRefused) as cm:
            E.verify_release_against_authority(payload, authority=auth, trust=fx, binding=binding, pointer={"manifest_sha256": "m" * 64, "binding_sha256": "f" * 64}, manifest=manifest, now=NOW)
        self.assertEqual(cm.exception.code, "pointer_binding_mismatch")
        # replay 5: authority not anchored (production empty policy) → refuse even if everything else is self-consistent
        with self.assertRaises(E.ExecutionRefused) as cm:
            E.verify_release_against_authority(payload, authority=auth, trust=AUTH.production_trust(REPO), binding=binding, pointer=pointer, manifest=manifest, now=NOW)
        self.assertEqual(cm.exception.code, "authority_not_trusted")
        # replay 6: expired authority
        exp_auth = {**auth, "expires_at": "2026-12-16T07:00:00Z"}; fx2 = AUTH.FixtureTrust([exp_auth], [])
        with self.assertRaises(E.ExecutionRefused) as cm:
            E.verify_release_against_authority(payload, authority=exp_auth, trust=fx2, binding=binding, pointer=pointer, manifest=manifest, now=NOW)
        self.assertEqual(cm.exception.code, "expired")

    def test_payload_excludes_auth_envelope_no_self_reference(self):
        payload = self._payload()
        for k in E.AUTH_ENVELOPE_FIELDS:
            self.assertNotIn(k, payload)
        payload2 = {**payload, "auth_sha256": "x", "record_sha256": "y"}
        self.assertEqual(E.release_payload_digest(payload2), E.release_payload_digest(payload))   # envelope fields never affect the digest


# ------------------------------------------------------------------ bounded index-map sub-batches (source25 r5, revision25)
# Actual-scale refusal (F8 live read-only probe, PID 8804): an exact 42687-key IN list is refused by the server (errno 1105 / HY000, max_allowed_packet
# 16777216). The real adapter templates must therefore never carry more than INDEX_MAP_SUBBATCH_MAX bound keys: every read (pre-read / COUNT-DISTINCT /
# per-key readback) and every INSERT is bounded, a real-clock grant guard runs BEFORE EACH sub-batch mutation, and a mid-way failure persists the
# completed sub-batches / inserted rows / failed position without deleting, overwriting or claiming full success.
def _mapping(n, *, start=1, dataset_id="a" * 32):
    return [{"review_key": _k(i), "order_id": f"order-{i}", "doc_id": f"{i:032x}", "chunk_id": f"chunk-{i:016x}", "dataset_id": dataset_id} for i in range(start, start + n)]


def _existing(mapping, idxs, *, plan):
    out = []
    for i in idxs:
        m = mapping[i]
        out.append({"index_version": plan["index_version"], "corpus_version": plan["corpus_version"], "review_key": m["review_key"], "order_id": m["order_id"],
                    "doc_id": m["doc_id"], "chunk_id": m["chunk_id"], "dataset_id": m["dataset_id"], "status": "indexed"})
    return out


class _MapStore:
    """SYNTHETIC map table speaking mysql %s semantics with an IN-bound observer: every call records (kind, n_args, n_in, n_rows) and asserts the REAL
    adapter templates never carry an IN list wider than INDEX_MAP_SUBBATCH_MAX (bound parameters = 2 + keys) nor an INSERT wider than the bound.
    Defects (drop / duplicate / wrong column on one key) simulate a broken readback; fail_at makes the INSERT of that sub-batch write half its rows and
    then raise (a mid-way adapter failure that leaves partial rows in the table)."""

    def __init__(self, *, existing=(), fail_at=None, drop=None, dup=None, wrong=None):
        self.rows = {r["review_key"]: dict(r) for r in existing}; self.calls = []; self.fail_at = fail_at; self.inserts = 0; self.partial = 0
        self.drop = set(drop or ()); self.dup = set(dup or ()); self.wrong = dict(wrong or {})

    @staticmethod
    def _n_in(sql):
        i = sql.find(" IN (")
        return 0 if i < 0 else sql[i + 5:sql.index(")", i)].count("%s")

    def reader(self, sql, args):
        n_in = self._n_in(sql); self.calls.append(("reader", len(args), n_in, None))
        assert sql.lstrip().upper().startswith("SELECT") and "?" not in sql and "'" not in sql, "SELECT with %s placeholders only"
        assert n_in <= E.INDEX_MAP_SUBBATCH_MAX and len(args) == 2 + n_in, (len(args), n_in)
        if "COUNT(*)" in sql:
            keys = set(args[2:]) if n_in else None
            present = [k for k in self.rows if (keys is None or (k in keys and k not in self.drop))]
            return [{"n": len(present) + sum(1 for k in present if k in self.dup), "nd": len(present)}]
        out = []
        for k in sorted(set(args[2:])):
            if k not in self.rows or k in self.drop: continue
            out.append(dict(self.rows[k], **self.wrong[k]) if k in self.wrong else dict(self.rows[k]))
            if k in self.dup: out.append(dict(self.rows[k]))
        return out

    def writer(self, sql, rows):
        self.calls.append(("writer", 0, 0, len(rows)))
        assert sql.lstrip().upper().startswith("INSERT") and "?" not in sql and "'" not in sql and len(rows) <= E.INDEX_MAP_SUBBATCH_MAX, ("INSERT bound", len(rows))
        failing = self.fail_at == self.inserts; self.inserts += 1
        part = rows[:len(rows) // 2] if failing else rows
        for iv, cv, k, order_id, doc_id, chunk_id, dataset_id, status in part:
            self.rows[k] = {"index_version": iv, "corpus_version": cv, "review_key": k, "order_id": order_id, "doc_id": doc_id, "chunk_id": chunk_id, "dataset_id": dataset_id, "status": status}
        if failing:
            self.partial = len(part); raise RuntimeError("writer down mid-batch")
        return len(rows)

    def reads(self): return [c for c in self.calls if c[0] == "reader"]
    def writes(self): return [c for c in self.calls if c[0] == "writer"]


class _Guard:
    def __init__(self, expire_at=None): self.calls = []; self.expire_at = expire_at
    def __call__(self, now):
        self.calls.append(now)
        if self.expire_at is not None and len(self.calls) >= self.expire_at:
            raise E.ExecutionRefused("grant_expired", "synthetic expiry before this sub-batch mutation")


class IndexMapSubbatchTests(unittest.TestCase):
    def test_full_scale_42687_bounded_subbatches_three_existing_then_full_aggregate(self):
        N = 42687; mapping = _mapping(N); plan = _plan({}, [])
        self.assertEqual(E.INDEX_MAP_SUBBATCH_MAX, 2000)
        mp = E.build_index_map_plan(plan, mapping)
        self.assertEqual((mp["n_rows"], mp["n_subbatches"], mp["subbatch_max"]), (N, 22, E.INDEX_MAP_SUBBATCH_MAX))
        self.assertEqual([len(s["keys"]) for s in mp["subbatches"]], [2000] * 21 + [687])            # 22 batches of 2000, last 687 (the accepted corpus shape)
        self.assertEqual([s["index"] for s in mp["subbatches"]], list(range(22)))
        self.assertEqual(sorted(k for s in mp["subbatches"] for k in s["keys"]), sorted(m["review_key"] for m in mapping))
        for s in mp["subbatches"]:
            self.assertEqual((s["readback_sql"].count("%s"), s["counts_sql"].count("%s"), len(s["readback_args"]), len(s["counts_args"])), (len(s["keys"]) + 2,) * 4)
            self.assertEqual((mp["rows"][s["row_offset"]][2], mp["rows"][s["row_offset"] + len(s["keys"]) - 1][2]), (s["keys"][0], s["keys"][-1]))
        self.assertEqual((mp["readback_sql"], mp["counts_sql"], mp["readback_args"], mp["counts_args"]), (None, None, None, None))   # no whole-map template for a large map
        self.assertEqual((mp["exact_total_sql"].count("%s"), mp["exact_total_args"]), (2, [plan["index_version"], plan["corpus_version"]]))
        self.assertIn(" IN (", mp["subbatches"][0]["counts_sql"]); self.assertNotIn(" IN (", mp["exact_total_sql"])
        store = _MapStore(existing=_existing(mapping, [0, 1, 2], plan=plan)); guard = _Guard()
        r = E.apply_index_map(mp, writer_exec=store.writer, reader_exec=store.reader, guard=guard, require_exact_total=True)
        self.assertEqual((r["preexisting_verified"], r["rows_inserted"], r["n_rows"], r["count"], r["distinct"], r["count_source"], r["status"], r["subbatch_count"]), (3, 42684, N, N, N, "exact_total", "loaded_unpublished", 22))
        self.assertEqual([c[3] for c in store.writes()], [1997] + [2000] * 20 + [687])          # every INSERT ≤ 2000 rows; the 3 owned rows are never rewritten
        self.assertEqual(len(guard.calls), 22)                                                 # guard BEFORE EVERY mutated sub-batch
        self.assertEqual([(c[1], c[2]) for c in store.reads()], [(2002, 2000)] * 63 + [(689, 687)] * 3 + [(2, 0)])   # 21 full sub-batches x 3 bounded reads + the 687-key sub-batch x 3 + ONE exact-total read without IN
        self.assertEqual(len(store.rows), N); self.assertEqual(sum(1 for row in store.rows.values() if row["status"] == "indexed"), N)
        for m in mapping[:3] + mapping[-3:]:
            row = store.rows[m["review_key"]]
            self.assertEqual((row["order_id"], row["doc_id"], row["chunk_id"], row["dataset_id"]), (m["order_id"], m["doc_id"], m["chunk_id"], m["dataset_id"]))
        store2 = _MapStore(existing=list(store.rows.values())); g2 = _Guard()                   # resume on the same complete map: verified, nothing written, no guard call
        r2 = E.apply_index_map(mp, writer_exec=store2.writer, reader_exec=store2.reader, guard=g2, require_exact_total=True)
        self.assertEqual((r2["preexisting_verified"], r2["rows_inserted"], r2["status"], r2["count_source"], r2["count"]), (N, 0, "resumed_verified", "exact_total", N))
        self.assertEqual((g2.calls, store2.writes()), ([], []))

    def test_second_subbatch_failure_or_expiry_never_claims_full_success_then_resumes(self):
        N = 42687; plan = _plan({}, []); mapping = _mapping(N); mp = E.build_index_map_plan(plan, mapping)
        store = _MapStore(existing=_existing(mapping, [0, 1, 2], plan=plan), fail_at=1); guard = _Guard()
        with self.assertRaises(E.ExecutionRefused) as cm:
            E.apply_index_map(mp, writer_exec=store.writer, reader_exec=store.reader, guard=guard, require_exact_total=True)
        e = cm.exception; c = e.context
        self.assertEqual((e.code, e.detail), ("index_map_failed", "RuntimeError"))
        self.assertEqual((c["preexisting_verified"], c["rows_inserted"], c["mutation_attempted"], c["subbatches_completed"], c["subbatch_failed"], c["mutated_subbatches"], c["keys_verified"], c["n_rows"], c["subbatch_count"]),
                         (3, 1997, True, 1, 1, [0, 1], 2000, N, 22))                            # the failed position and the mutation state are persisted — never "loaded"
        self.assertEqual([c2[3] for c2 in store.writes()], [1997, 2000]); self.assertGreater(store.partial, 0)
        self.assertEqual(len(store.rows), 3 + 1997 + store.partial)                              # the half-written sub-batch stays in the table — never deleted / overwritten
        self.assertEqual([c2 for c2 in store.reads() if c2[2] == 0], [])                         # no exact-total read after a failure
        g3 = _Guard()                                                                            # a later authorized run resumes: the partial sub-batch is verified row by row, only the missing rows are inserted
        r3 = E.apply_index_map(mp, writer_exec=store.writer, reader_exec=store.reader, guard=g3, require_exact_total=True)
        self.assertEqual((r3["preexisting_verified"], r3["rows_inserted"], r3["count"], r3["distinct"], r3["count_source"], r3["status"]), (3 + 1997 + store.partial, N - 3 - 1997 - store.partial, N, N, "exact_total", "loaded_unpublished"))
        self.assertEqual([c2[3] for c2 in store.writes()], [1997, 2000, 2000 - store.partial] + [2000] * 19 + [687])
        store = _MapStore(existing=_existing(mapping, [0, 1, 2], plan=plan)); guard = _Guard(expire_at=2)   # grant expiry BEFORE the second sub-batch mutation
        with self.assertRaises(E.ExecutionRefused) as cm:
            E.apply_index_map(mp, writer_exec=store.writer, reader_exec=store.reader, guard=guard, require_exact_total=True)
        e = cm.exception
        self.assertEqual((e.code, e.context["rows_inserted"], e.context["subbatch_failed"], e.context["mutated_subbatches"], e.context["mutation_attempted"], e.context["keys_verified"]), ("stopped_grant_expired", 1997, 1, [0], True, 2000))
        self.assertEqual((len(guard.calls), len(store.rows), [c2 for c2 in store.reads() if c2[2] == 0]), (2, 2000, []))   # sub-batch 1 untouched: refused BEFORE its INSERT

    def test_per_subbatch_readback_missing_duplicate_wrong_row_refused(self):
        mapping = _mapping(2005); plan = _plan({}, []); mp = E.build_index_map_plan(plan, mapping)   # two sub-batches (2000 + 5): the defect sits in sub-batch 1
        k_bad = mapping[2002]["review_key"]
        for label, kw in (("missing", {"drop": {k_bad}}), ("duplicate", {"dup": {k_bad}}), ("wrong_row", {"wrong": {k_bad: {"doc_id": "f" * 32}}})):
            store = _MapStore(**kw); guard = _Guard()
            with self.assertRaises(E.ExecutionRefused) as cm:
                E.apply_index_map(mp, writer_exec=store.writer, reader_exec=store.reader, guard=guard, require_exact_total=True)
            e = cm.exception
            self.assertEqual((e.code, e.context["subbatch_failed"], e.context["subbatches_completed"], e.context["rows_inserted"], e.context["mutation_attempted"]), ("stopped_index_map_readback_mismatch", 1, 1, 2005, True), label)
            self.assertEqual((len(store.rows), [c2 for c2 in store.reads() if c2[2] == 0]), (2005, []), label)   # nothing deleted; no full claim
        bad = _existing(mapping, [7], plan=plan); bad[0]["chunk_id"] = "chunk-other"
        store = _MapStore(existing=bad); guard = _Guard()                                      # a pre-existing row that differs from the receipts -> never DELETE / replace / skip
        with self.assertRaises(E.ExecutionRefused) as cm:
            E.apply_index_map(mp, writer_exec=store.writer, reader_exec=store.reader, guard=guard)
        self.assertEqual((cm.exception.code, cm.exception.context["rows_inserted"], cm.exception.context["mutated_subbatches"], guard.calls, store.writes()), ("stopped_resume_mismatch", 0, [], [], []))
        store = _MapStore(); guard = _Guard()                                                  # the writer reporting fewer rows than asked -> never verified as success
        with self.assertRaises(E.ExecutionRefused) as cm:
            E.apply_index_map(mp, writer_exec=lambda sql, rows: store.writer(sql, rows) - 1, reader_exec=store.reader, guard=guard)
        self.assertEqual((cm.exception.code, cm.exception.context["subbatch_failed"], cm.exception.context["rows_inserted"], cm.exception.context["mutated_subbatches"]), ("stopped_index_map_insert_incomplete", 0, 0, [0]))
        store = _MapStore()                                                                    # no guard -> refused before any IO
        with self.assertRaises(E.ExecutionRefused) as cm:
            E.apply_index_map(mp, writer_exec=store.writer, reader_exec=store.reader, guard=None)
        self.assertEqual((cm.exception.code, store.calls), ("batch_guard_required", []))

    def test_small_sample_whole_map_api_stays_bounded_and_compatible(self):
        mapping = _mapping(3); plan = _plan({}, []); mp = E.build_index_map_plan(plan, mapping)
        self.assertEqual((mp["n_subbatches"], mp["readback_sql"] is not None, mp["counts_sql"] is not None, mp["readback_args"]), (1, True, True, [plan["index_version"], plan["corpus_version"]] + [m["review_key"] for m in mapping]))
        store = _MapStore(existing=_existing(mapping, [1], plan=plan))
        r = E.apply_index_map(mp, writer_exec=store.writer, reader_exec=store.reader, guard=_Guard())
        self.assertEqual((r["rows_inserted"], r["preexisting_verified"], r["count"], r["distinct"], r["status"], r["count_source"]), (2, 1, 3, 3, "loaded_unpublished", "subbatch_sum"))
        v = E.verify_index_map_readback(mp, store.reader)
        self.assertEqual((v["n_rows"], v["count"], v["distinct"], v["verified"]), (3, 3, 3, True))
        self.assertTrue(all(c[1] <= 5 for c in store.reads()))


# ------------------------------------------------------------------ source30: frozen window plan + single slice resolver + read-only full proof + parse-state order
class _Doc:
    def __init__(self, run="", progress=0.0, **kw):
        self.run = run; self.progress = progress; self.__dict__.update(kw)


class _RateLimit(Exception):
    def __init__(self, status_code=None, code=None):
        super().__init__(f"HTTP {status_code} code={code}"); self.status_code = status_code; self.code = code


class WindowPlanTests(unittest.TestCase):
    """(source30, R2 第 5–6 页) SYNTHETIC 42,687-key scale: the frozen window plan (22 windows, 21 x 2000 + 687, cumulative digests), the ONLY slice resolver
    (shrink allowed inside one window, never leaving it, batch union == frozen union, whole window == frozen digest), the read-only full proof (every key
    re-read per sub-batch + IN-less exact total; never a partial sum, never a sample, no write) and the parse-state order (FAIL / CANCEL never a success
    even with progress >= 1)."""

    def test_windows_42687_frozen_22_windows_cumulative_digests_and_slice_resolver_shrink_only(self):
        N = 42687; mapping = _mapping(N); keys = sorted(m["review_key"] for m in mapping)
        batches = _batches({k: {} for k in keys}, per=2000)                                           # 22 batches: 21 x 2000 + 687
        self.assertEqual([b["n_keys"] for b in batches], [2000] * 21 + [687])
        W = E.build_windows(batches)
        self.assertEqual((W["rule"], W["window_keys_max"], W["n_windows"], W["total_keys"], W["all_keys_sha256"]), ("m6-index-window@1", 2000, 22, N, E.digest(keys)))
        self.assertEqual((W["max_attempts_per_window"], W["reparse_budget_max"], W["window_deadline_s_max"]), (3, 1, 2700))
        self.assertEqual([w["window_id"] for w in W["windows"]], [f"w{i:03d}" for i in range(22)])
        self.assertEqual([w["n_keys"] for w in W["windows"]], [2000] * 21 + [687])
        self.assertEqual([w["offset"] for w in W["windows"]], [i * 2000 for i in range(22)])
        for w in W["windows"]:
            seg = keys[w["offset"]:w["offset"] + w["n_keys"]]
            self.assertEqual((w["key_first"], w["key_last"], w["keys_sha256"]), (seg[0], seg[-1], E.digest(seg)))
            self.assertEqual(w["cumulative_keys_sha256"], E.digest(keys[:w["offset"] + w["n_keys"]]))   # the "every predecessor window complete" anchor
        self.assertEqual((W["windows"][0]["cumulative_keys_sha256"], W["windows"][-1]["cumulative_keys_sha256"]), (E.digest(keys[:2000]), W["all_keys_sha256"]))
        plan = _plan({}, []); plan["windows"] = W; plan["subplan_digests"] = E.subplan_digests(plan)
        self.assertIn("windows", plan["subplan_digests"])                                               # the frozen section is covered by the plan's own digests
        s = E.window_slice(plan, batches, window_id="w021")
        self.assertEqual((s["offset"], s["n_keys"], s["keys"][0], s["keys"][-1], s["keys_sha256"]), (42000, 687, keys[42000], keys[-1], W["windows"][21]["keys_sha256"]))
        s2 = E.window_slice(plan, batches, window_id="w000", offset=500, n_keys=1000)                  # shrinking: inside the window, fewer keys
        self.assertEqual((s2["keys"], s2["keys_sha256"]), (keys[500:1500], E.digest(keys[500:1500])))
        self.assertEqual(E.window_slice(plan, batches, window_id="w003", offset=6100)["keys"], keys[6100:8000])   # n_keys omitted = up to the window end
        for kw, code in [({"window_id": "w999"}, "window_unknown"), ({"window_id": "w000", "offset": 2000}, "window_slice_invalid"), ({"window_id": "w000", "n_keys": 2001}, "window_slice_invalid"),
                         ({"window_id": "w021", "offset": 42000, "n_keys": 688}, "window_slice_invalid"), ({"window_id": "w000", "offset": -1}, "window_slice_invalid"),
                         ({"window_id": "w000", "offset": 0, "n_keys": 0}, "window_slice_invalid"), ({"window_id": "w000", "n_keys": "x"}, "window_slice_invalid"),
                         ({"window_id": "w000", "n_keys": 2000, "offset": 1}, "window_slice_invalid")]:
            with self.subTest(kw=kw):
                with self.assertRaises(E.ExecutionRefused) as cm: E.window_slice(plan, batches, **kw)
                self.assertEqual(cm.exception.code, code)
        bad = [dict(b) for b in batches]; bad[5]["keys"] = bad[5]["keys"][:-1]; bad[5]["n_keys"] -= 1
        with self.assertRaises(E.ExecutionRefused) as cm: E.window_slice(plan, bad, window_id="w000")
        self.assertEqual(cm.exception.code, "window_plan_mismatch")                                      # the batch union must equal the frozen union
        with self.assertRaises(E.ExecutionRefused) as cm: E.window_slice(_plan({}, []), batches, window_id="w000")
        self.assertEqual(cm.exception.code, "window_plan_missing")
        tampered = json.loads(json.dumps(plan)); tampered["windows"]["windows"][0]["keys_sha256"] = "0" * 64
        with self.assertRaises(E.ExecutionRefused) as cm: E.window_slice(tampered, batches, window_id="w000")
        self.assertEqual(cm.exception.code, "window_plan_mismatch")                                      # a whole window must carry the frozen digest
        with self.assertRaises(E.ExecutionRefused) as cm: E.build_windows(batches + [dict(batches[0])])
        self.assertEqual(cm.exception.code, "window_keys_duplicated")                                    # the same key in two batches is never a window
        for mx in (0, 2001, True, "2000"):
            with self.assertRaises(E.ExecutionRefused) as cm: E.build_windows(batches, window_keys_max=mx)
            self.assertEqual(cm.exception.code, "window_size_invalid")
        small = E.build_windows(_batches({k: {} for k in keys[:4500]}, per=1500), window_keys_max=2000)
        self.assertEqual([w["n_keys"] for w in small["windows"]], [2000, 2000, 500])                   # smaller corpus: windows may shrink, never the caps

    def test_verify_index_map_full_rereads_every_42687_key_plus_exact_total_and_never_writes(self):
        N = 42687; mapping = _mapping(N); plan = _plan({}, []); mp = E.build_index_map_plan(plan, mapping)
        store = _MapStore(existing=_existing(mapping, range(N), plan=plan))
        r = E.verify_index_map_full(mp, reader_exec=store.reader)
        self.assertEqual((r["n_rows"], r["count"], r["distinct"], r["subbatch_count"], r["verified"], r["count_source"]), (N, N, N, 22, True, "exact_total"))
        self.assertEqual(store.writes(), [])                                                             # read-only proof: never a write
        self.assertEqual(sum(1 for c in store.reads() if c[2] == 0), 1)                                  # exactly ONE IN-less exact total
        self.assertEqual(sum(c[2] for c in store.reads()), 2 * N)                                        # every key re-read per sub-batch (readback + counts), never a sample
        seen = set()
        for sub in mp["subbatches"]: seen.update(sub["keys"])
        self.assertEqual((len(seen), len(mp["expected"]), [len(s["keys"]) for s in mp["subbatches"]]), (N, N, [2000] * 21 + [687]))
        rk = [m["review_key"] for m in mapping]                                                           # (source30) the fake map is keyed by review_key strings — defects name real keys
        for kw, why in [({"drop": {rk[100]}}, "one key missing"), ({"dup": {rk[200]}}, "one key duplicated"), ({"wrong": {rk[300]: {"status": "pending"}}}, "one wrong column"),
                        ({"drop": {rk[N - 1]}}, "last key truncated")]:
            with self.subTest(why):
                st = _MapStore(existing=_existing(mapping, range(N), plan=plan), **kw)
                with self.assertRaises(E.ExecutionRefused) as cm: E.verify_index_map_full(mp, reader_exec=st.reader)
                self.assertEqual((cm.exception.code, st.writes()), ("index_map_readback_mismatch", []))
        partial = _MapStore(existing=_existing(mapping, range(N - 2000), plan=plan))                     # one whole sub-batch missing
        with self.assertRaises(E.ExecutionRefused) as cm: E.verify_index_map_full(mp, reader_exec=partial.reader)
        self.assertEqual(cm.exception.code, "index_map_readback_mismatch")
        extra_row = {"index_version": plan["index_version"], "corpus_version": plan["corpus_version"], "review_key": _k(N + 1), "order_id": "x", "doc_id": "0" * 32, "chunk_id": "c" * 16, "dataset_id": "a" * 32, "status": "indexed"}
        extra = _MapStore(existing=_existing(mapping, range(N), plan=plan) + [extra_row])
        with self.assertRaises(E.ExecutionRefused) as cm: E.verify_index_map_full(mp, reader_exec=extra.reader)   # one extra row for this IV/CV
        self.assertEqual(cm.exception.code, "index_map_readback_mismatch")

    def test_run_state_fail_or_cancel_never_success_even_with_full_progress_and_rate_limit_detection(self):
        self.assertEqual(E.run_state(_Doc(run="FAIL", progress=1.0)), ("failed", "FAIL"))                 # the R2 page-6 conflict: never a success
        self.assertEqual(E.run_state(_Doc(run="CANCEL", progress=1.0)), ("failed", "CANCEL"))
        self.assertEqual(E.run_state(_Doc(run="cancel", progress=1.0)), ("failed", "CANCEL"))
        self.assertEqual(E.run_state(_Doc(run="DONE", progress=1.0)), ("done", "DONE"))
        self.assertEqual(E.run_state(_Doc(run="DONE", progress=0.5)), ("conflict", "DONE"))
        self.assertEqual(E.run_state(_Doc(run="", progress=1.0)), ("conflict", ""))
        self.assertEqual(E.run_state(_Doc(run="RUNNING", progress=0.3)), ("pending", "RUNNING"))
        self.assertEqual(E.run_state(_Doc(progress="x")), ("pending", ""))
        self.assertEqual(E.run_state(_Doc()), ("pending", ""))
        self.assertTrue(E.is_rate_limited(_RateLimit(status_code=429)))
        self.assertTrue(E.is_rate_limited(_RateLimit(code="429")))
        self.assertTrue(E.is_rate_limited(RuntimeError("HTTP 429 Too Many Requests")))
        self.assertTrue(E.is_rate_limited(RuntimeError("rate limit exceeded")))
        self.assertFalse(E.is_rate_limited(_RateLimit(status_code=500, code="E500")))
        self.assertFalse(E.is_rate_limited(RuntimeError("connection reset")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
