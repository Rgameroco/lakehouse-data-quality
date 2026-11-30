"""Adaptador de notificación: mensaje a un canal de Slack mediante un Incoming Webhook."""
from __future__ import annotations

from typing import Any, Optional

import requests

from ...domain import QualityReport
from .alert_message import build_alert_text

DEFAULT_TIMEOUT_SECONDS = 10


class SlackWebhookNotifier:
    """Implementa el puerto ``Notifier``. La URL del webhook es un secreto: no se registra en logs."""

    def __init__(
        self,
        webhook_url: str,
        session: Optional[Any] = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        if not webhook_url:
            raise ValueError("Se necesita la URL del webhook de Slack.")
        self._webhook_url = webhook_url
        self._session = session or requests.Session()
        self._timeout_seconds = timeout_seconds

    def notify(self, report: QualityReport) -> None:
        response = self._session.post(
            self._webhook_url,
            json={"text": build_alert_text(report)},
            timeout=self._timeout_seconds,
        )
        response.raise_for_status()
