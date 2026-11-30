"""Textos y formatos compartidos por los reportes y las alertas."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from ...domain import CheckResult, CheckStatus, Decision, QualityReport, Severity

DECISION_LABELS = {
    Decision.PASS: "PASS: los datos se pueden publicar en gold",
    Decision.WARN: "WARN: se pueden publicar, pero hay advertencias que revisar",
    Decision.BLOCK: "BLOCK: no refrescar gold hasta corregir los errores",
}

STATUS_LABELS = {
    CheckStatus.PASSED: "OK",
    CheckStatus.WARNED: "ADVERTENCIA",
    CheckStatus.FAILED: "ERROR",
}

SEVERITY_LABELS = {Severity.WARN: "warn", Severity.ERROR: "error"}

NOT_APPLICABLE = "-"


def format_run_at(run_at: dt.datetime) -> str:
    return run_at.astimezone(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def format_failing_rows(result: CheckResult) -> str:
    """'2 de 8' para reglas por fila; '-' para reglas sobre la tabla completa."""
    if not result.row_level or result.total_rows == 0:
        return NOT_APPLICABLE
    return f"{result.failing_rows} de {result.total_rows}"


def format_sample(result: CheckResult) -> str:
    return ", ".join(result.failing_sample) if result.failing_sample else NOT_APPLICABLE


def summary_line(report: QualityReport) -> str:
    return (
        f"{len(report.results)} checks · "
        f"OK: {report.count(CheckStatus.PASSED)} · "
        f"advertencias: {report.count(CheckStatus.WARNED)} · "
        f"errores: {report.count(CheckStatus.FAILED)}"
    )


def report_path(output_dir: Path, report: QualityReport, extension: str) -> Path:
    """Un archivo por ejecución: ``<suite>_<AAAAMMDDTHHMMSSZ>.<ext>``."""
    timestamp = report.run_at.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return Path(output_dir) / f"{report.suite_name}_{timestamp}.{extension}"


def write_text(path: Path, content: str) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return str(path)
