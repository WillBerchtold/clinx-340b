"""Tie-out rules for Indiana's statewide report (Indiana Department of Health).

Indiana's hospitals in the 340B program report to the Department of Health and their
filings are confidential. The department publishes one report that adds them together
and names none of them. The whole report is one record: every printed cell of its nine
tables and every statewide figure in the sentences of its findings is a row.

Rules marked ``form`` are ones a table's own layout states: a total row beside the rows
above it, and a Total column beside the payer columns before it. Rules marked
``comparison`` are ones the report does not state: a figure printed in one table beside
the same figure in another, a figure in a sentence beside the table total of the same
name, and the number of reports in Table 1.5 beside the number whose amounts its total
row holds. A difference is recorded and shown; the published figures are never changed.

The record is a statewide total, so it has no measures: those compare covered entities.
"""

from __future__ import annotations

from decimal import Decimal

from filings340b.forms import (
    IN_CLAIMS,
    IN_DESIGNATION,
    IN_FINANCIAL,
    IN_OWNERSHIP,
    IN_PAYERS,
    IN_PAYMENTS,
    IN_STATEWIDE,
    IN_STATEWIDE_SCHEDULE,
    IN_TABLE7,
    IN_TABLES,
    IN_TOTAL,
)
from filings340b.model import Basis, Check, Filing

# The figures of the record: (schedule, line) to the amount, when the cell holds one.
type Amounts = dict[tuple[str, str], Decimal | None]

# What the report calls each table.
TABLE_NAMES = {schedule: schedule.replace("table_", "Table ", 1) for schedule, *_ in IN_TABLES}
TABLE_NAMES |= {"table_1_5": "Table 1.5", "table_7_5": "Table 7.5"}

# The statewide sentence -> the table total it repeats: (line, schedule, line of that table).
_SENTENCES: tuple[tuple[str, str, str], ...] = (
    ("acquisition_cost", "table_1", "total_acquisition_cost"),
    ("payments_all_payers", "table_3", "total_payments_all_payers"),
    ("management_fees", "table_1", "total_management_fees"),
    ("other_admin", "table_1", "total_other_admin"),
    ("prescriptions", "table_1", "total_prescriptions"),
    ("operating_costs", "table_1", "total_operating_costs"),
    ("claims_all_payers", "table_5", "total_claims_all_payers"),
    *((f"payments_{key}", "table_3", f"total_payments_{key}") for key, _ in IN_PAYERS),
    *((f"claims_{key}", "table_5", f"total_claims_{key}") for key, _ in IN_PAYERS),
    ("sliding_fee_patients", "table_7", "total_sliding_fee_patients"),
    ("charity_care_costs", "table_7", "total_charity_care_costs"),
)


def _added(figures: list[Decimal | None]) -> Decimal | None:
    """Add figures, or return nothing when one of them is not printed."""
    if not figures or any(figure is None for figure in figures):
        return None
    return sum((figure for figure in figures if figure is not None), Decimal(0))


def _sums(filing: Filing, amount: Amounts) -> list[Check]:
    """Compare each table's total row and Total column with the cells they stand for."""
    fid = filing.meta.filing_id
    out = [
        Check(
            fid,
            f"{schedule}.{figure}.rows=total",
            Basis.FORM,
            f"The {heading} rows of {TABLE_NAMES[schedule]} added together beside its last row",
            _added([amount.get((schedule, f"{key}_{figure}")) for key, _ in rows[:-1]]),
            amount.get((schedule, f"{IN_TOTAL}_{figure}")),
            unit=unit,
        )
        for schedule, rows, columns, _ in IN_TABLES
        for figure, heading, unit in columns
    ]
    out += [
        Check(
            fid,
            f"{schedule}.{key}.payers=total",
            Basis.FORM,
            f"The four payer columns of {TABLE_NAMES[schedule]} added together beside its Total "
            f"column, for {label}",
            _added([amount.get((schedule, f"{key}_{figure}")) for figure, _, _ in columns[1:-1]]),
            amount.get((schedule, f"{key}_{columns[-1][0]}")),
            unit=columns[-1][2],
        )
        for schedule, rows, columns, _ in IN_TABLES
        if columns in (IN_PAYMENTS, IN_CLAIMS)
        for key, label in rows
    ]
    return out


def _pairs() -> list[tuple[str, str, str, str, str, str]]:
    """List the figures the report prints twice: (schedule, line, schedule, line, text, unit)."""
    pairs = [
        (
            schedule,
            f"{key}_{figure}",
            first,
            f"{key}_{figure}",
            f"{heading} for {label} in {TABLE_NAMES[schedule]} beside the same figure in "
            f"{TABLE_NAMES[first]}",
            unit,
        )
        for schedule, first, rows in (
            ("table_3", "table_1", IN_OWNERSHIP),
            ("table_4", "table_2", IN_DESIGNATION),
        )
        for key, label in rows
        for figure, heading, unit in IN_PAYMENTS[:-1]
    ]
    pairs += [
        (
            schedule,
            f"{IN_TOTAL}_{figure}",
            first,
            f"{IN_TOTAL}_{figure}",
            f"{heading} in the State Total row of {TABLE_NAMES[schedule]} beside the State Total "
            f"row of {TABLE_NAMES[first]}",
            unit,
        )
        for schedule, first, columns in (
            ("table_1_5", "table_1", IN_FINANCIAL),
            ("table_2", "table_1", IN_FINANCIAL),
            ("table_6", "table_5", IN_CLAIMS),
        )
        for figure, heading, unit in columns
    ]
    pairs += [
        (
            "table_7_5",
            f"{IN_TOTAL}_{figure}",
            "table_7",
            f"np_{figure}",
            f"The NP Total row of Table 7.5 beside the NP row of Table 7, under {heading}",
            unit,
        )
        for figure, heading, unit in IN_TABLE7
    ]
    units = {line: unit for line, _, unit in IN_STATEWIDE}
    pairs += [
        (
            IN_STATEWIDE_SCHEDULE,
            line,
            schedule,
            total,
            f"The figure a sentence of the report gives beside the last row of "
            f"{TABLE_NAMES[schedule]}",
            units[line],
        )
        for line, schedule, total in _SENTENCES
    ]
    return pairs


def checks(filing: Filing) -> tuple[Check, ...]:
    """Run every Indiana rule on the statewide record."""
    fid = filing.meta.filing_id
    amount = {(row.schedule, row.line): row.amount for row in filing.rows}
    out = _sums(filing, amount)
    out += [
        Check(
            fid,
            f"{schedule}.{line}={first}.{first_line}",
            Basis.COMPARISON,
            text,
            amount.get((first, first_line)),
            amount.get((schedule, line)),
            unit=unit,
        )
        for schedule, line, first, first_line, text, unit in _pairs()
    ]
    out.append(
        Check(
            fid,
            f"{IN_STATEWIDE_SCHEDULE}.contract_pharmacy_payments=table_1.total_contract_pharmacy",
            Basis.COMPARISON,
            "The contract-pharmacy payments a sentence of the report gives beside the four "
            "Contract Pharmacy Payments columns of Table 1's State Total row added together",
            _added([amount.get(("table_1", f"total_contract_pharmacy_{p}")) for p, _ in IN_PAYERS]),
            amount.get((IN_STATEWIDE_SCHEDULE, "contract_pharmacy_payments")),
        )
    )
    return tuple(out)
