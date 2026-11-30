import pytest

from conftest import SILVER_SUITE
from data_quality.adapters.config.yaml_suite_loader import YamlSuiteLoader
from data_quality.domain import InvalidSuiteError


def test_loads_the_silver_procurement_suite_shipped_with_the_repo():
    suite = YamlSuiteLoader().load(str(SILVER_SUITE))

    assert suite.name == "silver_procurement"
    assert set(suite.required_columns()) == {"tenders", "awards", "award_suppliers", "contracts", "parties"}


def test_reports_a_missing_file_clearly(tmp_path):
    with pytest.raises(InvalidSuiteError, match="No se encontró el archivo"):
        YamlSuiteLoader().load(str(tmp_path / "no_existe.yml"))


def test_reports_malformed_yaml_with_the_file_name(tmp_path):
    path = tmp_path / "rota.yml"
    path.write_text("suite: x\nchecks: [\n", encoding="utf-8")

    with pytest.raises(InvalidSuiteError, match="rota.yml: el YAML no es válido"):
        YamlSuiteLoader().load(str(path))


def test_reports_invalid_checks_with_file_and_position(tmp_path):
    path = tmp_path / "suite.yml"
    path.write_text(
        "suite: demo\nchecks:\n  - name: ruc\n    type: regex\n    table: parties\n    column: party_id\n",
        encoding="utf-8",
    )

    with pytest.raises(InvalidSuiteError) as error:
        YamlSuiteLoader().load(str(path))

    assert "suite.yml: check #1 ('ruc'): el campo 'pattern' es obligatorio" in str(error.value)
