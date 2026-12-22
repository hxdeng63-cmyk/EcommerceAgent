# -*- coding: utf-8 -*-
"""M4-03 语料共享模块：固定规则抽样/清洗文本组合/manifest identity（纯函数，无 DB 依赖）。

所有权：scripts/data_collection/m4_*（M4-03 执行者）。
边界：
- 不读凭据、不连 DB、不发网络请求；DB 访问一律由调用方经受控客户端完成。
- 脱敏正则复用 DS02 scripts/data_collection/02_reviews.py 的已批实现（importlib 装载，
  与 02 完全同源，防规则漂移）；文本复用 DS02 已脱敏 title/message，不重新脱敏。
- selection/identity 全部确定性：sha256 排序 + 固定 seed，不依赖进程随机数/墙钟/字典序环境。
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

# ------------------------------------------------------------------ 固定规则（manifest identity 输入）

SEED = "m4-corpus-seed-20261204"
N_TARGET = 800
N_MIN, N_MAX = 500, 1000          # 任务书硬区间
P1_CELL_QUOTA = 25                # score_band × logistics 每格覆盖下限
P2_STATE_QUOTA = 2                # 每州追加覆盖
P3_CONTROL_TARGET = 80            # 无关对照（good ∧ on_time）目标
SELECTION_RULE_ID = "m4-select-v1"

SCORE_BANDS = ("bad", "mid", "good")       # 1-2 / 3 / 4-5
LOGI_GROUPS = ("late", "on_time", "other")  # m13_eligible=1 且 late_group / 其他
CONTROL_DEF = "good ∧ on_time（操作性代理，非语义分类）"

SAN_COMBINE_SPEC = (
    "m4_corpus_v1: sanitized_text = DS02 masked title + '\\n' + DS02 masked message "
    "(仅非空字段按 title→message 顺序 join)；DS02 已脱敏文本原样复用，不二次脱敏、"
    "不翻译、不做主题；空字段跳过")
SANITIZED_VERSION = "m4san1_" + hashlib.sha256(SAN_COMBINE_SPEC.encode("utf-8")).hexdigest()[:24]

REVIEW_KEY_RE = re.compile(r"^rk_[0-9a-f]{16}_[0-9]{6}$")

# ------------------------------------------------------------------ hashing / canonical json


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def sha256_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def canonical_json(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      default=str).encode("utf-8")


def content_sha256(obj) -> str:
    return hashlib.sha256(canonical_json(obj)).hexdigest()


def rank_of(seed: str, review_key: str) -> str:
    """确定性排序键：sha256(seed|review_key)；跨进程/语言稳定，不依赖 random。"""
    return hashlib.sha256(f"{seed}|{review_key}".encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ 文本组合与 PII 残留检查


def load_ds02_rules():
    """importlib 装载 02_reviews.py（其自身会装载 01 模块）；只取正则/常量，不执行 main。"""
    p = REPO / "scripts/data_collection/02_reviews.py"
    spec = importlib.util.spec_from_file_location("m4_ds02_rules", str(p))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def combine_sanitized(title: str | None, message: str | None) -> str:
    parts = [t for t in (title or "", message or "") if t]
    return "\n".join(parts)


def pii_scan(sanitized_text: str, rules) -> dict:
    """残留 PII 检查 + 掩码 token 计数（只处理 DS02 已脱敏文本；残留必须为 0 才可入库）。"""
    counts = {}
    for name, rx in (("url", rules.RE_URL), ("email", rules.RE_EMAIL),
                     ("cpf", rules.RE_CPF), ("phone", rules.RE_PHONE)):
        counts[f"residual_{name}"] = len(rx.findall(sanitized_text or ""))
    tokens = {}
    for name, tok in (("url", "[url]"), ("email", "[email]"),
                      ("cpf", "[cpf]"), ("phone", "[phone]")):
        tokens[name] = (sanitized_text or "").count(tok)
    counts["mask_tokens"] = tokens
    return counts


# ------------------------------------------------------------------ strata 与抽样


def score_band_of(score) -> str | None:
    if score is None:
        return None
    if 1 <= int(score) <= 2:
        return "bad"
    if int(score) == 3:
        return "mid"
    if 4 <= int(score) <= 5:
        return "good"
    return None


def logistics_group_of(m13_eligible, late_group) -> str:
    if m13_eligible == 1 and late_group == "late":
        return "late"
    if m13_eligible == 1 and late_group == "on_time":
        return "on_time"
    return "other"


def strata_of(cand: dict) -> dict:
    return {"score_band": score_band_of(cand.get("review_score")),
            "logistics": logistics_group_of(cand.get("m13_eligible"), cand.get("late_group"))}


def select_sample(pool: list[dict], *, n_target: int = N_TARGET, seed: str = SEED,
                  p1_cell_quota: int = P1_CELL_QUOTA, p2_state_quota: int = P2_STATE_QUOTA,
                  p3_control_target: int = P3_CONTROL_TARGET) -> dict:
    """确定性分层抽样。pool 元素至少含 review_key/review_score/m13_eligible/late_group/customer_state。

    阶段（全部按 rank 升序取）：
      P1 每非空 (score_band×logistics) 格最多 p1_cell_quota 条；
      P2 每州（排序）最多 p2_state_quota 条追加；
      P3 对照组（good∧on_time）补足 p3_control_target；
      P4 全局 rank 填满 n_target。
    返回 {selected: [review_key 按 rank 升序], phases: {p1,p2,p3,p4 新增计数},
          cells: 各格池内规模, state_pool: 各州池内规模}。
    """
    ranked = sorted(pool, key=lambda c: (rank_of(seed, c["review_key"]), c["review_key"]))
    cells: dict[tuple, int] = {}
    state_pool: dict[str, int] = {}
    controls_ranked = []
    for c in ranked:
        s = strata_of(c)
        cell = (s["score_band"], s["logistics"])
        cells[cell] = cells.get(cell, 0) + 1
        st = c.get("customer_state") or "NULL"
        state_pool[st] = state_pool.get(st, 0) + 1
        if s["score_band"] == "good" and s["logistics"] == "on_time":
            controls_ranked.append(c["review_key"])

    selected: list[str] = []
    seen: set[str] = set()
    phases = {"p1": 0, "p2": 0, "p3": 0, "p4": 0}

    def take(c: dict) -> bool:
        if c["review_key"] in seen:
            return False
        seen.add(c["review_key"])
        selected.append(c["review_key"])
        return True

    cell_taken: dict[tuple, int] = {}
    for c in ranked:
        s = strata_of(c)
        cell = (s["score_band"], s["logistics"])
        if cell_taken.get(cell, 0) < p1_cell_quota:
            if take(c):
                cell_taken[cell] = cell_taken.get(cell, 0) + 1
                phases["p1"] += 1

    state_taken: dict[str, int] = {}
    states_sorted = sorted(state_pool)
    ranked_by_state: dict[str, list] = {}
    for c in ranked:
        ranked_by_state.setdefault(c.get("customer_state") or "NULL", []).append(c)
    for st in states_sorted:
        got = 0
        for c in ranked_by_state.get(st, []):
            if got >= p2_state_quota:
                break
            if c["review_key"] in seen:
                continue
            if take(c):
                got += 1
                phases["p2"] += 1

    control_selected = sum(1 for k in selected if k in set(controls_ranked))
    if control_selected < p3_control_target:
        ctrl_set = set(controls_ranked)
        for c in ranked:
            if control_selected >= p3_control_target:
                break
            if c["review_key"] not in ctrl_set or c["review_key"] in seen:
                continue
            if take(c):
                control_selected += 1
                phases["p3"] += 1

    for c in ranked:
        if len(selected) >= n_target:
            break
        if c["review_key"] in seen:
            continue
        if take(c):
            phases["p4"] += 1

    selected.sort()  # 规范顺序：review_key 字典序（与选择阶段解耦，重跑一致）
    return {"selected": selected, "phases": phases,
            "cells": {f"{k[0]}|{k[1]}": v for k, v in sorted(cells.items())},
            "state_pool": dict(sorted(state_pool.items())),
            "control_pool": len(controls_ranked),
            "pool_size": len(pool)}


# ------------------------------------------------------------------ 交叉核对


def crosscheck_fields(cand: dict, ds02: dict) -> list[str]:
    """Doris 候选行 vs DS02 上下文逐字段比对；返回不一致字段列表（空=一致）。"""
    bad = []
    if str(cand.get("review_id") or "") != str(ds02.get("review_id") or ""):
        bad.append("review_id")
    if str(cand.get("order_id") or "") != str(ds02.get("order_id") or ""):
        bad.append("order_id")
    if cand.get("review_score") is not None and ds02.get("review_score") is not None:
        if int(cand["review_score"]) != int(ds02["review_score"]):
            bad.append("review_score")
    elif (cand.get("review_score") is None) != (ds02.get("review_score") is None):
        bad.append("review_score")
    for f in ("review_creation_date", "review_answer_timestamp"):
        a, b = cand.get(f), ds02.get(f)
        if _norm_ts(a) != _norm_ts(b):
            bad.append(f)
    return bad


def _norm_ts(v) -> str | None:
    if v is None or v == "":
        return None
    s = str(v).strip()
    return s[:19]


# ------------------------------------------------------------------ manifest identity


def build_identity(*, selection_rule_id: str, seed: str, n_target: int, strata_def: dict,
                   phases_cfg: dict, source9: dict, ds02: dict, d6: dict, contracts: dict,
                   help_center_kb: dict, sanitize: dict, population: dict,
                   records: list[dict]) -> dict:
    """内容寻址 identity：不含自身 hash/输出路径/当前 pointer/墙钟/报告/后生成 ID。"""
    return {
        "selection_rule_id": selection_rule_id,
        "seed": seed,
        "n_target": n_target,
        "strata_def": strata_def,
        "phase_config": phases_cfg,
        "source9_csv_sha256": dict(sorted(source9.items())),
        "ds02": dict(sorted(ds02.items())),
        "d6": dict(sorted(d6.items())),
        "contracts": dict(sorted(contracts.items())),
        "help_center_kb": dict(sorted(help_center_kb.items())),
        "sanitize": dict(sorted(sanitize.items())),
        "population": dict(sorted(population.items())),
        "records": sorted((dict(sorted(r.items())) for r in records),
                          key=lambda r: r["review_key"]),
    }


def identity_records_base(rec: dict) -> dict:
    """identity records 只保留决定语料内容的字段（advisory §3.2 corpus identity_in）。

    接受 map 记录形态：hash 字段在 rec["hashes"]、版本在 rec["text"]（缺省回落平铺键）。"""
    hashes = rec.get("hashes") or {}
    text = rec.get("text") or {}
    out = {}
    for k in ("review_key", "order_id", "source_ordinal", "review_id", "review_score",
              "is_representative_d04"):
        out[k] = rec.get(k)
    for k in ("raw_title_sha256", "raw_message_sha256", "pt_title_sha256",
              "pt_message_sha256", "sanitized_text_sha256"):
        out[k] = hashes.get(k, rec.get(k))
    out["sanitized_version"] = text.get("sanitized_version", rec.get("sanitized_version"))
    return out


EXCLUDE_IDENTITY_KEYS = (
    "corpus_version", "manifest_sha256", "envelope", "paths", "pointer", "generated_at",
    "binding", "doc_id", "chunk_id", "dataset_id", "index_version", "report",
)
