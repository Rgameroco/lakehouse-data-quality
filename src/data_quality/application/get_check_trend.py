"""Caso de uso: ver cómo evoluciona un check a lo largo de las ejecuciones."""
from __future__ import annotations

from ..domain import CheckTrend
from .ports import ResultsHistory

DEFAULT_LAST_RUNS = 10


class GetCheckTrend:
    def __init__(self, history: ResultsHistory) -> None:
        self._history = history

    def execute(self, check_name: str, last_runs: int = DEFAULT_LAST_RUNS) -> CheckTrend:
        """Devuelve las últimas ``last_runs`` métricas del check, de la más antigua a la más reciente."""
        if last_runs <= 0:
            raise ValueError("last_runs debe ser mayor que cero.")
        metrics = sorted(self._history.metrics_for(check_name), key=lambda metric: metric.run_at)
        return CheckTrend(check_name=check_name, points=tuple(metrics[-last_runs:]))
