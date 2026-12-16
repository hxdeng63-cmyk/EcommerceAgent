# -*- coding: utf-8 -*-
"""M5-07 grader_v2 构建器（所有权：docs/implementation/M5-07/tools/build_grader_v2.py，新文件）。

从 turn2 v1 候选（root 未接受、留史不动）派生活动正式判据层 evaluation/commerce/grader_v2/：
- binding：内容承袭 v2 严格判据（pinned_mandatory/40 项逐例/fault codes），新增 production_surface
  活化块（cohort_v1 变体绑定位已实际存在；授权/预检引用）；
- grader/validate/evidence：字节承袭（self-contained 副本，路径指向本目录）；
- 本脚本记录派生来源；生成的 SHA 由 freeze_manifest_gen（v2）机械登记。"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
SRC = REPO / "evaluation/commerce/bindings/grader_v1"
DST = REPO / "evaluation/commerce/grader_v2"


def sha_bytes(p: Path) -> dict:
    data = p.read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def main() -> int:
    DST.mkdir(parents=True, exist_ok=True)
    prov = {"built_at_utc": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
             "derived_from": "evaluation/commerce/bindings/grader_v1（turn2 严格候选；root 未接受其 freeze，"
                              "判据内容经 root 纠偏指令由本作者修正；此处仅派生不改动其原字节）",
             "source": {}, "written": []}
    # 1) binding：派生 + 活化块
    b = json.loads((SRC / "binding.json").read_text(encoding="utf-8"))
    b["record_type"] = ("M5-07 正式判据映射 v2（active；07 作者冻结于 root 投影授权框架内；"
                          "root 机械核验 freeze 后用于首次正式 40；非成绩非审批）")
    b["binding_version"] = 2
    b["active_dir"] = "evaluation/commerce/grader_v2"
    b["superseded_candidate"] = "evaluation/commerce/bindings/grader_v1（root 未接受其候选 freeze；不可用于 formal）"
    b["production_surface"] = {
        "variant": "commerce_api_cohort_v1",
        "authorization": "docs/implementation/runtime/M5-07_projection_v2_authorization.json",
        "entry": "scripts/smoke/commerce_api_serve_cohort_v1.py（create_app(runner=production_runner)；"
                  "真实 Planner/Graph/SQL/RAG 全链）",
        "positions_live": True,
        "live_evidence": "Temp/m5_07_projection_preflight/implementation_preflight.json（真实链预检任务 "
                          "ct_f4e1a876924a463b：stats.cohort/all_orders_global/m13_global 全位在场且"
                          "锚精确命中；浏览器 DOM 同源逐行核验）",
        "old_surface_note": "已批 05 原入口报告面不含新位——对旧面跑本判据得到 ref_not_exposed 属预期如实"}
    (DST / "binding.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    prov["source"]["binding"] = sha_bytes(SRC / "binding.json")
    prov["written"].append("binding.json")
    # 2) 字节承袭件
    for name in ("grader.py", "validate_grader.py", "column_shapes_evidence.json"):
        shutil.copyfile(SRC / name, DST / name)
        prov["source"][name] = sha_bytes(SRC / name)
        prov["written"].append(name)
    prov_path = HERE / "grader_v2_build_provenance.json"
    prov_path.write_text(json.dumps(prov, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"ok": True, "dst": str(DST), "written": prov["written"],
                       "prov": str(prov_path)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
