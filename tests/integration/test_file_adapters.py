import datetime as dt
import json
from pathlib import Path

import pytest

from data_quality.adapters.history.jsonl_history_store import JsonlHistoryStore
from data_quality.adapters.reports.html_report import HtmlReportWriter
from data_quality.adapters.reports.json_report import JsonReportWriter
from data_quality.adapters.reports.markdown_report import MarkdownReportWriter


@pytest.mark.parametrize(
    "writer_class, extension",
    [(MarkdownReportWriter, "md"), (JsonReportWriter, "json"), (HtmlReportWriter, "html")],
)
def test_report_writers_create_one_file_per_run(tmp_path, make_report, writer_class, extension):
    location = writer_class(tmp_path / "reports").write(make_report())

    path = Path(location)
    assert path.name == f"silver_procurement_20261129T120000Z.{extension}"
    assert path.read_text(encoding="utf-8").strip()


def test_json_report_file_is_valid_json(tmp_path, make_report):
    location = JsonReportWriter(tmp_path).write(make_report())

    assert json.loads(Path(location).read_text(encoding="utf-8"))["decision"] == "pass"


def test_history_appends_runs_and_returns_metrics_per_check(tmp_path, make_result, make_report):
    history = JsonlHistoryStore(tmp_path / "history" / "runs.jsonl")
    first_run = make_report([make_result(passed=False, failing_rows=3), make_result(check_name="otro")])
    second_run = make_report([make_result()], run_at=dt.datetime(2026, 11, 30, tzinfo=dt.timezone.utc))

    history.record(first_run)
    history.record(second_run)

    metrics = history.metrics_for("contracts_award_exists")
    assert [metric.failing_rows for metric in metrics] == [3, 0]
    assert metrics[1].run_at == second_run.run_at


def test_history_without_file_is_empty(tmp_path):
    assert JsonlHistoryStore(tmp_path / "no_existe.jsonl").metrics_for("c") == []


def test_history_reports_the_corrupted_line(tmp_path):
    path = tmp_path / "runs.jsonl"
    path.write_text('{"run_at": "2026-11-29T12:00:00+00:00"}\n', encoding="utf-8")

    with pytest.raises(ValueError, match="Línea 1 inválida"):
        JsonlHistoryStore(path).metrics_for("c")
