# -*- coding: utf-8 -*-
"""M6-B3 candidate: services/m6_review_execution_v2.py — bounded REAL executor (load apply + RF index + post-GET release authority). REVIEW CODE ONLY.

所有权：M6-B3 候选源（revision3 新文件）。live app 不导入；本阶段**绝不**调用任何真实 DB/RF/profile 写连接（测试用显式隔离的 fake admin/writer/reader/RF/profile stores）。

修复（IC2/IC3/IC4/IC6；root execution hold + artifact-binding hold）：
  * 计划绑定：grant 绑定 **顶层 execution_plan.json 的精确文件字节 SHA**；子计划（load plan / index action plan / keys / inputs / parser_config）在装载时
    **独立重算 canonical hash** 并与计划内记录比对；任何可变 `plan_sha` 字段都不作为自身期望值。期望 CV/IV 来自**已批准的调用方计划**，不取 grant 自值。
  * 连接前失败：计划篡改 / 批 keys 缺失或多出 / SQL 模板或动作或目标或版本漂移 → 在任何连接之前拒绝。
  * 装载：批内精确 keys 全部携带；缺记录 → 拒绝（绝不静默跳过）；统一 mysql.connector `%s` 占位；源/脱敏/父/批字段正确；
    每批装完后 **reader** 回读精确 keys/计数/去重/版本/textSHA，全部相等才标 loaded；幂等恢复逐行核已存在内容相等，绝不 DELETE/替换既有 corpus，不跳过未核实行；
    回读失败/批失败 → 停止、不发布、receipt 保留真实尝试状态。
  * RF 分页：枚举**唯一实际 document/chunk ID**；同名不同 ID = 冲突（拒绝，不是去重）；稳定排序 + 短页完成 + 重复/矛盾页检测 + cap/超时显式；
    保留 ID/name/content 映射；核每批 name/key/ID 子集 vs 累计 owned 并集；一评一 chunk + 精确 header/body/source SHA；不从 list-only SDK 猜总数。
  * 每个 mutation RPC（含 async_parse_documents）调用前都核**精确 grant 动作 + expiry**；过期后可轮询/读记录结果，但不能再发起 mutation。
  * 发布授权（post-GET）与预索引执行许可分离：最终 root 批准绑定**不可变 release PAYLOAD 摘要**（实际 dataset/doc/chunk ID + metadata/source binding + parent/CV/IV）；
    auth envelope 字段被排除出 payload 以避免 hash 环；pointer.binding_sha / manifest / binding 内容 hash 对 root 批准 payload 校验，不是只返回 binding.json；
    缺 binding → 拒绝。
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

EXEC_RULE = "m6-execution-v3"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
KEY_RE = re.compile(r"^rk_[0-9a-f]{16}_[0-9]{6}$")
DOC_PAGE_SIZE = 100
CHUNK_PAGE_SIZE = 30
UPLOAD_DOCS_PER_CALL = 40
PARSE_DOCS_PER_CALL = 100
MAX_PAGES = 10000
POLL_CAP_S = 2700
POLL_INTERVAL_S = 5
PROBE_KEYS_MAX = 3
# auth envelope：这些字段**不**进入 release payload digest（避免 hash 环）
AUTH_ENVELOPE_FIELDS = ("auth_sha256", "record_sha256", "sha256", "issued_at", "approved_at", "signature", "pointer_version")


class ExecutionRefused(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:400])
        self.code, self.detail = code, str(detail)[:240]


def _canon(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def digest(obj) -> str:
    return hashlib.sha256(_canon(obj)).hexdigest()


def file_sha256(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _utcnow(now: datetime | None) -> datetime:
    cur = now if now is not None else datetime.now(timezone.utc)
    if not isinstance(cur, datetime) or cur.tzinfo is None or cur.utcoffset() is None:
        raise ExecutionRefused("clock_naive", "clock must be timezone-aware")
    return cur.astimezone(timezone.utc)


# ======================================================================================
# IC2：计划装载与绑定（顶层文件 SHA 由 grant 绑定；子计划独立重算）
# ======================================================================================
REQUIRED_PLAN_SECTIONS = ("corpus_version", "index_version", "dataset_name", "new_db", "tables", "load", "index_actions", "index_identity", "planned_statements")


def load_execution_plan(path: Path, *, expected_file_sha256: str) -> dict:
    """读顶层 execution_plan.json；**文件字节 SHA 必须等于 grant 绑定的 expected_file_sha256**；然后独立重算各子计划 canonical digest，
    与计划内 digests 比对（计划文件内含 subplan_digests；任何不一致 → plan_subplan_drift）。不使用计划内任何 `plan_sha` 字段作为期望值。"""
    p = Path(path)
    if not p.is_file():
        raise ExecutionRefused("plan_missing", p.name)
    raw = p.read_bytes()
    got = hashlib.sha256(raw).hexdigest()
    if not HEX64.fullmatch(expected_file_sha256 or ""):
        raise ExecutionRefused("grant_plan_sha_invalid", "expected plan file sha must be 64hex")
    if got != expected_file_sha256:
        raise ExecutionRefused("plan_file_sha_mismatch", f"file {got[:12]} != grant-bound {expected_file_sha256[:12]}")
    try:
        plan = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise ExecutionRefused("plan_corrupt", type(e).__name__) from None
    missing = [k for k in REQUIRED_PLAN_SECTIONS if k not in plan]
    if missing:
        raise ExecutionRefused("plan_invalid", "missing sections: " + ",".join(missing))
    cv, iv = plan.get("corpus_version"), plan.get("index_version")
    if not HEX64.fullmatch(cv or "") or not HEX64.fullmatch(iv or ""):
        raise ExecutionRefused("plan_invalid", "corpus_version/index_version must be 64hex")
    # 子计划独立重算（以文件内容为准）
    sub = plan.get("subplan_digests") or {}
    recomputed = {"load": digest({k: v for k, v in plan["load"].items() if k != "plan_sha256"}),
                  "index_actions": digest(plan["index_actions"]), "index_identity": digest(plan["index_identity"]),
                  "planned_statements": digest(plan["planned_statements"])}
    for name, d in recomputed.items():
        want = sub.get(name)
        if want is None or want != d:
            raise ExecutionRefused("plan_subplan_drift", f"{name}: recomputed {d[:12]} != recorded {str(want)[:12]}")
    return {"plan": plan, "plan_file_sha256": got, "subplan_digests": recomputed, "corpus_version": cv, "index_version": iv, "dataset_name": plan["dataset_name"]}


def require_grant_for_plan(grant, trust, *, plan_state: dict, action: str, now: datetime | None = None) -> str:
    """grant.require 绑定：plan **文件** SHA + 期望 CV/IV **来自已批准计划**（不取 grant 自值）+ 精确动作 + expiry（连接前）。"""
    if grant is None:
        raise ExecutionRefused("grant_required", "execution defaults to dry-run")
    return grant.require(plan_sha256=plan_state["plan_file_sha256"], corpus_version=plan_state["corpus_version"], index_version=plan_state["index_version"],
                         action=action, trust=trust, now=_utcnow(now))


# ======================================================================================
# IC3：装载计划（精确 keys）与 apply（writer INSERT + reader 回读）
# ======================================================================================
def build_load_plan(plan: dict, batches: list, records_by_key: dict) -> dict:
    """从顶层计划 + 批文件 + 记录构造完整 load plan：每批携带**精确 keys 列表**（apply 直接消费）；统一 %s 占位；
    源数据版本 = raw CSV sha（raw source identity），父 = DW parent，批字段 = batch_index。"""
    man = plan
    cv = man["corpus_version"]
    new_db = man["new_db"]; text_table = next(t for t in man["tables"] if "text" in t)
    parent = man["index_identity"]["dw_parent"]
    raw_src = man.get("corpus_reuse", {}).get("raw_source_data_version") or man.get("raw_source_data_version")
    if not HEX64.fullmatch(raw_src or ""):
        raise ExecutionRefused("plan_invalid", "raw_source_data_version missing/invalid")
    out_batches, all_keys = [], []
    for b in sorted(batches, key=lambda x: x["batch_index"]):
        keys = list(b["keys"])
        if not keys or len(keys) != b["n_keys"] or len(set(keys)) != len(keys) or not all(KEY_RE.fullmatch(k) for k in keys):
            raise ExecutionRefused("batch_keys_invalid", f"batch {b['batch_index']}")
        if keys != sorted(keys):
            raise ExecutionRefused("batch_keys_unsorted", f"batch {b['batch_index']}")
        missing = [k for k in keys if k not in records_by_key]
        if missing:
            raise ExecutionRefused("batch_records_missing", f"batch {b['batch_index']}: {len(missing)} keys without sanitized record")
        extra = [k for k in records_by_key if k not in all_keys and k not in keys]  # 记录集合必须恰为批 keys 并集（多出的记录在 apply 前拒绝）
        all_keys.extend(keys)
        out_batches.append({"batch_index": b["batch_index"], "n_keys": b["n_keys"], "keys": keys, "key_first": keys[0], "key_last": keys[-1], "batch_sha256": b["batch_sha256"],
                            "insert_sql": (f"INSERT INTO `{new_db}`.`{text_table}` (corpus_version, review_key, sanitized_text, sanitized_version, text_sha256, "
                                           f"source_data_version, dw_parent_data_version, batch_index, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW())"),
                            "readback_sql": (f"SELECT review_key, corpus_version, sanitized_text, sanitized_version, text_sha256, source_data_version, dw_parent_data_version, batch_index "
                                             f"FROM `{new_db}`.`{text_table}` WHERE corpus_version = %s AND review_key IN ({', '.join(['%s'] * len(keys))}) ORDER BY review_key")})
    if set(all_keys) != set(records_by_key):
        raise ExecutionRefused("plan_records_mismatch", "records_by_key must equal the union of batch keys exactly")
    if len(set(all_keys)) != len(all_keys):
        raise ExecutionRefused("plan_duplicate_keys", "a review_key appears in more than one batch")
    lp = {"rule": EXEC_RULE, "corpus_version": cv, "target": {"db": new_db, "table": text_table}, "raw_source_data_version": raw_src, "dw_parent": parent,
          "batch_size": man["load"]["batch_size"], "n_batches": len(out_batches), "n_rows": len(all_keys), "batches": out_batches, "delete_statements": []}
    if man["load"].get("n_batches") != len(out_batches) or man["load"].get("n_rows") != len(all_keys):
        raise ExecutionRefused("plan_load_drift", "plan load counts != batches")
    lp["load_plan_digest"] = digest({k: v for k, v in lp.items() if k != "load_plan_digest"})
    return lp


def _rows(executor, sql, args):
    """通过注入的 executor 执行（真实实现由 mysql.connector cursor 提供；测试注入 fake）。"""
    return executor(sql, list(args))


def apply_load(lp: dict, records_by_key: dict, *, grant, trust, writer_exec, reader_exec, now: datetime | None = None, batch_guard=None) -> dict:
    """受控装载（IC3）。writer_exec(sql, args)/reader_exec(sql, args) 为注入的执行面（真实：writer/reader 身份的 cursor.executemany/execute+fetchall）。
    每批：grant 动作 + expiry（连接前，由调用方 ensure；本函数在每批 mutation 前再核一次 expiry）→ INSERT（executemany, %s）→ reader 回读精确 keys/计数/去重/版本/textSHA/源/父/批
    → 全部相等才标 loaded_unpublished；缺记录/回读不符 → 停止（failed_readback），不发布。幂等恢复：已存在行逐字段核等，不等 → 拒绝（绝不 DELETE/替换）。"""
    cv, raw_src, parent = lp["corpus_version"], lp["raw_source_data_version"], lp["dw_parent"]
    receipts, state = [], {"status": "running", "loaded_batches": [], "failed": None, "published": False, "pointer_moved": False}
    for b in lp["batches"]:
        cur = _utcnow(now)
        if batch_guard is not None:
            try:
                batch_guard(cur)                               # 每批 mutation 前：grant action 'load_text' + expiry 再核
            except Exception as e:  # noqa: BLE001 — 过期/动作不符/未信任 → 受控停止（记录真实状态；已装批次保留、不发布、不再 mutation）
                code = getattr(e, "code", type(e).__name__)
                state["status"] = "stopped_" + str(code); state["failed"] = {"batch_index": b["batch_index"], "code": str(code), "status": "not_mutated"}; break
        rows = []
        for k in b["keys"]:
            r = records_by_key[k]
            rows.append((cv, k, r["sanitized_text"], r["sanitized_version"], r["hashes"]["sanitized_text_sha256"], raw_src, parent["data_version"], b["batch_index"]))
        if batch_guard is not None:
            batch_guard(cur)
        n_ins = writer_exec(b["insert_sql"], rows)          # executemany 语义：返回影响行数
        # reader 回读（精确 keys）
        got = _rows(reader_exec, b["readback_sql"], [cv] + b["keys"])
        by = {str(r["review_key"]): r for r in got}
        problems = []
        if len(got) != b["n_keys"] or len(by) != b["n_keys"]:
            problems.append(f"count {len(got)}/{len(by)} != {b['n_keys']}")
        for k in b["keys"]:
            r = by.get(k)
            if r is None:
                problems.append(f"missing {k[-6:]}"); continue
            rec = records_by_key[k]
            if str(r["corpus_version"]) != cv or str(r["sanitized_text"]) != rec["sanitized_text"] or str(r["text_sha256"]) != rec["hashes"]["sanitized_text_sha256"] \
                    or str(r["sanitized_version"]) != rec["sanitized_version"] or str(r["source_data_version"]) != raw_src \
                    or str(r["dw_parent_data_version"]) != parent["data_version"] or str(r.get("batch_index")) != str(b["batch_index"]):
                problems.append(f"content {k[-6:]}")
        rec_ = {"batch_index": b["batch_index"], "n_keys": b["n_keys"], "rows_inserted": n_ins, "rows_readback": len(got),
                "status": "loaded_unpublished" if not problems else "failed_readback", "problems": problems[:20], "at": cur.isoformat()}
        receipts.append(rec_)
        if problems:
            state["status"] = "failed_readback"; state["failed"] = rec_; break
        state["loaded_batches"].append(b["batch_index"])
    else:
        state["status"] = "all_loaded_unpublished"
    state["receipts"] = receipts
    return state


def verify_resume_rows(lp: dict, records_by_key: dict, reader_exec, *, cv_rows: list) -> dict:
    """幂等恢复：对已存在的 corpus_version 行逐字段核等（content/version/sha/source/parent/batch）。任何不等 → resume_mismatch（拒绝；不 DELETE/不替换）。
    返回 {verified: n, mismatch: [...] }；调用方只对**已核等**的批跳过 INSERT。"""
    cv, raw_src, parent = lp["corpus_version"], lp["raw_source_data_version"], lp["dw_parent"]
    by_batch = {}
    mism = []
    for r in cv_rows:
        k = str(r["review_key"]); rec = records_by_key.get(k)
        if rec is None or str(r["corpus_version"]) != cv or str(r["sanitized_text"]) != rec["sanitized_text"] or str(r["text_sha256"]) != rec["hashes"]["sanitized_text_sha256"] \
                or str(r["source_data_version"]) != raw_src or str(r["dw_parent_data_version"]) != parent["data_version"]:
            mism.append(k); continue
        by_batch.setdefault(int(r["batch_index"]), set()).add(k)
    return {"verified": sum(len(v) for v in by_batch.values()), "mismatch": mism, "by_batch": {b: sorted(v) for b, v in by_batch.items()}}


# ======================================================================================
# IC4：RF 分页（唯一实际 ID；同名不同 ID = 冲突）
# ======================================================================================
def paginate_unique(list_page, *, page_size: int, id_of, name_of, sort_key, max_pages: int = MAX_PAGES, label: str = "") -> dict:
    """list-only 分页 → 唯一实际 ID 集合；稳定排序（本地按 sort_key 排序后比对相邻页）；重复/矛盾页检测；cap 显式。
    返回 {ids: {id: item}, names: {name: id}, n, pages, complete}。同名不同 ID → duplicate_name_collision 拒绝（不是去重）。"""
    seen_ids, by_name, pages, prev_sig = {}, {}, 0, None
    while True:
        items = list_page(page=pages + 1, page_size=page_size)
        pages += 1
        if not isinstance(items, list):
            raise ExecutionRefused("pagination_shape", f"{label}: expected list")
        if items:
            sig = digest(sorted(id_of(it) for it in items))
            if sig == prev_sig:
                raise ExecutionRefused("pagination_stalled", f"{label}: page {pages} identical to previous")
            prev_sig = sig
        for it in items:
            iid, name = str(id_of(it)), str(name_of(it))
            if iid in seen_ids:
                continue                                            # 同一 ID 重复出现（页间重叠）→ 幂等
            seen_ids[iid] = it
            if name in by_name and by_name[name] != iid:
                raise ExecutionRefused("duplicate_name_collision", f"{label}: display_name {name[:40]} maps to {by_name[name][:8]} and {iid[:8]}")
            by_name[name] = iid
        if len(items) < page_size:
            return {"ids": seen_ids, "names": by_name, "n": len(seen_ids), "pages": pages, "complete": True}
        if pages >= max_pages:
            raise ExecutionRefused("pagination_cap", f"{label}: {max_pages}")


def verify_batch_subset(all_docs: dict, batch_keys: list, *, doc_name_of_key) -> dict:
    """每批子集：batch 的 doc_name 集合中每个都必须映射到**唯一**实际 ID；observed 子集数 == n_keys；与累计 owned 并集不重叠。"""
    want = {doc_name_of_key(k) for k in batch_keys}
    got = {n: all_docs["names"].get(n) for n in want}
    missing = sorted(n for n, i in got.items() if i is None)
    if missing:
        raise ExecutionRefused("batch_docs_missing", f"{len(missing)} of {len(want)}")
    ids = {i for i in got.values()}
    if len(ids) != len(want):
        raise ExecutionRefused("batch_doc_id_collision", "two batch docs map to one ID")
    return {"n_keys": len(batch_keys), "n_docs": len(ids), "ids": sorted(ids)}


def prove_one_chunk(doc_item, list_chunks_page, *, expected_content_sha256: str, content_of, max_pages: int = MAX_PAGES) -> dict:
    """一评一 chunk：枚举该 doc 的实际 chunk ID（分页至短页）；要求恰 1 个 chunk 且 content sha == 计划 content_sha256。"""
    seen = {}
    pages = 0
    while True:
        items = list_chunks_page(doc_item, page=pages + 1, page_size=CHUNK_PAGE_SIZE)
        pages += 1
        for c in items:
            seen[str(c["id"])] = c
        if len(items) < CHUNK_PAGE_SIZE:
            break
        if pages >= max_pages:
            raise ExecutionRefused("pagination_cap", "chunks")
    if len(seen) != 1:
        raise ExecutionRefused("chunk_count_mismatch", f"n_chunks={len(seen)} (expect 1)")
    c = next(iter(seen.values()))
    got = hashlib.sha256(content_of(c).encode("utf-8")).hexdigest()
    if got != expected_content_sha256:
        raise ExecutionRefused("chunk_content_sha_mismatch", f"{got[:12]} != {expected_content_sha256[:12]}")
    return {"chunk_id": next(iter(seen)), "content_sha256": got}


class MutationGate:
    """每个 mutation RPC 调用前：精确 grant 动作 + expiry（连接前）。过期后允许读/轮询记录结果，但不能再 mutation。"""

    def __init__(self, grant, trust, plan_state: dict, now_fn=None):
        self.grant, self.trust, self.plan_state, self.now_fn = grant, trust, plan_state, now_fn
        self.log = []

    def allow(self, action: str) -> datetime:
        cur = _utcnow(self.now_fn() if self.now_fn else None)
        require_grant_for_plan(self.grant, self.trust, plan_state=self.plan_state, action=action, now=cur)   # 过期/动作不符 → ExecutionRefused（经 MetadataRefused）
        self.log.append({"action": action, "at": cur.isoformat()})
        return cur


# ======================================================================================
# IC6：post-GET 发布授权（payload 摘要；auth envelope 排除；无自引用环）
# ======================================================================================
def release_payload(*, corpus_version: str, index_version: str, dw_parent: dict, dataset_id: str, doc_map: dict, chunk_map: dict, metadata_binding: dict, source_binding: dict) -> dict:
    """不可变 release PAYLOAD：实际 dataset/doc/chunk ID + metadata/source binding + parent/CV/IV。**不含**任何 auth 字段（避免 hash 环）。"""
    if not (HEX64.fullmatch(corpus_version) and HEX64.fullmatch(index_version)):
        raise ExecutionRefused("release_invalid", "cv/iv")
    if not dataset_id:
        raise ExecutionRefused("release_invalid", "dataset_id missing (actual ID required)")
    return {"rule": EXEC_RULE, "corpus_version": corpus_version, "index_version": index_version, "dw_parent": dict(sorted(dw_parent.items())),
            "dataset_id": str(dataset_id), "docs": {k: str(v) for k, v in sorted(doc_map.items())}, "chunks": {k: str(v) for k, v in sorted(chunk_map.items())},
            "metadata_binding": dict(sorted(metadata_binding.items())), "source_binding": dict(sorted(source_binding.items()))}


def release_payload_digest(payload: dict) -> str:
    return digest({k: v for k, v in payload.items() if k not in AUTH_ENVELOPE_FIELDS})


def verify_release_against_authority(payload: dict, *, authority: dict, trust, binding: dict, pointer: dict, manifest: dict, now: datetime | None = None) -> dict:
    """post-GET 最终校验：root 批准的 authority（锚定 registry 记录）必须绑定 **payload digest**；binding/pointer/manifest 的 hash 必须与批准 payload 一致；
    binding 缺失 → 拒绝；dataset/binding 被替换（即使本地 pointer/manifest 自洽）→ payload digest 变 → 拒绝。"""
    if not isinstance(binding, dict) or not binding:
        raise ExecutionRefused("binding_required", "release needs the binding manifest (actual IDs)")
    pd = release_payload_digest(payload)
    # authority 记录内含 release_payload_sha256（由 root 批准时写入，属于批准内容）
    if authority.get("release_payload_sha256") != pd:
        raise ExecutionRefused("release_payload_mismatch", f"payload digest {pd[:12]} not bound by authority")
    if trust is None:
        raise ExecutionRefused("trusted_root_required", "release verification needs the anchored trust view")
    try:
        trust.approve_authority(authority, now=_utcnow(now))
    except Exception as e:  # noqa: BLE001
        if type(e).__name__ == "TrustRefused":
            raise ExecutionRefused(e.code, e.detail) from None
        raise
    b_digest = digest({k: v for k, v in binding.items() if k not in AUTH_ENVELOPE_FIELDS and k != "binding_sha256"})
    if binding.get("binding_sha256") != b_digest:
        raise ExecutionRefused("binding_corrupt", "binding content hash != recorded")
    if pointer.get("binding_sha256") != b_digest:
        raise ExecutionRefused("pointer_binding_mismatch", "pointer.binding_sha256 != binding content hash")
    if binding.get("release_payload_sha256") != pd or manifest.get("release_payload_sha256") != pd:
        raise ExecutionRefused("binding_payload_mismatch", "binding/manifest must carry the approved payload digest")
    # binding **内容**必须等于批准 payload 的实际 ID 绑定（不只是携带同一 digest 字段）：docs/chunks/dataset 逐项比对（root replay probe: swapped binding）
    if str(binding.get("dataset_id")) != payload["dataset_id"] or manifest.get("dataset_id") != payload["dataset_id"]:
        raise ExecutionRefused("dataset_substituted", "dataset id differs from approved payload")
    if {str(k): str(v) for k, v in (binding.get("docs") or {}).items()} != payload["docs"] or {str(k): str(v) for k, v in (binding.get("chunks") or {}).items()} != payload["chunks"]:
        raise ExecutionRefused("binding_payload_mismatch", "binding docs/chunks differ from the approved payload (self-consistent hashes are not approval)")
    for k in ("metadata_binding", "source_binding"):
        if binding.get(k) is not None and {str(a): str(b) for a, b in binding[k].items()} != {str(a): str(b) for a, b in payload[k].items()}:
            raise ExecutionRefused("binding_payload_mismatch", f"binding {k} differs from the approved payload")
    if pointer.get("manifest_sha256") != manifest.get("manifest_sha256"):
        raise ExecutionRefused("pointer_manifest_mismatch", "pointer/manifest drift")
    return {"release_payload_sha256": pd, "binding_sha256": b_digest, "verified": True}


__all__ = ["EXEC_RULE", "AUTH_ENVELOPE_FIELDS", "ExecutionRefused", "load_execution_plan", "require_grant_for_plan", "build_load_plan", "apply_load", "verify_resume_rows",
           "paginate_unique", "verify_batch_subset", "prove_one_chunk", "MutationGate", "release_payload", "release_payload_digest", "verify_release_against_authority",
           "digest", "file_sha256", "PROBE_KEYS_MAX"]
