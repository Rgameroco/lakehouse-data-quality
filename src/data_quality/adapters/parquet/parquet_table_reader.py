"""Adaptador de lectura: tablas Parquet (con particiones estilo Hive) en disco local.

Estructura esperada, la misma que produce el pipeline silver:
``<data_dir>/<tabla>/year=2025/*.parquet``.
"""
from __future__ import annotations

from pathlib import Path
from typing import AbstractSet, List, Optional

import pyarrow.dataset as ds

from ...domain import TableData


class ParquetTableReader:
    """Implementa el puerto ``TableReader``.

    Lee solo las columnas que la suite necesita (ventaja del formato columnar).
    Una columna pedida que no existe simplemente no se devuelve: el check que la
    usa fallará con un mensaje claro en lugar de romper toda la ejecución.
    """

    def __init__(self, data_dir: Path) -> None:
        self._data_dir = Path(data_dir)

    def read(self, table: str, columns: AbstractSet[str]) -> Optional[TableData]:
        path = self._data_dir / table
        if not path.is_dir():
            return None
        dataset = ds.dataset(str(path), format="parquet", partitioning="hive")
        arrow_table = dataset.to_table(columns=self._existing_columns(dataset, columns))
        return TableData(name=table, columns=arrow_table.to_pydict(), row_count=arrow_table.num_rows)

    @staticmethod
    def _existing_columns(dataset: ds.Dataset, columns: AbstractSet[str]) -> List[str]:
        available = set(dataset.schema.names)
        return sorted(column for column in columns if column in available)
