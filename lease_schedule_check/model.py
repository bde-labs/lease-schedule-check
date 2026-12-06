from decimal import ROUND_HALF_UP, Decimal, getcontext
from typing import Any, Dict, List, Optional

getcontext().prec = 28
MAX_BYTES = 1000000
DIGITS = "0123456789"
MAX_TEXT = 20


class InputError(Exception):
    """Bad input: the command line prints one stderr line and exits 2."""


class Finding:
    def __init__(self, file: str, check: str, severity: str, message: str) -> None:
        self.file = file
        self.check = check
        self.severity = severity
        self.message = message

    def line(self) -> str:
        return "%s: %s %s: %s" % (self.file, self.check, self.severity, self.message)

    def as_dict(self) -> Dict[str, str]:
        return {"file": self.file, "check": self.check, "severity": self.severity, "message": self.message}


def count(findings: List[Finding], severity: str) -> int:
    return len([f for f in findings if f.severity == severity])


def decimal_of(value: Any, what: str, signed: bool = False) -> Decimal:
    body = value[1:] if signed and isinstance(value, str) and value[:1] == "-" else value
    ok = isinstance(body, str) and 1 <= len(body) <= MAX_TEXT and body.count(".") <= 1 and body != "."
    if not ok or any(ch not in DIGITS + "." for ch in body):
        raise InputError("%s must be a decimal string such as 5000.25" % what)
    return Decimal(value)


def rnd(value: Decimal, places: int) -> Decimal:
    out = value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return out.copy_abs() if out == 0 else out


def fmt(value: Decimal, places: int) -> str:
    return str(rnd(value, places))


def pct(ratio: Decimal) -> str:
    return fmt(ratio * 100, 2) + "%"


class Row:
    """One period of a schedule (computed or stated); None means not stated."""

    def __init__(self, n: int) -> None:
        self.n = n
        self.interest: Optional[Decimal] = None
        self.payment: Optional[Decimal] = None
        self.liability_end: Optional[Decimal] = None
        self.lease_cost: Optional[Decimal] = None
        self.amortization: Optional[Decimal] = None
        self.rou_end: Optional[Decimal] = None
