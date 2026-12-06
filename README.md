# lease-schedule-check

Recheck a lessee lease schedule against ASC 842 classification and payment math.

[![Checks](https://github.com/bde-labs/lease-schedule-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/lease-schedule-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing. Pass a file on your machine.
uvx --from git+https://github.com/bde-labs/lease-schedule-check lease-schedule-check path/to/lease.json

# Or install as a CLI command, then pass a local file
pipx install git+https://github.com/bde-labs/lease-schedule-check
lease-schedule-check path/to/lease.json

# Or clone the repository and run the module
git clone https://github.com/bde-labs/lease-schedule-check.git && cd lease-schedule-check
python3 -B -m lease_schedule_check samples/ok_operating.json
```

A clean run of `samples/ok_operating.json` ends with:

```
samples/ok_operating.json: classification info: expected operating lease: no finance criterion met
samples/ok_operating.json: commencement info: periodic rate 0.05870000, timing advance: liability 342017, ROU asset 407017
samples/ok_operating.json: operating-schedule info: lease cost 51500 a period; period 1 interest 20076, liability 362094, ROU asset 375594
files: 1, errors: 0, warnings: 0
```

An offline recheck of a made-up lessee lease and the numbers a spreadsheet or lease system says are right. It restates the lessee rules of FASB ASC 842 (as issued in ASU 2016-02) and an optional IFRS 16 mode. It is a teaching and regression aid on made-up data. It is not accounting, audit or legal advice; the current Codification and the company's own policy control. No real leases, tenants or landlords.

Sources restated (paragraph numbers only, nothing vendored): ASC 842-10-25-2 and 25-3 (classification), 842-10-30-5, 842-20-30-1 to 30-5 (day one), 842-20-25-5 to 25-8 and 842-20-35-1 to 35-10 (schedules), and Examples 3 and 4 at 842-20-55-22 to 55-45 (numbers restated in the tests). IFRS 16 is modelled only as a single finance-style pattern.

## Run

    python3 -B -m lease_schedule_check [--json] FILE...
    bash check

Exit 0 when no finding is an error, 1 when any is, 2 for bad input or usage. The input is a JSON object (see the samples folder): standard, commencement, term_periods, periods_per_year (1, 4 or 12), timing (advance or arrears), payments, discount_rate_annual, initial_direct_costs, prepaid_at_commencement, incentives_received, residual_guarantee_probable, purchase_option, transfers_ownership, specialized_no_alt_use, fair_value, the two economic life counts, optional policy, precision (dollars or cents), tolerance and stated. Money and rates are decimal strings. A stated value of null means not stated.

## Checks

1. classification: the five finance-lease tests (ownership, certain purchase option, major part of remaining life with the end-of-life carve-out, PV of payments against fair value, specialized asset). The thresholds default to 75, 25 and 90 percent and can be set in policy.
2. commencement: the lease liability is the PV of payments not yet paid at the periodic rate (1 + annual) ** (1 / periods per year) - 1; ROU asset = liability + prepaid and any advance first payment - incentives + initial direct costs. A stated liability that equals the other timing is flagged.
3. operating-schedule: one straight-line cost a period; the ROU asset is the plug (lease cost less interest). A ROU asset that falls straight-line is an error.
4. finance-schedule: interest on the liability, straight-line amortization (over the remaining economic life when ownership transfers or the option is certain), front-loading warning. IFRS 16 mode uses this for every lease.
5. check: runs the unit tests and the samples offline.

Stated numbers are rounded half up to dollars (or cents) and may differ by the tolerance (default 1 unit), because published examples add rounded parts.

Out of scope: lessor accounting, sale-leaseback, modifications, impairment, variable payments, journal entries, disclosures.

## Contributing

Bug reports and sanitized fixtures are welcome. Open an [issue](https://github.com/bde-labs/lease-schedule-check/issues) or start a [discussion](https://github.com/bde-labs/lease-schedule-check/discussions). Run `bash check` from the repository root to verify all tests offline.
