"""Datos a evaluar, en forma columnar e independientes del formato de almacenamiento.

El dominio no sabe si las columnas vinieron de Parquet, de un CSV o de una lista
de diccionarios en una prueba: solo recibe nombres de columnas y sus valores.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any, List, Mapping, Sequence, Tuple

from .errors import MissingColumnError, MissingTableError

Row = Mapping[str, Any]
Key = Tuple[Any, ...]


@dataclass(frozen=True)
class TableData:
    """Una tabla: nombre, columnas (nombre → valores) y cantidad de filas."""

    name: str
    columns: Mapping[str, Sequence[Any]]
    row_count: int

    def __post_init__(self) -> None:
        for column, values in self.columns.items():
            if len(values) != self.row_count:
                raise ValueError(
                    f"La columna '{column}' de '{self.name}' tiene {len(values)} valores; "
                    f"se esperaban {self.row_count}."
                )

    @classmethod
    def from_rows(cls, name: str, rows: Sequence[Row]) -> "TableData":
        """Construye la tabla a partir de filas (útil en pruebas y datos pequeños)."""
        column_names = _column_names_in_order(rows)
        columns = {column: tuple(row.get(column) for row in rows) for column in column_names}
        return cls(name=name, columns=columns, row_count=len(rows))

    def column(self, column: str) -> Sequence[Any]:
        if column not in self.columns:
            raise MissingColumnError(f"La tabla '{self.name}' no tiene la columna '{column}'.")
        return self.columns[column]

    def keys(self, columns: Sequence[str]) -> List[Key]:
        """Una tupla por fila con los valores de ``columns`` (para claves compuestas)."""
        values = [self.column(column) for column in columns]
        return list(zip(*values))


@dataclass(frozen=True)
class Dataset:
    """Las tablas de una ejecución y el instante en que se evalúan."""

    tables: Mapping[str, TableData]
    evaluated_at: dt.datetime

    def __post_init__(self) -> None:
        if self.evaluated_at.tzinfo is None:
            raise ValueError("evaluated_at debe incluir zona horaria (por ejemplo, UTC).")

    def table(self, name: str) -> TableData:
        if name not in self.tables:
            raise MissingTableError(f"No se encontró la tabla '{name}'.")
        return self.tables[name]


def _column_names_in_order(rows: Sequence[Row]) -> List[str]:
    names = {}
    for row in rows:
        names.update(dict.fromkeys(row))
    return list(names)
