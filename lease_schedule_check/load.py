import json
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

from .model import DIGITS, MAX_BYTES, InputError, Row, decimal_of

REQUIRED = ("standard", "commencement", "term_periods", "periods_per_year", "timing", "payments",
            "discount_rate_annual", "initial_direct_costs", "prepaid_at_commencement",
            "incentives_received", "residual_guarantee_probable", "purchase_option",
            "transfers_ownership", "specialized_no_alt_use", "fair_value",
            "economic_life_total_periods", "economic_life_remaining_periods")
OPTIONAL = ("policy", "precision", "tolerance", "stated")
STATED_KEYS = ("classification", "liability_0", "rou_0", "periods")
ROW_KEYS = ("n", "interest", "payment", "liability_end", "lease_cost", "amortization", "rou_end")
POLICY_KEYS = ("major_part", "near_end", "substantially_all")
DEFAULT_POLICY = {"major_part": "0.75", "near_end": "0.25", "substantially_all": "0.90"}


class Lease:
    def __init__(self, path: str) -> None:
        self.path = path
        self.standard = "asc842"
        self.commencement = ""
        self.term = 1
        self.ppy = 1
        self.timing = "arrears"
        self.payments: List[Decimal] = []
        self.rate = Decimal(0)
        self.idc = Decimal(0)
        self.prepaid = Decimal(0)
        self.incentives = Decimal(0)
        self.rvg = Decimal(0)
        self.option_price = Decimal(0)
        self.option_certain = False
        self.transfers = False
        self.specialized = False
        self.fair_value: Optional[Decimal] = None
        self.life_total: Optional[int] = None
        self.life_remaining: Optional[int] = None
        self.major = Decimal("0.75")
        self.near_end = Decimal("0.25")
        self.substantially_all = Decimal("0.90")
        self.places = 0
        self.tolerance = 1
        self.has_stated = False
        self.stated_class: Optional[str] = None
        self.stated_liability: Optional[Decimal] = None
        self.stated_rou: Optional[Decimal] = None
        self.stated_rows: List[Row] = []


def fail(path: str, reason: str) -> InputError:
    return InputError("%s: %s" % (path, reason))


def check_keys(path: str, obj: Any, required: Any, optional: Any, what: str) -> Dict[str, Any]:
    if not isinstance(obj, dict):
        raise fail(path, "%s must be an object" % what)
    for key in required:
        if key not in obj:
            raise fail(path, "%s is missing key %s" % (what, key))
    for key in obj:
        if key not in required and key not in optional:
            raise fail(path, "%s has unknown key %s" % (what, key))
    return obj


def whole(path: str, value: Any, what: str, low: int, high: int) -> int:
    if type(value) is not int or value < low or value > high:
        raise fail(path, "%s must be an integer from %d to %d" % (what, low, high))
    return value


def flag(path: str, value: Any, what: str) -> bool:
    if type(value) is not bool:
        raise fail(path, "%s must be true or false" % what)
    return value


def money(path: str, value: Any, what: str) -> Decimal:
    try:
        return decimal_of(value, what)
    except InputError as err:
        raise fail(path, str(err))


def signed(path: str, value: Any, what: str) -> Optional[Decimal]:
    if value is None:
        return None
    try:
        return decimal_of(value, what, True)
    except InputError as err:
        raise fail(path, str(err))


def parse_date(path: str, text: Any) -> str:
    ok = isinstance(text, str) and len(text) == 10 and text[4] == "-" and text[7] == "-"
    if ok and all(ch in DIGITS for ch in text[:4] + text[5:7] + text[8:]):
        try:
            date(int(text[:4]), int(text[5:7]), int(text[8:]))
            return text
        except ValueError:
            pass
    raise fail(path, "commencement must be a valid date YYYY-MM-DD")


def parse_stated(path: str, lease: Lease, raw: Any) -> None:
    stated = check_keys(path, raw, STATED_KEYS, (), "stated")
    lease.has_stated = True
    cls = stated["classification"]
    if cls not in (None, "finance", "operating"):
        raise fail(path, "stated classification must be finance, operating or null")
    lease.stated_class = cls
    lease.stated_liability = signed(path, stated["liability_0"], "stated liability_0")
    lease.stated_rou = signed(path, stated["rou_0"], "stated rou_0")
    rows = stated["periods"]
    if not isinstance(rows, list) or len(rows) > lease.term:
        raise fail(path, "stated periods must be a list of at most term_periods rows")
    seen: List[int] = []
    for raw_row in rows:
        data = check_keys(path, raw_row, ROW_KEYS, (), "a stated period")
        row = Row(whole(path, data["n"], "stated period n", 1, lease.term))
        if row.n in seen:
            raise fail(path, "stated period %d appears twice" % row.n)
        seen.append(row.n)
        row.interest = signed(path, data["interest"], "stated interest")
        row.payment = signed(path, data["payment"], "stated payment")
        row.liability_end = signed(path, data["liability_end"], "stated liability_end")
        row.lease_cost = signed(path, data["lease_cost"], "stated lease_cost")
        row.amortization = signed(path, data["amortization"], "stated amortization")
        row.rou_end = signed(path, data["rou_end"], "stated rou_end")
        lease.stated_rows.append(row)
    lease.stated_rows.sort(key=lambda r: r.n)


def parse_lease(path: str, obj: Any) -> Lease:
    data = check_keys(path, obj, REQUIRED, OPTIONAL, "the file")
    lease = Lease(path)
    if data["standard"] not in ("asc842", "ifrs16"):
        raise fail(path, "standard must be asc842 or ifrs16")
    lease.standard = data["standard"]
    lease.commencement = parse_date(path, data["commencement"])
    lease.term = whole(path, data["term_periods"], "term_periods", 1, 600)
    if data["periods_per_year"] not in (1, 4, 12) or type(data["periods_per_year"]) is not int:
        raise fail(path, "periods_per_year must be 1, 4 or 12")
    lease.ppy = data["periods_per_year"]
    if data["timing"] not in ("advance", "arrears"):
        raise fail(path, "timing must be advance or arrears")
    lease.timing = data["timing"]
    pay = data["payments"]
    if not isinstance(pay, list) or len(pay) != lease.term:
        raise fail(path, "payments must be a list with exactly term_periods entries")
    lease.payments = [money(path, p, "a payment") for p in pay]
    rate = signed(path, data["discount_rate_annual"], "discount_rate_annual")
    if rate is None or rate <= Decimal(-1):
        raise fail(path, "discount_rate_annual must be above -1 (minus 100 percent)")
    lease.rate = rate
    lease.idc = money(path, data["initial_direct_costs"], "initial_direct_costs")
    lease.prepaid = money(path, data["prepaid_at_commencement"], "prepaid_at_commencement")
    lease.incentives = money(path, data["incentives_received"], "incentives_received")
    lease.rvg = money(path, data["residual_guarantee_probable"], "residual_guarantee_probable")
    option = data["purchase_option"]
    if option is not None:
        opt = check_keys(path, option, ("price", "reasonably_certain"), (), "purchase_option")
        price = money(path, opt["price"], "purchase_option price")
        lease.option_certain = flag(path, opt["reasonably_certain"], "reasonably_certain")
        lease.option_price = price if lease.option_certain else Decimal(0)
    lease.transfers = flag(path, data["transfers_ownership"], "transfers_ownership")
    lease.specialized = flag(path, data["specialized_no_alt_use"], "specialized_no_alt_use")
    if data["fair_value"] is not None:
        lease.fair_value = money(path, data["fair_value"], "fair_value")
        if lease.fair_value <= 0:
            raise fail(path, "fair_value must be above zero")
    total, remaining = data["economic_life_total_periods"], data["economic_life_remaining_periods"]
    if (total is None) != (remaining is None):
        raise fail(path, "economic life needs both total and remaining periods, or neither")
    if total is not None:
        lease.life_total = whole(path, total, "economic_life_total_periods", 1, 100000)
        lease.life_remaining = whole(path, remaining, "economic_life_remaining_periods", 0, 100000)
        if lease.life_remaining > lease.life_total:
            raise fail(path, "economic_life_remaining_periods is above economic_life_total_periods")
    policy = data.get("policy")
    if policy is None:
        policy = DEFAULT_POLICY
    policy = check_keys(path, policy, POLICY_KEYS, (), "policy")
    values = []
    for key in POLICY_KEYS:
        value = money(path, policy[key], "policy " + key)
        if value <= 0 or value > 1:
            raise fail(path, "policy %s must be above 0 and at most 1" % key)
        values.append(value)
    lease.major, lease.near_end, lease.substantially_all = values
    precision = data.get("precision", "dollars")
    if precision not in ("dollars", "cents"):
        raise fail(path, "precision must be dollars or cents")
    lease.places = 2 if precision == "cents" else 0
    lease.tolerance = whole(path, data.get("tolerance", 1), "tolerance", 0, 1000)
    if data.get("stated") is not None:
        parse_stated(path, lease, data["stated"])
    return lease


def load_lease(path: str) -> Lease:
    try:
        with open(path, "rb") as handle:
            raw = handle.read(MAX_BYTES + 1)
    except OSError:
        raise fail(path, "cannot read file")
    if len(raw) > MAX_BYTES:
        raise fail(path, "larger than %d bytes" % MAX_BYTES)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise fail(path, "not valid UTF-8")
    try:
        obj = json.loads(text)
    except (ValueError, RecursionError):
        raise fail(path, "invalid JSON")
    return parse_lease(path, obj)
