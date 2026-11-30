"""Texto de las alertas: el mismo contenido para Slack, SNS (correo) o cualquier canal."""
from __future__ import annotations

from typing import List

from ...domain import CheckResult, QualityReport
from ..reports.presentation import (
    DECISION_LABELS,
    STATUS_LABELS,
    format_failing_rows,
    format_run_at,
    format_sample,
    summary_line,
)

MAX_LISTED_CHECKS = 10
SNS_SUBJECT_LIMIT = 100


def build_alert_subject(report: QualityReport) -> str:
    subject = f"[{report.decision.value.upper()}] Calidad de datos: {report.suite_name}"
    return subject[:SNS_SUBJECT_LIMIT]


def build_alert_text(report: QualityReport, max_listed_checks: int = MAX_LISTED_CHECKS) -> str:
    failed = report.failed_results
    lines: List[str] = [
        f"Suite {report.suite_name} ({format_run_at(report.run_at)})",
        DECISION_LABELS[report.decision],
        summary_line(report),
    ]
    lines.extend(_failed_check_line(result) for result in failed[:max_listed_checks])
    if len(failed) > max_listed_checks:
        lines.append(f"... y {len(failed) - max_listed_checks} checks más con fallas.")
    return "\n".join(lines)


def _failed_check_line(result: CheckResult) -> str:
    line = f"- [{STATUS_LABELS[result.status]}] {result.check_name} ({result.table}): {format_failing_rows(result)}"
    if result.failing_sample:
        line += f". Muestra: {format_sample(result)}"
    if result.details:
        line += f". {result.details}"
    return line
