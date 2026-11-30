"""Adaptador: reporte de calidad en JSON (para máquinas: dashboards, auditoría, otros jobs)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from ...domain import CheckResult, CheckStatus, QualityReport
from .presentation import report_path, write_text


class JsonReportWriter:
    """Implementa el puerto ``ReportWriter`` escribiendo un archivo ``.json``."""

    def __init__(self, output_dir: Path) -> None:
        self._output_dir = Path(output_dir)

    def write(self, report: QualityReport) -> str:
        content = json.dumps(report_to_dict(report), ensure_ascii=False, indent=2)
        return write_text(report_path(self._output_dir, report, "json"), content + "\n")


def report_to_dict(report: QualityReport) -> Dict[str, Any]:
    return {
        "suite": report.suite_name,
        "run_at": report.run_at.isoformat(),
        "decision": report.decision.value,
        "summary": {status.value: report.count(status) for status in CheckStatus},
        "results": [_result_to_dict(result) for result in report.results],
    }


def _result_to_dict(result: CheckResult) -> Dict[str, Any]:
    return {
        "check": result.check_name,
        "type": result.check_kind,
        "table": result.table,
        "rule": result.description,
        "severity": result.severity.value,
        "status": result.status.value,
        "passed": result.passed,
        "failing_rows": result.failing_rows,
        "total_rows": result.total_rows,
        "failure_rate": round(result.failure_rate, 6),
        "failing_sample": list(result.failing_sample),
        "details": result.details,
    }
