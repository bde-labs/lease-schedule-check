from decimal import Decimal
from typing import Callable, List, Optional

from .classify import classify
from .load import Lease
from .model import Finding, Row, fmt, pct, rnd
from .pv import liability_for
from .schedule import DayOne, amortization_periods, build, operating_cost

Add = Callable[[str, str, str], None]


def differs(lease: Lease, stated: Decimal, expected: Decimal) -> bool:
    unit = Decimal(1).scaleb(-lease.places)
    return abs(rnd(stated, lease.places) - rnd(expected, lease.places)) > unit * lease.tolerance


def compare(add: Add, check: str, lease: Lease, label: str, stated: Optional[Decimal], expected: Decimal) -> bool:
    """True when the stated number is missing or within the tolerance of the expected one."""
    if stated is None or not differs(lease, stated, expected):
        return True
    add(check, "error", "%s: stated %s but expected %s (tolerance %d)" % (
        label, fmt(stated, lease.places), fmt(expected, lease.places), lease.tolerance))
    return False


def check_classification(add: Add, lease: Lease, day: DayOne) -> str:
    if lease.standard == "ifrs16":
        add("classification", "info", "ifrs16: single model, not classified; every lease uses the finance pattern")
        return "finance"
    result = classify(lease, day.pv_all)
    for severity, text in result.notes:
        add("classification", severity, text)
    reason = "; ".join("criterion " + item for item in result.fired) or "no finance criterion met"
    if lease.stated_class is not None and lease.stated_class != result.label:
        add("classification", "error", "stated %s but expected %s: %s" % (lease.stated_class, result.label, reason))
    else:
        add("classification", "info", "expected %s lease: %s" % (result.label, reason))
    return result.label


def check_commencement(add: Add, lease: Lease, day: DayOne) -> None:
    p = lease.places
    add("commencement", "info", "periodic rate %s, timing %s: liability %s, ROU asset %s" % (
        fmt(day.rate, 8), lease.timing, fmt(day.liability, p), fmt(day.rou, p)))
    if not compare(add, "commencement", lease, "liability_0", lease.stated_liability, day.liability):
        other = "arrears" if lease.timing == "advance" else "advance"
        alt = liability_for(lease, day.rate, other)
        if lease.stated_liability is not None and not differs(lease, lease.stated_liability, alt):
            add("commencement", "warn", "advance-arrears-swap: stated liability_0 matches %s timing (%s)" % (other, fmt(alt, p)))
    compare(add, "commencement", lease, "rou_0", lease.stated_rou, day.rou)


def stated_by_n(lease: Lease, rows: List[Row]) -> List[Row]:
    return [r for r in rows if r.n in [s.n for s in lease.stated_rows]]


def check_operating(add: Add, lease: Lease, day: DayOne, rows: List[Row]) -> None:
    check, p = "operating-schedule", lease.places
    first = rows[0]
    add(check, "info", "lease cost %s a period; period 1 interest %s, liability %s, ROU asset %s" % (
        fmt(operating_cost(lease), p), fmt(first.interest or Decimal(0), p),
        fmt(first.liability_end or Decimal(0), p), fmt(first.rou_end or Decimal(0), p)))
    line = [(s, rows[s.n - 1]) for s in lease.stated_rows]
    straight = [(s, day.rou - day.rou * Decimal(s.n) / Decimal(lease.term)) for s in lease.stated_rows if s.rou_end is not None]
    all_line = bool(straight) and all(not differs(lease, s.rou_end or Decimal(0), v) for s, v in straight)
    wrong = any(differs(lease, s.rou_end or Decimal(0), rows[s.n - 1].rou_end or Decimal(0)) for s, _ in straight)
    flagged = all_line and wrong
    if flagged:
        add(check, "error", "operating-rou-straight-line: stated ROU asset falls by ROU_0 / term each period; "
            "an operating lease uses the plug, ROU_0 less (lease cost less interest)")
    for s, r in line:
        pre = "period %d " % s.n
        compare(add, check, lease, pre + "payment", s.payment, r.payment or Decimal(0))
        compare(add, check, lease, pre + "interest", s.interest, r.interest or Decimal(0))
        compare(add, check, lease, pre + "lease_cost", s.lease_cost, r.lease_cost or Decimal(0))
        compare(add, check, lease, pre + "liability_end", s.liability_end, r.liability_end or Decimal(0))
        if not flagged:
            compare(add, check, lease, pre + "rou_end", s.rou_end, r.rou_end or Decimal(0))


def check_finance(add: Add, lease: Lease, day: DayOne, rows: List[Row]) -> None:
    check, p = "finance-schedule", lease.places
    periods = amortization_periods(lease)
    first = rows[0]
    add(check, "info", "amortization %s a period over %d periods; period 1 interest %s, liability %s, ROU asset %s" % (
        fmt(first.amortization or Decimal(0), p), periods, fmt(first.interest or Decimal(0), p),
        fmt(first.liability_end or Decimal(0), p), fmt(first.rou_end or Decimal(0), p)))
    if (lease.transfers or lease.option_certain) and lease.life_remaining is None:
        add(check, "warn", "remaining economic life not given; amortizing over the term")
    for s in lease.stated_rows:
        r, pre = rows[s.n - 1], "period %d " % s.n
        compare(add, check, lease, pre + "payment", s.payment, r.payment or Decimal(0))
        compare(add, check, lease, pre + "interest", s.interest, r.interest or Decimal(0))
        compare(add, check, lease, pre + "amortization", s.amortization, r.amortization or Decimal(0))
        compare(add, check, lease, pre + "liability_end", s.liability_end, r.liability_end or Decimal(0))
        compare(add, check, lease, pre + "rou_end", s.rou_end, r.rou_end or Decimal(0))
    by_n = {s.n: s for s in lease.stated_rows}
    head, tail = by_n.get(1), by_n.get(lease.term)
    if lease.term > 1 and head and tail and None not in (head.interest, head.amortization, tail.interest, tail.amortization):
        expected_first = (rows[0].interest or Decimal(0)) + (rows[0].amortization or Decimal(0))
        expected_last = (rows[lease.term - 1].interest or Decimal(0)) + (rows[lease.term - 1].amortization or Decimal(0))
        total_first = (head.interest or Decimal(0)) + (head.amortization or Decimal(0))
        total_last = (tail.interest or Decimal(0)) + (tail.amortization or Decimal(0))
        if (
            rnd(expected_first, p) > rnd(expected_last, p)
            and total_first <= total_last
            and (differs(lease, total_first, expected_first) or differs(lease, total_last, expected_last))
        ):
            add(check, "warn", "front-loading missing: stated total expense in period 1 (%s) is not above period %d (%s)" % (
                fmt(total_first, p), lease.term, fmt(total_last, p)))


def audit(lease: Lease) -> List[Finding]:
    out: List[Finding] = []

    def add(check: str, severity: str, message: str) -> None:
        out.append(Finding(lease.path, check, severity, message))

    day = DayOne(lease)
    label = check_classification(add, lease, day)
    check_commencement(add, lease, day)
    rows = build(lease, day, label)
    if label == "operating":
        check_operating(add, lease, day, rows)
    else:
        check_finance(add, lease, day, rows)
    return out
