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
    profile_creation_plan_sha: object = None                             # (revision13) callable -> profile creation-plan SHA, set by Operator._permit after authentication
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
class FileReceiptStore:
    def __init__(self, root: Path):
        self.root = Path(root); self.calls = []

    def _dir(self, name: str) -> Path:
        if not re.fullmatch(r"[a-z_]+", name):
            raise OperatorRefused("receipt_name_invalid", name)
        return self.root / name

    def append(self, name: str, obj: dict) -> int:
        d = self._dir(name); d.mkdir(parents=True, exist_ok=True)
        body = json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=1, default=str).encode("utf-8")
        seq = len(list(d.glob("*.json")))
        sha = hashlib.sha256(body).hexdigest()[:12]
        tmp = d / f".{seq:06d}-{sha}.tmp"; final = d / f"{seq:06d}-{sha}.json"
        with open(tmp, "wb") as f:
            f.write(body); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, final)
        self.calls.append(name)
        return seq

    def list(self, name: str) -> list:
        d = self._dir(name)
        out = []
        for p in sorted(d.glob("*.json")) if d.is_dir() else []:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        return out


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

    profile_plan_sha: dict = {"current": lambda: plan_sha}    # (revision13) plan SHA used ONLY by the META profile factories (default: the CURRENT plan)

    def _conn(kind: str):
        prof_path = PROV.profile_path(kind, base_dir=base_dir)
        psha = profile_plan_sha["current"]()
        if kind == "reader":
            return META.make_reader_factory(prof_path, repo=repo, expected_plan_sha256=psha, parent=parent)()
        return META.make_writer_factory(prof_path, repo=repo, expected_plan_sha256=psha, parent=parent)()

    def _writer_exec(sql, rows):
        counts["writer_statements"] = counts.get("writer_statements", 0) + 1
        try:
            conn = _conn("writer")                                                 # (revision13) a refused/failed connect is a CONTROLLED OperatorRefused (code passthrough), never a raw MetadataRefused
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

    def _reader_exec(sql, args):
        counts["reader_statements"] = counts.get("reader_statements", 0) + 1
        try:
            conn = _conn("reader")                                                 # (revision13) same controlled-connect discipline as the writer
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
    def _set_profile_creation_plan_sha(sha: str):
        profile_plan_sha["current"] = (lambda s=sha: s)
    return Adapters(label="production", admin_exec=_admin_exec, writer_exec=_writer_exec, reader_exec=_reader_exec, profile_creation_plan_sha=_set_profile_creation_plan_sha, rf=_LazyRf(),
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

    def _permit(self, plan_state: dict, permit, action: str, *, stage: str | None = None, n_keys: int | None = None):
        """公共执行入口的强制门禁（无 None 旁路）：permit 形状 → 期望值来自**已批准计划**（plan sha/CV/IV/dataset/target）→ 动作允许 →
        **执行范围**（ROOT-R8-PROBE-CAP：stage/cap 来自已批准记录的 execution_scope，经 registry tuple 绑定；不是 caller 的 stage 标签）→
        锚定 registry 成员资格 + registry allowed_actions + **真实时钟** expiry → MutationGate（每次 mutation 再核动作 + expiry + 范围）。"""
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
            if "profile_plan_binding_path" in permit or "profile_plan_binding_sha256" in permit:
                try:
                    res = AUTH.load_profile_plan_compatibility(REPO_ROOT_OF(self), permit, loaded_plan_state=plan_state)
                except AUTH.TrustRefused as e:
                    raise OperatorRefused(e.code, e.detail) from None
                setter = getattr(self.A, "profile_creation_plan_sha", None)
                if callable(setter):
                    setter(res["profile_creation_plan_sha256"])
            # (revision18, ROOT-R17 / revision23 typed) owned-partial-probe pair: authenticated by the registry tuple above (membership/expiry/action/scope),
            # then the root ownership doc loaded through the TYPED dispatcher by exact FILE sha with every identity checked against the LOADED plan — the
            # same strong contract as the execute-CLI pre-adapter gate (never a CLI-only bypass). @2 = owned-empty-RF resume doc (dataset_resumed_verified path);
            # @1 = LEGACY text-rows-only ownership (RF_target is a historical absent snapshot): it adopts NO RF dataset, so the index gate stays the normal
            # absent -> create / existing-without-current-owned-receipt -> foreign_existing_dataset path. Loaded ONLY when the pair is present.
            self._owned_probe_v2 = None
            self._owned_probe_v1 = None
            if "owned_partial_probe_adoption_path" in permit or "owned_partial_probe_adoption_sha256" in permit:
                try:
                    typed = AUTH.load_owned_partial_probe(REPO_ROOT_OF(self), permit, plan_state)
                except AUTH.TrustRefused as e:
                    raise OperatorRefused(e.code, e.detail) from None
                if typed["rf_ownership"]:
                    self._owned_probe_v2 = typed["doc"]
                else:
                    self._owned_probe_v1 = typed["doc"]
            return gate
        except OperatorRefused:
            raise
        except Exception as e:  # noqa: BLE001
            raise _refuse(e, where="permit") from None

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

    def _receipts(self, plan_state: dict, name: str) -> list:
        self.A.require("receipt_store")
        ident = self._identity(plan_state)
        out = []
        for r in self.A.receipt_store.list(name):
            if any(r.get(k) != v for k, v in ident.items()):
                raise OperatorRefused("foreign_receipt", f"{name}: a receipt for another plan/version is present; nothing is adopted from it")
            out.append(r)
        return out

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
        gate = self._permit(plan_state, permit, CANONICAL.get("recovery_action", "initialize_recovery"), stage="initialize_recovery")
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
        gate = self._permit(plan_state, permit, action, stage=stage, n_keys=n_keys)
        self.A.require("writer_exec", "reader_exec", "receipt_store")
        try:
            lp = EXEC.build_load_plan(plan_state["plan"], stage_batches, records_by_key, stage=stage, batch0_keys=batches[0]["keys"] if batches else None)
            self._receipt(plan_state, "load_plan", {"stage": stage, "load_plan_digest": lp["load_plan_digest"], "n_batches": lp["n_batches"], "n_rows": lp["n_rows"], "target": lp["target"]})
            res = EXEC.apply_load(lp, records_by_key, writer_exec=self.A.writer_exec, reader_exec=self.A.reader_exec, batch_guard=lambda cur: gate.allow(action), resume=True)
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

    # ---------------------------------------------------------------- index（probe | full）
    def index(self, *, plan_state: dict, permit, stage: str, batches: list, records_by_key: dict) -> dict:
        """IC4：RF 编排（dataset 预检 → create → upload → parse → 轮询 → 一评一 chunk 证明 → 批子集/累计 → index map），每个 mutation 前 gate。"""
        plan = plan_state["plan"]; cv, iv, ds_name = plan_state["corpus_version"], plan_state["index_version"], plan_state["dataset_name"]
        stage = stage or "full"
        if stage not in ("probe", "full"):
            raise OperatorRefused("stage_invalid", stage)
        actions_needed = ("create_dataset", "upload", "parse", "load_index_map")
        stage_batches = [EXEC.probe_batch(batches, plan["probe"]["keys"])] if stage == "probe" else list(batches)   # probe = frozen plan keys only
        n_keys = sum(b["n_keys"] for b in stage_batches)
        gate = self._permit(plan_state, permit, "create_dataset" if stage == "full" else "probe", stage=stage, n_keys=n_keys)   # scope gate BEFORE adapters: probe-only record → stage full refused here
        for a in actions_needed:
            if a not in (permit.get("allowed_actions") or []):
                raise OperatorRefused("permit_action_forbidden", f"index needs action {a}")
        self.A.require("rf", "writer_exec", "reader_exec", "receipt_store")
        rf = self.A.rf
        want = {e["review_key"]: e for b in stage_batches for e in b["entries"]}
        ident = self._identity(plan_state)
        try:
            # 1) dataset 预检（只读）：同名 dataset 只有在 owned receipt 存在且 ID 一致时才复用；否则外来 → 拒绝
            # (revision19, ROOT-R18) the CURRENT owned dataset receipts are BOTH the fresh-create receipt and the v2 resume receipt: a repeated same-plan
            # run after a resumed_verified follows the normal owned path (existing upload receipts -> no duplicate upload/parse) and never re-bootstraps;
            # plan filtering / id consistency / missing-owned / foreign guards below apply unchanged to the combined (time-ordered) list.
            ds_receipts = self._receipts(plan_state, "dataset_created") + self._receipts(plan_state, "dataset_resumed_verified")
            ds_receipts.sort(key=lambda r: r.get("recorded_at") or "")
            datasets = EXEC.paginate_unique(lambda page, page_size: rf.list_datasets(page=page, page_size=EXEC.DOC_PAGE_SIZE), page_size=EXEC.DOC_PAGE_SIZE,
                                            id_of=rf.ds_id, name_of=rf.ds_name, sort_key=rf.ds_id, label="datasets")
            ds = None; created = None; resumed_v2 = None
            if ds_name in datasets["names"]:
                ds_id = datasets["names"][ds_name]
                if not ds_receipts or ds_receipts[-1].get("dataset_id") != ds_id:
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
                if getattr(self, "_owned_probe_v2", None) is not None:
                    raise OperatorRefused("owned_partial_probe_dataset_missing", "root v2 binds an existing dataset but it is not listed; never create a replacement")
                if ds_receipts:
                    raise OperatorRefused("owned_dataset_missing", "owned receipt exists but the dataset is not listed")
                gate.allow("create_dataset")
                created = rf.create_dataset(name=ds_name, embedding_model=plan["index_identity"]["embedding_model"], chunk_method="naive", permission="me",
                                            parser_config=EXEC.scoped_parser_config(plan), wire_contract=EXEC.rf_create_wire_contract(plan))
                if rf.ds_name(created) != ds_name or not rf.ds_id(created):
                    raise OperatorRefused("dataset_create_mismatch", "created dataset name/id not echoed")
            # readback：恰一个同名 dataset，ID 一致；embedding 与计划一致
            again = EXEC.paginate_unique(lambda page, page_size: rf.list_datasets(page=page, page_size=EXEC.DOC_PAGE_SIZE), page_size=EXEC.DOC_PAGE_SIZE,
                                         id_of=rf.ds_id, name_of=rf.ds_name, sort_key=rf.ds_id, label="datasets.readback")
            if sum(1 for n in again["names"] if n == ds_name) != 1:
                raise OperatorRefused("dataset_readback_mismatch", "planned dataset name must appear exactly once")
            ds_obj = again["ids"][again["names"][ds_name]]
            ds_id = rf.ds_id(ds_obj)
            if ds is not None and rf.ds_id(ds) != ds_id:
                raise OperatorRefused("dataset_readback_mismatch", "dataset id changed between enumeration and readback")
            emb = rf.ds_embedding(ds_obj)
            # (revision16) CRITICAL: observe the server-APPLIED parser_config via GET and verify the critical settings BEFORE any upload/parse and
            # BEFORE the success receipt. The receipt records the OBSERVED settings witness + its digest and the expected relationship — never a request hash
            # presented as observed. Wrong/missing -> controlled stop (no extra query / retry / cleanup).
            if not ds_receipts:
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
            elif ds_receipts[-1].get("dataset_id") != ds_id:
                raise OperatorRefused("owned_dataset_missing", "owned receipt binds another dataset id")
            if emb and emb != plan["index_identity"]["embedding_model"]:
                raise OperatorRefused("dataset_embedding_mismatch", f"existing={emb}")
            ds = rf.dataset(ds_id)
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
            # 3) 上传缺失文档（每次 RPC 前 gate；display_name = m6r_<key>.txt；返回对象 .name 对比记录）
            todo_upload = [k for k in sorted(want) if k not in uploaded]
            for i in range(0, len(todo_upload), EXEC.UPLOAD_DOCS_PER_CALL):
                group = todo_upload[i:i + EXEC.UPLOAD_DOCS_PER_CALL]
                gate.allow("upload")
                items = [{"display_name": doc_display_name(k), "blob": doc_bytes(want[k], records_by_key[k])} for k in group]
                returned = rf.upload(ds, items)
                if len(returned) != len(group):
                    raise OperatorRefused("upload_count_mismatch", f"{len(returned)} != {len(group)}")
                for k, d in zip(group, returned):
                    rid, rname = rf.doc_id(d), rf.doc_name(d)
                    if not rid or rid in owned_ids or rid in docs["ids"]:
                        raise OperatorRefused("upload_id_invalid", f"…{k[-6:]}")
                    owned_ids.add(rid)
                    rec = {"review_key": k, "doc_id": rid, "display_name": doc_display_name(k), "returned_name": rname, "name_differs": rname != doc_display_name(k),
                           "content_sha256": want[k]["content_sha256"], "content_bytes": want[k]["content_bytes"]}
                    uploaded[k] = rec; self._receipt(plan_state, "doc_uploaded", rec)
            # 4) 解析（每次 RPC 前 gate）
            todo_parse = [k for k in sorted(uploaded) if k not in parsed and k not in chunked]
            for i in range(0, len(todo_parse), EXEC.PARSE_DOCS_PER_CALL):
                group = todo_parse[i:i + EXEC.PARSE_DOCS_PER_CALL]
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
                    elif st == "failed":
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
            # 7) index map（幂等 + reader 回读；mutation 前 gate）
            rows = [{"review_key": k, "order_id": want[k]["order_id"], "doc_id": chunked[k]["doc_id"], "chunk_id": chunked[k]["chunk_id"], "dataset_id": rf.ds_id(ds)} for k in sorted(want)]
            mp = EXEC.build_index_map_plan(plan, rows)
            try:
                mp_res = EXEC.apply_index_map(mp, writer_exec=self.A.writer_exec, reader_exec=self.A.reader_exec, guard=lambda cur: gate.allow("load_index_map"))
            except EXEC.ExecutionRefused as e:                           # (B-5) the attempt state is persisted before the controlled refusal propagates
                self._receipt(plan_state, "index_map_attempt_failed", {**(e.context or {}), "code": e.code, "dataset_id": rf.ds_id(ds), "batches": [b["batch_index"] for b in stage_batches]})
                raise
            map_keys = sorted(r[2] for r in mp["rows"])
            self._receipt(plan_state, "index_map_loaded", {"n_rows": mp_res["n_rows"], "count": mp_res["count"], "distinct": mp_res["distinct"], "batches": [b["batch_index"] for b in stage_batches],
                                                            "keys": map_keys, "keys_sha256": EXEC.digest(map_keys), "n_batches_plan": plan["inputs"]["n_batches"], "stage": stage, "probe_subset": stage == "probe",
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

    # ---------------------------------------------------------------- release（post-GET）
    def release(self, *, plan_state: dict, authority: dict, release_root: Path) -> dict:
        """IC6：receipts → payload（实际 ID）→ 锚定 release authority（tuple 绑定 payload 摘要）→ binding/manifest/pointer → full64 版本目录（原子、不可覆盖）→ 读者侧重放校验。"""
        plan = plan_state["plan"]; cv, iv = plan_state["corpus_version"], plan_state["index_version"]
        self.A.require("receipt_store", "publish_version")
        if not isinstance(authority, dict) or authority.get("record_type") != CANONICAL["authority_record_type"]:
            raise OperatorRefused("authority_required", "post-GET release needs an anchored release authority record")
        if not getattr(self, "_entries", None):
            raise OperatorRefused("entries_unbound", "call bind_entries(batches) with the frozen batch files before release")
        ds = self._receipts(plan_state, "dataset_created"); chunked = self._receipts(plan_state, "doc_chunked")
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
        for m in maps:
            ident_ok = m.get("dataset_id") == next(iter({r["dataset_id"] for r in ds})) and m.get("index_version") in (None, iv) and m.get("corpus_version") in (None, cv)
            keys = m.get("keys") or []
            counts_ok = isinstance(m.get("n_rows"), int) and m.get("count") == m["n_rows"] and m.get("distinct") == m["n_rows"] and len(keys) == m["n_rows"] and len(set(keys)) == len(keys)
            if m.get("status") not in ("loaded_unpublished", "resumed_verified") or not ident_ok:
                raise OperatorRefused("release_incomplete", f"index_map_loaded receipt with status {m.get('status')} / foreign identity cannot be used")
            claims_full = m.get("stage") == "full" or m.get("probe_subset") is False or ("stage" not in m and "probe_subset" not in m)
            batches_ok = sorted(m.get("batches") or []) == list(range(n_batches))
            complete = batches_ok and counts_ok and set(keys) == chunked_keys
            if complete:
                full_sets.append(frozenset(keys)); continue
            if claims_full:
                # a receipt CLAIMING the full stage that is not complete is never tolerated as history. Classification:
                #   * counts/batches inconsistent, or keys outside the planned key set → forged/truncated full coverage → release_incomplete
                #   * planned keys only, consistent counts, but a different proper subset than the probe rule → conflicting full coverage → coverage_conflict
                if not counts_ok or not set(keys) <= chunked_keys or (set(keys) == chunked_keys and not batches_ok):
                    raise OperatorRefused("release_incomplete", f"a full-stage index_map_loaded receipt is inconsistent (counts={m.get('count')}/{m.get('distinct')}/{m.get('n_rows')} keys={len(keys)} batches={m.get('batches')}); forged or truncated full coverage is refused")
                raise OperatorRefused("coverage_conflict", f"full-stage index_map_loaded receipts disagree on the verified key set (a claiming receipt covers only {len(keys)} of {len(chunked_keys)} planned keys)")
            partial.append({"batches": m.get("batches"), "n_rows": m.get("n_rows"), "status": m.get("status")})   # genuine probe-subset attempt: non-counting history
        if not full_sets:
            raise OperatorRefused("release_incomplete", f"no complete verified full-stage index coverage: n={n_total} probe/partial receipts={partial}")
        if len(set(full_sets)) != 1:                                # repeated full / resume receipts must AGREE (frozenset equality; identical sets are idempotent)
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
        try:
            auth_sha = self.trust.approve_authority(authority, now=self.A.clock())
            binding = {**payload, "release_payload_sha256": pd}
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
                                                 "binding_sha256": verified["binding_sha256"], "release_payload_sha256": pd, "auth_sha256": auth_sha, "activation": "NONE (no current pointer moved; B5 decides)"})
        return {"status": written.get("status", "published"), "release_version": version, "dir": written["dir"], "release_payload_sha256": pd, "binding_sha256": verified["binding_sha256"],
                "manifest_sha256": written["manifest_sha256"], "auth_sha256": auth_sha, "verified": verified["verified"], "activation": False}

    def _entry_sha(self, plan: dict, review_key: str) -> str | None:
        return (getattr(self, "_entries", None) or {}).get(review_key, {}).get("content_sha256")

    def bind_entries(self, batches: list) -> None:
        """release 前绑定计划批条目（content sha）；由调用方从冻结批文件提供（已由 verify_plan_inputs 核过文件 SHA）。"""
        self._entries = {e["review_key"]: e for b in batches for e in b["entries"]}

    # ---------------------------------------------------------------- spot check（854；只读；后续独立步骤）
    def spot_check(self, *, plan_state: dict, batches: list, records_by_key: dict, keys: list | None = None) -> dict:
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
