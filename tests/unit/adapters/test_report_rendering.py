import datetime as dt
from pathlib import Path

from data_quality.adapters.reports.html_report import render_html
from data_quality.adapters.reports.json_report import report_to_dict
from data_quality.adapters.reports.markdown_report import render_markdown
from data_quality.adapters.reports.presentation import format_failing_rows, report_path
from data_quality.domain import Severity


def _blocking_report(make_result, make_report):
    return make_report([
        make_result(check_name="tenders_min_rows", row_level=False, details="Filas: 5."),
        make_result(passed=False, failing_rows=1, failing_sample=("(o3, A9)",)),
        make_result(check_name="ruc|format", passed=False, severity=Severity.WARN, failing_rows=1, total_rows=5,
                    failing_sample=("PE-RUC-2060000005",)),
    ])


def test_markdown_shows_decision_and_failed_checks_first(make_result, make_report):
    markdown = render_markdown(_blocking_report(make_result, make_report))

    assert markdown.startswith("# Reporte de calidad: silver_procurement\n")
    assert "**Decisión:** BLOCK" in markdown
    failed_section = markdown.split("## Todos los checks")[0]
    assert failed_section.index("contracts_award_exists") < failed_section.index("ruc\\|format")
    assert "| ERROR | contracts_award_exists | contracts | 1 de 5 | (o3, A9) | - |" in markdown


def test_markdown_says_so_when_nothing_failed(make_result, make_report):
    assert "Ninguno." in render_markdown(make_report([make_result()]))


def test_table_level_checks_show_no_row_count(make_result):
    assert format_failing_rows(make_result(row_level=False)) == "-"
    assert format_failing_rows(make_result(failing_rows=2, total_rows=8)) == "2 de 8"


def test_json_report_is_machine_readable(make_result, make_report):
    document = report_to_dict(_blocking_report(make_result, make_report))

    assert document["decision"] == "block"
    assert document["summary"] == {"passed": 1, "warned": 1, "failed": 1}
    assert document["results"][1]["failing_sample"] == ["(o3, A9)"]
    assert document["results"][1]["failure_rate"] == 0.2


def test_html_report_escapes_values(make_result, make_report):
    report = make_report([make_result(passed=False, failing_rows=1, failing_sample=("<script>",))])

    html = render_html(report)

    assert "&lt;script&gt;" in html
    assert "<script>" not in html
    assert '<tr class="failed">' in html


def test_report_file_name_includes_suite_and_utc_timestamp(make_report):
    lima = dt.timezone(dt.timedelta(hours=-5))
    report = make_report(run_at=dt.datetime(2026, 11, 29, 7, 30, tzinfo=lima))

    assert report_path(Path("reports"), report, "md") == Path("reports/silver_procurement_20261129T123000Z.md")
