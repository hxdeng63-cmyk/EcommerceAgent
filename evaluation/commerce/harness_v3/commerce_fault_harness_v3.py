# -*- coding: utf-8 -*-
"""harness_v3 组合模块（所有权：evaluation/commerce/harness_v3/commerce_fault_harness_v3.py，新文件）。

授权：docs/implementation/runtime/M5-07_repair_round3_authorization.json（root round3 修复授权；
review-2 BF-03 minimal_fix (b)/(c)）。

组成：
- 冻结 evaluation/commerce/harness_v2/commerce_fault_harness_v2.py（130 内，字节零改动）
  经 import 全量复用（6 真实 guard/barrier/checkpoint/独立 F-08 A/B/实际 listener kill
  等原实现原样）；
- health_probe_v3（本命名空间，候选 CLOSED2 集成）：F-08 前后真实只读共享栈采样
  （Doris 批准视图 LIMIT 1 经 execute_approved + docker identity/StartedAt + 端口 owner；
  RAGFlow 容器 identity + API 端口 + 只读元数据 API）→ checks 由证据推导，探针不可用
  → None（unknown，禁止 fake bool）；
- run_f08_case_v3：pre 采样 → 原 run_f08_case_v2（原字节）→ post 采样 → 证据推导布尔
  落 checks.shared_stack_untouched/shared_pointer_unchanged；proxy 布尔改名
  shared_files_unchanged 移入 real_guard_evidence（round2 诊断纪律）；
- finalize_shared_evidence：**formal runner 与 harness 共用的同一填充路径**（BF-03
  minimal_fix (c)，消除『harness 有、formal runner 无』）——仅填充 fault 记录的
  injection_isolation.shared_unchanged（run 级前后哈希全等推导）；F-08 两键由 probe
  证据落定，本函数不覆盖不手填。

边界：不修改 harness_v2/v2 任何字节；本模块零模型调用；health 采样为只读受控
（SELECT 经 sql_guard 白名单批准视图 + RAGFlow 元数据 GET），与业务 SQL/计数分列。
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def find_repo_root(start: Path) -> Path:
    p = start
    for _ in range(8):
        if (p / "api" / "commerce_app.py").exists() and (p / "config" / "contracts").exists():
            return p
        if p.parent == p:
            break
        p = p.parent
    raise RuntimeError(f"repo root not found from {start}")


REPO = find_repo_root(HERE)
for p in (str(REPO / "services"), str(REPO / "evaluation/commerce/harness_v2"),
           str(REPO / "evaluation/commerce/harness_v3")):
    if p not in sys.path:
        sys.path.insert(0, p)

import commerce_fault_harness_v2 as fh2  # noqa: E402  冻结 v2（字节零改动，只读复用）
import health_probe_v3 as hp3  # noqa: E402  本命名空间（候选 CLOSED2 集成）

# ---- 全量转发（冻结 v2 公开接口原样；runner_v3 单一导入面） ----
HARNESS_QUESTIONS = fh2.HARNESS_QUESTIONS
FLAVORS = fh2.FLAVORS
FLAVOR_GUARD_RECHECK = fh2.FLAVOR_GUARD_RECHECK
ACCEPTED_CODES = fh2.ACCEPTED_CODES
sha256_file = fh2.sha256_file
sha256_bytes = fh2.sha256_bytes
prepare_copies = fh2.prepare_copies
restore_copies = fh2.restore_copies
flavor_gate_closed = fh2.flavor_gate_closed
flavor_pointer_mismatch = fh2.flavor_pointer_mismatch
flavor_registry_corrupt = fh2.flavor_registry_corrupt
flavor_clean = fh2.flavor_clean
shared_evidence = fh2.shared_evidence
copy_evidence = fh2.copy_evidence
offline_guard_checks = fh2.offline_guard_checks
require_same_drift_probe = fh2.require_same_drift_probe
Client = fh2.Client
port_free = fh2.port_free
spawn_serve_v2 = fh2.spawn_serve_v2
stop_serve_v2 = fh2.stop_serve_v2
spawn_serve = fh2.spawn_serve
stop_serve = fh2.stop_serve
reopen_checkpoint = fh2.reopen_checkpoint
wait_ready_signal_v2 = fh2.wait_ready_signal_v2
run_fault_case_v2 = fh2.run_fault_case_v2
run_f07_case_v2 = fh2.run_f07_case_v2


# ---- F-08 v3（真实健康证据版；本命名空间唯一新流程函数） ----

def run_f08_case_v3(*, port: int, workdir: Path, crid_a: str, crid_b: str,
                     evidence_dir: Path | None = None) -> dict:
    """F-08 v3 = pre 只读健康采样 → 冻结 v2 run_f08_case_v2（原实现：A succeeded 自有
    barrier 释放后真实 Doris SELECT 全链；B 独立 running→interrupted，实际 listener 子
    PID 归属核验后 kill）→ post 采样 → checks 由证据推导。

    shared_stack_untouched 语义（如实措辞，见 real_guard_evidence）：本 harness 仅 kill
    自有 spawn 的 commerce 进程；共享 Doris/RAGFlow 前后只读采样可用，容器
    identity/StartedAt 前后一致，共享 pointer 字节不变；采样限制（每服务每 phase 边界
    各一次，非连续可用性监控）如实落盘。探针不可用 → None（unknown，不冒充）。"""
    rec = hp3.run_f08_with_health_v3(port=port, workdir=Path(workdir), crid_a=crid_a,
                                      crid_b=crid_b, evidence_dir=evidence_dir)
    ev = rec.setdefault("real_guard_evidence", {})
    ev["shared_stack_health_v3_own_process_clause"] = (
        "本 harness 仅 kill 自有 spawn 的 commerce 进程（listener 子 PID 命令行归属核验，"
        "非 .venv redirector 父 PID）；共享 Doris/RAGFlow 前后只读采样可用且容器 "
        "identity/StartedAt 一致 + 共享 pointer 五文件字节不变；单样本不证全时连续可用"
        "（限制见 health_v3 detail.sampling_limits）")
    return rec


# ---- 共享证据单一填充路径（BF-03 minimal_fix (c)） ----

def finalize_shared_evidence(run: dict) -> dict:
    """formal runner 唯一调用点（harness 自测亦复用）：
    - run 级 shared_unchanged = shared_evidence_before==after 且非空（字节哈希全等）；
    - 各 fault 记录 injection_isolation.shared_unchanged（None 占位）← run 级布尔；
    - F-08 的 shared_stack_untouched/shared_pointer_unchanged 由 health probe 证据推导
      （run_f08_case_v3 内已落布尔或 None），本函数**不覆盖、不手填**；
      仍为 None = 证据不可用（unknown，如实保留）。
    """
    before = run.get("shared_evidence_before") or {}
    after = run.get("shared_evidence_after") or {}
    run["shared_unchanged"] = bool(before) and before == after
    for _cid, rec in (run.get("harness") or {}).items():
        if not isinstance(rec, dict):
            continue
        obs = rec.get("observation")
        if isinstance(obs, dict):
            inj = obs.get("injection_isolation")
            if isinstance(inj, dict) and inj.get("shared_unchanged", "x") is None:
                inj["shared_unchanged"] = run["shared_unchanged"]
    return run


def source_fingerprint() -> dict:
    return {"module": "evaluation/commerce/harness_v3/commerce_fault_harness_v3.py",
             "sha256": sha256_file(Path(__file__)),
             "reused_v2_sha256": sha256_file(Path(fh2.__file__)),
             "health_probe_v3_sha256": sha256_file(Path(hp3.__file__))}
