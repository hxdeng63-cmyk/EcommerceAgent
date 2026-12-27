"""Request-local cancellation at provider admission and SQLite execution."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from contextvars import ContextVar
from typing import Any, TypeVar

current_abort: ContextVar[Callable[[], bool] | None] = ContextVar("v2_abort", default=None)
_T = TypeVar("_T")


class RequestAborted(Exception):
    """The request lost ownership before this call was admitted."""


def call_if_active(fn: Callable[..., _T], /, *args: Any, **kwargs: Any) -> _T:
    # Admission is per call, including each bridge plan and in-process V1 turn.
    # Never hold an adapter lock for the duration of an admitted provider call.
    abort = current_abort.get()
    if abort is not None and abort():
        raise RequestAborted
    return fn(*args, **kwargs)


def guard_commit(conn: sqlite3.Connection, should_abort: Callable[[], bool] | None) -> None:
    """Check cancellation in the SQLite VM, after authorization and before commit.

    The connection is private to one transaction. Only enable this at COMMIT,
    clear it before rollback and never interrupt an already committed transaction.
    """
    if should_abort is not None:
        conn.set_progress_handler(lambda: int(conn.in_transaction and should_abort()), 1)
