# -*- coding: utf-8 -*-
"""commerce 生产组合 v3（cohort_v3 变体；所有权：services/commerce_production_v3.py，新文件）。

授权：docs/implementation/runtime/M5-07_repair_round3_authorization.json
（SHA=88eda45d55cd21e4f574ea31a9e5deff25eba4c0441169bd7e4b08c68b53d96e）。

最小组合（root turn4 C 项）：把真实 v3 planner（prompt v3 + failclosed 注册自检）传入
已采用 commerce_report_surface_v2.production_runner_v2（公开 **kw planner 接缝），复用其
全部统计/图表/Delta/MD fns（cohort_fns_v2 原样，含 chart_display 截断元数据与 M-02
category_delta 投影）——零复制、零改数、零 Plan/Report override；surface_v2/surface_v1
字节零改动。

VARIANT="commerce_api_cohort_v3"；默认端口 8772；独立持久命名空间
output/commerce_cohort_v3（不命中 v1/v2 store dedup）。旧 8765/8770/8771 源与服务不动。
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (str(REPO / "services"),):
    if p not in sys.path:
        sys.path.insert(0, p)

import commerce_report_surface_v2 as s2  # noqa: E402  已采用 v2（bytes 零改动）
from commerce_report_surface_v2 import TOP_N  # noqa: E402  (re-export 供文档引用)

VARIANT = "commerce_api_cohort_v3"
DEFAULT_PORT = 8772
DEFAULT_DATA_DIR = REPO / "output/commerce_cohort_v3/_system"
DEFAULT_OUTPUT_DIR = REPO / "output/commerce_cohort_v3"
SHA = hashlib.sha256


def _sha_file(p: Path) -> str:
    return SHA(p.read_bytes()).hexdigest()


def production_runner_v3(question_raw: str, task_id: str, **kw):
    """生产 runner（v3 变体）：v3 planner 注入后转调已采用 surface_v2.production_runner_v2
    （其内部继续走 CommerceWorker._default_runner → 真实 run_commerce_graph 全链不变；
    cohort_fns_v2 全套统计/图表/Delta/MD 复用；provider/model/预算/读超时=旧默认）。"""
    planner = kw.pop("planner", None)
    if planner is None:
        import commerce_knowledge as _ck
        import commerce_planner_policy_v3 as policy3
        try:
            knowledge = _ck.CommerceKnowledge()
        except Exception:  # noqa: BLE001 — KB 未就绪同已批语义：记录局限不阻断统计链
            knowledge = None
        planner = policy3.build_v3_planner(knowledge=knowledge)
    return s2.production_runner_v2(question_raw, task_id, planner=planner, **kw)


def source_fingerprint() -> dict:
    return {"variant": VARIANT, "module": "services/commerce_production_v3.py",
             "sha256": _sha_file(Path(__file__)),
             "default_port": DEFAULT_PORT,
             "reused_surface_v2_sha256": _sha_file(Path(s2.__file__)),
             "reused_fns": sorted(s2.cohort_fns_v2().keys())}
