"""Adaptador: historial de resultados en un archivo JSON Lines local (una línea por check y ejecución).

Es de solo agregado (append-only): nunca reescribe ejecuciones anteriores.
En AWS, el mismo formato se puede dejar en S3 y consultar con Athena.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any, Dict, Iterator, List

from ...domain import CheckMetric, QualityReport


class JsonlHistoryStore:
    """Implementa el puerto ``ResultsHistory``."""

    def __init__(self, path: Path) -> None:
        self._path = Path(path)

    def record(self, report: QualityReport) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as file:
            for result in report.results:
                metric = CheckMetric.from_result(report, result)
                file.write(json.dumps(_metric_to_dict(metric), ensure_ascii=False) + "\n")

    def metrics_for(self, check_name: str) -> List[CheckMetric]:
        return [metric for metric in self._read_all() if metric.check_name == check_name]

    def _read_all(self) -> Iterator[CheckMetric]:
        if not self._path.exists():
            return
        with self._path.open(encoding="utf-8") as file:
            for line_number, line in enumerate(file, start=1):
                if line.strip():
                    yield self._parse_line(line, line_number)

    def _parse_line(self, line: str, line_number: int) -> CheckMetric:
        try:
            return _metric_from_dict(json.loads(line))
        except (ValueError, KeyError, TypeError) as error:
            raise ValueError(f"Línea {line_number} inválida en el historial {self._path}: {error}") from error


def _metric_to_dict(metric: CheckMetric) -> Dict[str, Any]:
    return {
        "run_at": metric.run_at.isoformat(),
        "suite": metric.suite_name,
        "check": metric.check_name,
        "passed": metric.passed,
        "failing_rows": metric.failing_rows,
        "total_rows": metric.total_rows,
    }


def _metric_from_dict(data: Dict[str, Any]) -> CheckMetric:
    return CheckMetric(
        run_at=dt.datetime.fromisoformat(data["run_at"]),
        suite_name=data["suite"],
        check_name=data["check"],
        passed=bool(data["passed"]),
        failing_rows=int(data["failing_rows"]),
        total_rows=int(data["total_rows"]),
    )
