# -*- coding: utf-8 -*-
"""MC-02 只读 CLI：白名单参数 → 引擎查询 → JSON 输出（含 provenance）。

真实命令示例（仓库根）：
  .venv\\Scripts\\python.exe services\\commerce_metric_expansion\\cli.py ^
      --metric m03_goods_unit_sales_delivered --start 2017-06-01 --end 2017-07-01 --group scalar
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from services.commerce_metric_expansion import engine as eng  # noqa: E402
from services.commerce_metric_expansion.engine import Refused  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="commerce_metric_expansion",
                                 description="MC-02 交易 3 指标只读查询（候选库；scalar/month）")
    ap.add_argument("--metric", required=True,
                    help="m03_goods_unit_sales_delivered | m05_payment_value_sum | m06_freight_amount_delivered")
    ap.add_argument("--start", required=True, help="窗口左端 YYYY-MM-DD（含）")
    ap.add_argument("--end", required=True, help="窗口右端 YYYY-MM-DD（不含）")
    ap.add_argument("--group", default="scalar", choices=["scalar", "month"])
    ap.add_argument("--profile", default="v1", choices=["v1", "v2", "v3", "v4"],
                    help="catalog profile：v1=A；v2=A+B；v3=A+B+C；v4=A+B+C+M18")
    ap.add_argument("--status-scope", choices=["delivered", "all_status"], default=None,
                    help="仅 M05（默认 delivered）")
    ap.add_argument("--freight-caliber", choices=["order_freight", "item_freight"], default=None,
                    help="仅 M06（默认 order_freight）")
    ap.add_argument("--duration-caliber", choices=["ts_precise", "natural_day"], default=None,
                    help="仅 M12（默认 ts_precise）")
    ap.add_argument("--text-caliber", choices=["body_text", "any_text"], default=None,
                    help="仅 M20（默认 body_text）")
    args = ap.parse_args(argv)

    params = {}
    if args.status_scope:
        params["status_scope"] = args.status_scope
    if args.freight_caliber:
        params["freight_caliber"] = args.freight_caliber
    if args.duration_caliber:
        params["duration_caliber"] = args.duration_caliber
    if args.text_caliber:
        params["text_caliber"] = args.text_caliber

    e = eng.MetricEngine(profile=args.profile)
    try:
        out = e.query(args.metric, start=args.start, end=args.end,
                      grouping=args.group, params=params)
    except Refused as r:
        print(json.dumps({"refused": True, "code": r.code, "detail": r.detail,
                           "executed": False}, ensure_ascii=False))
        return 2
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
