import datetime as dt

import pytest

from data_quality.domain import CheckMetric, CheckStatus, CheckTrend, Decision, Severity


@pytest.mark.parametrize(
    "passed, severity, status",
    [
        (True, Severity.ERROR, CheckStatus.PASSED),
        (False, Severity.WARN, CheckStatus.WARNED),
        (False, Severity.ERROR, CheckStatus.FAILED),
    ],
)
def test_check_status_depends_on_outcome_and_severity(make_result, passed, severity, status):
    assert make_result(passed=passed, severity=severity).status is status


def test_report_passes_when_every_check_passes(make_result, make_report):
    assert make_report([make_result(), make_result(check_name="b")]).decision is Decision.PASS


def test_report_warns_when_only_warnings_fail(make_result, make_report):
    report = make_report([make_result(), make_result(passed=False, severity=Severity.WARN)])

    assert report.decision is Decision.WARN


def test_a_single_failed_error_check_blocks_the_gold_refresh(make_result, make_report):
    report = make_report([
        make_result(passed=False, severity=Severity.WARN),
        make_result(passed=False, severity=Severity.ERROR),
    ])

    assert report.decision is Decision.BLOCK


def test_failed_results_list_errors_before_warnings(make_result, make_report):
    warning = make_result(check_name="w", passed=False, severity=Severity.WARN)
    error = make_result(check_name="e", passed=False, severity=Severity.ERROR)

    report = make_report([warning, make_result(), error])

    assert [r.check_name for r in report.failed_results] == ["e", "w"]
    assert report.count(CheckStatus.PASSED) == 1


def test_failure_rate_is_zero_for_empty_tables(make_result):
    assert make_result(failing_rows=0, total_rows=0).failure_rate == 0.0
    assert make_result(failing_rows=1, total_rows=4).failure_rate == 0.25


def _metric(day: int, failing_rows: int) -> CheckMetric:
    return CheckMetric(dt.datetime(2026, 11, day, tzinfo=dt.timezone.utc), "s", "c", failing_rows == 0, failing_rows, 10)


def test_trend_reports_change_between_first_and_last_run():
    trend = CheckTrend("c", (_metric(1, 5), _metric(2, 3), _metric(3, 1)))

    assert trend.failing_rows_change == -4
    assert trend.latest.failing_rows == 1


def test_trend_without_history_has_no_change():
    trend = CheckTrend("c", ())

    assert trend.latest is None
    assert trend.failing_rows_change == 0
