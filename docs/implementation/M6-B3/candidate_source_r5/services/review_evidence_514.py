# -*- coding: utf-8 -*-
"""KB514A — 候选 DW 514 评论证据只读 provider（新模块；不改 services/review_index.py 等既有文件）。

提供 services/review_index.py 两个真实消费者所需的完整列与版本判据：
  load_verified_corpus_514()  ←→  review_index.load_verified_corpus（判据①-⑥，返回形状同族）
  index_mapping_514()         ←→  review_index.load_index_mapping（index_ready=1 映射段）

数据来源（全部只读、固定语句；不建视图、不写库）：
  cand   : 候选库 <cand_db>.m4_v_review_evidence（13 列：514 dwd_fact_review 身份/评分 + 索引映射 + 脱敏文本）
           ★ 该候选视图的索引/文本列在 DB 内引用主库 commerce_dw.m4_review_index_map /
             m4_review_sanitized_text（DV-02 候选模板如此；候选库内无 m4_review_* 表）——外部依赖，显式披露。
  corpus : 主库 commerce_dw.m4_v_review_evidence_v2（legacy，LEGACY_ONLY）：仅取 3 个版本列
           text_data_version / sanitized_version / index_dataset_id（候选 13 列视图没有）。
  逐键一致只对语料 manifest 内的 review_key 成立；不外推未索引全量。

fail-closed：候选 db/DV/父 manifest、corpus/index 指针/attrs/归档 SHA、键集、评分、脱敏 sha、版本列
任一不符 → EvidenceRefused；行数超 cap、字段缺失、任意 SQL/db/table/path 一律拒绝（不截断后声称完整）。
本模块不连库：cand/corpus 两个只读执行面由调用者注入（与 CandClient.query / execute_corpus 同形）。

运行：.venv\\Scripts\\python.exe -B -m unittest tests.test_review_evidence_514 -v
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

# IC8（revision3）：live 原件在 import 时把 services/etl/仓库根插入 sys.path；r1/r2 候选副本把 **candidate_source** 根插入（NB-R2-2）。
# 候选**绝不**向 sys.path 插入任何目录；读侧 gate/journal/pointer 自证所需的 m4_release 由 importlib 按文件路径装载（优先同目录候选副本；
# 需要与 live 原件逐字一致时由调用方显式给出 live repo —— 不再有隐式导入顺序依赖）。
REPO = None   # candidate: no implicit live root


def _load_m4_release(*, live_repo=None):
    import importlib.util as _ilu
    p = (Path(live_repo) / "services/m4_release.py") if live_repo else (Path(__file__).resolve().parent / "m4_release.py")
    if not p.is_file():
        raise EvidenceRefused("M4_RELEASE_MODULE_MISSING", str(p)[-60:])
    name = "m6_candidate_m4_release_for_evidence" if not live_repo else "m6_live_m4_release_for_evidence"
    spec = _ilu.spec_from_file_location(name, str(p))
    mod = _ilu.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


m4_release = _load_m4_release()   # same-directory candidate copy (no sys.path insertion; import-order independent)

DEFAULT_ROW_CAP = 2000
DEFAULT_TIMEOUT_S = 300
MAX_ROW_CAP = 2000
MAX_TIMEOUT_S = 300
CAND_DB_RE = re.compile(r"^commerce_dw_cand_g[0-9a-f]{12}$")          # 候选库（旧 b1bc 的 _r01 库不适用本 provider）
CAND_DV_RE = re.compile(r"^514423729791[0-9a-f]{52}$")                # 候选 dv_ext 固定前缀（514 代次）
KEY_RE = re.compile(r"^rk_[0-9a-f]{16}_[0-9]{6}$")
CAND_VIEW = "m4_v_review_evidence"
LEGACY_V2_VIEW = "m4_v_review_evidence_v2"
LEGACY_DB = "commerce_dw"
CAND_COLS = ("review_key", "review_id", "order_id", "review_score", "review_creation_date",
             "review_answer_timestamp", "sanitized_text", "index_ready", "text_ready",
             "index_doc_id", "index_chunk_id", "index_version", "index_data_version")
LEGACY_COLS = ("text_data_version", "sanitized_version", "index_dataset_id")
FULL_COLS = CAND_COLS + LEGACY_COLS


class EvidenceRefused(Exception):
    """只读证据拒绝（fail-closed；code + detail；detail 不含评论文本/完整键）。"""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}"[:400])
        self.code, self.detail = code, detail


def _sha_text(s: str) -> str:
    return hashlib.sha256((s or "").encode("utf-8")).hexdigest()


def _masked(k: str) -> str:
    return (k or "")[:8] + "…"


def render_review_key_list(keys: list[str]) -> str:
    """已核验键 → SQL IN 列表字面量（键先验形状；注入防御）。"""
    ks = sorted(set(keys))
    if not ks or not all(isinstance(k, str) and KEY_RE.fullmatch(k) for k in ks):
        raise EvidenceRefused("KEY_SHAPE_INVALID", f"n={len(keys)}")
    return ",".join("'%s'" % k for k in ks)


def _check_caps(row_cap: int, timeout_s: int) -> None:
    if isinstance(row_cap, bool) or not isinstance(row_cap, int) or not 1 <= row_cap <= MAX_ROW_CAP:
        raise EvidenceRefused("ROW_CAP_INVALID", f"row_cap={row_cap!r}; max={MAX_ROW_CAP}")
    if isinstance(timeout_s, bool) or not isinstance(timeout_s, int) or not 1 <= timeout_s <= MAX_TIMEOUT_S:
        raise EvidenceRefused("TIMEOUT_INVALID", f"timeout_s={timeout_s!r}; max={MAX_TIMEOUT_S}")


def _result(res: dict, role: str) -> tuple[list[str], list[dict]]:
    if not isinstance(res, dict) or not isinstance(res.get("rows"), list):
        raise EvidenceRefused("EXEC_RESULT_INVALID", f"{role}: no rows")
    cols = res.get("columns")
    if not isinstance(cols, list) or not cols:
        raise EvidenceRefused("EXEC_RESULT_INVALID", f"{role}: no columns")
    return [str(c) for c in cols], [dict(zip(cols, r)) for r in res["rows"]]


def _pin_parent(repo: Path) -> dict:
    """候选 514 身份：父 manifest 路径/字节 SHA 与 registry20 已签常量逐一相等（零 DB）。"""
    from commerce_metric_expansion import registry20 as R20  # 已签常量元组；只读
    p514 = R20.ROOT_ADOPTED["parent_514"]
    man_p = (repo / p514["manifest_path"]).resolve()
    if not str(man_p).startswith(str(repo.resolve())):
        raise EvidenceRefused("PARENT_MANIFEST_PATH_INVALID", p514["manifest_path"])
    if not man_p.is_file():
        raise EvidenceRefused("PARENT_MANIFEST_MISSING", p514["manifest_path"])
    got = hashlib.sha256(man_p.read_bytes()).hexdigest()
    if got != p514["manifest_sha256"]:
        raise EvidenceRefused("PARENT_MANIFEST_SHA_MISMATCH", f"got={got[:12]}… want={p514['manifest_sha256'][:12]}…")
    man = json.loads(man_p.read_text(encoding="utf-8"))
    if man.get("db") != p514["db"] or man.get("data_version") != p514["data_version"]:
        raise EvidenceRefused("PARENT_MANIFEST_IDENTITY_MISMATCH",
                              f"db={str(man.get('db'))[:40]} dv={str(man.get('data_version'))[:12]}…")
    return {"db": p514["db"], "data_version": p514["data_version"],
            "parent_manifest_path": p514["manifest_path"], "parent_manifest_sha256": got}


def _pin_release(release_dir: Path | None) -> tuple[dict, dict, dict]:
    """corpus/index 读侧全链（gate open、journal closed、归档字节自证、D6 一致）；返回 (corpus, index, 归档 identity)。"""
    rd = Path(release_dir) if release_dir else m4_release.RELEASE_DIR
    if not rd.is_dir():
        raise EvidenceRefused("RELEASE_DIR_INVALID", rd.name)
    cor = m4_release.assert_corpus_readable(rd)      # D6 实时断言（active DV b1bc）
    idx = m4_release.assert_index_readable(rd)       # 同上
    vf = m4_release.verify_archived_manifest(
        {"corpus_version": cor["corpus_version"], "manifest_sha256": cor["manifest_sha256"]}, rd, "corpus")
    identity = json.loads(Path(vf["archive_path"]).read_text(encoding="utf-8"))["identity"]
    return cor, idx, identity


def _rows_of(res: dict, role: str, want_view: str, want_db: str | None = None) -> list[dict]:
    """执行结果形状校验：列齐全（候选 13 列 / legacy 3 版本列+键）、守卫视图相符；不静默补列。

    want_db 给出时（候选语句）：守卫回显的限定名必须是 <want_db>.<view>——确保执行面确实落在已钉候选库，
    而不是仅凭语句文本自证（防执行面连错库）。"""
    cols, rows = _result(res, role)
    need = CAND_COLS if role == "corpus" else ("review_key",) + LEGACY_COLS
    missing = [c for c in need if c not in cols]
    if missing:
        raise EvidenceRefused("COLUMNS_MISSING", f"{role}: {missing}")
    raw = [str(v) for v in ((res.get("guard") or {}).get("referenced_views") or [])]
    if raw:
        dbs = {v.rsplit(".", 1)[0] for v in raw if "." in v}
        if want_db is not None and dbs and dbs != {want_db}:
            raise EvidenceRefused("CAND_DB_MISMATCH", f"{role}: guard db={sorted(dbs)} want={want_db}")
        if want_view not in {v.rsplit(".", 1)[-1] for v in raw}:
            raise EvidenceRefused("VIEW_MISMATCH", f"{role}: views={raw}")
    return rows


def _identity_ok(rec: dict, r: dict) -> bool:
    try:
        return (r["review_id"] == rec["review_id"] and r["order_id"] == rec["order_id"]
                and int(r["review_score"]) == int(rec["review_score"]))
    except (KeyError, TypeError, ValueError):
        return False


def _both(cand, corpus, sql_c: str, sql_l: str, *, row_cap: int, timeout_s: int, cand_db: str) -> tuple[list[dict], list[dict]]:
    """两条固定语句分别经注入执行面执行；执行面前后由其自身守卫保证无漂移。"""
    out = []
    for fn, sql, role, view, db in ((cand, sql_c, "corpus", CAND_VIEW, cand_db),
                                    (corpus, sql_l, "legacy_versions", LEGACY_V2_VIEW, LEGACY_DB)):
        if not callable(fn):
            raise EvidenceRefused("EXECUTOR_INVALID", role)
        res = fn(sql, row_cap=row_cap, timeout_s=timeout_s)
        if not isinstance(res, dict) or res.get("sql") != sql:
            raise EvidenceRefused("EXEC_RESULT_INVALID", f"{role}: sql echo mismatch")
        out.append(_rows_of(res, role, view, db))
    return out[0], out[1]


def _join(cand_rows: list[dict], leg_rows: list[dict], records: dict, n: int) -> dict[str, dict]:
    """按 review_key 合并候选 13 列 + legacy 3 版本列；键集必须恰等于 manifest（不静默截断）。"""
    leg = {}
    for r in leg_rows:
        k = r.get("review_key")
        if k in leg:
            raise EvidenceRefused("MAPPING_FANOUT", f"legacy duplicate {_masked(k)}")
        leg[k] = r
    joined: dict[str, dict] = {}
    for r in cand_rows:
        k = r.get("review_key")
        if k not in records:
            raise EvidenceRefused("KEY_NOT_IN_MANIFEST", _masked(k))
        if k in joined:
            raise EvidenceRefused("MAPPING_FANOUT", f"cand duplicate {_masked(k)}")
        joined[k] = r
    if len(joined) != n or set(joined) != set(records):
        raise EvidenceRefused("ROW_COUNT_MISMATCH", f"rows={len(joined)} manifest_n={n}")
    for k, r in joined.items():
        l = leg.get(k)
        if l is None:
            raise EvidenceRefused("LEGACY_VERSION_ROW_MISSING", _masked(k))
        for c in LEGACY_COLS:
            r[c] = l[c]                           # 显式：版本列来自 legacy v2（非原生 514）
        r["_legacy_v2_sourced"] = True            # 消费者可见：3 版本列并非候选库原生
    return joined


def _verify_rows(joined: dict[str, dict], records: dict, identity: dict, idx: dict, cor: dict) -> list[dict]:
    src_dv = identity["ds02"]["hashes"]["reviews_context.jsonl"]
    san_ver = identity["sanitize"]["sanitized_version"]
    for r in joined.values():
        rec = records[r["review_key"]]
        bad = []
        if r.get("text_data_version") != src_dv:
            bad.append("text_data_version")
        if r.get("sanitized_version") != san_ver:
            bad.append("sanitized_version")
        if _sha_text(r.get("sanitized_text")) != rec["sanitized_text_sha256"]:
            bad.append("sanitized_text_sha256")
        if not _identity_ok(rec, r):
            bad.append("identity_or_score")
        if int(r.get("index_ready") or 0) != 1 or int(r.get("text_ready") or 0) != 1:
            bad.append("readiness")
        for c in ("index_doc_id", "index_chunk_id"):
            if not r.get(c):
                bad.append(c)
        if r.get("index_version") != idx["index_version"]:
            bad.append("index_version")
        if r.get("index_data_version") != cor["corpus_version"]:
            bad.append("index_data_version")
        if bad:
            raise EvidenceRefused("ROW_VERIFICATION_FAILED", f"{_masked(r['review_key'])}: {bad}")
    return []


def _verify_dataset(joined: dict[str, dict], binding: dict) -> None:
    want = binding.get("ragflow_dataset_id")
    if not want:
        raise EvidenceRefused("BINDING_MISSING", "ragflow_dataset_id")
    got = {r.get("index_dataset_id") for r in joined.values()}
    if got != {want}:
        raise EvidenceRefused("INDEX_DATASET_MISMATCH", f"got={len(got)} distinct; want={str(want)[:8]}…")


def _shape(joined: dict[str, dict], records: dict, identity: dict, idx: dict, cor: dict, binding: dict) -> dict:
    return {"corpus_version": cor["corpus_version"], "manifest_sha256": cor["manifest_sha256"],
            "manifest_identity": identity, "records": records,
            "rows": joined, "n": len(joined),
            "source_data_version": identity["ds02"]["hashes"]["reviews_context.jsonl"],
            "sanitized_version": identity["sanitize"]["sanitized_version"],
            "index_ready_rows": len(joined),
            "release": {"release_seq": cor["release_seq"], "d6_data_version": cor["d6_data_version"],
                        "expected_counts": cor["expected_counts"]},
            "index_reference": {"index_version": idx["index_version"], "release_seq": idx["release_seq"],
                                "binding_sha256": idx["binding_sha256"], "d6_data_version": idx["d6_data_version"],
                                "dataset_id": binding.get("ragflow_dataset_id")},
            "external_dependencies": [
                "cand view index/text columns resolve to commerce_dw.m4_review_index_map + m4_review_sanitized_text (main-DB pinned index metadata; not native to the candidate DB)",
                "3 version columns (text_data_version/sanitized_version/index_dataset_id) come from legacy commerce_dw.m4_v_review_evidence_v2 (LEGACY_ONLY)"]}


def load_verified_corpus_514(*, cand, corpus, release_dir=None, row_cap: int = DEFAULT_ROW_CAP,
                             timeout_s: int = DEFAULT_TIMEOUT_S, repo: Path | None = None,
                             expect_cand_db: str | None = None) -> dict:
    """候选 514 评论语料（完整 16 列）+ 判据①-⑥ 逐行校验。

    cand / corpus : 只读执行面 callable(sql, *, row_cap, timeout_s) -> {sql, columns, rows, guard?}
                    （与 m4_doris_client_cand.CandClient.query / m4_corpus_client.execute_corpus 同形；由调用者注入）
    调用前校验：候选 db/DV/父 manifest（registry20 已签常量）、corpus/index 指针与归档 SHA、D6 一致。
    返回：与 review_index.load_verified_corpus 同族形状（rows 内每行含 FULL_COLS + _legacy_v2_sourced）。
    """
    _check_caps(row_cap, timeout_s)
    rp = Path(repo) if repo else REPO
    parent = _pin_parent(rp)
    if expect_cand_db is not None and not CAND_DB_RE.fullmatch(expect_cand_db):
        raise EvidenceRefused("CAND_DB_INVALID", str(expect_cand_db)[:48])
    cor, idx, identity = _pin_release(release_dir)
    records = {r["review_key"]: r for r in identity["records"]}
    n = len(records)
    if not records or not all(KEY_RE.fullmatch(k) for k in records):
        raise EvidenceRefused("MANIFEST_KEYS_INVALID", f"n={n}")
    if n > row_cap:
        raise EvidenceRefused("ROW_CAP_TOO_SMALL_FOR_MANIFEST", f"manifest_n={n} > row_cap={row_cap}")
    keylist = render_review_key_list(list(records))
    sql_c = (f"SELECT {', '.join(CAND_COLS)} FROM {parent['db']}.{CAND_VIEW} "
             f"WHERE review_key IN ({keylist}) LIMIT {int(row_cap)}")
    sql_l = (f"SELECT review_key, {', '.join(LEGACY_COLS)} FROM {LEGACY_DB}.{LEGACY_V2_VIEW} "
             f"WHERE review_key IN ({keylist}) LIMIT {int(row_cap)}")
    cand_rows, leg_rows = _both(cand, corpus, sql_c, sql_l, row_cap=row_cap, timeout_s=timeout_s, cand_db=parent["db"])
    joined = _join(cand_rows, leg_rows, records, n)
    _verify_rows(joined, records, identity, idx, cor)
    binding_p = Path(release_dir) / "binding" / f"index__{idx['index_version'][:8]}.binding.json" if release_dir else \
        m4_release.RELEASE_DIR / "binding" / f"index__{idx['index_version'][:8]}.binding.json"
    if not binding_p.is_file():
        raise EvidenceRefused("BINDING_FILE_MISSING", binding_p.name)
    binding = json.loads(binding_p.read_text(encoding="utf-8"))
    if binding.get("index_version") != idx["index_version"]:
        raise EvidenceRefused("BINDING_INDEX_VERSION_MISMATCH", f"{binding.get('index_version')!r}")
    _verify_dataset(joined, binding)
    out = _shape(joined, records, identity, idx, cor, binding)
    out.update(candidate=parent, readonly=True, row_cap=row_cap, timeout_s=timeout_s)
    out["provenance"] = {"statements": {"cand": sql_c, "legacy_versions": sql_l},
                         "candidate": parent,
                         "corpus": {"corpus_version": cor["corpus_version"], "manifest_sha256": cor["manifest_sha256"],
                                    "release_seq": cor["release_seq"]},
                         "index": {"index_version": idx["index_version"], "release_seq": idx["release_seq"],
                                   "binding_sha256": idx["binding_sha256"]},
                         "legacy_v2": {"view": f"{LEGACY_DB}.{LEGACY_V2_VIEW}", "status": "LEGACY_ONLY",
                                       "columns_used": list(LEGACY_COLS)}}
    return out


def index_mapping_514(*, cand, corpus, release_dir=None, row_cap: int = DEFAULT_ROW_CAP,
                      timeout_s: int = DEFAULT_TIMEOUT_S, repo: Path | None = None,
                      expect_cand_db: str | None = None) -> dict:
    """候选 514 索引映射：review_key → {order_id, doc_id, chunk_id, dataset_id, index_version, data_version}。

    与 review_index.load_index_mapping 同族：index 未激活 → {'active': False, 'reason'}；映射段校验
    doc/chunk/dataset 非空、index_version==指针、index_data_version==corpus_version；逐键唯一（fanout 拒）。
    """
    _check_caps(row_cap, timeout_s)
    out = load_verified_corpus_514(cand=cand, corpus=corpus, release_dir=release_dir, row_cap=row_cap,
                                   timeout_s=timeout_s, repo=repo, expect_cand_db=expect_cand_db)
    mapping = {k: {"order_id": r["order_id"], "doc_id": r["index_doc_id"], "chunk_id": r["index_chunk_id"],
                   "dataset_id": r["index_dataset_id"], "index_version": r["index_version"],
                   "data_version": r["index_data_version"]} for k, r in out["rows"].items()}
    return {"active": True, "index_version": out["index_reference"]["index_version"],
            "corpus_version": out["corpus_version"], "dataset_id": out["index_reference"]["dataset_id"],
            "mapping": mapping, "release": {"index_release_seq": out["index_reference"]["release_seq"],
                                            "d6_data_version": out["index_reference"]["d6_data_version"],
                                            "expected_counts": out["release"]["expected_counts"],
                                            "binding_sha256": out["index_reference"]["binding_sha256"]},
            "candidate": out["candidate"], "external_dependencies": out["external_dependencies"],
            "provenance": out["provenance"]}


# ======================================================================================
# M6-B3 candidate addition (A4/A5/A8/A10): full-corpus version-pinned reader for the NEW metadata identity.
# 既有 load_verified_corpus_514 / index_mapping_514 的语义**不变**（legacy 800 + DW514 + index800 兼容链仍走原函数）。
# 新函数读取候选版本目录（candidate m4_release (m6 section)）+ 新 metadata 表（m6_review_text_v2 / m6_review_index_map_v2，计划对象；
# 本阶段真库不存在 → 调用方注入的 reader_factory 必须 PROFILE_MISSING 拒绝且零连接）。
#   - keyset 分页（每页 <= page_size，页数上限），不再用 IN(...)（突破 row_cap<=2000 限制但不放宽既有 cap 常量）
#   - raw source identity = 原始 CSV SHA（manifest.raw_source_data_version）；DW parent = manifest.dw_parent；
#     corpus/index identity = manifest.corpus_version / index_version —— 三者分列，不把旧 D6 b1bc 值改写为 514
#   - doc/chunk/dataset id 只来自 binding/index_map 行（服务器回执）；pending/None 行 → 如实 NOT READY，不伪造
# ======================================================================================
M6_TEXT_COLS = ("corpus_version", "review_key", "sanitized_text", "sanitized_version", "text_sha256", "source_data_version", "dw_parent_data_version", "batch_index")
M6_MAP_COLS = ("index_version", "corpus_version", "review_key", "order_id", "doc_id", "chunk_id", "dataset_id", "status")


def load_corpus_v2_pinned(*, version_state: dict, text_reader, map_reader, page_size: int = 2000, max_pages: int = 200,
                          expect_dataset_name: str | None = None) -> dict:
    """按 pin 读取候选版本语料：version_state = candidate m4_release (m6 section).read_version(...)（已三方校验）。
    text_reader(corpus_version, after_key, limit) / map_reader(index_version, corpus_version, after_key, limit) 由调用方注入（受控 SELECT + 守卫）。
    返回 {corpus_version, index_version, n_rows, rows{review_key: {...}}, readiness: {text_ready, index_ready, pending_ids}}。"""
    if not callable(text_reader) or not callable(map_reader):
        raise EvidenceRefused("READER_REQUIRED", "text_reader/map_reader callables")
    if not 1 <= page_size <= 2000 or not 1 <= max_pages <= 1000:
        raise EvidenceRefused("PAGE_INVALID", f"{page_size}/{max_pages}")
    man = version_state["manifest"]
    cv, iv = man.get("corpus_version"), man.get("index_version")
    if not (isinstance(cv, str) and len(cv) == 64 and all(c in "0123456789abcdef" for c in cv)):
        raise EvidenceRefused("CORPUS_VERSION_INVALID", str(cv)[:16])
    if not (isinstance(iv, str) and len(iv) == 64):
        raise EvidenceRefused("INDEX_VERSION_INVALID", str(iv)[:16])
    if expect_dataset_name is not None and man.get("dataset_name") != expect_dataset_name:
        raise EvidenceRefused("DATASET_NAME_MISMATCH", str(man.get("dataset_name"))[:40])
    rows, after, pages = {}, "", 0
    while True:
        got = text_reader(cv, after, page_size)
        pages += 1
        for r in got:
            if r.get("corpus_version") != cv:
                raise EvidenceRefused("CROSS_VERSION_ROW", _masked(str(r.get("review_key"))))
            if _sha_text(r.get("sanitized_text") or "") != r.get("text_sha256"):
                raise EvidenceRefused("TEXT_SHA_MISMATCH", _masked(str(r.get("review_key"))))
            rows[str(r["review_key"])] = {**r, "text_ready": 1}
        if len(got) < page_size:
            break
        after = str(got[-1]["review_key"])
        if pages >= max_pages:
            raise EvidenceRefused("PAGINATION_CAP", str(max_pages))
    # RC5/B-5：map 行必须在 adapter 内按 (index_version, corpus_version) 等值过滤后再 keyset 分页（iv 作为参数**显式**传入）；
    # 本函数再逐行断言两版本都等于 pin（adapter 若未过滤 → cross_version_row 拒绝），同一 review_key 出现两条 map 行 → 拒绝（绝不静默覆盖）。
    after, pages = "", 0
    n_map, seen_map = 0, set()
    while True:
        got = map_reader(iv, cv, after, page_size)
        pages += 1
        for r in got:
            k = str(r.get("review_key"))
            if r.get("corpus_version") != cv or r.get("index_version") != iv:
                raise EvidenceRefused("CROSS_VERSION_ROW", _masked(k))
            if k in seen_map:
                raise EvidenceRefused("MAP_ROW_DUPLICATE", _masked(k))
            seen_map.add(k)
            if k in rows:
                rows[k].update({"index_doc_id": r.get("doc_id"), "index_chunk_id": r.get("chunk_id"), "index_version": iv,
                                "index_data_version": cv, "index_status": r.get("status"),
                                "index_ready": 1 if (r.get("doc_id") and r.get("chunk_id") and r.get("status") == "indexed") else 0})
                n_map += 1
        if len(got) < page_size:
            break
        after = str(got[-1]["review_key"])
        if pages >= max_pages:
            raise EvidenceRefused("PAGINATION_CAP", str(max_pages))
    pending = sorted(k for k, r in rows.items() if r.get("index_ready") != 1)
    return {"corpus_version": cv, "index_version": iv, "manifest_sha256": man.get("manifest_sha256"), "n_rows": len(rows), "n_index_rows": n_map,
            "raw_source_data_version": man.get("raw_source_data_version"), "dw_parent": man.get("dw_parent"), "dataset_name": man.get("dataset_name"),
            "rows": rows, "readiness": {"text_ready": len(rows), "index_ready": len(rows) - len(pending), "pending_or_missing_ids": len(pending),
                                        "pending_keys_sample_masked": [_masked(k) for k in pending[:10]]}}
