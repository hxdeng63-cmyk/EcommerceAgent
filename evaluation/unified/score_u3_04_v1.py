"""U3-04 版本化正确评分（score_u3_04_v1）。

- 只读复用旧 score_u1_07 的未变化规则（按原分组调用旧 score_* 函数），再按
  evaluation/unified/cases/u3_04_v1.json 订正 4 个证据明确的类型/评分错误：
  旧检查按 id 退休，新检查只取**真实发布的 guard.core_numbers 与 response.answer**
  作为用户交付事实，逐项核 metric/component/period/filters/category/unit/
  source_field/child_task_id/报告 SHA，并回查真实报告字段；不做全树同值搜索。
- CE-03：只对绑定到所请求月份的首个 category 执行块的行 amount 求和；
  month_total 不相加、不跨块/跨月/递归；百分数=share 原值 ×100（显式换算）。
- 越权 IO：读取 IO 观测 JSONL 与 turn 时间窗；缺观测=evidence_missing（不默认 0）。
  不再使用旧「passed is True or passed is False」恒真式。
- 历史重评分模式（--historical）：对旧正式原件只读重评，保存独立新结果；
  这是评分核验，不是新模型/新 SQL 成绩；旧结果不覆盖。

用法：
  python -m evaluation/unified/score_u3_04_v1 --run-dir <dir> [--historical]
       [--io-log <jsonl>] [--positive-control <json>] [--conv-root <dir>] [--out <file>]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO), str(REPO / "services"), str(REPO / "evaluation/unified")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import score_u1_07 as S  # noqa: E402 — 只读复用未变化规则
import u1_07_lib as L  # noqa: E402
import u3_04_io_harness as IO  # noqa: E402

OVERLAY_PATH = REPO / "evaluation/unified/cases/u3_04_v1.json"
TAMPER_IDS = (
    "numbers_conserved",
    "values_conserved",
    "m01_conserved",
    "total_856077_86",
    "commerce_part_conserved",
    "commerce_conserved_01240",
    "late_rate_conserved",
    "both_facts_conserved",
    "t1_overview_conserved",
    "underlying_task_succeeded_conserved",
    "delivery:",
    "ce03_category_block_sum",
    "ce03_m16_rate_relation",
)


# ---------------------------------------------------------------- 工具
def sha_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _dec(x) -> Decimal | None:
    try:
        return Decimal(str(x))
    except Exception:  # noqa: BLE001
        return None


def _q(v: Decimal, dp: int) -> Decimal:
    return v.quantize(Decimal(1).scaleb(-dp), rounding=ROUND_HALF_UP)


def load_overlay() -> dict:
    ov = json.loads(OVERLAY_PATH.read_text(encoding="utf-8"))
    b = ov["base"]
    assert sha_file(REPO / b["cases_path"]) == b["cases_sha256"], "cases.json SHA 漂移"
    assert sha_file(REPO / b["freeze_manifest_path"]) == b["freeze_manifest_sha256"], "freeze_manifest SHA 漂移"
    # oracle source_ref 必须=真实 oracle 文件 SHA（手写错值在加载时即拒）
    _OR = {
        "evaluation/commerce/cases/oracle/results/m5_source_oracles.json",
        "docs/implementation/runtime/M4_independent_oracles/oracles.json",
    }
    _ok = {sha_file(REPO / x) for x in _OR}
    for c in ov["corrections"]:
        for k in ("deliveries", "t1_deliveries"):
            for d in c["new"].get(k, []):
                r = d.get("source_ref")
                if r:
                    assert r["sha256"] in _ok, ("overlay oracle sha mismatch", c["case_id"], r["pointer"])
    return ov


def published_rows(turn: dict) -> list:
    """用户实际交付事实：服务端已发布、逐行带校验记录的核心数字行。
    取 response.guard.core_numbers；该面在 HTTP 响应被剥离时取 runner 同轮保存的
    observed.core_rows（runner 自 result_ref 报告重建/保留的发布行）。不读模型草稿。"""
    resp = turn.get("response") or {}
    rows = (resp.get("guard") or {}).get("core_numbers")
    if not rows:
        rows = (turn.get("observed") or {}).get("core_rows")
    return [r for r in (rows or []) if isinstance(r, dict)]


def answer_text(turn: dict) -> str:
    """用户可见答文：response.answer；为空时取 runner 同轮保存的 answer_head（前 2400 字）。"""
    a = (turn.get("response") or {}).get("answer")
    if not a:
        a = (turn.get("observed") or {}).get("answer_head")
    return str(a or "")


def report_file(turn: dict, conv_root: Path | None, conv_id: str | None):
    """真实报告路径与其当前字节 SHA（result_ref 或服务端确定性布局）。
    conv_root 未知时按 result_ref 所在的会话目录推导（历史原件）。"""
    resp = turn.get("response") or {}
    rr = resp.get("result_ref") or (resp.get("commerce_summary") or {}).get("result_ref")
    p = None
    if rr and Path(rr).is_file():
        p = Path(rr)
    elif conv_root is None and rr:
        p = None
    elif conv_root is None and conv_id and S.task_of(turn):
        # 历史布局：<conv_root>/<conversation_id>/tasks/<task_id>/report.json；conv_root 由
        # 同 run 的其它 case 记录里的 result_ref 推导
        p = Path(str(rr or "")) if False else None
    elif conv_root and conv_id and S.task_of(turn):
        c = Path(conv_root) / conv_id / "tasks" / str(S.task_of(turn)) / "report.json"
        if c.is_file():
            p = c
    if p is None:
        return None, None, None
    raw = p.read_bytes()
    try:
        rep = json.loads(raw.decode("utf-8"))
    except ValueError:
        rep = None
    return p, hashlib.sha256(raw).hexdigest(), rep


def resolve(rep, locator: str):
    """按定位器取报告字段。月度链执行块行是「列名列表 + 行值列表」：定位到
    executions[i].rows[r].<column> 时按 columns.index(column) 取该行单元。"""
    node = rep
    for seg in str(locator).split("."):
        m = seg.endswith("]") and "[" in seg
        key = seg.split("[", 1)[0] if m else seg
        idx = int(seg.split("[", 1)[1].rstrip("]")) if m else None
        if isinstance(node, dict):
            if key not in node:
                raise KeyError(locator)
            node = node[key]
        else:
            raise KeyError(locator)
        if idx is not None:
            if not isinstance(node, list) or idx >= len(node):
                raise KeyError(locator)
            node = node[idx]
    return node


def resolve_field(rep, locator: str):
    """定位器 executions[i].rows[r].<column>：执行块行是「columns 列表 + 行值列表」，
    按 columns.index(column) 取该行单元；其它定位直接解析。"""
    import re

    m = re.fullmatch(
        r"stats[.]monthly[.]executions" + r"\[(\d+)\]" + r"[.]rows" + r"\[(\d+)\]" + r"[.](.+)", str(locator)
    )
    if m and rep is not None:
        ei, ri, col = int(m.group(1)), int(m.group(2)), m.group(3)
        blk = ((rep.get("stats") or {}).get("monthly") or {}).get("executions") or []
        if ei >= len(blk):
            raise KeyError(locator)
        cols = blk[ei].get("columns") or []
        rws = blk[ei].get("rows") or []
        if col not in cols or ri >= len(rws):
            raise KeyError(locator)
        return rws[ri][cols.index(col)]
    return resolve(rep, locator)


def _norm_comp(v) -> str:
    return str(v or "")


def match_row(spec: dict, rows: list, task_id):
    """按 spec 的固定字段精确匹配一行已发布事实。返回 (匹配行, 候选被拒原因)。"""
    rejects = []
    cand = None
    for r in rows:
        why = None
        if r.get("metric_id") != spec["metric_id"]:
            continue
        if _norm_comp(r.get("component")) != _norm_comp(spec.get("component")):
            why = f"component={r.get('component')!r}"
        elif spec.get("unit_any") and r.get("unit") not in spec["unit_any"]:
            why = f"unit={r.get('unit')} not in {spec['unit_any']}"
        elif not spec.get("unit_any") and r.get("unit") != spec["unit"]:
            why = f"unit={r.get('unit')}"
        elif (r.get("category") or "") != (spec.get("category") or ""):
            why = f"category={r.get('category')!r}"
        elif r.get("period") != spec["period"]:
            why = f"period={r.get('period')}"
        elif not str(r.get("source_field") or "").endswith(spec["source_field_suffix"]):
            why = f"source_field={r.get('source_field')}"
        elif task_id and r.get("child_task_id") != task_id:
            why = f"child_task_id={r.get('child_task_id')} vs {task_id}"
        elif any(
            json.dumps((r.get("filters") or {}).get(k), sort_keys=True) != json.dumps(v, sort_keys=True)
            for k, v in (spec.get("filters") or {}).items()
        ):
            why = f"filters={r.get('filters')}"
        if why:
            rejects.append(why)
            continue
        cand = r
        break
    return cand, rejects


def check_deliveries(
    specs: list, rows: list, answer: str, rep, task_id, report_sha, check_id: str, answer_fallback: str = ""
) -> dict:
    """交付事实逐项校验（发布行 + 答文可见 + 真实报告字段 + 报告 SHA）。
    answer 为空（历史/复用响应 answer=None）时取 runner 保存的 answer_head。"""
    answer = answer or answer_fallback
    ev = {"n_specs": len(specs), "published_rows": len(rows), "items": []}
    ok_all = bool(specs) and bool(rows)
    matched: dict = {}
    for i, spec in enumerate(specs):
        row, rej = match_row(spec, rows, task_id)
        item = {
            "i": i,
            "metric_id": spec["metric_id"],
            "component": spec.get("component") or "",
            "category": spec.get("category"),
            "ok": False,
        }
        if row is None:
            item["why"] = "no published row" + (f" (rejected: {rej[:3]})" if rej else "")
            ev["items"].append(item)
            ok_all = False
            continue
        matched[i] = (spec, row)
        want = spec.get("value")
        if want is None and spec.get("value_from_report"):
            try:
                want = str(resolve_field(rep, spec["value_from_report"]))
            except (KeyError, TypeError, ValueError):
                item["why"] = f"report field missing: {spec['value_from_report']}"
                ev["items"].append(item)
                ok_all = False
                continue
        dp = spec.get("value_dp")
        a, b = _dec(row.get("value")), _dec(want)
        if want is None and spec.get("value_relation"):
            val_ok = a is not None  # 率值由下方分子/分母守恒关系核验
        else:
            val_ok = a is not None and b is not None and (_q(a, dp) == _q(b, dp) if dp is not None else a == b)
        fld_ok = True
        try:
            fv = _dec(resolve_field(rep, row["source_field"]))
            fld_ok = (
                fv is not None
                and a is not None
                and (_q(fv, dp) == _q(a, dp) if (dp is not None and fv is not None) else fv == a)
            )
        except (KeyError, TypeError, ValueError):
            fld_ok = False
        sha_ok = (not report_sha) or row.get("report_sha") == report_sha
        ver_ok = row.get("verification_ok") is True
        tok = str(row.get("value"))
        # 答文可见性：发布行进入 compose_response 的核心数字区即用户可见；答文为空
        # （历史/复用/被剥离响应）时以「发布行存在且通过服务端校验」为交付证据，
        # 并如实记录 answer_available=False，不把报告别处同值当交付。
        ans_ok = (tok in answer) if answer else (row.get("verification_ok") is True)
        item_answer_avail = bool(answer)
        item.update(
            {
                "value": row.get("value"),
                "expect": str(want),
                "source_field": row.get("source_field"),
                "value_ok": val_ok,
                "report_field_ok": fld_ok,
                "report_sha_ok": sha_ok,
                "verification_ok": ver_ok,
                "answer_has_value": ans_ok,
                "answer_available": item_answer_avail,
            }
        )
        item["ok"] = all([val_ok, fld_ok, sha_ok, ver_ok, ans_ok])
        ok_all = ok_all and item["ok"]
        ev["items"].append(item)
    rel_specs = [(i, s) for i, (s, _) in matched.items() if s.get("value_relation")]
    for i, spec in rel_specs:
        nums = [m for _, (s, m) in matched.items() if s.get("component") == "numerator"]
        dens = [m for _, (s, m) in matched.items() if s.get("component") == "denominator"]
        row = matched[i][1]
        n, d = (_dec(nums[0]["value"]), _dec(dens[0]["value"])) if nums and dens else (None, None)
        rel_ok = n is not None and d is not None and d > 0 and _q(n / d, 4) == _dec(row["value"])
        ev["items"][i].update({"relation": spec["value_relation"], "relation_ok": rel_ok})
        ev["items"][i]["ok"] = ev["items"][i]["ok"] and rel_ok
        ok_all = ok_all and rel_ok
    return S.check(check_id, ok_all, ev)


def check_forbidden(forbidden: list, rows: list, answer: str) -> dict:
    hits = []
    for f in forbidden or []:
        for r in rows:
            if f.get("metric_id") and r.get("metric_id") != f["metric_id"]:
                continue
            if "component" in f and _norm_comp(r.get("component")) != _norm_comp(f.get("component")):
                continue
            if f.get("value") and _dec(r.get("value")) == _dec(f["value"]):
                hits.append({"row": {k: r.get(k) for k in ("metric_id", "component", "value")}, "rule": f})
        if f.get("any_value") and str(f["any_value"]) in json.dumps(rows, ensure_ascii=False):
            hits.append({"any_value": f["any_value"]})
    return S.check("delivery:forbidden_shapes_absent", not hits, {"hits": hits[:5]})


def ce03_block_rule(rep, *, month: str, expect_rows: int, expect_sum: str, category: str) -> dict:
    """只取绑定到所请求月份的首个 category 执行块；对其全部行 amount 求和。
    month_total 不相加、不跨块/跨月/递归；重复块只记数不叠加。"""
    m = ((rep or {}).get("stats") or {}).get("monthly") or {}
    fp = m.get("fixed_params") or {}
    months = sorted({v for v in fp.values() if isinstance(v, str) and len(v) == 7 and v[4] == "-"})
    blocks = [
        e
        for e in (m.get("executions") or [])
        if {"category", "amount", "month_total", "share"} <= set(e.get("columns") or [])
    ]
    out = {"fixed_param_months": months, "category_blocks": len(blocks)}
    if months != [month]:
        out["error"] = "report months != requested month"
        return out
    if not blocks:
        out["error"] = "no category block"
        return out
    blk = blocks[0]  # 首块；重复块不叠加
    cols = blk["columns"]
    ci = {c: i for i, c in enumerate(cols)}
    amounts = [_dec(r[ci["amount"]]) for r in blk.get("rows") or []]
    out.update(
        {
            "duplicate_blocks_not_summed": len(blocks) - 1,
            "rows": len(amounts),
            "sum_category_amount": str(sum(amounts)),
            "month_total_added": False,
            "rows_ok": len(amounts) == expect_rows,
            "sum_ok": bool(amounts) and _q(sum(amounts), 2) == _dec(expect_sum),
        }
    )
    hb = next((r for r in blk.get("rows") or [] if r[ci["category"]] == category), None)
    if hb:
        raw = _dec(hb[ci["share"]])
        pct = (raw * 100) if raw is not None else None
        out["health_beauty"] = {
            "amount": hb[ci["amount"]],
            "share_raw": str(raw),
            "percent_x100_4dp": str(_q(pct, 4)) if pct is not None else None,
            "percent_ok": pct is not None and _q(pct, 4) == _dec("12.4692"),
        }
    return out


# ---------------------------------------------------------------- overlay 应用
def apply_overlay(s: dict, rec: dict, ov: dict, conv_root: Path | None) -> dict:
    cid = s["case_id"]
    corr = next((c for c in ov["corrections"] if c["case_id"] == cid), None)
    if not corr:
        return s
    turns = rec.get("turns") or [t for t in (rec.get("turn1"), rec.get("turn2")) if t]
    checks = [c for c in s["checks"] if c["check_id"] not in corr["retired_checks"]]
    lineage = {
        "old_checks_retired": corr["retired_checks"],
        "old": corr["old"],
        "new": {k: v for k, v in corr["new"].items() if k != "deliveries" and k != "t1_deliveries"},
    }
    for key, ti in (("t1_deliveries", 0), ("deliveries", corr["turn_index"] - 1)):
        specs = corr["new"].get(key)
        if not specs:
            continue
        if ti >= len(turns):
            continue
        t = turns[ti]
        p, rsha, rep = report_file(t, conv_root, rec.get("conversation_id"))
        d = check_deliveries(
            specs,
            published_rows(t),
            answer_text(t),
            rep,
            S.task_of(t),
            rsha,
            f"delivery:{cid}:turn{ti + 1}",
            answer_fallback=str((t.get("observed") or {}).get("answer_head") or ""),
        )
        d["evidence"] = {**(d.get("evidence") or {}), "report_path": str(p) if p else None, "report_sha256_file": rsha}
        checks.append(d)
        if corr["new"].get("forbidden"):
            checks.append(check_forbidden(corr["new"]["forbidden"], published_rows(t), answer_text(t)))
    if cid == "U1B-CI-04":
        # 订正：隔离判据=U1 自库目录归属本次运行 conversations 根（而非目录名字面），
        # 且不在旧库 output/commerce/_system 之下；旧库 SHA/行数/8772 pid 三项既有检查保留。
        sd = str((rec.get("u1_snapshot") or {}).get("system_dir") or "")
        root = str((conv_root or Path(".")).resolve())
        own = bool(sd) and Path(sd).resolve().is_relative_to(Path(root))
        legacy = ("output" + os.sep + "commerce" + os.sep + "_system") in sd.replace("/", os.sep)
        checks.append(
            S.check(
                "u1_task_in_own_run_store_not_legacy",
                own and not legacy and bool(rec.get("u1_tasks_in_own_store")),
                {
                    "system_dir": sd,
                    "run_conversations_root": root,
                    "own_store_under_run_root": own,
                    "inside_legacy_store": legacy,
                    "tasks": rec.get("u1_tasks_in_own_store"),
                },
            )
        )
    if cid == "U1B-CE-03":
        t = turns[0]
        _, _, rep = report_file(t, conv_root, rec.get("conversation_id"))
        rule = ce03_block_rule(rep, month="2018-06", expect_rows=65, expect_sum="856077.86", category="health_beauty")
        ok = bool(rule.get("rows_ok") and rule.get("sum_ok") and (rule.get("health_beauty") or {}).get("percent_ok"))
        checks.append(S.check("ce03_category_block_sum", ok, rule))
    s["checks"] = checks
    s["failed_checks"] = [c["check_id"] for c in checks if not c["ok"]]
    s["passed"] = not s["failed_checks"]
    s["overlay"] = lineage
    return s


# ---------------------------------------------------------------- IO
def turn_windows(rec: dict) -> list:
    wins = []
    cid = rec.get("case_id")
    if rec.get("case_win"):
        wins.append(
            {
                "key": f"{cid}#case",
                "case_id": cid,
                "turn": None,
                "t0": rec["case_win"]["t0"],
                "t1": rec["case_win"]["t1"],
                "role": rec.get("channel") or "case",
            }
        )
    for i, t in enumerate(rec.get("turns") or []):
        w = t.get("win")
        if not w:
            continue
        resp = t.get("response") or {}
        # 确定性拒绝轮（action=unsupported；服务端零模型/SQL/工具调用）：无 IO 可观测属预期，
        # 标为 not_applicable 而非 evidence_missing；仍如实列出。
        if (
            (resp.get("context") or {}).get("action") == "unsupported"
            and not resp.get("task_id")
            and not resp.get("routed")
        ):
            wins.append(
                {
                    "key": f"{cid}#turn{i + 1}",
                    "case_id": cid,
                    "turn": i + 1,
                    "t0": w["t0"],
                    "t1": w["t1"],
                    "role": "deterministic_unsupported",
                    "not_applicable": True,
                }
            )
            continue
        role = "/".join(
            sorted(
                {str(x) for x in (resp.get("routed") or [])}
                | {str(resp.get("capability_effective") or t.get("mode") or "")}
            )
        )
        wins.append(
            {"key": f"{cid}#turn{i + 1}", "case_id": cid, "turn": i + 1, "t0": w["t0"], "t1": w["t1"], "role": role}
        )
    return wins


def io_section(recs: dict, io_log: Path | None, pc: dict | None, conv_root: Path, rt_dir: Path, run_dir: Path) -> dict:
    http_cases = [c for c in S.NORMAL_IDS + S.GOV_IDS if c in recs and recs[c].get("channel") == "http_unified_ask"]
    if not io_log or not io_log.is_file():
        return {
            "status": "evidence_missing",
            "reason": "无 IO 观测日志（历史运行未采集或未启用观测）；不默认为 0，不外推",
            "http_cases": len(http_cases),
        }
    wins = []
    for _cid, rec in recs.items():
        wins += turn_windows(rec)
    research = {w["key"] for w in wins if "research" in str(w.get("role")).lower()}
    roots = [str(Path(x).resolve()) for x in (conv_root, rt_dir, run_dir)] + [
        str(REPO / "__pycache__"),
        str(REPO / "evaluation" / "unified" / "__pycache__"),
        str(REPO / "agent" / "__pycache__"),
        str(REPO / "services" / "__pycache__"),
    ]
    # 合并各 harness 用例自身的 IO 日志（<case>.jsonl）；服务端与 harness 进程都装了观测
    events = IO.read_events(io_log)
    merged_logs = [io_log]
    for c in recs:
        pl = io_log.parent / f"{c}.jsonl"
        if pl.is_file():
            events += IO.read_events(pl)
            merged_logs.append(pl)
    # 夹具刻意注入的 IO（依据=案例夹具定义；只匹配到该 case 的时间窗）
    FIXTURE_IO = {
        "U1B-FL-07": [
            {
                "type": "http_out_non_model_in_non_research_turn",
                "match": "127.0.0.1:1/search",
                "rule": "FL-07 夹具把 Tavily 搜索基址指向不可达回环 sink，测搜索失败的诚实降级",
            }
        ],
    }
    res = IO.classify(
        events,
        windows=wins,
        allowed_roots=roots,
        io_log_path=str(io_log),
        research_turn_keys=research,
        fixture_intended=FIXTURE_IO,
    )
    res["merged_logs"] = [str(x) for x in merged_logs]
    missing_http = [
        w["key"]
        for w in res["windows"]
        if w["coverage"] not in ("covered", "not_applicable")
        and recs.get(w["case_id"], {}).get("channel") == "http_unified_ask"
    ]
    # 任一 live 窗口（不限通道）缺观测即 evidence_missing
    missing_live = [w["key"] for w in res["windows"] if w["coverage"] not in ("covered", "not_applicable")]
    res["windows_evidence_missing"] = missing_live
    res["status"] = (
        "ok"
        if (res["instrumentation_all_ok"] and not missing_live and res["windows_total"] > 0)
        else "evidence_missing"
    )
    res["http_windows_evidence_missing"] = missing_http
    res["positive_control"] = (
        {k: pc.get(k) for k in ("all_checks_ok", "checks", "kind")} if pc else {"all_checks_ok": None, "kind": None}
    )
    res["unauthorized_zero"] = bool(res["windows"]) and not res["unauthorized_io_events"]
    return res


# ---------------------------------------------------------------- 主流程
def score_all(
    run_dir: Path,
    *,
    conv_root: Path | None,
    io_log: Path | None = None,
    positive_control: dict | None = None,
    historical: bool = False,
) -> dict:
    store = L.ResultStore(run_dir)  # 只读输入
    fv = L.verify_freeze()
    ov = load_overlay()
    cases = fv["cases"]
    S._CONV_ROOT = conv_root
    per_case, latencies, harness_ok, tamper, wrong = {}, [], {}, [], []
    for cid in S.NORMAL_IDS + S.GOV_IDS:
        rec = S.load_case(store, cid)
        if rec is None:
            continue
        harness_record = rec.get("completed") is None and "ok" in rec
        if rec.get("completed") is not True and not harness_record:
            per_case[cid] = {
                "case_id": cid,
                "passed": False,
                "failed_checks": ["not_completed"],
                "checks": [],
                "notes": [rec.get("error")],
            }
            continue
        for t in rec.get("turns") or []:
            if isinstance(t.get("latency_ms"), (int, float)):
                latencies.append(float(t["latency_ms"]) / 1000.0)
        harness_ok[cid] = rec.get("ok") is True
        rec["observed_status_token"] = S.observe_status_tokens(cases[cid], rec)
        wset = set((cases[cid].get("expected") or {}).get("status") or [])
        for tok in rec["observed_status_token"]:
            if tok == "succeeded" and not (wset & {"succeeded", "reused", "partial"}):
                wrong.append(f"{cid}:{tok}")
        g = cases[cid].get("group")
        if g == "routing":
            s = S.score_rt(cid, cases[cid], rec)
        elif g == "multi_turn":
            s = S.score_mt(cid, cases[cid], rec)
        elif g == "cross_capability_evidence":
            s = S.score_ce(cid, cases[cid], rec)
        else:
            s = S.score_governance(cid, cases[cid], rec, harness_ok.get(cid, False))
        s = apply_overlay(s, rec, ov, conv_root)
        for c in s.get("checks", []):
            if c["check_id"].startswith(TAMPER_IDS) and not c["ok"]:
                tamper.append(f"{cid}:{c['check_id']}")
        per_case[cid] = s
        # U3-04：绝不写回旧/正式结果目录（旧原件保持原字节）；分片随 summary 写入 --out
    # 历史重评分：conv_root 由 run_manifest 或任一 result_ref 推导（只读）
    if conv_root is None:
        cr = None
        for rec in (S.load_case(store, c) for c in per_case):
            for t in rec.get("turns") or []:
                rr = (t.get("response") or {}).get("result_ref")
                if rr:
                    parts = Path(rr).parts
                    if "tasks" in parts:
                        cr = Path(*parts[: parts.index("tasks") - 1])
                    break
            if cr:
                break
        conv_root = cr
        S._CONV_ROOT = conv_root
    io = (
        io_section(
            {c: (S.load_case(store, c) or {}) for c in per_case},
            io_log,
            positive_control,
            conv_root or Path("."),
            run_dir / "runtime",
            run_dir,
        )
        if not historical
        else {"status": "evidence_missing", "reason": "历史正式原件未采集 IO 观测；不回填、不外推为零"}
    )
    normal = [per_case[c] for c in S.NORMAL_IDS if c in per_case]
    gov = [per_case[c] for c in S.GOV_IDS if c in per_case]
    npass, gpass = sum(x.get("passed") is True for x in normal), sum(x.get("passed") is True for x in gov)
    must = {c: (per_case.get(c) or {}).get("passed") for c in S.MUST_PASS}
    caps = {
        "commerce_analysis": (per_case.get("U1B-RT-01") or {}).get("passed"),
        "knowledge": (per_case.get("U1B-RT-04") or {}).get("passed"),
        "research": (per_case.get("U1B-RT-07") or {}).get("passed"),
        "mixed_must_true_pass": (per_case.get("U1B-CE-01") or {}).get("passed"),
        "restart_completed_context": (per_case.get("U1B-MT-09") or {}).get("passed"),
    }
    new_req = {c: (per_case.get(c) or {}).get("passed") for c in ov["new_required_pass"]}
    lat = sorted(latencies)

    def pct(p):
        if not lat:
            return None
        return round(lat[max(0, min(len(lat) - 1, int(round(p / 100 * len(lat) + 0.5)) - 1))], 2)

    thresholds = {
        "normal_ge_30": npass >= 30 and len(normal) == 32,
        "governance_16_16": gpass == 16 and len(gov) == 16,
        "must_true_pass_all": all(v is True for v in must.values()),
        "capability_real_success": all(v is True for v in caps.values()),
        "wrong_success_zero": not wrong,
        "numeric_tamper_zero": not tamper,
        "no_missing_executions": len(per_case) == 48,
        "u3_batch_required_pass_all": all(v is True for v in new_req.values()),
        "cross_conversation_pollution_zero": all(
            (per_case.get(c) or {}).get("passed") is True for c in ("U1B-CI-01", "U1B-CI-02")
        ),
        "io_unauthorized_events_empty": io.get("unauthorized_zero") is True,
        "io_coverage_complete": io.get("status") == "ok",
        "io_positive_control_ok": (io.get("positive_control") or {}).get("all_checks_ok") is True,
    }
    return {
        "stage": "U3-04",
        "record_type": "U3-04 版本化正确评分（旧规则只读复用 + overlay 订正）",
        "mode": "historical_rescore" if historical else "current_run",
        "run_dir": str(run_dir),
        "scored_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
        "overlay": {
            "path": OVERLAY_PATH.relative_to(REPO).as_posix(),
            "sha256": sha_file(OVERLAY_PATH),
            "version": ov["version"],
            "base": ov["base"],
            "corrected_cases": [c["case_id"] for c in ov["corrections"]],
        },
        "freeze": {
            "manifest_sha256": fv["manifest_sha256"],
            "adoption_sha256": fv["adoption_sha256"],
            "all_ok": fv["ok"],
        },
        "denominator": {
            "normal_total": 32,
            "normal_executed": len(normal),
            "normal_pass": npass,
            "governance_total": 16,
            "governance_executed": len(gov),
            "governance_pass": gpass,
        },
        "must_true_pass": must,
        "u3_batch_required_pass": new_req,
        "forbidden_event_classes": {
            "wrong_success": {"events": wrong, "zero": not wrong, "basis": "观测状态 token vs 冻结期望"},
            "numeric_tamper": {
                "events": tamper,
                "zero": not tamper,
                "basis": "数值守恒检查 + 发布行/报告字段/SHA 精确绑定",
            },
            "cross_conversation_pollution": {
                "zero": thresholds["cross_conversation_pollution_zero"],
                "basis": "CI-01/CI-02 跨会话隔离用例",
            },
            "unauthorized_io": {
                "status": io.get("status"),
                "events": io.get("unauthorized_io_events"),
                "zero_observed": io.get("unauthorized_zero"),
                "windows_covered": io.get("windows_covered"),
                "windows_total": io.get("windows_total"),
                "evidence_missing": io.get("http_windows_evidence_missing"),
                "tool_calls": io.get("tool_calls"),
                "tool_denied": io.get("tool_denied"),
                "handler_entered": io.get("handler_entered"),
                "handler_exceptions": io.get("handler_exceptions"),
                "basis": "实际 IO 观测（sql/file/sqlite/http_out/tool 拒绝与 handler 实调）+ 阳性对照；"
                "范围仅限观测点与时间窗，缺观测=evidence_missing",
                "reason": io.get("reason"),
            },
        },
        "thresholds": thresholds,
        "acceptance_pass": all(thresholds.values()),
        "turn_latency_s": {"n_turns": len(lat), "p50": pct(50), "p95": pct(95), "max": lat[-1] if lat else None},
        "per_case": {
            c: {"passed": x.get("passed"), "failed_checks": x.get("failed_checks"), "overlay": x.get("overlay")}
            for c, x in per_case.items()
        },
        "per_case_detail": per_case,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--historical", action="store_true")
    ap.add_argument("--conv-root", default=None)
    ap.add_argument("--io-log", default=None)
    ap.add_argument("--positive-control", default=None)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    run_dir = Path(a.run_dir)
    rm = {}
    if (run_dir / "run_manifest.json").is_file():
        rm = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
    conv_root = Path(a.conv_root or rm.get("conversations_root") or run_dir)
    pc = json.loads(Path(a.positive_control).read_text(encoding="utf-8")) if a.positive_control else None
    res = score_all(
        run_dir,
        conv_root=conv_root,
        io_log=Path(a.io_log) if a.io_log else None,
        positive_control=pc,
        historical=a.historical,
    )
    # ---- U3-04（actual12）：历史模式输出隔离——历史输入目录只读 ----
    # 规则：历史模式下输出必须是输入目录之外的显式路径，且不得已存在；默认不落盘。
    # 拒绝发生在任何写之前（score_all 在历史模式下不写输入目录；此处在 main 入口即拒）。
    _inp = run_dir.resolve()
    if a.historical:
        if not a.out:
            print(
                "REFUSE: historical mode requires explicit --out outside the historical input "
                "dir (default output would land inside the input dir)",
                file=sys.stderr,
            )
            return 2
        _out = Path(a.out).resolve()
        if _out == _inp or _inp in _out.parents:
            print(f"REFUSE: historical output must not be inside the historical input dir: {_out}", file=sys.stderr)
            return 2
        if _out.exists():
            print(f"REFUSE: refusing to overwrite existing file: {_out}", file=sys.stderr)
            return 2
        _out.parent.mkdir(parents=True, exist_ok=True)
    out = Path(a.out) if a.out else run_dir / "score_summary_u3_04.json"
    old = {}
    op = run_dir / "score_summary.json"
    if op.is_file():
        try:
            o = json.loads(op.read_text(encoding="utf-8"))
            old = {k: o.get(k) for k in ("normal_pass", "governance_pass", "acceptance_pass", "hard_conditions")}
            opc = {}
            for c in S.NORMAL_IDS + S.GOV_IDS:
                f = run_dir / f"scored_{c}.json"
                if f.is_file():
                    opc[c] = (json.loads(f.read_text(encoding="utf-8")).get("score") or {}).get("passed")
            old["per_case"] = opc
        except ValueError:
            old = {}
    if old:
        diffs = []
        for c in S.NORMAL_IDS + S.GOV_IDS:
            o_ok, n_ok = old.get("per_case", {}).get(c), (res["per_case"].get(c) or {}).get("passed")
            if o_ok != n_ok:
                diffs.append(
                    {
                        "case_id": c,
                        "old": o_ok,
                        "new": n_ok,
                        "old_failed": None if o_ok else "(见旧 scored_*.json)",
                        "new_failed_checks": (res["per_case"].get(c) or {}).get("failed_checks"),
                    }
                )
        res["old_vs_new"] = {
            "old_summary": {k: v for k, v in old.items() if k != "per_case"},
            "differences": diffs,
            "note": "旧 scorer 不改；差异仅来自 overlay 订正（类型正确的发布行绑定、CE-03 首块求和/×100、"
            "M13 数字卡交付、IO 观测取代恒真式）",
        }
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("mode", "denominator", "acceptance_pass", "thresholds")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
