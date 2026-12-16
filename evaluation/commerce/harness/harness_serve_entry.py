# -*- coding: utf-8 -*-
"""M5-07 故障/生命周期 harness 独立 serve 入口（所有权：evaluation/commerce/harness/，新文件）。

与 scripts/smoke/commerce_api_serve.py 的差异（全部经环境变量显式启用；不加即与生产等价）：
- HARNESS_COPY_D06/HARNESS_COPY_D07：进程内把 doris_client.D06_DIR/D07_DIR 指向 Temp 副本目录
  ——真实生产函数（load_registries/assert_queryable/execute_approved）逐调用读副本文件；
  共享真实 D06/D07 字节零触碰（前后 SHA 证据由 harness 记录）。
- HARNESS_FLIP=1：在进程内包一层 mysql.connector.connect——真实连接建立后、SQL 执行前，
  把副本 active_data_version.json 改写为漂移值（副本字节）；真实 execute_approved 的
  前后快照对比（VersionDrift，doris_client L229-235）即确定性触发。函数本体零修改。
- 其余（TaskStore/worker/graph/planner）与生产完全同代码。

用法：
  .venv/Scripts/python.exe -X utf8 evaluation/commerce/harness/harness_serve_entry.py \
      --host 127.0.0.1 --port <owned> --data-dir <run>/data --output-dir <run>/output
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
for p in (str(REPO), str(REPO / "services"), str(REPO / "scripts" / "smoke")):
    if p not in sys.path:
        sys.path.insert(0, p)
sys.dont_write_bytecode = True

COPY_D06 = os.environ.get("HARNESS_COPY_D06") or None
COPY_D07 = os.environ.get("HARNESS_COPY_D07") or None
FLIP = os.environ.get("HARNESS_FLIP") == "1"


def _install_copy_dirs() -> None:
    import doris_client  # noqa: E402
    if COPY_D06:
        doris_client.D06_DIR = Path(COPY_D06)
    if COPY_D07:
        doris_client.D07_DIR = Path(COPY_D07)


def _install_flip() -> None:
    """F-03 确定性漂移注入：真实 connect 后、查询执行前改副本 pointer 字节。

    真实护栏=execute_approved 自身的前后快照对比（VersionDrift）；本包装只控制
    副本文件变更时机，不改任何生产函数。仅进程内生效。"""
    import json as _json
    import doris_client  # noqa: E402
    import mysql.connector as _mc  # noqa: E402

    orig_connect = _mc.connect
    state = {"flipped": False}

    def connect(*a, **kw):
        conn = orig_connect(*a, **kw)
        if not state["flipped"] and COPY_D06:
            state["flipped"] = True
            p = Path(COPY_D06) / "active_data_version.json"
            obj = _json.loads(p.read_text(encoding="utf-8"))
            obj["active_data_version"] = "f" * 64
            tmp = p.with_suffix(".json.tmp")
            tmp.write_text(_json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, p)
        return conn

    _mc.connect = connect


def main() -> int:
    if COPY_D06 or COPY_D07:
        _install_copy_dirs()
    if FLIP:
        _install_flip()
    from commerce_api_serve import main as serve_main
    return serve_main()


if __name__ == "__main__":
    sys.exit(main())
