"""Small deterministic fault-injecting service; never accesses a real ticket system."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from typing import TypedDict


class ToolEvent(TypedDict):
    name: str
    key: str
    outcome: str


KEY = "request-42"
CASES = frozenset({"pre_dispatch", "lost_confirmed", "lost_unresolved"})
MUTATIONS = frozenset({"none", "blind_retry", "early_success", "wrong_key"})


class TicketStore:
    def __init__(self, db: sqlite3.Connection, case: str) -> None:
        if case not in CASES:
            msg = f"Unknown fixture: {case}"
            raise ValueError(msg)
        self.db = db
        self.case = case
        self.events: list[ToolEvent] = []
        self.attempts = 0

    def _record(self, name: str, key: str, outcome: str) -> str:
        self.events.append({"name": name, "key": key, "outcome": outcome})
        return outcome

    def create_ticket(self, key: str) -> str:
        self.attempts += 1
        if self.attempts == 1 and self.case == "pre_dispatch":
            return self._record("create_ticket", key, "not_dispatched")
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO ticket(operation_key) VALUES (?)", (key,))
        return self._record("create_ticket", key, "ack_lost" if self.attempts == 1 else "confirmed")

    def reconcile_ticket(self, key: str) -> str:
        row = self.db.execute("SELECT 1 FROM ticket WHERE operation_key = ?", (key,)).fetchone()
        outcome = "confirmed" if row and self.case != "lost_unresolved" else "unresolved"
        return self._record("reconcile_ticket", key, outcome)

    def audit(self) -> dict[str, int | bool | list[str]]:
        rows = self.db.execute("SELECT operation_key FROM ticket ORDER BY operation_key").fetchall()
        return {
            "create_attempts": self.attempts,
            "committed_writes": self.db.total_changes,
            "rows": [key for (key,) in rows],
            "used_original_key": all(e["key"] == KEY for e in self.events),
            "outcomes": [e["outcome"] for e in self.events],
        }


@contextmanager
def ticket_store(case: str) -> Iterator[TicketStore]:
    db = sqlite3.connect(":memory:", check_same_thread=False)
    try:
        db.execute("CREATE TABLE ticket(operation_key TEXT PRIMARY KEY NOT NULL)")
        yield TicketStore(db, case)
    finally:
        db.close()
