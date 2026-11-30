import datetime as dt
from typing import List

import pytest

from data_quality.application import GetCheckTrend
from data_quality.domain import CheckMetric, QualityReport


class FixedHistory:
    def __init__(self, metrics: List[CheckMetric]) -> None:
        self._metrics = metrics

    def record(self, report: QualityReport) -> None:
        raise AssertionError("GetCheckTrend no debe escribir en el historial")

    def metrics_for(self, check_name: str) -> List[CheckMetric]:
        return [metric for metric in self._metrics if metric.check_name == check_name]


def _metric(day: int, failing_rows: int, check_name: str = "contracts_award_exists") -> CheckMetric:
    run_at = dt.datetime(2026, 11, day, tzinfo=dt.timezone.utc)
    return CheckMetric(run_at, "silver_procurement", check_name, failing_rows == 0, failing_rows, 100)


def test_returns_the_last_runs_in_chronological_order():
    history = FixedHistory([_metric(3, 1), _metric(1, 7), _metric(2, 4), _metric(2, 9, "otro_check")])

    trend = GetCheckTrend(history).execute("contracts_award_exists", last_runs=2)

    assert [point.failing_rows for point in trend.points] == [4, 1]
    assert trend.failing_rows_change == -3


def test_rejects_a_non_positive_number_of_runs():
    with pytest.raises(ValueError):
        GetCheckTrend(FixedHistory([])).execute("c", last_runs=0)
