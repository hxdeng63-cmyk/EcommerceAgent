"""KB514B — 新命名空间知识发布器 v2（新模块；不改 services/commerce_knowledge_release.py 等既有受管文件）。

只操作新 namespace（knowledge/generated/commerce_kb_514/）与唯一名 dataset commerce_kb_514_<kb_version> 的专属 docs/chunks；
版本参数化（kb_version / header_tag / pointer_version 均来自 BundleSpec），绝不使用旧模块常量 KB_VERSION。
不复用旧 classify_chunks / ensure_chunk / format_chunk_content / parse_chunk_header / publish / rollback_drill
（它们绑定模块常量，会把新版本 chunk 当 stray 删除）。只 import 已核底层 RF 工具：list_datasets_public /
list_documents / list_chunks / ensure_dataset / ensure_doc / sha256_text / atomic_write_json。
真实 RF 接口签名：rf.get(path, params=) / rf.post(path, json=) / rf.post(path, json=None, files=[...]) / rf.delete(path, body)。

接口：
  BundleSpec(namespace_dir, kb_version, dataset_name=None, header_tag='[commerce_kb]', pointer_version='commerce-kb-pointer-v2')
  KnowledgeReleaseV2(spec, rf=None): preflight() / publish(*, allow_create=True) / status() / rollback(*, to_release_seq, expected_current_seq) / smoke(questions)
  构造与 preflight 不发网络；只有显式 publish/smoke(真实) 才调用注入的 rf。

写入协议：远端工作 → staging + journal（逐步落盘）→ current.json/gate.json 原子提交（gate 先 closed 后 open，绑定 seq）。
崩溃恢复：新实例读 journal 续跑——已确证对象复用，不重复写；未完成 release 不开放 gate。
reconcile：只接受“本版本自有”chunk（头四重判据 + body sha 全等）；旧/跨版本 chunk 一律拒绝（不删除、不隔离误删）。
rollback：只回指同 namespace 已验证的不可变历史 release（journal 记录 + manifest 字节仍在）；expected_current_seq 防 ABA/并发；不删除数据。
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import commerce_knowledge_release as legacy  # noqa: E402 — 仅用其已核底层 RF 工具（不触碰其 KB 常量绑定函数）

POINTER_VERSION = "commerce-kb-pointer-v2"
GATE_VERSION = "commerce-kb-514-gate-v1"
MANIFEST_VERSION_PREFIX = "commerce-kb-514-"
KBVER_RE = __import__("re").compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
HEX64_RE = __import__("re").compile(r"^[0-9a-f]{64}$")
KTYPES = ("schema", "metric", "method")
M4_REVIEW_DATASET_ID = "162c16d3d4de4b49b5b2ac6491170773"  # 800 评论 index：只核对、绝不写
OLD_KB_DATASET_NAME = "commerce_m5_knowledge_v1"  # 旧 28 篇：只核对、绝不写
_KBVER_OK = KBVER_RE


class ReleaseRefused(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:400])
        self.code, self.detail = code, detail


def _sha_b(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _sha_text(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def _canon(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def format_header(entry: dict, kb_version: str, header_tag: str) -> str:
    """v2 头行（参数化 kb_version）：'<tag> entry_id=… | ktype=… | kb_version=… | content_sha256=…'。"""
    return (
        f"{header_tag} entry_id={entry['entry_id']} | ktype={entry['ktype']}"
        f" | kb_version={kb_version} | content_sha256={entry['content_sha256']}"
    )


def parse_header(line: str, header_tag: str) -> dict | None:
    first = (line or "").strip()
    if not first.startswith(header_tag):
        return None
    out = {}
    for part in first[len(header_tag) :].split("|"):
        if "=" not in part:
            return None
        k, v = part.strip().split("=", 1)
        out[k.strip()] = v.strip()
    return out if all(k in out for k in ("entry_id", "ktype", "kb_version", "content_sha256")) else None


def chunk_content(entry: dict, kb_version: str, header_tag: str) -> str:
    return format_header(entry, kb_version, header_tag) + "\n" + entry["body"]


class BundleSpec:
    """新 namespace 的身份（值对象）：目录、kb_version、唯一 dataset 名、头标签、指针版本。repo 用于固定受信权威链（默认真实仓）。"""

    def __init__(
        self,
        namespace_dir,
        kb_version: str,
        dataset_name: str | None = None,
        header_tag: str = "[commerce_kb]",
        pointer_version: str = POINTER_VERSION,
        repo=None,
    ):
        self.namespace_dir = Path(namespace_dir).resolve()
        self.kb_version = kb_version
        self.header_tag = header_tag
        self.pointer_version = pointer_version
        self.repo = Path(repo) if repo else REPO
        if not _KBVER_OK.fullmatch(kb_version or ""):
            raise ReleaseRefused("KB_VERSION_INVALID", str(kb_version))
        if not self.namespace_dir.name.startswith("commerce_kb_514"):
            raise ReleaseRefused("NAMESPACE_INVALID", self.namespace_dir.name)
        self.dataset_name = dataset_name or ("commerce_kb_514_" + kb_version)
        if self.dataset_name != "commerce_kb_514_" + kb_version:
            raise ReleaseRefused("DATASET_NAME_INVALID", "dataset 名必须是 commerce_kb_514_<kb_version>")
        if not header_tag.startswith("[") or not header_tag.endswith("]"):
            raise ReleaseRefused("HEADER_TAG_INVALID", header_tag)

    @property
    def bundle_dir(self) -> Path:
        return self.namespace_dir / "bundles" / self.kb_version

    @property
    def release_dir(self) -> Path:
        return self.namespace_dir / "release"

    @property
    def staging_dir(self) -> Path:
        return self.release_dir / "staging" / self.kb_version

    @property
    def candidate_dir(self) -> Path:
        """待发布 candidate（由独立审核通过、publish_ready=true 的完整 bundle）；当前真实 draft 位于 draft/ 且不满足，故 preflight 拒绝。"""
        return self.bundle_dir / "candidate"

    def __repr__(self) -> str:
        return f"BundleSpec({self.namespace_dir.name}, {self.kb_version}, {self.dataset_name})"


class KnowledgeReleaseV2:
    """新 namespace 发布器；rf 由调用方注入（离线测试=mock；生产=既有有界客户端）。"""

    def __init__(self, spec: BundleSpec, rf=None):
        self.spec = spec
        self.rf = rf

    # ------------------------------------------------------------------ 文件读

    def _bundle_files(self) -> dict:
        b = self.spec.candidate_dir
        need = ("entry_manifest.json", "entries.json", "chunks.json", "entry_decisions.json", "provenance.json")
        if not b.is_dir():
            raise ReleaseRefused("CANDIDATE_DIR_MISSING", str(b))
        out = {}
        for n in need:
            p = b / n
            if not p.is_file():
                raise ReleaseRefused("CANDIDATE_FILE_MISSING", n)
            out[n] = p
        return out

    def _load(self) -> dict:
        f = self._bundle_files()
        man = json.loads(f["entry_manifest.json"].read_text(encoding="utf-8"))
        return {
            "manifest": man,
            "manifest_sha256": _sha_b(f["entry_manifest.json"].read_bytes()),
            "entries": json.loads(f["entries.json"].read_text(encoding="utf-8")),
            "chunks": json.loads(f["chunks.json"].read_text(encoding="utf-8")),
            "decisions": json.loads(f["entry_decisions.json"].read_text(encoding="utf-8")),
            "provenance": json.loads(f["provenance.json"].read_text(encoding="utf-8")),
        }

    def _read_json(self, p: Path):
        return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None

    def read_current(self):
        return self._read_json(self.spec.release_dir / "current.json")

    def read_gate(self):
        return self._read_json(self.spec.release_dir / "gate.json")

    def _journal_path(self) -> Path:
        return self.spec.release_dir / "journal.jsonl"

    def _journal(self) -> list[dict]:
        p = self._journal_path()
        if not p.is_file():
            return []
        return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]

    # ------------------------------------------------------------------ approval artifact（root 控制；非 candidate 自称）

    APPROVAL_DIR = "approvals"
    APPROVAL_AUTHORITY = "root"
    APPROVAL_REQUIRED = (
        "authority",
        "approval_id",
        "kb_version",
        "manifest_sha256",
        "entries_sha256",
        "chunks_sha256",
        "content_binding_sha256",
        "dw514_parent",
        "index_reference",
        "source_sha256_map",
    )

    def approval_path(self, manifest_sha256: str) -> Path:
        """固定受控路径：<namespace>/approvals/<kb_version>/<manifest_sha 前16>.approval.json。
        不接受用户任意 path 作为 root trust；approval 由 root 签发（本批不签发任何真实 approval）。"""
        if not HEX64_RE.fullmatch(manifest_sha256 or ""):
            raise ReleaseRefused("APPROVAL_INPUT_INVALID", "manifest_sha256 必须 64hex")
        return (
            self.spec.namespace_dir
            / self.APPROVAL_DIR
            / self.spec.kb_version
            / (manifest_sha256[:16] + ".approval.json")
        )

    def load_approval(self, d: dict) -> dict:
        """读取并逐项核验 approval artifact 与 candidate 真实字节、固定受信权威（reader.load_authority）。
        缺/错/未知 authority → ReleaseRefused（零网络）。"""
        ap = self.approval_path(d["manifest_sha256"])
        if not ap.is_file():
            raise ReleaseRefused(
                "APPROVAL_MISSING",
                f"无 root approval：{ap.relative_to(self.spec.namespace_dir)}（publish_ready/released 由 candidate 自称不构成授权）",
            )
        try:
            a = json.loads(ap.read_text(encoding="utf-8"))
        except Exception as e:
            raise ReleaseRefused("APPROVAL_CORRUPT", type(e).__name__) from None
        missing = [k for k in self.APPROVAL_REQUIRED if k not in a]
        if missing:
            raise ReleaseRefused("APPROVAL_INCOMPLETE", str(missing))
        if a.get("authority") != self.APPROVAL_AUTHORITY:
            raise ReleaseRefused("APPROVAL_AUTHORITY_UNKNOWN", str(a.get("authority")))
        if not str(a.get("approval_id", "")).startswith("root-approval-"):
            raise ReleaseRefused("APPROVAL_ID_INVALID", str(a.get("approval_id"))[:40])
        if a.get("kb_version") != self.spec.kb_version:
            raise ReleaseRefused("APPROVAL_KB_VERSION_MISMATCH", f"{a.get('kb_version')} != {self.spec.kb_version}")
        if a.get("manifest_sha256") != d["manifest_sha256"]:
            raise ReleaseRefused("APPROVAL_CONTENT_MISMATCH", "manifest_sha256")
        if a.get("entries_sha256") != _sha_text(_canon(d["entries"])) or a.get("chunks_sha256") != _sha_text(
            _canon(d["chunks"])
        ):
            raise ReleaseRefused("APPROVAL_CONTENT_MISMATCH", "entries/chunks 规范 sha")
        binding = _sha_text(_canon([{"eid": e["entry_id"], "csha": e["content_sha256"]} for e in d["entries"]]))
        if a.get("content_binding_sha256") != binding:
            raise ReleaseRefused("APPROVAL_CONTENT_MISMATCH", "content_binding_sha256")
        # 固定受信权威（与 reader 同链）：DW 与 index tuple 逐项 == authority；candidate 自称也不得与之矛盾
        from commerce_knowledge_v2 import PIN_DW_KEYS, PIN_INDEX_KEYS, load_authority

        auth = load_authority(self.spec.repo)
        cand_dw = d["provenance"].get("dw514_parent") or {}
        cand_ix = d["manifest"].get("index_reference") or d["provenance"].get("index800_reference") or {}
        for k in PIN_DW_KEYS:
            if (a["dw514_parent"] or {}).get(k) != auth["dw"][k]:
                raise ReleaseRefused(
                    "APPROVAL_DW_MISMATCH", f"{k}: approval={str((a['dw514_parent'] or {}).get(k))[:40]}"
                )
            if cand_dw.get(k) not in (None, auth["dw"][k]):
                raise ReleaseRefused("CANDIDATE_DW_MISMATCH", k)
        for k in PIN_INDEX_KEYS:
            if (a["index_reference"] or {}).get(k) != auth["index"][k]:
                raise ReleaseRefused(
                    "APPROVAL_INDEX_MISMATCH", f"{k}: approval={str((a['index_reference'] or {}).get(k))[:24]}"
                )
            if cand_ix.get(k) not in (None, auth["index"][k]):
                raise ReleaseRefused("CANDIDATE_INDEX_MISMATCH", k)
        # source 权威：approval 记录的 source_sha256_map 必须 ⊆ MC-07C 已签集且字节相符（不接受未知 authority）
        signed = (d["provenance"].get("mc07c") or {}).get("source_sha256_map") or {}
        for path, sha in (a.get("source_sha256_map") or {}).items():
            if signed.get(path) != sha:
                raise ReleaseRefused("APPROVAL_SOURCE_UNKNOWN", path)
        a["_verified_against_authority"] = True
        return a

    # ------------------------------------------------------------------ preflight（零网络）

    def preflight(self) -> dict:
        """零 HTTP：校验 source 字节 + 全部条目/body/metadata + 旧 28 去向 + dataset/name/index 绑定 + **root approval**。
        任一不符 → ReleaseRefused。当前 49 draft 因 publish_ready=false 且 11 条待再生成 → DRAFT_NOT_PUBLISH_READY；
        即便 candidate 自称 publish_ready=true，缺 root approval 仍拒绝（不是自己改 flag + 重算 sha 就能发布）。"""
        d = self._load()
        man, entries, decisions = d["manifest"], d["entries"], d["decisions"]
        if man.get("kb_version") != self.spec.kb_version:
            raise ReleaseRefused("KB_VERSION_MISMATCH", f"{man.get('kb_version')} != {self.spec.kb_version}")
        # draft 事实优先于一切：publish_ready/released 不为 true 或仍有未解决去向 → 明确 DRAFT_NOT_PUBLISH_READY（零网络）
        pending = [
            r["old_entry_id"]
            for r in decisions.get("old_entries", [])
            if r.get("decision") == "REGENERATE_PENDING_IN_LATER_BATCH"
        ]
        if pending:
            raise ReleaseRefused(
                "DRAFT_NOT_PUBLISH_READY", f"{len(pending)} 条旧 schema/method 未解决去向（REGENERATE_PENDING）"
            )
        # draft/发布态事实：candidate 必须离线内容可送审（publish_ready=true）但**尚未发布**（released 必须为 false/缺省）。
        # 真正的 released=true 只在 publish 的 promoted manifest/current/gate 最后写入；candidate 自称 released=true 一律拒。
        if man.get("publish_ready") is not True:
            raise ReleaseRefused(
                "DRAFT_NOT_PUBLISH_READY", "manifest publish_ready 不为 true；须经独立审核通过的完整 candidate"
            )
        if man.get("released") not in (False, None):
            raise ReleaseRefused(
                "CANDIDATE_ALREADY_RELEASED",
                "candidate.released 必须为 false（未发布）；released=true 只能由 publish 的 promoted/current/gate 写入",
            )
        approval = self.load_approval(d)  # 独立 root 授权链（非 candidate 自称）
        if man.get("manifest_version") != MANIFEST_VERSION_PREFIX + "manifest-v1":
            raise ReleaseRefused("MANIFEST_VERSION_INVALID", str(man.get("manifest_version")))
        prov = d["provenance"]
        scope = prov.get("scope") or {}
        scope_path = REPO / scope.get("path", "")
        if not scope_path.is_file() or _sha_b(scope_path.read_bytes()) != scope.get("sha256"):
            raise ReleaseRefused("SOURCE_AUTHORITY_DRIFT", "scope 文件缺失或 sha 漂移")
        mc = prov.get("mc07c") or {}
        reg = REPO / mc.get("registry_path", "")
        if not reg.is_file() or _sha_b(reg.read_bytes()) != mc.get("registry_sha256"):
            raise ReleaseRefused("SOURCE_AUTHORITY_DRIFT", "registry20 字节漂移")
        for path, sha in (mc.get("source_sha256_map") or {}).items():
            p = REPO / path
            if not p.is_file() or _sha_b(p.read_bytes()) != sha:
                raise ReleaseRefused("SOURCE_AUTHORITY_DRIFT", path)
        if man.get("entries_sha256") != _sha_text(_canon(entries)) or man.get("chunks_sha256") != _sha_text(
            _canon(d["chunks"])
        ):
            raise ReleaseRefused("BUNDLE_CONTENT_SHA_MISMATCH", "entries/chunks 规范 sha != manifest")
        ids = [e.get("entry_id") for e in entries]
        if len(ids) != len(set(ids)):
            raise ReleaseRefused("DUPLICATE_ENTRY_ID", "")
        for e in entries:
            if e.get("ktype") not in KTYPES or not HEX64_RE.fullmatch(str(e.get("content_sha256", ""))):
                raise ReleaseRefused("ENTRY_SHAPE_INVALID", str(e.get("entry_id")))
            if _sha_text(e.get("body")) != e["content_sha256"]:
                raise ReleaseRefused("BODY_SHA_MISMATCH", e["entry_id"])
        cb = {c.get("entry_id"): c for c in d["chunks"]}
        for e in entries:
            c = cb.get(e["entry_id"])
            first, _, body = ((c or {}).get("content") or "").partition("\n")
            h = parse_header(first, self.spec.header_tag)
            if (
                c is None
                or h is None
                or h.get("entry_id") != e["entry_id"]
                or h.get("kb_version") != self.spec.kb_version
                or h.get("content_sha256") != e["content_sha256"]
                or h.get("ktype") != e["ktype"]
                or _sha_text(body) != e["content_sha256"]
            ):
                raise ReleaseRefused("CHUNK_VERIFY_FAILED", e["entry_id"])
        legacy_only = [
            r["old_entry_id"] for r in decisions.get("old_entries", []) if r.get("decision") == "LEGACY_ONLY_STAY_OLD"
        ]
        # dataset 语义（KB514B root followup）：candidate 只绑定**唯一 dataset_name**；真实 dataset_id 是 publish 时 ensure_dataset 的输出。
        # candidate.dataset_id 必须为 None/省略（不得发明 UUID/placeholder 当真实 ID）；若 candidate 明确提供 ID，publish 须在
        # 任何 doc/chunk 写入前把它与真实 ensure_dataset 结果核对，不符即拒。同名既有 dataset 按公开 API 回读复用。
        if man.get("dataset_name") != self.spec.dataset_name:
            raise ReleaseRefused(
                "DATASET_BINDING_INCOMPLETE", f"manifest dataset_name 必须 == 唯一 spec 名 {self.spec.dataset_name}"
            )
        claimed = man.get("dataset_id")
        if claimed not in (None, "") and not isinstance(claimed, str):
            raise ReleaseRefused("DATASET_BINDING_INCOMPLETE", "candidate.dataset_id 必须为 None 或字符串")
        if isinstance(claimed, str) and claimed.lower() in (
            "pending-until-publish",
            "pending",
            "placeholder",
            "unknown",
        ):
            raise ReleaseRefused(
                "DATASET_ID_PLACEHOLDER", "candidate.dataset_id 不得用 placeholder 冒充真实 ID；应为 None"
            )
        idx = man.get("index_reference") or {}
        for k in ("index_version", "corpus_version", "dataset_id"):
            if not idx.get(k):
                raise ReleaseRefused("INDEX_REFERENCE_INCOMPLETE", k)
        return {
            "ok": True,
            "kb_version": self.spec.kb_version,
            "dataset_name": self.spec.dataset_name,
            "entry_count": len(entries),
            "manifest_sha256": d["manifest_sha256"],
            "legacy_only_kept": len(legacy_only),
            "pending_regen": 0,
            "publish_ready": True,
            "approval_id": approval["approval_id"],
            "approval_path": str(self.approval_path(d["manifest_sha256"]).relative_to(self.spec.namespace_dir)),
            "authority": {"dw514_parent": approval["dw514_parent"], "index_reference": approval["index_reference"]},
        }

    # ------------------------------------------------------------------ 远端（注入 rf）

    def _rf(self):
        if self.rf is None:
            self.rf = legacy.make_client()  # 真实有界客户端；仅显式发布时构造
        return self.rf

    def _assert_scope_dataset(self, dataset_id: str, datasets: list[dict]) -> None:
        """只允许操作本版本专属 dataset（唯一名）；scope 外 dataset 拒绝。"""
        hits = [x for x in datasets if x["id"] == dataset_id]
        if len(hits) != 1 or hits[0]["name"] != self.spec.dataset_name:
            raise ReleaseRefused(
                "DATASET_OUT_OF_SCOPE", f"id={dataset_id[:8]}… name={hits[0]['name'] if hits else None}"
            )

    def _assert_old_unchanged(self, before: list[dict], after: list[dict]) -> None:
        """旧 28 篇 KB 与 800 评论 index 的公开计数必须与发布前一致（只核对，绝不写）。"""
        b = {x["id"]: x for x in before}
        for a in after:
            o = b.get(a["id"])
            if (
                o is None
                or a["name"] != o["name"]
                or a["document_count"] != o["document_count"]
                or a["chunk_count"] != o["chunk_count"]
            ):
                if a["name"] != self.spec.dataset_name:
                    raise ReleaseRefused("OLD_KB_OR_INDEX_DRIFT", f"id={a['id'][:8]}…")

    def _classify_mine(self, chunks: list[dict], entry: dict) -> tuple[list, list]:
        good, foreign = [], []
        for ch in chunks:
            content = ch.get("content") if isinstance(ch, dict) else getattr(ch, "content", "")
            cid = ch.get("id") if isinstance(ch, dict) else getattr(ch, "id", None)
            first, _, body = (content or "").partition("\n")
            h = parse_header(first, self.spec.header_tag)
            mine = (
                h is not None
                and h.get("entry_id") == entry["entry_id"]
                and h.get("ktype") == entry["ktype"]
                and h.get("kb_version") == self.spec.kb_version
                and h.get("content_sha256") == entry["content_sha256"]
                and _sha_text(body) == entry["content_sha256"]
            )
            (good if mine else foreign).append(
                {"id": cid, "content": content, "kb_version": (h or {}).get("kb_version")}
            )
        return good, foreign

    def _ensure_chunk_v2(self, rf, dataset_id: str, doc_id: str, entry: dict, stats: dict) -> str:
        """本版本 reconcile：恰一 mine → 复用；0/0 → 创建；任何 foreign（旧/跨版本）→ 拒绝，不删除。"""
        chunks = legacy.list_chunks(rf, dataset_id, doc_id)
        good, foreign = self._classify_mine(chunks, entry)
        if foreign:
            raise ReleaseRefused(
                "FOREIGN_CHUNK_IN_DOC",
                f"entry={entry['entry_id']} foreign={len(foreign)}（旧/跨版本 chunk：拒绝，不删除）",
            )
        if len(good) == 1:
            return good[0]["id"]
        if len(good) > 1:
            raise ReleaseRefused("CHUNK_DUP", f"entry={entry['entry_id']} good={len(good)}")
        content = chunk_content(entry, self.spec.kb_version, self.spec.header_tag)
        try:
            res = rf.post(
                f"/datasets/{dataset_id}/documents/{doc_id}/chunks",
                json={"content": content, "important_keywords": ["commerce_kb_514", entry["ktype"]]},
            )
            body = res.json() if hasattr(res, "json") else {}
        except Exception as e:  # 未知 outcome → 只读回查，不盲重放
            code = getattr(e, "code", type(e).__name__)
            good2, foreign2 = self._classify_mine(legacy.list_chunks(rf, dataset_id, doc_id), entry)
            if len(good2) == 1 and not foreign2:
                stats["committed_unconfirmed_resolved"] = stats.get("committed_unconfirmed_resolved", 0) + 1
                return good2[0]["id"]
            raise ReleaseRefused(
                "CHUNK_ADD_UNKNOWN_OUTCOME", f"{code} 回读 good={len(good2)} foreign={len(foreign2)}"
            ) from None
        if body.get("code") != 0:
            raise ReleaseRefused("CHUNK_ADD_FAILED", f"code={body.get('code')} entry={entry['entry_id']}")
        stats["chunks_added"] = stats.get("chunks_added", 0) + 1
        good4, foreign4 = self._classify_mine(legacy.list_chunks(rf, dataset_id, doc_id), entry)
        if len(good4) == 1 and not foreign4:
            return good4[0]["id"]
        raise ReleaseRefused("CHUNK_ADD_READBACK_MISMATCH", f"good={len(good4)} foreign={len(foreign4)}")

    # ------------------------------------------------------------------ 发布

    def publish(self, *, allow_create: bool = True, crash_after: str | None = None) -> dict:
        """preflight（零网络）→ 远端 ensure（staging+journal）→ 原子激活。crash_after 仅测试注入（模拟中断）。"""
        pre = self.preflight()  # 当前 49 draft 在此拒绝（零 HTTP）
        rf = self._rf()
        before = legacy.list_datasets_public(rf)
        self._assert_old_unchanged(before, before)  # 基线自检
        cur = self.read_current()
        if not allow_create:
            names = {x["name"] for x in before}
            if self.spec.dataset_name not in names:
                raise ReleaseRefused("CREATE_NOT_ALLOWED", self.spec.dataset_name)
        dataset_id = legacy.ensure_dataset(rf, self.spec.dataset_name)  # 真实 ID 的唯一来源（新建或同名回读复用）
        self._assert_scope_dataset(dataset_id, legacy.list_datasets_public(rf))
        d = self._load()
        claimed = d["manifest"].get("dataset_id")
        if (
            claimed not in (None, "") and claimed != dataset_id
        ):  # candidate 声称的真实 ID 与 ensure_dataset 结果不符 → 任何 doc/chunk 写入前拒
            raise ReleaseRefused(
                "CANDIDATE_DATASET_ID_MISMATCH",
                f"candidate.dataset_id={str(claimed)[:12]}… != ensure_dataset={dataset_id[:12]}…（在 doc/chunk 写入前拒绝）",
            )
        entries, man = d["entries"], d["manifest"]
        binding = _sha_text(_canon([{"eid": e["entry_id"], "csha": e["content_sha256"]} for e in entries]))
        # 幂等：current released ∧ gate open ∧ 同内容绑定 + 同 kb_version → already_current。
        # 若 current 已写但 gate 仍 closed（激活中途崩溃）→ 不算完成：走恢复路径（续跑 remote 后重做激活，gate 才 open）。
        gate_now = self.read_gate() or {}
        if (
            cur
            and cur.get("state") == "released"
            and gate_now.get("state") == "open"
            and gate_now.get("release_seq") == cur.get("release_seq")
            and cur.get("content_binding_sha256") == binding
            and cur.get("kb_version") == self.spec.kb_version
        ):
            return {
                "status": "already_current",
                "release_seq": cur["release_seq"],
                "kb_version": self.spec.kb_version,
                "remote_mutations": 0,
            }
        prev_seq = (cur or {}).get("release_seq", 0)
        if (
            cur
            and cur.get("state") == "released"
            and gate_now.get("state") != "open"
            and cur.get("content_binding_sha256") == binding
        ):
            prev_seq = cur["release_seq"] - 1  # 同内容未完成激活：复用原 seq（不跳号）
        seq = prev_seq + 1
        stg = self.spec.staging_dir
        stg.mkdir(parents=True, exist_ok=True)
        stats = {"chunks_added": 0, "docs_created": 0, "committed_unconfirmed_resolved": 0}
        state_p = stg / "state.json"
        state = self._read_json(state_p) or {"seq": seq, "bindings": {}, "done": []}
        if state.get("seq") != seq:
            state = {"seq": seq, "bindings": {}, "done": []}
        jpath = self._journal_path()

        def journal(rec):
            jpath.parent.mkdir(parents=True, exist_ok=True)
            with jpath.open("a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")

        journal(
            {
                "seq": seq,
                "action": "publish_start",
                "at": _now(),
                "kb_version": self.spec.kb_version,
                "dataset_id": dataset_id,
            }
        )
        if crash_after == "start":
            raise ReleaseRefused("CRASH_INJECTED", "start")
        docs_before = {x["id"] for x in legacy.list_documents(rf, dataset_id)}
        for e in entries:
            eid = e["entry_id"]
            if eid in state["done"]:
                continue  # 续跑：已确证对象复用，不重复写
            # doc 名内容寻址：同 entry 内容变化 → 新 doc；旧内容 doc 原样保留（不删除、不混放，避免 foreign 误判）
            doc_name = f"kb514_{eid.replace(':', '__')}_{e['content_sha256'][:12]}.md"
            doc_id = legacy.ensure_doc(
                rf,
                dataset_id,
                doc_name,
                chunk_content(e, self.spec.kb_version, self.spec.header_tag).encode("utf-8"),
                stats,
            )
            chunk_id = self._ensure_chunk_v2(rf, dataset_id, doc_id, e, stats)
            state["bindings"][eid] = {
                "doc_id": doc_id,
                "doc_name": doc_name,
                "chunk_id": chunk_id,
                "content_sha256": e["content_sha256"],
                "ktype": e["ktype"],
            }
            state["done"].append(eid)
            legacy.atomic_write_json(state_p, state)  # 每条目落盘（崩溃后新实例可续）
            if crash_after == "entry":
                raise ReleaseRefused("CRASH_INJECTED", "after entry " + eid)
        stats["docs_created"] = sum(1 for b in state["bindings"].values() if b["doc_id"] not in docs_before)
        after = legacy.list_datasets_public(rf)
        self._assert_old_unchanged(before, after)
        journal(
            {
                "seq": seq,
                "action": "remote_done",
                "at": _now(),
                "kb_version": self.spec.kb_version,
                "dataset_id": dataset_id,
                "stats": stats,
            }
        )
        if crash_after == "remote_done":
            raise ReleaseRefused("CRASH_INJECTED", "remote_done")
        # 原子激活：gate closed → 写入提升后的不可变 released bundle → current → gate open（均绑定 seq）；任一崩溃 gate 不 open
        now = _now()
        legacy.atomic_write_json(
            self.spec.release_dir / "gate.json",
            {"gate_version": GATE_VERSION, "state": "closed", "release_seq": seq, "reason": "publishing", "at": now},
        )
        if crash_after == "gate_closed":
            raise ReleaseRefused("CRASH_INJECTED", "gate_closed")
        # 提升后的 manifest：publish_ready=true/released=true + dataset 绑定（只在真实发布时写；candidate/draft 原件不动）
        man = dict(man)
        man.update(
            dataset_id=dataset_id,
            dataset_name=self.spec.dataset_name,
            publish_ready=True,
            released=True,
            promoted_from="candidate",
            promoted_at=now,
            index_reference=dict(man.get("index_reference") or {}),
            release_seq=seq,
            dw514_parent=dict(pre["authority"]["dw514_parent"]),  # 权威 DW tuple（approval 已核）→ reader 逐项对照
            approval_id=pre["approval_id"],
        )
        man["index_reference"] = dict(pre["authority"]["index_reference"])  # 权威 index tuple（覆盖 candidate 自称）
        rel_dir = self.spec.bundle_dir  # bundles/<kb_version>/ —— reader 读此位置
        rel_dir.mkdir(parents=True, exist_ok=True)
        legacy.atomic_write_json(rel_dir / "entries.json", entries)
        legacy.atomic_write_json(rel_dir / "chunks.json", d["chunks"])
        legacy.atomic_write_json(rel_dir / "entry_manifest.json", man)
        man_file_sha = _sha_b((rel_dir / "entry_manifest.json").read_bytes())
        # 不可变历史副本（按 seq+sha 寻址）：rollback 只回指这些已验证字节；后续 release 不覆盖
        hist_dir = rel_dir / "releases"
        hist_dir.mkdir(parents=True, exist_ok=True)
        hist_prefix = "%04d__%s" % (seq, man_file_sha[:8])
        (hist_dir / (hist_prefix + ".entry_manifest.json")).write_bytes((rel_dir / "entry_manifest.json").read_bytes())
        (hist_dir / (hist_prefix + ".entries.json")).write_bytes((rel_dir / "entries.json").read_bytes())
        (hist_dir / (hist_prefix + ".chunks.json")).write_bytes((rel_dir / "chunks.json").read_bytes())
        pointer = {
            "pointer_version": self.spec.pointer_version,
            "release_seq": seq,
            "kind": "commerce_kb_514_knowledge",
            "kb_version": self.spec.kb_version,
            "manifest_version": man["manifest_version"],
            "manifest_sha256": man_file_sha,
            "manifest_path": "bundles/%s/entry_manifest.json" % self.spec.kb_version,
            "history_manifest_path": "bundles/%s/releases/%s.entry_manifest.json" % (self.spec.kb_version, hist_prefix),
            "dataset_id": dataset_id,
            "dataset_name": self.spec.dataset_name,
            "dw514_parent": dict(pre["authority"]["dw514_parent"]),
            "approval_id": pre["approval_id"],
            "content_binding_sha256": binding,
            "entry_count": len(entries),
            "bindings": state["bindings"],
            "index_reference": man["index_reference"],
            "state": "released",
            "gate": "open",
            "published_at": now,
            "journal": "journal.jsonl",
            "mechanism_drill": False,
        }
        legacy.atomic_write_json(self.spec.release_dir / "current.json", pointer)
        if crash_after == "current":
            raise ReleaseRefused("CRASH_INJECTED", "current")
        legacy.atomic_write_json(
            self.spec.release_dir / "gate.json",
            {
                "gate_version": GATE_VERSION,
                "state": "open",
                "release_seq": seq,
                "bound_manifest_sha256": man_file_sha,
                "reason": "publish",
                "at": now,
            },
        )
        journal(
            {
                "seq": seq,
                "action": "activated",
                "at": now,
                "kb_version": self.spec.kb_version,
                "manifest_sha256": man_file_sha,
                "content_binding_sha256": binding,
                "dataset_id": dataset_id,
                "manifest_path": pointer["history_manifest_path"],
                "bindings": state["bindings"],
                "stats": stats,
            }
        )
        return {
            "status": "published",
            "release_seq": seq,
            "kb_version": self.spec.kb_version,
            "dataset_id": dataset_id,
            "stats": stats,
            "entry_count": len(entries),
            "content_binding_sha256": binding,
            "manifest_sha256": man_file_sha,
        }

    # ------------------------------------------------------------------ 状态 / 回滚 / 冒烟

    def status(self) -> dict:
        d = None
        try:
            d = self._load()
        except ReleaseRefused:
            pass
        return {
            "namespace_dir": str(self.spec.namespace_dir),
            "kb_version": self.spec.kb_version,
            "dataset_name": self.spec.dataset_name,
            "current": self.read_current(),
            "gate": self.read_gate(),
            "bundle": (
                {
                    "manifest_sha256": d["manifest_sha256"],
                    "entry_count": len(d["entries"]),
                    "publish_ready": d["manifest"].get("publish_ready"),
                    "released": d["manifest"].get("released"),
                }
                if d
                else None
            ),
            "journal_entries": len(self._journal()),
        }

    def rollback(self, *, to_release_seq: int, expected_current_seq: int) -> dict:
        """回指同 namespace 已验证不可变历史 release（journal activated 记录 + manifest 文件字节仍在）。
        expected_current_seq 防并发/ABA；不删除数据。远端零变更。"""
        for v in (to_release_seq, expected_current_seq):
            if isinstance(v, bool) or not isinstance(v, int) or v < 1:
                raise ReleaseRefused("SEQ_INVALID", repr(v))
        cur = self.read_current()
        if not cur or cur.get("state") != "released":
            raise ReleaseRefused("NOTHING_TO_ROLLBACK", "无 released current")
        if cur.get("release_seq") != expected_current_seq:
            raise ReleaseRefused(
                "ROLLBACK_CAS_FAILED", f"expected={expected_current_seq} actual={cur.get('release_seq')}"
            )
        if to_release_seq >= expected_current_seq:
            raise ReleaseRefused("ROLLBACK_TARGET_INVALID", "to_release_seq 必须 < 当前 seq")
        act = next(
            (j for j in self._journal() if j.get("seq") == to_release_seq and j.get("action") == "activated"), None
        )
        if not act:
            raise ReleaseRefused("ROLLBACK_TARGET_NOT_FOUND", f"seq={to_release_seq} 无 activated 记录")
        mp = (
            self.spec.namespace_dir / act["manifest_path"]
        ).resolve()  # 指向不可变历史副本 releases/<seq>__<sha8>…（后续 release 不覆盖）
        if not str(mp).startswith(str(self.spec.namespace_dir)):
            raise ReleaseRefused("PATH_ESCAPE", act["manifest_path"])
        if not mp.is_file() or _sha_b(mp.read_bytes()) != act["manifest_sha256"]:
            raise ReleaseRefused("ROLLBACK_TARGET_UNVERIFIED", "历史 manifest 缺失或字节漂移")
        hist_man = json.loads(mp.read_text(encoding="utf-8"))
        if hist_man.get("kb_version") != act.get("kb_version") or hist_man.get("release_seq") != to_release_seq:
            raise ReleaseRefused("ROLLBACK_TARGET_UNVERIFIED", "历史 manifest 身份与 journal 不符")
        new_seq = expected_current_seq + 1
        now = _now()
        pointer = dict(cur)
        pointer.update(
            {
                "release_seq": new_seq,
                "kb_version": act["kb_version"],
                "manifest_sha256": act["manifest_sha256"],
                "manifest_path": "bundles/%s/entry_manifest.json" % self.spec.kb_version,
                "history_manifest_path": act["manifest_path"],
                "content_binding_sha256": act["content_binding_sha256"],
                "dataset_id": act["dataset_id"],
                "dataset_name": self.spec.dataset_name,
                "bindings": dict(act.get("bindings") or cur.get("bindings") or {}),
                "index_reference": hist_man.get("index_reference") or cur.get("index_reference"),
                "state": "released",
                "gate": "open",
                "published_at": now,
                "rolled_back_from_seq": expected_current_seq,
                "mechanism_drill": False,
            }
        )
        # 回指目标成为“当前”：把不可变历史字节原样放回 reader 读取位置（entries/chunks 一并），不删除任何记录
        rel_dir = self.spec.bundle_dir
        hprefix = Path(act["manifest_path"]).name.split(".entry_manifest.json")[0]
        legacy.atomic_write_json(rel_dir / "entry_manifest.json", hist_man)
        for n in ("entries.json", "chunks.json"):
            src = rel_dir / "releases" / ("%s.%s" % (hprefix, n))
            if not src.is_file():
                raise ReleaseRefused("ROLLBACK_TARGET_UNVERIFIED", "历史 %s 缺失" % n)
            legacy.atomic_write_json(rel_dir / n, json.loads(src.read_text(encoding="utf-8")))
        legacy.atomic_write_json(self.spec.release_dir / "current.json", pointer)
        legacy.atomic_write_json(
            self.spec.release_dir / "gate.json",
            {
                "gate_version": GATE_VERSION,
                "state": "open",
                "release_seq": new_seq,
                "bound_manifest_sha256": act["manifest_sha256"],
                "reason": "rollback",
                "at": now,
            },
        )
        with self._journal_path().open("a", encoding="utf-8", newline="\n") as f:
            f.write(
                json.dumps(
                    {
                        "seq": new_seq,
                        "action": "rollback",
                        "at": now,
                        "kb_version": act["kb_version"],
                        "to_release_seq": to_release_seq,
                        "manifest_sha256": act["manifest_sha256"],
                        "content_binding_sha256": act["content_binding_sha256"],
                        "remote_mutations": 0,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
        return {
            "status": "rolled_back",
            "release_seq": new_seq,
            "to_release_seq": to_release_seq,
            "remote_mutations": 0,
        }

    def smoke(self, questions) -> dict:
        """真实检索冒烟（会发 HTTP）：对每个问题调用 reader v2；失败原样保留。"""
        from commerce_knowledge_v2 import CommerceKnowledgeV2

        k = CommerceKnowledgeV2(self.spec.namespace_dir, rf=self._rf(), repo=self.spec.repo)
        out = []
        for q in questions:
            try:
                r = k.query("all", q)
                out.append({"question": q, "status": r["status"], "entries": len(r["entries"])})
            except Exception as e:
                out.append({"question": q, "status": "failed", "error": f"{type(e).__name__}:{getattr(e, 'code', '')}"})
        return {"results": out, "all_ok": all(x["status"] == "ok" for x in out)}
