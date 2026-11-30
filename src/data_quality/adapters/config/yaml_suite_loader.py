"""Adaptador: carga una suite de calidad desde un archivo YAML."""
from __future__ import annotations

from pathlib import Path

import yaml

from ...domain import InvalidSuiteError, QualitySuite
from .suite_parser import parse_suite


class YamlSuiteLoader:
    """Implementa el puerto ``SuiteLoader`` sobre archivos YAML locales."""

    def load(self, location: str) -> QualitySuite:
        path = Path(location)
        if not path.is_file():
            raise InvalidSuiteError(f"No se encontró el archivo de la suite: {path}")
        try:
            document = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as error:
            raise InvalidSuiteError(f"{path}: el YAML no es válido.\n{error}") from error
        return parse_suite(document, source=str(path))
