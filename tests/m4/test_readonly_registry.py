"""M4-02 离线回归：M4 注册表装载校验（fail-closed 语义，无 DB/无 API）。
运行：.venv python -m unittest tests.m4.test_readonly_registry"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services"))
sys.path.insert(0, str(REPO / "etl"))

from doris_client import ClientRefused  # noqa: E402
from m4_doris_client import load_m4_registries  # noqa: E402

REAL_D06 = REPO / "docs/implementation/D06"


def make_state_dir(gate_state="open", journal="released", data_version=None, physical_db=None) -> Path:
    """构造 D06 发布状态 fixture（离线；不触碰真实 D06 目录）。"""
    d = Path(tempfile.mkdtemp(prefix="m4_state_fix_"))
    if data_version is None or physical_db is None:
        real = json.loads((REAL_D06 / "active_data_version.json").read_text(encoding="utf-8"))
        data_version = data_version or real.get("active_data_version")
        physical_db = physical_db or real.get("physical_db")
    (d / "active_data_version.json").write_text(
        json.dumps({"active_data_version": data_version, "physical_db": physical_db}), encoding="utf-8"
    )
    (d / "release_gate.json").write_text(json.dumps({"gate_state": gate_state}), encoding="utf-8")
    (d / "release_journal.json").write_text(json.dumps({"state": journal}), encoding="utf-8")
    return d


def make_registry_dir(
    data_version=None, physical_db=None, views=("m4_v_order_scope", "m4_v_category_member", "m4_v_review_evidence")
) -> Path:
    d = Path(tempfile.mkdtemp(prefix="m4_reg_fix_"))
    if data_version is None or physical_db is None:
        real = json.loads((REAL_D06 / "active_data_version.json").read_text(encoding="utf-8"))
        data_version = data_version or real.get("active_data_version")
        physical_db = physical_db or real.get("physical_db")
    entries = [
        {
            "view": v,
            "fq_name": f"commerce_dw.{v}",
            "kind": "view",
            "columns": [{"name": "x", "type": "int"}],
            "definition_sha256": "a" * 64,
        }
        for v in views
    ]
    for t in ("m4_review_index_map", "m4_review_sanitized_text"):
        entries.append(
            {
                "view": t,
                "fq_name": f"commerce_dw.{t}",
                "kind": "table",
                "columns": [{"name": "review_key", "type": "varchar"}],
                "definition_sha256": None,
            }
        )
    (d / "m4_schema_registry.json").write_text(
        json.dumps(
            {
                "registry_version": "m4-schema-registry-v1",
                "data_version": data_version,
                "captured_physical_db": physical_db,
                "m4_index_version": "m4-index-not-loaded",
                "entries": entries,
            }
        ),
        encoding="utf-8",
    )
    (d / "m4_metrics_registry.json").write_text(
        json.dumps(
            {
                "registry_version": "m4-metrics-registry-v1",
                "m4_metrics_config_sha256": __import__("hashlib")
                .sha256((REPO / "config/metrics/commerce_metrics_m4_v1.json").read_bytes())
                .hexdigest(),
                "base_contract_sha256": __import__("hashlib")
                .sha256((REPO / "config/metrics/commerce_metrics_v1.json").read_bytes())
                .hexdigest(),
                "metrics": [{"metric_id": "m16_order_bad_review_rate"}],
            }
        ),
        encoding="utf-8",
    )
    return d


class TestM4RegistryLoad(unittest.TestCase):
    def test_01_real_registries_load_ok(self):
        if not (REPO / "knowledge/generated/m4/m4_schema_registry.json").exists():
            self.skipTest("M4 注册表尚未捕获（install --capture 前跳过）")
        reg = load_m4_registries()
        self.assertEqual(reg["snapshot"].gate_state, "open")
        self.assertEqual(reg["m4_index_version"], "m4-index-not-loaded")
        self.assertIn("m16_order_bad_review_rate", reg["metric_entries"])

    def test_02_data_version_mismatch_failclosed(self):
        regdir = make_registry_dir(data_version="deadbeef" * 8, physical_db="commerce_dw_cand_gb1bc516f5a49_r01")
        st = make_state_dir()
        with self.assertRaises(ClientRefused) as cm:
            load_m4_registries(registry_dir=regdir, state_dir=st)
        self.assertEqual(cm.exception.code, "M4_SCHEMA_VERSION_MISMATCH")

    def test_03_physical_db_mismatch_failclosed(self):
        regdir = make_registry_dir(data_version=None, physical_db="commerce_dw_wrong")
        st = make_state_dir()
        with self.assertRaises(ClientRefused) as cm:
            load_m4_registries(registry_dir=regdir, state_dir=st)
        self.assertEqual(cm.exception.code, "M4_SCHEMA_DB_MISMATCH")

    def test_04_viewset_mismatch_failclosed(self):
        st = make_state_dir()
        real = json.loads((REAL_D06 / "active_data_version.json").read_text(encoding="utf-8"))
        regdir = make_registry_dir(
            data_version=real.get("active_data_version"),
            physical_db=real.get("physical_db"),
            views=("m4_v_order_scope",),
        )  # 缺两个视图
        with self.assertRaises(ClientRefused) as cm:
            load_m4_registries(registry_dir=regdir, state_dir=st)
        self.assertEqual(cm.exception.code, "M4_VIEWSET_MISMATCH")

    def test_05_gate_closed_failclosed(self):
        st = make_state_dir(gate_state="closed")
        real = json.loads((REAL_D06 / "active_data_version.json").read_text(encoding="utf-8"))
        regdir = make_registry_dir(data_version=real.get("active_data_version"), physical_db=real.get("physical_db"))
        with self.assertRaises(ClientRefused) as cm:
            load_m4_registries(registry_dir=regdir, state_dir=st)
        # gate closed → 读取层即 fail-closed（RELEASE_STATE_BLOCKED）或治理层 GATE_NOT_OPEN，均拒绝
        self.assertIn(cm.exception.code, ("GATE_NOT_OPEN", "RELEASE_STATE_BLOCKED"))

    def test_06_base_contract_drift_failclosed(self):
        st = make_state_dir()
        real = json.loads((REAL_D06 / "active_data_version.json").read_text(encoding="utf-8"))
        d = make_registry_dir(data_version=real.get("active_data_version"), physical_db=real.get("physical_db"))
        met_p = d / "m4_metrics_registry.json"
        met = json.loads(met_p.read_text(encoding="utf-8"))
        met["base_contract_sha256"] = "b" * 64  # 模拟 base 漂移被钉住的旧 hash
        met_p.write_text(json.dumps(met), encoding="utf-8")
        with self.assertRaises(ClientRefused) as cm:
            load_m4_registries(registry_dir=d, state_dir=st)
        self.assertEqual(cm.exception.code, "BASE_CONTRACT_MISMATCH")


if __name__ == "__main__":
    unittest.main()
