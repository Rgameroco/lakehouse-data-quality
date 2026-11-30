"""Traduce una suite declarada como diccionario (YAML ya leído) a objetos del dominio.

Es la única pieza que conoce el formato de configuración. Cada error indica el
archivo, la posición y el nombre del check, para que corregirlo tome segundos.
"""
from __future__ import annotations

import datetime as dt
from typing import Any, Callable, Dict, FrozenSet, List, Mapping, Optional, Tuple

from ...domain import (
    AcceptedValues,
    Check,
    Freshness,
    InvalidSuiteError,
    NotNull,
    NumericRange,
    QualitySuite,
    ReferentialIntegrity,
    RegexMatch,
    RowCount,
    Severity,
    Unique,
)

DEFAULT_SEVERITY = Severity.ERROR
COMMON_KEYS = frozenset({"name", "type", "table", "severity"})


class CheckSpec:
    """Vista de un check del YAML con lectores de campos que validan el tipo."""

    def __init__(self, raw: Mapping[str, Any]) -> None:
        self._raw = raw

    def text(self, key: str) -> str:
        value = self._raw.get(key)
        if not isinstance(value, str) or not value.strip():
            raise InvalidSuiteError(f"el campo '{key}' es obligatorio y debe ser texto.")
        return value

    def optional_number(self, key: str) -> Optional[float]:
        value = self._raw.get(key)
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise InvalidSuiteError(f"el campo '{key}' debe ser un número.")
        return value

    def optional_integer(self, key: str) -> Optional[int]:
        value = self.optional_number(key)
        if value is not None and not isinstance(value, int):
            raise InvalidSuiteError(f"el campo '{key}' debe ser un número entero.")
        return value

    def columns(self, single_key: str = "column", list_key: str = "columns") -> Tuple[str, ...]:
        """Acepta ``column: x`` o ``columns: [x, y]`` (claves compuestas)."""
        if (single_key in self._raw) == (list_key in self._raw):
            raise InvalidSuiteError(f"indica '{single_key}' o '{list_key}' (solo uno de los dos).")
        if single_key in self._raw:
            return (self.text(single_key),)
        return self._text_list(list_key)

    def values(self, key: str) -> FrozenSet[Any]:
        value = self._raw.get(key)
        if not isinstance(value, list) or not value:
            raise InvalidSuiteError(f"el campo '{key}' debe ser una lista no vacía.")
        return frozenset(value)

    def nested(self, key: str) -> "CheckSpec":
        value = self._raw.get(key)
        if not isinstance(value, dict):
            raise InvalidSuiteError(f"el campo '{key}' debe ser un objeto (por ejemplo, table y column).")
        return CheckSpec(value)

    def severity(self) -> Severity:
        value = self._raw.get("severity", DEFAULT_SEVERITY.value)
        valid = [severity.value for severity in Severity]
        if value not in valid:
            raise InvalidSuiteError(f"severidad '{value}' no válida. Usa: {', '.join(valid)}.")
        return Severity(value)

    def max_age(self) -> dt.timedelta:
        hours = self.optional_number("max_age_hours")
        days = self.optional_number("max_age_days")
        if (hours is None) == (days is None):
            raise InvalidSuiteError("indica 'max_age_hours' o 'max_age_days' (solo uno de los dos).")
        return dt.timedelta(hours=hours) if hours is not None else dt.timedelta(days=days)

    def _text_list(self, key: str) -> Tuple[str, ...]:
        value = self._raw.get(key)
        if not isinstance(value, list) or not value or not all(isinstance(item, str) for item in value):
            raise InvalidSuiteError(f"el campo '{key}' debe ser una lista no vacía de textos.")
        return tuple(value)


CheckBuilder = Callable[[str, str, Severity, CheckSpec], Check]


def _not_null(name: str, table: str, severity: Severity, spec: CheckSpec) -> Check:
    return NotNull(name, table, severity, column=spec.text("column"))


def _unique(name: str, table: str, severity: Severity, spec: CheckSpec) -> Check:
    return Unique(name, table, severity, columns=spec.columns())


def _accepted_values(name: str, table: str, severity: Severity, spec: CheckSpec) -> Check:
    return AcceptedValues(name, table, severity, column=spec.text("column"), accepted=spec.values("values"))


def _numeric_range(name: str, table: str, severity: Severity, spec: CheckSpec) -> Check:
    return NumericRange(
        name, table, severity,
        column=spec.text("column"),
        min_value=spec.optional_number("min"),
        max_value=spec.optional_number("max"),
    )


def _regex(name: str, table: str, severity: Severity, spec: CheckSpec) -> Check:
    return RegexMatch(name, table, severity, column=spec.text("column"), pattern=spec.text("pattern"))


def _freshness(name: str, table: str, severity: Severity, spec: CheckSpec) -> Check:
    return Freshness(name, table, severity, column=spec.text("column"), max_age=spec.max_age())


def _row_count(name: str, table: str, severity: Severity, spec: CheckSpec) -> Check:
    return RowCount(
        name, table, severity,
        min_rows=spec.optional_integer("min") or 0,
        max_rows=spec.optional_integer("max"),
    )


def _referential_integrity(name: str, table: str, severity: Severity, spec: CheckSpec) -> Check:
    reference = spec.nested("reference")
    return ReferentialIntegrity(
        name, table, severity,
        columns=spec.columns(),
        reference_table=reference.text("table"),
        reference_columns=reference.columns(),
    )


# Tipo de check → (constructor, campos propios permitidos además de los comunes).
CHECK_TYPES: Dict[str, Tuple[CheckBuilder, FrozenSet[str]]] = {
    "not_null": (_not_null, frozenset({"column"})),
    "unique": (_unique, frozenset({"column", "columns"})),
    "accepted_values": (_accepted_values, frozenset({"column", "values"})),
    "numeric_range": (_numeric_range, frozenset({"column", "min", "max"})),
    "regex": (_regex, frozenset({"column", "pattern"})),
    "freshness": (_freshness, frozenset({"column", "max_age_hours", "max_age_days"})),
    "row_count": (_row_count, frozenset({"min", "max"})),
    "referential_integrity": (_referential_integrity, frozenset({"column", "columns", "reference"})),
}


def parse_suite(document: Any, source: str = "suite") -> QualitySuite:
    """Convierte el documento en una ``QualitySuite`` o lanza ``InvalidSuiteError``."""
    try:
        return _parse_document(document)
    except InvalidSuiteError as error:
        raise InvalidSuiteError(f"{source}: {error}") from error


def _parse_document(document: Any) -> QualitySuite:
    if not isinstance(document, dict):
        raise InvalidSuiteError("el archivo debe ser un objeto con las claves 'suite' y 'checks'.")
    name = CheckSpec(document).text("suite")
    raw_checks = document.get("checks")
    if not isinstance(raw_checks, list) or not raw_checks:
        raise InvalidSuiteError("'checks' debe ser una lista con al menos un check.")
    checks = [_parse_check(raw, position) for position, raw in enumerate(raw_checks, start=1)]
    return QualitySuite(name=name, checks=tuple(checks))


def _parse_check(raw: Any, position: int) -> Check:
    label = f"check #{position}"
    try:
        if not isinstance(raw, dict):
            raise InvalidSuiteError("debe ser un objeto con 'name', 'type' y 'table'.")
        label = f"check #{position} ('{raw.get('name', 'sin nombre')}')"
        return _build_check(raw)
    except InvalidSuiteError as error:
        raise InvalidSuiteError(f"{label}: {_lowercase_first(str(error))}") from error


def _build_check(raw: Dict[str, Any]) -> Check:
    spec = CheckSpec(raw)
    builder, own_keys = _check_type(spec.text("type"))
    _reject_unknown_keys(raw, own_keys)
    return builder(spec.text("name"), spec.text("table"), spec.severity(), spec)


def _check_type(kind: str) -> Tuple[CheckBuilder, FrozenSet[str]]:
    if kind not in CHECK_TYPES:
        raise InvalidSuiteError(f"el tipo '{kind}' no existe. Tipos válidos: {', '.join(sorted(CHECK_TYPES))}.")
    return CHECK_TYPES[kind]


def _reject_unknown_keys(raw: Dict[str, Any], own_keys: FrozenSet[str]) -> None:
    unknown: List[str] = sorted(set(raw) - COMMON_KEYS - own_keys)
    if unknown:
        allowed = ", ".join(sorted(COMMON_KEYS | own_keys))
        raise InvalidSuiteError(f"campos desconocidos: {', '.join(unknown)}. Campos permitidos: {allowed}.")


def _lowercase_first(message: str) -> str:
    return message[:1].lower() + message[1:]
