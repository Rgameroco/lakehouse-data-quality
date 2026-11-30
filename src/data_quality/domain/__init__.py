"""Capa de dominio: checks, resultados y reglas de decisión, sin dependencias externas."""
from .checks import (
    AcceptedValues,
    Check,
    Freshness,
    NotNull,
    NumericRange,
    ReferentialIntegrity,
    RegexMatch,
    RowCount,
    Unique,
)
from .errors import (
    DataQualityError,
    DataShapeError,
    InvalidCheckError,
    InvalidSuiteError,
    MissingColumnError,
    MissingTableError,
)
from .results import CheckMetric, CheckResult, CheckStatus, CheckTrend, Decision, QualityReport, Severity
from .suite import QualitySuite
from .table import Dataset, TableData

__all__ = [
    "AcceptedValues",
    "Check",
    "Freshness",
    "NotNull",
    "NumericRange",
    "ReferentialIntegrity",
    "RegexMatch",
    "RowCount",
    "Unique",
    "DataQualityError",
    "DataShapeError",
    "InvalidCheckError",
    "InvalidSuiteError",
    "MissingColumnError",
    "MissingTableError",
    "CheckMetric",
    "CheckResult",
    "CheckStatus",
    "CheckTrend",
    "Decision",
    "QualityReport",
    "Severity",
    "QualitySuite",
    "Dataset",
    "TableData",
]
