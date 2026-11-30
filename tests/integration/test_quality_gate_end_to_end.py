"""La suite real del repo, sobre el dataset sintético en Parquet, de punta a punta."""
import datetime as dt

import pytest

from conftest import EVALUATED_AT, REFERENCE_DATE, SILVER_SUITE
from data_quality import bootstrap
from data_quality.adapters.cli.main import main
from data_quality.adapters.sample.synthetic_silver import build_sample_tables
from data_quality.application import QualityRun
from data_quality.domain import CheckStatus, Decision


def _run_suite(data_dir, tmp_path) -> QualityRun:
    use_case = bootstrap.build_run_quality_suite(
        data_dir, tmp_path / "reports", history_path=tmp_path / "h.jsonl",
        clock=lambda: EVALUATED_AT,  # instante fijo para que la frescura sea determinista
    )
    return use_case.execute(str(SILVER_SUITE))


def test_detects_every_deliberate_defect_and_blocks(sample_silver_dir, tmp_path):
    run = _run_suite(sample_silver_dir, tmp_path)

    failed = {r.check_name for r in run.report.results_with_status(CheckStatus.FAILED)}
    warned = {r.check_name for r in run.report.results_with_status(CheckStatus.WARNED)}
    assert run.decision is Decision.BLOCK
    assert failed == {"parties_ruc_unique_per_process", "contracts_award_exists", "awards_amount_non_negative"}
    assert warned == {"award_suppliers_ruc_format"}


def test_clean_sample_data_passes(clean_silver_dir, tmp_path):
    assert _run_suite(clean_silver_dir, tmp_path).decision is Decision.PASS


def test_sample_generator_injects_defects_only_when_asked():
    defective = build_sample_tables(REFERENCE_DATE, with_defects=True)
    clean = build_sample_tables(REFERENCE_DATE, with_defects=False)

    assert len(defective["parties"]) == len(clean["parties"]) + 1
    assert min(row["amount"] for row in defective["awards"]) < 0
    assert min(row["amount"] for row in clean["awards"]) > 0


@pytest.mark.parametrize("with_defects, exit_code", [(True, 2), (False, 0)])
def test_cli_exit_code_gates_the_pipeline(tmp_path, with_defects, exit_code):
    data_dir = tmp_path / "silver"
    sample_args = ["sample", "--out", str(data_dir), "--reference-date", dt.date.today().isoformat()]
    if not with_defects:
        sample_args.append("--clean")
    main(sample_args)

    code = main([
        "run", "--suite", str(SILVER_SUITE), "--data-dir", str(data_dir),
        "--reports-dir", str(tmp_path / "reports"), "--history", str(tmp_path / "h.jsonl"),
        "--format", "markdown", "json", "html",
    ])

    assert code == exit_code
    assert {path.suffix for path in (tmp_path / "reports").iterdir()} == {".md", ".json", ".html"}


def test_cli_blocks_when_the_suite_is_invalid(tmp_path):
    suite = tmp_path / "rota.yml"
    suite.write_text("suite: demo\nchecks: []\n", encoding="utf-8")

    code = main(["run", "--suite", str(suite), "--data-dir", str(tmp_path), "--no-history",
                 "--reports-dir", str(tmp_path / "reports")])

    assert code == 2


def test_cli_shows_the_trend_of_a_check(sample_silver_dir, tmp_path, capsys):
    history = tmp_path / "h.jsonl"
    for _ in range(2):
        main(["run", "--suite", str(SILVER_SUITE), "--data-dir", str(sample_silver_dir),
              "--reports-dir", str(tmp_path / "reports"), "--history", str(history)])

    assert main(["trend", "--check", "contracts_award_exists", "--history", str(history)]) == 0

    output = capsys.readouterr().out
    assert "Tendencia de contracts_award_exists (últimas 2 ejecuciones)" in output
    assert "FALLA  1 de 5 filas" in output
