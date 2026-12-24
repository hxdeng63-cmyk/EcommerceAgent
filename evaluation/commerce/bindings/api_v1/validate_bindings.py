"""API transport binding 机械验证（执行者C；只读冻结/源文件；不改任何文件）。

核：40 ID 完整唯一且与冻结 acceptance 集合一致；类别 24/8/8 且 layer 映射一致；
manifest 全部 path→sha 实算一致；request.body 键白名单 {question, client_request_id}；
question 与冻结原文逐字一致（零改动）；无 expected/数值新增字段；pending 如实
（6 harness_pending + resolution PENDING）；adoption 历史文件未被改动；
C14 消费约定齐备；not_bound 声明存在；无自指绑定。
exit：0=全过；1=任一失败（逐条列出）。
运行：python -X utf8 validate_bindings.py [repo_root]
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True

REPO = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(r"E:\python\code\MultiAgent")
BIND = REPO / "evaluation/commerce/bindings/api_v1"
ACC = REPO / "evaluation/commerce/cases/acceptance/cases.json"
ADOPTION_SHA = "22b5c3b63231fba2bf66f11e5b9cd7592c28e57ee931c89dcb55c9d78cc2f740"
OUT_RESULT = REPO / "Temp/m5_api_transport_binding/validation_results.json"

BODY_WHITELIST = {"question", "client_request_id"}
ENTRY_KEYS_ALLOWED = {"id", "category", "transport_layer", "request", "observe", "expected_layer_note"}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def get_by_path(obj, path):
    cur = obj
    for seg in path.split("."):
        if not isinstance(cur, dict) or seg not in cur:
            return "<<ABSENT>>"
        cur = cur[seg]
    return cur


def main() -> int:
    fails: list[str] = []
    binding = json.loads((BIND / "binding.json").read_text(encoding="utf-8"))
    manifest = json.loads((BIND / "manifest.json").read_text(encoding="utf-8"))
    acc = json.loads(ACC.read_text(encoding="utf-8"))
    frozen = {c["id"]: c for c in acc["cases"]}
    resolution = json.loads((BIND / "resolution.json").read_text(encoding="utf-8"))

    rows = binding.get("case_bindings") or []
    by_id = {b["id"]: b for b in rows}

    # 1) 40 ID 完整唯一且集合一致
    if len(rows) != 40:
        fails.append(f"ID 数 {len(rows)} != 40")
    if len(by_id) != len(rows):
        fails.append("binding ID 不唯一")
    if set(by_id) != set(frozen):
        fails.append(f"ID 集合与冻结不一致：缺 {set(frozen) - set(by_id)} 多 {set(by_id) - set(frozen)}")

    # 2) 类别 24/8/8 与 layer 映射
    cat_count = {"valid_business": 0, "o": 0, "f": 0}
    for b in rows:
        cid, cat = b["id"], b["category"]
        f = frozen.get(cid) or {}
        if f.get("category") != cat:
            fails.append(f"{cid}: category 与冻结不符")
        layer = b.get("transport_layer")
        if cat == "valid_business":
            cat_count["valid_business"] += 1
            if layer != "normal_transport":
                fails.append(f"{cid}: layer 应 normal_transport")
        elif cat in ("no_capability", "scope_ambiguous"):
            cat_count["o"] += 1
            if layer != "normal_transport_plan_layer":
                fails.append(f"{cid}: layer 应 normal_transport_plan_layer")
        else:
            cat_count["f"] += 1
            if layer not in (
                "fault_lifecycle_harness_pending",
                "boundary_via_normal_transport_injection_by_07_harness",
            ):
                fails.append(f"{cid}: fault layer 非法 {layer}")
            if layer == "fault_lifecycle_harness_pending" and not (
                b.get("request", {}).get("transport")
                == "PENDING——07 内部隔离 dependency/harness（隔离 fixture 状态目录/自有 commerce 进程重启/cancel_check）"
            ):
                fails.append(f"{cid}: harness_pending 未如实标注")
    if cat_count != {"valid_business": 24, "o": 8, "f": 8}:
        fails.append(f"类别计数 {cat_count} != 24/8/8")
    hp = binding.get("counts", {}).get("harness_pending")
    if hp != 6:
        fails.append(f"binding counts.harness_pending={hp} != 6")

    # 3) body 键白名单 + question 原样
    for b in rows:
        req = b.get("request") or {}
        body = req.get("body")
        if body is None:
            continue  # harness_pending 无 request body
        keys = set(body) - {"_body_field_whitelist"}
        if not keys <= BODY_WHITELIST:
            fails.append(f"{b['id']}: body 键越界 {keys - BODY_WHITELIST}")
        f = frozen[b["id"]]
        expected_q = f.get("question") or f.get("semantic") or ""
        if body.get("question") != expected_q:
            fails.append(f"{b['id']}: question 非冻结原样（零改动要求）")

    # 4) 条目键白名单 + 无 expected/数值新增
    for b in rows:
        extra = set(b) - ENTRY_KEYS_ALLOWED
        if extra:
            fails.append(f"{b['id']}: 条目含未允许键 {sorted(extra)}")
        blob = json.dumps(b, ensure_ascii=False)
        for bad in ("expected_numeric", "expected_value", "must_equal", "grader_score"):
            if bad in blob:
                fails.append(f"{b['id']}: 含判分/期望字段 {bad}")

    # 5) C14 消费约定齐备
    c14 = binding.get("consumption_conventions_c14") or {}
    for k in (
        "awaiting_metadata_nullable",
        "clarify_message_source",
        "ws_close_not_ready_signal",
        "no_force_rerun_S1",
        "artifact_ids_fixed",
        "no_result_ref_fetch",
    ):
        if k not in c14:
            fails.append(f"C14 约定缺失: {k}")
    if len(c14.get("artifact_ids_fixed") or []) != 9:
        fails.append("artifact 白名单 ≠9（不 fetch result_ref 面需固定已支持 ID）")

    # 6) manifest 绑定实算 + not_bound + 无自指
    def walk(node, prefix=""):
        if isinstance(node, dict):
            if isinstance(node.get("path"), str) and isinstance(node.get("sha256"), str) and len(node["sha256"]) == 64:
                yield prefix, node["path"], node["sha256"]
            for k, v in node.items():
                yield from walk(v, f"{prefix}.{k}" if prefix else k)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                yield from walk(v, f"{prefix}[{i}]")

    bindings = list(walk(manifest))
    if len(bindings) < 15:
        fails.append(f"manifest 绑定过少 {len(bindings)}")
    for where, rel, declared in bindings:
        if any(t in rel for t in ("m5_status", "HANDOFF", "M5_checklist", "8765")):
            fails.append(f"manifest{where}: 绑定动态面 {rel}")
            continue
        p = REPO / rel
        if not p.exists():
            fails.append(f"manifest{where}: 路径不存在 {rel}")
        elif sha256_file(p) != declared:
            fails.append(f"manifest{where}: SHA 不符 {rel}")
    if not manifest.get("not_bound"):
        fails.append("manifest: 缺 not_bound 声明")
    if any(rel.replace("\\", "/") == "evaluation/commerce/bindings/api_v1/manifest.json" for _, rel, _ in bindings):
        fails.append("manifest: 自指绑定（bindings/api_v1/manifest.json 自身）")
    # adoption 历史文件未被改动
    ad = REPO / "docs/implementation/runtime/M5_case_adoption.json"
    if not ad.exists() or sha256_file(ad) != ADOPTION_SHA:
        fails.append("adoption 历史文件被改动（禁止）")

    # 7) pending 如实
    fh = str(resolution.get("resolution_now", {}).get("fault_harness") or "")
    if not (fh.startswith("PENDING") and "07 内部隔离" in fh):
        fails.append("resolution: fault_harness 未如实 PENDING（07 内部隔离 harness）")
    if resolution.get("resolution_now", {}).get("grader_ui") is None:
        fails.append("resolution: grader_ui 待办缺失")

    # 8) binding SHA 与 manifest 一致
    b_sha = manifest.get("binding", {}).get("sha256")
    if b_sha != sha256_file(BIND / "binding.json"):
        fails.append("manifest.binding.sha256 与 binding.json 实算不符")

    result = {
        "record_type": "API transport binding 机械验证结果（自有验证；非审批）",
        "generated_at_note": "验证时刻=本命令执行时刻",
        "ids_checked": len(rows),
        "categories": cat_count,
        "manifest_bindings_checked": len(bindings),
        "frozen_inputs_unchanged": "见 fails（零改动=无失败项即通过）",
        "failures": fails,
        "pass": not fails,
    }
    OUT_RESULT.parent.mkdir(parents=True, exist_ok=True)
    OUT_RESULT.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(
        json.dumps(
            {"pass": not fails, "failures": fails, "result_written": str(OUT_RESULT)}, ensure_ascii=False, indent=1
        )
    )
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
