"""Adaptador de entrada: línea de comandos.

Ejemplos:
    python -m data_quality sample --out data/silver_sample
    python -m data_quality run --suite suites/silver_procurement.yml --data-dir data/silver_sample
    python -m data_quality trend --check contracts_award_exists

Códigos de salida de ``run`` (para usarlo como compuerta en Airflow o en CI):
    0 = PASS, 1 = WARN, 2 = BLOCK (también si la suite no es válida: ante la duda, no se publica).
"""
from __future__ import annotations

import argparse
import datetime as dt
import logging
import os
from pathlib import Path
from typing import List, Optional

from ... import bootstrap
from ...application import DEFAULT_LAST_RUNS
from ...domain import Decision, InvalidSuiteError
from ..reports.presentation import DECISION_LABELS, summary_line
from ..sample.synthetic_silver import write_sample_silver

log = logging.getLogger("data_quality")

EXIT_CODES = {Decision.PASS: 0, Decision.WARN: 1, Decision.BLOCK: 2}
EXIT_INVALID_SUITE = EXIT_CODES[Decision.BLOCK]
DEFAULT_REPORTS_DIR = Path("reports")
DEFAULT_HISTORY_PATH = DEFAULT_REPORTS_DIR / "history.jsonl"


def main(argv: Optional[List[str]] = None) -> int:
    args = _build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    return args.handler(args)


def _run_suite(args: argparse.Namespace) -> int:
    use_case = bootstrap.build_run_quality_suite(
        data_dir=args.data_dir,
        reports_dir=args.reports_dir,
        report_formats=args.formats,
        history_path=None if args.no_history else args.history,
        slack_webhook_url=args.slack_webhook_url,
        sns_topic_arn=args.sns_topic_arn,
    )
    try:
        run = use_case.execute(str(args.suite))
    except InvalidSuiteError as error:
        log.error("La suite no es válida, se bloquea por precaución.\n%s", error)
        return EXIT_INVALID_SUITE
    log.info("%s | %s", DECISION_LABELS[run.decision], summary_line(run.report))
    for location in run.report_locations:
        log.info("Reporte: %s", location)
    return EXIT_CODES[run.decision]


def _show_trend(args: argparse.Namespace) -> int:
    trend = bootstrap.build_get_check_trend(args.history).execute(args.check, args.last)
    if not trend.points:
        print(f"No hay historial para el check '{args.check}'.")
        return 0
    print(f"Tendencia de {trend.check_name} (últimas {len(trend.points)} ejecuciones):")
    for point in trend.points:
        state = "OK" if point.passed else "FALLA"
        print(f"  {point.run_at.isoformat()}  {state:<5}  {point.failing_rows} de {point.total_rows} filas")
    print(f"Cambio en filas con falla: {trend.failing_rows_change:+d}")
    return 0


def _generate_sample(args: argparse.Namespace) -> int:
    rows = write_sample_silver(args.out, args.reference_date, with_defects=not args.clean)
    log.info("Dataset sintético escrito en %s | filas por tabla: %s", args.out, rows)
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="data_quality",
        description="Calidad de datos declarativa para tablas de un lakehouse (Parquet).",
        epilog=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = parser.add_subparsers(dest="command", required=True)
    _add_run_command(commands)
    _add_trend_command(commands)
    _add_sample_command(commands)
    return parser


def _add_run_command(commands: argparse._SubParsersAction) -> None:
    run = commands.add_parser("run", help="Evalúa una suite y devuelve 0/1/2 (pass/warn/block)")
    run.add_argument("--suite", type=Path, required=True, help="Archivo YAML de la suite")
    run.add_argument("--data-dir", type=Path, required=True, help="Carpeta con una subcarpeta Parquet por tabla")
    run.add_argument("--reports-dir", type=Path, default=DEFAULT_REPORTS_DIR, help="Salida de reportes (default: reports/)")
    run.add_argument(
        "--format", dest="formats", nargs="+", choices=sorted(bootstrap.REPORT_WRITERS),
        default=list(bootstrap.DEFAULT_REPORT_FORMATS), help="Formatos del reporte (default: markdown json)",
    )
    run.add_argument("--history", type=Path, default=DEFAULT_HISTORY_PATH, help="Historial JSONL de resultados")
    run.add_argument("--no-history", action="store_true", help="No guardar esta ejecución en el historial")
    run.add_argument(
        "--slack-webhook-url", default=os.environ.get("SLACK_WEBHOOK_URL"),
        help="Webhook de Slack (default: variable SLACK_WEBHOOK_URL)",
    )
    run.add_argument(
        "--sns-topic-arn", default=os.environ.get("SNS_TOPIC_ARN"),
        help="Tópico SNS para alertas (default: variable SNS_TOPIC_ARN; requiere el extra [aws])",
    )
    run.set_defaults(handler=_run_suite)


def _add_trend_command(commands: argparse._SubParsersAction) -> None:
    trend = commands.add_parser("trend", help="Muestra la evolución de un check entre ejecuciones")
    trend.add_argument("--check", required=True, help="Nombre del check")
    trend.add_argument("--history", type=Path, default=DEFAULT_HISTORY_PATH, help="Historial JSONL de resultados")
    trend.add_argument("--last", type=int, default=DEFAULT_LAST_RUNS, help="Cantidad de ejecuciones a mostrar")
    trend.set_defaults(handler=_show_trend)


def _add_sample_command(commands: argparse._SubParsersAction) -> None:
    sample = commands.add_parser("sample", help="Genera un dataset silver sintético con defectos deliberados")
    sample.add_argument("--out", type=Path, default=Path("data/silver_sample"), help="Carpeta de salida")
    sample.add_argument(
        "--reference-date", type=dt.date.fromisoformat, default=dt.date.today(),
        help="Fecha de referencia AAAA-MM-DD (default: hoy)",
    )
    sample.add_argument("--clean", action="store_true", help="Generar los datos sin defectos")
    sample.set_defaults(handler=_generate_sample)
