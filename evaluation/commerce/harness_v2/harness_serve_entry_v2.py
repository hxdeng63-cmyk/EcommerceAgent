"""harness_v2 独立 serve 入口（所有权：evaluation/commerce/harness_v2/harness_serve_entry_v2.py）。

来源链：候选作者（root 派 pro28）交付于 Temp/m5_harness_v2_candidate/candidate_files/
harness_v2/（候选原字节保留），生产集成作者核对后拷入本命名空间。

与 v1（evaluation/commerce/harness/harness_serve_entry.py，只读旧源）的差异：
- repo root 发现改为向上 parents 搜索 api/commerce_app.py + config/contracts（不硬编码层数，
  Temp 自测与最终 harness_v2 命名空间都可用）；
- HARNESS_LIFECYCLE_SPEC（JSON 文件路径）：模型0 测试层注入——
  * DeterministicTestPlanner：仅服务 grader_v2/harness_resolution.json frozen pin 白名单问句；
    计划组装仍走生产 CommercePlanner._assemble + commerce_contracts.validate_query_plan 真实契约闸；
    trace.planner_mode=deterministic_test_injection_model0 恒标记，不冒称业务、不入模型成绩。
  * SQL 相位 barrier：fns["monthly_answer"] 包装（default_fns 认可的覆写接缝）——进入 SQL 节点
    （=planner checkpoint 已提交）先写 ready 信号文件，再按 spec 决定 hold/release/auto，
    释放后才调用真实 MonthlyAnalyzer().answer(key)（真实 Doris 只读链）。
  * HARNESS_FLIP=1 时：connect 包装仅在 barrier 已进入 SQL 窗口（armed）后才把副本
    active_data_version 改写为漂移值——漂移严格落在 execute_approved before/after 快照之间
    （修复 v1 首轮 F-03 flip 早于资源构造窗口的时序缺陷）；生产函数本体零修改。
- 共享 D06/D07 真实文件全程只读；副本注入仅经 HARNESS_COPY_D06/D07 环境变量（进程内 doris_client
  D06_DIR/D07_DIR 指针改写，与 v1 同语义）。
- 其余（TaskStore/EventStore/AtomicStore/worker/graph/SqliteSaver）与生产完全同代码
  （api.commerce_app.create_app(runner=...) 公开接缝）。

用法（由 commerce_fault_harness_v2 spawn；亦可手工）：
  .venv/Scripts/python.exe -X utf8 harness_serve_entry_v2.py \
      --host 127.0.0.1 --port <owned> --data-dir <dir> --output-dir <dir> [--max-workers 1]
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def find_repo_root(start: Path) -> Path:
    """向上搜索 repo root：api/commerce_app.py 与 config/contracts 同时在场。
    Temp 候选目录与最终 evaluation/commerce/harness_v2/ 均可用；找不到则显式报错。"""
    p = start
    for _ in range(8):
        if (p / "api" / "commerce_app.py").exists() and (p / "config" / "contracts").exists():
            return p
        if p.parent == p:
            break
        p = p.parent
    raise RuntimeError(f"repo root not found from {start}")


REPO = find_repo_root(HERE)
for p in (str(REPO), str(REPO / "services")):
    if p not in sys.path:
        sys.path.insert(0, p)
sys.dont_write_bytecode = True

COPY_D06 = os.environ.get("HARNESS_COPY_D06") or None
COPY_D07 = os.environ.get("HARNESS_COPY_D07") or None
FLIP = os.environ.get("HARNESS_FLIP") == "1"
SPEC_PATH = os.environ.get("HARNESS_LIFECYCLE_SPEC") or None


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


def _atomic_json(p: Path, obj) -> None:
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def _install_copy_dirs() -> None:
    import doris_client  # noqa: E402

    if COPY_D06:
        doris_client.D06_DIR = Path(COPY_D06)
    if COPY_D07:
        doris_client.D07_DIR = Path(COPY_D07)


# ---------------- 模型0 确定性 planner（测试层注入；白名单=frozen pin） ----------------

# 来源：evaluation/commerce/grader_v2/harness_resolution.json frozen_questions.pin（只读冻结源；
# 问句逐字复用；映射=services/monthly_analysis.py QUESTION_CATALOG 固有键，零新造语义）。
DETERMINISTIC_WHITELIST = {
    "2018年6月经营概况：金额、订单数、客单价": {
        "d07_question_key": "month_overview_2018_06",
        "intent": "month_overview",
        "metrics_monthly": ["revenue_month", "orders_month", "aov_month"],
    },
    "比较2018年6月与7月商品金额、环比和品类贡献": {
        "d07_question_key": "compare_2018_06_07",
        "intent": "month_pair_compare",
        "metrics_monthly": ["revenue_month", "category_share"],
    },
    "2017年11月配送超时情况": {
        "d07_question_key": "late_rate_2017_11",
        "intent": "late_rate_month",
        "metrics_monthly": ["late_rate_month"],
    },
}


class DeterministicTestPlanner:
    """模型0（零 LLM 调用）测试层注入 planner：白名单问句→目录键固定映射。
    组装与契约闸=生产代码路径（CommercePlanner._assemble + validate_query_plan）。
    边界：白名单外问句显式 failed（DETERMINISTIC_PLANNER_OUT_OF_SCOPE），绝不猜测；
    不冒称自然语言模型成绩（trace 恒标记 planner_mode）。"""

    def __init__(self) -> None:
        from agent.commerce.planner import CommercePlanner  # 生产组装器（只读 prompt；无模型调用）

        self._assembler = CommercePlanner(knowledge=None)

    def plan_question(self, question: str) -> dict:
        trace = {
            "planner_mode": "deterministic_test_injection_model0",
            "question_chars": len(question or ""),
            "counters": {
                "model_attempts": 0,
                "llm_responses": 0,
                "drafts_parsed": 0,
                "drafts_schema_valid": 0,
                "anchoring_enforced": 0,
                "plans_assembled": 0,
                "plans_contract_valid": 0,
                "kb_retrievals": 0,
                "kb_failures": 0,
                "rule_shortcut_used": 0,
                "deterministic_injection": 1,
            },
            "kb": {"status": "not_connected", "kb_version": None},
            "model_identity": None,
        }
        ent = DETERMINISTIC_WHITELIST.get(question or "")
        if ent is None:
            return {
                "status": "failed",
                "error": {
                    "code": "DETERMINISTIC_PLANNER_OUT_OF_SCOPE",
                    "detail_masked": "question not in frozen harness whitelist",
                },
                "plan": None,
                "trace": trace,
            }
        try:
            from agent.commerce.schemas import PlanDraft

            draft = PlanDraft(
                status="ready",
                chain="monthly_ops",
                intent=ent["intent"],
                d07_question_key=ent["d07_question_key"],
                metrics_monthly=list(ent["metrics_monthly"]),
                rationale="deterministic test injection (model 0); frozen harness question -> catalog key",
            )
            plan = self._assembler._assemble(draft, question)
            import commerce_contracts as cc  # noqa: E402

            normalized = cc.validate_query_plan(plan, key_map=cc.key_intent_map())
            trace["counters"]["plans_assembled"] = 1
            trace["counters"]["plans_contract_valid"] = 1
            return {"status": "ready", "plan": normalized, "trace": trace}
        except Exception as e:  # noqa: BLE001 — 真实契约闸拒绝/构造失败：显式 failed，不伪装
            code = getattr(e, "code", None)
            code = code if isinstance(code, str) and code else type(e).__name__
            return {
                "status": "failed",
                "error": {"code": str(code)[:40], "detail_masked": str(e)[:300]},
                "plan": None,
                "trace": trace,
            }


# ---------------- barrier + 注入 runner ----------------


def _make_runner(spec: dict):
    """create_app(runner=...) 注入体：deterministic planner + SQL 相位 barrier（+armed flip）。
    仅进程内生效；生产 graph/worker/doris_client 函数本体零修改。"""
    barrier_dir = Path(spec["barrier_dir"])
    barrier_dir.mkdir(parents=True, exist_ok=True)
    hold_keys = set(spec.get("hold_keys") or [])
    release_keys = set(spec.get("release_keys") or [])
    hold_timeout_s = float(spec.get("hold_timeout_s", 300.0))
    release_timeout_s = float(spec.get("release_timeout_s", 120.0))
    do_flip = bool(spec.get("flip")) and FLIP and bool(COPY_D06)
    sql_window = {"armed": False, "flipped": False}

    if do_flip:
        import mysql.connector as _mc  # noqa: E402

        orig_connect = _mc.connect

        def connect(*a, **kw):
            conn = orig_connect(*a, **kw)
            if sql_window["armed"] and not sql_window["flipped"]:
                sql_window["flipped"] = True
                p = Path(COPY_D06) / "active_data_version.json"
                obj = json.loads(p.read_text(encoding="utf-8"))
                obj["active_data_version"] = "f" * 64
                _atomic_json(p, obj)
                (barrier_dir / "flip_applied.json").write_text(
                    json.dumps(
                        {"ts_utc": _now(), "window": "inside_sql_after_connect", "copy": str(p)}, ensure_ascii=False
                    ),
                    encoding="utf-8",
                )
            return conn

        _mc.connect = connect

    def barrier_answer(key: str):
        """default_fns['monthly_answer'] 认可覆写位：SQL 节点内确定性同步 barrier。
        ready 信号=planner checkpoint 已提交后进入 SQL 相位；hold/release 为文件协议，
        释放后才走真实 MonthlyAnalyzer().answer（真实 Doris 只读 SELECT 链）。"""
        import commerce_contracts as _cc  # noqa: E402

        (barrier_dir / f"ready__{KW['task_id']}.json").write_text(
            json.dumps(
                {
                    "ts_utc": _now(),
                    "task_id": KW["task_id"],
                    "question_key": key,
                    "phase": "sql_node_entered_planner_checkpoint_committed",
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        sql_window["armed"] = do_flip
        rel = barrier_dir / f"release__{KW['task_id']}.json"
        deadline = hold_timeout_s if key in hold_keys else (release_timeout_s if key in release_keys else 0.0)
        t0 = time.monotonic()
        while deadline > 0 and not rel.exists():
            if time.monotonic() - t0 > deadline:
                raise _cc.CommerceRefused(
                    "HARNESS_BARRIER_TIMEOUT",
                    f"key={key} wait={deadline}s（测试 barrier 超时，fail-closed 如实失败，不冒充成功）",
                )
            time.sleep(0.2)
        if rel.exists():
            (barrier_dir / f"released__{KW['task_id']}.json").write_text(
                json.dumps({"ts_utc": _now(), "question_key": key}, ensure_ascii=False), encoding="utf-8"
            )
        from monthly_analysis import MonthlyAnalyzer  # noqa: E402 真实生产分析器

        return MonthlyAnalyzer().answer(key)

    KW = {"task_id": None}

    def runner(question_raw: str, task_id: str, **kw):
        KW["task_id"] = task_id
        fns = dict(kw.pop("fns", None) or {})
        fns["monthly_answer"] = barrier_answer
        from agent.commerce.graph import run_commerce_graph  # noqa: E402 生产公开入口

        return run_commerce_graph(question_raw, task_id, planner=DeterministicTestPlanner(), fns=fns, **kw)

    return runner


def main() -> int:
    if COPY_D06 or COPY_D07:
        _install_copy_dirs()
    runner = None
    if SPEC_PATH:
        spec = json.loads(Path(SPEC_PATH).read_text(encoding="utf-8"))
        runner = _make_runner(spec)
    import argparse  # noqa: E402

    ap = argparse.ArgumentParser(prog="harness_serve_entry_v2")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--output-dir", required=True)
    ap.add_argument("--max-workers", type=int, default=1)
    a = ap.parse_args()
    from api.commerce_app import create_app  # noqa: E402 生产 app 工厂（runner 公开接缝）

    app = create_app(data_dir=a.data_dir, output_root=a.output_dir, runner=runner, max_workers=a.max_workers)
    print(
        json.dumps(
            {
                "serve": "harness_v2",
                "host": a.host,
                "port": a.port,
                "pid": os.getpid(),
                "planner_mode": "deterministic_test_injection_model0" if runner else "production",
                "started_at_utc": _now(),
                "stop": f"Stop-Process -Id {os.getpid()}",
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    import uvicorn  # noqa: E402

    uvicorn.run(app, host=a.host, port=a.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
