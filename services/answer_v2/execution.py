"""Request-local cancellation at provider admission and SQLite execution."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from contextvars import ContextVar
from functools import partial
from itertools import starmap
from typing import Any, TypeVar

current_abort: ContextVar[Callable[[], bool] | None] = ContextVar("v2_abort", default=None)
_T = TypeVar("_T")


class RequestAborted(Exception):
    """The request lost ownership before this call was dispatched."""


class Cancellation:
    """One-way cancellation, shared with the native consumers of pending work.

    On GIL CPython, list.clear, list truth testing and dict.copy do not yield
    to Python. Never hold a lock across provider code, SQLite or file I/O.
    """

    def __init__(self, stopped: Callable[[], bool]) -> None:
        self.stopped = stopped
        self.revoked: list[bool] = []
        self._pending: dict[object, list[tuple[Any, ...]]] = {}

    def __call__(self) -> bool:
        return bool(self.revoked) or self.stopped()

    def cancel(self) -> None:
        self.revoked[:] = [True]
        for slot in self._pending.copy().values():
            slot.clear()

    def invoke(self, fn: Callable[..., _T], /, *args: Any, **kwargs: Any) -> _T:
        # Publish before testing for cancellation. A concurrent cancel either
        # removes the argument tuple or precedes the admission test below.
        # starmap consumes the one-shot slot AND dispatches in the same native
        # call. No Python check->call gap, including after nested provider calls.
        key = object()
        slot = [args]
        dispatch = starmap(partial(fn, **kwargs), slot)
        self._pending[key] = slot
        try:
            if self():
                raise RequestAborted
            try:
                return next(dispatch)
            except StopIteration:
                if not slot:
                    raise RequestAborted from None
                raise
        finally:
            self._pending.pop(key)


def call_if_active(fn: Callable[..., _T], /, *args: Any, **kwargs: Any) -> _T:
    abort = current_abort.get()
    if isinstance(abort, Cancellation):
        return abort.invoke(fn, *args, **kwargs)
    if abort is not None and abort():
        raise RequestAborted
    return fn(*args, **kwargs)


def guard_commit(
    conn: sqlite3.Connection,
    should_abort: Callable[[], bool] | None,
    *,
    on_committed: Callable[[], None] | None = None,
) -> None:
    """Guard COMMIT only. The caller uninstalls this before rollback.

    CPython sqlite3 truth-tests the returned object in native code. Return
    a live revocation flag, not a frozen zero: cancellation even while the
    callback is returning must still interrupt the VM. After SQLite consumes
    the last decision a native commit can no longer be reliably interrupted.
    """
    if isinstance(should_abort, Cancellation):
        # COMMIT may run a final progress callback *after* the transaction
        # has closed, before execute() returns to the caller. Publish there
        # too, so a waiter cancelled during that return sees the same reply.
        conn.set_progress_handler(
            lambda: (
                (should_abort() or should_abort.revoked) if conn.in_transaction else (on_committed and on_committed())
            ),
            1,
        )
    elif should_abort is not None:
        conn.set_progress_handler(lambda: int(conn.in_transaction and should_abort()), 1)
