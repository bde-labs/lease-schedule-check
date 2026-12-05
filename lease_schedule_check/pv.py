from decimal import Decimal
from typing import List

from .load import Lease


def periodic_rate(lease: Lease) -> Decimal:
    """(1 + annual) ** (1 / periods per year) - 1; the annual rate itself for yearly periods."""
    if lease.ppy == 1:
        return lease.rate
    return (Decimal(1) + lease.rate) ** (Decimal(1) / Decimal(lease.ppy)) - Decimal(1)


def present_value(payments: List[Decimal], rate: Decimal, timing: str, tail: Decimal) -> Decimal:
    """PV at commencement of every payment plus an amount due at the end of the term."""
    v = Decimal(1) / (Decimal(1) + rate)
    factor = Decimal(1) if timing == "advance" else v
    total = Decimal(0)
    for amount in payments:
        total += amount * factor
        factor *= v
    end = Decimal(1)
    for _ in payments:
        end *= v
    return total + tail * end


def liability_for(lease: Lease, rate: Decimal, timing: str) -> Decimal:
    """Payments not yet paid at commencement: an advance first payment is already paid."""
    tail = lease.option_price + lease.rvg
    full = present_value(lease.payments, rate, timing, tail)
    return full - lease.payments[0] if timing == "advance" else full
