"""The life of one event, and the audit trail.

    planned -> notified -> dispatched -> settled
    planned or notified -> cancelled        by the operator or the emergency stop

A step can be taken once and only in order. Asking for dispatch twice changes nothing and returns the same result, which
is how accidental double dispatch is prevented.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from urjasetu.lab import audit as chain_audit

from .notifications import clock


class State(StrEnum):
    PLANNED = "planned"
    NOTIFIED = "notified"
    DISPATCHED = "dispatched"
    SETTLED = "settled"
    CANCELLED = "cancelled"


ALLOWED: dict[State, tuple[State, ...]] = {
    State.PLANNED: (State.NOTIFIED, State.CANCELLED),
    State.NOTIFIED: (State.DISPATCHED, State.CANCELLED),
    State.DISPATCHED: (State.SETTLED,),
    State.SETTLED: (),
    State.CANCELLED: (),
}


class EventError(ValueError):
    """A step taken out of order. The message is written for the operator."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass
class AuditTrail:
    """Append-only entries with chained SHA-256 hashes. Shows tampering; does not prevent it (see lab/audit.py).

    Each entry is hashed as it is written, and the last hash and the count are kept apart from the entries. So an entry
    that is edited, removed or added behind the trail's back is found when the trail is exported.
    """

    entries: list[dict[str, Any]] = field(default_factory=list)
    head: str = chain_audit.GENESIS
    count: int = 0

    def add(self, block: int, actor: str, action: str, **detail: Any) -> None:
        # A plain copy, so that changing an object later cannot change what was recorded.
        plain = json.loads(json.dumps(detail, default=str))
        body = {"seq": self.count, "sim_time": clock(block), "actor": actor, "action": action, "detail": plain}
        entry = {**body, "prev_hash": self.head, "hash": chain_audit._digest(self.head, body)}
        self.entries.append(entry)
        self.head, self.count = entry["hash"], self.count + 1

    def export(self) -> dict[str, Any]:
        ok, bad = chain_audit.verify(self.entries, self.head, self.count)
        return {
            "entries": [dict(e) for e in self.entries],
            "head": self.head,
            "count": self.count,
            "verified": ok,
            "first_bad": bad,
            "note": "Times are simulated clock times. Entries carry the operator identity typed in the demo, which is not authenticated.",
        }


def advance(current: State, to: State) -> State:
    if to in ALLOWED[current]:
        return to
    if current == State.CANCELLED:
        raise EventError("event_cancelled", "This event was cancelled. Create a new one.")
    if current == State.SETTLED:
        raise EventError("event_closed", "This event is finished. Reset the demo to run another.")
    needs = {
        State.NOTIFIED: "Plan the event first.",
        State.DISPATCHED: "Send the simulated notifications first.",
        State.SETTLED: "Dispatch the event first.",
        State.CANCELLED: "An event that has been dispatched cannot be cancelled. Use the emergency stop.",
    }
    raise EventError("wrong_step", needs[to])
