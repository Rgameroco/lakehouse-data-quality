"""Suite de calidad: un conjunto con nombre de checks que se evalúan juntos."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Dict, FrozenSet, Tuple

from .checks import Check, merge_required_columns
from .errors import InvalidSuiteError
from .results import QualityReport
from .table import Dataset


@dataclass(frozen=True)
class QualitySuite:
    """Raíz del agregado: los checks que deciden si un lote de datos es confiable."""

    name: str
    checks: Tuple[Check, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "checks", tuple(self.checks))
        if not self.name:
            raise InvalidSuiteError("La suite necesita un nombre.")
        if not self.checks:
            raise InvalidSuiteError(f"La suite '{self.name}' no tiene checks.")
        self._ensure_unique_check_names()

    def required_columns(self) -> Dict[str, FrozenSet[str]]:
        """Tablas que hay que leer y, de cada una, solo las columnas que se usan."""
        return merge_required_columns(check.required_columns() for check in self.checks)

    def evaluate(self, dataset: Dataset) -> QualityReport:
        results = tuple(check.evaluate(dataset) for check in self.checks)
        return QualityReport(suite_name=self.name, run_at=dataset.evaluated_at, results=results)

    def _ensure_unique_check_names(self) -> None:
        repeated = sorted(name for name, count in Counter(c.name for c in self.checks).items() if count > 1)
        if repeated:
            raise InvalidSuiteError(f"Hay checks con nombre repetido: {', '.join(repeated)}.")
