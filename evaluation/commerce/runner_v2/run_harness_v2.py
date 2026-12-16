# -*- coding: utf-8 -*-
"""runner_v2 harness 段（所有权：evaluation/commerce/runner_v2/run_harness_v2.py）。

来源链：候选作者（root 派 pro28）交付于 Temp/m5_harness_v2_candidate/candidate_files/
runner_v2/run_harness_v2.py（候选原字节保留），生产集成作者核对后拷入本命名空间；
集成增改=头注所有权、harness_resolution 权威路径改指 grader_v3（字节与 grader_v2 版本
逐字节相同 SHA=352549b6…）、run manifest 元数据字段（mode/version/runner_source）。

职责（对应 v1 runner/run_formal40.py 的 harness 段；formal40 主/边界段不在本文件范围）：
- 全新自有命名空间：每次执行新 run_id（h2c_<UTC戳>）/新端口（默认 8821+，先核闲置）/新 version
  字段；不触碰 output/commerce/formalrun40/ 与 8765/8770/8801-8805；
- F-01..F-04 每案例独立 TaskStore/checkpoint/output 实例 + 原冻结问句 + created 断言；
- F-07/F-08 独立生命周期实例（确定性 barrier，模型0 注入恒标记）；
- 保留 v1 结果 schema 关键字段（id/crid/question/http_status/outcome/task_id/
  final_task_dto/events_types/events_full_count/artifacts/injection_isolation）并新增 raw_* 证据；
- score 兼容面：score_compat 段给出 e2e_evaluation 同构 dims（intent_condition verdict+details）
  与 outcome_class（全部 checks 真实推导；缺证据=false/unverified）。
- 真实主/边界入口（formal 24+8 例与生产 v2 prompt）由主集成作者接，不由本候选改。

用法：
  .venv/Scripts/python.exe -X utf8 runner_v2/run_harness_v2.py \
      --evidence-root <dir> --port-base 8821 [--phase all|faults|lifecycle]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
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
for p in (str(REPO / "services"), str(HERE.parent / "harness_v2")):
    if p not in sys.path:
        sys.path.insert(0, p)

import commerce_fault_harness_v2 as fh  # noqa: E402

# 集成增改：权威 resolution 指向 v3 命名空间（与 grader_v2 版本逐字节相同，
# SHA=352549b608a752cc4586d5c837b0a9dec7d1729538ce325e9bcbfb9da023165e）
HARNESS_RESOLUTION_V2 = REPO / "evaluation/commerce/grader_v3/harness_resolution.json"
CASES = REPO / "evaluation/commerce/cases/acceptance/cases.json"
BINDING_API = REPO / "evaluation/commerce/bindings/api_v1/binding.json"

FAULT_ORDER = ["ACC-F-01", "ACC-F-02", "ACC-F-04", "ACC-F-03"]
FAULT_FLIP = {"ACC-F-03"}
PORTS = {"ACC-F-01": 0, "ACC-F-02": 1, "ACC-F-03": 2, "ACC-F-04": 3,
          "ACC-F-07": 4, "ACC-F-08": 5}


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())


def checks_to_dims(rec: dict) -> dict:
    """checks（真实推导布尔）→ e2e 同构 dims：intent_condition verdict+details。
    布尔 check 逐条成 detail（ok=布尔原值）；None 缺证据=ok=false；非布尔值仅作注记
    （ok=true 的 note，不参与判定）。checks 缺失一律 verdict=fail。"""
    checks = rec.get("checks") or {}
    details = []
    for k, v in checks.items():
        if isinstance(v, bool):
            details.append({"ok": v, "detail": f"{k}={v}"})
        elif v is None:
            details.append({"ok": False, "detail": f"{k}=None(unverified)"})
        else:
            details.append({"ok": True, "detail": f"note:{k}={v}"})
    bool_vals = [v for v in checks.values() if isinstance(v, bool)]
    verdict = "pass" if bool_vals and all(bool_vals) and \
        not any(v is None for v in checks.values()) else "fail"
    return {"intent_condition": {"verdict": verdict, "details": details},
             "sql_numbers": {"verdict": "N/A", "details": [
                 {"ok": True, "detail": "生命周期/故障题数字维度 N/A（冻结 fault_rules）"}]},
             "chart_numbers": {"verdict": "N/A", "details": [
                 {"ok": True, "detail": "无成功图表预期"}]},
             "citations_versions": {"verdict": "N/A", "details": [
                 {"ok": True, "detail": "版本语义断言并入 intent_condition"}]}}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="run_harness_v2")
    ap.add_argument("--evidence-root", required=True, help="候选自测证据根目录（Temp 下）")
    ap.add_argument("--port-base", type=int, default=8821)
    ap.add_argument("--phase", default="all", choices=["all", "faults", "lifecycle"])
    a = ap.parse_args(argv)

    ports = {k: a.port_base + v for k, v in PORTS.items()}
    for name, p in ports.items():
        if not fh.port_free(p):
            print(json.dumps({"ok": False, "abort": f"port {p} ({name}) not free"},
                              ensure_ascii=False))
            return 2

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    run_id = f"h2c1_{stamp}"
    run_dir = Path(a.evidence_root) / run_id
    if run_dir.exists():
        print(json.dumps({"ok": False, "abort": f"run_dir exists: {run_dir}"},
                          ensure_ascii=False))
        return 2
    (run_dir / "artifacts").mkdir(parents=True, exist_ok=True)
    harness_work = run_dir / "harness_work"
    copies = fh.prepare_copies(harness_work)

    run = {"run_id": run_id, "started_at_utc": _now(), "mode": "harness_v2",
            "version": "harness_v2-integrated-1",
            "runner_source": "evaluation/commerce/runner_v2/run_harness_v2.py（集成命名空间；"
                              "候选源=Temp/m5_harness_v2_candidate）",
            "model_calls": 0,
            "model0_note": "deterministic_test_injection_model0 for fault/lifecycle instances "
                            "(test-layer; real graph/SqliteSaver/guards/SQL; 不冒称业务成绩)",
            "frozen_inputs": {
                "harness_resolution_v2": fh.sha256_file(HARNESS_RESOLUTION_V2),
                "cases": fh.sha256_file(CASES),
                "api_binding": fh.sha256_file(BINDING_API)},
            "ports": ports, "phase": a.phase,
            "copies": copies,
            "shared_evidence_before": fh.shared_evidence(),
            "harness": {}, "abort": None, "instances": {}}
    (run_dir / "run_manifest_v2.json").write_text(
        json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")

    rc = 0
    try:
        if a.phase in ("all", "faults"):
            for cid in FAULT_ORDER:
                crid = f"{cid}-{run_id}"
                try:
                    rec = fh.run_fault_case_v2(cid, port=ports[cid], workdir=harness_work,
                                                crid=crid, flip=cid in FAULT_FLIP,
                                                copies=copies)
                except Exception as e:  # noqa: BLE001 — harness 异常=该例如实失败
                    rec = {"id": cid, "harness_error": type(e).__name__,
                            "detail": str(e)[:200], "checks": {}}
                rec.setdefault("checks", {})
                fh.flavor_clean(copies)  # 例间恢复副本 pristine
                run["harness"][cid] = rec
                run["instances"][f"{cid}_instance"] = rec.get("instance")
                (run_dir / f"harness_record_{cid}.json").write_text(
                    json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
                (run_dir / "run_manifest_v2.json").write_text(
                    json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
        if a.phase in ("all", "lifecycle"):
            try:
                rec7 = fh.run_f07_case_v2(port=ports["ACC-F-07"], workdir=harness_work,
                                           crid=f"ACC-F-07-{run_id}")
                run["harness"]["ACC-F-07"] = rec7
                (run_dir / "harness_record_ACC-F-07.json").write_text(
                    json.dumps(rec7, ensure_ascii=False, indent=1), encoding="utf-8")
            except Exception as e:  # noqa: BLE001
                run["harness"]["ACC-F-07"] = {"id": "ACC-F-07",
                                               "harness_error": type(e).__name__,
                                               "detail": str(e)[:200], "checks": {}}
            try:
                rec8 = fh.run_f08_case_v2(port=ports["ACC-F-08"], workdir=harness_work,
                                           crid_a=f"ACC-F-08-{run_id}",
                                           crid_b=f"ACC-F-08B-{run_id}")
                proxy = rec8.get("checks", {}).get("shared_stack_untouched_proxy")
                own_only = bool(rec8.get("checks", {}).get("b_own_process_only"))
                rec8.setdefault("checks", {})
                rec8["checks"]["shared_stack_untouched"] = (
                    bool(proxy) and own_only if proxy is not None else None)
                rec8["checks"]["shared_pointer_unchanged"] = None  # 下面前后对比统一填充
                run["harness"]["ACC-F-08"] = rec8
                (run_dir / "harness_record_ACC-F-08.json").write_text(
                    json.dumps(rec8, ensure_ascii=False, indent=1), encoding="utf-8")
            except Exception as e:  # noqa: BLE001
                run["harness"]["ACC-F-08"] = {"id": "ACC-F-08",
                                               "harness_error": type(e).__name__,
                                               "detail": str(e)[:200], "checks": {}}
    finally:
        run["shared_evidence_after"] = fh.shared_evidence()
        before = run["shared_evidence_before"]
        run["shared_unchanged"] = bool(before) and before == run["shared_evidence_after"]
        for cid, rec in run["harness"].items():
            if isinstance(rec, dict) and isinstance(rec.get("observation"), dict):
                inj = rec["observation"].get("injection_isolation")
                if isinstance(inj, dict) and inj.get("shared_unchanged", "x") is None:
                    inj["shared_unchanged"] = run["shared_unchanged"]
            chk = rec.get("checks") if isinstance(rec, dict) else None
            if isinstance(chk, dict) and "shared_pointer_unchanged" in chk \
                    and chk["shared_pointer_unchanged"] is None:
                chk["shared_pointer_unchanged"] = run["shared_unchanged"]
        # 共享填充后重写各案例记录文件（保持 record 与 manifest 一致）
        for cid, rec in run["harness"].items():
            if isinstance(rec, dict):
                (run_dir / f"harness_record_{cid}.json").write_text(
                    json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        # score 兼容面（仅布尔 check 参与判定；None=unverified；非布尔值=注记不判定）
        score = {}
        for cid, rec in run["harness"].items():
            if not isinstance(rec, dict):
                continue
            chk = rec.get("checks") or {}
            bool_vals = [v for v in chk.values() if isinstance(v, bool)]
            ok = bool(bool_vals) and all(bool_vals) \
                and not any(v is None for v in chk.values())
            score[cid] = {"outcome_class": "pass" if ok else "fail",
                           "numerator_counted": False,  # 候选自测，不计入正式分母
                           "unverified": [k for k, v in chk.items() if v is None],
                           "notes": {k: v for k, v in chk.items()
                                      if not isinstance(v, bool) and v is not None},
                           "dims": checks_to_dims(rec)}
        run["score_compat"] = score
        run["ended_at_utc"] = _now()
        (run_dir / "run_manifest_v2.json").write_text(
            json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
        summary = {cid: {"outcome_class": s["outcome_class"],
                          "unverified": s["unverified"]} for cid, s in score.items()}
        print(json.dumps({"ok": run["shared_unchanged"] and not run["abort"],
                           "run_dir": str(run_dir), "run_id": run_id,
                           "shared_unchanged": run["shared_unchanged"],
                           "cases": summary, "abort": run["abort"]},
                          ensure_ascii=False))
        rc = 0 if (run["shared_unchanged"] and not run["abort"]
                   and all(s["outcome_class"] == "pass" for s in score.values())
                   and score) else 1
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
