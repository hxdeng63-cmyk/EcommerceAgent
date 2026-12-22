"""M5-07 grader_v3 机械校验器候选（预期所有权：evaluation/commerce/grader_v3/；
候选由生产集成者拷入后运行；校验逻辑与 v2 逐字一致，仅 namespace 路径适配）。

检查（exit 0=全过；任何失败 exit 非 0）：
A. binding.json：40 项 per_case 全覆盖且与冻结 cases / api_v1 binding ID 一致；
   12 月度模板键齐全；引用的 ref_kind 处理器在 grader.py 实际存在；
   frozen_inputs SHA 与磁盘一致。
B. column_shapes_evidence：覆盖 12 个目录键；其 sha256 与 freeze manifest 一致。
C. harness_resolution：8 个 F 案例问句 pin 齐全；与 harness 模块 HARNESS_QUESTIONS 一致。
D. freeze_manifest：每个登记 path 实算 sha256/bytes 一致（含 grader/harness/runner/tests/源绑定）；
   manifest 无自指（不含自身 hash）。
E. 判分器自测三件套可收集（import 级检查）。
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]


def sha_bytes(p: Path) -> dict:
    data = p.read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> int:
    failures: list[str] = []
    checks = 0

    def ck(cond: bool, msg: str):
        nonlocal checks
        checks += 1
        if not cond:
            failures.append(msg)

    binding = load(HERE / "binding.json")
    cases_doc = load(REPO / "evaluation/commerce/cases/acceptance/cases.json")
    api = load(REPO / "evaluation/commerce/bindings/api_v1/binding.json")
    evidence = load(HERE / "column_shapes_evidence.json")
    hres = load(HERE / "harness_resolution.json")
    policy = binding["status_policy"]["per_case"]

    # A1 ID 三方一致
    case_ids = {c["id"] for c in cases_doc["cases"]}
    api_ids = {cb["id"] for cb in api["case_bindings"]}
    ck(
        len(case_ids) == 40 and len(api_ids) == 40 and len(policy) == 40,
        f"A1 数量不对 cases={len(case_ids)} api={len(api_ids)} policy={len(policy)}",
    )
    ck(case_ids == api_ids == set(policy.keys()), "A1 40 ID 三方不一致")

    # A2 月度模板 12 键
    mts = binding["field_bindings"]["monthly_case_templates"]
    m_cases = {i for i in case_ids if i.startswith("ACC-V-M")}
    ck(set(mts.keys()) == m_cases, f"A2 monthly_case_templates 覆盖不齐 {m_cases ^ set(mts)}")
    # 模板 catalog_key 存在于冻结目录与证据
    sys.path.insert(0, str(REPO / "services"))
    import monthly_analysis as ma

    for cid, t in mts.items():
        ck(t["catalog_key"] in ma.QUESTION_CATALOG, f"A2 {cid} catalog_key 不存在")
        ck(t["catalog_key"] in evidence["intents"], f"A2 {cid} 列形状证据缺失")

    # A3 ref_kind 处理器实际存在
    grader_src = (HERE / "grader.py").read_text(encoding="utf-8")
    for cid, t in mts.items():
        for chk in t.get("checks") or []:
            kind = chk.get("ref_kind")
            ck(
                re.search(rf"def _chk_{re.escape(kind)}\b", grader_src) is not None,
                f"A3 {cid} ref_kind {kind} 在 grader.py 无处理器",
            )

    # A4 frozen_inputs SHA
    fi = binding["frozen_inputs"]
    for _key, spec in fi.items():
        p = spec.get("path")
        want = spec.get("sha256")
        if not (p and want):
            continue
        fp = REPO / p
        ck(fp.exists(), f"A4 frozen_input 缺失 {p}")
        if fp.exists():
            got = sha_bytes(fp)["sha256"]
            ck(got == want, f"A4 frozen_input SHA 漂移 {p}")

    # B 证据覆盖
    ck(set(evidence["intents"].keys()) >= {t["catalog_key"] for t in mts.values()}, "B 列形状证据未覆盖全部模板键")
    ck(evidence.get("ok") is True and not evidence.get("failures"), "B 探针证据标记失败")

    # C harness pins
    pin = hres["frozen_questions"]["pin"]
    f_ids = {i for i in case_ids if i.startswith("ACC-F")}
    ck(set(pin.keys()) == f_ids, f"C pin 覆盖 {f_ids ^ set(pin.keys())}")
    sys.path.insert(0, str(REPO / "evaluation/commerce/harness"))
    import commerce_fault_harness as fh

    for cid, spec in pin.items():
        ck(fh.HARNESS_QUESTIONS.get(cid) == spec["question"], f"C {cid} harness 模块问句与 resolution pin 不一致")

    # D freeze manifest 全量核对
    fm_path = HERE / "freeze_manifest.json"
    ck(fm_path.exists(), "D freeze_manifest.json 不存在（先运行 freeze_manifest_gen.py）")
    if fm_path.exists():
        fm = load(fm_path)
        self_ref = hashlib.sha256(fm_path.read_bytes()).hexdigest()
        blob = json.dumps(fm)
        ck(self_ref not in blob, "D manifest 含自身 hash（自指，禁止）")
        n = 0
        for layer, entries in fm["layers"].items():
            for rel, spec in entries.items():
                p = REPO / rel
                ck(p.exists(), f"D 层 {layer} 缺文件 {rel}")
                if p.exists():
                    got = sha_bytes(p)
                    ck(
                        got["sha256"] == spec["sha256"],
                        f"D SHA 漂移 {rel} want={spec['sha256'][:12]} got={got['sha256'][:12]}",
                    )
                    ck(got["bytes"] == spec["bytes"], f"D bytes 漂移 {rel}")
                n += 1
        ck(n >= 40, f"D manifest 登记文件数过少 n={n}")

    # E 判分器/三件套可导入
    sys.path.insert(0, str(REPO))
    try:
        from evaluation.commerce.grader_v3.grader import Grader  # noqa: F401

        g = Grader()
        ck(not g.errors, "E Grader 初始化报错")
    except SystemExit as e:
        failures.append(f"E Grader 拒绝初始化: {e}")
    for mod in (
        "tests.commerce.test_e2e_grader_offline",
        "tests.commerce.test_e2e_harness_guards",
        "tests.commerce.test_e2e_runner_static",
    ):
        try:
            __import__(mod)
            checks += 1
        except Exception as e:  # noqa: BLE001
            failures.append(f"E 导入 {mod} 失败: {type(e).__name__}")

    # binding 无自指
    bsrc = (HERE / "binding.json").read_text(encoding="utf-8")
    bsha = hashlib.sha256(fm_path and bsrc.encode("utf-8")).hexdigest()
    ck(bsha not in bsrc, "A5 binding 含自身 hash（自指，禁止）")

    result = {"ok": not failures, "checks": checks, "failures": failures}
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
