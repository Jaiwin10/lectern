"""Whose data the current piece of work may touch.

Every query on a lesson, class, course, file or job passes through `mine`. Without accounts it lets
everything through. With accounts, a request sees only its own teacher's rows, and so does any
background job that request started.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Iterator

import sqlalchemy as sa

EVERYTHING = "*"  # no accounts, or Lectern's own upkeep

_owner: ContextVar[str] = ContextVar("lectern_owner", default=EVERYTHING)


@contextmanager
def acting_for(owner_id: str | None) -> Iterator[None]:
    """`None` means rows that belong to nobody are at stake, as in a setup without accounts."""
    token = _owner.set(owner_id or EVERYTHING)
    try:
        yield
    finally:
        _owner.reset(token)


def mine(table: Any) -> Any:
    owner = _owner.get()
    return sa.true() if owner == EVERYTHING else table.c.owner_id == owner


def owner() -> str | None:
    """Who new rows belong to."""
    current = _owner.get()
    return None if current == EVERYTHING else current
