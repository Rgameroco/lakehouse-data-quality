"""Caso de uso: evaluar una suite de calidad sobre las tablas del lakehouse."""
from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from ..domain import Dataset, Decision, QualityReport, QualitySuite, TableData
from .ports import Notifier, ReportWriter, ResultsHistory, SuiteLoader, TableReader

log = logging.getLogger(__name__)

Clock = Callable[[], dt.datetime]


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


@dataclass(frozen=True)
class QualityRun:
    """Resultado de la ejecución: el reporte, dónde se publicó y qué alertas fallaron."""

    report: QualityReport
    report_locations: Tuple[str, ...]
    notification_failures: Tuple[str, ...] = ()

    @property
    def decision(self) -> Decision:
        return self.report.decision


class RunQualitySuite:
    def __init__(
        self,
        suite_loader: SuiteLoader,
        table_reader: TableReader,
        report_writers: Sequence[ReportWriter] = (),
        notifiers: Sequence[Notifier] = (),
        history: Optional[ResultsHistory] = None,
        clock: Clock = utc_now,
    ) -> None:
        self._suite_loader = suite_loader
        self._table_reader = table_reader
        self._report_writers = tuple(report_writers)
        self._notifiers = tuple(notifiers)
        self._history = history
        self._clock = clock

    def execute(self, suite_location: str) -> QualityRun:
        """Carga la suite, lee solo las columnas necesarias, evalúa y publica el resultado.

        Las alertas se envían solo si la decisión no es PASS. Si una alerta falla,
        se registra pero no cambia la decisión: la compuerta depende de los datos,
        no de la disponibilidad de Slack o SNS.
        """
        suite = self._suite_loader.load(suite_location)
        report = suite.evaluate(self._read_dataset(suite))
        locations = tuple(writer.write(report) for writer in self._report_writers)
        if self._history is not None:
            self._history.record(report)
        failures = self._notify(report) if report.decision is not Decision.PASS else ()
        return QualityRun(report=report, report_locations=locations, notification_failures=failures)

    def _read_dataset(self, suite: QualitySuite) -> Dataset:
        tables: Dict[str, TableData] = {}
        for table, columns in suite.required_columns().items():
            data = self._table_reader.read(table, columns)
            if data is not None:
                tables[table] = data
        return Dataset(tables=tables, evaluated_at=self._clock())

    def _notify(self, report: QualityReport) -> Tuple[str, ...]:
        failures: List[str] = []
        for notifier in self._notifiers:
            try:
                notifier.notify(report)
            except Exception as error:  # noqa: BLE001 - una alerta caída no debe ocultar el resultado
                failure = f"{type(notifier).__name__}: {error}"
                log.warning("No se pudo enviar la alerta (%s)", failure)
                failures.append(failure)
        return tuple(failures)
