"""Tipos de check: reglas declarativas que se evalúan sobre un ``Dataset``.

Cada check es un objeto de valor inmutable. Sabe qué columnas necesita y cómo
medirse, pero no sabe de dónde vienen los datos ni cómo se reporta el resultado.
Los valores nulos solo los evalúa ``NotNull``; el resto de reglas los ignora,
igual que las restricciones de SQL.
"""
from __future__ import annotations

import datetime as dt
import math
import re
from abc import ABC, abstractmethod
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Dict, FrozenSet, Iterable, List, Optional, Sequence, Tuple

from .errors import DataShapeError, InvalidCheckError
from .results import CheckResult, Severity
from .table import Dataset, Key

SAMPLE_SIZE = 5


@dataclass(frozen=True)
class Measurement:
    """Lo que midió un check, antes de convertirse en ``CheckResult``."""

    passed: bool
    failing_rows: int
    total_rows: int
    sample: Tuple[str, ...] = ()
    details: str = ""

    @classmethod
    def from_failures(cls, failures: Sequence[Any], total_rows: int) -> "Measurement":
        """Para reglas por fila: pasa si ninguna fila falla."""
        return cls(
            passed=not failures,
            failing_rows=len(failures),
            total_rows=total_rows,
            sample=distinct_sample(failures),
        )


@dataclass(frozen=True)
class Check(ABC):
    """Base de todos los checks: nombre, tabla evaluada y severidad."""

    name: str
    table: str
    severity: Severity

    kind = ""
    row_level = True

    def __post_init__(self) -> None:
        _require(bool(self.name), "cada check necesita un nombre.")
        _require(bool(self.table), f"el check '{self.name}' necesita una tabla.")
        _require(isinstance(self.severity, Severity), f"el check '{self.name}' tiene una severidad inválida.")

    @abstractmethod
    def describe(self) -> str:
        """Regla en lenguaje natural, para los reportes."""

    @abstractmethod
    def _measure(self, dataset: Dataset) -> Measurement:
        """Mide el dataset; puede lanzar ``DataShapeError``."""

    def required_columns(self) -> Dict[str, FrozenSet[str]]:
        """Columnas que hay que leer, por tabla (permite leer Parquet de forma selectiva)."""
        return {self.table: frozenset(self._own_columns())}

    def _own_columns(self) -> Tuple[str, ...]:
        return ()

    def evaluate(self, dataset: Dataset) -> CheckResult:
        """Evalúa el check. Si faltan tablas o columnas, el check falla (no se ignora)."""
        try:
            measurement = self._measure(dataset)
        except DataShapeError as error:
            measurement = Measurement(passed=False, failing_rows=0, total_rows=0, details=str(error))
        return CheckResult(
            check_name=self.name,
            check_kind=self.kind,
            table=self.table,
            description=self.describe(),
            severity=self.severity,
            passed=measurement.passed,
            failing_rows=measurement.failing_rows,
            total_rows=measurement.total_rows,
            failing_sample=measurement.sample,
            details=measurement.details,
            row_level=self.row_level,
        )


@dataclass(frozen=True)
class NotNull(Check):
    """La columna no puede tener valores nulos."""

    column: str

    kind = "not_null"

    def describe(self) -> str:
        return f"{self.column} no es nulo"

    def _own_columns(self) -> Tuple[str, ...]:
        return (self.column,)

    def _measure(self, dataset: Dataset) -> Measurement:
        values = dataset.table(self.table).column(self.column)
        null_positions = [f"fila {index}" for index, value in enumerate(values) if is_null(value)]
        return Measurement.from_failures(null_positions, len(values))


@dataclass(frozen=True)
class Unique(Check):
    """La combinación de columnas no se repite (las claves con nulos se ignoran)."""

    columns: Tuple[str, ...]

    kind = "unique"

    def __post_init__(self) -> None:
        super().__post_init__()
        object.__setattr__(self, "columns", tuple(self.columns))
        _require(bool(self.columns), f"el check '{self.name}' necesita al menos una columna.")

    def describe(self) -> str:
        return f"({', '.join(self.columns)}) es única"

    def _own_columns(self) -> Tuple[str, ...]:
        return self.columns

    def _measure(self, dataset: Dataset) -> Measurement:
        table = dataset.table(self.table)
        keys = [key for key in table.keys(self.columns) if not has_null(key)]
        occurrences = Counter(keys)
        duplicated = [key for key in keys if occurrences[key] > 1]
        return Measurement.from_failures(duplicated, table.row_count)


@dataclass(frozen=True)
class AcceptedValues(Check):
    """Los valores de la columna pertenecen a un conjunto cerrado."""

    column: str
    accepted: FrozenSet[Any]

    kind = "accepted_values"

    def __post_init__(self) -> None:
        super().__post_init__()
        object.__setattr__(self, "accepted", frozenset(self.accepted))
        _require(bool(self.accepted), f"el check '{self.name}' necesita al menos un valor aceptado.")

    def describe(self) -> str:
        accepted = ", ".join(sorted(str(value) for value in self.accepted))
        return f"{self.column} en [{accepted}]"

    def _own_columns(self) -> Tuple[str, ...]:
        return (self.column,)

    def _measure(self, dataset: Dataset) -> Measurement:
        values = dataset.table(self.table).column(self.column)
        unexpected = [value for value in values if not is_null(value) and value not in self.accepted]
        return Measurement.from_failures(unexpected, len(values))


@dataclass(frozen=True)
class NumericRange(Check):
    """Los valores numéricos están dentro de un rango (límites inclusivos)."""

    column: str
    min_value: Optional[float] = None
    max_value: Optional[float] = None

    kind = "numeric_range"

    def __post_init__(self) -> None:
        super().__post_init__()
        _require(
            self.min_value is not None or self.max_value is not None,
            f"el check '{self.name}' necesita un mínimo, un máximo o ambos.",
        )
        _require(
            self.min_value is None or self.max_value is None or self.min_value <= self.max_value,
            f"en el check '{self.name}' el mínimo es mayor que el máximo.",
        )

    def describe(self) -> str:
        if self.max_value is None:
            return f"{self.column} >= {self.min_value:g}"
        if self.min_value is None:
            return f"{self.column} <= {self.max_value:g}"
        return f"{self.min_value:g} <= {self.column} <= {self.max_value:g}"

    def _own_columns(self) -> Tuple[str, ...]:
        return (self.column,)

    def _measure(self, dataset: Dataset) -> Measurement:
        values = dataset.table(self.table).column(self.column)
        out_of_range = [value for value in values if not is_null(value) and not self._is_within_range(value)]
        return Measurement.from_failures(out_of_range, len(values))

    def _is_within_range(self, value: Any) -> bool:
        if not _is_number(value):
            return False
        above_min = self.min_value is None or value >= self.min_value
        below_max = self.max_value is None or value <= self.max_value
        return above_min and below_max


@dataclass(frozen=True)
class RegexMatch(Check):
    """El valor completo cumple una expresión regular (por ejemplo, un RUC de 11 dígitos)."""

    column: str
    pattern: str

    kind = "regex"

    def __post_init__(self) -> None:
        super().__post_init__()
        try:
            re.compile(self.pattern)
        except re.error as error:
            raise InvalidCheckError(f"El patrón del check '{self.name}' no es válido: {error}.") from error

    def describe(self) -> str:
        return f"{self.column} cumple {self.pattern}"

    def _own_columns(self) -> Tuple[str, ...]:
        return (self.column,)

    def _measure(self, dataset: Dataset) -> Measurement:
        values = dataset.table(self.table).column(self.column)
        regex = re.compile(self.pattern)
        mismatches = [value for value in values if not is_null(value) and not regex.fullmatch(str(value))]
        return Measurement.from_failures(mismatches, len(values))


@dataclass(frozen=True)
class Freshness(Check):
    """El dato más reciente de una columna de fecha no es más antiguo que ``max_age``."""

    column: str
    max_age: dt.timedelta

    kind = "freshness"
    row_level = False

    def __post_init__(self) -> None:
        super().__post_init__()
        _require(self.max_age > dt.timedelta(0), f"el check '{self.name}' necesita una antigüedad máxima positiva.")

    def describe(self) -> str:
        return f"max({self.column}) con antigüedad <= {format_duration(self.max_age)}"

    def _own_columns(self) -> Tuple[str, ...]:
        return (self.column,)

    def _measure(self, dataset: Dataset) -> Measurement:
        values = dataset.table(self.table).column(self.column)
        timestamps = [timestamp for timestamp in map(parse_timestamp, values) if timestamp is not None]
        if not timestamps:
            return Measurement(passed=False, failing_rows=0, total_rows=len(values), details="No hay fechas válidas.")
        newest = max(timestamps)
        age = dataset.evaluated_at - newest
        return Measurement(
            passed=age <= self.max_age,
            failing_rows=0,
            total_rows=len(values),
            details=f"Dato más reciente: {newest.isoformat()} (antigüedad {format_duration(age)}).",
        )


@dataclass(frozen=True)
class RowCount(Check):
    """La tabla tiene una cantidad de filas dentro de un umbral."""

    min_rows: int = 0
    max_rows: Optional[int] = None

    kind = "row_count"
    row_level = False

    def __post_init__(self) -> None:
        super().__post_init__()
        _require(self.min_rows >= 0, f"en el check '{self.name}' el mínimo de filas no puede ser negativo.")
        _require(
            self.max_rows is None or self.max_rows >= self.min_rows,
            f"en el check '{self.name}' el máximo de filas es menor que el mínimo.",
        )

    def describe(self) -> str:
        if self.max_rows is None:
            return f"filas >= {self.min_rows}"
        return f"{self.min_rows} <= filas <= {self.max_rows}"

    def _measure(self, dataset: Dataset) -> Measurement:
        rows = dataset.table(self.table).row_count
        within = rows >= self.min_rows and (self.max_rows is None or rows <= self.max_rows)
        return Measurement(passed=within, failing_rows=0, total_rows=rows, details=f"Filas: {rows}.")


@dataclass(frozen=True)
class ReferentialIntegrity(Check):
    """Cada clave de la tabla hija existe en la tabla de referencia (las claves con nulos se ignoran)."""

    columns: Tuple[str, ...]
    reference_table: str
    reference_columns: Tuple[str, ...]

    kind = "referential_integrity"

    def __post_init__(self) -> None:
        super().__post_init__()
        object.__setattr__(self, "columns", tuple(self.columns))
        object.__setattr__(self, "reference_columns", tuple(self.reference_columns))
        _require(bool(self.columns), f"el check '{self.name}' necesita al menos una columna.")
        _require(bool(self.reference_table), f"el check '{self.name}' necesita una tabla de referencia.")
        _require(
            len(self.columns) == len(self.reference_columns),
            f"en el check '{self.name}' las columnas y las columnas de referencia no coinciden en cantidad.",
        )

    def describe(self) -> str:
        return (
            f"({', '.join(self.columns)}) existe en "
            f"{self.reference_table}({', '.join(self.reference_columns)})"
        )

    def required_columns(self) -> Dict[str, FrozenSet[str]]:
        own = {self.table: frozenset(self.columns)}
        reference = {self.reference_table: frozenset(self.reference_columns)}
        return merge_required_columns([own, reference])

    def _measure(self, dataset: Dataset) -> Measurement:
        child = dataset.table(self.table)
        known_keys = set(dataset.table(self.reference_table).keys(self.reference_columns))
        orphans = [key for key in child.keys(self.columns) if not has_null(key) and key not in known_keys]
        return Measurement.from_failures(orphans, child.row_count)


def merge_required_columns(requirements: Iterable[Dict[str, FrozenSet[str]]]) -> Dict[str, FrozenSet[str]]:
    """Une los requerimientos de columnas de varios checks, por tabla."""
    merged: Dict[str, FrozenSet[str]] = {}
    for requirement in requirements:
        for table, columns in requirement.items():
            merged[table] = merged.get(table, frozenset()) | columns
    return merged


def is_null(value: Any) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


def has_null(key: Key) -> bool:
    return any(is_null(value) for value in key)


def distinct_sample(values: Sequence[Any], size: int = SAMPLE_SIZE) -> Tuple[str, ...]:
    """Primeros valores distintos, como texto, para mostrar ejemplos en el reporte."""
    sample: List[str] = []
    for value in values:
        text = format_value(value)
        if text not in sample:
            sample.append(text)
        if len(sample) == size:
            break
    return tuple(sample)


def format_value(value: Any) -> str:
    if isinstance(value, tuple):
        return "(" + ", ".join(format_value(item) for item in value) + ")"
    if is_null(value):
        return "null"
    return str(value)


def parse_timestamp(value: Any) -> Optional[dt.datetime]:
    """Convierte fechas ISO 8601 (texto, date o datetime) a datetime en UTC.

    Una fecha sin zona horaria se interpreta como UTC. Devuelve ``None`` si no se puede leer.
    """
    if is_null(value):
        return None
    if isinstance(value, dt.datetime):
        return _as_utc(value)
    if isinstance(value, dt.date):
        return dt.datetime(value.year, value.month, value.day, tzinfo=dt.timezone.utc)
    try:
        return _as_utc(dt.datetime.fromisoformat(str(value).replace("Z", "+00:00")))
    except ValueError:
        return None


def format_duration(duration: dt.timedelta) -> str:
    """Duración legible: '3 d', '5 h' o '2 d 4 h'."""
    total_hours = int(duration.total_seconds() // 3600)
    days, hours = divmod(total_hours, 24)
    if days and hours:
        return f"{days} d {hours} h"
    if days:
        return f"{days} d"
    return f"{hours} h"


def _as_utc(value: dt.datetime) -> dt.datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=dt.timezone.utc)
    return value.astimezone(dt.timezone.utc)


def _is_number(value: Any) -> bool:
    """Enteros, floats y ``Decimal`` finitos (Parquet devuelve ``Decimal`` en columnas decimal)."""
    if isinstance(value, bool):
        return False
    if isinstance(value, Decimal):
        return value.is_finite()
    return isinstance(value, (int, float))


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise InvalidCheckError(message[0].upper() + message[1:])
