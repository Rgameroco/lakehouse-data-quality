from typing import AbstractSet, Dict, List, Optional, Tuple

import pytest

from data_quality.application import RunQualitySuite
from data_quality.domain import (
    CheckMetric,
    Decision,
    InvalidSuiteError,
    NotNull,
    QualityReport,
    QualitySuite,
    ReferentialIntegrity,
    RowCount,
    Severity,
    TableData,
)


class FakeSuiteLoader:
    def __init__(self, suite: QualitySuite) -> None:
        self._suite = suite
        self.locations: List[str] = []

    def load(self, location: str) -> QualitySuite:
        self.locations.append(location)
        return self._suite


class InvalidSuiteLoader:
    def load(self, location: str) -> QualitySuite:
        raise InvalidSuiteError(f"{location}: check #1: el tipo 'not_nul' no existe.")


class InMemoryTableReader:
    def __init__(self, tables: Dict[str, List[dict]]) -> None:
        self._tables = tables
        self.requests: List[Tuple[str, AbstractSet[str]]] = []

    def read(self, table: str, columns: AbstractSet[str]) -> Optional[TableData]:
        self.requests.append((table, columns))
        if table not in self._tables:
            return None
        return TableData.from_rows(table, self._tables[table])


class RecordingWriter:
    def __init__(self, location: str) -> None:
        self._location = location
        self.reports: List[QualityReport] = []

    def write(self, report: QualityReport) -> str:
        self.reports.append(report)
        return self._location


class RecordingNotifier:
    def __init__(self) -> None:
        self.reports: List[QualityReport] = []

    def notify(self, report: QualityReport) -> None:
        self.reports.append(report)


class BrokenNotifier:
    def notify(self, report: QualityReport) -> None:
        raise ConnectionError("Slack no responde")


class InMemoryHistory:
    def __init__(self) -> None:
        self.reports: List[QualityReport] = []

    def record(self, report: QualityReport) -> None:
        self.reports.append(report)

    def metrics_for(self, check_name: str) -> List[CheckMetric]:
        return []


CONTRACTS_SUITE = QualitySuite("silver_procurement", (
    RowCount("contracts_rows", "contracts", Severity.ERROR, min_rows=1),
    ReferentialIntegrity(
        "contracts_award_exists", "contracts", Severity.ERROR,
        columns=("ocid", "award_id"), reference_table="awards", reference_columns=("ocid", "award_id"),
    ),
    NotNull("contracts_date_signed", "contracts", Severity.WARN, column="date_signed"),
))

HEALTHY_TABLES = {
    "awards": [{"ocid": "o1", "award_id": "A1"}],
    "contracts": [{"ocid": "o1", "award_id": "A1", "date_signed": "2026-11-20"}],
}


def _use_case(tables, evaluated_at, **kwargs) -> RunQualitySuite:
    return RunQualitySuite(
        suite_loader=kwargs.pop("suite_loader", FakeSuiteLoader(CONTRACTS_SUITE)),
        table_reader=kwargs.pop("table_reader", InMemoryTableReader(tables)),
        clock=lambda: evaluated_at,
        **kwargs,
    )


def test_reads_only_the_columns_each_table_needs(evaluated_at):
    reader = InMemoryTableReader(HEALTHY_TABLES)

    _use_case(HEALTHY_TABLES, evaluated_at, table_reader=reader).execute("suites/silver.yml")

    assert dict(reader.requests) == {
        "contracts": {"ocid", "award_id", "date_signed"},
        "awards": {"ocid", "award_id"},
    }


def test_healthy_data_passes_and_report_is_written(evaluated_at):
    writer = RecordingWriter("reports/silver.md")

    run = _use_case(HEALTHY_TABLES, evaluated_at, report_writers=[writer]).execute("suites/silver.yml")

    assert run.decision is Decision.PASS
    assert run.report_locations == ("reports/silver.md",)
    assert writer.reports[0].run_at == evaluated_at


def test_contract_without_award_blocks_and_notifies(evaluated_at):
    tables = dict(HEALTHY_TABLES, contracts=[{"ocid": "o1", "award_id": "A9", "date_signed": "2026-11-20"}])
    notifier = RecordingNotifier()

    run = _use_case(tables, evaluated_at, notifiers=[notifier]).execute("suites/silver.yml")

    assert run.decision is Decision.BLOCK
    assert notifier.reports == [run.report]


def test_warning_only_failures_return_warn(evaluated_at):
    tables = dict(HEALTHY_TABLES, contracts=[{"ocid": "o1", "award_id": "A1", "date_signed": None}])

    assert _use_case(tables, evaluated_at).execute("suites/silver.yml").decision is Decision.WARN


def test_does_not_notify_when_data_passes(evaluated_at):
    notifier = RecordingNotifier()

    _use_case(HEALTHY_TABLES, evaluated_at, notifiers=[notifier]).execute("suites/silver.yml")

    assert notifier.reports == []


def test_a_missing_table_blocks_instead_of_being_ignored(evaluated_at):
    run = _use_case({"awards": HEALTHY_TABLES["awards"]}, evaluated_at).execute("suites/silver.yml")

    assert run.decision is Decision.BLOCK
    assert "contracts" in run.report.results[0].details


def test_a_broken_notifier_does_not_hide_the_decision(evaluated_at):
    tables = dict(HEALTHY_TABLES, contracts=[])
    working = RecordingNotifier()

    run = _use_case(tables, evaluated_at, notifiers=[BrokenNotifier(), working]).execute("suites/silver.yml")

    assert run.decision is Decision.BLOCK
    assert run.notification_failures == ("BrokenNotifier: Slack no responde",)
    assert len(working.reports) == 1


def test_records_every_run_in_the_history(evaluated_at):
    history = InMemoryHistory()

    run = _use_case(HEALTHY_TABLES, evaluated_at, history=history).execute("suites/silver.yml")

    assert history.reports == [run.report]


def test_invalid_suite_errors_reach_the_caller(evaluated_at):
    with pytest.raises(InvalidSuiteError, match="not_nul"):
        _use_case(HEALTHY_TABLES, evaluated_at, suite_loader=InvalidSuiteLoader()).execute("suites/x.yml")
