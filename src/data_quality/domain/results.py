"""Resultados de calidad: severidad, resultado por check, reporte y tendencia.

La regla de negocio central vive en ``QualityReport.decision``: un solo check
con severidad ``error`` que falla basta para bloquear el refresco de gold.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from enum import Enum
from typing import Optional, Tuple


class Severity(str, Enum):
    """Qué tan grave es que el check falle."""

    WARN = "warn"
    ERROR = "error"


class CheckStatus(str, Enum):
    """Estado de un check después de evaluarlo."""

    PASSED = "passed"
    WARNED = "warned"
    FAILED = "failed"


class Decision(str, Enum):
    """Decisión global sobre los datos evaluados."""

    PASS = "pass"
    WARN = "warn"
    BLOCK = "block"


@dataclass(frozen=True)
class CheckResult:
    """Resultado de evaluar un check sobre el dataset."""

    check_name: str
    check_kind: str
    table: str
    description: str
    severity: Severity
    passed: bool
    failing_rows: int
    total_rows: int
    failing_sample: Tuple[str, ...] = ()
    details: str = ""
    row_level: bool = True

    @property
    def status(self) -> CheckStatus:
        if self.passed:
            return CheckStatus.PASSED
        if self.severity is Severity.WARN:
            return CheckStatus.WARNED
        return CheckStatus.FAILED

    @property
    def failure_rate(self) -> float:
        """Proporción de filas que fallan (0.0 si la tabla está vacía)."""
        if self.total_rows == 0:
            return 0.0
        return self.failing_rows / self.total_rows


@dataclass(frozen=True)
class QualityReport:
    """Todos los resultados de una ejecución de la suite."""

    suite_name: str
    run_at: dt.datetime
    results: Tuple[CheckResult, ...]

    @property
    def decision(self) -> Decision:
        """BLOCK si falla algún check de error; WARN si solo fallan advertencias."""
        statuses = {result.status for result in self.results}
        if CheckStatus.FAILED in statuses:
            return Decision.BLOCK
        if CheckStatus.WARNED in statuses:
            return Decision.WARN
        return Decision.PASS

    def results_with_status(self, status: CheckStatus) -> Tuple[CheckResult, ...]:
        return tuple(result for result in self.results if result.status is status)

    def count(self, status: CheckStatus) -> int:
        return len(self.results_with_status(status))

    @property
    def failed_results(self) -> Tuple[CheckResult, ...]:
        """Checks que no pasaron, primero los de error y luego las advertencias."""
        return self.results_with_status(CheckStatus.FAILED) + self.results_with_status(CheckStatus.WARNED)


@dataclass(frozen=True)
class CheckMetric:
    """Métrica de un check en una ejecución: el punto que guarda el historial."""

    run_at: dt.datetime
    suite_name: str
    check_name: str
    passed: bool
    failing_rows: int
    total_rows: int

    @classmethod
    def from_result(cls, report: QualityReport, result: CheckResult) -> "CheckMetric":
        return cls(
            run_at=report.run_at,
            suite_name=report.suite_name,
            check_name=result.check_name,
            passed=result.passed,
            failing_rows=result.failing_rows,
            total_rows=result.total_rows,
        )

    @property
    def failure_rate(self) -> float:
        if self.total_rows == 0:
            return 0.0
        return self.failing_rows / self.total_rows


@dataclass(frozen=True)
class CheckTrend:
    """Evolución de un check a lo largo de varias ejecuciones (de la más antigua a la última)."""

    check_name: str
    points: Tuple[CheckMetric, ...]

    @property
    def latest(self) -> Optional[CheckMetric]:
        return self.points[-1] if self.points else None

    @property
    def failing_rows_change(self) -> int:
        """Diferencia de filas con falla entre la primera y la última ejecución."""
        if len(self.points) < 2:
            return 0
        return self.points[-1].failing_rows - self.points[0].failing_rows
