"""Ejemplo (no probado en CI): compuerta de calidad antes de ``dbt run`` en Airflow 2.4+.

- PASS (0): dbt corre normalmente.
- WARN (1): dbt corre igual; las advertencias quedan en el reporte y en la alerta.
- BLOCK (2): la tarea falla sin reintentos y dbt no corre, así gold no se refresca con datos malos.

Requiere instalar el paquete en el entorno de Airflow (``pip install lakehouse-data-quality[aws]``)
y configurar la variable ``silver_dir`` y, si se quiere alertar, ``SLACK_WEBHOOK_URL`` o ``SNS_TOPIC_ARN``.
"""
from __future__ import annotations

import os
from pathlib import Path

import pendulum
from airflow.decorators import dag, task
from airflow.exceptions import AirflowFailException
from airflow.models import Variable
from airflow.operators.bash import BashOperator


@dag(schedule="0 7 * * *", start_date=pendulum.datetime(2026, 1, 1, tz="America/Lima"), catchup=False)
def silver_to_gold():
    @task
    def quality_gate() -> str:
        from data_quality import bootstrap
        from data_quality.domain import Decision

        run = bootstrap.build_run_quality_suite(
            data_dir=Path(Variable.get("silver_dir")),
            reports_dir=Path("/tmp/data_quality/reports"),
            history_path=Path("/tmp/data_quality/history.jsonl"),
            slack_webhook_url=os.environ.get("SLACK_WEBHOOK_URL"),
            sns_topic_arn=os.environ.get("SNS_TOPIC_ARN"),
        ).execute("suites/silver_procurement.yml")
        if run.decision is Decision.BLOCK:
            raise AirflowFailException(f"Calidad de datos: BLOCK. Reportes: {', '.join(run.report_locations)}")
        return run.decision.value

    dbt_run = BashOperator(task_id="dbt_run", bash_command="cd /opt/dbt && dbt run --select marts")

    quality_gate() >> dbt_run


silver_to_gold()
