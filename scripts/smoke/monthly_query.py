"""D07 受控月度经营问答 CLI（真实 Doris 执行链）。

用法（解释器=项目 venv）：
  python scripts/smoke/monthly_query.py --list
  python scripts/smoke/monthly_query.py --question compare_2018_06_07 --out docs/implementation/D07/reports/q1.md
  python scripts/smoke/monthly_query.py --all --out-dir docs/implementation/D07/reports
  python scripts/smoke/monthly_query.py --nl-eval --out docs/implementation/D07/nl_intent_eval.json
      （独立分列：LLM 意图理解测试——与固定模板金标分开，不并入通过门禁；未配置/失败如实记录）

退出码：0 成功；2 拒绝（guard/治理/参数）；4 驱动失败；5 版本漂移（结果已丢弃）。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))

from doris_client import ClientRefused, VersionDrift  # noqa: E402
from monthly_analysis import MonthlyAnalyzer, catalog  # noqa: E402


def _write(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def run_question(key: str, out: Path | None, analyzer: MonthlyAnalyzer) -> int:
    res = analyzer.answer(key)
    md = analyzer.render_markdown(res)
    record = {
        "question_key": key,
        "question": res.question,
        "intent": res.intent,
        "params": res.params,
        "executions": res.executions,
        "metrics_used": res.metrics_used,
        "versions": res.versions,
        "registry_used": res.registry_used,
        "exclusions": res.exclusions,
        "model_invoked": res.model_invoked,
        "call_chain": res.call_chain,
        "generated_at": _now(),
    }
    print(
        json.dumps(
            {
                "question_key": key,
                "status": "ok",
                "sqls": len(res.executions),
                "data_version": res.versions.get("before", {}).get("active_data_version"),
                "rows_total": sum(len(e["rows"]) for e in res.executions),
            },
            ensure_ascii=False,
        )
    )
    if out is not None:
        _write(out, md)
        _write(out.with_suffix(".json"), json.dumps(record, ensure_ascii=False, indent=1, default=str))
    return 0


def run_all(out_dir: Path | None, analyzer: MonthlyAnalyzer) -> int:
    rc = 0
    for key in catalog():
        out = (out_dir / f"{key}.md") if out_dir else None
        try:
            rc |= run_question(key, out, analyzer)
        except (ClientRefused, VersionDrift) as e:
            print(json.dumps({"question_key": key, "status": "refused", "error": str(e)}, ensure_ascii=False))
            rc |= 2
    return rc


def _now() -> str:
    from datetime import datetime

    return datetime.now().astimezone().isoformat(timespec="seconds")


def run_nl_eval(out: Path | None) -> int:
    """自然语言意图理解测试（分列）：LLM 从受控问题文本选择 intent；模板执行不参与。"""
    from monthly_analysis import QUESTION_CATALOG

    cat = {k: v["intent"] for k, v in QUESTION_CATALOG.items()}
    questions = {k: v["question"] for k, v in QUESTION_CATALOG.items()}
    valid_intents = sorted(set(cat.values()))
    prompt = (
        "你是意图分类器。对每个用户问题从候选意图中选择唯一 intent，只输出 JSON："
        '{"answers": {"key": "intent"}}。候选 intent：%s。问题映射表：%s'
        % (json.dumps(valid_intents, ensure_ascii=False), json.dumps(questions, ensure_ascii=False))
    )
    cfg = {}
    for envf in (REPO / "deploy/doris/.env.local", REPO / ".env"):
        if envf.exists():
            for line in envf.read_text(encoding="utf-8", errors="replace").splitlines():
                if "=" in line and not line.strip().startswith("#"):
                    k, v = line.split("=", 1)
                    cfg.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    model_id = cfg.get("LLM_QWEN_MAX") or "unconfigured"
    base = cfg.get("OPENAI_BASE_URL")
    key = cfg.get("OPENAI_API_KEY")
    record = {
        "record_type": "D07 NL intent understanding eval (separate from template goldens)",
        "at": _now(),
        "model_configured": bool(key and base),
        "model_ref": model_id,
        "calls": 0,
        "status": None,
        "answers": {},
        "accuracy": None,
        "mismatches": [],
        "note": "该测试仅评估意图理解文本→intent，不生成 SQL，不并入受控金标门禁",
    }
    if not (key and base):
        record["status"] = "not_run"
        record["note"] += "；OPENAI_API_KEY/OPENAI_BASE_URL 未配置，如实记录 not_run"
    else:
        import urllib.request

        body = json.dumps(
            {
                "model": model_id,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            base.rstrip("/") + "/chat/completions",
            data=body,
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
        )
        t0 = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            record["calls"] = 1
            content = payload["choices"][0]["message"]["content"]
            m = content.find("{")
            j = content.rfind("}")
            answers = json.loads(content[m : j + 1]).get("answers", {})
            record["answers"] = answers
            mismatches = []
            for k, want in cat.items():
                got = answers.get(k)
                if got != want:
                    mismatches.append({"key": k, "want": want, "got": got})
            record["mismatches"] = mismatches
            record["accuracy"] = round(1 - len(mismatches) / len(cat), 4)
            record["status"] = "ok"
            record["latency_ms"] = int((time.monotonic() - t0) * 1000)
        except Exception as e:
            record["status"] = "failed"
            record["error"] = f"{type(e).__name__}; raw suppressed"
    if out is not None:
        _write(out, json.dumps(record, ensure_ascii=False, indent=1))
    print(
        json.dumps(
            {k: record[k] for k in ("status", "model_configured", "calls", "accuracy", "model_ref")}, ensure_ascii=False
        )
    )
    return 0 if record["status"] in ("ok", "not_run") else 4


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="monthly_query", description="D07 受控月度经营问答 CLI")
    ap.add_argument("--question", default=None, help="受控问题 key（--list 查看）")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--nl-eval", action="store_true", help="独立 LLM 意图理解测试（分列）")
    ap.add_argument("--out", default=None, help="Markdown 输出路径")
    ap.add_argument("--out-dir", default=None, help="--all 批量输出目录")
    a = ap.parse_args(argv)

    if a.list:
        print(json.dumps(catalog(), ensure_ascii=False, indent=1))
        return 0
    if a.nl_eval:
        return run_nl_eval(Path(a.out) if a.out else None)
    if not (a.question or a.all):
        ap.error("--question | --all | --list | --nl-eval 必填其一")
    analyzer = MonthlyAnalyzer()
    out = Path(a.out) if a.out else None
    out_dir = Path(a.out_dir) if a.out_dir else None
    try:
        if a.question:
            return run_question(a.question, out, analyzer)
        return run_all(out_dir, analyzer)
    except ClientRefused as e:
        print(json.dumps({"status": "refused", "code": e.code, "detail": e.detail}, ensure_ascii=False))
        return 2
    except VersionDrift as e:
        print(json.dumps({"status": "version_drift_results_discarded", "detail": str(e)}, ensure_ascii=False))
        return 5


if __name__ == "__main__":
    sys.exit(main())
