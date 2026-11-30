"""Datos de prueba compartidos: instante fijo, constructores de tablas y dataset sintético."""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Sequence

import pytest

from data_quality.adapters.sample.synthetic_silver import write_sample_silver
from data_quality.domain import CheckResult, Dataset, QualityReport, Severity, TableData

REPO_ROOT = Path(__file__).resolve().parent.parent
SILVER_SUITE = REPO_ROOT / "suites" / "silver_procurement.yml"
REFERENCE_DATE = dt.date(2026, 11, 29)
EVALUATED_AT = dt.datetime(2026, 11, 29, 12, 0, tzinfo=dt.timezone.utc)


@pytest.fixture
def evaluated_at() -> dt.datetime:
    return EVALUATED_AT


@pytest.fixture
def make_dataset() -> Callable[..., Dataset]:
    """Construye un Dataset a partir de filas: make_dataset(contracts=[{...}, ...])."""

    def _make(evaluated_at: dt.datetime = EVALUATED_AT, **tables: Sequence[Mapping[str, Any]]) -> Dataset:
        data = {name: TableData.from_rows(name, rows) for name, rows in tables.items()}
        return Dataset(tables=data, evaluated_at=evaluated_at)

    return _make


@pytest.fixture
def make_result() -> Callable[..., CheckResult]:
    """Construye un CheckResult válido; cada test cambia solo lo que le importa."""

    def _make(**overrides: Any) -> CheckResult:
        defaults: Dict[str, Any] = dict(
            check_name="contracts_award_exists",
            check_kind="referential_integrity",
            table="contracts",
            description="(ocid, award_id) existe en awards(ocid, award_id)",
            severity=Severity.ERROR,
            passed=True,
            failing_rows=0,
            total_rows=5,
        )
        defaults.update(overrides)
        return CheckResult(**defaults)

    return _make


@pytest.fixture
def make_report(make_result) -> Callable[..., QualityReport]:
    def _make(results: List[CheckResult] = None, run_at: dt.datetime = EVALUATED_AT) -> QualityReport:
        return QualityReport(
            suite_name="silver_procurement",
            run_at=run_at,
            results=tuple(results if results is not None else [make_result()]),
        )

    return _make


@pytest.fixture
def sample_silver_dir(tmp_path: Path) -> Path:
    """Dataset silver sintético (con defectos) escrito en Parquet particionado."""
    output_dir = tmp_path / "silver"
    write_sample_silver(output_dir, REFERENCE_DATE, with_defects=True)
    return output_dir


@pytest.fixture
def clean_silver_dir(tmp_path: Path) -> Path:
    output_dir = tmp_path / "silver_clean"
    write_sample_silver(output_dir, REFERENCE_DATE, with_defects=False)
    return output_dir
