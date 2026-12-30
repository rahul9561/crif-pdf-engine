"""
Tests for calculating "Perform Attributes" when CRIF omits
``PERFORM-ATTRIBUTES``. The formulas are checked against CRIF's own values
in the sample payloads that do carry the block.
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from pdf_engine.parser import (
    CrifParser,
    DerivedAttributes,
    InquiryRecord,
    LoanAccount,
    PaymentHistoryEntry,
    parse_credit_report,
)

INPUT_DIR = Path(__file__).resolve().parent.parent / "input"
AS_OF = date(2026, 12, 30)

calculate = CrifParser._fill_missing_derived_attributes


@pytest.mark.parametrize("path", sorted(INPUT_DIR.glob("crifsample copy*.json")), ids=lambda p: p.stem)
def test_calculation_reproduces_bureau_values(path: Path):
    payload = json.loads(path.read_text(encoding="utf-8"))
    summary = payload["data"]["result_json"]["parsed_data"]["B2C-REPORT"]["REPORT-DATA"][
        "ACCOUNTS-SUMMARY"
    ]
    reported = parse_credit_report(payload).account_summary.derived_attributes
    assert summary.pop("PERFORM-ATTRIBUTES")
    assert parse_credit_report(payload).account_summary.derived_attributes == reported


def test_calculated_values():
    accounts = [
        LoanAccount(
            account_status="Active",
            security_status="Un-Tagged",
            disbursed_dt=date(2026, 8, 1),
            date_reported=date(2026, 12, 23),
            current_bal=Decimal(100),
            payment_history=[
                PaymentHistoryEntry(month=12, year=2026, days_past_due="018", asset_classification="XXX"),
                PaymentHistoryEntry(month=11, year=2026, days_past_due="000", asset_classification="XXX"),
            ],
        ),
        LoanAccount(
            account_status="Closed",
            security_status="Secured",
            disbursed_dt=date(2020, 1, 15),
            closed_date=date(2021, 3, 1),
            date_reported=date(2024, 1, 1),
        ),
    ]
    inquiries = [
        InquiryRecord(date_of_inquiry=date(2026, 7, 9)),
        InquiryRecord(date_of_inquiry=date(2026, 6, 25)),
    ]
    assert calculate(DerivedAttributes(), accounts, inquiries, AS_OF) == DerivedAttributes(
        inquiries_in_last_six_months=1,
        length_of_credit_history_year=1,
        length_of_credit_history_month=2,
        average_account_age_year=0,
        average_account_age_month=9,
        new_accounts_in_last_six_months=1,
        new_delinq_account_in_last_six_months=1,
        total_secured_outstanding=Decimal(0),
        total_unsecured_outstanding=Decimal(100),
    )


def test_reported_values_are_kept():
    reported = DerivedAttributes(inquiries_in_last_six_months=0, length_of_credit_history_year=6)
    result = calculate(reported, [], [InquiryRecord(date_of_inquiry=AS_OF)], AS_OF)
    assert result.inquiries_in_last_six_months == 0
    assert result.length_of_credit_history_year == 6
    assert result.length_of_credit_history_month is None


def test_unknown_report_date_leaves_window_attributes_empty():
    result = calculate(DerivedAttributes(), [], [], None)
    assert result.inquiries_in_last_six_months is None
