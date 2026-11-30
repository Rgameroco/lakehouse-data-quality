"""Errores del dominio de calidad de datos."""
from __future__ import annotations


class DataQualityError(Exception):
    """Base de todos los errores del framework."""


class InvalidSuiteError(DataQualityError, ValueError):
    """La definición de la suite (o de uno de sus checks) no es válida."""


class InvalidCheckError(InvalidSuiteError):
    """Un check se construyó con parámetros que no tienen sentido."""


class DataShapeError(DataQualityError):
    """Los datos no tienen la forma que el check espera (falta una tabla o columna)."""


class MissingTableError(DataShapeError):
    """La tabla que pide el check no existe en el dataset leído."""


class MissingColumnError(DataShapeError):
    """La columna que pide el check no existe en la tabla."""
