import datetime as dt
from decimal import Decimal

import pytest

from data_quality.domain import (
    AcceptedValues,
    Freshness,
    InvalidCheckError,
    NotNull,
    NumericRange,
    ReferentialIntegrity,
    RegexMatch,
    RowCount,
    Severity,
    Unique,
)

ERROR = Severity.ERROR


# ---------- not_null ----------

def test_not_null_reports_positions_of_null_values(make_dataset):
    dataset = make_dataset(awards=[{"award_id": "A1"}, {"award_id": None}, {"award_id": float("nan")}])

    result = NotNull("awards_id", "awards", ERROR, column="award_id").evaluate(dataset)

    assert not result.passed
    assert (result.failing_rows, result.total_rows) == (2, 3)
    assert result.failing_sample == ("fila 1", "fila 2")


def test_not_null_passes_when_every_value_is_present(make_dataset):
    dataset = make_dataset(awards=[{"award_id": "A1"}, {"award_id": "A2"}])

    assert NotNull("awards_id", "awards", ERROR, column="award_id").evaluate(dataset).passed


# ---------- unique ----------

def test_unique_counts_every_row_that_shares_a_duplicated_key(make_dataset):
    dataset = make_dataset(parties=[
        {"ocid": "o1", "party_id": "PE-RUC-20600000001"},
        {"ocid": "o1", "party_id": "PE-RUC-20600000001"},
        {"ocid": "o2", "party_id": "PE-RUC-20600000001"},
    ])

    result = Unique("parties_unique", "parties", ERROR, columns=("ocid", "party_id")).evaluate(dataset)

    assert result.failing_rows == 2
    assert result.failing_sample == ("(o1, PE-RUC-20600000001)",)


def test_unique_ignores_keys_with_nulls(make_dataset):
    dataset = make_dataset(contracts=[{"contract_id": None}, {"contract_id": None}])

    assert Unique("contracts_unique", "contracts", ERROR, columns=["contract_id"]).evaluate(dataset).passed


def test_unique_requires_at_least_one_column():
    with pytest.raises(InvalidCheckError):
        Unique("sin_columnas", "contracts", ERROR, columns=())


# ---------- accepted_values ----------

def test_accepted_values_flags_values_outside_the_set_and_ignores_nulls(make_dataset):
    dataset = make_dataset(tenders=[{"currency": "PEN"}, {"currency": "BTC"}, {"currency": None}])

    result = AcceptedValues("currency", "tenders", ERROR, column="currency", accepted={"PEN", "USD"}).evaluate(dataset)

    assert result.failing_rows == 1
    assert result.failing_sample == ("BTC",)
    assert result.description == "currency en [PEN, USD]"


# ---------- numeric_range ----------

def test_numeric_range_flags_negative_amounts(make_dataset):
    dataset = make_dataset(awards=[{"amount": 100.0}, {"amount": -5000.0}, {"amount": None}])

    result = NumericRange("amount", "awards", ERROR, column="amount", min_value=0).evaluate(dataset)

    assert result.failing_rows == 1
    assert result.failing_sample == ("-5000.0",)


def test_numeric_range_treats_non_numeric_values_as_failures(make_dataset):
    dataset = make_dataset(awards=[{"amount": "mil"}, {"amount": 50}])

    result = NumericRange("amount", "awards", ERROR, column="amount", min_value=0, max_value=100).evaluate(dataset)

    assert result.failing_sample == ("mil",)


def test_numeric_range_accepts_decimal_values_from_parquet_decimal_columns(make_dataset):
    dataset = make_dataset(rates=[{"sell": Decimal("3.75")}, {"sell": Decimal("-1")}, {"sell": Decimal("NaN")}])

    result = NumericRange("sell", "rates", ERROR, column="sell", min_value=0, max_value=10).evaluate(dataset)

    assert result.failing_rows == 2
    assert result.failing_sample == ("-1", "NaN")


@pytest.mark.parametrize("bounds", [{}, {"min_value": 10, "max_value": 1}])
def test_numeric_range_rejects_meaningless_bounds(bounds):
    with pytest.raises(InvalidCheckError):
        NumericRange("amount", "awards", ERROR, column="amount", **bounds)


# ---------- regex ----------

def test_regex_validates_peruvian_ruc_with_eleven_digits(make_dataset):
    dataset = make_dataset(award_suppliers=[
        {"supplier_id": "PE-RUC-20600000001"},
        {"supplier_id": "PE-RUC-2060000005"},
        {"supplier_id": "PE-RUC-206000000011"},
    ])
    check = RegexMatch("ruc", "award_suppliers", Severity.WARN, column="supplier_id", pattern=r"^PE-RUC-\d{11}$")

    result = check.evaluate(dataset)

    assert result.failing_rows == 2


def test_regex_rejects_an_invalid_pattern_when_built():
    with pytest.raises(InvalidCheckError, match="patrón"):
        RegexMatch("ruc", "award_suppliers", ERROR, column="supplier_id", pattern="[0-9")


# ---------- freshness ----------

def test_freshness_passes_when_newest_value_is_recent(make_dataset):
    dataset = make_dataset(tenders=[
        {"date_published": "2026-11-01T00:00:00-05:00"},
        {"date_published": "2026-11-28T00:00:00-05:00"},
    ])

    result = Freshness("fresh", "tenders", ERROR, column="date_published", max_age=dt.timedelta(days=3)).evaluate(dataset)

    assert result.passed
    assert "2026-11-28T05:00:00+00:00" in result.details
    assert not result.row_level


def test_freshness_fails_when_newest_value_is_too_old(make_dataset):
    dataset = make_dataset(tenders=[{"date_published": "2026-11-20"}, {"date_published": None}])

    result = Freshness("fresh", "tenders", ERROR, column="date_published", max_age=dt.timedelta(hours=72)).evaluate(dataset)

    assert not result.passed
    assert "9 d 12 h" in result.details


def test_freshness_fails_when_there_are_no_readable_dates(make_dataset):
    dataset = make_dataset(tenders=[{"date_published": "ayer"}])

    result = Freshness("fresh", "tenders", ERROR, column="date_published", max_age=dt.timedelta(days=1)).evaluate(dataset)

    assert not result.passed
    assert result.details == "No hay fechas válidas."


# ---------- row_count ----------

@pytest.mark.parametrize("rows, passed", [(1, False), (3, True), (6, False)])
def test_row_count_checks_the_threshold(make_dataset, rows, passed):
    dataset = make_dataset(tenders=[{"ocid": str(i)} for i in range(rows)])

    result = RowCount("rows", "tenders", ERROR, min_rows=2, max_rows=5).evaluate(dataset)

    assert result.passed is passed
    assert result.total_rows == rows


def test_row_count_detects_an_empty_table(make_dataset):
    result = RowCount("rows", "tenders", ERROR, min_rows=1).evaluate(make_dataset(tenders=[]))

    assert not result.passed


# ---------- referential_integrity ----------

def test_referential_integrity_finds_contracts_without_award(make_dataset):
    dataset = make_dataset(
        awards=[{"ocid": "o1", "award_id": "A1"}, {"ocid": "o2", "award_id": "A1"}],
        contracts=[
            {"ocid": "o1", "award_id": "A1"},
            {"ocid": "o2", "award_id": "A9"},
            {"ocid": "o3", "award_id": "A1"},
            {"ocid": "o1", "award_id": None},
        ],
    )
    check = ReferentialIntegrity(
        "contracts_award_exists", "contracts", ERROR,
        columns=("ocid", "award_id"), reference_table="awards", reference_columns=("ocid", "award_id"),
    )

    result = check.evaluate(dataset)

    assert (result.failing_rows, result.total_rows) == (2, 4)
    assert result.failing_sample == ("(o2, A9)", "(o3, A1)")


def test_referential_integrity_requires_both_tables_columns():
    check = ReferentialIntegrity(
        "ref", "contracts", ERROR, columns=["award_id"], reference_table="awards", reference_columns=["award_id"]
    )

    assert check.required_columns() == {"contracts": {"award_id"}, "awards": {"award_id"}}


def test_referential_integrity_rejects_keys_of_different_length():
    with pytest.raises(InvalidCheckError, match="no coinciden"):
        ReferentialIntegrity("ref", "contracts", ERROR, columns=("ocid", "award_id"),
                             reference_table="awards", reference_columns=("award_id",))


# ---------- comportamiento común ----------

def test_a_missing_column_makes_the_check_fail_with_a_clear_message(make_dataset):
    dataset = make_dataset(awards=[{"award_id": "A1"}])

    result = NotNull("amount_not_null", "awards", ERROR, column="amount").evaluate(dataset)

    assert not result.passed
    assert result.details == "La tabla 'awards' no tiene la columna 'amount'."


def test_a_missing_table_makes_the_check_fail(make_dataset):
    result = RowCount("rows", "tenders", ERROR, min_rows=1).evaluate(make_dataset())

    assert not result.passed
    assert "tenders" in result.details


def test_every_check_needs_a_name():
    with pytest.raises(InvalidCheckError, match="nombre"):
        NotNull("", "awards", ERROR, column="award_id")
