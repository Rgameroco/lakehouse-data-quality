"""Adaptador de notificación: publica la alerta en un tópico de Amazon SNS (correo, SMS, colas)."""
from __future__ import annotations

from typing import Any, Optional

from ...domain import QualityReport
from .alert_message import build_alert_subject, build_alert_text


class SnsNotifier:
    """Implementa el puerto ``Notifier`` publicando en un tópico SNS."""

    def __init__(self, topic_arn: str, sns_client: Optional[Any] = None) -> None:
        if not topic_arn:
            raise ValueError("Se necesita el ARN del tópico SNS.")
        self._topic_arn = topic_arn
        self._sns_client = sns_client or self._default_client()

    def notify(self, report: QualityReport) -> None:
        self._sns_client.publish(
            TopicArn=self._topic_arn,
            Subject=build_alert_subject(report),
            Message=build_alert_text(report),
            MessageAttributes={
                "decision": {"DataType": "String", "StringValue": report.decision.value},
                "suite": {"DataType": "String", "StringValue": report.suite_name},
            },
        )

    @staticmethod
    def _default_client() -> Any:
        import boto3  # import diferido: el modo local no necesita AWS

        return boto3.client("sns")
