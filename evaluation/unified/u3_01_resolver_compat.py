"""U3-01 解析器兼容回归（离线、确定性；不调用模型/实库）。

把冻结 48 用例的逐 turn 原话（evaluation/unified/cases/cases.json）分别回放进
pre-dispatch 快照 context.py（U3-01 前字节）与当前 context.py，对每个 turn 的
action/resolved_question/explicit/inherited/detail.rule/clarify_pending 逐项比对。
差异全部如实列出（预期差异=U3-01 新增的混合/研究路由；旧用例题面不得出现差异）。
用法：python evaluation/unified/u3_01_resolver_compat.py <out.json>
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

CASES = REPO / "evaluation/unified/cases/cases.json"
SNAP = REPO / "docs/implementation/runtime/U3-01_pre_dispatch_snapshot/agent/unified/context.py"
CUR = REPO / "agent/unified/context.py"
FIELDS = ("action", "resolved_question", "explicit_filters", "inherited_filters", "clarify_pending", "pending_rule")


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod  # dataclass 解析注解需要模块已注册
    spec.loader.exec_module(mod)
    return mod


def _project(ctx) -> dict:
    return {
        "action": ctx.action,
        "resolved_question": ctx.resolved_question,
        "explicit_filters": ctx.explicit_filters,
        "inherited_filters": ctx.inherited_filters,
        "clarify_pending": ctx.clarify_pending,
        "pending_rule": (ctx.pending_clarification or {}).get("topic"),
        "detail_rule": ctx.detail.get("rule"),
    }


def _replay(mod, texts, force):
    hist = []
    out = []
    for t in texts:
        ctx = mod.resolve_turn(hist, t, force_action=force)
        out.append(_project(ctx))
        if ctx.action in ("commerce", "mixed") and not ctx.clarify_pending:
            ctx.verified_result_refs = [{"child_task_id": "ct_replay"}]
        hist.append(ctx)
    return out


def main() -> int:
    out_path = Path(sys.argv[1])
    old = _load(SNAP, "u301_ctx_snapshot")
    new = _load(CUR, "u301_ctx_current")
    cases = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
    results = []
    n_diff = 0
    for c in cases:
        texts = [
            t["request"] if isinstance(t.get("request"), str) else t.get("request", {}).get("query", "")
            for t in c.get("turns") or []
        ]
        # 题面括注（如「（提交后立刻取消）」）属执行说明非用户原话；冻结 runner 亦按原样提交
        for force in (None, "knowledge", "commerce"):
            a = _replay(old, texts, force)
            b = _replay(new, texts, force)
            diffs = [
                {"turn_index": i + 1, "query": texts[i], "old": x, "new": y}
                for i, (x, y) in enumerate(zip(a, b, strict=False))
                if x != y
            ]
            n_diff += len(diffs)
            results.append(
                {
                    "case_id": c["case_id"],
                    "force_action": force,
                    "turns": len(texts),
                    "diff_count": len(diffs),
                    "diffs": diffs,
                }
            )
    rep = {
        "kind": "u3_01_resolver_compat_offline",
        "cases_sha256": hashlib.sha256(CASES.read_bytes()).hexdigest(),
        "snapshot_context_sha256": hashlib.sha256(SNAP.read_bytes()).hexdigest(),
        "current_context_sha256": hashlib.sha256(CUR.read_bytes()).hexdigest(),
        "runs": len(results),
        "turn_diff_total": n_diff,
        "runs_with_diff": [r["case_id"] + "/force=" + str(r["force_action"]) for r in results if r["diff_count"]],
        "results": results,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: rep[k] for k in ("runs", "turn_diff_total", "runs_with_diff")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
