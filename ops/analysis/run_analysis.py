"""M6-B2 ops/analysis/run_analysis.py — 可复现 CLI（M6-B1 新建；M6-B2 演进：新增 B2 工具参数；B1 行为不变）。

    # B1（不变）
    python -B -X utf8 ops/analysis/run_analysis.py --tool rfm_segment --start 2016-01-01 --as-of 2018-12-01 [--lookback 365]
    python -B -X utf8 ops/analysis/run_analysis.py --tool customer_cohort_retention --cohort-start 2017-01-01 --cohort-end 2017-04-01 --as-of 2018-01-01 [--max-k 12] [--activity monthly_active]
    python -B -X utf8 ops/analysis/run_analysis.py --tool abc_product|abc_category|abc_seller --start 2016-01-01 --as-of 2018-12-01 [--unknown-key-policy row_unknown_exclude]
    # B2（新增；M6-B2 实际运行只用 stdout 模式，不传 --out-dir）
    python -B -X utf8 ops/analysis/run_analysis.py --tool logistics_compare --start 2016-09-01 --as-of 2018-12-01 [--low-n 30] [--interval wilson_95]
    python -B -X utf8 ops/analysis/run_analysis.py --tool anomaly_scan --start 2016-09-01 --as-of 2018-12-01 --target-month 2018-05 [--metric all] [--baseline-months 6] [--k 2.5]
    python -B -X utf8 ops/analysis/run_analysis.py --tool sales_decomp --start-a 2017-11-01 --end-a 2018-01-01 --start-b 2018-01-01 --end-b 2018-03-01 --as-of 2018-12-01

- 唯一执行路径 = services.analysis_surface.run_tool（既有只读工厂 + 既有 sql_guard；真实 DW 只读；零写入真库）。
- 调用方不得给 SQL/DB/路径/任意阈值：参数全部走服务白名单；--out-dir 的写域**未扩大**（仍只在 M6-B1 的两个授权目录，
  且这两个目录已冻结——B5 处理 NB-1）；文件模式新增**拒绝覆盖**：目标文件已存在 → out_file_exists（退出 2），绝不覆盖冻结证据。
- 输出：stdout 打印 envelope（--quiet 只打印摘要）；--out-dir 时写 JSON 文件。--max-rows 仅截断**证据文件**里的 rows
  （所有守恒/校验/分档在完整人口上计算后再截断，并显式记录 rows_truncated）。
- 退出码：0 = ok/empty_*；2 = refused / baseline_unavailable（B2 anomaly 基线不可用是显式状态，退出 2 以示未判定）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import analysis_surface as A  # noqa: E402

ALLOWED_OUT_DIRS = (
    "docs/implementation/M6-B1/implementation",
    "Temp/kb514_author/M6-B1/implementation",
)  # M6-B2：未扩大写域（NB-1 留 B5）


def _out_path(out_dir: str | None, tool: str, params: dict) -> Path | None:
    if not out_dir:
        return None
    q = Path(out_dir)
    if q.is_absolute() or ".." in q.parts:
        raise A.SurfaceRefused("out_dir_invalid", "must be a repo-relative path inside the authorized output dirs")
    p = (REPO / q).resolve(strict=False)
    for rel in ALLOWED_OUT_DIRS:
        root = (REPO / rel).resolve(strict=False)
        if p == root or root in p.parents:
            digest = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:10]
            return p / f"{tool}_{digest}.json"
    raise A.SurfaceRefused("out_dir_invalid", "outside " + " | ".join(ALLOWED_OUT_DIRS))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="run_analysis",
        description="analysis_surface_v1 CLI (read-only DW via readonly_factory + sql_guard); M6-B1 five tools + M6-B2 three tools",
    )
    ap.add_argument("--tool", required=True, choices=list(A.TOOLS))
    ap.add_argument("--start")
    ap.add_argument("--as-of")
    ap.add_argument("--lookback", type=int)
    ap.add_argument("--cohort-start")
    ap.add_argument("--cohort-end")
    ap.add_argument("--max-k", type=int)
    ap.add_argument("--activity")
    ap.add_argument("--thresholds")
    ap.add_argument("--unknown-key-policy")
    # ---- M6-B2 ----
    ap.add_argument("--low-n", type=int)
    ap.add_argument("--interval")
    ap.add_argument("--target-month")
    ap.add_argument("--metric")
    ap.add_argument("--baseline-months", type=int)
    ap.add_argument("--k")
    ap.add_argument("--start-a")
    ap.add_argument("--end-a")
    ap.add_argument("--start-b")
    ap.add_argument("--end-b")
    ap.add_argument(
        "--out-dir",
        default=None,
        help="repo-relative, inside the two M6-B1 authorized output dirs only (frozen; existing files are never overwritten)",
    )
    ap.add_argument(
        "--max-rows",
        type=int,
        default=5000,
        help="rows kept in the EVIDENCE FILE (computations use the full population)",
    )
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    params = {
        "start": a.start,
        "as_of": a.as_of,
        "lookback_days": a.lookback,
        "cohort_start": a.cohort_start,
        "cohort_end": a.cohort_end,
        "max_relative_month": a.max_k,
        "activity": a.activity,
        "thresholds": a.thresholds,
        "unknown_key_policy": a.unknown_key_policy,
        "low_n": a.low_n,
        "interval": a.interval,
        "target_month": a.target_month,
        "metric": a.metric,
        "baseline_months": a.baseline_months,
        "k": a.k,
        "start_a": a.start_a,
        "end_a": a.end_a,
        "start_b": a.start_b,
        "end_b": a.end_b,
    }
    params = {k: v for k, v in params.items() if v is not None}
    try:
        out_path = _out_path(a.out_dir, a.tool, params)
        if out_path is not None and out_path.exists():
            raise A.SurfaceRefused(
                "out_file_exists", str(out_path.relative_to(REPO)).replace("\\", "/")
            )  # 绝不覆盖（含冻结 B1 证据）
    except A.SurfaceRefused as e:
        print(json.dumps({"status": "refused", "refusal": {"code": e.code, "detail": e.detail}}, ensure_ascii=False))
        return 2
    env = A.run_tool(a.tool, **params)
    code = 0 if env.get("status") in ("ok", "empty_population", "empty_period") else 2
    cli = {
        "argv": argv if argv is not None else sys.argv[1:],
        "tool": a.tool,
        "params": params,
        "exit_code": code,
        "mode": "stdout" if out_path is None else "file",
        "rows_in_result": len(env.get("rows") or []),
        "rows_written": None,
        "rows_truncated": False,
        "out_file": None,
    }
    if out_path is not None:
        rows = env.get("rows") or []
        if len(rows) > a.max_rows:
            env["rows"] = rows[: a.max_rows]
            cli.update(rows_written=a.max_rows, rows_truncated=True)
        else:
            cli["rows_written"] = len(rows)
        cli["out_file"] = str(out_path.relative_to(REPO)).replace("\\", "/")
        env["_cli"] = cli
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(env, ensure_ascii=False, indent=1), encoding="utf-8")
    env["_cli"] = cli
    if a.quiet:
        print(
            json.dumps(
                {
                    "tool": a.tool,
                    "status": env.get("status"),
                    "refusal": env.get("refusal"),
                    "populations": env.get("populations"),
                    "verification": [(v["check"], v["ok"]) for v in env.get("verification", [])],
                    "cli": cli,
                },
                ensure_ascii=False,
            )
        )
    else:
        print(json.dumps(env, ensure_ascii=False, indent=1))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
