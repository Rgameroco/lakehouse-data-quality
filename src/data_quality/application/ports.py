"""Puertos: contratos que la capa de aplicación necesita del mundo exterior.

Los adaptadores (YAML, Parquet, Markdown, Slack, SNS, JSONL) implementan estas
interfaces. Así el caso de uso se prueba con dobles en memoria, sin disco ni AWS.
"""
from __future__ import annotations

from typing import AbstractSet, List, Optional, Protocol

from ..domain import CheckMetric, QualityReport, QualitySuite, TableData


class SuiteLoader(Protocol):
    """Obtiene la definición de la suite (por ejemplo, desde un archivo YAML)."""

    def load(self, location: str) -> QualitySuite:
        """Lanza ``InvalidSuiteError`` con un mensaje claro si la definición no es válida."""
        ...


class TableReader(Protocol):
    """Lee una tabla del lakehouse."""

    def read(self, table: str, columns: AbstractSet[str]) -> Optional[TableData]:
        """Devuelve solo las columnas pedidas que existan, o ``None`` si la tabla no existe."""
        ...


class ReportWriter(Protocol):
    """Publica el reporte en algún formato (Markdown, JSON, HTML)."""

    def write(self, report: QualityReport) -> str:
        """Escribe el reporte y devuelve su ubicación."""
        ...


class Notifier(Protocol):
    """Avisa a las personas responsables cuando los datos no pasan."""

    def notify(self, report: QualityReport) -> None:
        ...


class ResultsHistory(Protocol):
    """Historial de resultados, para ver la tendencia de cada check entre ejecuciones."""

    def record(self, report: QualityReport) -> None:
        ...

    def metrics_for(self, check_name: str) -> List[CheckMetric]:
        """Todas las métricas guardadas del check, en cualquier orden."""
        ...
