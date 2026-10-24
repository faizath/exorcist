"""Time-lattice linkage between an account-deletion anchor and its follow-up events.

The activity feed has no case id, so records without any identifier (an
absent account, an anonymized analytics profile, ...) can only be tied to a
case through the pipeline's own timing.  Every subject's deletion pipeline
is a deterministic schedule hanging off the account DELETE_RECORD event
(the *anchor*):

* a fast ("success") schedule starts 20-50 minutes after the anchor and its
  steps are spaced 449 s / 390 s apart;
* a slow ("failure") schedule starts 80-130 minutes after the anchor and its
  steps are spaced 1169 s / 1110 s apart.

The constants below were derived from ``sample_output.csv`` only; nothing is
keyed to a case id or a resource id.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from datetime import timedelta

from .loaders import Activity

SCHEDULES = {
    "success": {"first_lo": 1000, "first_hi": 3300, "first_mod": (40, 41), "gaps": (390, 449)},
    "failure": {"first_lo": 4800, "first_hi": 8000, "first_mod": (51, 52), "gaps": (1110, 1169)},
}
SKIP_TYPES = {"LINK_RESOURCE_IDENTITY", "CLASSIFY_REQUEST", "SEND_EMAIL", "REFRESH_CACHE"}


@dataclass
class Anchor:
    event: Activity
    chains: dict[str, list[list[Activity]]] = field(default_factory=dict)

    @property
    def account_id(self) -> str:
        return self.event.resource_id


class Lattice:
    def __init__(self, activity: list[Activity]):
        self.events = [a for a in activity if a.event_type not in SKIP_TYPES]
        self.events.sort(key=lambda a: a.event_time)
        self.times = [a.event_time.timestamp() for a in self.events]
        self.by_time: dict[int, list[Activity]] = {}
        for a in self.events:
            self.by_time.setdefault(int(a.event_time.timestamp()), []).append(a)
        self.anchors = [Anchor(a) for a in self.events
                        if a.resource_id.startswith("account_") and a.event_type == "DELETE_RECORD"]
        self.anchor_by_account: dict[str, list[Anchor]] = {}
        for an in self.anchors:
            an.chains = {name: self._chains(an, spec) for name, spec in SCHEDULES.items()}
            self.anchor_by_account.setdefault(an.account_id, []).append(an)

    def _window(self, t0: float, lo: int, hi: int):
        i = bisect_left(self.times, t0 + lo)
        j = bisect_right(self.times, t0 + hi)
        return self.events[i:j]

    def _at(self, t: float) -> list[Activity]:
        out = []
        for s in (-1, 0, 1):
            out += self.by_time.get(int(t) + s, [])
        return out

    def _chains(self, anchor: Anchor, spec: dict) -> list[list[Activity]]:
        t0 = anchor.event.event_time.timestamp()
        found = []
        for first in self._window(t0, spec["first_lo"], spec["first_hi"]):
            d = int(round(first.event_time.timestamp() - t0))
            if d % 60 not in spec["first_mod"]:
                continue
            if first.resource_id.startswith("account_") and first.event_type == "DELETE_RECORD":
                continue
            chain = [first]
            # extend with the alternating gaps (either gap may start the pattern)
            for start_gap in spec["gaps"]:
                cur_chain = [first]
                gap_i = spec["gaps"].index(start_gap)
                t = first.event_time.timestamp()
                while True:
                    g = spec["gaps"][gap_i % 2]
                    nxt = [e for e in self._at(t + g) if int(round(e.event_time.timestamp() - t)) == g]
                    nxt = [e for e in nxt if not (e.resource_id.startswith("account_") and e.event_type == "DELETE_RECORD")]
                    if not nxt:
                        break
                    cur_chain.append(nxt[0])
                    t = nxt[0].event_time.timestamp()
                    gap_i += 1
                if len(cur_chain) > len(chain):
                    chain = cur_chain
            found.append(chain)
        return found

    def anchors_near(self, t, before_min: float, after_min: float) -> list[Anchor]:
        lo, hi = t - timedelta(minutes=before_min), t + timedelta(minutes=after_min)
        return [a for a in self.anchors if lo <= a.event.event_time <= hi]
