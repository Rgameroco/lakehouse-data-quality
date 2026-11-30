import datetime as dt

import pytest

from data_quality.domain import (
    Dataset,
    InvalidSuiteError,
    MissingColumnError,
    NotNull,
    QualitySuite,
    ReferentialIntegrity,
    RowCount,
    Severity,
    TableData,
)

ERROR = Severity.ERROR


def test_table_from_rows_fills_missing_keys_with_none():
    table = TableData.from_rows("awards", [{"award_id": "A1"}, {"award_id": "A2", "amount": 10.0}])

    assert table.row_count == 2
    assert table.column("amount") == (None, 10.0)


def test_table_rejects_columns_of_different_length():
    with pytest.raises(ValueError, match="se esperaban 2"):
        TableData("awards", {"award_id": ["A1"]}, row_count=2)


def test_table_raises_a_domain_error_for_unknown_columns():
    with pytest.raises(MissingColumnError):
        TableData.from_rows("awards", [{"award_id": "A1"}]).column("amount")


def test_table_builds_composite_keys():
    table = TableData.from_rows("awards", [{"ocid": "o1", "award_id": "A1"}])

    assert table.keys(["ocid", "award_id"]) == [("o1", "A1")]


def test_dataset_requires_a_timezone_aware_instant():
    with pytest.raises(ValueError, match="zona horaria"):
        Dataset(tables={}, evaluated_at=dt.datetime(2026, 11, 29))


def test_suite_merges_required_columns_by_table():
    suite = QualitySuite("s", (
        NotNull("a", "contracts", ERROR, column="contract_id"),
        ReferentialIntegrity("b", "contracts", ERROR, columns=("ocid", "award_id"),
                             reference_table="awards", reference_columns=("ocid", "award_id")),
        RowCount("c", "tenders", ERROR, min_rows=1),
    ))

    assert suite.required_columns() == {
        "contracts": {"contract_id", "ocid", "award_id"},
        "awards": {"ocid", "award_id"},
        "tenders": set(),
    }


def test_suite_rejects_repeated_check_names():
    with pytest.raises(InvalidSuiteError, match="repetido: a"):
        QualitySuite("s", (RowCount("a", "t", ERROR), RowCount("a", "u", ERROR)))


def test_suite_rejects_empty_check_list():
    with pytest.raises(InvalidSuiteError, match="no tiene checks"):
        QualitySuite("s", ())


def test_suite_evaluates_every_check_at_the_dataset_instant(make_dataset, evaluated_at):
    suite = QualitySuite("s", (RowCount("a", "tenders", ERROR, min_rows=1), RowCount("b", "tenders", ERROR, min_rows=9)))

    report = suite.evaluate(make_dataset(tenders=[{"ocid": "o1"}]))

    assert report.run_at == evaluated_at
    assert [r.passed for r in report.results] == [True, False]
