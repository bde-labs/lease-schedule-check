import contextlib
import copy
import io
import os
import unittest
from decimal import Decimal
from typing import Any, Dict, List, Tuple

from lease_schedule_check.checks import audit
from lease_schedule_check.cli import main
from lease_schedule_check.load import parse_lease
from lease_schedule_check.model import Finding, InputError, fmt, rnd
from lease_schedule_check.schedule import DayOne, amortization_periods, build

SAMPLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "samples")


def base() -> Dict[str, Any]:
    """FASB Example 3 Case A restated: ten payments of 50,000 in advance at 5.87 percent."""
    return {"standard": "asc842", "commencement": "2026-01-01", "term_periods": 10, "periods_per_year": 1,
            "timing": "advance", "payments": ["50000"] * 10, "discount_rate_annual": "0.0587",
            "initial_direct_costs": "15000", "prepaid_at_commencement": "0", "incentives_received": "0",
            "residual_guarantee_probable": "0", "purchase_option": None, "transfers_ownership": False,
            "specialized_no_alt_use": False, "fair_value": "600000", "economic_life_total_periods": 20,
            "economic_life_remaining_periods": 20}


def example4() -> Dict[str, Any]:
    """FASB Example 4 restated: ten payments in arrears from 10,000 rising 5 percent, rate 6 percent."""
    out = base()
    pay = ["10000", "10500", "11025", "11576.25", "12155.0625", "12762.815625", "13400.95640625",
           "14071.0042265625", "14774.554437890625", "15513.28215978515625"]
    out.update(timing="arrears", payments=pay, discount_rate_annual="0.06", initial_direct_costs="5000",
               incentives_received="10000", fair_value=None, economic_life_total_periods=None,
               economic_life_remaining_periods=None)
    return out


def run(obj: Dict[str, Any]) -> List[Finding]:
    return audit(parse_lease("t.json", obj))


def texts(findings: List[Finding]) -> List[str]:
    return [f.line() for f in findings]


def has(findings: List[Finding], severity: str, part: str) -> bool:
    return any(f.severity == severity and part in f.message for f in findings)


def cents(value: Any) -> str:
    return fmt(value, 2)


def cli(args: List[str]) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(args)
    return code, out.getvalue(), err.getvalue()


class LeaseScheduleTests(unittest.TestCase):
    def test_fasb_example3_case_a(self) -> None:
        lease = parse_lease("t.json", base())
        day = DayOne(lease)
        self.assertEqual(fmt(day.liability, 0), "342017")
        self.assertEqual(fmt(day.rou, 0), "407017")
        fin = build(lease, day, "finance")[0]
        self.assertEqual(cents(fin.interest), "20076.40")
        self.assertEqual(cents(fin.amortization), "40701.71")
        self.assertEqual(cents(fin.rou_end), "366315.39")
        op = build(lease, day, "operating")[0]
        self.assertEqual(cents(op.lease_cost), "51500.00")
        self.assertEqual(cents(op.liability_end), "362093.50")
        self.assertEqual(cents(op.rou_end), "375593.50")
        obj = base()
        obj["stated"] = {"classification": "operating", "liability_0": "342017", "rou_0": "407017", "periods": [
            {"n": 1, "interest": "20076", "payment": "50000", "liability_end": "362094", "lease_cost": "51500",
             "amortization": None, "rou_end": "375594"}]}
        self.assertFalse(has(run(obj), "error", ""))

    def test_fasb_example4_operating(self) -> None:
        lease = parse_lease("t.json", example4())
        day = DayOne(lease)
        self.assertEqual(cents(day.liability), "90433.75")
        self.assertEqual(cents(day.rou), "85433.75")
        row = build(lease, day, "operating")[0]
        self.assertEqual(cents(row.lease_cost), "12077.89")
        self.assertEqual(cents(row.liability_end), "85859.77")
        self.assertEqual(cents(row.rou_end), "78781.88")
        self.assertTrue(has(run(example4()), "info", "expected operating lease"))

    def test_fasb_rounding_within_tolerance(self) -> None:
        obj = base()
        obj["stated"] = {"classification": None, "liability_0": None, "rou_0": None, "periods": [
            {"n": 1, "interest": None, "payment": None, "liability_end": "362093", "lease_cost": None,
             "amortization": None, "rou_end": None}]}
        self.assertEqual(rnd(Decimal("362093.5"), 0), Decimal("362094"))
        self.assertFalse(has(run(obj), "error", ""))
        obj["tolerance"] = 0
        self.assertTrue(has(run(obj), "error", "period 1 liability_end: stated 362093 but expected 362094"))

    def test_advance_arrears_swap_flagged(self) -> None:
        obj = base()
        obj["stated"] = {"classification": None, "liability_0": "370282", "rou_0": None, "periods": []}
        found = run(obj)
        self.assertTrue(has(found, "error", "liability_0: stated 370282 but expected 342017"))
        self.assertTrue(has(found, "warn", "advance-arrears-swap"))

    def test_criterion_d_uses_pv_not_nominal(self) -> None:
        obj = base()
        obj["fair_value"] = "500000"
        found = run(obj)
        self.assertTrue(has(found, "info", "expected operating lease"))
        obj["fair_value"] = "400000"
        self.assertTrue(has(run(obj), "info", "criterion d PV 392017 is 98.00% of fair value 400000"))

    def test_criterion_c_near_end_carve_out(self) -> None:
        obj = base()
        obj["economic_life_remaining_periods"] = 4
        found = run(obj)
        self.assertTrue(has(found, "warn", "criterion c not used"))
        self.assertTrue(has(found, "info", "expected operating lease"))
        obj["economic_life_remaining_periods"] = 12
        self.assertTrue(has(run(obj), "info", "criterion c term 10 of remaining life 12 is 83.33%"))

    def test_fair_value_unknown_skips_d(self) -> None:
        obj = base()
        obj["fair_value"] = None
        found = run(obj)
        self.assertTrue(has(found, "info", "criterion d skipped"))
        self.assertTrue(has(found, "info", "expected operating lease"))

    def test_operating_rou_straight_line_flagged(self) -> None:
        obj = base()
        obj["stated"] = {"classification": None, "liability_0": None, "rou_0": None, "periods": [
            {"n": 1, "interest": None, "payment": None, "liability_end": None, "lease_cost": None,
             "amortization": None, "rou_end": "366315"},
            {"n": 2, "interest": None, "payment": None, "liability_end": None, "lease_cost": None,
             "amortization": None, "rou_end": "325614"}]}
        found = run(obj)
        self.assertTrue(has(found, "error", "operating-rou-straight-line"))
        self.assertFalse(has(found, "error", "rou_end: stated"))

    def test_finance_amortization_to_useful_life_when_option_certain(self) -> None:
        obj = base()
        obj["purchase_option"] = {"price": "10000", "reasonably_certain": True}
        lease = parse_lease("t.json", obj)
        day = DayOne(lease)
        self.assertEqual(amortization_periods(lease), 20)
        rows = build(lease, day, "finance")
        self.assertEqual(rows[0].amortization, day.rou / Decimal(20))
        self.assertAlmostEqual(float(rows[-1].liability_end or 0), 0.0, places=6)
        self.assertEqual(rows[-1].payment, Decimal("60000"))
        self.assertTrue(has(run(obj), "info", "expected finance lease: criterion b"))
        self.assertEqual(amortization_periods(parse_lease("t.json", base())), 10)

    def test_end_of_term_option_and_rvg_settlement(self) -> None:
        # Zero-rate arrears finance lease with reasonably certain purchase option settles to zero.
        fin = base()
        fin.update({
            "term_periods": 2,
            "timing": "arrears",
            "payments": ["100", "100"],
            "discount_rate_annual": "0",
            "initial_direct_costs": "0",
            "prepaid_at_commencement": "0",
            "incentives_received": "0",
            "purchase_option": {"price": "20", "reasonably_certain": True},
            "fair_value": None,
            "economic_life_total_periods": None,
            "economic_life_remaining_periods": None,
            "stated": {
                "classification": "finance",
                "liability_0": "220",
                "rou_0": "220",
                "periods": [
                    {"n": 1, "payment": "100", "interest": "0", "liability_end": "120", "lease_cost": None, "amortization": "110", "rou_end": "110"},
                    {"n": 2, "payment": "120", "interest": "0", "liability_end": "0", "lease_cost": None, "amortization": "110", "rou_end": "0"},
                ],
            },
        })
        self.assertEqual([f for f in run(fin) if f.severity == "error"], [])

        # Zero-rate arrears operating lease with probable residual guarantee includes RVG in cost and settles both balances to zero.
        op = base()
        op.update({
            "term_periods": 2,
            "timing": "arrears",
            "payments": ["100", "100"],
            "discount_rate_annual": "0",
            "initial_direct_costs": "0",
            "prepaid_at_commencement": "0",
            "incentives_received": "0",
            "residual_guarantee_probable": "20",
            "fair_value": None,
            "economic_life_total_periods": None,
            "economic_life_remaining_periods": None,
            "stated": {
                "classification": "operating",
                "liability_0": "220",
                "rou_0": "220",
                "periods": [
                    {"n": 1, "payment": "100", "interest": "0", "liability_end": "120", "lease_cost": "110", "amortization": None, "rou_end": "110"},
                    {"n": 2, "payment": "120", "interest": "0", "liability_end": "0", "lease_cost": "110", "amortization": None, "rou_end": "0"},
                ],
            },
        })
        self.assertEqual([f for f in run(op) if f.severity == "error"], [])

        # Positive-rate advance operating lease with probable RVG accrues final-period interest before settling RVG at end of term.
        adv = base()
        adv.update({
            "term_periods": 2,
            "timing": "advance",
            "payments": ["100", "100"],
            "discount_rate_annual": "0.10",
            "initial_direct_costs": "0",
            "prepaid_at_commencement": "0",
            "incentives_received": "0",
            "residual_guarantee_probable": "20",
            "fair_value": None,
            "economic_life_total_periods": None,
            "economic_life_remaining_periods": None,
            "precision": "cents",
            "tolerance": 0,
        })
        adv_lease = parse_lease("t.json", adv)
        adv_day = DayOne(adv_lease)
        adv_rows = build(adv_lease, adv_day, "operating")
        self.assertEqual(adv_rows[0].payment, Decimal("100"))
        self.assertEqual(adv_rows[1].payment, Decimal("120"))
        self.assertAlmostEqual(float(adv_rows[1].interest or 0), float(Decimal("20") / Decimal("1.10") * Decimal("0.10")), places=6)
        self.assertAlmostEqual(float(adv_rows[1].liability_end or 0), 0.0, places=6)
        self.assertAlmostEqual(float(adv_rows[1].rou_end or 0), 0.0, places=6)
        self.assertEqual(adv_rows[0].lease_cost, Decimal("110"))
        self.assertEqual(adv_rows[1].lease_cost, Decimal("110"))

    def test_ifrs16_single_model(self) -> None:
        obj = base()
        obj["standard"] = "ifrs16"
        found = run(obj)
        self.assertTrue(has(found, "info", "ifrs16: single model, not classified"))
        self.assertEqual([f.check for f in found if f.check.endswith("-schedule")], ["finance-schedule"])

    def test_finance_front_loading_respects_expected_expense_pattern(self) -> None:
        # Back-loaded 2-period arrears finance lease: expected expenses are 495.87 then 504.13 (increasing).
        backloaded = base()
        backloaded.update({
            "standard": "ifrs16",
            "term_periods": 2,
            "timing": "arrears",
            "payments": ["0", "1000"],
            "discount_rate_annual": "0.10",
            "initial_direct_costs": "0",
            "prepaid_at_commencement": "0",
            "incentives_received": "0",
            "residual_guarantee_probable": "0",
            "fair_value": None,
            "economic_life_total_periods": None,
            "economic_life_remaining_periods": None,
            "precision": "cents",
            "tolerance": 1,
            "stated": {
                "classification": None,
                "liability_0": "826.45",
                "rou_0": "826.45",
                "periods": [
                    {"n": 1, "payment": "0.00", "interest": "82.64", "liability_end": "909.09", "lease_cost": None, "amortization": "413.22", "rou_end": "413.22"},
                    {"n": 2, "payment": "1000.00", "interest": "90.91", "liability_end": "0.00", "lease_cost": None, "amortization": "413.22", "rou_end": "0.00"},
                ],
            },
        })
        found = run(backloaded)
        self.assertEqual([f for f in found if f.severity in ("error", "warn")], [])

        # Zero-rate finance lease has flat expected expense and must not warn about missing front-loading.
        zero_rate = copy.deepcopy(backloaded)
        zero_rate.update({
            "payments": ["500", "500"],
            "discount_rate_annual": "0",
            "stated": {
                "classification": None,
                "liability_0": "1000.00",
                "rou_0": "1000.00",
                "periods": [
                    {"n": 1, "payment": "500.00", "interest": "0.00", "liability_end": "500.00", "lease_cost": None, "amortization": "500.00", "rou_end": "500.00"},
                    {"n": 2, "payment": "500.00", "interest": "0.00", "liability_end": "0.00", "lease_cost": None, "amortization": "500.00", "rou_end": "0.00"},
                ],
            },
        })
        self.assertEqual([f for f in run(zero_rate) if f.severity in ("error", "warn")], [])

        # Negative-rate finance lease has increasing expected expense and must not warn.
        neg_rate = copy.deepcopy(backloaded)
        neg_rate.update({
            "payments": ["500", "500"],
            "discount_rate_annual": "-0.10",
            "stated": None,
        })
        neg_lease = parse_lease("t.json", neg_rate)
        neg_day = DayOne(neg_lease)
        neg_rows = build(neg_lease, neg_day, "finance")
        neg_rate["stated"] = {
            "classification": None,
            "liability_0": "%.2f" % neg_day.liability,
            "rou_0": "%.2f" % neg_day.rou,
            "periods": [
                {
                    "n": r.n,
                    "payment": "%.2f" % (r.payment or Decimal(0)),
                    "interest": "%.2f" % (r.interest or Decimal(0)),
                    "liability_end": "%.2f" % (r.liability_end or Decimal(0)),
                    "lease_cost": None,
                    "amortization": "%.2f" % (r.amortization or Decimal(0)),
                    "rou_end": "%.2f" % (r.rou_end or Decimal(0)),
                }
                for r in neg_rows
            ],
        }
        self.assertEqual([f for f in run(neg_rate) if f.severity in ("error", "warn")], [])

    def test_bad_input_exit_2(self) -> None:
        for field, value in (("discount_rate_annual", "-1"), ("economic_life_remaining_periods", 21),
                             ("payments", ["50000"] * 9), ("initial_direct_costs", "-5"), ("timing", "monthly")):
            obj = base()
            obj[field] = value
            with self.assertRaises(InputError):
                parse_lease("t.json", obj)
        code, out, err = cli([os.path.join(SAMPLES, "bad_input.json")])
        self.assertEqual((code, out), (2, ""))
        self.assertIn("payments must be a list with exactly term_periods entries", err)
        code, out, err = cli(["--bogus"])
        self.assertEqual((code, out, err), (2, "", "error: expected [--json] FILE..." + chr(10)))
        self.assertEqual(cli([])[0], 2)
        self.assertEqual(cli([os.path.join(SAMPLES, "missing.json")])[0], 2)

    def test_cli_clean_sample_exit_0(self) -> None:
        names = ["ok_operating.json", "ok_finance.json", "ok_example4.json"]
        code, out, err = cli([os.path.join(SAMPLES, n) for n in names])
        self.assertEqual((code, err), (0, ""))
        self.assertIn("files: 3, errors: 0, warnings: 0", out)

    def test_cli_bad_sample_exit_1(self) -> None:
        code, out, err = cli([os.path.join(SAMPLES, "bad.json"), os.path.join(SAMPLES, "bad_operating.json")])
        self.assertEqual((code, err), (1, ""))
        self.assertIn("advance-arrears-swap", out)
        self.assertIn("front-loading missing", out)
        self.assertIn("operating-rou-straight-line", out)
        self.assertIn("files: 2, errors: 6, warnings: 2", out)


if __name__ == "__main__":
    unittest.main()
