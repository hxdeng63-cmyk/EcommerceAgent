# -*- coding: utf-8 -*-
"""KB514B revision2 — 新命名空间知识 reader v2（新模块；不改 services/commerce_knowledge.py 等既有受管文件）。

只消费本新 namespace（knowledge/generated/commerce_kb_514/）内已 released 的不可变 bundle：
  <namespace_dir>/bundles/<kb_version>/{entry_manifest.json, entries.json, chunks.json}
  <namespace_dir>/release/{current.json, gate.json, journal.jsonl}

revision2 权威链（root 首审 BLK-PIN-VERIFY-TUPLE / reader 未验独立来源）：
  load_bundle 不再只把 manifest 与 current 两个“自称字段”互比，而是对照**固定受信源文件**（按 MC-07C root adoption 与
  M4 release 真实字节）：
    - MC-07C root adoption（字节 SHA 固定）→ source_sha256_map 逐文件实算（registry20/query20/core8/engine）
    - parent_514（registry20.root_adopted）→ 父 manifest 真实字节 SHA == 已签常量；db/data_version 一致
    - M4 index_pointer.json → 其 manifest_sha256/binding_sha256 == index__<v8>.json / .binding.json 真实字节；
      pointer.index_version/corpus_version == index manifest identity；binding.ragflow_dataset_id
  bundle 的 dw514_parent / index_reference 必须与上述权威**逐项**相等；query 前后守恒范围包含这些来源。
  注意区分：KB 数据真值 = 固定数值/parent/index authority；受管 consumer 源码历史 witness 不作为 KB 内容真值
  （未来 consumer 按 root 旧字节归档演进不改变 KB 内容）。

强 pin verifier：verify_pin_strong(pin, namespace_dir, *, repo) 以 reader 已核 released state + 权威构造完整
DW+KB+index tuple，逐项比较并返回已核 tuple（dict）；任何不符抛 KnowledgeNotReady。

RF 真实接口签名来自既有 commerce_knowledge.py：rf.retrieve(dataset_ids, question, document_ids, top_k, page,
page_size, similarity_threshold, vector_similarity_weight)；chunk 对象 .id/.document_id/.content/.similarity。
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

# RC8/NB-3（revision2）：live 原件把仓库根插入 sys.path；候选副本**绝不**插入任何目录（README 原声称"不插入"与事实不符，已改正）。
# 仓库根只在调用时由调用方显式传入（load_authority(repo=...) / load_bundle(..., repo=...) 已是显式参数）；默认 None → 拒绝，不按本文件位置推断。
REPO = None


def _repo_or_refuse(repo) -> Path:
    if repo is None:
        raise KnowledgeNotReady("REPO_REQUIRED", "candidate commerce_knowledge_v2 needs an explicit repo (no implicit live root, no sys.path insertion)")
    return Path(repo).resolve(strict=True)

KTYPES = ("schema", "metric", "method")
MAX_TOP_K = 30
POINTER_VERSION = "commerce-kb-pointer-v2"
MANIFEST_VERSION_PREFIX = "commerce-kb-514-"
RT = "docs/implementation/runtime/"
# ---- 固定受信源（路径常量；SHA 由 MC-07C adoption 链与字节互证，不内嵌猜测）----
MC07C_ADOPTION = RT + "MC-07C_root_adoption.json"
MC07C_ADOPTION_SHA = "9e0996784da24534ce220b5a18f360c7646e510c7beb90537e60b05b2e98a219"   # root 已签 adoption 字节（本批 scope witness）
M4_RELEASE = "knowledge/generated/m4/release/"
M4_INDEX_POINTER = M4_RELEASE + "index_pointer.json"
M4_INDEX_MANIFEST_TMPL = M4_RELEASE + "manifests/index__{v8}.json"
M4_INDEX_BINDING_TMPL = M4_RELEASE + "binding/index__{v8}.binding.json"
_HEX64 = frozenset("0123456789abcdef")
_KBVER_OK = __import__("re").compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


class KnowledgeNotReady(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:400])
        self.code, self.detail = code, detail


def _sha(t: str) -> str:
    return hashlib.sha256((t or "").encode("utf-8")).hexdigest()


def _sha_b(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _is_hex64(s) -> bool:
    return isinstance(s, str) and len(s) == 64 and all(c in _HEX64 for c in s)


def _read_json(p: Path, what: str) -> dict:
    if not p.is_file():
        raise KnowledgeNotReady("FILE_MISSING", what)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        raise KnowledgeNotReady("FILE_CORRUPT", f"{what}:{type(e).__name__}") from None


def _safe_child(base: Path, rel: str) -> Path:
    p = (base / rel).resolve()
    if not str(p).startswith(str(base.resolve())):
        raise KnowledgeNotReady("PATH_ESCAPE", rel)
    return p


# ------------------------------------------------------------------ 固定受信权威（数据真值，非 consumer 历史 witness）

def load_authority(repo: Path | None = None) -> dict:
    """读并逐项核验固定受信源；返回权威 tuple {dw, index}。任一字节漂移/不一致 → KnowledgeNotReady（检索前拒绝）。

    dw   = registry20.root_adopted.parent_514（经 MC-07C 已签 adoption 的 source_sha256_map 核过 registry20 字节）+ 父 manifest 字节
    index = M4 index_pointer ↔ index manifest ↔ binding 三者真实字节互证
    """
    rp = _repo_or_refuse(repo)
    adopt = _read_json(rp / MC07C_ADOPTION, "MC-07C_root_adoption.json")
    adopt_sha = _sha_b((rp / MC07C_ADOPTION).read_bytes())
    if adopt_sha != MC07C_ADOPTION_SHA:
        raise KnowledgeNotReady("AUTHORITY_ADOPTION_DRIFT", f"MC-07C adoption 字节 {adopt_sha[:12]}… != 已签 {MC07C_ADOPTION_SHA[:12]}…")
    ssm = adopt.get("source_sha256_map") or {}
    for rel, want in ssm.items():                                  # registry20/query20/core8/engine 真实字节
        p = rp / rel
        if not p.is_file() or _sha_b(p.read_bytes()) != want:
            raise KnowledgeNotReady("AUTHORITY_SOURCE_DRIFT", rel)
    reg_rel = "config/metrics/commerce_metric_registry20_v1.json"
    reg = _read_json(rp / reg_rel, reg_rel)
    p514 = (reg.get("root_adopted") or {}).get("parent_514") or {}
    for k in ("db", "data_version", "manifest_path", "manifest_sha256"):
        if not p514.get(k):
            raise KnowledgeNotReady("AUTHORITY_PARENT_INCOMPLETE", k)
    pm_p = (rp / p514["manifest_path"]).resolve()
    if not str(pm_p).startswith(str(rp.resolve())):
        raise KnowledgeNotReady("PATH_ESCAPE", p514["manifest_path"])
    if not pm_p.is_file() or _sha_b(pm_p.read_bytes()) != p514["manifest_sha256"]:
        raise KnowledgeNotReady("AUTHORITY_PARENT_MANIFEST_DRIFT", p514["manifest_path"])
    pm = _read_json(pm_p, "parent manifest")
    if pm.get("db") != p514["db"] or pm.get("data_version") != p514["data_version"]:
        raise KnowledgeNotReady("AUTHORITY_PARENT_IDENTITY_MISMATCH", "父 manifest db/dv != registry20 常量")
    dw = {"db": p514["db"], "data_version": p514["data_version"], "parent_manifest_path": p514["manifest_path"],
          "parent_manifest_sha256": p514["manifest_sha256"], "authority": "MC-07C_root_adoption+registry20+parent_manifest"}
    ip = _read_json(rp / M4_INDEX_POINTER, "m4 index_pointer.json")
    if ip.get("state") != "released" or not _is_hex64(ip.get("index_version")) or not _is_hex64(ip.get("corpus_version")):
        raise KnowledgeNotReady("AUTHORITY_INDEX_POINTER_INVALID", "index_pointer 非 released/版本非 64hex")
    v8 = ip["index_version"][:8]
    im_p, ib_p = rp / M4_INDEX_MANIFEST_TMPL.format(v8=v8), rp / M4_INDEX_BINDING_TMPL.format(v8=v8)
    if not im_p.is_file() or not ib_p.is_file():
        raise KnowledgeNotReady("AUTHORITY_INDEX_FILES_MISSING", f"index__{v8}")
    if _sha_b(im_p.read_bytes()) != ip.get("manifest_sha256"):
        raise KnowledgeNotReady("AUTHORITY_INDEX_MANIFEST_DRIFT", "index manifest 字节 != pointer.manifest_sha256")
    if _sha_b(ib_p.read_bytes()) != ip.get("binding_sha256"):
        raise KnowledgeNotReady("AUTHORITY_BINDING_DRIFT", "index binding 字节 != pointer.binding_sha256")
    im = _read_json(im_p, "index manifest"); ib = _read_json(ib_p, "index binding")
    if im.get("index_version") != ip["index_version"] or im.get("corpus_version") != ip["corpus_version"]:
        raise KnowledgeNotReady("AUTHORITY_INDEX_IDENTITY_MISMATCH", "index manifest != pointer")
    if ib.get("index_version") != ip["index_version"] or ib.get("corpus_version") != ip["corpus_version"]:
        raise KnowledgeNotReady("AUTHORITY_BINDING_IDENTITY_MISMATCH", "binding != pointer")
    if not ib.get("ragflow_dataset_id"):
        raise KnowledgeNotReady("AUTHORITY_BINDING_INCOMPLETE", "ragflow_dataset_id")
    index = {"index_version": ip["index_version"], "corpus_version": ip["corpus_version"],
             "dataset_id": ib["ragflow_dataset_id"], "pointer_sha256": _sha_b((rp / M4_INDEX_POINTER).read_bytes()),
             "binding_sha256": ip["binding_sha256"], "manifest_sha256": ip["manifest_sha256"], "release_seq": ip.get("release_seq"),
             "authority": "m4 index_pointer+index manifest+binding bytes"}
    return {"dw": dw, "index": index, "mc07c_adoption_sha256": adopt_sha}


# ------------------------------------------------------------------ bundle 读侧

def load_bundle(namespace_dir, *, repo: Path | None = None, authority: dict | None = None) -> dict:
    """读侧全链校验（含固定受信权威逐项比对）；返回 {pointer, gate, manifest, entries, entry_by_id, bindings, authority, ...}。"""
    nd = Path(namespace_dir).resolve()
    if not nd.is_dir():
        raise KnowledgeNotReady("NAMESPACE_DIR_INVALID", nd.name)
    auth = authority if authority is not None else load_authority(repo=repo)
    cur = _read_json(nd / "release" / "current.json", "current.json")
    gate = _read_json(nd / "release" / "gate.json", "gate.json")
    if cur.get("pointer_version") != POINTER_VERSION:
        raise KnowledgeNotReady("POINTER_VERSION_INVALID", str(cur.get("pointer_version")))
    if cur.get("state") != "released" or cur.get("gate") != "open":
        raise KnowledgeNotReady("KNOWLEDGE_NOT_READY", f"state={cur.get('state')} gate={cur.get('gate')}")
    if gate.get("state") != "open" or gate.get("release_seq") != cur.get("release_seq"):
        raise KnowledgeNotReady("KNOWLEDGE_GATE_CLOSED", f"gate={gate.get('state')} seq={gate.get('release_seq')}")
    if not _is_hex64(cur.get("manifest_sha256")):
        raise KnowledgeNotReady("POINTER_SHAPE_INVALID", "manifest_sha256 必须 64hex")
    kb_version = cur.get("kb_version") or ""
    if not _KBVER_OK.fullmatch(kb_version):
        raise KnowledgeNotReady("KB_VERSION_INVALID", kb_version)
    bdir = _safe_child(nd / "bundles", kb_version)
    manifest = _read_json(bdir / "entry_manifest.json", "entry_manifest.json")
    if _sha_b((bdir / "entry_manifest.json").read_bytes()) != cur.get("manifest_sha256"):
        raise KnowledgeNotReady("KNOWLEDGE_MANIFEST_DRIFT", "manifest 字节 sha != current.manifest_sha256")
    if manifest.get("kb_version") != kb_version:
        raise KnowledgeNotReady("KNOWLEDGE_VERSION_MISMATCH", f"{manifest.get('kb_version')} != {kb_version}")
    if manifest.get("publish_ready") is not True or manifest.get("released") is not True:
        raise KnowledgeNotReady("DRAFT_NOT_READABLE", "publish_ready/released 不为 true（draft 不可读成 released）")
    if manifest.get("manifest_version") != MANIFEST_VERSION_PREFIX + "manifest-v1":
        raise KnowledgeNotReady("MANIFEST_VERSION_INVALID", str(manifest.get("manifest_version")))
    if not cur.get("dataset_id") or not cur.get("dataset_name"):
        raise KnowledgeNotReady("DATASET_BINDING_MISSING", "current 缺 dataset_id/name")
    if manifest.get("dataset_id") != cur.get("dataset_id") or manifest.get("dataset_name") != cur.get("dataset_name"):
        raise KnowledgeNotReady("DATASET_BINDING_MISMATCH", "manifest vs current dataset")
    entries = _read_json(bdir / "entries.json", "entries.json")
    chunks = _read_json(bdir / "chunks.json", "chunks.json")
    if not isinstance(entries, list) or not isinstance(chunks, list):
        raise KnowledgeNotReady("ENTRIES_SHAPE_INVALID", "entries/chunks 必须为 list")
    if manifest.get("entries_sha256") != _sha(json.dumps(entries, ensure_ascii=False, sort_keys=True, separators=(",", ":"))):
        raise KnowledgeNotReady("ENTRIES_SHA_MISMATCH", "entries.json 规范 sha != manifest")
    if manifest.get("chunks_sha256") != _sha(json.dumps(chunks, ensure_ascii=False, sort_keys=True, separators=(",", ":"))):
        raise KnowledgeNotReady("CHUNKS_SHA_MISMATCH", "chunks.json 规范 sha != manifest")
    if cur.get("entry_count") != len(entries) or manifest.get("counts", {}).get("total") != len(entries):
        raise KnowledgeNotReady("ENTRY_COUNT_MISMATCH", f"current={cur.get('entry_count')} manifest={manifest.get('counts', {}).get('total')} actual={len(entries)}")
    # ---- 对照固定受信权威（逐项）：bundle 自称的 index_reference / dw514_parent 必须 == 权威 ----
    _assert_against_authority(cur, manifest, auth)
    by_id = {}
    for e in entries:
        eid = e.get("entry_id")
        if not eid or eid in by_id:
            raise KnowledgeNotReady("ENTRY_ID_INVALID_OR_DUP", str(eid))
        if e.get("ktype") not in KTYPES:
            raise KnowledgeNotReady("KTYPE_INVALID", f"{eid}:{e.get('ktype')}")
        if not _is_hex64(e.get("content_sha256")):
            raise KnowledgeNotReady("CONTENT_SHA_INVALID", eid)
        if _sha(e.get("body")) != e["content_sha256"]:
            raise KnowledgeNotReady("BODY_SHA_MISMATCH", eid)
        by_id[eid] = e
    bindings = cur.get("bindings") or {}
    if set(bindings) != set(by_id):
        raise KnowledgeNotReady("BINDING_KEYSET_MISMATCH", "bindings != entries")
    for eid, b in bindings.items():
        if not b.get("doc_id") or not b.get("chunk_id") or b.get("content_sha256") != by_id[eid]["content_sha256"] or b.get("ktype") != by_id[eid]["ktype"]:
            raise KnowledgeNotReady("BINDING_INVALID", eid)
    chunk_by_id = {c.get("entry_id"): c for c in chunks if isinstance(c, dict)}
    for eid, e in by_id.items():
        c = chunk_by_id.get(eid)
        if c is None or c.get("content_sha256") != e["content_sha256"]:
            raise KnowledgeNotReady("CHUNK_MISSING_FOR_ENTRY", eid)
        first, _, body = (c.get("content") or "").partition("\n")
        head = parse_header(first)
        if head is None or head.get("entry_id") != eid or head.get("kb_version") != kb_version \
                or head.get("content_sha256") != e["content_sha256"] or head.get("ktype") != e["ktype"] or _sha(body) != e["content_sha256"]:
            raise KnowledgeNotReady("CHUNK_LOCAL_VERIFY_FAILED", eid)
    return {"pointer": cur, "gate": gate, "manifest": manifest, "entries": entries, "entry_by_id": by_id,
            "bindings": bindings, "namespace_dir": nd, "kb_version": kb_version, "authority": auth}


def _assert_against_authority(cur: dict, manifest: dict, auth: dict) -> None:
    """bundle 自称 tuple == 固定受信权威（逐项；任一不符 → 检索前拒绝）。"""
    dw_auth, idx_auth = auth["dw"], auth["index"]
    dw_b = manifest.get("dw514_parent") or cur.get("dw514_parent") or {}
    for k in ("db", "data_version"):
        if dw_b.get(k) != dw_auth[k]:
            raise KnowledgeNotReady("AUTHORITY_DW_MISMATCH", f"{k}: bundle={str(dw_b.get(k))[:40]} authority={str(dw_auth[k])[:40]}")
    for k in ("parent_manifest_path", "parent_manifest_sha256"):
        if dw_b.get(k) not in (None, dw_auth[k]):
            raise KnowledgeNotReady("AUTHORITY_DW_MISMATCH", k)
    for src, name in ((manifest.get("dw514_parent"), "manifest"), (cur.get("dw514_parent"), "current")):   # 各自独立：不得互相遮蔽
        for k in ("db", "data_version"):
            if src and src.get(k) != dw_auth[k]:
                raise KnowledgeNotReady("AUTHORITY_DW_MISMATCH", f"{name}.dw514_parent.{k}")
    ir = manifest.get("index_reference") or cur.get("index_reference") or {}
    for k in ("index_version", "corpus_version", "dataset_id"):
        if ir.get(k) != idx_auth[k]:
            raise KnowledgeNotReady("AUTHORITY_INDEX_MISMATCH", f"{k}: bundle={str(ir.get(k))[:24]} authority={str(idx_auth[k])[:24]}")
    if cur.get("index_reference") and (cur["index_reference"].get("index_version") != idx_auth["index_version"]
                                        or cur["index_reference"].get("dataset_id") != idx_auth["dataset_id"]):
        raise KnowledgeNotReady("AUTHORITY_INDEX_MISMATCH", "current.index_reference != 权威")
    if cur.get("dataset_id") and ir.get("dataset_id") and cur["dataset_id"] == ir["dataset_id"] and cur["dataset_id"] == idx_auth["dataset_id"]:
        raise KnowledgeNotReady("DATASET_CONFUSION", "KB dataset 不得等于评论 index dataset")


def parse_header(first_line: str) -> dict | None:
    """头行：'[commerce_kb] entry_id=… | ktype=… | kb_version=… | content_sha256=…'；非本格式 → None。"""
    first = (first_line or "").strip()
    if not first.startswith("[commerce_kb]"):
        return None
    out = {}
    for part in first[len("[commerce_kb]"):].split("|"):
        if "=" not in part:
            return None
        k, v = part.strip().split("=", 1)
        out[k.strip()] = v.strip()
    for k in ("entry_id", "ktype", "kb_version", "content_sha256"):
        if k not in out:
            return None
    return out


# ------------------------------------------------------------------ 强 pin verifier（产品级；CLI/selector 共用）

PIN_DW_KEYS = ("db", "data_version", "parent_manifest_path", "parent_manifest_sha256")
PIN_KB_KEYS = ("kb_version", "release_seq", "manifest_sha256")
PIN_INDEX_KEYS = ("index_version", "corpus_version", "dataset_id")


def authoritative_tuple(namespace_dir, *, repo: Path | None = None) -> dict:
    """以 reader 已核 released state + 固定受信权威构造权威完整 tuple（DW+KB+index）。"""
    b = load_bundle(namespace_dir, repo=repo)
    cur, auth = b["pointer"], b["authority"]
    return {"dw": {k: auth["dw"][k] for k in PIN_DW_KEYS},
            "kb": {"kb_version": cur["kb_version"], "release_seq": cur["release_seq"], "manifest_sha256": cur["manifest_sha256"]},
            "index": {k: auth["index"][k] for k in PIN_INDEX_KEYS},
            "kb_dataset_id": cur["dataset_id"], "namespace": "kb514", "namespace_dir": str(b["namespace_dir"])}


def verify_pin_strong(pin: dict, namespace_dir, *, repo: Path | None = None) -> dict:
    """强校验：传入 pin 与权威 tuple **逐项**比较；返回已核 tuple（dict）。任一不符抛 KnowledgeNotReady。

    比较：dw.db / dw.data_version / dw.parent_manifest_path+SHA；kb.kb_version / release_seq / manifest_sha256；
    index.index_version / corpus_version / dataset_id。不是只比 manifest_sha。
    调用方（selector）必须消费返回值：非 dict 或字段不符 → 拒。"""
    if not isinstance(pin, dict) or pin.get("namespace") != "kb514":
        raise KnowledgeNotReady("PIN_NAMESPACE_INVALID", str((pin or {}).get("namespace")))
    t = authoritative_tuple(namespace_dir, repo=repo)
    dw, kb, ix = pin.get("dw") or {}, pin.get("kb") or {}, pin.get("index") or {}
    for k in PIN_DW_KEYS:
        if dw.get(k) != t["dw"][k]:
            raise KnowledgeNotReady("PIN_DW_MISMATCH", f"{k}: pin={str(dw.get(k))[:40]} authority={str(t['dw'][k])[:40]}")
    for k in PIN_KB_KEYS:
        if kb.get(k) != t["kb"][k]:
            raise KnowledgeNotReady("PIN_KB_MISMATCH", f"{k}: pin={str(kb.get(k))[:40]} authority={str(t['kb'][k])[:40]}")
    for k in PIN_INDEX_KEYS:
        if ix.get(k) != t["index"][k]:
            raise KnowledgeNotReady("PIN_INDEX_MISMATCH", f"{k}: pin={str(ix.get(k))[:40]} authority={str(t['index'][k])[:40]}")
    return t


# ------------------------------------------------------------------ query

class CommerceKnowledgeV2:
    """新命名空间知识查询：只读 released bundle；来源可追溯；fail-closed。"""

    def __init__(self, namespace_dir, rf=None, *, repo: Path | None = None):
        self.repo = repo
        self.state = load_bundle(namespace_dir, repo=repo)       # 含固定受信权威逐项校验（检索前拒绝）
        self.namespace_dir = self.state["namespace_dir"]
        self.pointer = self.state["pointer"]
        self.rf = rf

    def _rf(self):
        if self.rf is None:
            from commerce_knowledge_release import make_client
            self.rf = make_client()
        return self.rf

    def capabilities(self) -> dict:
        by_type = {}
        for e in self.state["entries"]:
            by_type.setdefault(e["ktype"], []).append(e["entry_id"])
        return {"kb_version": self.pointer["kb_version"], "release_seq": self.pointer["release_seq"],
                "dataset_id": self.pointer["dataset_id"], "knowledge_types": sorted(by_type),
                "entry_count": len(self.state["entries"]), "namespace": "kb514",
                "note": "知识仅为语义参考；不替代注册表/参数白名单/受控执行面"}

    def _doc_ids_for(self, ktype: str | None) -> list[str]:
        b = self.state["bindings"]
        if ktype in (None, "all"):
            return [x["doc_id"] for x in b.values()]
        return [x["doc_id"] for x in b.values() if x["ktype"] == ktype]

    def query(self, knowledge_type: str, question: str, *, top_k: int = 5, similarity_threshold: float = 0.2) -> dict:
        if knowledge_type not in KTYPES + ("all",):
            raise KnowledgeNotReady("BAD_KNOWLEDGE_TYPE", str(knowledge_type))
        if not question or not str(question).strip():
            raise KnowledgeNotReady("EMPTY_QUESTION", "question 为空")
        if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= MAX_TOP_K:
            raise KnowledgeNotReady("BAD_TOP_K", f"{top_k!r}; 1..{MAX_TOP_K}")
        try:
            st = float(similarity_threshold)
        except (TypeError, ValueError):
            raise KnowledgeNotReady("BAD_THRESHOLD", repr(similarity_threshold)) from None
        if not (0.0 <= st <= 1.0):
            raise KnowledgeNotReady("BAD_THRESHOLD", f"{st}; 0..1")
        p = self.pointer
        prov = {"kb_version": p["kb_version"], "release_seq": p["release_seq"], "dataset_id": p["dataset_id"],
                "manifest_sha256": p["manifest_sha256"], "namespace": "kb514",
                "index_reference": {k: self.state["authority"]["index"][k] for k in PIN_INDEX_KEYS},
                "dw514_parent": {k: self.state["authority"]["dw"][k] for k in PIN_DW_KEYS},
                "authority_sha256": {"mc07c_adoption": self.state["authority"]["mc07c_adoption_sha256"],
                                     "m4_index_pointer": self.state["authority"]["index"]["pointer_sha256"]},
                "scope_statement": "仅本 KB dataset 检索；不回查旧 commerce_m5 KB / M4 评论语料"}
        doc_ids = self._doc_ids_for(knowledge_type)
        if not doc_ids:
            return {"status": "ok", "knowledge_type": knowledge_type, "entries": [], "failure": None,
                    "note": "该知识类型无条目（本地空条件，未发送请求）", "provenance": prov}
        by_doc = {b["doc_id"]: eid for eid, b in self.state["bindings"].items()}
        try:
            chunks = self._rf().retrieve(dataset_ids=[p["dataset_id"]], question=question, document_ids=doc_ids,
                                         top_k=int(top_k), page=1, page_size=int(top_k),
                                         similarity_threshold=st, vector_similarity_weight=0.3)
        except KnowledgeNotReady:
            raise
        except Exception as e:
            raise KnowledgeNotReady("RETRIEVE_FAILED", f"{type(e).__name__}: {str(e)[:120]}") from None
        # 查询后守恒：先重验固定受信权威（adoption/registry/backend/parent/M4 index 字节），再重跑全链；任一漂移 → 丢弃结果
        after_auth = load_authority(repo=self.repo)
        if after_auth != self.state["authority"]:
            raise KnowledgeNotReady("KB_DRIFT_DURING_QUERY", "query 期间固定受信权威（MC07C/parent/M4 index）变化；结果已丢弃")
        after = load_bundle(self.namespace_dir, repo=self.repo, authority=after_auth)
        if after["pointer"] != self.state["pointer"] or after["manifest"] != self.state["manifest"]:
            raise KnowledgeNotReady("KB_DRIFT_DURING_QUERY", "query 期间 bundle 指针/manifest 变化；结果已丢弃")
        entries_by_id = self.state["entry_by_id"]
        out, violations = [], []
        for c in chunks or []:
            doc_id = getattr(c, "document_id", None)
            cid = getattr(c, "id", None)
            content = getattr(c, "content", "") or ""
            eid = by_doc.get(doc_id)
            if eid is None:
                violations.append({"kind": "unknown_document", "chunk_id": cid}); continue
            first, _, body = content.partition("\n")
            head = parse_header(first)
            if head is None:
                violations.append({"kind": "chunk_header_invalid", "chunk_id": cid}); continue
            entry = entries_by_id.get(head.get("entry_id"))
            if entry is None:
                violations.append({"kind": "entry_not_in_manifest", "chunk_id": cid, "entry_id": head.get("entry_id")}); continue
            if head.get("entry_id") != eid:
                violations.append({"kind": "chunk_entry_doc_mismatch", "chunk_id": cid, "entry_id": head.get("entry_id")}); continue
            if head.get("kb_version") != p["kb_version"] or head.get("content_sha256") != entry["content_sha256"] \
                    or _sha(body) != entry["content_sha256"] or head.get("ktype") != entry["ktype"]:
                violations.append({"kind": "content_or_version_mismatch", "chunk_id": cid, "entry_id": eid}); continue
            out.append({"entry_id": eid, "ktype": entry["ktype"], "title": entry.get("title"),
                        "content_sha256": entry["content_sha256"], "text": body,
                        "code": entry.get("code"), "metric_id": entry.get("metric_id"),
                        "backend": entry.get("backend"), "backend_sha256": entry.get("backend_sha256"),
                        "similarity": getattr(c, "similarity", None)})
        if violations:
            raise KnowledgeNotReady("KNOWLEDGE_EVIDENCE_FAILCLOSED", f"{len(violations)} violations, first={violations[0]}")
        result = {"status": "ok", "knowledge_type": knowledge_type, "entries": out, "failure": None, "provenance": prov}
        if not out:
            result["note"] = "无命中（诚实空结果；不回退其他知识源）"
        return result
