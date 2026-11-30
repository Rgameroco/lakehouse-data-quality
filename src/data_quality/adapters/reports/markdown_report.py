"""Adaptador: reporte de calidad en Markdown (legible en GitHub, en un PR o en Slack)."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, List

from ...domain import CheckResult, QualityReport
from .presentation import (
    DECISION_LABELS,
    SEVERITY_LABELS,
    STATUS_LABELS,
    format_failing_rows,
    format_run_at,
    format_sample,
    report_path,
    summary_line,
    write_text,
)


class MarkdownReportWriter:
    """Implementa el puerto ``ReportWriter`` escribiendo un archivo ``.md``."""

    def __init__(self, output_dir: Path) -> None:
        self._output_dir = Path(output_dir)

    def write(self, report: QualityReport) -> str:
        return write_text(report_path(self._output_dir, report, "md"), render_markdown(report))


def render_markdown(report: QualityReport) -> str:
    lines = _header(report) + _failed_section(report) + _all_checks_section(report.results)
    return "\n".join(lines) + "\n"


def _header(report: QualityReport) -> List[str]:
    return [
        f"# Reporte de calidad: {report.suite_name}",
        "",
        f"- **Ejecución:** {format_run_at(report.run_at)}",
        f"- **Decisión:** {DECISION_LABELS[report.decision]}",
        f"- **Resumen:** {summary_line(report)}",
        "",
    ]


def _failed_section(report: QualityReport) -> List[str]:
    title = ["## Checks con fallas", ""]
    if not report.failed_results:
        return title + ["Ninguno.", ""]
    headers = ["Estado", "Check", "Tabla", "Filas con falla", "Muestra", "Detalle"]
    return title + _table(headers, map(_failed_row, report.failed_results)) + [""]


def _all_checks_section(results: Iterable[CheckResult]) -> List[str]:
    headers = ["Estado", "Check", "Tabla", "Regla", "Severidad", "Filas con falla"]
    return ["## Todos los checks", ""] + _table(headers, map(_check_row, results))


def _failed_row(result: CheckResult) -> List[str]:
    return [
        STATUS_LABELS[result.status],
        result.check_name,
        result.table,
        format_failing_rows(result),
        format_sample(result),
        result.details or "-",
    ]


def _check_row(result: CheckResult) -> List[str]:
    return [
        STATUS_LABELS[result.status],
        result.check_name,
        result.table,
        f"`{result.description}`",
        SEVERITY_LABELS[result.severity],
        format_failing_rows(result),
    ]


def _table(headers: List[str], rows: Iterable[List[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines.extend("| " + " | ".join(_cell(text) for text in row) + " |" for row in rows)
    return lines


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")
