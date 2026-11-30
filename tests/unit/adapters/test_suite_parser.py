import copy
import datetime as dt

import pytest

from data_quality.adapters.config.suite_parser import parse_suite
from data_quality.domain import (
    AcceptedValues,
    Freshness,
    InvalidSuiteError,
    NotNull,
    NumericRange,
    ReferentialIntegrity,
    RegexMatch,
    RowCount,
    Severity,
    Unique,
)

VALID_DOCUMENT = {
    "suite": "silver_procurement",
    "checks": [
        {"name": "rows", "type": "row_count", "table": "tenders", "min": 5},
        {"name": "ocid", "type": "not_null", "table": "tenders", "column": "ocid"},
        {"name": "key", "type": "unique", "table": "awards", "columns": ["ocid", "award_id"]},
        {"name": "cur", "type": "accepted_values", "table": "tenders", "column": "currency",
         "values": ["PEN", "USD"], "severity": "warn"},
        {"name": "amt", "type": "numeric_range", "table": "awards", "column": "amount", "min": 0},
        {"name": "ruc", "type": "regex", "table": "award_suppliers", "column": "supplier_id",
         "pattern": r"^PE-RUC-\d{11}$"},
        {"name": "fresh", "type": "freshness", "table": "tenders", "column": "date_published",
         "max_age_hours": 36},
        {"name": "ref", "type": "referential_integrity", "table": "contracts", "column": "award_id",
         "reference": {"table": "awards", "column": "award_id"}},
    ],
}


def _document_with(check_changes=None, **top_level):
    document = copy.deepcopy(VALID_DOCUMENT)
    document.update(top_level)
    if check_changes is not None:
        document["checks"][0] = check_changes
    return document


def test_builds_every_check_type_from_the_document():
    suite = parse_suite(VALID_DOCUMENT)

    assert suite.name == "silver_procurement"
    assert [type(check) for check in suite.checks] == [
        RowCount, NotNull, Unique, AcceptedValues, NumericRange, RegexMatch, Freshness, ReferentialIntegrity,
    ]


def test_maps_parameters_and_defaults_severity_to_error():
    checks = {check.name: check for check in parse_suite(VALID_DOCUMENT).checks}

    assert checks["key"].columns == ("ocid", "award_id")
    assert checks["cur"].severity is Severity.WARN
    assert checks["amt"].severity is Severity.ERROR
    assert checks["fresh"].max_age == dt.timedelta(hours=36)
    assert checks["ref"].reference_columns == ("award_id",)


@pytest.mark.parametrize(
    "check, expected_message",
    [
        ({"name": "x", "type": "not_nul", "table": "t", "column": "c"}, "el tipo 'not_nul' no existe"),
        ({"name": "x", "type": "not_null", "table": "t", "colum": "c"}, "campos desconocidos: colum"),
        ({"name": "x", "type": "not_null", "table": "t"}, "el campo 'column' es obligatorio"),
        ({"name": "x", "type": "unique", "table": "t", "column": "a", "columns": ["b"]}, "solo uno de los dos"),
        ({"name": "x", "type": "numeric_range", "table": "t", "column": "a", "min": "cero"}, "debe ser un número"),
        ({"name": "x", "type": "numeric_range", "table": "t", "column": "a"}, "mínimo, un máximo o ambos"),
        ({"name": "x", "type": "not_null", "table": "t", "column": "c", "severity": "fatal"}, "severidad 'fatal'"),
        ({"name": "x", "type": "freshness", "table": "t", "column": "d"}, "max_age_hours"),
        ({"name": "x", "type": "referential_integrity", "table": "t", "column": "a"}, "'reference'"),
        ({"name": "x", "type": "row_count", "table": "t", "min": 1.5}, "número entero"),
    ],
)
def test_explains_what_is_wrong_and_where(check, expected_message):
    with pytest.raises(InvalidSuiteError) as error:
        parse_suite(_document_with(check), source="suites/silver.yml")

    message = str(error.value)
    assert message.startswith("suites/silver.yml: check #1 ('x'): ")
    assert expected_message in message


def test_rejects_a_document_without_checks():
    with pytest.raises(InvalidSuiteError, match="al menos un check"):
        parse_suite(_document_with(checks=[]))


def test_rejects_a_document_that_is_not_a_mapping():
    with pytest.raises(InvalidSuiteError, match="'suite' y 'checks'"):
        parse_suite(["no", "es", "un", "objeto"])


def test_rejects_repeated_check_names():
    document = _document_with({"name": "ocid", "type": "row_count", "table": "tenders"})

    with pytest.raises(InvalidSuiteError, match="repetido: ocid"):
        parse_suite(document)
