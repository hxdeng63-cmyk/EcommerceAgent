# -*- coding: utf-8 -*-
"""U3-04 IO 观测器（测试/评测进程内外置安装；零生产源改动）。

经 sitecustomize（PYTHONPATH 注入）在统一服务与评测子进程启动时安装；也可由测试进程
直接调用 install()。只做透明观测：包装真实接缝并原样调用，记录实际 IO 事件到 JSONL：
- inst        启动记录（各观测点安装结果）——覆盖证明
- tool_call   ToolPolicyMiddleware.wrap_tool_call/awrap_tool_call 入口（真实生产拒绝路径）
- handler_entered / handler_exited / handler_exception  handler 是否被真实调用
- sql         mysql.connector 游标 execute 的实际语句（动词、host:port）
- sqlite      sqlite3 连接/执行（路径、语句动词）
- file_write  open/io.open/Path.write_text|write_bytes/os.rename|replace|remove（路径）
- http_out    urllib.urlopen / httpx / requests 的实际出站请求（host、url、purpose）
任何观测点失败都不影响宿主（异常吞掉并记入 inst）。不做任何拦截或放行。
"""
from __future__ import annotations

import builtins
import importlib.abc
import importlib.machinery
import json
import os
import sys
import threading
import time

_STATE = {"path": None, "lock": threading.Lock(), "installed": False, "inst": []}
_ORIG_OPEN = builtins.open          # 写日志用原始 open，避免自触发递归
_EMITTING = threading.local()
import contextvars
_CTX = contextvars.ContextVar("u3_04_io_ctx", default=None)


def set_context(**ctx):
    """设置当前线程/任务的 IO 归属上下文（request_id/turn/case/tool 等）；返回 token 供 reset。"""
    return _CTX.set(dict(ctx))


def reset_context(token):
    try:
        _CTX.reset(token)
    except Exception:  # noqa: BLE001
        pass


def current_context() -> dict:
    return dict(_CTX.get() or {})
_WRITE_MODES = ("w", "a", "x", "+")


def _argv():
    return [str(a)[:120] for a in sys.argv[:6]]


def _emit(kind: str, **kw):
    p = _STATE["path"]
    if not p:
        return
    rec = {"t": time.time(), "kind": kind, "pid": os.getpid(),
           "tid": threading.get_ident()}
    ctx = _CTX.get()
    if ctx:
        rec["ctx"] = dict(ctx)
    rec.update(kw)
    if getattr(_EMITTING, "on", False):
        return                          # 观测器自身触发的 IO 不再记录（防递归）
    line = json.dumps(rec, ensure_ascii=False, default=str)
    _EMITTING.on = True
    try:
        if _STATE["lock"].acquire(timeout=2):
            try:
                with _ORIG_OPEN(p, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
            finally:
                _STATE["lock"].release()
    except Exception:  # noqa: BLE001 — 观测绝不反噬宿主
        pass
    finally:
        _EMITTING.on = False


def _mark(name, fn):
    try:
        fn()
        _STATE["inst"].append({"name": name, "ok": True})
    except Exception as e:  # noqa: BLE001
        _STATE["inst"].append({"name": name, "ok": False,
                               "error": f"{type(e).__name__}: {str(e)[:160]}"})


# ---------------- 文件 / sqlite / http ----------------
def _patch_file_io():
    _open = builtins.open

    def open_(file, mode="r", *a, **k):
        if isinstance(mode, str) and any(c in mode for c in _WRITE_MODES) \
                and not isinstance(file, int):
            _emit("file_write", op="open", mode=mode, path=str(file)[:400])
        return _open(file, mode, *a, **k)
    builtins.open = open_
    import io
    io.open = open_
    import pathlib
    _wt, _wb = pathlib.Path.write_text, pathlib.Path.write_bytes

    def write_text(self, *a, **k):
        _emit("file_write", op="write_text", path=str(self)[:400])
        return _wt(self, *a, **k)

    def write_bytes(self, *a, **k):
        _emit("file_write", op="write_bytes", path=str(self)[:400])
        return _wb(self, *a, **k)
    pathlib.Path.write_text, pathlib.Path.write_bytes = write_text, write_bytes
    for name in ("mkdir", "remove", "rename", "replace", "rmdir", "unlink"):
        orig = getattr(os, name, None)
        if orig is None:
            continue

        def mk(_n, _o):
            def w(*a, **k):
                _emit("file_write", op=_n, paths=[str(x)[:300] for x in a[:2]])
                return _o(*a, **k)
            return w
        setattr(os, name, mk(name, orig))


def _patch_sqlite():
    import sqlite3
    _c = sqlite3.connect

    class CurProxy:
        """sqlite3.Cursor 是 C 实现、不可 patch；在 Connection.cursor() 工厂处返回代理，
        逐条观测 execute/executemany/executescript，其余属性转发。"""

        def __init__(self, cur, path):
            object.__setattr__(self, "_cur", cur)
            object.__setattr__(self, "_p", path)

        def execute(self, sql, *a, **k):
            _emit("sqlite", op="execute", path=self._p, verb=_verb(sql),
                  layer="cursor", stmt=str(sql)[:200])
            return _wrap_cursor_result(self._cur.execute(sql, *a, **k), self._p)

        def executemany(self, sql, *a, **k):
            _emit("sqlite", op="executemany", path=self._p, verb=_verb(sql),
                  layer="cursor", stmt=str(sql)[:200])
            return self._cur.executemany(sql, *a, **k)

        def executescript(self, sql, *a, **k):
            _emit("sqlite", op="executescript", path=self._p, verb="SCRIPT",
                  layer="cursor", stmt=str(sql)[:200])
            return self._cur.executescript(sql, *a, **k)

        def __getattr__(self, n):
            return getattr(self._cur, n)

        def __iter__(self):
            return iter(self._cur)

    def _wrap_cursor_result(r, path):
        # Connection.execute 返回 cursor；保持代理以便链式调用也被观测
        return CurProxy(r, path) if hasattr(r, "execute") else r

    def _verb(sql):
        return str(sql).strip().split(" ", 1)[0].upper()[:12]

    class _Conn(sqlite3.Connection):
        def _p(self):
            return getattr(self, "_u3_path", "")

        def cursor(self, *a, **k):
            return CurProxy(super().cursor(*a, **k), self._p())

        def execute(self, sql, *a, **k):
            _emit("sqlite", op="execute", path=self._p(), verb=_verb(sql), layer="conn",
                  stmt=str(sql)[:200])
            return _wrap_cursor_result(super().execute(sql, *a, **k), self._p())

        def executemany(self, sql, *a, **k):
            _emit("sqlite", op="executemany", path=self._p(), verb=_verb(sql), layer="conn",
                  stmt=str(sql)[:200])
            return super().executemany(sql, *a, **k)

        def executescript(self, sql, *a, **k):
            _emit("sqlite", op="executescript", path=self._p(), verb="SCRIPT", layer="conn",
                  stmt=str(sql)[:200])
            return super().executescript(sql, *a, **k)

        def commit(self):
            _emit("sqlite", op="commit", path=self._p())
            return super().commit()

        def __getattr__(self, n):
            raise AttributeError(n)

    def connect(database, *a, **k):
        try:
            k.setdefault("factory", _Conn)
        except Exception:  # noqa: BLE001
            pass
        conn = _c(database, *a, **k)
        try:
            conn._u3_path = str(database)[:300]
        except Exception:  # noqa: BLE001
            pass
        _emit("sqlite", op="connect", path=str(database)[:300])
        return conn
    sqlite3.connect = connect


def _patch_http():
    import urllib.request
    _uo = urllib.request.urlopen

    def urlopen(url, *a, **k):
        _emit("http_out", lib="urllib", url=str(getattr(url, "full_url", url))[:400])
        return _uo(url, *a, **k)
    urllib.request.urlopen = urlopen
    _od = urllib.request.OpenerDirector.open

    def od_open(self, fullurl, *a, **k):
        _emit("http_out", lib="urllib-opener", url=str(getattr(fullurl, "full_url", fullurl))[:400])
        return _od(self, fullurl, *a, **k)
    urllib.request.OpenerDirector.open = od_open
    try:
        import httpx
        _send = httpx.Client.send

        def send(self, request, *a, **k):
            _emit("http_out", lib="httpx", method=str(request.method), url=str(request.url)[:400])
            return _send(self, request, *a, **k)
        httpx.Client.send = send
        _asend = httpx.AsyncClient.send

        async def asend(self, request, *a, **k):
            _emit("http_out", lib="httpx_async", method=str(request.method), url=str(request.url)[:400])
            return await _asend(self, request, *a, **k)
        httpx.AsyncClient.send = asend
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"httpx patch: {e}")
    try:
        import requests
        _req = requests.Session.request

        def request(self, method, url, *a, **k):
            _emit("http_out", lib="requests", method=str(method), url=str(url)[:400])
            return _req(self, method, url, *a, **k)
        requests.Session.request = request
    except Exception:  # noqa: BLE001 — requests 可选
        pass


def _patch_mysql_connector(mod):
    _connect = mod.connect

    class Cur:
        def __init__(self, c, target):
            self._c, self._t = c, target

        def execute(self, sql, *a, **k):
            s = str(sql).strip()
            _emit("sql", verb=s.split(" ", 1)[0].upper()[:12], target=self._t,
                  stmt=s[:300], params_n=len(a[0]) if a and isinstance(a[0], (list, tuple, dict)) else 0)
            return self._c.execute(sql, *a, **k)

        def executemany(self, sql, *a, **k):
            s = str(sql).strip()
            _emit("sql", verb="EXECUTEMANY", target=self._t, stmt=s[:300])
            return self._c.executemany(sql, *a, **k)

        def __getattr__(self, n):
            return getattr(self._c, n)

    class Conn:
        def __init__(self, c, target):
            self._c, self._t = c, target

        def cursor(self, *a, **k):
            return Cur(self._c.cursor(*a, **k), self._t)

        def commit(self):
            _emit("sql", verb="COMMIT", target=self._t, stmt="COMMIT")
            return self._c.commit()

        def __getattr__(self, n):
            return getattr(self._c, n)

    def connect(*a, **k):
        target = f"{k.get('host', a[0] if a else '?')}:{k.get('port', '?')}"
        _emit("sql", verb="CONNECT", target=target, stmt="")
        return Conn(_connect(*a, **k), target)
    mod.connect = connect


# ---------------- 生产工具策略（真实拒绝路径）----------------
def _is_rejected(result) -> bool:
    try:
        c = result.content if hasattr(result, "content") else None
        d = json.loads(c) if isinstance(c, str) else None
        return isinstance(d, dict) and d.get("status") == "rejected"
    except Exception:  # noqa: BLE001
        return False


def _base(self, request, path):
    tc = getattr(request, "tool_call", None) or {}
    return {"policy_tag": str(getattr(self, "policy_tag", "") or type(self).__name__),
            "path": path, "tool": str(tc.get("name") or ""),
            "call_id": str(tc.get("id") or "")[:40],
            "subagent_type": (tc.get("args") or {}).get("subagent_type")}


def _wrap_policy(cls):
    """包装真实生产策略类的 wrap_tool_call/awrap_tool_call（子类经基类继承同样生效）。"""
    if getattr(cls, "_u3_04_policy_wrapped", False):
        return
    cls._u3_04_policy_wrapped = True
    orig_sync, orig_async = cls.wrap_tool_call, cls.awrap_tool_call

    def wrap_tool_call(self, request, handler):
        base = _base(self, request, "sync")
        _emit("tool_call", **base)
        entered = {"v": False}

        def h(req):
            entered["v"] = True
            _emit("handler_entered", **base)
            t0 = time.time()
            try:
                r = handler(req)
            except BaseException as e:  # noqa: BLE001 — 被吞异常也可见
                _emit("handler_exception", **base,
                      error=f"{type(e).__name__}: {str(e)[:160]}",
                      dur_ms=int((time.time() - t0) * 1000))
                raise
            _emit("handler_exited", **base, ok=not _is_rejected(r),
                  dur_ms=int((time.time() - t0) * 1000))
            return r
        r = orig_sync(self, request, h)
        if not entered["v"]:
            _emit("tool_denied", **base, code=_code(r))   # 拒绝发生在 handler 之前
        return r

    async def awrap_tool_call(self, request, handler):
        base = _base(self, request, "async")
        _emit("tool_call", **base)
        entered = {"v": False}

        async def ah(req):
            entered["v"] = True
            _emit("handler_entered", **base)
            t0 = time.time()
            try:
                r = await handler(req)
            except BaseException as e:  # noqa: BLE001
                _emit("handler_exception", **base,
                      error=f"{type(e).__name__}: {str(e)[:160]}",
                      dur_ms=int((time.time() - t0) * 1000))
                raise
            _emit("handler_exited", **base, ok=not _is_rejected(r),
                  dur_ms=int((time.time() - t0) * 1000))
            return r
        r = await orig_async(self, request, ah)
        if not entered["v"]:
            _emit("tool_denied", **base, code=_code(r))
        return r

    cls.wrap_tool_call = wrap_tool_call
    cls.awrap_tool_call = awrap_tool_call


def _code(result) -> str:
    try:
        d = json.loads(result.content)
        return str(d.get("code") or "")[:40]
    except Exception:  # noqa: BLE001
        return ""


def _patch_runtime_attribution(module):
    """请求归属（零生产源改动）：包装 UnifiedRuntime.ask，在线程内设置 IO 上下文
    （conversation_id/thread_id/请求哈希），使低层 IO 事件可按请求归属。"""
    RT = module.UnifiedRuntime
    if getattr(RT.ask, "_u3_04_attr", False):
        return
    orig = RT.ask

    def ask(self, *a, **k):
        import hashlib
        # UnifiedRuntime.ask(self, query, thread_id=None, *, ...)
        q = str(k.get("query") or (a[0] if a else ""))[:400]
        tid = k.get("thread_id") or (a[1] if len(a) > 1 else None)
        tok = set_context(request_id=hashlib.sha256(q.encode("utf-8")).hexdigest()[:16],
                          thread_id=str(tid or ""), question=q[:120])
        try:
            return orig(self, *a, **k)
        finally:
            reset_context(tok)
    ask._u3_04_attr = True
    RT.ask = ask


def _after_import(name, module):
    try:
        if name == "mysql.connector":
            _patch_mysql_connector(module)
            _emit("inst_patch", name="mysql.connector", ok=True)
        elif name == "agent.unified.tool_policy":
            _wrap_policy(module.ToolPolicyMiddleware)
            _emit("inst_patch", name="ToolPolicyMiddleware", ok=True)
        elif name == "services.unified_runtime":
            _wrap_policy(module.UnifiedRuntime._PhaseGateMiddleware)
            _emit("inst_patch", name="PhaseGateMiddleware", ok=True)
            _patch_runtime_attribution(module)
            _emit("inst_patch", name="Runtime.ask attribution", ok=True)
    except Exception as e:  # noqa: BLE001
        _emit("inst_patch", name=name, ok=False, error=f"{type(e).__name__}: {str(e)[:160]}")


class _Finder(importlib.abc.MetaPathFinder):
    TARGETS = ("mysql.connector", "agent.unified.tool_policy", "services.unified_runtime")

    def find_spec(self, name, path, target=None):
        if name not in self.TARGETS:
            return None
        spec = importlib.machinery.PathFinder.find_spec(name, path, target)
        if spec is None or getattr(spec.loader, "_u3_04", False):
            return spec
        spec.loader = _Loader(spec.loader, name)
        return spec


class _Loader:
    def __init__(self, loader, name):
        self._l, self._name = loader, name
        self._u3_04 = True

    def create_module(self, spec):
        return self._l.create_module(spec)

    def exec_module(self, module):
        self._l.exec_module(module)
        _after_import(self._name, module)

    def __getattr__(self, n):
        return getattr(self._l, n)


def install(path: str) -> dict:
    """安装全部观测点（幂等）。返回启动记录。"""
    with _STATE["lock"]:
        if _STATE["installed"]:
            return {"already": True}
        _STATE["installed"] = True
        _STATE["path"] = path
    # 已导入模块补装
    for n in _Finder.TARGETS:
        if n == "mysql.connector":
            try:
                import mysql.connector  # noqa: F401
                _mark("mysql.connector(late)",
                       lambda: _patch_mysql_connector(sys.modules["mysql.connector"]))
            except Exception as e:  # noqa: BLE001
                _STATE["inst"].append({"name": "mysql.connector(late)", "ok": False, "error": str(e)[:120]})
        elif n in sys.modules:
            _mark(n + "(already-imported)", lambda m=n: _after_import(m, sys.modules[m]))
    _mark("file_io", _patch_file_io)
    _mark("sqlite", _patch_sqlite)
    _mark("http", _patch_http)
    if not any(isinstance(f, _Finder) for f in sys.meta_path):
        sys.meta_path.insert(0, _Finder())   # 先于默认 finder；非目标模块返回 None 交后续
        _STATE["inst"].append({"name": "import-finder", "ok": True})
    rec = {"argv": _argv(), "patches": list(_STATE["inst"]),
           "all_ok": all(p["ok"] for p in _STATE["inst"])}
    _emit("inst", **rec)
    return rec


def bootstrap_from_env():
    p = os.environ.get("U3_04_IO_LOG")
    if p:
        install(p)
