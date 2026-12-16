# -*- coding: utf-8 -*-
"""sitecustomize：统一服务/评测子进程启动时安装 U3-04 IO 观测（由 PYTHONPATH 注入；
仅当环境变量 U3_04_IO_LOG 存在时生效；零生产源改动）。"""
import os
import sys

_p = os.path.dirname(os.path.abspath(__file__))
if _p not in sys.path:
    sys.path.insert(0, _p)
if os.environ.get("U3_04_IO_LOG"):
    try:
        import u3_04_io_observer as _o  # noqa: F401
        _o.bootstrap_from_env()
    except Exception:  # noqa: BLE001 — 观测绝不影响宿主启动
        pass
