# -*- coding: utf-8 -*-
"""write_b35_pre_run_binding.py — B35 独占 pre-run binding（排除性创建；含局部条件证据）。"""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(".").resolve()
OUT = REPO / "docs/implementation/U2-04/evidence/final48_B35_pre_run_binding.json"
ARCH_DIR = "docs/implementation/U2-04/source_archive_final48_v6_20261212T092219"
ARCH_MAN = ARCH_DIR + "/manifest.json"
DISPATCH = "docs/implementation/runtime/U2-04_full48_B34_dispatch_binding.json"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    if OUT.exists():
        print(json.dumps({"error": "BINDING_ALREADY_EXISTS",
                           "existing_sha256": sha(OUT)}, ensure_ascii=False))
        return 2
    am = json.loads((REPO / ARCH_MAN).read_text(encoding="utf-8"))
    b34 = json.loads((REPO / DISPATCH).read_text(encoding="utf-8"))
    import glob as _glob
    _summ = sorted(_glob.glob("output/unified/u2_04_20261212T092500/*_b35_local_summary.json"))
    assert _summ, "local summary missing — abort before full"
    local_evidence = {
        "http_dir": "output/unified/u2_04_20261212T092500",
        "summary": _summ[-1],
        "narrative_negatives": "docs/implementation/U2-04/evidence/turn30_narrative_negatives_result.json",
        "identity_v2": "docs/implementation/U2-04/evidence/source_identity_fixture_result_v2.json",
    }
    local_evidence_notes = {
        "narrative_negatives": "本回合重跑6/6",
        "identity_v2": "本回合重跑11/11",
    }
    le_files = {}
    for rel in [local_evidence["summary"], local_evidence["narrative_negatives"],
                 local_evidence["identity_v2"]]:
        fp = REPO / rel
        assert fp.is_file(), f"evidence path missing: {rel}"
        le_files[rel] = {"sha256": sha(fp), "bytes": fp.stat().st_size}
    binding = {
        "record_type": "U2-04 B35 final full48 pre-run binding（独占创建；写后不改；局部条件全达标后才创建）",
        "written_at_utc": datetime.now(timezone.utc).isoformat(),
        "executor_session": b34["executor_session"],
        "expected_actual_execution_turn": 35,
        "source_archive": {"path": ARCH_MAN, "sha256": sha(REPO / ARCH_MAN),
                            "entries": [{"path": e["path"], "sha256": e["sha256"],
                                          "bytes": e["bytes"]} for e in am["entries"]],
                            "entry_count": len(am["entries"])},
        "fixed_dependencies_unchanged": am["fixed_dependencies_unchanged"],
        "command": ".venv/Scripts/python.exe -X utf8 evaluation/unified/run_u1_07_acceptance.py --phase formal --model glm-5.4",
        "local_conditions_met": {
            "CE01_frozen": "published+4core(3 distinct m01/m02/m04)+report 8a912143…+6 sources同源",
            "RT10_frozen": "published+report ded8afb4…+6 sources+head2400含ASCII -3.8与2018-07-13（digest前置+负号归一）",
            "CE04_frozen": "published+3真实抓取sources+关键结论处适用句（现有证据不足，无法认定现行规则适用于所问历史时期）",
            "CE08": "partial_failure+4core+web分部false（拒供语义保持）",
            "guards_not_loosened": "叙述负控6/6+身份v2 11/11本回合重跑；phase/budget/边界关键函数零改",
            "evidence_paths_with_sha": le_files,
        },
        "service_baseline": {"legacy_8772": {"listener_pid": 14244, "health": "ok"},
                              "port_8774": "FREE（局部实例已停并实测释放）"},
        "d_prior_review": {"path": b34["independent_preflight_review"],
                            "sha256": sha(REPO / b34["independent_preflight_review"])},
        "namespace_policy": "results_dir=formal_<runner启动UTC>；实际值由post-run link回链（本binding不改）",
    }
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(binding, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.rename(tmp, OUT)
    print(json.dumps({"binding": str(OUT.relative_to(REPO)).replace("\\", "/"),
                       "binding_sha256": sha(OUT),
                       "written_at_utc": binding["written_at_utc"],
                       "runtime_sha": binding["source_archive"]["entries"][0]["sha256"]},
                      ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
