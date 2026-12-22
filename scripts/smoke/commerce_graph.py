"""M5-04 commerce 业务图独立 CLI（所有权：scripts/smoke/commerce_graph.py，新文件）。

真实两链问句跑图：真实 Planner（LLM，30s 有界）→ 真实 SQL（受控 Doris）→
真实候选/RAG（RAGFlow 有界）→ 真实校验 → 既有报告 builder。与 03 commerce_question.py
（02 run_plan 路径）互不影响；本 CLI 走 LangGraph 图路径。

用法：
  python -X utf8 scripts/smoke/commerce_graph.py --question "比较2018年6月与7月的销售额" \
      [--task-id ct_xxx] [--checkpoint PATH] [--out DIR] [--kb-off]
  python -X utf8 scripts/smoke/commerce_graph.py --inspect-checkpoint PATH --thread-id T

- task_id 缺省由本 CLI 生成（本 CLI 即调用方）；给定则全链沿用不重哈希；
- checkpoint 为独立 SQLite 文件（不接旧聊天 checkpoint）；跑后自动关闭重开读回并存证；
- 终端只输出安全摘要（无凭据/env 值/SDK 对象）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

sys.dont_write_bytecode = True  # 先于一切导入（与 preflight 同约束）
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "services"))

OUT_BASE = REPO / "Temp/m5_04_runs"
DEV_CASES = REPO / "evaluation/commerce/cases/development/cases.json"


def _slug(q: str) -> str:
    h = hashlib.sha256(q.encode("utf-8")).hexdigest()[:8]
    head = re.sub(r"[^0-9A-Za-z]+", "_", q)[:24].strip("_") or "q"
    return f"{head}_{h}"


def _load_dev_question(case_id: str) -> str:
    d = json.loads(DEV_CASES.read_text(encoding="utf-8"))
    for c in d["cases"]:
        if c["id"] == case_id:
            return c["semantic"]  # 问句文本本身；不读 acceptance/expected
    raise SystemExit(f"dev case 不存在: {case_id}")


def main() -> int:
    ap = argparse.ArgumentParser(prog="commerce_graph")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--question", help="真实用户问句")
    g.add_argument("--dev-case", help="正式开发 20 题之一（只用 semantic 问句文本）")
    g.add_argument("--inspect-checkpoint", help="只读重开 checkpoint 文件并打印安全摘要")
    ap.add_argument("--thread-id", help="inspect-checkpoint 模式的 thread_id")
    ap.add_argument("--task-id", help="调用方已有 task_id（缺省=本 CLI 生成，全链沿用）")
    ap.add_argument("--checkpoint", help="独立 SQLite checkpoint 文件路径")
    ap.add_argument("--out", default=None, help="输出目录（默认 Temp/m5_04_runs/<ts>_<slug>）")
    ap.add_argument("--kb-off", action="store_true", help="模拟 KB 不可用（fail-closed 记录）")
    ap.add_argument(
        "--cancel-after-node",
        default=None,
        metavar="NODE",
        help="观察到该节点事件后将取消位置 True（节点边界真实取消证据）",
    )
    a = ap.parse_args()

    if a.inspect_checkpoint:
        from agent.commerce.graph import reopen_checkpoint_state

        if not a.thread_id:
            raise SystemExit("--inspect-checkpoint 需要 --thread-id")
        summary = reopen_checkpoint_state(a.inspect_checkpoint, a.thread_id)
        print(
            json.dumps(
                {"cli": "ok", "mode": "inspect_checkpoint", "checkpoint": a.inspect_checkpoint, **summary},
                ensure_ascii=False,
            )
        )
        return 0

    question = a.question or _load_dev_question(a.dev_case)
    label = a.dev_case or "adhoc"
    task_id = (a.task_id or "").strip() or ("ct_" + uuid.uuid4().hex[:16])

    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out_dir = Path(a.out) if a.out else OUT_BASE / f"{ts}_{_slug(question)}"
    out_dir.mkdir(parents=True, exist_ok=True)

    checkpointer = None
    ckpt_path = None
    if a.checkpoint:
        import sqlite3 as _s3

        from langgraph.checkpoint.sqlite import SqliteSaver

        ckpt_path = Path(a.checkpoint)
        ckpt_path.parent.mkdir(parents=True, exist_ok=True)
        conn = _s3.connect(str(ckpt_path), check_same_thread=False)
        checkpointer = SqliteSaver(conn)

    knowledge = None
    planner = None
    if a.kb_off:
        from agent.commerce.planner import CommercePlanner

        planner = CommercePlanner(knowledge=None)  # 模拟 KB 未接入（注册表权威面不受影响）
    else:
        from commerce_knowledge import CommerceKnowledge

        knowledge = CommerceKnowledge()

    from agent.commerce.graph import reopen_checkpoint_state, run_commerce_graph

    cancel_check = None
    run_kw = {"knowledge": knowledge, "planner": planner}
    if a.cancel_after_node:
        state = {"fired": False}

        def cancel_check() -> bool:  # 观察到目标节点事件后取消（边界生效；不强停远端）
            return state["fired"]

        def observing(ev: dict) -> None:
            if ev.get("node") == a.cancel_after_node:
                state["fired"] = True

        res = run_commerce_graph(
            question,
            task_id,
            checkpointer=checkpointer,
            thread_id=task_id,
            out_dir=out_dir,
            observer=observing,
            cancel_check=cancel_check,
            **run_kw,
        )
    else:
        res = run_commerce_graph(
            question, task_id, checkpointer=checkpointer, thread_id=task_id, out_dir=out_dir, **run_kw
        )
    if checkpointer is not None:
        # 关闭连接后独立重开读回（preflight F1 同流程；不接旧聊天 DB）
        try:
            reopen = reopen_checkpoint_state(ckpt_path, task_id)
            (out_dir / "checkpoint_reopen.json").write_text(
                json.dumps(reopen, ensure_ascii=False, indent=1), encoding="utf-8"
            )
        except Exception as e:  # noqa: BLE001 — 重开失败显式记录，不伪装可读
            (out_dir / "checkpoint_reopen.json").write_text(
                json.dumps({"reopen": "failed", "error_type": type(e).__name__}, ensure_ascii=False, indent=1),
                encoding="utf-8",
            )

    d = res["decision"]
    payload = {
        "cli": "ok",
        "label": label,
        "mode": "langgraph_real_chain",
        "status": d["status"],
        "task_id": d["task_id"],
        "plan_id": d["plan_id"],
        "report_status": d["report_status"],
        "kb_version": d["kb_version"],
        "node_sequence": d["node_sequence"],
        "event_count": d["event_count"],
        "error": d["error"],
        "out_dir": str(out_dir),
    }
    print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
