"""Tests for the Secondary Account Summary calculated from TRADELINES."""

from __future__ import annotations

from typing import Any

import pytest

from pdf_engine import calculate_secondary_account_summary


def _tradeline(number: str, ownership: Any, **overrides: Any) -> dict[str, Any]:
    return {
        "ACCT-NUMBER": number,
        "CREDIT-GRANTOR": "BANK A",
        "OWNERSHIP-TYPE": ownership,
        "ACCOUNT-STATUS": "Active",
        "SECURITY-STATUS": "Secured",
        "CURRENT-BAL": "1,24,455",
        "DISBURSED-AMT": "2,00,000",
        "OVERDUE-AMT": "0",
        "CREDIT-LIMIT": "",
        "REPORTED-DT": "31-08-2026",
        "HISTORY": [],
        **overrides,
    }


def _summary(tradelines: Any, reported: dict[str, Any] | None = None) -> dict[str, Any]:
    report_data: dict[str, Any] = {"STANDARD-DATA": {"TRADELINES": tradelines}}
    if reported is not None:
        report_data["ACCOUNTS-SUMMARY"] = {"SECONDARY-ACCOUNTS-SUMMARY": reported}
    payload = {"data": {"result_json": {"parsed_data": {"B2C-REPORT": {"REPORT-DATA": report_data}}}}}
    return calculate_secondary_account_summary(payload)["secondary_account_summary"]


ALL_ZERO = {
    "number_of_accounts": 0,
    "active_accounts": 0,
    "overdue_accounts": 0,
    "secured_accounts": 0,
    "unsecured_accounts": 0,
    "untagged_accounts": 0,
    "total_current_balance": 0,
    "total_sanctioned_amount": 0,
    "total_disbursed_amount": 0,
    "total_amount_overdue": 0,
}


def test_all_columns():
    closed = {"ACCOUNT-STATUS": "Closed"}
    assert _summary(
        [
            _tradeline("1", "Joint", **{"OVERDUE-AMT": "29,500"}),
            _tradeline("2", "Guarantor", **{"SECURITY-STATUS": "Un-Secured", "OVERDUE-AMT": None}),
            _tradeline("3", "Co-Applicant", **{"SECURITY-STATUS": "Un-Tagged"}, **closed),
            _tradeline("4", "Individual", **{"OVERDUE-AMT": "999"}),
            _tradeline("5", "Primary"),
        ]
    ) == {
        "number_of_accounts": 3,
        "active_accounts": 2,
        "overdue_accounts": 1,
        "secured_accounts": 1,
        "unsecured_accounts": 1,
        "untagged_accounts": 1,
        "total_current_balance": 248910,
        "total_sanctioned_amount": 600000,
        "total_disbursed_amount": 400000,
        "total_amount_overdue": 29500,
    }


@pytest.mark.parametrize("ownership", ["Joint", "JOINT", "Guarantor", "Co-Applicant", "Secondary"])
def test_secondary_ownership(ownership):
    assert _summary([_tradeline("1", ownership)])["number_of_accounts"] == 1


@pytest.mark.parametrize("ownership", ["Individual", "Primary", "", None, "Unknown"])
def test_other_ownership_gives_all_zero(ownership):
    assert _summary([_tradeline("1", ownership)]) == ALL_ZERO


def test_reported_summary_is_never_copied():
    reported = {"NUMBER-OF-ACCOUNTS": "7", "TOTAL-CURRENT-BALANCE": "999"}
    assert _summary([], reported) == ALL_ZERO
    assert _summary([_tradeline("1", "Joint")], reported)["total_current_balance"] == 124455


def test_repeated_record_counted_once_using_latest():
    older = _tradeline("1", "Joint", **{"REPORTED-DT": "31-07-2026", "CURRENT-BAL": "9,00,000"})
    for records in ([older, _tradeline("1", "Joint")], [_tradeline("1", "Joint"), older]):
        summary = _summary(records)
        assert summary["number_of_accounts"] == 1
        assert summary["total_current_balance"] == 124455


def test_same_number_from_co_lenders_counted_separately():
    records = [_tradeline("1", "Joint"), _tradeline("1", "Joint", **{"CREDIT-GRANTOR": "BANK B"})]
    assert _summary(records)["number_of_accounts"] == 2


def test_missing_amounts_contribute_nothing():
    blank = {"CURRENT-BAL": "", "DISBURSED-AMT": None, "OVERDUE-AMT": "N/A"}
    summary = _summary([_tradeline("1", "Joint", **blank)])
    assert summary == {**ALL_ZERO, "number_of_accounts": 1, "active_accounts": 1, "secured_accounts": 1}


@pytest.mark.parametrize(
    "overrides, expected",
    [
        (
            {
                "CREDIT-LIMIT": "5,00,000",
                "HISTORY": [
                    {
                        "NAME": "HIGH-CREDIT-HISTORY",
                        "DATES": "Sep:2026|Aug:2026",
                        "VALUES": "|3,00,251",
                    }
                ],
            },
            300251,
        ),
        ({"CREDIT-LIMIT": "5,00,000"}, 500000),
        ({"CREDIT-LIMIT": "0"}, 200000),
    ],
)
def test_sanctioned_amount_uses_one_source(overrides, expected):
    summary = _summary([_tradeline("1", "Joint", **overrides)])
    assert summary["total_sanctioned_amount"] == expected


@pytest.mark.parametrize(
    "wrap",
    [
        lambda a, b: {"TRADELINE": [a, b]},
        lambda a, b: [[a], [b]],
        lambda a, b: [{"TRADELINE": a}, {"TRADELINE": b}],
    ],
)
def test_nested_account_lists(wrap):
    nested = wrap(_tradeline("1", "Joint"), _tradeline("2", "Guarantor"))
    assert _summary(nested)["number_of_accounts"] == 2


def test_single_account_object():
    assert _summary(_tradeline("1", "Joint"))["number_of_accounts"] == 1
