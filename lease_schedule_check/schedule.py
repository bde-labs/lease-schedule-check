from decimal import Decimal
from typing import List

from .load import Lease
from .model import Row
from .pv import liability_for, periodic_rate, present_value


class DayOne:
    def __init__(self, lease: Lease) -> None:
        self.rate = periodic_rate(lease)
        tail = lease.option_price + lease.rvg
        self.pv_all = present_value(lease.payments, self.rate, lease.timing, tail)
        self.liability = liability_for(lease, self.rate, lease.timing)
        first = lease.payments[0] if lease.timing == "advance" else Decimal(0)
        self.rou = self.liability + lease.prepaid + first - lease.incentives + lease.idc


def amortization_periods(lease: Lease) -> int:
    if (lease.transfers or lease.option_certain) and lease.life_remaining is not None:
        return max(1, lease.life_remaining)
    return lease.term


def operating_cost(lease: Lease) -> Decimal:
    tail = lease.option_price + lease.rvg
    return (sum(lease.payments) + tail + lease.prepaid - lease.incentives + lease.idc) / Decimal(lease.term)


def build(lease: Lease, day: DayOne, kind: str) -> List[Row]:
    """Rows for period 1..term. In advance timing the period payment is due at the start of the
    period, so interest accrues on the liability after it, and the period 1 payment was paid at
    commencement and is already outside the day-one liability. Any end-of-term purchase option
    or probable residual guarantee is settled at the end of the final period."""
    rows: List[Row] = []
    liability, rou = day.liability, day.rou
    cost = operating_cost(lease)
    periods = amortization_periods(lease)
    step = day.rou / Decimal(periods)
    tail = lease.option_price + lease.rvg
    for n in range(1, lease.term + 1):
        pay = lease.payments[n - 1]
        end_pay = tail if n == lease.term else Decimal(0)
        net = liability - pay if (lease.timing == "advance" and n > 1) else liability
        interest = net * day.rate
        liability = net + interest - (pay if lease.timing == "arrears" else Decimal(0)) - end_pay
        row = Row(n)
        row.payment, row.interest, row.liability_end = pay + end_pay, interest, liability
        if kind == "operating":
            row.lease_cost = cost
            rou = rou - (cost - interest)
        else:
            row.amortization = step if n <= periods else Decimal(0)
            rou = day.rou - step * Decimal(min(n, periods))
        row.rou_end = rou
        rows.append(row)
    return rows
