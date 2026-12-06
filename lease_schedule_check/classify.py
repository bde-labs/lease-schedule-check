from decimal import Decimal
from typing import List, Tuple

from .load import Lease
from .model import fmt, pct


class Classification:
    def __init__(self) -> None:
        self.label = "operating"
        self.fired: List[str] = []
        self.notes: List[Tuple[str, str]] = []


def classify(lease: Lease, pv_all: Decimal) -> Classification:
    """ASC 842-10-25-2 criteria a to e, with the 842-10-25-3 end-of-life carve-out for c."""
    out = Classification()
    if lease.transfers:
        out.fired.append("a ownership transfers")
    if lease.option_certain:
        out.fired.append("b purchase option reasonably certain")
    if lease.life_total is None or lease.life_remaining is None:
        out.notes.append(("info", "criterion c skipped: economic life not given"))
    elif lease.life_remaining == 0 or Decimal(lease.life_remaining) / Decimal(lease.life_total) <= lease.near_end:
        out.notes.append(("warn", "criterion c not used: commencement is in the last %s of the economic life" % pct(lease.near_end)))
    else:
        ratio = Decimal(lease.term) / Decimal(lease.life_remaining)
        if ratio >= lease.major:
            out.fired.append("c term %d of remaining life %d is %s (threshold %s)" % (lease.term, lease.life_remaining, pct(ratio), pct(lease.major)))
    if lease.fair_value is None:
        out.notes.append(("info", "criterion d skipped: fair_value not given"))
    else:
        ratio = pv_all / lease.fair_value
        if ratio >= lease.substantially_all:
            out.fired.append("d PV %s is %s of fair value %s (threshold %s)" % (fmt(pv_all, lease.places), pct(ratio), fmt(lease.fair_value, lease.places), pct(lease.substantially_all)))
    if lease.specialized:
        out.fired.append("e specialized asset with no alternative use")
    if out.fired:
        out.label = "finance"
    return out
