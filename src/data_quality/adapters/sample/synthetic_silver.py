"""Genera un dataset silver sintético y pequeño, con defectos deliberados.

Tiene las mismas tablas y columnas que la capa silver del pipeline de
contrataciones públicas (``peru-procurement-data-pipeline``). Los datos son
inventados: sirven para las pruebas de integración y para el ejemplo del README.

Defectos que se inyectan con ``with_defects=True``:
- un RUC repetido dentro del mismo proceso (tabla ``parties``);
- un contrato cuyo ``award_id`` no existe en ``awards``;
- una adjudicación con monto negativo;
- un proveedor con RUC de 10 dígitos (advertencia de formato).
"""
from __future__ import annotations

import datetime as dt
import shutil
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pyarrow as pa
import pyarrow.parquet as pq

Row = Dict[str, Any]

# Mismo esquema que SILVER_SCHEMAS en el pipeline de contrataciones.
SILVER_SCHEMAS: Dict[str, List[Tuple[str, pa.DataType]]] = {
    "tenders": [
        ("ocid", pa.string()), ("tender_id", pa.string()), ("title", pa.string()), ("status", pa.string()),
        ("procurement_method", pa.string()), ("procurement_method_details", pa.string()),
        ("main_category", pa.string()), ("amount", pa.float64()), ("currency", pa.string()),
        ("buyer_id", pa.string()), ("buyer_name", pa.string()), ("date_published", pa.string()),
        ("number_of_tenderers", pa.int64()), ("year", pa.int64()),
    ],
    "awards": [
        ("ocid", pa.string()), ("award_id", pa.string()), ("status", pa.string()), ("award_date", pa.string()),
        ("amount", pa.float64()), ("currency", pa.string()), ("year", pa.int64()),
    ],
    "award_suppliers": [
        ("ocid", pa.string()), ("award_id", pa.string()), ("supplier_id", pa.string()),
        ("supplier_name", pa.string()), ("year", pa.int64()),
    ],
    "contracts": [
        ("ocid", pa.string()), ("contract_id", pa.string()), ("award_id", pa.string()), ("status", pa.string()),
        ("date_signed", pa.string()), ("amount", pa.float64()), ("currency", pa.string()), ("year", pa.int64()),
    ],
    "parties": [
        ("ocid", pa.string()), ("party_id", pa.string()), ("name", pa.string()), ("roles", pa.string()),
        ("region", pa.string()), ("year", pa.int64()),
    ],
}

PARTITION_COLUMN = "year"

# (sufijo del OCID, comprador, proveedor, monto adjudicado, días antes de la fecha de referencia)
_PROCESSES = [
    ("1000001", ("20100000001", "ENTIDAD COMPRADORA A"), ("20600000001", "PROVEEDOR ALFA SAC"), 140000.0, 1),
    ("1000002", ("20100000002", "ENTIDAD COMPRADORA B"), ("20600000002", "PROVEEDOR BETA SAC"), 85000.0, 2),
    ("1000003", ("20100000003", "ENTIDAD COMPRADORA C"), ("20600000003", "PROVEEDOR GAMMA EIRL"), 47000.0, 4),
    ("1000004", ("20100000001", "ENTIDAD COMPRADORA A"), ("20600000004", "PROVEEDOR DELTA SAC"), 230000.0, 6),
    ("1000005", ("20100000004", "ENTIDAD COMPRADORA D"), ("20600000005", "PROVEEDOR EPSILON SRL"), 18500.0, 9),
]


def build_sample_tables(reference_date: dt.date, with_defects: bool = True) -> Dict[str, List[Row]]:
    """Filas de las cinco tablas silver, con fechas relativas a ``reference_date``."""
    tables: Dict[str, List[Row]] = {table: [] for table in SILVER_SCHEMAS}
    for suffix, buyer, supplier, amount, days_ago in _PROCESSES:
        ocid = f"ocds-dgv273-seacev3-{suffix}"
        published = reference_date - dt.timedelta(days=days_ago)
        year = published.year
        tables["tenders"].append(_tender(ocid, suffix, buyer, amount, published, year))
        tables["awards"].append(_award(ocid, amount, published, year))
        tables["award_suppliers"].append(_award_supplier(ocid, supplier, year))
        tables["contracts"].append(_contract(ocid, amount, published, year))
        tables["parties"].extend(_parties(ocid, buyer, supplier, year))
    if with_defects:
        _inject_defects(tables)
    return tables


def write_sample_silver(output_dir: Path, reference_date: dt.date, with_defects: bool = True) -> Dict[str, int]:
    """Escribe el dataset en Parquet particionado por año y devuelve las filas por tabla."""
    output_dir = Path(output_dir)
    tables = build_sample_tables(reference_date, with_defects)
    for table, rows in tables.items():
        shutil.rmtree(output_dir / table, ignore_errors=True)
        pq.write_to_dataset(
            pa.Table.from_pylist(rows, schema=pa.schema(SILVER_SCHEMAS[table])),
            root_path=str(output_dir / table),
            partition_cols=[PARTITION_COLUMN],
        )
    return {table: len(rows) for table, rows in tables.items()}


def _inject_defects(tables: Dict[str, List[Row]]) -> None:
    duplicated_party = dict(tables["parties"][3])  # proveedor del proceso 1000002, otra vez
    tables["parties"].insert(4, duplicated_party)
    tables["contracts"][2]["award_id"] = "A9"  # proceso 1000003: contrato sin adjudicación
    tables["awards"][3]["amount"] = -5000.0  # proceso 1000004: monto negativo
    tables["award_suppliers"][4]["supplier_id"] = "PE-RUC-2060000005"  # 10 dígitos


def _timestamp(day: dt.date) -> str:
    return f"{day.isoformat()}T00:00:00-05:00"


def _tender(ocid: str, suffix: str, buyer: Tuple[str, str], amount: float, published: dt.date, year: int) -> Row:
    return {
        "ocid": ocid,
        "tender_id": suffix,
        "title": f"ADQUISICION DE BIENES {suffix}",
        "status": "complete",
        "procurement_method": "open",
        "procurement_method_details": "Licitación Pública",
        "main_category": "goods",
        "amount": round(amount * 1.05, 2),
        "currency": "PEN",
        "buyer_id": f"PE-RUC-{buyer[0]}",
        "buyer_name": buyer[1],
        "date_published": _timestamp(published),
        "number_of_tenderers": 3,
        "year": year,
    }


def _award(ocid: str, amount: float, published: dt.date, year: int) -> Row:
    return {
        "ocid": ocid,
        "award_id": "A1",
        "status": "active",
        "award_date": _timestamp(published),
        "amount": amount,
        "currency": "PEN",
        "year": year,
    }


def _award_supplier(ocid: str, supplier: Tuple[str, str], year: int) -> Row:
    return {
        "ocid": ocid,
        "award_id": "A1",
        "supplier_id": f"PE-RUC-{supplier[0]}",
        "supplier_name": supplier[1],
        "year": year,
    }


def _contract(ocid: str, amount: float, published: dt.date, year: int) -> Row:
    return {
        "ocid": ocid,
        "contract_id": "C1",
        "award_id": "A1",
        "status": "active",
        "date_signed": _timestamp(published),
        "amount": amount,
        "currency": "PEN",
        "year": year,
    }


def _parties(ocid: str, buyer: Tuple[str, str], supplier: Tuple[str, str], year: int) -> List[Row]:
    return [
        {"ocid": ocid, "party_id": f"PE-RUC-{buyer[0]}", "name": buyer[1], "roles": "buyer",
         "region": "LIMA", "year": year},
        {"ocid": ocid, "party_id": f"PE-RUC-{supplier[0]}", "name": supplier[1], "roles": "supplier,tenderer",
         "region": "LIMA", "year": year},
    ]
