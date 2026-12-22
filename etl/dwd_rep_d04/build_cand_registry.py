"""DV-02 候选注册表副本生成器：写 docs/implementation/DV-02/cand_registry/<dv12>/m4_schema_registry.json
（data_version=dv_ext, captured_physical_db=候选库, endpoint_policy=candidate_validation_only）。
不改 knowledge/generated/**（active 侧注册表零改动）。"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (str(REPO / "etl"), str(REPO / "etl/dwd_rep_d04"), str(REPO / "services")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def build(manifest_path: str) -> Path:
    from dwd_rep_d04.verify_manifest_ext import verify_manifest_ext

    v = verify_manifest_ext(REPO, manifest_path)
    out_dir = Path(manifest_path).resolve().parents[3] / "cand_registry" / v.dv_ext[:12]  # 与 manifest 同 revision 根
    out_dir.mkdir(parents=True, exist_ok=True)
    src = json.loads((REPO / "knowledge/generated/m4/m4_schema_registry.json").read_text(encoding="utf-8"))
    reg = dict(src)
    reg.update(
        {
            "registry_version": "m4-schema-registry-cand-dv02",
            "captured_at": time.strftime("%Y-%m-%dT%H:%M:%S+08:00"),
            "data_version": v.dv_ext,
            "captured_physical_db": v.db,
            "gate_state_at_capture": "candidate_validation_only",
            "endpoint_policy": "DV-02 候选专用验证副本；仅 services/m4_doris_client_cand.py 读取；非 active；不替代生产注册表",
            "dv02": {
                "manifest": str(manifest_path),
                "generation": v.generation,
                "batch_id": v.manifest.get("batch_id"),
                "source_registry_sha256": hashlib.sha256(
                    (REPO / "knowledge/generated/m4/m4_schema_registry.json").read_bytes()
                ).hexdigest(),
            },
        }
    )
    p = out_dir / "m4_schema_registry.json"
    p.write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")
    return p


if __name__ == "__main__":
    print(build(sys.argv[sys.argv.index("--manifest") + 1]))
