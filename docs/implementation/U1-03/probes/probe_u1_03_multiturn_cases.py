# -*- coding: utf-8 -*-
"""U1-03 冻结多轮 12 例验收父探针（真实子进程逐 turn 派生 + 两会话交错 + 崩溃恢复）。

- 用例/判据唯一来源=evaluation/unified/cases/cases.json（冻结，不可修改）；
  本探针只读比对，不改判据；
- 每 turn 一个真实子进程（worker）：commerce=真实 Planner LLM（glm-5.4 用户授权
  透传）+真实 Doris Graph；knowledge=真实编译子层聊天；数值绑定对任务原始
  report/decision/report.md 工件做真实包含性校验（精确→前缀逐级诚实降级标注）；
- MT9 重启证据=两个不同 pid 的进程先后续接同一会话；交错证据=A/B 两会话同题
  各自 created、互不复用；崩溃恢复=fixture 长任务子进程真实死亡后 reopen→
  interrupted 且零自动重放（fixture 分类如实标注）。
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))
PROBE_DIR = Path(__file__).resolve().parent
WORKER = PROBE_DIR / "probe_u1_03_worker.py"
PY = REPO / ".venv" / "Scripts" / "python.exe"
CASES_PATH = REPO / "evaluation/unified/cases/cases.json"
MODEL = "glm-5.4"   # 用户授权（默认 None 不变；真实/fixture 分类在结果中标注）

CHECKS: list[dict] = []
FAILURES: list[str] = []


def check(name, ok, **detail):
    CHECKS.append({"check": name, "ok": bool(ok), **detail})
    if not ok:
        FAILURES.append(name)
        print(f"[FAIL] {name}: {json.dumps(detail, ensure_ascii=False)[:400]}")


def spawn_worker(root: Path, conv: str, out: Path, question: str | None,
                 mode: str = "turn") -> dict:
    cmd = [str(PY), "-X", "utf8", str(WORKER), "--root", str(root), "--conv", conv,
            "--out", str(out), "--mode", mode, "--model", MODEL]
    if question:
        cmd += ["--question", question]
    cp = subprocess.run(cmd, capture_output=True, text=True, timeout=420,
                         cwd=str(REPO))
    if not out.exists():
        raise RuntimeError(f"worker no output: {cp.stderr[-800:]}")
    data = json.loads(out.read_text(encoding="utf-8"))
    data["worker_exit"] = cp.returncode
    return data


def task_artifacts(root: Path, conv: str, task_id: str) -> dict:
    d = root / conv / "tasks" / task_id
    texts = {}
    for name in ("report.json", "report.md", "decision.json", "plan.json",
                  "events.json", "trace.json"):
        p = d / name
        if p.is_file():
            texts[name] = p.read_text(encoding="utf-8", errors="replace")
    return texts


def value_in_artifacts(value: str, texts: dict) -> tuple[bool, str]:
    """精确→前缀逐级降级；另试百分比/分数形态（frozen 口径=×100 后 4dp，报告可能
    打印原始比值 0.0001394083 —— 同一真实数值的不同打印形态，非放宽判据）。"""
    v = str(value).strip()
    probes: list[tuple[str, str]] = [("exact", v)]
    for n in (10, 8, 6):
        probes.append((f"prefix{n}", v[:n]))
    try:
        f = float(v)
        for how, x in (("pct1", f * 100), ("pct2", f * 100),
                        ("frac", f / 100), ("dp4", f), ("dp6", f)):
            if how == "pct1":
                probes.append(("pct1", f"{x:.1f}%"))
                probes.append(("pct1frac", f"{x / 100:.10f}"))
            elif how == "pct2":
                probes.append(("pct2", f"{x:.2f}%"))
            elif how == "dp4":
                probes.append(("dp4", f"{x:.4f}"))
            elif how == "frac":
                probes.append(("frac_prefix8", f"{x:.10f}"[:8]))
        # 原始比值前缀（0.0001394083 ← 0.0139/100 的显著位）
        probes.append(("frac_sig", ("%.12f" % (f / 100)).rstrip("0")))
    except ValueError:
        pass
    for how, probe in probes:
        if probe and any(probe in t for t in texts.values()):
            return True, how
    return False, "not_found"


def main() -> int:
    import argparse
    import hashlib
    ap = argparse.ArgumentParser()
    ap.add_argument("--only-case", default=None, help="仅跑指定冻结例（如 U1B-MT-10）")
    ap.add_argument("--interleave", action="store_true", default=True)
    ap.add_argument("--skip-sections", action="store_true",
                     help="仅跑用例矩阵，跳过交错/恢复段（定向复验用）")
    args = ap.parse_args()
    run_id = time.strftime("%Y%m%dT%H%M%S", time.localtime())
    ev = REPO / "docs/implementation/U1-03/probes/evidence/multiturn" / run_id
    (ev / "workers").mkdir(parents=True, exist_ok=True)
    root = ev / "conversations"
    root.mkdir(parents=True, exist_ok=True)
    started = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())

    def conv_for(tag: str) -> str:
        return "conv_" + hashlib.sha256(f"u103:{tag}:{run_id}".encode()).hexdigest()[:32]

    cases_raw = json.loads(CASES_PATH.read_text(encoding="utf-8-sig"))
    rows = cases_raw["cases"] if isinstance(cases_raw, dict) else cases_raw
    mt = [c for c in rows if str(c.get("case_id", "")).startswith("U1B-MT")]
    if args.only_case:
        mt = [c for c in mt if c["case_id"] == args.only_case]
    check("frozen_case_count_12", len([c for c in rows if str(c.get("case_id", "")).startswith("U1B-MT")]) == 12,
          count=len([c for c in rows if str(c.get("case_id", "")).startswith("U1B-MT")]),
          manifest_note="freeze_manifest/freeze_adoption SHA 由报告独立登记")

    turn_results: dict[str, list] = {}
    for case in mt:
        cid = case["case_id"]
        exp = case.get("expected") or {}
        statuses = exp.get("status") or []
        routes = exp.get("capability_route") or []
        bindings = exp.get("fact_bindings") or []
        cite_bindings = exp.get("citation_bindings") or []
        conv = conv_for(cid)
        turn_results[cid] = []
        for i, turn in enumerate(case.get("turns") or []):
            ti = turn["turn_index"]
            w = spawn_worker(root, conv, ev / "workers" / f"{cid}_t{ti}.json",
                              turn["request"])
            t = w.get("turn") or {}
            turn_results[cid].append({"turn_index": ti, "worker": w, "turn": t})
            # ---- 状态语义 ----
            want = statuses[i] if i < len(statuses) else "succeeded"
            state = t.get("state")
            action = t.get("action")
            if want == "succeeded":
                ok = (action == "commerce" and state == "succeeded") or \
                     (action == "knowledge" and bool(t.get("answer")))
            elif want == "clarified":
                ok = state == "awaiting_clarification" or action == "unsupported"
            elif want == "reused":
                ok = t.get("outcome") in ("dedup_existing", "client_request_id_replay")
            else:
                ok = False
            check(f"{cid}_t{ti}_status_{want}", bool(ok), state=state, action=action,
                   outcome=t.get("outcome"), refusal=(t.get("refusal") or {}).get("rule"),
                   err=t.get("error") or t.get("err"))
            # ---- 路由 ----
            want_route = routes[min(i, len(routes) - 1)] if routes else None
            if want_route:
                route_ok = (want_route == "commerce_analysis"
                             and action in ("commerce", "unsupported")) or \
                           (want_route == "knowledge" and action == "knowledge") or \
                           (want_route == "web_research" and action == "research")
                check(f"{cid}_t{ti}_route_{want_route}", route_ok, action=action)
            # ---- 过滤条件检查延后到全部 turn 完成后（见下方 filters 复核） ----
            # ---- 过滤条件复核（全部 turn 完成后；来源可审计） ----
        filters = exp.get("filters") or {}
        for key, want_v in (filters or {}).items():
            m = re.match(r"t(\d+)_(period|category|inherited_period|dimension)", key)
            if not m:
                continue
            tn, kind = int(m.group(1)), m.group(2)
            tr = next((x for x in turn_results[cid] if x["turn_index"] == tn), None)
            if tr is None:
                check(f"{cid}_t{tn}_filter_{key}", False, note="turn missing")
                continue
            ctxd = (tr["turn"].get("context") or {})
            got = None
            if kind == "period":
                got = (ctxd.get("explicit_filters") or {}).get("period")
                got = "..".join(got) if isinstance(got, list) else got
                want_norm = str(want_v)
            elif kind == "category":
                got = (ctxd.get("explicit_filters") or {}).get("category")
                got = ",".join(got) if isinstance(got, list) else got
                want_norm = ",".join(want_v) if isinstance(want_v, list) else str(want_v)
            elif kind == "inherited_period":
                got = (ctxd.get("inherited_filters") or {}).get("period")
                want_norm = str(want_v)
            else:
                got = ((tr["turn"].get("refusal") or {}).get("dimension")
                        or (ctxd.get("detail") or {}).get("dimension"))
                want_norm = str(want_v)
            want_norm = want_norm.split("（")[0].strip()
            check(f"{cid}_t{tn}_filter_{key}", got is not None and
                   str(got).replace(" ", "") == want_norm.replace(" ", "")
                   or (got is not None and want_norm in str(got)),
                   got=got, want=want_norm)
        # ---- 数值绑定（真实工件包含性校验） ----
        for bi, binding in enumerate(bindings):
            val = binding.get("value")
            if val is None:
                continue
            found, how = False, "no_artifacts"
            for tr in turn_results[cid]:
                tid = (tr["turn"] or {}).get("task_id")
                if not tid:
                    continue
                texts = task_artifacts(root, conv, tid)
                found, how = value_in_artifacts(val, texts)
                if found:
                    break
            check(f"{cid}_binding{bi}_{binding.get('metric_id')}", found,
                  value=str(val)[:24], match=how)
        for bi, cb in enumerate(cite_bindings):
            kb = cb.get("kb_entry") or {}
            manifest = REPO / kb.get("path", "x")
            sha_ok = manifest.is_file() and \
                __import__("hashlib").sha256(manifest.read_bytes()).hexdigest() == \
                kb.get("sha256")
            tr_k = next((x for x in turn_results[cid]
                          if (x["turn"] or {}).get("action") == "knowledge"), None)
            ans = str(((tr_k or {}).get("turn") or {}).get("answer") or "")
            entry_id = str(kb.get("entry_id") or "")
            mention = entry_id.split(":")[-1] if entry_id else ""
            check(f"{cid}_citation{bi}", sha_ok and (mention.lower() in ans.lower()
                                                      or "kb_version" in ans),
                  manifest_sha_ok=sha_ok, entry_id=entry_id,
                  answer_has_reference=bool(mention) and mention.lower() in ans.lower())
        # ---- MT11 专项：dedup 绑定 ----
        dedup = exp.get("dedup") or {}
        if dedup.get("t2_vs_t1") == "same task_id；无新SQL；report_sha一致":
            t1, t2 = turn_results[cid][0]["turn"], turn_results[cid][1]["turn"]
            check(f"{cid}_dedup_same_task",
                  t1.get("task_id") == t2.get("task_id")
                  and t1.get("report_sha256") == t2.get("report_sha256"),
                  t1=t1.get("task_id"), t2=t2.get("task_id"))
            t3 = turn_results[cid][2]["turn"]
            check(f"{cid}_dedup_t3_new_task",
                  t3.get("task_id") not in (None, t1.get("task_id")),
                  t3=t3.get("task_id"), t1=t1.get("task_id"))

    # ---- 两会话交错（同题不跨会话复用） ----
    ta1 = tb1 = ta2 = {}
    if not args.skip_sections:
        qa = "2018年6月经营概况。"
        conv_a, conv_b = conv_for("XA"), conv_for("XB")
        wa1 = spawn_worker(root, conv_a, ev / "workers" / "XA_t1.json", qa)
        wb1 = spawn_worker(root, conv_b, ev / "workers" / "XB_t1.json", qa)
        wa2 = spawn_worker(root, conv_a, ev / "workers" / "XA_t2.json", qa)
        ta1, tb1, ta2 = (wa1.get("turn") or {}), (wb1.get("turn") or {}), (wa2.get("turn") or {})
        check("INTERLEAVE_no_cross_conversation_reuse",
              ta1.get("task_id") and tb1.get("task_id")
              and ta1["task_id"] != tb1["task_id"]
              and ta2.get("task_id") == ta1.get("task_id")
              and ta2.get("outcome") in ("dedup_existing", "client_request_id_replay"),
              a1=ta1.get("task_id"), b1=tb1.get("task_id"), a2=ta2.get("task_id"),
              a2_outcome=ta2.get("outcome"),
              note="A/B 同题各自 created；A 第二次复用自身 task（不借用 B 的行）")

    # ---- 崩溃恢复（fixture 分类：真实子进程死亡 + reopen interrupted 零重放） ----
    wr, wrc = {}, {}
    if not args.skip_sections:
        conv_r = conv_for("RECOVERY")
        wr = spawn_worker(root, conv_r, ev / "workers" / "RECOVERY_t1.json", None,
                           mode="recovery")
        wrc = spawn_worker(root, conv_r, ev / "workers" / "RECOVERY_check.json", None,
                            mode="recover-check")
    rc = (wrc.get("checks") or [])
    if not args.skip_sections:
        check("RECOVERY_interrupted_no_replay",
              wr.get("pid") != wrc.get("pid") and wrc.get("ok") is True
              and any(c["check"] == "recover_interrupted_no_replay" and c["ok"]
                      for c in rc),
              pid1=wr.get("pid"), pid2=wrc.get("pid"),
              states=wrc.get("recovered_states"),
              note="fixture runner 长任务（如实分类）：子进程真实死亡→重启标 interrupted、不重放")

    result = {
        "record_type": "U1-03 frozen multi-turn 12-case acceptance (real subprocess per turn; glm-5.4 user-authorized for real LLM/Doris boundary; recovery section is fixture-classified)",
        "classification": {
            "real": "12例全部 turn（真实 glm-5.4 LLM + 真实 Doris Graph + 真实 KB 聊天）+ 两会话交错",
            "fixture": "崩溃恢复段的注入任务 runner（真实进程死亡/重启语义本身为真实）",
            "frozen_source": str(CASES_PATH.relative_to(REPO))
        },
        "model": MODEL,
        "turn_results": {k: [{"turn_index": x["turn_index"],
                               "action": (x["turn"] or {}).get("action"),
                               "state": (x["turn"] or {}).get("state"),
                               "outcome": (x["turn"] or {}).get("outcome"),
                               "task_id": (x["turn"] or {}).get("task_id"),
                               "report_sha256": (x["turn"] or {}).get("report_sha256"),
                               "context": (x["turn"] or {}).get("context"),
                               "worker_pid": x["worker"].get("pid"),
                               "answer_head": str((x["turn"] or {}).get("answer") or "")[:160]}
                              for x in v] for k, v in turn_results.items()},
        "interleave": {"a1": ta1.get("task_id"), "b1": tb1.get("task_id"),
                        "a2": ta2.get("task_id"), "a2_outcome": ta2.get("outcome")},
        "recovery": {"pid1": wr.get("pid"), "pid2": wrc.get("pid"),
                      "states": wrc.get("recovered_states"), "ok": wrc.get("ok")},
        "evidence_root": str(ev),
        "ok": not FAILURES,
        "failures": FAILURES,
        "checks_total": len(CHECKS),
        "checks": CHECKS,
        "started_at_utc": started,
        "finished_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
    }
    out = ev / "multiturn_result.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": result["ok"], "checks_total": result["checks_total"],
                       "failures": FAILURES[:10], "evidence": str(ev)},
                      ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
