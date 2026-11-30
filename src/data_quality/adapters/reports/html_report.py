"""Adaptador: reporte de calidad como una página HTML estática, sin dependencias."""
from __future__ import annotations

from html import escape
from pathlib import Path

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

_STYLE = """
body { font-family: system-ui, sans-serif; margin: 2rem; color: #1f2933; }
table { border-collapse: collapse; width: 100%; }
th, td { border: 1px solid #d9e2ec; padding: .4rem .6rem; text-align: left; vertical-align: top; }
th { background: #f0f4f8; }
.passed td:first-child { color: #1b7f3b; } .warned td:first-child { color: #9a6700; }
.failed td:first-child { color: #c62828; font-weight: bold; }
.decision { font-size: 1.2rem; font-weight: bold; }
""".strip()


class HtmlReportWriter:
    """Implementa el puerto ``ReportWriter`` escribiendo un archivo ``.html``."""

    def __init__(self, output_dir: Path) -> None:
        self._output_dir = Path(output_dir)

    def write(self, report: QualityReport) -> str:
        return write_text(report_path(self._output_dir, report, "html"), render_html(report))


def render_html(report: QualityReport) -> str:
    title = escape(f"Reporte de calidad: {report.suite_name}")
    rows = "\n".join(_row(result) for result in report.results)
    return f"""<!DOCTYPE html>
<html lang="es">
<head><meta charset="utf-8"><title>{title}</title><style>{_STYLE}</style></head>
<body>
<h1>{title}</h1>
<p>Ejecución: {escape(format_run_at(report.run_at))}</p>
<p class="decision">{escape(DECISION_LABELS[report.decision])}</p>
<p>{escape(summary_line(report))}</p>
<table>
<tr><th>Estado</th><th>Check</th><th>Tabla</th><th>Regla</th><th>Severidad</th><th>Filas con falla</th><th>Muestra</th><th>Detalle</th></tr>
{rows}
</table>
</body>
</html>
"""


def _row(result: CheckResult) -> str:
    cells = [
        STATUS_LABELS[result.status],
        result.check_name,
        result.table,
        result.description,
        SEVERITY_LABELS[result.severity],
        format_failing_rows(result),
        format_sample(result),
        result.details or "-",
    ]
    return f'<tr class="{result.status.value}">' + "".join(f"<td>{escape(cell)}</td>" for cell in cells) + "</tr>"
