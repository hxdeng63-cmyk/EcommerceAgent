# -*- coding: utf-8 -*-
"""M4-04 评论索引消费与构建侧模块（04 所有权；NB01 消费者强制判据在此落地）。

职责：
1. load_verified_corpus()：经 services/m4_corpus_client.execute_corpus（v2 投影、M4 app 账户）
   读取已批语料，并逐行强制比对 text_data_version / sanitized_version / sha256(sanitized_text)
   与当前已批 corpus manifest（03-review-1 绑定 575822ec…/9b660bc6…）。错版/内容漂移一律
   CorpusRefused（NB01/G-02：不能只依赖 03 装载期的一次性验证）。
2. 冻结 index identity（建库前）：只含实际决定语料/切片/Embedding 空间的输入
   （corpus_version + manifest sha + 嵌入模型 id 与实际维度 + 切片模板版本 + dataset 命名空间 +
   D6 绑定）；不含 run_id/墙钟/输出路径/当前 pointer/后生成 dataset-doc-chunk ID。
3. chunk 内容模板（一评一 logical chunk）与严格解析/回核（正文只作为证据数据，不承载指令）。

本模块不直接发起 RAGFlow HTTP（建库/检索脚本经 scripts/indexing/m4_* 编排）。
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "services"))
sys.path.insert(0, str(REPO / "scripts/data_collection"))

import m4_corpus_common as cc  # noqa: E402
import m4_release  # noqa: E402

RELEASE_DIR = REPO / "knowledge/generated/m4/release"

# ---- 嵌入绑定（真实探针来源见 M4-01 F5 与 04 建库后 ES 实测复核；模型 id 来自既有库只读事实） ----
EMBEDDING_MODEL = "BAAI/bge-m3@yijd@SILICONFLOW"
EMBEDDING_DIM_OBSERVED = 1024          # M4-01 ES _mapping q_1024_vec + 存储向量 len-only 实测
EMBEDDING_DIM_SOURCE = ("M4-01 阶段 ES _mapping 与存储向量 len 实测 1024（F5）；"
                         "04 建库后 ES 复核实际维度，不符即中止不激活")
DATASET_NAME = "m4_review_corpus_v1"   # 04 独立业务命名空间（不复用/不扩充 M4-01 probe 2doc/3chunk）

CHUNK_TEMPLATE_SPEC = (
    "m4chunk1: 单 logical chunk 首行头 'review_key: {review_key} | order_id: {order_id} | "
    "score: {score}\\n'，其后为 corpus sanitized_text 原文（复用不改动）；正文之外不附加任何指令文本")
CHUNK_TEMPLATE_VERSION = "m4chunk1_" + hashlib.sha256(
    CHUNK_TEMPLATE_SPEC.encode("utf-8")).hexdigest()[:16]
_HEADER_RE = re.compile(
    r"^review_key: (rk_[0-9a-f]{16}_[0-9]{6}) \| order_id: ([0-9a-f]{32}) \| score: (\d)\n")


class CorpusRefused(Exception):
    """NB01 消费拒绝（fail-closed；code + detail）。"""

    def __init__(self, code: str, detail: str = ""):
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}")


def build_chunk_content(rec: dict) -> str:
    """一评一 logical chunk：头行 + sanitized_text 原文（复用，不改动、不附加指令）。"""
    head = (f"review_key: {rec['review_key']} | order_id: {rec['order_id']} | "
            f"score: {int(rec['review_score'])}\n")
    return head + rec["text"]["sanitized_text"]


def parse_chunk_content(content: str) -> tuple[str, str, str, str]:
    """严格解析 chunk：返回 (review_key, order_id, score, body)；头行不符 → CorpusRefused。"""
    m = _HEADER_RE.match(content or "")
    if not m:
        raise CorpusRefused("CHUNK_HEADER_INVALID", (content or "")[:60])
    return m.group(1), m.group(2), m.group(3), content[m.end():]


def chunk_body_sha256(content: str) -> str:
    """chunk 头行之后的正文 sha256（应等于 corpus manifest 的 sanitized_text_sha256）。"""
    _, _, _, body = parse_chunk_content(content)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- index identity（建库前冻结）


def build_index_identity(*, corpus_version: str, corpus_manifest_sha256: str,
                         d6_data_version: str, d6_physical_db: str,
                         embedding_model: str = EMBEDDING_MODEL,
                         embedding_dim: int = EMBEDDING_DIM_OBSERVED,
                         chunk_template_version: str = CHUNK_TEMPLATE_VERSION,
                         dataset_name: str = DATASET_NAME,
                         expected_doc_count: int) -> dict:
    """index identity：只含实际决定语料/切片/Embedding 空间的输入。

    排除（identity_out）：run_id/墙钟/输出与报告路径/当前 pointer 值/query-policy/
    后生成 dataset-doc-chunk ID（进 binding manifest）。"""
    return {
        "corpus_version": corpus_version,
        "corpus_manifest_sha256": corpus_manifest_sha256,
        "d6": {"data_version": d6_data_version, "physical_db": d6_physical_db},
        "embedding": {"model_id": embedding_model, "dim_observed": int(embedding_dim),
                       "dim_source": EMBEDDING_DIM_SOURCE},
        "chunk_spec": {"template_version": chunk_template_version,
                        "spec": CHUNK_TEMPLATE_SPEC,
                        "logical_chunks_per_review": 1},
        "dataset_name": dataset_name,
        "expected_doc_count": int(expected_doc_count),
    }


def index_version_of(identity: dict) -> str:
    return cc.content_sha256(identity)


# ---------------------------------------------------------------- NB01 消费者判据


def load_verified_corpus(row_cap: int = 2000, timeout_s: int = 300,
                         release_dir: Path | None = None) -> dict:
    """读取并逐行强制校验已批语料（NB01/G-02）。返回 verified 语料快照。

    判据（全部来自已批 manifest，不得使用本地重算值替代）：
    ①release 读侧全链（gate/journal/pointer/归档字节自证）→ corpus_version + manifest；
    ②行数 == manifest N；键集 == manifest records 键集；
    ③逐行 text_data_version == manifest identity.ds02.hashes['reviews_context.jsonl']；
    ④逐行 sanitized_version == manifest identity.sanitize.sanitized_version；
    ⑤逐行 sha256(sanitized_text) == manifest record.sanitized_text_sha256；
    ⑥逐行 review_id/order_id/review_score == manifest record。
    任一不符 → CorpusRefused（fail-closed，零降级）。"""
    from m4_corpus_client import execute_corpus
    rd = Path(release_dir) if release_dir else RELEASE_DIR
    rel = m4_release.assert_corpus_readable(rd)
    corpus_version = rel["corpus_version"]
    st = m4_release.read_corpus_state(rd)
    # 归档 manifest 已由读侧 verify_archived_manifest 自证（NB02/NB03）；此处读取其 identity
    vf = m4_release.verify_archived_manifest(st["pointer"], Path(st["release_dir"]), "corpus")
    archived = json.loads(Path(vf["archive_path"]).read_text(encoding="utf-8"))
    identity = archived["identity"]
    records = {r["review_key"]: r for r in identity["records"]}
    n = len(records)
    src_dv = identity["ds02"]["hashes"]["reviews_context.jsonl"]
    san_ver = identity["sanitize"]["sanitized_version"]

    sql = ("SELECT review_key, review_id, order_id, review_score, review_creation_date, "
           "review_answer_timestamp, sanitized_text, text_data_version, sanitized_version, "
           "index_ready, text_ready "
           "FROM commerce_dw.m4_v_review_evidence_v2 WHERE text_ready = 1 "
           f"LIMIT {int(row_cap)}")
    res = execute_corpus(sql, row_cap=row_cap, timeout_s=timeout_s)
    cols = res["columns"]
    rows = [dict(zip(cols, r)) for r in res["rows"]]

    if len(rows) != n:
        raise CorpusRefused("ROW_COUNT_MISMATCH", f"rows={len(rows)} manifest_n={n}")
    bad_dv = [r["review_key"] for r in rows if r["text_data_version"] != src_dv]
    if bad_dv:
        raise CorpusRefused("TEXT_DATA_VERSION_MISMATCH", f"{len(bad_dv)} rows, e.g. {bad_dv[0]}")
    bad_sv = [r["review_key"] for r in rows if r["sanitized_version"] != san_ver]
    if bad_sv:
        raise CorpusRefused("SANITIZED_VERSION_MISMATCH", f"{len(bad_sv)} rows, e.g. {bad_sv[0]}")
    bad_sha = []
    for r in rows:
        rec = records.get(r["review_key"])
        if rec is None:
            raise CorpusRefused("KEY_NOT_IN_MANIFEST", r["review_key"])
        if hashlib.sha256((r["sanitized_text"] or "").encode("utf-8")) \
                .hexdigest() != rec["sanitized_text_sha256"]:
            bad_sha.append(r["review_key"])
        elif (r["review_id"] != rec["review_id"] or r["order_id"] != rec["order_id"]
              or int(r["review_score"]) != int(rec["review_score"])):
            bad_sha.append(r["review_key"])
    if bad_sha:
        raise CorpusRefused("CONTENT_HASH_MISMATCH", f"{len(bad_sha)} rows, e.g. {bad_sha[0]}")
    if set(records) != {r["review_key"] for r in rows}:
        raise CorpusRefused("KEYSET_MISMATCH", "manifest vs rows")

    # 索引态（当前应为 0/NULL——03 未建索引；04 建库后由 index 协议翻转）
    idx_rows = [r for r in rows if int(r["index_ready"] or 0) == 1]
    return {"corpus_version": corpus_version, "manifest_sha256": rel["manifest_sha256"],
             "manifest_identity": identity, "records": records,
             "rows": {r["review_key"]: r for r in rows}, "n": n,
             "source_data_version": src_dv, "sanitized_version": san_ver,
             "index_ready_rows": len(idx_rows),
             "release": {"release_seq": rel["release_seq"],
                          "d6_data_version": rel["d6_data_version"],
                          "expected_counts": rel["expected_counts"]}}


# ---------------------------------------------------------------- index 映射装载（读侧校验）


def load_index_mapping(row_cap: int = 2000, timeout_s: int = 300,
                       release_dir: Path | None = None) -> dict:
    """读取当前 index 映射（仅可信 v2 投影面）：review_key → (doc_id, chunk_id, dataset_id,
    index_version, data_version)。逐键唯一性 + 版本绑定校验（data_version==当前 corpus_version、
    index_version==当前 index_pointer.index_version）。index 未激活 → 返回 {'active': False}。"""
    from m4_corpus_client import execute_corpus
    rd = Path(release_dir) if release_dir else RELEASE_DIR
    rel = m4_release.assert_corpus_readable(rd)
    try:
        idx = m4_release.assert_index_readable(rd)
    except m4_release.ReleaseRefused as e:
        if e.code in ("RELEASE_FILE_MISSING", "GATE_NOT_OPEN", "JOURNAL_NOT_CLOSED",
                       "POINTER_TOMBSTONE"):
            return {"active": False, "reason": e.code}
        raise
    index_version = idx["index_version"]
    if idx["corpus_version"] != rel["corpus_version"]:
        raise CorpusRefused("INDEX_CORPUS_VERSION_MISMATCH",
                            f"index={idx['corpus_version'][:12]}… corpus={rel['corpus_version'][:12]}…")
    sql = ("SELECT review_key, order_id, index_doc_id, index_chunk_id, index_dataset_id, "
           "index_version, index_data_version FROM commerce_dw.m4_v_review_evidence_v2 "
           "WHERE index_ready = 1 LIMIT " + str(int(row_cap)))
    res = execute_corpus(sql, row_cap=row_cap, timeout_s=timeout_s)
    cols = res["columns"]
    rows = [dict(zip(cols, r)) for r in res["rows"]]
    dup = len(rows) != len({r["review_key"] for r in rows})
    if dup:
        raise CorpusRefused("MAPPING_FANOUT", "index_ready 行存在重复 review_key")
    bad = [r["review_key"] for r in rows
           if not r["index_doc_id"] or not r["index_chunk_id"] or not r["index_dataset_id"]
           or r["index_version"] != index_version
           or r["index_data_version"] != rel["corpus_version"]]
    if bad:
        raise CorpusRefused("MAPPING_VERSION_INCONSISTENT",
                            f"{len(bad)} rows, e.g. {bad[0]}")
    return {"active": True, "index_version": index_version,
             "corpus_version": rel["corpus_version"],
             "dataset_id": (rows[0]["index_dataset_id"] if rows else None),
             "mapping": {r["review_key"]: {"order_id": r["order_id"],
                                            "doc_id": r["index_doc_id"],
                                            "chunk_id": r["index_chunk_id"],
                                            "dataset_id": r["index_dataset_id"]}
                          for r in rows},
             "release": {"index_release_seq": idx["release_seq"],
                          "d6_data_version": idx["d6_data_version"],
                          "expected_counts": idx["expected_counts"],
                          "binding_sha256": idx.get("binding_sha256")}}
