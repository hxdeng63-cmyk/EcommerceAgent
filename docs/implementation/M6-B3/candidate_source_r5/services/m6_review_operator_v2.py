# -*- coding: utf-8 -*-
"""M6-B3 candidate r4 (revision9 stage-cap repair, producer actual10): services/m6_review_operator_v2.py — the ONE shared real operator (CLI + fixture tests use the same path).

所有权：M6-B3 候选源 r4（revision4 新文件；producer session-97d04c99-5270-4a8a-b1b7-a1de45995953 / actual_turn 2）。live app 不导入；本阶段**绝不**调用任何真实
DB/RF/profile 写——生产适配器只在（a）锚定 permit 批准（b）计划绑定（c）输入见证（d）动作允许 全部通过之后**懒构造**；当前 root anchor registries=null
→ 任何真实调用在适配器构造之前即拒绝（registry_not_anchored）。

同一路径（root 静态缺口修复）：
  * 生产 CLI（m6_execute_cli）在有效许可下**真实分派**到本 operator（不再无条件 actual_execution_not_authorized；不再有只 load 的 run_fixture）；
  * 正向 fixture 测试把 fake admin/writer/reader/RF/profile/receipt 适配器注入**同一个** Operator 类与同一组入口（provision / load / index / release /
    spot_check）；fixture 只替换最底层 IO，不替换编排/校验代码。
编排：
  provision  permit(initialize) → preflight（条件化：库不存在不 SHOW TABLES；外来对象/查询失败受控拒绝）→ create db/2 tables/2 users（一条 SQL 一动作；IDENTIFIED BY %s）
             → SHOW GRANTS 官方聚合形状精确核 → 每次 profile 写前即时重核 permit（reader 写后期满 → 拒绝 writer，记录脱敏 partial outcome）→ owned receipt（待 root 采纳）
  load       permit(probe|load_text) → build_load_plan（精确 keys；probe = batch0 确定性 <=3 子集）→ apply_load（reader 预读幂等恢复 → 只插缺失 →
             reader 逐批回读精确 keys/计数/去重/版本/textSHA/源/父/批）→ 持久 receipt
  index      permit(create_dataset/upload/parse/load_index_map) → dataset 预检（同名无 owned receipt = 外来 → 拒绝）→ create_dataset（SDK ParserConfig）
             → upload（每次 RPC 前 gate）→ async_parse（每次 RPC 前 gate）→ 轮询（只读；过期后仍可记录）→ 一评一 chunk 枚举证明 → 批子集/累计唯一 ID
             → index map（幂等 + reader 回读）→ 持久 receipt
  release     receipts（R7-F1：覆盖按**身份**判定——完整 verified full-stage index_map_loaded 回执集合：status/count==distinct==n_rows==len(keys)/keys==全部计划 keys/
              batches==全部计划批次/同 dataset·CV·IV·plan；probe 与 partial 回执不计数；重复 full 回执必须一致，否则 coverage_conflict；绝不 sum 全部尝试）
              → release_payload（实际 dataset/doc/chunk ID + metadata/source binding + parent/CV/IV）→ release registry authority（锚定；tuple 绑定
              payload 摘要；真实时钟 expiry）→ binding/manifest/pointer → full64 版本目录（独占 staging → 原子 rename；不可覆盖）→ 读者侧重放校验
  spot_check 确定性抽样（>=2% 且 >=40 → 42687 时 854）：chunk 回执 content/header/body sha == 计划条目；隐私残留重扫（注入）；映射行 == 回执
每个 mutation 前都用**真实时钟**重核 permit（MutationGate；fixture 可注入时钟，生产 CLI 不暴露）。
"""
from __future__ import annotations

import hashlib
import importlib
import importlib.util as _ilu
import json
import os
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

OPERATOR_RULE = "m6-operator-v4"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
_SVC = Path(__file__).resolve().parent


def _load_sibling(name: str, filename: str):
    spec = _ilu.spec_from_file_location(name, str(_SVC / filename))
    mod = _ilu.module_from_spec(spec)
    if spec.name not in sys.modules:
        sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


AUTH = _load_sibling("m6_op_authority_v2", "m6_authority_v2.py")
META = _load_sibling("m6_op_metadata_v2", "m6_review_metadata_v2.py")
EXEC = _load_sibling("m6_op_execution_v2", "m6_review_execution_v2.py")
PROV = _load_sibling("m6_op_provisioning_v2", "m6_review_provisioning_v2.py")
REL = _load_sibling("m6_op_m4_release", "m4_release.py")
CANONICAL = AUTH.CANONICAL
ACTIONS = CANONICAL["actions"]


class OperatorRefused(Exception):
    def __init__(self, code: str, detail: str = "", context: dict | None = None):
        super().__init__(f"{code}: {detail}"[:400])
        self.code, self.detail, self.context = code, str(detail)[:240], context or {}


def _refuse(e: Exception, *, where: str) -> OperatorRefused:
    """任何模块实例的受控异常 → OperatorRefused（码透传；不泄露其它异常细节）。"""
    code = getattr(e, "code", None)
    if code is None:
        return OperatorRefused("operator_error", f"{where}:{type(e).__name__}")
    return OperatorRefused(str(code), getattr(e, "detail", ""), getattr(e, "context", None) or {"where": where})


def _hex64(v) -> bool:
    return isinstance(v, str) and bool(HEX64.match(v))


def _allowlist_digest(entries) -> str:
    """(source25) canonical digest of an origin-receipt allowlist: [{name, file_sha256}] sorted by (name, file_sha256) — ONE definition used by the
    writer (`_verify_owned_three_resume`) and the reader (`_effective_allowlist`); dicts are never compared directly."""
    return EXEC.digest(sorted(({"name": e["name"], "file_sha256": e["file_sha256"]} for e in entries), key=lambda e: (e["name"], e["file_sha256"])))


# ======================================================================================
# 适配器面（生产 = 懒构造真实适配器；fixture = 内存 fake；operator 只依赖此协议）
# ======================================================================================
@dataclass
class Adapters:
    label: str = "fixture"                                           # "production" | "fixture"
    admin_exec: object = None                                         # (sql, args) -> list[dict]     provisioning only
    writer_exec: object = None                                        # (sql, rows) -> int              executemany (%s)
    reader_exec: object = None                                        # (sql, args) -> list[dict]       dictionary rows
    rf: object = None                                                 # RfPort-compatible object
    profile_store: object = None                                      # write_exclusive(kind, bytes) / read(kind) / exists(kind)
    receipt_store: object = None                                      # append(name, obj) / list(name)
    publish_version: object = None                                    # (release_root, kind, full_version, files) -> dict
    bind_profile_executors: object = None                             # (approved creation SHA) -> (writer_exec, reader_exec) for one operation
    preflight_profiles: object = None                                 # validate both current-plan profiles without connecting
    clock: object = field(default_factory=lambda: (lambda: datetime.now(timezone.utc)))
    sleep: object = field(default_factory=lambda: time.sleep)
    monotonic: object = field(default_factory=lambda: time.monotonic)
    privacy_rescan: object = None                                     # (sanitized_text) -> int residual findings
    counts: dict = field(default_factory=dict)                        # 生产适配器的真实调用计数（admin/writer/reader/rf）；CLI 如实输出

    def require(self, *names: str) -> None:
        missing = [n for n in names if getattr(self, n, None) is None]
        if missing:
            raise OperatorRefused("adapter_missing", f"{self.label}: {','.join(missing)}")

    def bump(self, name: str) -> None:
        self.counts[name] = int(self.counts.get(name, 0)) + 1

    def metadata_executors(self, creation_plan_sha256: str | None):
        if creation_plan_sha256 is not None and self.bind_profile_executors is not None:
            return self.bind_profile_executors(creation_plan_sha256)
        return self.writer_exec, self.reader_exec


class RfPort:
    """生产 RF 端口：包装既有有界 RAGFlow 客户端（ragflow_sdk 0.26 真实属性/方法形状）。fixture FakeRfPort 继承本类并替换数据面。"""

    def __init__(self, rf):
        self.rf = rf

    # ---- data plane (overridden by fakes) ----
    def list_datasets(self, *, page: int, page_size: int):
        try:
            return self.rf.list_datasets(page=page, page_size=page_size)
        except OperatorRefused:
            raise
        except Exception as e:  # noqa: BLE001 — (revision15) malformed/non-JSON server responses or SDK-level failures at the dataset boundary fail CLOSED
            code = getattr(e, "code", None)
            if isinstance(code, str) and code and code.replace("_", "").isalnum():
                raise OperatorRefused(code, type(e).__name__) from None
            raise OperatorRefused("rf_response_malformed", f"datasets:{type(e).__name__}") from None

    # (revision15, ROOT-R14 RF create contract) running server VERSION v1.0.0-484-g70ed4c95d: the create handler accepts ONLY
    # {name, embedding_model, parser_config, language, permission, parser_id, pipeline_id, pipeline_version_id, parse_type} and REQUIRES parse_type
    # (BuiltIn = 1) + a registry-resolvable parser_id. The installed SDK 0.26 create_dataset sends avatar/description/chunk_method (rejected as
    # extra inputs) and omits parse_type/parser_id. We therefore send the validated allowlisted payload through the EXISTING instance bounded
    # transport (self.rf.post — the same transport the SDK uses) and build the real SDK DataSet shape from the response. No SDK/HTTP/live
    # patch, no endpoint discovery, no fallback, no retry. Server refusals surface as a controlled code + numeric operation code only.
    RF_CREATE_ALLOWLIST = ("name", "embedding_model", "parser_config", "language", "permission", "parser_id", "pipeline_id", "pipeline_version_id", "parse_type")
    RF_PARSE_TYPE_BUILTIN = 1
    RF_PARSER_ALIASES = {"naive": "general"}                                  # upstream builtin registry: legacy alias -> canonical builtin id (no semantics switch)

    def create_dataset(self, *, name: str, embedding_model: str, chunk_method: str, permission: str, parser_config: dict, wire_contract: dict | None = None):
        """parser_config MUST already be component-scoped (EXEC.scoped_parser_config); flat keys are silently DROPPED by the running server."""
        from ragflow_sdk.modules.dataset import DataSet
        wc = wire_contract or {}
        parser_id = wc.get("parser_id") or self.RF_PARSER_ALIASES.get(chunk_method, chunk_method)
        for k in (parser_config or {}):
            if ":" not in k:
                raise OperatorRefused("rf_create_payload_invalid", f"unscoped parser_config key refused: {k}")   # never send a key the server would drop
        payload = {"name": name, "embedding_model": embedding_model, "permission": permission, "parser_config": dict(parser_config),
                   "parse_type": wc.get("parse_type", self.RF_PARSE_TYPE_BUILTIN), "parser_id": parser_id}
        if wc.get("language"): payload["language"] = wc["language"]
        extra = sorted(set(payload) - set(self.RF_CREATE_ALLOWLIST))
        if extra:
            raise OperatorRefused("rf_create_payload_invalid", f"non-allowlisted fields: {extra}")
        if not isinstance(payload["parse_type"], int) or payload["parse_type"] != 1 or not isinstance(parser_id, str) or not parser_id:
            raise OperatorRefused("rf_create_payload_invalid", "parse_type must be BuiltIn=1 with a parser_id")
        res = self.rf.post("/datasets", payload)                           # existing instance bounded transport (per-request timeout)
        try:
            body = res.json()
        except Exception:  # noqa: BLE001 — malformed response: fail closed, never surface the body
            raise OperatorRefused("rf_create_response_malformed", type(res).__name__) from None
        if not isinstance(body, dict):
            raise OperatorRefused("rf_create_response_malformed", type(body).__name__)
        code = body.get("code")
        if type(code) is not int:                                           # (revision17) exact int only (bool excluded); never interpolate a raw server value
            raise OperatorRefused("rf_create_code_invalid", type(code).__name__)
        data = body.get("data")
        if code != 0 or not isinstance(data, dict) or not data.get("id"):
            raise OperatorRefused("rf_create_refused", f"operation_code={code}")   # numeric server code only; never the message/body/auth
        return DataSet(self.rf, data)                                       # real installed SDK object shape (DataSet mutates its input dict: the body is a fresh JSON value)

    def dataset(self, dataset_id: str):
        from ragflow_sdk.modules.dataset import DataSet
        return DataSet(self.rf, {"id": str(dataset_id)})

    def dataset_config(self, dataset_id: str) -> dict:
        """(revision16) read back the server-APPLIED dataset parser_config via the existing bounded transport (GET /datasets?id=). Returns the raw
        dataset object (dict); the operator verifies the critical settings against the plan's expected readback BEFORE upload/parse."""
        res = self.rf.get("/datasets", {"id": str(dataset_id), "page": 1, "page_size": 1})
        try:
            body = res.json()
        except Exception:  # noqa: BLE001
            raise OperatorRefused("rf_readback_malformed", type(res).__name__) from None
        # (revision17, ROOT-R16 readback decoder safety) NEVER interpolate raw server values: guard the top-level shape, accept only an exact int
        # operation code (bool excluded), and require data to be a list holding EXACTLY ONE entry whose id is the requested identity — foreign,
        # extra or malformed entries are refused, never filtered into success. No extra GET / fallback / retry.
        if not isinstance(body, dict):
            raise OperatorRefused("rf_readback_malformed", type(body).__name__)
        code = body.get("code")
        if type(code) is not int:                                   # exact int only: bool is a subclass of int and is excluded explicitly
            raise OperatorRefused("rf_readback_code_invalid", type(code).__name__)
        data = body.get("data")
        if code != 0:
            raise OperatorRefused("rf_readback_refused", f"operation_code={code}")   # safe numeric operation code only
        if not isinstance(data, list):
            raise OperatorRefused("rf_readback_malformed", type(data).__name__)
        entries = [d for d in data if isinstance(d, dict)]
        if len(data) != 1 or len(entries) != 1:
            raise OperatorRefused("rf_readback_target_mismatch", f"n_entries={len(data)}")
        got_id = entries[0].get("id")
        if not isinstance(got_id, (str, int)) or isinstance(got_id, bool) or str(got_id) != str(dataset_id):
            raise OperatorRefused("rf_readback_target_mismatch", "id")
        return entries[0]

    def upload(self, ds, items: list):
        return ds.upload_documents(items)                                      # [{display_name, blob}] -> [Document(id, name, …)]

    def list_documents(self, ds, *, page: int, page_size: int):
        return ds.list_documents(page=page, page_size=page_size)               # list-only（无 total）

    def async_parse(self, ds, ids: list):
        return ds.async_parse_documents(ids)

    def list_chunks(self, doc, *, page: int, page_size: int):
        return doc.list_chunks(page=page, page_size=page_size)

    # ---- attribute shapes (SDK 0.26：Document.name 而非 display_name；Chunk.id/.content) ----
    @staticmethod
    def ds_id(ds) -> str: return str(ds.id)
    @staticmethod
    def ds_name(ds) -> str: return str(ds.name)
    @staticmethod
    def ds_embedding(ds): return getattr(ds, "embedding_model", None)
    @staticmethod
    def doc_id(d) -> str: return str(d.id)
    @staticmethod
    def doc_name(d) -> str: return str(d.name)
    @staticmethod
    def chunk_id(c) -> str: return str(c.id)
    @staticmethod
    def chunk_content(c) -> str: return str(getattr(c, "content", "") or "")


def doc_display_name(review_key: str) -> str:
    return EXEC.DOC_NAMING.replace("<review_key>", review_key)


def doc_bytes(entry: dict, record: dict) -> bytes:
    """上传内容 = header + '\\n' + sanitized_text（与 m6_corpus_v2.CHUNK_SPEC 一致）；上传前核 sha == entry.content_sha256。"""
    content = entry["header"] + "\n" + record["sanitized_text"]
    got = hashlib.sha256(content.encode("utf-8")).hexdigest()
    if got != entry["content_sha256"] or hashlib.sha256(record["sanitized_text"].encode("utf-8")).hexdigest() != entry["body_sha256"]:
        raise OperatorRefused("doc_content_mismatch", f"…{entry['review_key'][-6:]}: content/body sha differs from the batch entry")
    return content.encode("utf-8")


# ---------------------------------------------------------------- 文件 receipt 存储（生产；脱敏 JSON；原子写）
_FILE_RE = re.compile(r"^(\d{6})-([0-9a-f]{12})\.json$")
_TMP_RE = re.compile(r"^\.(\d{6})-([0-9a-f]{12})\.tmp$")
_KIND_RE = re.compile(r"[a-z_]+")


class FileReceiptStore:
    """(source30, R2 回执性能 / 可恢复失败) 每个 append 不再 glob 目录：首次触碰某类时对该目录做**一次**启动校验扫描，得到该类的下一个序号；之后只靠内存
    计数器单调推进。落盘布局 / 字节 / 12hex 正文摘要 / sorted-glob 读取顺序 / tmp→fsync→原子 replace 全部不变——旧路径、旧字节、旧 sha、旧读取顺序原样保留。
    启动校验（首次 append 某类，或 verify_restart()）发现：中断遗留的 tmp → receipt_store_temp_pending；同一序号两个文件 → receipt_store_duplicate_sequence；
    序号不是 0..n-1 → receipt_store_sequence_gap；正文 sha256 ≠ 文件名摘要（截断 / 被改写）→ receipt_store_digest_mismatch；其它文件名 → receipt_store_filename_invalid。
    任何情况下都**不**自动删除 / 改名 / 覆盖来"修复"存储——只报告，由 root 决定。
    单写入者：<root>/.writer.lock 在首次 append 时 O_EXCL 创建、close() 释放；第二个写入者 → receipt_store_locked（带持有者信息；死进程遗留的锁同样拒绝，
    须 root 显式清理后才能继续）。"""

    def __init__(self, root: Path):
        self.root = Path(root); self.calls = []; self._next: dict = {}; self._lock: Path | None = None

    def _dir(self, name: str) -> Path:
        if not _KIND_RE.fullmatch(name):
            raise OperatorRefused("receipt_name_invalid", name)
        return self.root / name

    @staticmethod
    def _digest_check(name: str, p: Path) -> None:
        m = _FILE_RE.fullmatch(p.name)
        try:
            got = hashlib.sha256(p.read_bytes()).hexdigest()[:12]
        except OSError as e:
            raise OperatorRefused("receipt_store_unreadable", f"{name}/{p.name}: {type(e).__name__}; nothing is adopted from the store") from None
        if got != m.group(2):
            raise OperatorRefused("receipt_store_digest_mismatch", f"{name}/{p.name}: body sha256 {got} != file-name digest {m.group(2)} (truncated or rewritten); nothing is adopted from the store")

    def _scan(self, name: str) -> int:
        """一次启动校验：返回该类回执条数（== 下一个序号）。只读，不修复。"""
        d = self._dir(name)
        seqs: dict = {}; tmp = []
        for p in (sorted(d.iterdir()) if d.is_dir() else []):
            if not p.is_file():
                raise OperatorRefused("receipt_store_filename_invalid", f"{name}/{p.name}: not a regular receipt file (never removed automatically)")
            m = _FILE_RE.fullmatch(p.name)
            if m:
                seqs.setdefault(int(m.group(1)), []).append(p.name); continue
            if _TMP_RE.fullmatch(p.name):
                tmp.append(p.name); continue
            raise OperatorRefused("receipt_store_filename_invalid", f"{name}/{p.name}: unexpected entry in the receipt store (never removed automatically)")
        if tmp:
            raise OperatorRefused("receipt_store_temp_pending", f"{name}: {len(tmp)} temporary receipt file(s) from an interrupted write (e.g. {tmp[0]}); root must reconcile, nothing is adopted")
        dups = sorted(s for s, fs in seqs.items() if len(fs) > 1)
        if dups:
            raise OperatorRefused("receipt_store_duplicate_sequence", f"{name}: sequence {dups[0]:06d} has {len(seqs[dups[0]])} files ({', '.join(seqs[dups[0]])}); never merged or overwritten")
        n = len(seqs)
        if n and sorted(seqs) != list(range(n)):
            raise OperatorRefused("receipt_store_sequence_gap", f"{name}: sequence numbers are not 0..{n - 1} (found {min(seqs):06d}..{max(seqs):06d}, {n} files); never renumbered")
        for s, fs in seqs.items():
            p = d / fs[0]; self._digest_check(name, p)
            try:                                   # (source30) 启动校验同时确认正文是 JSON 对象：digest 对得上但正文不是 JSON（外部工具写入 / 编码错误）同样是 unreadable，fail closed
                raw = p.read_bytes()
                ok = isinstance(json.loads(raw.decode("utf-8"), object_pairs_hook=self._unique_fields), dict)
            except (ValueError, UnicodeDecodeError):
                ok = False
            if not ok:
                raise OperatorRefused("receipt_store_unreadable", f"{name}/{p.name}: receipt file is not valid JSON; nothing is adopted from the store")
        return n

    @staticmethod
    def _unique_fields(pairs):
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError("duplicate receipt key")
        return fields

    def begin_operation(self) -> None:
        """Claim the writer before reading receipts or reaching remote callbacks."""
        self._writer_lock()
        self.verify_restart()

    def _writer_lock(self) -> None:
        if self._lock is not None:
            return
        self.root.mkdir(parents=True, exist_ok=True)
        lp = self.root / ".writer.lock"
        try:
            fd = os.open(lp, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                holder = lp.read_text(encoding="utf-8")[:160]
            except OSError:
                holder = ""
            raise OperatorRefused("receipt_store_locked", f"{lp.name}: another writer holds the receipt store ({holder}); a stale lock is removed only by an explicit root decision") from None
        os.write(fd, json.dumps({"pid": os.getpid(), "started_at": datetime.now(timezone.utc).isoformat()}).encode("utf-8")); os.close(fd)
        self._lock = lp

    def append(self, name: str, obj: dict) -> int:
        d = self._dir(name); self._writer_lock(); d.mkdir(parents=True, exist_ok=True)
        if name not in self._next:
            self._next[name] = self._scan(name)
        body = json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=1, default=str).encode("utf-8")
        seq = self._next[name]; sha = hashlib.sha256(body).hexdigest()[:12]
        tmp = d / f".{seq:06d}-{sha}.tmp"; final = d / f"{seq:06d}-{sha}.json"
        if final.exists():
            raise OperatorRefused("receipt_store_duplicate_sequence", f"{name}/{final.name}: already exists; never overwritten")
        with open(tmp, "xb") as f:
            f.write(body); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, final)
        self._next[name] = seq + 1
        self.calls.append(name)
        return seq

    def verify_restart(self) -> dict:
        """(source30) 重启校验：对 root 下每个回执类目录重新执行一次启动校验（含本进程从未写过的类），返回 {kind: n_receipts}；任何异常只报告，不修复。"""
        out = {}
        for p in (sorted(self.root.iterdir()) if self.root.is_dir() else []):
            if p.name in ("c02-checkpoint.json", "dispatch.journal", ".c02-writer.lock"):
                raise OperatorRefused("c02_legacy_route", "C02 stores require an explicit C02 route")
            if p.is_dir() and _KIND_RE.fullmatch(p.name):
                out[p.name] = self._scan(p.name)
        self._next.update(out)
        return out

    def close(self) -> None:
        """释放单写入者锁（幂等）。"""
        if self._lock is not None:
            try:
                self._lock.unlink()
            except FileNotFoundError:
                pass
            self._lock = None

    def list(self, name: str) -> list:
        d = self._dir(name)
        out = []
        for p in sorted(d.glob("*.json")) if d.is_dir() else []:
            try:
                row = json.loads(p.read_text(encoding="utf-8"), object_pairs_hook=self._unique_fields)
                AUTH.reject_c02_legacy(row)
                out.append(row)
            except AUTH.TrustRefused as e:
                raise OperatorRefused(e.code, e.detail) from None
            except (ValueError, UnicodeDecodeError):      # json.JSONDecodeError is a ValueError
                # (source28, R4) a receipt file that is not valid UTF-8 JSON fails CLOSED with a controlled public code; the raw parser error (which echoes
                # positions of the receipt body) is never surfaced and the unreadable file is never skipped — nothing is adopted from the store
                raise OperatorRefused("receipt_store_unreadable", f"{name}/{p.name}: receipt file is not valid JSON; nothing is adopted from the store") from None
        return out

    def binding_view(self, name: str) -> list:
        """(source25) 文件名 + RAW 文件 sha256 的绑定视图，顺序与 list(name) 完全一致（同一排序 glob）。调用方据此把一条已认证的 origin 回执白名单
        （按 RAW 字节 sha）绑定到具体文件；绝不通过重新序列化 dict 猜 rawSHA（sort_keys/indent/default 任何差异都会给出错误的 sha）。"""
        d = self._dir(name)
        return [{"path": str(p), "file_sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(d.glob("*.json"))] if d.is_dir() else []


class _DeadlineRf:
    """(source30, R2 第 6 页"超时与节流") RF 端口包装：**每一次** adapter 调用（上传/解析/枚举/分片）之前先核整窗时限——到点即停，不再发出新的写入或读取；
    只读对账由调用方在时限之外按许可单独进行。纯包装，不改变任何返回值或异常类型。"""
    def __init__(self, rf, check):
        self._rf, self._check = rf, check

    def __getattr__(self, name):
        attr = getattr(self._rf, name)
        if not callable(attr):
            return attr

        def _guarded(*a, **k):
            self._check()
            return attr(*a, **k)
        _guarded.__name__ = getattr(attr, "__name__", name)
        return _guarded


# ---------------------------------------------------------------- 生产适配器（懒；仅在全部检查通过后构造）
def _load_live_module_by_path(repo: Path, rel: str, name: str, *, invoke=None):
    """按文件路径装载 live 原件（只读）。live 原件可能在 import 时向 sys.path 插入**它自己的** live 目录（legacy bridge）；
    装载完成后 sys.path **完全还原**为装载前快照（NB-R2-2：临时的真实根路径用后恢复；**绝不**插入候选目录）。
    (revision14, ROOT-R13-DEFAULT-RF-FACTORY-IMPORT-CONTEXT) `invoke(mod)` 在**同一有界 live 上下文内**执行（live 原件自身可能已把其 live 目录
    放入 sys.path；工厂函数的延迟 bare import（如 `from m4_ragflow_transport import ...`）只在此时可解析），成功与失败都在 finally 精确还原 before 路径。"""
    before = list(sys.path)
    spec = _ilu.spec_from_file_location(name, str(Path(repo) / rel))
    mod = _ilu.module_from_spec(spec); sys.modules[name] = mod
    try:
        spec.loader.exec_module(mod)
        if Path(mod.__file__).resolve() != (Path(repo) / rel).resolve():
            raise OperatorRefused("live_module_mismatch", rel)
        return invoke(mod) if invoke is not None else mod
    finally:
        sys.path[:] = before


def verify_live_witnesses(repo: Path, witnesses: dict) -> dict:
    """生产适配器装载前：计划记录的 live 原件字节 SHA 必须与实际文件一致（任何漂移 → live_source_drift；零装载）。"""
    out = {}
    for rel, want in (witnesses or {}).items():
        p = Path(repo) / rel
        if not p.is_file():
            raise OperatorRefused("live_source_missing", rel)
        got = hashlib.sha256(p.read_bytes()).hexdigest()
        if got != want:
            raise OperatorRefused("live_source_drift", f"{rel}: {got[:12]} != planned {str(want)[:12]}")
        out[rel] = got
    return out


def production_adapters(*, repo: Path, plan: dict, plan_file_sha256: str, receipt_dir: Path, profile_base: Path | None = None, rf_client_loader=None, admin_factory_loader=None) -> Adapters:
    """生产适配器（懒）：返回 Adapters，其 exec/rf 函数在**首次调用**时才装载 live 原件/打开连接。
    admin：既有 services.commerce_metric_expansion.engine.default_connection_factory **内部**读 env → 本模块绝不读 .env/profile；
    writer/reader：新 profile（META.make_*_factory：固定 user/host/port/account_host/target.db+parent 三元组/plan sha）；
    rf：既有 services/review_retrieval._rf_client（唯一认可的有界客户端来源）；receipts：out_dir/receipts 文件存储；profile：FileProfileStore（真实 ACL）。
    live 原件字节 SHA 在任何装载前按计划 live_source_witnesses 核对。"""
    repo = Path(repo).resolve(strict=True)
    verify_live_witnesses(repo, plan.get("live_source_witnesses") or {})
    parent = plan["index_identity"]["dw_parent"]; plan_sha = plan_file_sha256
    if not HEX64.fullmatch(plan_sha or ""):
        raise OperatorRefused("plan_sha_required", "production adapters need the grant-bound plan file sha")
    state: dict = {}
    counts: dict = {}

    def _admin_exec(sql, args):
        counts["admin_statements"] = counts.get("admin_statements", 0) + 1
        if "engine" not in state:
            if admin_factory_loader is not None:
                state["engine"] = admin_factory_loader(repo)
            else:
                before = list(sys.path)
                if str(repo) not in sys.path:
                    sys.path.insert(0, str(repo))                      # 临时插入**真实仓库根**以 import live 包（用后还原）
                try:
                    state["engine"] = importlib.import_module("services.commerce_metric_expansion.engine")   # (ROOT-R10) correct API; the real repo root is temporarily on sys.path and restored in finally
                finally:
                    sys.path[:] = before
            if Path(state["engine"].__file__).resolve() != (repo / "services/commerce_metric_expansion/engine.py").resolve():
                raise OperatorRefused("live_module_mismatch", "engine")
        conn = state["engine"].default_connection_factory()              # 既有工厂内部读 env；零打印/零复制/零 hash
        try:
            PROV.assert_connector_placeholders(sql, args)
            cur = conn.cursor(dictionary=True)
            cur.execute(sql, list(args))
            rows = cur.fetchall()
            if not sql.lstrip().upper().startswith(("SHOW", "SELECT")):
                conn.commit()
            return [dict(r) for r in rows]
        except (OperatorRefused, PROV.ProvisioningRefused) as e:
            raise _refuse(e, where="admin")
        except Exception as e:  # noqa: BLE001 — 脱敏：仅类型
            raise OperatorRefused("admin_statement_failed", type(e).__name__) from None
        finally:
            try: conn.close()
            except Exception:  # noqa: BLE001
                pass

    def _profile_factory(kind: str, expected_plan_sha256: str):
        prof_path = PROV.profile_path(kind, base_dir=base_dir)
        factory = META.make_reader_factory if kind == "reader" else META.make_writer_factory
        return factory(prof_path, repo=repo, expected_plan_sha256=expected_plan_sha256, parent=parent)

    def _preflight_profiles():
        for kind in ("reader", "writer"):
            try:
                _profile_factory(kind, plan_sha)
            except (META.MetadataRefused, PROV.ProvisioningRefused, OperatorRefused) as e:
                raise _refuse(e, where=f"{kind}.profile") from None

    def _writer_exec(sql, rows, expected_plan_sha256):
        counts["writer_statements"] = counts.get("writer_statements", 0) + 1
        try:
            conn = _profile_factory("writer", expected_plan_sha256)()
        except (META.MetadataRefused, PROV.ProvisioningRefused, OperatorRefused) as e:
            raise _refuse(e, where="writer.connect") from None
        except Exception as e:  # noqa: BLE001
            raise OperatorRefused("writer_connect_failed", type(e).__name__) from None
        try:
            PROV.assert_connector_placeholders(sql, list(rows[0]) if rows else [])
            cur = conn.cursor(); cur.executemany(sql, [tuple(r) for r in rows]); conn.commit()
            return int(cur.rowcount if cur.rowcount is not None else len(rows))
        except (META.MetadataRefused, PROV.ProvisioningRefused) as e:
            raise _refuse(e, where="writer")
        except Exception as e:  # noqa: BLE001
            raise OperatorRefused("writer_statement_failed", type(e).__name__) from None
        finally:
            try: conn.close()
            except Exception:  # noqa: BLE001
                pass

    def _reader_exec(sql, args, expected_plan_sha256):
        counts["reader_statements"] = counts.get("reader_statements", 0) + 1
        try:
            conn = _profile_factory("reader", expected_plan_sha256)()
        except (META.MetadataRefused, PROV.ProvisioningRefused, OperatorRefused) as e:
            raise _refuse(e, where="reader.connect") from None
        except Exception as e:  # noqa: BLE001
            raise OperatorRefused("reader_connect_failed", type(e).__name__) from None
        try:
            if "?" in sql:
                raise OperatorRefused("placeholder_style", "reader")
            cur = conn.cursor(dictionary=True); cur.execute(sql, list(args))
            return [dict(r) for r in cur.fetchall()]
        except (META.MetadataRefused, PROV.ProvisioningRefused) as e:
            raise _refuse(e, where="reader")
        except Exception as e:  # noqa: BLE001
            raise OperatorRefused("reader_statement_failed", type(e).__name__) from None
        finally:
            try: conn.close()
            except Exception:  # noqa: BLE001
                pass

    class _LazyRf(RfPort):
        """rf 客户端在首次数据面调用时才构造（既有 review_retrieval._rf_client；env 只在其内部内存读取）。每次 RPC 如实计数。"""

        def __init__(self):
            super().__init__(rf=None)

        def _ensure(self):
            if self.rf is None:
                if rf_client_loader is not None:
                    self.rf = rf_client_loader(repo)
                else:
                    # (revision14) the factory runs INSIDE the bounded verified live import context so its lazy bare import
                    # (`from m4_ragflow_transport import make_bounded_ragflow`) resolves against the real live services dir; sys.path is restored exactly after
                    self.rf = _load_live_module_by_path(repo, "services/review_retrieval.py", "m6_live_review_retrieval",
                                                        invoke=lambda mod: mod._rf_client())   # 既有客户端内部（env 内存读取；零打印）
                counts["rf_client_built"] = counts.get("rf_client_built", 0) + 1
            counts["rf_rpc"] = counts.get("rf_rpc", 0) + 1
            return self.rf

        def list_datasets(self, *, page, page_size):
            self._ensure(); return super().list_datasets(page=page, page_size=page_size)

        def create_dataset(self, **kw):
            self._ensure(); return super().create_dataset(**kw)

        def dataset(self, dataset_id):
            self._ensure(); return super().dataset(dataset_id)

        def upload(self, ds, items):
            self._ensure(); return super().upload(ds, items)

        def list_documents(self, ds, *, page, page_size):
            self._ensure(); return super().list_documents(ds, page=page, page_size=page_size)

        def async_parse(self, ds, ids):
            self._ensure(); return super().async_parse(ds, ids)

        def list_chunks(self, doc, *, page, page_size):
            self._ensure(); return super().list_chunks(doc, page=page, page_size=page_size)

    # (revision12 profile-base fix) default base_dir = the LOCALAPPDATA ROOT; profile_path appends CommerceAgent exactly once (META contract LOCALAPPDATA/CommerceAgent/file).
    # Explicit profile_base keeps its meaning (a caller may pass the CommerceAgent dir itself: profile_path will not double it).
    base_dir = profile_base or Path(os.environ.get(PROV.PROFILE_DIR_ENV, str(Path.home())))

    def _bind_profile_executors(sha: str):
        def writer_exec(sql, rows):
            return _writer_exec(sql, rows, sha)

        def reader_exec(sql, args):
            return _reader_exec(sql, args, sha)

        return writer_exec, reader_exec

    writer_exec, reader_exec = _bind_profile_executors(plan_sha)
    return Adapters(label="production", admin_exec=_admin_exec, writer_exec=writer_exec, reader_exec=reader_exec,
                    bind_profile_executors=_bind_profile_executors, preflight_profiles=_preflight_profiles, rf=_LazyRf(),
                    profile_store=PROV.FileProfileStore(base_dir), receipt_store=FileReceiptStore(receipt_dir), publish_version=PROV.publish_version_dir, counts=counts)


# ======================================================================================
# Operator（同一路径）
# ======================================================================================
def REPO_ROOT_OF(obj) -> Path:
    """本候选模块所在真实仓库根（services/ → candidate_source_r4/ → M6-B3/ → implementation/ → docs/ → repo）。"""
    return Path(__file__).resolve().parents[5]


class Operator:
    def __init__(self, *, adapters: Adapters, anchor, log: list | None = None):
        self.A, self.anchor, self.log = adapters, anchor, (log if log is not None else [])
        try:
            self.trust = AUTH.RegistryTrustView(anchor)                # 生产信任视图 = root anchor + 锚定 registry（registries=null → 一切拒绝）
        except AUTH.TrustRefused as e:
            raise _refuse(e, where="anchor") from None

    # ---------------------------------------------------------------- common
    def _identity(self, plan_state: dict) -> dict:
        return {"plan_sha256": plan_state["plan_file_sha256"], "corpus_version": plan_state["corpus_version"], "index_version": plan_state["index_version"]}

    def _require_legacy_route(self, plan_state, credential=None):
        try:
            for record in (plan_state, plan_state.get("plan"), credential):
                AUTH.reject_c02_legacy(record)
        except AUTH.TrustRefused as e:
            raise OperatorRefused(e.code, e.detail) from None

    def _permit(self, plan_state: dict, permit, action: str, *, stage: str | None = None, n_keys: int | None = None):
        """公共执行入口的强制门禁（无 None 旁路）：permit 形状 → 期望值来自**已批准计划**（plan sha/CV/IV/dataset/target）→ 动作允许 →
        **执行范围**（ROOT-R8-PROBE-CAP：stage/cap 来自已批准记录的 execution_scope，经 registry tuple 绑定；不是 caller 的 stage 标签）→
        锚定 registry 成员资格 + registry allowed_actions + **真实时钟** expiry → MutationGate（每次 mutation 再核动作 + expiry + 范围）。"""
        self._require_legacy_route(plan_state, permit)
        if not isinstance(permit, dict) or permit.get("record_type") != CANONICAL["permit_record_type"]:
            raise OperatorRefused("permit_required", "an anchored execution permit record is mandatory (record_type " + CANONICAL["permit_record_type"] + ")")
        if action not in ACTIONS:
            raise OperatorRefused("action_invalid", action)
        if stage is not None:                                            # (ROOT-R8-PROBE-CAP) the approved record's scope decides the stage, never the caller's label alone
            try:
                AUTH.scope_allows(permit, stage=stage, action=action, plan_state=plan_state, n_keys=n_keys)
            except AUTH.TrustRefused as e:
                raise OperatorRefused(e.code, e.detail) from None
        plan = plan_state["plan"]
        expected = {"execution_plan_sha256": plan_state["plan_file_sha256"], "corpus_version": plan_state["corpus_version"], "index_version": plan_state["index_version"],
                    "dataset_name": plan_state["dataset_name"], "target": {"db": plan["new_db"], "tables": list(plan["tables"])}}
        for k, v in expected.items():
            if permit.get(k) != v:
                raise OperatorRefused("permit_plan_mismatch", f"{k}: permit differs from the approved plan (expected values come from the plan, not the permit)")
        if action not in (permit.get("allowed_actions") or []):
            raise OperatorRefused("permit_action_forbidden", action)
        try:
            grant = META.Grant(permit)                                   # 形状层：plan sha / CV / IV / dataset / target / action（期望值全部来自已批准计划）
            grant.require(plan_sha256=expected["execution_plan_sha256"], corpus_version=expected["corpus_version"], index_version=expected["index_version"], action=action,
                          trust=self.trust, now=self.A.clock())         # 信任层：锚定 registry 成员 + registry allowed_actions + 真实时钟 expiry + 范围 tuple
            gate = EXEC.MutationGate(grant, self.trust, plan_state, now_fn=self.A.clock)
            if stage is not None:                                        # (ROOT-R8-PROBE-CAP) every mutation re-checks the scope of the SAME approved record (no one-time stage permit)
                rec, inner = permit, gate.allow
                def allow_scoped(act: str, _rec=rec, _stage=stage, _n=n_keys, _inner=inner):
                    AUTH.scope_allows(_rec, stage=_stage, action=act, plan_state=plan_state, n_keys=_n)
                    return _inner(act)
                gate.allow = allow_scoped
            # (revision13) profile-plan compatibility: only when the approved record carries the pair (tuple-bound above). Re-authenticated here with the
            # REAL anchor (membership/tuple/expiry/action already verified) and the public record + accepted owned-initialization doc loaded by FILE SHA;
            # expected CURRENT values from the LOADED plan. Only the META profile factories then use the ORIGIN creation SHA; everything else stays current.
            creation_plan_sha256 = None
            if "profile_plan_binding_path" in permit or "profile_plan_binding_sha256" in permit:
                try:
                    res = AUTH.load_profile_plan_compatibility(REPO_ROOT_OF(self), permit, loaded_plan_state=plan_state)
                except AUTH.TrustRefused as e:
                    raise OperatorRefused(e.code, e.detail) from None
                if stage in ("probe", "full"):
                    creation_plan_sha256 = res["profile_creation_plan_sha256"]
            # (revision18, ROOT-R17 / revision23 typed) owned-partial-probe pair: authenticated by the registry tuple above (membership/expiry/action/scope),
            # then the root ownership doc loaded through the TYPED dispatcher by exact FILE sha with every identity checked against the LOADED plan — the
            # same strong contract as the execute-CLI pre-adapter gate (never a CLI-only bypass). @2 = owned-empty-RF resume doc (dataset_resumed_verified path);
            # @1 = LEGACY text-rows-only ownership (RF_target is a historical absent snapshot): it adopts NO RF dataset, so the index gate stays the normal
            # absent -> create / existing-without-current-owned-receipt -> foreign_existing_dataset path. Loaded ONLY when the pair is present.
            # (source25, revision25) @3 = completed three-review probe (owned 3 docs / 3 chunks / map 3 on the SAME dataset, origin r21 plan): the dispatcher also
            # returns the 13 ORIGIN receipts as an explicit raw-file-sha allowlist. It is honoured by _receipts ONLY while this authenticated @3 context is set.
            self._owned_probe_v3 = None
            self._origin_receipt_allowlist = None
            self._owned_probe_v2 = None
            self._owned_probe_v1 = None
            if "owned_partial_probe_adoption_path" in permit or "owned_partial_probe_adoption_sha256" in permit:
                try:
                    typed = AUTH.load_owned_partial_probe(REPO_ROOT_OF(self), permit, plan_state)
                except AUTH.TrustRefused as e:
                    raise OperatorRefused(e.code, e.detail) from None
                if typed["variant"] == getattr(AUTH, "OWNED_PARTIAL_PROBE_VARIANT_V3", None):
                    self._owned_probe_v3 = typed["doc"]
                    self._origin_receipt_allowlist = tuple(sorted(({"name": a["name"], "path": a["path"], "file_sha256": a["file_sha256"]} for a in typed["origin_receipt_allowlist"]),
                                                                  key=lambda a: (a["name"], a["path"])))
                elif typed["rf_ownership"]:
                    self._owned_probe_v2 = typed["doc"]
                else:
                    self._owned_probe_v1 = typed["doc"]
            return gate, creation_plan_sha256
        except OperatorRefused:
            raise
        except Exception as e:  # noqa: BLE001
            raise _refuse(e, where="permit") from None

    def _prepare_receipt_store(self) -> None:
        begin = getattr(self.A.receipt_store, "begin_operation", None)
        if begin is not None:
            begin()

    def _persisted_receipt_facts(self) -> dict:
        """已持久化的公开 partial receipt 事实（名称 -> 数量）；只读 store 的 calls/items，不读任何文件内容。"""
        store = self.A.receipt_store
        try:
            if hasattr(store, "items") and isinstance(getattr(store, "items"), dict):
                return {k: len(v) for k, v in store.items.items() if v}
            calls = getattr(store, "calls", None)
            if isinstance(calls, list):
                out: dict = {}
                for n in calls:
                    out[n] = out.get(n, 0) + 1
                return out
        except Exception:  # noqa: BLE001
            pass
        return {}

    def _receipt(self, plan_state: dict, name: str, obj: dict) -> None:
        self.A.require("receipt_store")
        self.A.receipt_store.append(name, {**self._identity(plan_state), **obj, "recorded_at": datetime.now(timezone.utc).isoformat()})   # documentary wall-clock; the injected clock is ONLY for expiry gating

    def _store_rows(self, name: str) -> list:
        """(source28, R4) the ONE read path for the receipt rows of one kind. A receipt file that is not valid UTF-8 JSON is a controlled public
        OperatorRefused (no receipt body in the detail) raised BEFORE anything is adopted or written — whatever the store implementation raises
        (json.JSONDecodeError is a ValueError). The unreadable file is never skipped and never replaced."""
        self.A.require("receipt_store")
        try:
            rows = self.A.receipt_store.list(name)
        except OperatorRefused:
            raise
        except (ValueError, UnicodeDecodeError):
            raise OperatorRefused("receipt_store_unreadable", f"{name}: a receipt file is not valid JSON; nothing is adopted from the store") from None
        if not isinstance(rows, list):
            raise OperatorRefused("receipt_store_unreadable", f"{name}: the receipt store returned no list; nothing is adopted")
        try:
            for row in rows:
                AUTH.reject_c02_legacy(row)
        except AUTH.TrustRefused as e:
            raise OperatorRefused(e.code, e.detail) from None
        return rows

    def _bound_rows(self, plan_state: dict, name: str):
        """(source28) rows of ONE kind + the raw-file binding view of the same files (None when no allowlist applies or the store exposes no binding view)."""
        allow = self._effective_allowlist(plan_state)
        rows = self._store_rows(name)
        binds = None
        if allow and hasattr(self.A.receipt_store, "binding_view"):
            binds = self.A.receipt_store.binding_view(name)                     # file name + RAW sha binding (same order as list)
            if len(binds) != len(rows):
                raise OperatorRefused("foreign_receipt", f"{name}: receipt binding view does not match the listed receipts; nothing is adopted")
        return rows, allow, binds

    @staticmethod
    def _admitted_history(name: str, r: dict, allow: dict, binds, i: int) -> bool:
        """a row of ANOTHER plan identity is admitted only when the authenticated allowlist binds (name, RAW file sha256) to exactly the origin plan sha the
        row itself declares (source27: a whitelist can never import receipts of any other plan). Without a raw binding (memory stores) nothing is admitted."""
        if not (allow and binds):
            return False
        osha = allow.get((name, binds[i].get("file_sha256")))
        return bool(osha and r.get("plan_sha256") == osha)

    def _resumed_config_bound(self, r: dict, plan_state: dict, allow: dict, rows: list, binds) -> None:
        """(source28, R2) a CURRENT dataset_resumed_verified receipt's dataset identity and applied parser configuration must equal the ALREADY-AUTHENTICATED
        origin proof — never the receipt's own words: the ORIGIN resumed receipt admitted through the raw-file allowlist (the frozen r21 bytes whose RAW sha the
        authenticated chain pins), i.e. a store row bound by (name, RAW sha) to the origin plan sha the CURRENT receipt declares. Compared leaves: full_config_sha256
        (always; hex64), dataset_id / name / embedding_model, and parser_config_applied_observed / parser_expected_critical when the origin receipt carries them
        (exactly what the live resume verified against the authenticated RF_target). A file-level drift of the CURRENT receipt refuses HERE, before any release
        pointer is written. Stores without a raw-file binding view (test memory stores) cannot present an authenticated origin and keep the lineage rule only."""
        if not isinstance(r.get("full_config_sha256"), str) or not _hex64(r["full_config_sha256"]):
            raise OperatorRefused("resumed_config_unverified", "the current resumed receipt carries no full_config_sha256; nothing is adopted from it")
        if not (allow and binds):
            return
        osha = r.get("origin_execution_plan_sha256")
        origins = [o for i, o in enumerate(rows) if allow.get(("dataset_resumed_verified", binds[i].get("file_sha256"))) == osha and o.get("plan_sha256") == osha]
        if not origins:
            raise OperatorRefused("resumed_config_unverified", "no raw-bound origin resumed receipt for the declared origin plan is present; nothing is adopted")
        for o in origins:
            for f in ("full_config_sha256", "dataset_id", "name", "embedding_model"):
                if o.get(f) is None or r.get(f) != o.get(f):
                    raise OperatorRefused("resumed_config_drift", f"{f}: the current resumed receipt drifted from the authenticated origin proof; nothing is adopted")
            for f in ("parser_config_applied_observed", "parser_expected_critical"):
                if o.get(f) is not None and r.get(f) != o.get(f):
                    raise OperatorRefused("resumed_config_drift", f"{f}: the current resumed receipt drifted from the authenticated origin proof; nothing is adopted")

    def _resumed_lineage_ok(self, r: dict, plan_state: dict) -> bool:
        """(source27, F20) the COMPLETE authenticated origin lineage a CURRENT dataset_resumed_verified receipt must carry to count as a resume proof:
        same-shape dataset_id / root_adoption_sha256 hex64 / origin_execution_plan_sha256 hex64 ≠ current plan / origin_attempt_id 'M6-B3-probe-' /
        created_this_attempt is False / parser_readback verified / documents_initial ∈ {0,3} (int) / (@2 pair | @3 allowlist digest + count ≥ 1)."""
        v2_pair = isinstance(r.get("origin_dataset_created_receipt_path"), str) and bool(r["origin_dataset_created_receipt_path"]) and _hex64(r.get("origin_dataset_created_receipt_sha256"))
        v3_pair = _hex64(r.get("origin_receipt_allowlist_sha256")) and isinstance(r.get("origin_receipt_count"), int) and not isinstance(r.get("origin_receipt_count"), bool) and r["origin_receipt_count"] >= 1
        return bool(isinstance(r.get("dataset_id"), str) and r["dataset_id"] and _hex64(r.get("root_adoption_sha256")) and _hex64(r.get("origin_execution_plan_sha256"))
                    and r["origin_execution_plan_sha256"] != plan_state["plan_file_sha256"] and isinstance(r.get("origin_attempt_id"), str) and r["origin_attempt_id"].startswith("M6-B3-probe-")
                    and r.get("created_this_attempt") is False and r.get("parser_readback") == "verified" and r.get("documents_initial") in (0, 3) and not isinstance(r.get("documents_initial"), bool)
                    and (v2_pair or v3_pair))

    def _effective_allowlist(self, plan_state: dict) -> dict:
        """(source25; source27 binds each entry to ONE declared origin plan) the ORIGIN receipts this run may admit: {(name, RAW file sha256): origin plan sha256}.
        Sources: ① the authenticated typed @3 context of THIS run (`_permit`): every entry bound to the doc's origin_execution_plan_sha256; ② CURRENT-plan
        dataset_resumed_verified receipts that carry the COMPLETE lineage (`_resumed_lineage_ok`) AND a well-formed embedded list (every entry name/path/raw sha,
        count == origin_receipt_count, normalised digest == origin_receipt_allowlist_sha256) — those receipts are written only by `_verify_owned_three_resume`.
        A receipt admitted through this map must itself carry plan_sha256 == the declared origin sha (see `_receipts`), so a whitelist can never import receipts of
        any other plan. Purpose: same-plan repeat / full append / release / spot_check stay compatible when ① is absent (e.g. the release grant has no probe pair).
        The map is never derived from origin receipts themselves."""
        allow: dict = {}
        self.A.require("receipt_store")
        v3 = getattr(self, "_owned_probe_v3", None) or {}
        osha = v3.get("origin_execution_plan_sha256")
        if getattr(self, "_origin_receipt_allowlist", None) and _hex64(osha):
            for a in self._origin_receipt_allowlist:
                allow[(a["name"], a["file_sha256"])] = osha
        ident = self._identity(plan_state)
        for r in self._store_rows("dataset_resumed_verified"):
            if any(r.get(k) != v for k, v in ident.items()) or not self._resumed_lineage_ok(r, plan_state):
                continue
            lst = r.get("origin_receipt_allowlist")
            if not isinstance(lst, list) or not lst:
                continue
            norm = []
            for e in lst:
                if not (isinstance(e, dict) and isinstance(e.get("name"), str) and isinstance(e.get("path"), str) and e["path"] and _hex64(e.get("file_sha256"))):
                    break
                norm.append({"name": e["name"], "path": e["path"], "file_sha256": e["file_sha256"]})
            if len(norm) != len(lst) or r.get("origin_receipt_count") != len(norm):
                continue
            norm.sort(key=lambda e: (e["name"], e["path"]))
            if r.get("origin_receipt_allowlist_sha256") != _allowlist_digest(norm):
                continue
            for e in norm:
                allow[(e["name"], e["file_sha256"])] = r["origin_execution_plan_sha256"]
        return allow

    def _receipts(self, plan_state: dict, name: str) -> list:
        """当前计划身份（plan_sha256/CV/IV）的公开回执，外加已认证白名单放行的 ORIGIN 回执（历史，原样返回、绝不改写）。任何其它外来身份 → foreign_receipt
        （绝不采纳）。唯一例外（source25）：白名单按 (name, RAW 文件 sha256) 精确匹配 store 提供的文件绑定视图，且该回执自身的 plan_sha256 必须 equal 白名单
        声明的 origin plan sha（source27：白名单不能引入任何其它计划的回执）。消费者区分“当前”与“历史”时用 `_current_receipts`。"""
        ident = self._identity(plan_state)
        rows, allow, binds = self._bound_rows(plan_state, name)                # (source28) controlled read: corrupt receipt JSON -> receipt_store_unreadable
        out = []
        for i, r in enumerate(rows):
            if any(r.get(k) != v for k, v in ident.items()) and not self._admitted_history(name, r, allow, binds, i):
                raise OperatorRefused("foreign_receipt", f"{name}: a receipt for another plan/version is present; nothing is adopted from it")
            out.append(r)
        return out

    def _current_receipts(self, plan_state: dict, name: str) -> list:
        """只保留当前计划身份的回执（白名单放行的 origin 回执在此被排除；它们仍先经 `_receipts` 全量校验，未知外来身份照样拒绝）。"""
        ident = self._identity(plan_state)
        return [r for r in self._receipts(plan_state, name) if all(r.get(k) == v for k, v in ident.items())]

    def _dataset_receipts(self, plan_state: dict) -> list:
        """release / index 的 CURRENT dataset 证明 = 当前身份 dataset_created ∪ **当前身份且经认证的** dataset_resumed_verified。
        (source27, F20) 两步：① 先校验本名称下的 ALL 记录——任何未认证的外来身份仍然 foreign_receipt；白名单放行的历史 r21 resumed 记录原样保留、
        逐字不改、不删、不改 planSHA；② 只有当前身份的 resumed 记录参与“本次 release 资格”，并且必须携带完整 origin 链（`_resumed_lineage_ok`：同 ID /
        root_adoption_sha256 / origin_execution_plan_sha256 ≠ 当前计划 / origin_attempt_id / created_this_attempt=false / parser_readback=verified /
        documents_initial ∈ {0,3} / (@2 pair | @3 allowlist digest+count)）；伪造/残缺链的 CURRENT resumed → fail-closed resumed_lineage_incomplete。
        (source28, R2) ③ 当前 resumed 记录的 dataset 身份与已应用的 parser 配置必须等于 RAW 绑定的 ORIGIN resumed 回执（`_resumed_config_bound`），
        漂移 → resumed_config_drift / resumed_config_unverified（不再只信 parser_readback 字符串）。
        (source28, R3) ④ 当前 dataset_created 与当前 resumed 回执不得并存：@2/@3 续接路径绝不写 created，fresh-create 路径绝不写 resumed；
        并存只能是一方被伪造 → created_receipt_conflict（伪造 created 不能取代/污染 created0 的续接资格）。
        历史记录不能代表本次成功；绝不伪造 created。"""
        created = self._current_receipts(plan_state, "dataset_created")         # validates ALL created rows first (foreign -> refused)
        ident = self._identity(plan_state)
        rows, allow, binds = self._bound_rows(plan_state, "dataset_resumed_verified")   # validates ALL resumed rows first (foreign -> refused)
        out = []
        for i, r in enumerate(rows):
            if any(r.get(k) != v for k, v in ident.items()):
                if not self._admitted_history("dataset_resumed_verified", r, allow, binds, i):
                    raise OperatorRefused("foreign_receipt", "dataset_resumed_verified: a receipt for another plan/version is present; nothing is adopted from it")
                continue                                                        # authenticated HISTORY (allowlisted origin row): kept, never a current proof
            if not self._resumed_lineage_ok(r, plan_state):
                raise OperatorRefused("resumed_lineage_incomplete", "a dataset_resumed_verified receipt lacks the complete authenticated origin lineage; nothing is adopted from it")
            self._resumed_config_bound(r, plan_state, allow, rows, binds)
            out.append(r)
        if created and out:
            raise OperatorRefused("created_receipt_conflict", "a current dataset_created receipt coexists with an authenticated resumed continuation (created_this_attempt=false); a fabricated create event can neither replace nor pollute the resume eligibility")
        return created + out

    # ---------------------------------------------------------------- provision（initialize）
    def provision(self, *, plan_state: dict, permit) -> dict:
        """IC9：仅未来精确初始化许可。admin 连接由生产适配器从既有 engine.default_connection_factory 内部提供（本阶段绝不调用）。"""
        self._permit(plan_state, permit, "initialize", stage="initialize")
        self.A.require("admin_exec", "profile_store", "receipt_store")
        try:
            res = PROV.run_provisioning(permit=permit, anchor=self.anchor, admin_exec=self.A.admin_exec, parent=plan_state["plan"]["index_identity"]["dw_parent"],
                                        profile_store=self.A.profile_store, now_fn=self.A.clock, receipt_store=_ReceiptSink(self, plan_state), log=self.log)
        except (PROV.ProvisioningRefused, META.MetadataRefused, EXEC.ExecutionRefused, AUTH.TrustRefused) as e:
            raise _refuse(e, where="provision") from None
        # 生成 profile 的 PUBLIC 字段经**实际** metadata factory 校验（生产/fixture 同一校验代码）
        for kind in ("reader", "writer"):
            META.load_m6_profile(None, kind=kind, repo=None, expected_plan_sha256=plan_state["plan_file_sha256"], parent=plan_state["plan"]["index_identity"]["dw_parent"], store=self.A.profile_store)
        return {**res, "profile_validation": "metadata_factory_ok", "acl_or_store_calls": getattr(self.A.profile_store, "calls", [])}

    # ---------------------------------------------------------------- recover-initialize（owned-partial；revision12）
    def recover_initialize(self, *, plan_state: dict, permit) -> dict:
        """revision12：root owned-partial 采纳记录下的**恢复**入口（独立 execution_scope/action = initialize_recovery）。
        门禁：permit 形状 + 期望值来自已批准计划 → scope 门（recovery 只允许 recovery 阶段；旧 initialize/probe/full 记录一律不得进入）→ 真实锚定 registry
        成员/tuple（含 adoption path/sha/origin/snapshot 绑定）/expiry → 按 grant 绑定精确 SHA 加载 adoption 记录（绝不读 .env/credential）→ 只读再验证 → 仅 2 ALTER USER
        + 2 独占 profile；每次 mutation 前 permit+action+真实时钟 expiry 再核；失败持久脱敏 attempt/partial 回执并立即停（无重试/删除）。"""
        self._permit(plan_state, permit, CANONICAL.get("recovery_action", "initialize_recovery"), stage="initialize_recovery")
        self.A.require("admin_exec", "profile_store", "receipt_store")
        try:
            adoption = AUTH.load_owned_partial_adoption(REPO_ROOT_OF(self), permit)
            res = PROV.run_owned_partial_recovery(permit=permit, anchor=self.anchor, adoption=adoption, admin_exec=self.A.admin_exec, parent=plan_state["plan"]["index_identity"]["dw_parent"],
                                                   profile_store=self.A.profile_store, now_fn=self.A.clock, receipt_store=_ReceiptSink(self, plan_state), log=self.log)
        except (PROV.ProvisioningRefused, META.MetadataRefused, EXEC.ExecutionRefused, AUTH.TrustRefused) as e:
            raise _refuse(e, where="recover_initialize") from None
        for kind in ("reader", "writer"):                                        # public-field validation via the ACTUAL metadata factory (production / fixture same code)
            META.load_m6_profile(None, kind=kind, repo=None, expected_plan_sha256=plan_state["plan_file_sha256"], parent=plan_state["plan"]["index_identity"]["dw_parent"], store=self.A.profile_store)
        return {**res, "profile_validation": "metadata_factory_ok", "acl_or_store_calls": getattr(self.A.profile_store, "calls", []), "published": False, "pointer_moved": False}

    # ---------------------------------------------------------------- load（probe | full）
    def load(self, *, plan_state: dict, permit, stage: str, batches: list, records_by_key: dict) -> dict:
        """IC3：精确 keys；probe = batch 0 确定性 <=3 子集（复用，绝不重传）；幂等恢复；逐批 reader 回读；失败不发布；真实 receipt。"""
        if stage not in ("probe", "full"):
            raise OperatorRefused("stage_invalid", stage)
        action = "probe" if stage == "probe" else "load_text"
        stage_batches = [EXEC.probe_batch(batches, plan_state["plan"]["probe"]["keys"])] if stage == "probe" else list(batches)   # probe = frozen plan keys only (caller batches cannot widen it)
        n_keys = sum(b["n_keys"] for b in stage_batches)
        gate, creation_plan_sha256 = self._permit(plan_state, permit, action, stage=stage, n_keys=n_keys)
        self.A.require("writer_exec", "reader_exec", "receipt_store")
        self._prepare_receipt_store()
        writer_exec, reader_exec = self.A.metadata_executors(creation_plan_sha256)
        try:
            lp = EXEC.build_load_plan(plan_state["plan"], stage_batches, records_by_key, stage=stage, batch0_keys=batches[0]["keys"] if batches else None)
            self._receipt(plan_state, "load_plan", {"stage": stage, "load_plan_digest": lp["load_plan_digest"], "n_batches": lp["n_batches"], "n_rows": lp["n_rows"], "target": lp["target"]})
            res = EXEC.apply_load(lp, records_by_key, writer_exec=writer_exec, reader_exec=reader_exec, batch_guard=lambda cur: gate.allow(action), resume=True)
        except (EXEC.ExecutionRefused, META.MetadataRefused, AUTH.TrustRefused, PROV.ProvisioningRefused) as e:
            ctx = getattr(e, "context", None) or {}
            if ctx.get("receipts"):
                for r in ctx["receipts"]:
                    self._receipt(plan_state, "load_batch", r)
            raise _refuse(e, where="load") from None
        for r in res["receipts"]:
            self._receipt(plan_state, "load_batch", r)
        if res["status"] != "all_loaded_unpublished":                   # failed readback / expired stop → controlled refusal (receipts already persisted with the true state)
            failed = res.get("failed") or {}
            raise OperatorRefused(res["status"], ", ".join(failed.get("problems", []))[:200] if isinstance(failed, dict) else "",
                                  context={"receipts": res["receipts"], "failed": failed, "loaded_batches": res["loaded_batches"], "stage": stage})
        return {"status": res["status"], "stage": stage, "loaded_batches": res["loaded_batches"], "failed": res["failed"], "receipts": res["receipts"],
                "gate_log": gate.log, "published": False, "pointer_moved": False}

    def _verify_owned_three_resume(self, plan_state: dict, gate, rf, ds, ds_id: str, ds_name: str, v3: dict, permit, want: dict) -> dict:
        """(source25) typed @3 的 LIVE 恢复验证（只在 _permit 已认证 @3 上下文内被调用）：绑定 ID == 列表 ID → gate（create_dataset 动作授权 owned 路径，绝不 create）
        → 恰一次 raw config GET：digest == root 快照 config_observed_sha256 且 parser readback 通过 → 文档枚举恰好等于 owned 三 doc ID（外来/缺失都拒）
        → 每 doc 恰一 chunk：chunk_id == owned、content sha == owned（且 == 当前计划条目）→ 一条新的当前 dataset_resumed_verified 回执（lineage 完整）。"""
        plan = plan_state["plan"]; rf_t = v3.get("RF_target") or {}
        if rf_t.get("id") != ds_id or rf_t.get("name") != ds_name:
            raise OperatorRefused("owned_partial_probe_id_mismatch", "listed dataset id/name != root v3 bound RF_target")
        gate.allow("create_dataset")                                            # the approved action authorizes the OWNED dataset path (no create call is made)
        applied = rf.dataset_config(ds_id)                                      # exactly one raw GET readback
        if str(applied.get("id")) != ds_id or applied.get("name") != ds_name:
            raise OperatorRefused("owned_partial_probe_id_mismatch", "readback id/name != bound RF_target")
        if applied.get("embedding_model") != rf_t.get("embedding_model") or applied.get("parser_id") != rf_t.get("parser_id"):
            raise OperatorRefused("owned_partial_probe_identity_mismatch", "readback embedding_model/parser_id != root snapshot")
        observed_cfg = dict(applied.get("parser_config")) if isinstance(applied.get("parser_config"), dict) else {}
        observed_cfg["parser_id"] = applied.get("parser_id")
        if EXEC.digest(observed_cfg) != rf_t.get("config_observed_sha256"):
            raise OperatorRefused("owned_partial_probe_config_drift", "applied config digest != root snapshot digest")
        witness = EXEC.verify_parser_readback(observed_cfg, EXEC.parser_wire_translation(plan))
        if witness.get("full_config_sha256") != rf_t.get("config_observed_sha256"):
            raise OperatorRefused("owned_partial_probe_config_drift", "witness full_config_sha256 != root snapshot digest")
        docs = EXEC.paginate_unique(lambda page, page_size: rf.list_documents(ds, page=page, page_size=EXEC.DOC_PAGE_SIZE), page_size=EXEC.DOC_PAGE_SIZE,
                                    id_of=rf.doc_id, name_of=rf.doc_name, sort_key=rf.doc_id, label="docs.owned_three")
        owned = sorted(v3.get("owned_documents") or [], key=lambda d: d["doc_id"])
        if sorted(docs["ids"]) != [d["doc_id"] for d in owned] or len(owned) != 3:
            raise OperatorRefused("owned_partial_probe_docs_mismatch", f"the owned dataset must hold exactly the three owned documents (listed {len(docs['ids'])})")
        for d in owned:
            k = d["review_key"]; doc_obj = docs["ids"][d["doc_id"]]
            if rf.doc_name(doc_obj) != d["name"] or EXEC.run_state(doc_obj)[0] != "done":
                raise OperatorRefused("owned_partial_probe_docs_mismatch", f"…{k[-6:]}: name or completed state differs")
            if k in want and want[k].get("content_sha256") != d["content_sha256"]:
                raise OperatorRefused("owned_partial_probe_chunk_mismatch", f"…{k[-6:]}: planned entry content sha != root owned document")
            proof = EXEC.prove_one_chunk(doc_obj, lambda doc, page, page_size: rf.list_chunks(doc, page=page, page_size=page_size),
                                         expected_content_sha256=d["content_sha256"], content_of=rf.chunk_content, id_of=rf.chunk_id)
            if proof["chunk_id"] != d["chunk_id"] or proof["content_sha256"] != d["content_sha256"]:
                raise OperatorRefused("owned_partial_probe_chunk_mismatch", f"…{k[-6:]}: live chunk id/content != root owned document")
        allow = [dict(a) for a in (getattr(self, "_origin_receipt_allowlist", None) or ())]
        allow.sort(key=lambda a: (a["name"], a["path"]))
        rec = {"dataset_id": ds_id, "name": ds_name, "embedding_model": rf_t.get("embedding_model"), "embedding_model_planned": plan["index_identity"]["embedding_model"],
               "created_this_attempt": False, "documents_initial": 3, "documents_verified": 3, "chunks_verified": 3,
               "origin_attempt_id": v3.get("origin_attempt_id"), "origin_execution_plan_sha256": v3.get("origin_execution_plan_sha256"), "origin_receipt_count": len(allow),
               "origin_receipt_allowlist": allow,                                    # complete list (name/path/RAW sha) — later same-plan runs re-derive the allowlist from it
               "origin_receipt_allowlist_sha256": _allowlist_digest(allow),
               "previous_root_adoption_sha256": v3.get("previous_root_adoption_sha256"), "root_adoption_sha256": permit.get("owned_partial_probe_adoption_sha256"),
               "parser_config_applied_observed": witness["observed_subset"], "parser_config_applied_witness_sha256": witness["digest"],
               "full_config_sha256": witness["full_config_sha256"], "parser_expected_critical": witness["expected"], "parser_readback": "verified"}
        self._receipt(plan_state, "dataset_resumed_verified", rec)
        return {**self._identity(plan_state), **rec}

    # ---------------------------------------------------------------- index（probe | full | window）
    def _dataset_precheck(self, plan_state: dict, permit, gate, rf, want: dict, ident: dict) -> tuple:
        """(source30) index step 1 shared verbatim by the probe / full / window stages: dataset precheck (owned receipts, typed @2/@3 resume, fresh create,
        readback, applied-config witness). Returns (ds, ds_id). The window stage reuses exactly these rules — a window permit never bootstraps a dataset by name."""
        plan = plan_state["plan"]; ds_name = plan_state["dataset_name"]
        v3 = getattr(self, "_owned_probe_v3", None)                      # (source25) typed @3: the owned three-review dataset; verified LIVE below (never by name)
        created_cur = self._current_receipts(plan_state, "dataset_created"); resumed_cur = self._current_receipts(plan_state, "dataset_resumed_verified")
        # (source28, R3) a CURRENT dataset_created receipt never coexists with a CURRENT resumed continuation (the resume paths never write created, the
        # fresh-create path never writes resumed) and the typed @3 continuation is created0 by contract: an appended fabricated created receipt is refused
        # here — it must never stand in for the live resume verification below nor pollute the dataset proof (never "resolved" by dropping it from a list).
        if created_cur and (resumed_cur or v3 is not None):
            raise OperatorRefused("created_receipt_conflict", "a current dataset_created receipt coexists with an authenticated resumed continuation (created_this_attempt=false); a fabricated create event can neither replace nor pollute the resume eligibility")
        ds_receipts = created_cur + resumed_cur
        ds_receipts.sort(key=lambda r: r.get("recorded_at") or "")
        create_request = {"name": ds_name, "embedding_model": plan["index_identity"]["embedding_model"], "chunk_method": "naive", "permission": "me",
                          "parser_config": EXEC.scoped_parser_config(plan), "wire_contract": EXEC.rf_create_wire_contract(plan)}
        create_sha = EXEC.digest(create_request)
        create_intents = self._current_receipts(plan_state, "dataset_create_intent")
        create_results = self._current_receipts(plan_state, "dataset_create_accepted")
        accepted = None
        create_unknown = False
        if create_intents or create_results:
            if len(create_intents) != 1 or create_intents[0].get("request") != create_request or create_intents[0].get("request_sha256") != create_sha:
                raise OperatorRefused("dataset_create_intent_mismatch", "the durable create reservation differs from this exact request; no create or adoption is allowed")
            if not create_results:
                create_unknown = True
            elif len(create_results) != 1 or create_results[0].get("request_sha256") != create_sha or create_results[0].get("name") != ds_name or not create_results[0].get("dataset_id"):
                raise OperatorRefused("dataset_create_result_mismatch", "the accepted create response is missing, duplicated or inconsistent with its reservation")
            else:
                accepted = create_results[0]
        datasets = EXEC.paginate_unique(lambda page, page_size: rf.list_datasets(page=page, page_size=EXEC.DOC_PAGE_SIZE), page_size=EXEC.DOC_PAGE_SIZE,
                                        id_of=rf.ds_id, name_of=rf.ds_name, sort_key=rf.ds_id, label="datasets")
        if create_unknown:
            code = "foreign_existing_dataset" if ds_name in datasets["names"] else "dataset_create_outcome_unknown"
            raise OperatorRefused(code, "a reserved dataset create has no confirmed response; neither an empty listing nor a matching name proves absence or ownership")
        ds = None; created = None; resumed_v2 = None
        if ds_name in datasets["names"]:
            ds_id = datasets["names"][ds_name]
            if accepted is not None and accepted["dataset_id"] != ds_id:
                raise OperatorRefused("dataset_create_result_mismatch", "listed dataset id differs from the accepted create response; never adopt by name")
            if v3 is not None:
                pass                                                           # typed @3 path: live verification happens after the readback (even with allowlisted origin receipts)
            elif accepted is not None and not ds_receipts:
                pass                                                           # exact accepted response ID permits fresh-create readback; a name alone never does
            elif not ds_receipts or ds_receipts[-1].get("dataset_id") != ds_id:
                # (revision18, ROOT-R17) authenticated cross-plan resume: ONLY when the approved record carries the typed v2 pair, the v2 doc binds THIS exact
                # dataset id, and there is no current owned receipt. Never adopt by name; never create a replacement; verify the live object first.
                v2 = getattr(self, "_owned_probe_v2", None)
                if v2 is None or ds_receipts:                              # no typed ownership doc -> foreign; a current owned receipt for ANOTHER id -> foreign
                    raise OperatorRefused("foreign_existing_dataset", f"'{ds_name}' exists without our owned receipt; never adopted")
                rf_t = v2.get("RF_target") or {}
                if rf_t.get("id") != ds_id or rf_t.get("name") != ds_name:
                    raise OperatorRefused("owned_partial_probe_id_mismatch", "listed dataset id/name != root v2 bound RF_target")
                gate.allow("create_dataset")                             # the approved action authorizes the OWNED dataset path (no create call is made)
                applied = rf.dataset_config(ds_id)                       # exactly one raw GET readback (bounded transport)
                if str(applied.get("id")) != ds_id or applied.get("name") != ds_name:
                    raise OperatorRefused("owned_partial_probe_id_mismatch", "readback id/name != bound RF_target")
                if applied.get("embedding_model") != rf_t.get("embedding_model") or applied.get("parser_id") != rf_t.get("parser_id"):
                    raise OperatorRefused("owned_partial_probe_identity_mismatch", "readback embedding_model/parser_id != root snapshot")
                observed_cfg = dict(applied.get("parser_config")) if isinstance(applied.get("parser_config"), dict) else {}
                observed_cfg["parser_id"] = applied.get("parser_id")
                if EXEC.digest(observed_cfg) != rf_t.get("config_observed_sha256"):
                    raise OperatorRefused("owned_partial_probe_config_drift", "applied config digest != root snapshot digest")
                witness = EXEC.verify_parser_readback(observed_cfg, EXEC.parser_wire_translation(plan))
                docs0 = EXEC.paginate_unique(lambda page, page_size: rf.list_documents(rf.dataset(ds_id), page=page, page_size=EXEC.DOC_PAGE_SIZE), page_size=EXEC.DOC_PAGE_SIZE,
                                             id_of=rf.doc_id, name_of=rf.doc_name, sort_key=rf.doc_id, label="docs.initial")
                if len(docs0["ids"]) != 0:
                    raise OperatorRefused("owned_partial_probe_docs_nonzero", "root snapshot requires the initial zero-document state")
                self._receipt(plan_state, "dataset_resumed_verified", {"dataset_id": ds_id, "name": ds_name, "embedding_model": rf_t.get("embedding_model"), "embedding_model_planned": plan["index_identity"]["embedding_model"],
                               "created_this_attempt": False, "origin_attempt_id": v2.get("origin_attempt_id"), "origin_execution_plan_sha256": v2.get("origin_execution_plan_sha256"),
                               "origin_dataset_created_receipt_path": v2.get("origin_dataset_created_receipt_path"), "origin_dataset_created_receipt_sha256": v2.get("origin_dataset_created_receipt_sha256"),
                               "root_adoption_sha256": permit.get("owned_partial_probe_adoption_sha256"), "parser_config_applied_observed": witness["observed_subset"], "parser_config_applied_witness_sha256": witness["digest"],
                               "full_config_sha256": witness["full_config_sha256"], "parser_expected_critical": witness["expected"], "parser_readback": "verified", "documents_initial": 0})
                ds_receipts = self._receipts(plan_state, "dataset_resumed_verified") + self._receipts(plan_state, "dataset_created")
                resumed_v2 = ds_id
        else:
            if getattr(self, "_owned_probe_v2", None) is not None or v3 is not None:
                raise OperatorRefused("owned_partial_probe_dataset_missing", "root ownership doc binds an existing dataset but it is not listed; never create a replacement")
            if ds_receipts:
                raise OperatorRefused("owned_dataset_missing", "owned receipt exists but the dataset is not listed")
            if accepted is not None:
                raise OperatorRefused("dataset_create_outcome_unknown", "the accepted dataset is not currently visible; never create a replacement")
            gate.allow("create_dataset")
            self._receipt(plan_state, "dataset_create_intent", {"request": create_request, "request_sha256": create_sha, "outcome": "unknown"})
            gate.allow("create_dataset")
            created = rf.create_dataset(**create_request)
            if rf.ds_name(created) != ds_name or not rf.ds_id(created):
                raise OperatorRefused("dataset_create_mismatch", "created dataset name/id not echoed")
            accepted = {"dataset_id": rf.ds_id(created), "name": ds_name, "request_sha256": create_sha}
            self._receipt(plan_state, "dataset_create_accepted", accepted)
        # readback：恰一个同名 dataset，ID 一致；embedding 与计划一致
        again = EXEC.paginate_unique(lambda page, page_size: rf.list_datasets(page=page, page_size=EXEC.DOC_PAGE_SIZE), page_size=EXEC.DOC_PAGE_SIZE,
                                     id_of=rf.ds_id, name_of=rf.ds_name, sort_key=rf.ds_id, label="datasets.readback")
        if sum(1 for n in again["names"] if n == ds_name) != 1:
            raise OperatorRefused("dataset_readback_mismatch", "planned dataset name must appear exactly once")
        ds_obj = again["ids"][again["names"][ds_name]]
        ds_id = rf.ds_id(ds_obj)
        if accepted is not None and accepted["dataset_id"] != ds_id:
            raise OperatorRefused("dataset_create_result_mismatch", "readback dataset id differs from the accepted create response")
        if ds is not None and rf.ds_id(ds) != ds_id:
            raise OperatorRefused("dataset_readback_mismatch", "dataset id changed between enumeration and readback")
        emb = rf.ds_embedding(ds_obj)
        # (revision16) CRITICAL: observe the server-APPLIED parser_config via GET and verify the critical settings BEFORE any upload/parse and
        # BEFORE the success receipt. The receipt records the OBSERVED settings witness + its digest and the expected relationship — never a request hash
        # presented as observed. Wrong/missing -> controlled stop (no extra query / retry / cleanup).
        # (source25) typed @3 never enters the fresh-create readback branch (no dataset_created receipt may ever be written on the resume path)
        if not ds_receipts and v3 is None:
            applied = rf.dataset_config(ds_id)
            observed_cfg = dict(applied.get("parser_config")) if isinstance(applied.get("parser_config"), dict) else {}
            observed_cfg["parser_id"] = applied.get("parser_id")                      # must be OBSERVED on the server object (absent -> mismatch)
            try:
                witness = EXEC.verify_parser_readback(observed_cfg, EXEC.parser_wire_translation(plan))
            except EXEC.ExecutionRefused as e:
                self._receipt(plan_state, "dataset_created", {"dataset_id": ds_id, "name": ds_name, "embedding_model": emb, "embedding_model_planned": plan["index_identity"]["embedding_model"],
                               "parser_config_applied_observed": EXEC.digest(observed_cfg), "status": "parser_readback_mismatch", "mismatch": str(e.detail)[:160]})
                raise OperatorRefused("parser_readback_mismatch", str(e.detail)[:160]) from None
            self._receipt(plan_state, "dataset_created", {"dataset_id": ds_id, "name": ds_name, "embedding_model": emb, "embedding_model_planned": plan["index_identity"]["embedding_model"],
                           "parser_config_scoped_sent": EXEC.digest(EXEC.scoped_parser_config(plan)), "parser_config_applied_observed": witness["observed_subset"], "parser_config_applied_witness_sha256": witness["digest"],
                           "parser_expected_critical": witness["expected"], "parser_readback": "verified"})
        elif ds_receipts and ds_receipts[-1].get("dataset_id") != ds_id:
            raise OperatorRefused("owned_dataset_missing", "owned receipt binds another dataset id")
        if emb and emb != plan["index_identity"]["embedding_model"]:
            raise OperatorRefused("dataset_embedding_mismatch", f"existing={emb}")
        ds = rf.dataset(ds_id)
        if v3 is not None and not any(all(r.get(k) == v for k, v in ident.items()) for r in ds_receipts):
            # (source25, revision25) typed @3 resume: the SAME owned dataset (id bound by the authenticated doc, never by name) is verified LIVE — one raw config
            # GET whose digest must equal the root snapshot + parser readback, then exactly the three owned documents (no foreign / missing doc), one chunk per
            # document with the owned chunk_id and the owned content sha. ONE new CURRENT dataset_resumed_verified receipt records THIS verification (origin
            # lineage = r21 plan + the 13-receipt allowlist digest + root adoption sha). The origin upload/parse/chunk receipts keep their r21 identity and are
            # never re-issued as if they happened now.
            ds_receipts = ds_receipts + [self._verify_owned_three_resume(plan_state, gate, rf, ds, ds_id, ds_name, v3, permit, want)]
        return ds, ds_id

    def _verify_owned_chunk_readback(self, rf, ds, entries, chunked, *, docs):
        """Re-read owned content before consuming cached completion facts; this issues no mutation or new authority."""
        try:
            ds_id = rf.ds_id(ds)
            seen_docs, seen_chunks = set(), set()
            for k, entry in sorted(entries.items()):
                rec = chunked.get(k) or {}
                doc_id, chunk_id = rec.get("doc_id"), rec.get("chunk_id")
                if not doc_id or not chunk_id or doc_id in seen_docs or chunk_id in seen_chunks or rec.get("dataset_id") != ds_id:
                    raise OperatorRefused("chunk_ownership_mismatch", "completed receipts have missing, duplicate or mismatched physical identities")
                seen_docs.add(doc_id); seen_chunks.add(chunk_id)
                if any(rec.get(f) != entry.get(f) for f in ("content_sha256", "header_sha256", "body_sha256")):
                    raise OperatorRefused("chunk_ownership_mismatch", "completed receipt digests differ from the planned entry")
                item = docs["ids"].get(doc_id)
                # RfPort scopes this enumeration to the exact dataset handle. Some supported document shapes omit dataset_id; an explicit conflicting ID still refuses.
                if item is None or rf.doc_name(item) != doc_display_name(k) or str(getattr(item, "dataset_id", ds_id)) != ds_id:
                    raise OperatorRefused("chunk_ownership_mismatch", "the current document id, name or dataset differs from its owned receipt")
                if EXEC.run_state(item)[0] != "done":
                    raise OperatorRefused("parse_failed", "a previously completed document has an inconsistent current state")
                proof = EXEC.prove_one_chunk(item, lambda doc, page, page_size: rf.list_chunks(doc, page=page, page_size=page_size),
                                             expected_content_sha256=entry["content_sha256"], content_of=rf.chunk_content, id_of=rf.chunk_id)
                if proof["chunk_id"] != chunk_id:
                    raise OperatorRefused("chunk_ownership_mismatch", "the current chunk id differs from its owned receipt")
        except OperatorRefused:
            raise
        except EXEC.ExecutionRefused as e:
            raise _refuse(e, where="chunk_readback") from None
        except Exception as e:  # noqa: BLE001 — never expose remote content or adapter exception text
            raise OperatorRefused("chunk_readback_failed", type(e).__name__) from None


    def index(self, *, plan_state: dict, permit, stage: str, batches: list, records_by_key: dict, window: dict | None = None) -> dict:
        """IC4：RF 编排（dataset 预检 → create → upload → parse → 轮询 → 一评一 chunk 证明 → 批子集/累计 → index map），每个 mutation 前 gate。
        (source30) stage="window" 分派到 `_index_window`（计划冻结窗口的一个切片；独立窗口进度回执；从不写 full 回执；整体验收走 `prove_full`）。"""
        plan = plan_state["plan"]; cv, iv, ds_name = plan_state["corpus_version"], plan_state["index_version"], plan_state["dataset_name"]
        stage = stage or "full"
        if stage not in ("probe", "full", "window"):
            raise OperatorRefused("stage_invalid", stage)
        if stage == "window":
            return self._index_window(plan_state=plan_state, permit=permit, batches=batches, records_by_key=records_by_key, window=window or {})
        actions_needed = ("create_dataset", "upload", "parse", "load_index_map")
        stage_batches = [EXEC.probe_batch(batches, plan["probe"]["keys"])] if stage == "probe" else list(batches)   # probe = frozen plan keys only
        n_keys = sum(b["n_keys"] for b in stage_batches)
        gate, creation_plan_sha256 = self._permit(plan_state, permit, "create_dataset" if stage == "full" else "probe", stage=stage, n_keys=n_keys)   # scope gate BEFORE adapters: probe-only record → stage full refused here
        for a in actions_needed:
            if a not in (permit.get("allowed_actions") or []):
                raise OperatorRefused("permit_action_forbidden", f"index needs action {a}")
        self.A.require("rf", "writer_exec", "reader_exec", "receipt_store")
        self._prepare_receipt_store()
        writer_exec, reader_exec = self.A.metadata_executors(creation_plan_sha256)
        rf = self.A.rf
        want = {e["review_key"]: e for b in stage_batches for e in b["entries"]}
        ident = self._identity(plan_state)
        try:
            # 1) dataset 预检（只读）：同名 dataset 只有在 owned receipt 存在且 ID 一致时才复用；否则外来 → 拒绝
            # (revision19, ROOT-R18) the CURRENT owned dataset receipts are BOTH the fresh-create receipt and the v2 resume receipt: a repeated same-plan
            # run after a resumed_verified follows the normal owned path (existing upload receipts -> no duplicate upload/parse) and never re-bootstraps;
            # plan filtering / id consistency / missing-owned / foreign guards below apply unchanged to the combined (time-ordered) list.
            # (source27, F20) ownership list = CURRENT identity rows only; `_current_receipts` still validates ALL rows through `_receipts` first (foreign -> refused), and the
            # allowlisted historical r21 resumed row (verified, kept verbatim) can never stand in for THIS run's dataset proof.
            ds, ds_id = self._dataset_precheck(plan_state, permit, gate, rf, want, ident)   # (source30) step 1 extracted verbatim (see _dataset_precheck)
            # 2) 文档回执（owned）与既有文档枚举（只读；唯一实际 ID；同名不同 ID = 冲突）
            uploaded = {r["review_key"]: r for r in self._receipts(plan_state, "doc_uploaded")}
            parsed = {r["review_key"] for r in self._receipts(plan_state, "doc_parse_requested")}
            chunked = {r["review_key"]: r for r in self._receipts(plan_state, "doc_chunked")}

            def _enumerate():
                return EXEC.paginate_unique(lambda page, page_size: rf.list_documents(ds, page=page, page_size=EXEC.DOC_PAGE_SIZE), page_size=EXEC.DOC_PAGE_SIZE,
                                            id_of=rf.doc_id, name_of=rf.doc_name, sort_key=rf.doc_id, label="documents")
            docs = _enumerate()
            owned_ids = {r["doc_id"] for r in uploaded.values()}
            foreign = [i for i in docs["ids"] if i not in owned_ids]
            if foreign:
                raise OperatorRefused("foreign_existing_document", f"{len(foreign)} documents in the owned dataset have no upload receipt; never adopted")
            self._verify_owned_chunk_readback(rf, ds, {k: want[k] for k in want.keys() & chunked.keys()}, chunked, docs=docs)
            # 3) 上传缺失文档（每次 RPC 前 gate；display_name = m6r_<key>.txt；返回对象 .name 对比记录）
            todo_upload = [k for k in sorted(want) if k not in uploaded]
            self._require_known_uploads(plan_state, todo_upload)
            for i in range(0, len(todo_upload), EXEC.UPLOAD_DOCS_PER_CALL):
                group = todo_upload[i:i + EXEC.UPLOAD_DOCS_PER_CALL]
                returned = self._upload_group(plan_state, gate, rf, ds, group, want, records_by_key, owned_ids | set(docs["ids"]))
                for k, rec in returned.items():
                    owned_ids.add(rec["doc_id"])
                    uploaded[k] = rec
                    self._receipt(plan_state, "doc_uploaded", rec)
            # 4) 解析（每次 RPC 前 gate）
            intended = {r["review_key"] for r in self._current_receipts(plan_state, "doc_parse_intent")}
            for k in sorted(uploaded.keys() - parsed - chunked.keys()):
                if uploaded[k]["doc_id"] in docs["ids"]:
                    state, raw = EXEC.run_state(docs["ids"][uploaded[k]["doc_id"]])
                    if state in ("failed", "conflict"):
                        raise OperatorRefused("parse_failed", f"…{k[-6:]}: {raw} on resume")
                    if state != "pending" or raw not in ("UNSTART", "", "0"):
                        intended.add(k)
            todo_parse = [k for k in sorted(uploaded) if k not in parsed and k not in chunked and k not in intended]
            for i in range(0, len(todo_parse), EXEC.PARSE_DOCS_PER_CALL):
                group = todo_parse[i:i + EXEC.PARSE_DOCS_PER_CALL]
                gate.allow("parse")
                for k in group:
                    self._receipt(plan_state, "doc_parse_intent", {"review_key": k, "doc_id": uploaded[k]["doc_id"], "stage": stage, "status": "intent"})
                gate.allow("parse")
                rf.async_parse(ds, [uploaded[k]["doc_id"] for k in group])
                for k in group:
                    parsed.add(k); self._receipt(plan_state, "doc_parse_requested", {"review_key": k, "doc_id": uploaded[k]["doc_id"]})
            # 5) 轮询（只读；过期后仍可记录）→ 一评一 chunk 证明
            pending = [k for k in sorted(uploaded) if k not in chunked]
            failed = []
            deadline = self.A.monotonic() + EXEC.POLL_CAP_S
            while pending:
                gate.readonly("poll")
                docs = _enumerate()
                by_id = docs["ids"]
                still = []
                for k in pending:
                    d = by_id.get(uploaded[k]["doc_id"])
                    if d is None:
                        raise OperatorRefused("doc_missing_after_upload", f"…{k[-6:]}")
                    st, raw = EXEC.run_state(d)
                    if st == "done":
                        proof = EXEC.prove_one_chunk(d, lambda doc, page, page_size: rf.list_chunks(doc, page=page, page_size=page_size),
                                                     expected_content_sha256=want[k]["content_sha256"], content_of=rf.chunk_content, id_of=rf.chunk_id)
                        rec = {"review_key": k, "doc_id": uploaded[k]["doc_id"], "chunk_id": proof["chunk_id"], "dataset_id": rf.ds_id(ds), "content_sha256": proof["content_sha256"],
                               "header_sha256": want[k]["header_sha256"], "body_sha256": want[k]["body_sha256"], "run_raw": raw, "chunk_pages": proof["pages"]}
                        chunked[k] = rec; self._receipt(plan_state, "doc_chunked", rec)
                    elif st in ("failed", "conflict"):
                        failed.append(k); self._receipt(plan_state, "doc_parse_failed", {"review_key": k, "doc_id": uploaded[k]["doc_id"], "run_raw": raw})
                    else:
                        still.append(k)
                pending = still
                if pending:
                    if self.A.monotonic() >= deadline:
                        raise OperatorRefused("parse_timeout", f"{len(pending)} docs still pending after {EXEC.POLL_CAP_S}s")
                    self.A.sleep(EXEC.POLL_INTERVAL_S)
            if failed:
                raise OperatorRefused("parse_failed", f"{len(failed)} docs FAIL/CANCEL (e.g. …{failed[0][-6:]}); dataset left for root decision")
            # 6) 批子集 / 累计唯一 ID（枚举计数；不从 list-only 猜）
            docs = _enumerate()
            subsets = []
            for b in stage_batches:
                s = EXEC.verify_batch_subset(docs, b["keys"], doc_name_of_key=doc_display_name)
                if not set(s["ids"]) <= owned_ids:
                    raise OperatorRefused("batch_docs_unowned", f"batch {b['batch_index']}")
                subsets.append({"batch_index": b["batch_index"], **s})
            if docs["n"] != len(uploaded) or len(uploaded) != len(chunked):
                raise OperatorRefused("cumulative_count_mismatch", f"docs={docs['n']} uploaded={len(uploaded)} chunked={len(chunked)}")
            self._verify_owned_chunk_readback(rf, ds, want, chunked, docs=docs)
            # 7) index map（幂等 + 有界子批 ≤ 2000 keys/rows + 逐 key 回读；每个子批 mutation 前 gate；full 阶段再核整体 COUNT/DISTINCT == n）
            rows = [{"review_key": k, "order_id": want[k]["order_id"], "doc_id": chunked[k]["doc_id"], "chunk_id": chunked[k]["chunk_id"], "dataset_id": rf.ds_id(ds)} for k in sorted(want)]
            mp = EXEC.build_index_map_plan(plan, rows)
            try:
                mp_res = EXEC.apply_index_map(mp, writer_exec=writer_exec, reader_exec=reader_exec, guard=lambda cur: gate.allow("load_index_map"),
                                              require_exact_total=(stage == "full"))
            except EXEC.ExecutionRefused as e:                           # (B-5) the attempt state (completed sub-batches / inserted rows / failed position / mutation) is persisted before the refusal
                self._receipt(plan_state, "index_map_attempt_failed", {**(e.context or {}), "code": e.code, "dataset_id": rf.ds_id(ds), "batches": [b["batch_index"] for b in stage_batches]})
                raise
            map_keys = sorted(r[2] for r in mp["rows"])
            self._receipt(plan_state, "index_map_loaded", {"n_rows": mp_res["n_rows"], "count": mp_res["count"], "distinct": mp_res["distinct"], "batches": [b["batch_index"] for b in stage_batches],
                                                            "keys": map_keys, "keys_sha256": EXEC.digest(map_keys), "n_batches_plan": plan["inputs"]["n_batches"], "stage": stage, "probe_subset": stage == "probe",
                                                            "subbatch_max": mp_res["subbatch_max"], "subbatch_count": mp_res["subbatch_count"], "count_source": mp_res["count_source"],
                                                            "corpus_version": cv, "index_version": iv, "dataset_id": rf.ds_id(ds), "status": mp_res["status"],
                                                            "source_binding": {"corpus_manifest_sha256": plan["inputs"]["corpus_manifest_sha256"], "accepted_keys_sha256": plan["inputs"]["accepted_keys_sha256"], "execution_plan_sha256": plan_state["plan_file_sha256"]}})
            return {"status": "indexed_unpublished", "stage": stage, "dataset_id": rf.ds_id(ds), "n_docs_enumerated": docs["n"], "n_uploaded": len(uploaded), "n_chunked": len(chunked),
                    "subsets": subsets, "index_map": mp_res, "gate_log": gate.log, "published": False, "identity": ident}
        except OperatorRefused:
            raise
        except (EXEC.ExecutionRefused, META.MetadataRefused, AUTH.TrustRefused, PROV.ProvisioningRefused) as e:
            raise _refuse(e, where="index") from None
        except Exception as e:  # noqa: BLE001 — (revision14) unexpected bootstrap / RF / SDK exception -> CONTROLLED sanitized refusal + public partial receipt
            code = "index_bootstrap_failed"
            err = getattr(e, "code", None)
            det = type(e).__name__
            if isinstance(err, str) and err and err.replace("_", "").isalnum():
                code = err                                                   # a controlled code from any module instance passes through
                d = getattr(e, "detail", None)                                 # ...together with its OWN sanitized detail (controlled exceptions sanitize themselves; never str(e))
                if isinstance(d, str) and d and len(d) <= 240: det = d
            rec = {"code": code, "error_type": type(e).__name__, "detail": det, "status": "index_failed",
                   "partial_receipts": self._persisted_receipt_facts(),
                   "adapter_counts": dict(self.A.counts) if isinstance(getattr(self.A, "counts", None), dict) else None, "stage": stage}
            try:
                self._receipt(plan_state, "index_attempt_failed", rec)      # current plan / CV / IV identity added by _receipt; type/code only — never str(e)/args/bodies
            except Exception:  # noqa: BLE001 — receipt store unavailable: the refusal still propagates controlled
                pass
            raise OperatorRefused(code, det) from None

    # ---------------------------------------------------------------- window stage（source30, R2 第 5–7 页）
    def _require_known_uploads(self, plan_state: dict, keys: list) -> None:
        intents = self._current_receipts(plan_state, "doc_upload_intent")
        pending = {key for receipt in intents for key in receipt["keys"]}
        if pending.intersection(keys):
            raise OperatorRefused("upload_outcome_unknown", "a prior upload could still be present; incomplete visibility cannot authorize resending")

    def _upload_group(self, plan_state, gate, rf, ds, keys, entries, records, existing_ids, *, attempt=None):
        items = [{"display_name": doc_display_name(k), "blob": doc_bytes(entries[k], records[k])} for k in keys]
        intent = {
            "dataset_id": rf.ds_id(ds), "keys": list(keys), "attempt": attempt,
            "content_sha256": {k: entries[k]["content_sha256"] for k in keys},
        }
        gate.allow("upload")
        self._receipt(plan_state, "doc_upload_intent", {**intent, "request_sha256": EXEC.digest(intent)})
        gate.allow("upload")
        returned = rf.upload(ds, items)
        if len(returned) != len(keys):
            raise OperatorRefused("upload_count_mismatch", f"{len(returned)} != {len(keys)}")
        by_name, returned_ids = {}, set()
        for doc in returned:
            doc_id, name = rf.doc_id(doc), rf.doc_name(doc)
            if not doc_id or doc_id in returned_ids or doc_id in existing_ids or not name or name in by_name:
                raise OperatorRefused("upload_id_invalid", "upload returned duplicate or conflicting document IDs or display names")
            returned_ids.add(doc_id)
            by_name[name] = doc_id
        if set(by_name) != {doc_display_name(k) for k in keys}:
            raise OperatorRefused("upload_response_unverified", "returned document names differ from the requested group")
        receipts = {}
        for key in keys:
            name = doc_display_name(key)
            receipts[key] = {
                "review_key": key, "doc_id": by_name[name], "display_name": name, "returned_name": name,
                "name_differs": False, "content_sha256": entries[key]["content_sha256"],
                "content_bytes": entries[key]["content_bytes"], "association": "display_name_exact", "attempt": attempt,
            }
        return receipts

    def _window_proven_keys(self, plan_state: dict, batches: list) -> dict:
        """(source30) 累计归属集合（与"当前准许窗口"分开）：{window_id: {review_key}} —— 来自 CURRENT 身份、身份一致、verified 的 **window 阶段** index_map_loaded
        回执的 keys。每条回执的 keys 必须自洽（n_rows / keys_sha256）且是所属窗口键集的子集（越窗 → window_receipt_out_of_window）。只读回执，不读 DB。"""
        plan = plan_state["plan"]; W = plan["windows"]
        wkeys = {w["window_id"]: set(self._window_slice(plan, batches, w["window_id"])["keys"]) for w in W["windows"]}
        out = {w["window_id"]: set() for w in W["windows"]}
        for m in self._current_receipts(plan_state, "index_map_loaded"):
            if m.get("stage") != "window":
                continue
            wid = m.get("window_id")
            if wid not in out:
                raise OperatorRefused("window_receipt_unknown", f"window-stage receipt names window {wid!r} which is not in the plan")
            keys = m.get("keys")
            if not isinstance(keys, list) or not keys or not all(isinstance(key, str) for key in keys) or len(keys) != len(set(keys)) or type(m.get("n_rows")) is not int or len(keys) != m["n_rows"] or EXEC.digest(sorted(keys)) != m.get("keys_sha256"):
                raise OperatorRefused("window_receipt_invalid", f"window {wid}: receipt keys / n_rows / keys_sha256 are inconsistent")
            if not set(keys) <= wkeys[wid]:
                raise OperatorRefused("window_receipt_out_of_window", f"window {wid}: receipt carries keys outside the window")
            if m.get("status") not in ("loaded_unpublished", "resumed_verified") or m.get("verified") is not True or m.get("count") != len(keys) or m.get("distinct") != len(keys):
                raise OperatorRefused("window_receipt_invalid", f"window {wid}: receipt is not a verified complete-and-unique readback")
            if out[wid].intersection(keys):
                raise OperatorRefused("window_receipt_invalid", f"window {wid}: successful slice receipts overlap")
            out[wid].update(keys)
        return out

    @staticmethod
    def _window_slice(plan: dict, batches: list, window_id: str) -> dict:
        try:
            return EXEC.window_slice(plan, batches, window_id=window_id)
        except EXEC.ExecutionRefused as e:
            raise OperatorRefused(e.code, e.detail) from None

    def _window_control(self, plan_state: dict, permit, batches: list, window: dict) -> dict:
        """(source30) 窗口授权控制（任何 adapter 构造 / 任何写入之前）：① 计划冻结切片解析（EXEC.window_slice；允许缩小，绝不越出窗口）② 许可九键中的切片四键与本切片
        逐项相等、预算三键不超计划上限 ③ 前序窗口全部完成（累计归属集合 == 每窗键集）④ 后续窗口尚未开始 ⑤ 没有其它切片的在途尝试 ⑥ attempt == 1 + 该切片已开启的
        尝试数（每次开启都消耗一次预算，无论是否收尾；超过 max_attempts 由许可形状层先行拒绝）⑦ 切片全部键已归属 → window_already_complete（重跑只处理对账确认的缺口，
        绝不为同一批键再写一条回执）。返回切片 + attempt + 未收尾的旧尝试。"""
        plan = plan_state["plan"]; sl = self._window_slice(plan, batches, str(window.get("window_id")))
        try:
            sl = EXEC.window_slice(plan, batches, window_id=sl["window_id"], offset=(None if window.get("offset") is None else int(window["offset"])), n_keys=(None if window.get("n_keys") is None else int(window["n_keys"])))
        except (TypeError, ValueError):
            raise OperatorRefused("window_slice_invalid", "offset / n_keys must be integers") from None
        except EXEC.ExecutionRefused as e:
            raise OperatorRefused(e.code, e.detail) from None
        for k, v in (("scope_window_id", sl["window_id"]), ("scope_window_offset", sl["offset"]), ("scope_window_n_keys", sl["n_keys"]), ("scope_window_keys_sha256", sl["keys_sha256"])):
            if permit.get(k) != v:
                raise OperatorRefused("window_permit_mismatch", f"{k}: permit {permit.get(k)!r} != plan slice {v!r}")
        W = plan["windows"]
        for k, cap in (("scope_window_max_attempts", W["max_attempts_per_window"]), ("scope_window_reparse_budget", W["reparse_budget_max"]), ("scope_window_deadline_s", W["window_deadline_s_max"])):
            if int(permit.get(k, -1)) > int(cap):
                raise OperatorRefused("window_permit_mismatch", f"{k}: permit {permit.get(k)} exceeds the plan cap {cap}")
        order = [w["window_id"] for w in W["windows"]]; idx = order.index(sl["window_id"]); pred = order[idx - 1] if idx else ""
        if permit.get("scope_window_predecessor_id") != pred:
            raise OperatorRefused("window_permit_mismatch", f"scope_window_predecessor_id: permit {permit.get('scope_window_predecessor_id')!r} != plan predecessor {pred!r}")
        proven = self._window_proven_keys(plan_state, batches)
        for w in W["windows"][:idx]:
            if len(proven[w["window_id"]]) != int(w["n_keys"]):
                raise OperatorRefused("window_predecessor_incomplete", f"window {w['window_id']} has {len(proven[w['window_id']])}/{w['n_keys']} proven keys; the next window never starts")
        opened = self._current_receipts(plan_state, "window_attempt_opened"); progress = self._current_receipts(plan_state, "window_progress")

        def _same(o, p):
            return all(o.get(f) == p.get(f) for f in ("window_id", "offset", "n_keys", "attempt"))
        unclosed = [o for o in opened if not any(_same(o, p) for p in progress)]
        started = {o.get("window_id") for o in opened} | {m.get("window_id") for m in self._current_receipts(plan_state, "index_map_loaded") if m.get("stage") == "window"}
        others = [o for o in unclosed if not (o.get("window_id") == sl["window_id"] and o.get("offset") == sl["offset"] and o.get("n_keys") == sl["n_keys"])]
        if others:                                                      # an attempt that was opened and never closed is possibly still running: reported BEFORE the order check
            raise OperatorRefused("window_in_flight", f"window {others[0].get('window_id')} attempt {others[0].get('attempt')} (offset {others[0].get('offset')}) was opened and never closed; only one window attempt is in flight")
        later = [wid for wid in order[idx + 1:] if wid in started or proven[wid]]
        if later:
            raise OperatorRefused("window_out_of_order", f"later window {later[0]} already started/proven; windows run strictly in plan order")
        same = [o for o in opened if o.get("window_id") == sl["window_id"] and o.get("offset") == sl["offset"] and o.get("n_keys") == sl["n_keys"]]
        if set(sl["keys"]) <= proven[sl["window_id"]]:
            # (R2 第 5 页"窗口执行") a re-run of the same window only handles gaps confirmed by reconciliation: a slice whose every key is already proven has no gap —
            # nothing is re-uploaded, re-parsed or re-mapped (no second receipt for the same keys)
            raise OperatorRefused("window_already_complete", f"window {sl['window_id']} (offset {sl['offset']}, {sl['n_keys']} keys) is already fully proven; a re-run only handles reconciled gaps")
        remaining = [key for key in self._window_slice(plan, batches, sl["window_id"])["keys"] if key not in proven[sl["window_id"]]]
        prefix = int(sl["spec"]["n_keys"]) - len(remaining)
        if sl["offset"] != int(sl["spec"]["offset"]) + prefix:
            raise OperatorRefused("window_slice_not_contiguous", "a slice must start at the first unproven key of its window")
        opened_in_window = [o for o in opened if o.get("window_id") == sl["window_id"]]
        if len(opened_in_window) >= permit["scope_window_max_attempts"]:
            raise OperatorRefused("window_attempt_budget_exhausted", "changing the slice does not reset the window attempt budget")
        if any(max(sl["offset"], o["offset"]) < min(sl["offset"] + sl["n_keys"], o["offset"] + o["n_keys"]) and o not in same for o in opened_in_window):
            raise OperatorRefused("window_slice_overlap", "the slice overlaps an earlier attempt with different bounds")
        attempt = 1 + len(same)
        if int(permit.get("scope_window_attempt", -1)) != attempt:
            raise OperatorRefused("window_attempt_mismatch", f"permit attempt {permit.get('scope_window_attempt')} != expected {attempt} (1 + {len(same)} opened attempt(s) for this slice)")
        return {**sl, "attempt": attempt, "unclosed": [o for o in unclosed if o.get("window_id") == sl["window_id"] and o.get("offset") == sl["offset"] and o.get("n_keys") == sl["n_keys"]]}

    def _window_progress(self, plan_state: dict, base: dict, state: dict, status: str, code: str, t0) -> None:
        """窗口进度回执（独立于 index_map_loaded；任何结局都写一条；回执存储不可用时拒绝仍受控传播）。"""
        try:
            self._receipt(plan_state, "window_progress", {**base, **state, "status": status, "code": code, "elapsed_s": round(self.A.monotonic() - t0, 3),
                           "adapter_counts": dict(self.A.counts) if isinstance(getattr(self.A, "counts", None), dict) else None, "partial_receipts": self._persisted_receipt_facts()})
        except Exception:  # noqa: BLE001 — receipt store unavailable: the refusal still propagates controlled
            pass

    def _index_window(self, *, plan_state: dict, permit, batches: list, records_by_key: dict, window: dict) -> dict:
        """(source30, R2 第 5–6 页) 一个窗口切片的完整执行：控制（_window_control）→ 开启尝试回执 → dataset 预检（与 probe/full 同一 `_dataset_precheck`）→ 只读对账
        （上传回执 / 文档枚举 / 未留回执文档的隔离与内容证明）→ 上传（返回对象按 display_name 集合相等关联并核摘要，绝不信响应顺序）→ 解析（已确认可恢复的 FAIL 在预算内
        有界重解析；CANCEL 永不重提）→ 轮询（整窗时限内；FAIL/CANCEL 即使 progress>=1 也永不是成功）→ 切片子集 / 累计一致 → index map（子批 ≤ 2000、逐键回读；
        无 IN 总量只在 prove_full）→ window_progress completed。永不写 full 阶段回执；429 → window_rate_limited；时限到 → window_deadline_exceeded（停止新写入）；
        其它失败 → window_progress failed / unknown（先对账再决定，绝不自动认领）。
        (source32, W-PARSE-02) 解析请求是 intent：intent 回执先于 POST、确认回执后于 POST；远端已接受但客户端超时/崩溃的文档（无确认回执）在下一有效 attempt
        只读核验远端 run：RUNNING/WAITING/未知/DONE 绝不重提（有界只读等待后唯一 chunk 证明）；确证 FAIL 仅在明确 reparse 预算内重提；CANCEL 永不重提。"""
        plan = plan_state["plan"]; cv, iv = plan_state["corpus_version"], plan_state["index_version"]
        sl = self._window_control(plan_state, permit, batches, window)
        for a in ("create_dataset", "upload", "parse", "load_index_map"):
            if a not in (permit.get("allowed_actions") or []):
                raise OperatorRefused("permit_action_forbidden", f"window index needs action {a}")
        gate, _ = self._permit(plan_state, permit, "create_dataset", stage="window", n_keys=sl["n_keys"])   # scope gate BEFORE adapters: window scope only, cap == slice
        self.A.require("rf", "writer_exec", "reader_exec", "receipt_store")
        self._prepare_receipt_store()
        sl = self._window_control(plan_state, permit, batches, window)
        if self.A.preflight_profiles is not None:
            try:
                gate.allow("create_dataset")
                self.A.preflight_profiles()
            except (EXEC.ExecutionRefused, META.MetadataRefused, AUTH.TrustRefused, PROV.ProvisioningRefused) as e:
                raise _refuse(e, where="window.profile_preflight") from None
        base = {"window_id": sl["window_id"], "offset": sl["offset"], "n_keys": sl["n_keys"], "keys_sha256": sl["keys_sha256"], "attempt": sl["attempt"]}
        for o in sl["unclosed"]:                                       # a previous attempt of THIS slice never closed: recorded as UNKNOWN, reconciled read-only by this attempt
            self._receipt(plan_state, "window_progress", {**{f: o.get(f) for f in ("window_id", "offset", "n_keys", "keys_sha256", "attempt")}, "status": "unknown", "code": "attempt_never_closed",
                           "detail": "opened but never closed (process interrupted); reconciled read-only by the next attempt", "reconciled_by_attempt": sl["attempt"]})
        t0 = self.A.monotonic(); deadline = t0 + int(permit["scope_window_deadline_s"]); budget = int(permit["scope_window_reparse_budget"])
        self._receipt(plan_state, "window_attempt_opened", {**base, "started_at": datetime.now(timezone.utc).isoformat(), "deadline_s": int(permit["scope_window_deadline_s"]),
                       "predecessor_id": permit.get("scope_window_predecessor_id"), "max_attempts": int(permit["scope_window_max_attempts"]), "reparse_budget": budget})
        state = {"n_uploaded": 0, "n_chunked": 0, "n_mapped": 0, "unknowns": []}

        def _tick():                                                   # whole-window deadline: checked BEFORE every adapter call and every poll round
            if self.A.monotonic() >= deadline:
                raise OperatorRefused("window_deadline_exceeded", f"window {sl['window_id']} deadline {int(permit['scope_window_deadline_s'])}s reached; new writes stopped, read-only reconciliation only")
        rf = _DeadlineRf(self.A.rf, _tick)
        by_key = {e["review_key"]: e for b in batches for e in b["entries"]}
        want = {k: by_key[k] for k in sl["keys"]}; ident = self._identity(plan_state)
        try:
            ds, ds_id = self._dataset_precheck(plan_state, permit, gate, rf, want, ident)
            uploaded = {r["review_key"]: r for r in self._receipts(plan_state, "doc_uploaded")}
            parsed = {r["review_key"] for r in self._receipts(plan_state, "doc_parse_requested")}
            chunked = {r["review_key"]: r for r in self._receipts(plan_state, "doc_chunked")}
            prior_intents = self._receipts(plan_state, "doc_parse_intent")
            reserved = {r["review_key"] for r in prior_intents if r.get("reason") == "confirmed_recoverable_parse_failure"}
            reserved.update(r["review_key"] for r in self._receipts(plan_state, "doc_parse_retried"))

            def _enumerate():
                return EXEC.paginate_unique(lambda page, page_size: rf.list_documents(ds, page=page, page_size=EXEC.DOC_PAGE_SIZE), page_size=EXEC.DOC_PAGE_SIZE,
                                            id_of=rf.doc_id, name_of=rf.doc_name, sort_key=rf.doc_id, label="documents")
            docs = _enumerate()
            owned_ids = {r["doc_id"] for r in uploaded.values()}; planned = {doc_display_name(k): k for k in sl["keys"]}
            # (R2 第 6 页) unreceipted documents are QUARANTINED: adopted only with proof of identity (planned display name of a key of THIS slice) AND content digest
            # (parsed chunk content sha == planned content sha); anything else is refused — never claimed by name, never re-uploaded, never deleted, never a new dataset
            # classification and content proof are READ-ONLY and complete BEFORE any receipt is written: one unplanned or unproven document
            # refuses the whole reconciliation (nothing adopted, nothing re-uploaded); an adopted document is chunk-proven at once (never re-parsed)
            adopted = {}
            for i in [i for i in docs["ids"] if i not in owned_ids]:
                item = docs["ids"][i]; name = rf.doc_name(item); k = planned.get(name)
                if k is None or k in uploaded:
                    self._receipt(plan_state, "quarantined_document", {"doc_id": i, "display_name": name, "action": "quarantined", "reason": "not a planned document of this window", **base})
                    raise OperatorRefused("unreceipted_document", f"document {i} ({name}) has no upload receipt and is not a planned document of window {sl['window_id']}; quarantined, never claimed")
                st, raw = EXEC.run_state(item); proven = None
                if st == "done":
                    try:
                        proven = EXEC.prove_one_chunk(item, lambda doc, page, page_size: rf.list_chunks(doc, page=page, page_size=page_size), expected_content_sha256=want[k]["content_sha256"], content_of=rf.chunk_content, id_of=rf.chunk_id)
                    except EXEC.ExecutionRefused:
                        proven = None
                if proven is None:
                    self._receipt(plan_state, "quarantined_document", {"review_key": k, "doc_id": i, "display_name": name, "action": "quarantined", "reason": f"ownership not proven (run={raw})", **base})
                    raise OperatorRefused("unreceipted_document", f"document {i} ({name}) has no upload receipt and its content could not be proven (run={raw}); quarantined, never claimed or re-uploaded")
                adopted[i] = (k, proven, name, raw)
            for i, (k, proven, name, raw) in adopted.items():
                rec = {"review_key": k, "doc_id": i, "display_name": doc_display_name(k), "returned_name": name, "name_differs": name != doc_display_name(k), "content_sha256": want[k]["content_sha256"],
                       "content_bytes": want[k]["content_bytes"], "adoption": "unreceipted_content_proven", "adopted_by_attempt": sl["attempt"]}
                crec = {"review_key": k, "doc_id": i, "chunk_id": proven["chunk_id"], "dataset_id": rf.ds_id(ds), "content_sha256": proven["content_sha256"],
                        "header_sha256": want[k]["header_sha256"], "body_sha256": want[k]["body_sha256"], "run_raw": raw, "chunk_pages": proven["pages"], "attempt": sl["attempt"], "adoption": "unreceipted_content_proven"}
                uploaded[k] = rec; owned_ids.add(i); state["n_uploaded"] += 1; chunked[k] = crec; state["n_chunked"] += 1
                self._receipt(plan_state, "doc_uploaded", rec)
                self._receipt(plan_state, "doc_chunked", crec)
                self._receipt(plan_state, "quarantined_document", {"review_key": k, "doc_id": i, "display_name": name, "action": "adopted_content_proven", "chunk_id": proven["chunk_id"], "content_sha256": proven["content_sha256"], **base})
            self._verify_owned_chunk_readback(rf, ds, {k: want[k] for k in want.keys() & chunked.keys()}, chunked, docs=docs)
            # parse (source32, W-PARSE-02): a parse request is an INTENT whose outcome is unknown until the remote confirms it. Before any re-request the remote
            # run state of every uploaded-but-unconfirmed document of THIS slice is read (read-only; the enumeration above already lists it): a document requested
            # by an earlier attempt (intent or confirmation receipt of another attempt) is NEVER re-requested — RUNNING / WAITING / unknown / DONE -> bounded
            # read-only wait and the unique-chunk proof below; a confirmed remote FAIL is recorded and may be re-submitted ONLY inside the permit's explicit
            # re-parse budget (doc_parse_retried); CANCEL is never re-submitted. Only a document with no request of any attempt behind it is submitted normally
            # (fresh upload of this attempt, or an idle UNSTART document of an earlier attempt with no intent). The intent receipt is written BEFORE the POST,
            # the confirmation AFTER it returns: a timeout / crash in between leaves an unknown outcome, never a silent re-request.
            intents_prev = {r["review_key"] for r in prior_intents}
            todo_parse, await_remote, failed_recorded, retry, blocked = [], [], set(), [], set()
            for k in sl["keys"]:
                if k not in uploaded:
                    continue
                rec = uploaded[k]
                if k in chunked:
                    item = docs["ids"].get(rec["doc_id"])
                    if item is None or EXEC.run_state(item)[0] != "done":
                        raise OperatorRefused("parse_failed", f"…{k[-6:]}: a previously completed document has an inconsistent current state")
                    continue
                item = docs["ids"].get(rec["doc_id"])
                if item is None:
                    raise OperatorRefused("doc_missing_after_upload", f"…{k[-6:]}")
                st, raw = EXEC.run_state(item)
                if st in ("failed", "conflict"):
                    failed_recorded.add(k)
                    self._receipt(plan_state, "doc_parse_failed", {"review_key": k, "doc_id": rec["doc_id"], "run_raw": raw, "attempt": sl["attempt"], "observed": "before_any_parse_request_of_this_attempt"})
                    progress = EXEC.parse_progress(item)
                    if st == "failed" and raw == "FAIL" and progress is not None and progress < 1 and budget and k not in reserved and (k in parsed or k in intents_prev):
                        retry.append(k)
                    else:
                        blocked.add(k)
                elif st == "pending" and raw in ("UNSTART", "", "0") and k not in parsed and k not in intents_prev:
                    todo_parse.append(k)
                elif k not in parsed:
                    await_remote.append((k, raw))
                    self._receipt(plan_state, "doc_parse_intent", {"review_key": k, "doc_id": rec["doc_id"], "attempt": sl["attempt"], "status": "awaiting_remote", "outcome": "unknown",
                                                                    "remote_run": raw, "action": "no_resubmit_bounded_readonly_wait", "requested_by_attempt": rec.get("attempt")})
            if blocked:
                raise OperatorRefused("parse_failed", f"{len(blocked)} docs have failed, cancelled or conflicting states; no new parse request sent")
            # upload the missing documents of THIS slice: returned objects are associated by display_name (set equality + uniqueness), never by response order
            todo_upload = [k for k in sl["keys"] if k not in uploaded]
            self._require_known_uploads(plan_state, todo_upload)
            for i in range(0, len(todo_upload), EXEC.UPLOAD_DOCS_PER_CALL):
                group = todo_upload[i:i + EXEC.UPLOAD_DOCS_PER_CALL]
                _tick()
                returned = self._upload_group(plan_state, gate, rf, ds, group, want, records_by_key, owned_ids | set(docs["ids"]), attempt=sl["attempt"])
                for k, rec in returned.items():
                    todo_parse.append(k)
                    owned_ids.add(rec["doc_id"])
                    uploaded[k] = rec
                    state["n_uploaded"] += 1
                    self._receipt(plan_state, "doc_uploaded", rec)
            for i in range(0, len(todo_parse), EXEC.PARSE_DOCS_PER_CALL):
                group = todo_parse[i:i + EXEC.PARSE_DOCS_PER_CALL]
                _tick(); gate.allow("parse")
                for k in group:                                               # intent BEFORE the request: a crash / timeout after this line leaves an unknown outcome
                    self._receipt(plan_state, "doc_parse_intent", {"review_key": k, "doc_id": uploaded[k]["doc_id"], "attempt": sl["attempt"], "status": "intent", "outcome": "unknown", "action": "async_parse"})
                state["unknowns"] = list(group)
                _tick(); gate.allow("parse")
                rf.async_parse(ds, [uploaded[k]["doc_id"] for k in group])
                for k in group:
                    parsed.add(k); self._receipt(plan_state, "doc_parse_requested", {"review_key": k, "doc_id": uploaded[k]["doc_id"], "attempt": sl["attempt"], "confirmation": "remote_accepted"})
                state["unknowns"] = []
            for i in range(0, len(retry), EXEC.PARSE_DOCS_PER_CALL):
                group = retry[i:i + EXEC.PARSE_DOCS_PER_CALL]
                _tick(); gate.allow("parse")
                for k in group:
                    self._receipt(plan_state, "doc_parse_intent", {"review_key": k, "doc_id": uploaded[k]["doc_id"], "attempt": sl["attempt"], "status": "intent", "outcome": "unknown", "action": "async_parse",
                                                                   "reason": "confirmed_recoverable_parse_failure", "budget": budget})
                state["unknowns"] = list(group)
                _tick(); gate.allow("parse")
                rf.async_parse(ds, [uploaded[k]["doc_id"] for k in group])
                for k in group:
                    self._receipt(plan_state, "doc_parse_retried", {"review_key": k, "doc_id": uploaded[k]["doc_id"], "attempt": sl["attempt"], "previous_run_raw": "FAIL", "budget": budget, "reason": "confirmed_recoverable_parse_failure", "confirmation": "remote_accepted"})
                state["unknowns"] = []
            state["n_awaiting_remote"] = len(await_remote)                   # reconciled by the bounded read-only poll below, never re-requested
            # poll (read-only) within min(whole-window deadline, POLL_CAP_S); FAIL/CANCEL never counts as success even with progress >= 1.0 (EXEC.run_state order)
            pending = [k for k in sl["keys"] if k in uploaded and k not in chunked]; failed = []
            poll_deadline = min(deadline, self.A.monotonic() + int((plan.get("windows") or {}).get("poll_cap_s") or EXEC.WINDOW_POLL_CAP_S))   # per-window poll cap (< window deadline), frozen in the plan
            while pending:
                _tick(); gate.readonly("poll")
                docs = _enumerate(); by_id = docs["ids"]; still = []
                for k in pending:
                    d = by_id.get(uploaded[k]["doc_id"])
                    if d is None:
                        raise OperatorRefused("doc_missing_after_upload", f"…{k[-6:]}")
                    st, raw = EXEC.run_state(d)
                    if st == "done":
                        proof = EXEC.prove_one_chunk(d, lambda doc, page, page_size: rf.list_chunks(doc, page=page, page_size=page_size), expected_content_sha256=want[k]["content_sha256"], content_of=rf.chunk_content, id_of=rf.chunk_id)
                        rec = {"review_key": k, "doc_id": uploaded[k]["doc_id"], "chunk_id": proof["chunk_id"], "dataset_id": rf.ds_id(ds), "content_sha256": proof["content_sha256"],
                               "header_sha256": want[k]["header_sha256"], "body_sha256": want[k]["body_sha256"], "run_raw": raw, "chunk_pages": proof["pages"], "attempt": sl["attempt"]}
                        chunked[k] = rec; state["n_chunked"] += 1; self._receipt(plan_state, "doc_chunked", rec)
                    elif st in ("failed", "conflict"):
                        if k not in failed_recorded:                          # one failure receipt per key per attempt (never a success by progress >= 1.0)
                            failed_recorded.add(k); self._receipt(plan_state, "doc_parse_failed", {"review_key": k, "doc_id": uploaded[k]["doc_id"], "run_raw": raw, "attempt": sl["attempt"]})
                        if k not in failed:
                            failed.append(k)
                    else:
                        still.append(k)
                pending = still
                if pending:
                    if self.A.monotonic() >= deadline:
                        _tick()
                    if self.A.monotonic() >= poll_deadline:
                        state["unknowns"] = pending[:]
                        raise OperatorRefused("window_parse_timeout", f"{len(pending)} docs of window {sl['window_id']} still pending after {EXEC.POLL_CAP_S}s; parse_requested is never a success")
                    self.A.sleep(EXEC.POLL_INTERVAL_S)
            if failed:
                raise OperatorRefused("parse_failed", f"{len(failed)} docs FAIL/CANCEL (e.g. …{failed[0][-6:]}); dataset left for root decision")
            docs = _enumerate()
            s = EXEC.verify_batch_subset(docs, sl["keys"], doc_name_of_key=doc_display_name)
            if not set(s["ids"]) <= owned_ids:
                raise OperatorRefused("batch_docs_unowned", f"window {sl['window_id']} slice")
            if docs["n"] != len(uploaded) or len(uploaded) != len(chunked):
                raise OperatorRefused("cumulative_count_mismatch", f"docs={docs['n']} uploaded={len(uploaded)} chunked={len(chunked)}")
            self._verify_owned_chunk_readback(rf, ds, want, chunked, docs=docs)
            rows = [{"review_key": k, "order_id": want[k]["order_id"], "doc_id": chunked[k]["doc_id"], "chunk_id": chunked[k]["chunk_id"], "dataset_id": rf.ds_id(ds)} for k in sl["keys"]]
            mp = EXEC.build_index_map_plan(plan, rows)
            try:
                mp_res = EXEC.apply_index_map(mp, writer_exec=self.A.writer_exec, reader_exec=self.A.reader_exec, guard=lambda cur: (_tick(), gate.allow("load_index_map")), require_exact_total=False)
            except EXEC.ExecutionRefused as e:
                self._receipt(plan_state, "index_map_attempt_failed", {**(e.context or {}), "code": e.code, "dataset_id": rf.ds_id(ds), "stage": "window", **base})
                raise
            state["n_mapped"] = mp_res["n_rows"]
            batch_of = {e["review_key"]: b["batch_index"] for b in batches for e in b["entries"]}
            self._receipt(plan_state, "index_map_loaded", {"n_rows": mp_res["n_rows"], "count": mp_res["count"], "distinct": mp_res["distinct"], "batches": sorted({batch_of[k] for k in sl["keys"]}),
                           "keys": list(sl["keys"]), "keys_sha256": sl["keys_sha256"], "n_batches_plan": plan["inputs"]["n_batches"], "stage": "window", "probe_subset": False,
                           "window_id": sl["window_id"], "window_offset": sl["offset"], "window_n_keys_spec": sl["spec"]["n_keys"], "window_shrunk": sl["n_keys"] != sl["spec"]["n_keys"], "attempt": sl["attempt"], "verified": True,
                           "subbatch_max": mp_res["subbatch_max"], "subbatch_count": mp_res["subbatch_count"], "count_source": mp_res["count_source"], "corpus_version": cv, "index_version": iv,
                           "dataset_id": rf.ds_id(ds), "status": mp_res["status"], "source_binding": {"corpus_manifest_sha256": plan["inputs"]["corpus_manifest_sha256"], "accepted_keys_sha256": plan["inputs"]["accepted_keys_sha256"], "execution_plan_sha256": plan_state["plan_file_sha256"]}})
            proven = self._window_proven_keys(plan_state, batches)
            self._window_progress(plan_state, base, {**state, "cumulative_proven": {w: len(ks) for w, ks in proven.items()}, "window_complete": len(proven[sl["window_id"]]) == int(sl["spec"]["n_keys"]),
                            "index_map": {k: mp_res[k] for k in ("n_rows", "count", "distinct", "subbatch_count", "count_source", "status")}, "dataset_id": rf.ds_id(ds)}, "completed", "ok", t0)
            return {"status": "indexed_unpublished", "stage": "window", **base, "dataset_id": rf.ds_id(ds), "n_docs_enumerated": docs["n"], "n_uploaded_total": len(uploaded), "n_chunked_total": len(chunked),
                    "n_uploaded": state["n_uploaded"], "n_chunked": state["n_chunked"], "n_mapped": state["n_mapped"], "subsets": [{"window_id": sl["window_id"], **s}], "index_map": mp_res, "gate_log": gate.log,
                    "published": False, "identity": ident, "cumulative_proven": {w: len(ks) for w, ks in proven.items()}}
        except OperatorRefused as e:
            status = {"window_deadline_exceeded": "deadline_exceeded", "window_rate_limited": "rate_limited_429", "window_parse_timeout": "parse_timeout", "parse_timeout": "parse_timeout"}.get(e.code, "failed")
            self._window_progress(plan_state, base, state, status, e.code, t0)
            raise
        except (EXEC.ExecutionRefused, META.MetadataRefused, AUTH.TrustRefused, PROV.ProvisioningRefused) as e:
            self._window_progress(plan_state, base, state, "failed", str(getattr(e, "code", type(e).__name__)), t0)
            raise _refuse(e, where="index_window") from None
        except Exception as e:  # noqa: BLE001 — adapter / SDK exception -> controlled sanitized refusal; 429 recorded separately, unknown outcomes never claimed
            if EXEC.is_rate_limited(e):
                self._window_progress(plan_state, base, state, "rate_limited_429", "window_rate_limited", t0)
                raise OperatorRefused("window_rate_limited", "adapter rate-limited (429); window stopped, no new writes, nothing claimed") from None
            code = "window_attempt_failed"; det = type(e).__name__
            err = getattr(e, "code", None)
            if isinstance(err, str) and err and err.replace("_", "").isalnum():
                d = getattr(e, "detail", None)
                if isinstance(d, str) and d and len(d) <= 240: det = d
            self._window_progress(plan_state, base, state, "unknown", code, t0)
            try:
                self._receipt(plan_state, "index_attempt_failed", {"code": code, "error_type": type(e).__name__, "detail": det, "status": "window_failed", "stage": "window", **base,
                               "partial_receipts": self._persisted_receipt_facts(), "adapter_counts": dict(self.A.counts) if isinstance(getattr(self.A, "counts", None), dict) else None})
            except Exception:  # noqa: BLE001
                pass
            raise OperatorRefused(code, det) from None

    def prove_full(self, *, plan_state: dict, permit, batches: list) -> dict:
        """(source30, R2 第 5 页"整体验收") 全量逐键对账 → 一条 full_index_proof 回执（status proved_unpublished）。只读：不调 RF、不写 DB，只写这一条回执。
        条件：① 计划含冻结 windows 节 ② 每个窗口完成（累计归属集合 == 每窗键集；并集 == all_keys 摘要）③ doc_chunked 回执恰好覆盖全部计划键、一评一 chunk、content sha 等于计划条目、
        同一 dataset ④ 由回执重建映射行 → EXEC.verify_index_map_full：每个子批逐键回读 + 无 IN 的 COUNT/DISTINCT 总量 == n_rows。缺/多/截断/伪造 → 拒绝，不写证明。
        许可：计划/CV/IV 绑定 + 动作 + 已批准范围必须准许 full 阶段（窗口许可只覆盖本窗切片，不能跑全量证明；gate.readonly 核有效期）；发布权限独立（release 另核 authority），绝不复用 index(full) 的写入。"""
        plan = plan_state["plan"]
        if not isinstance(plan.get("windows"), dict):
            raise OperatorRefused("window_plan_missing", "prove_full needs a plan with a frozen windows section (legacy full-stage releases keep the legacy path)")
        all_keys = sorted({k for b in batches for k in b["keys"]}); W = plan["windows"]
        # the full proof reads EVERY key of the plan: only a record whose approved scope admits the full stage may run it (a window permit covers its slice only)
        gate, creation_plan_sha256 = self._permit(plan_state, permit, "load_index_map", stage="full", n_keys=len(all_keys))
        self.A.require("reader_exec", "receipt_store")
        self._prepare_receipt_store()
        gate.readonly("prove_full")
        _, reader_exec = self.A.metadata_executors(creation_plan_sha256)
        if len(all_keys) != int(W["total_keys"]) or EXEC.digest(all_keys) != W["all_keys_sha256"]:
            raise OperatorRefused("window_plan_mismatch", "batch keys do not match the plan's frozen window union")
        proven = self._window_proven_keys(plan_state, batches)
        for w in W["windows"]:
            if len(proven[w["window_id"]]) != int(w["n_keys"]):
                raise OperatorRefused("release_incomplete", f"window {w['window_id']} has {len(proven[w['window_id']])}/{w['n_keys']} proven keys; the full proof is never partial")
        if set().union(*proven.values()) != set(all_keys):
            raise OperatorRefused("release_incomplete", "the proven window union differs from the plan keys")
        chunks = self._receipts(plan_state, "doc_chunked")
        chunked = {r["review_key"]: r for r in chunks}
        if len(chunks) != len(chunked) or len({r.get("doc_id") for r in chunks}) != len(chunks) or len({r.get("chunk_id") for r in chunks}) != len(chunks):
            raise OperatorRefused("release_incomplete", "duplicate review, document or chunk identity in proof receipts")
        entries = {e["review_key"]: e for b in batches for e in b["entries"]}
        if set(chunked) != set(all_keys):
            raise OperatorRefused("release_incomplete", f"chunk receipts {len(chunked)} != plan keys {len(all_keys)}")
        ds_ids = {r.get("dataset_id") for r in chunked.values()}
        if len(ds_ids) != 1 or not next(iter(ds_ids)):
            raise OperatorRefused("release_incomplete", "chunk receipts must span exactly one dataset")
        for k in all_keys:
            r = chunked[k]
            if r.get("content_sha256") != entries[k]["content_sha256"] or not r.get("chunk_id") or not r.get("doc_id"):
                raise OperatorRefused("release_incomplete", f"chunk receipt for …{k[-6:]} differs from the plan entry")
        rows = [{"review_key": k, "order_id": entries[k]["order_id"], "doc_id": chunked[k]["doc_id"], "chunk_id": chunked[k]["chunk_id"], "dataset_id": chunked[k]["dataset_id"]} for k in all_keys]
        mp = EXEC.build_index_map_plan(plan, rows)
        try:
            total = EXEC.verify_index_map_full(mp, reader_exec=reader_exec)
        except EXEC.ExecutionRefused as e:
            raise OperatorRefused(e.code, f"prove_full: {e.detail}") from None
        rec = {"n_rows": total["n_rows"], "count": total["count"], "distinct": total["distinct"], "subbatch_count": total["subbatch_count"], "count_source": total["count_source"], "verified": True,
               "all_keys_sha256": W["all_keys_sha256"], "n_keys": len(all_keys), "n_windows": int(W["n_windows"]), "windows": {w["window_id"]: len(proven[w["window_id"]]) for w in W["windows"]},
               "dataset_id": next(iter(ds_ids)), "status": "proved_unpublished", "corpus_version": plan_state["corpus_version"], "index_version": plan_state["index_version"],
               "source_binding": {"corpus_manifest_sha256": plan["inputs"]["corpus_manifest_sha256"], "accepted_keys_sha256": plan["inputs"]["accepted_keys_sha256"], "execution_plan_sha256": plan_state["plan_file_sha256"]}}
        self._receipt(plan_state, "full_index_proof", rec)
        return {"status": "proved_unpublished", **rec, "identity": self._identity(plan_state), "gate_log": gate.log, "published": False}

    # ---------------------------------------------------------------- release（post-GET）
    def release(self, *, plan_state: dict, authority: dict, release_root: Path) -> dict:
        """IC6：receipts → payload（实际 ID）→ 锚定 release authority（tuple 绑定 payload 摘要）→ binding/manifest/pointer → full64 版本目录（原子、不可覆盖）→ 读者侧重放校验。
        (source32, W-PROOF-01) 窗口计划：自洽的 full_index_proof 回执只是本地声明；写任何版本/指针之前 release 自己经 reader_exec 逐键 + 无 IN 精确总量重读整表
        （同 prove_full），实测记录冻结进 binding；authority 在读前批准（无效/过期/未锚定 → 零适配器 IO 拒绝）并在写前重验。旧非窗口协议不变。"""
        self._require_legacy_route(plan_state, authority)
        plan = plan_state["plan"]; cv, iv = plan_state["corpus_version"], plan_state["index_version"]
        self.A.require("receipt_store", "publish_version")
        if not isinstance(authority, dict) or authority.get("record_type") != CANONICAL["authority_record_type"]:
            raise OperatorRefused("authority_required", "post-GET release needs an anchored release authority record")
        if not getattr(self, "_entries", None):
            raise OperatorRefused("entries_unbound", "call bind_entries(batches) with the frozen batch files before release")
        self._prepare_receipt_store()
        ds = self._dataset_receipts(plan_state); chunked = self._receipts(plan_state, "doc_chunked")   # created ∪ authenticated resumed (same id + complete origin lineage)
        maps = self._receipts(plan_state, "index_map_loaded"); loaded = self._receipts(plan_state, "load_batch")
        if not ds or not chunked:
            raise OperatorRefused("receipts_incomplete", "dataset/chunk receipts missing")
        n_total = plan["inputs"]["n_accepted"]; n_batches = plan["inputs"]["n_batches"]
        # (R7-F1) coverage is derived by IDENTITY, never by summing attempts: the staged plan keeps probe-stage (≤3 keys of batch 0) and full-stage
        # index_map_loaded receipts in ONE durable store, so a raw sum would count N+3. A receipt counts only if it is a complete, verified full-stage
        # coverage set for THIS plan/CV/IV/dataset (status loaded_unpublished|resumed_verified, count == distinct == n_rows == len(keys), keys unique, batches
        # == all plan batches). Multiple such receipts (repeated full / resume) must AGREE on the key set (idempotent), otherwise coverage_conflict.
        # A receipt is classified by what it CLAIMS: a receipt that claims the full stage (stage=full or probe_subset=false) but is incomplete/inconsistent is a
        # FORGED or TRUNCATED full receipt → refused even if a genuine complete receipt exists (never silently ignored). Only genuine probe-subset attempts
        # (probe_subset=true, ≤ probe-size keys of batch 0) or legacy unlabelled partial attempts are tolerated as non-counting history.
        chunked_keys = {r["review_key"] for r in chunked}
        if len(chunked_keys) != len(chunked) or chunked_keys != set(self._entries):
            raise OperatorRefused("release_incomplete", f"chunked={len(chunked)} distinct={len(chunked_keys)} entries={len(self._entries)} (chunk receipts must cover every planned key exactly once)")
        probe_n = len(plan["probe"]["keys"]) if isinstance(plan.get("probe"), dict) and isinstance(plan["probe"].get("keys"), list) else 0
        full_sets, partial = [], []
        W = plan.get("windows") if isinstance(plan.get("windows"), dict) else None
        for m in maps:
            ident_ok = m.get("dataset_id") == next(iter({r["dataset_id"] for r in ds})) and m.get("index_version") in (None, iv) and m.get("corpus_version") in (None, cv)
            keys = m.get("keys") or []
            counts_ok = isinstance(m.get("n_rows"), int) and m.get("count") == m["n_rows"] and m.get("distinct") == m["n_rows"] and len(keys) == m["n_rows"] and len(set(keys)) == len(keys)
            if m.get("status") not in ("loaded_unpublished", "resumed_verified") or not ident_ok:
                raise OperatorRefused("release_incomplete", f"index_map_loaded receipt with status {m.get('status')} / foreign identity cannot be used")
            is_window = m.get("stage") == "window"
            claims_full = (not is_window) and (m.get("stage") == "full" or m.get("probe_subset") is False or ("stage" not in m and "probe_subset" not in m))
            batches_ok = sorted(m.get("batches") or []) == list(range(n_batches))
            complete = batches_ok and counts_ok and set(keys) == chunked_keys
            if complete:
                full_sets.append(frozenset(keys)); continue
            if is_window:
                # (source30, R2 第 5 页) a window-stage receipt NEVER claims the full stage and never counts here: the window union is proved by the full_index_proof
                # below. An inconsistent window receipt (counts / verified flag) is forged or truncated window coverage -> refused even if a genuine proof exists.
                if not counts_ok or m.get("verified") is not True or m.get("count") != len(keys):
                    raise OperatorRefused("release_incomplete", f"a window-stage index_map_loaded receipt is inconsistent (counts={m.get('count')}/{m.get('distinct')}/{m.get('n_rows')} keys={len(keys)}); forged or truncated window coverage is refused")
                partial.append({"window_id": m.get("window_id"), "n_rows": m.get("n_rows"), "status": m.get("status"), "stage": "window"})   # non-counting history
                continue
            if claims_full:
                # a receipt CLAIMING the full stage that is not complete is never tolerated as history. Classification:
                #   * counts/batches inconsistent, or keys outside the planned key set → forged/truncated full coverage → release_incomplete
                #   * planned keys only, consistent counts, but a different proper subset than the probe rule → conflicting full coverage → coverage_conflict
                if not counts_ok or not set(keys) <= chunked_keys or (set(keys) == chunked_keys and not batches_ok):
                    raise OperatorRefused("release_incomplete", f"a full-stage index_map_loaded receipt is inconsistent (counts={m.get('count')}/{m.get('distinct')}/{m.get('n_rows')} keys={len(keys)} batches={m.get('batches')}); forged or truncated full coverage is refused")
                raise OperatorRefused("coverage_conflict", f"full-stage index_map_loaded receipts disagree on the verified key set (a claiming receipt covers only {len(keys)} of {len(chunked_keys)} planned keys)")
            partial.append({"batches": m.get("batches"), "n_rows": m.get("n_rows"), "status": m.get("status")})   # genuine probe-subset attempt: non-counting history
        if W is not None:
            # (source30, R2 第 5 页"整体验收") window plan: the complete proof is ONLY the full_index_proof receipt written by prove_full after every window
            # completed and the WHOLE map was re-read key by key with a no-IN exact total. No full-stage receipt may exist beside it (the proof never reuses an
            # index(full) write); the proof must bind this plan file / CV / IV / dataset and the frozen window union; and the window coverage must still be
            # complete NOW (a window re-run after the proof invalidates it). Missing / extra / truncated / forged -> release_incomplete, never partial.
            if full_sets:
                raise OperatorRefused("release_incomplete", "a full-stage index_map_loaded receipt cannot stand beside a window plan: the full proof is prove_full, never an index(full) write")
            proofs = self._current_receipts(plan_state, "full_index_proof")
            if not proofs:
                raise OperatorRefused("release_incomplete", f"full_index_proof missing: {len(partial)} window receipts are never a full coverage; run prove-full after every window completed")
            ds0 = next(iter({r["dataset_id"] for r in ds})); want_windows = {w["window_id"]: int(w["n_keys"]) for w in W["windows"]}
            consistent = [r for r in proofs if r.get("verified") is True and r.get("status") == "proved_unpublished" and r.get("all_keys_sha256") == W["all_keys_sha256"]
                          and r.get("n_keys") == int(W["total_keys"]) and r.get("n_rows") == int(W["total_keys"]) and r.get("count") == r.get("distinct") == r.get("n_rows")
                          and r.get("n_windows") == int(W["n_windows"]) and r.get("windows") == want_windows and r.get("dataset_id") == ds0
                          and (r.get("source_binding") or {}).get("execution_plan_sha256") == plan_state["plan_file_sha256"]]
            if not consistent:
                raise OperatorRefused("release_incomplete", "full_index_proof receipts do not match the plan's frozen window union / dataset / plan file (missing, truncated or forged proof)")
            if len(consistent) != len(proofs):
                # (source32, W-PROOF-01) a second proof receipt of the current identity that contradicts the frozen union is evidence of a tampered / truncated
                # store; it is never hidden behind a consistent one
                bad = [{k: r.get(k) for k in ("status", "verified", "n_keys", "n_rows", "count", "distinct", "n_windows")} for r in proofs if r not in consistent][:3]
                raise OperatorRefused("release_incomplete", f"a full_index_proof receipt contradicts the plan's frozen window union beside a consistent proof {json.dumps(bad, sort_keys=True, default=str)[:200]}; contradictory proof evidence is never hidden")
            proven = self._window_proven_keys(plan_state, [{"keys": list(chunked_keys)}])
            if any(len(proven[w["window_id"]]) != int(w["n_keys"]) for w in W["windows"]):
                raise OperatorRefused("release_incomplete", "window coverage changed after the full proof (a window is no longer complete); run prove-full again")
        elif not full_sets:
            raise OperatorRefused("release_incomplete", f"no complete verified full-stage index coverage: n={n_total} probe/partial receipts={partial}")
        if len(set(full_sets)) > 1:                                 # repeated full / resume receipts must AGREE (frozenset equality; identical sets are idempotent)
            raise OperatorRefused("coverage_conflict", "repeated full-stage index_map_loaded receipts disagree on the verified key set")
        if len({r["batch_index"] for r in loaded if r.get("status") in ("loaded_unpublished", "resumed_verified")}) != n_batches:
            raise OperatorRefused("release_incomplete", "not all batches have loaded receipts")
        dataset_ids = {r["dataset_id"] for r in ds} | {r["dataset_id"] for r in chunked if r.get("dataset_id")} | {r["dataset_id"] for r in maps}
        if len(dataset_ids) != 1:
            raise OperatorRefused("release_invalid", "receipts bind more than one dataset_id")
        dataset_id = dataset_ids.pop()
        if any(r.get("dataset_id") not in (None, dataset_id) for r in chunked):
            raise OperatorRefused("release_invalid", "chunk receipts bind a different dataset")
        by_key = {r["review_key"]: r for r in chunked}
        for r in chunked:                                             # 每条 chunk 回执的 content sha 必须等于计划批条目
            if r.get("content_sha256") != self._entry_sha(plan, r["review_key"]):
                raise OperatorRefused("release_invalid", f"…{r['review_key'][-6:]}: chunk content sha != planned entry")
        payload = EXEC.release_payload(corpus_version=cv, index_version=iv, dw_parent=plan["index_identity"]["dw_parent"], dataset_id=dataset_id,
                                       doc_map={k: r["doc_id"] for k, r in by_key.items()}, chunk_map={k: r["chunk_id"] for k, r in by_key.items()},
                                       metadata_binding={"db": plan["new_db"], "map_table": next(t for t in plan["tables"] if "map" in t), "rows": n_total, "index_version": iv},
                                       source_binding={"corpus_manifest_sha256": plan["inputs"]["corpus_manifest_sha256"], "accepted_keys_sha256": plan["inputs"]["accepted_keys_sha256"],
                                                       "sanitized_reviews_sha256": plan["inputs"]["sanitized_reviews_sha256"], "raw_source_data_version": plan["inputs"]["raw_source_data_version"],
                                                       "index_identity_sha256": EXEC.digest(plan["index_identity"]), "execution_plan_sha256": plan_state["plan_file_sha256"]})
        pd = EXEC.release_payload_digest(payload)
        if authority.get("release_payload_sha256") != pd:
            raise OperatorRefused("release_payload_mismatch", f"authority binds {str(authority.get('release_payload_sha256'))[:12]} != actual payload {pd[:12]}")
        physical = None
        if W is not None:
            # (source32, W-PROOF-01) a self-consistent full_index_proof receipt is a LOCAL CLAIM, never the trusted full evidence: a forged receipt with current
            # identity fields passes the consistency filter above, so before anything is written the release itself re-reads the WHOLE map through the read
            # executor — every planned key by equality (no IN list) and the no-IN exact COUNT/DISTINCT — exactly like prove_full. Missing / extra / tampered rows
            # refuse the release (0 version / pointer writes); the measured record is frozen into the binding (binding_sha256 covers it), so what is published is the
            # readback physically observed at release time, never a recomputable local hash. The authority is approved BEFORE this read (an invalid, unanchored or
            # expired authority is refused with zero adapter IO) and re-approved immediately before the write. Legacy (non-window) plans keep their signed protocol.
            try:
                auth_sha = self.trust.approve_authority(authority, now=self.A.clock())
            except AUTH.TrustRefused as e:
                raise _refuse(e, where="release") from None
            self.A.require("reader_exec")
            rows = [{"review_key": k, "order_id": self._entries[k]["order_id"], "doc_id": by_key[k]["doc_id"], "chunk_id": by_key[k]["chunk_id"], "dataset_id": dataset_id} for k in sorted(by_key)]
            try:
                physical = EXEC.verify_index_map_full(EXEC.build_index_map_plan(plan, rows), reader_exec=self.A.reader_exec)
            except EXEC.ExecutionRefused as e:
                raise OperatorRefused("release_physical_proof_failed", f"release-time full readback: {e.code}: {e.detail}") from None
            if physical["count"] != physical["distinct"] or physical["count"] != n_total or physical["n_rows"] != n_total:
                raise OperatorRefused("release_physical_proof_failed", f"release-time full readback count={physical['count']} distinct={physical['distinct']} rows={physical['n_rows']} != planned {n_total}")
            physical = {**physical, "dataset_id": dataset_id, "n_keys": n_total, "all_keys_sha256": W["all_keys_sha256"], "release_payload_sha256": pd, "source": "release_time_full_readback"}
        try:
            auth_sha = self.trust.approve_authority(authority, now=self.A.clock())   # re-verified immediately before the write (never widened)
            binding = {**payload, "release_payload_sha256": pd}
            if physical is not None:
                binding["physical_full_proof"] = physical
            binding["binding_sha256"] = EXEC.digest(binding)
            version = EXEC.release_version(index_version=iv, release_payload_sha256=pd, auth_sha256=REL.authority_sha256(authority))
            manifest = {"kind": "index", "version": version, "corpus_version": cv, "index_version": iv, "dataset_name": plan_state["dataset_name"], "dataset_id": dataset_id,
                        "target": {"db": plan["new_db"], "tables": list(plan["tables"])}, "n_indexed": n_total, "dw_parent": payload["dw_parent"], "release_payload_sha256": pd}
            written = REL.write_version(Path(release_root), kind="index", version=version, manifest=manifest, authority=authority, binding=binding, trust=self.trust, now=self.A.clock())
            v = REL.read_version(Path(release_root), kind="index", version=version)
            verified = EXEC.verify_release_against_authority(payload, authority=authority, trust=self.trust, binding=v["binding"], pointer=v["pointer"], manifest=v["manifest"], now=self.A.clock())
        except OperatorRefused:
            raise
        except (REL.ReleaseRefused, EXEC.ExecutionRefused, META.MetadataRefused, AUTH.TrustRefused, PROV.ProvisioningRefused) as e:
            raise _refuse(e, where="release") from None
        self._receipt(plan_state, "published", {"release_version": version, "dir": written["dir"], "status": written.get("status"), "manifest_sha256": written["manifest_sha256"],
                                                 "binding_sha256": verified["binding_sha256"], "release_payload_sha256": pd, "auth_sha256": auth_sha, "activation": "NONE (no current pointer moved; B5 decides)",
                                                 "physical_full_readback": ({k: physical[k] for k in ("n_rows", "count", "distinct", "subbatch_count")} if physical else None)})
        return {"status": written.get("status", "published"), "release_version": version, "dir": written["dir"], "release_payload_sha256": pd, "binding_sha256": verified["binding_sha256"],
                "manifest_sha256": written["manifest_sha256"], "auth_sha256": auth_sha, "verified": verified["verified"], "activation": False, "physical_full_proof": physical}

    def _entry_sha(self, plan: dict, review_key: str) -> str | None:
        return (getattr(self, "_entries", None) or {}).get(review_key, {}).get("content_sha256")

    def bind_entries(self, batches: list) -> None:
        """release 前绑定计划批条目（content sha）；由调用方从冻结批文件提供（已由 verify_plan_inputs 核过文件 SHA）。"""
        self._entries = {e["review_key"]: e for b in batches for e in b["entries"]}

    # ---------------------------------------------------------------- spot check（854；只读；后续独立步骤）
    def spot_check(self, *, plan_state: dict, batches: list, records_by_key: dict, keys: list | None = None) -> dict:
        self._require_legacy_route(plan_state)
        plan = plan_state["plan"]
        self.A.require("receipt_store")
        chunked = {r["review_key"]: r for r in self._receipts(plan_state, "doc_chunked")}
        all_keys = sorted(e["review_key"] for b in batches for e in b["entries"])
        sample = keys or EXEC.spot_check_keys(all_keys, seed=plan.get("spot_check", {}).get("seed", "m6-spot-check-v1"))
        failures, checked = [], 0
        entries = {e["review_key"]: e for b in batches for e in b["entries"]}
        for k in sample:
            e, r, rec = entries.get(k), chunked.get(k), records_by_key.get(k)
            if not e or not r or not rec:
                failures.append({"review_key": k, "why": "missing entry/chunk receipt/record"}); continue
            checked += 1
            if r.get("content_sha256") != e["content_sha256"] or r.get("header_sha256") != e["header_sha256"] or r.get("body_sha256") != e["body_sha256"] \
                    or hashlib.sha256(rec["sanitized_text"].encode("utf-8")).hexdigest() != e["body_sha256"]:
                failures.append({"review_key": k, "why": "chunk/header/body sha differs from the planned entry"})
            if self.A.privacy_rescan is not None:
                residual = int(self.A.privacy_rescan(rec["sanitized_text"]) or 0)
                if residual:
                    failures.append({"review_key": k, "why": f"privacy rescan residual={residual}"})
        return {"status": "spot_check_ok" if not failures else "spot_check_failed", "n_sampled": len(sample), "n_checked": checked, "n_failures": len(failures), "failures": failures[:50],
                "rule": plan.get("spot_check", {}), "note": "engineering sample; not a substitute for the separate 854 post-index privacy/content/mapping audit"}


class _ReceiptSink:
    """把 provisioning 驱动的 attempt/owned receipt 经 operator 的 receipt_store 持久化（带计划身份）。"""

    def __init__(self, op: Operator, plan_state: dict):
        self.op, self.plan_state = op, plan_state

    def append(self, name: str, obj: dict) -> int:
        self.op._receipt(self.plan_state, name, obj); return 0

    def list(self, name: str) -> list:
        return self.op._receipts(self.plan_state, name)


__all__ = ["OPERATOR_RULE", "CANONICAL", "ACTIONS", "OperatorRefused", "Adapters", "RfPort", "FileReceiptStore", "production_adapters", "verify_live_witnesses",
           "doc_display_name", "doc_bytes", "Operator"]
