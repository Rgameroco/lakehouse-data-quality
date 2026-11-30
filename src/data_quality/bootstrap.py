"""Raíz de composición: el único lugar que conecta adaptadores con casos de uso."""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

from .adapters.config.yaml_suite_loader import YamlSuiteLoader
from .adapters.history.jsonl_history_store import JsonlHistoryStore
from .adapters.notifications.slack_notifier import SlackWebhookNotifier
from .adapters.notifications.sns_notifier import SnsNotifier
from .adapters.parquet.parquet_table_reader import ParquetTableReader
from .adapters.reports.html_report import HtmlReportWriter
from .adapters.reports.json_report import JsonReportWriter
from .adapters.reports.markdown_report import MarkdownReportWriter
from .application import GetCheckTrend, RunQualitySuite, utc_now
from .application.ports import Notifier, ReportWriter
from .application.run_quality_suite import Clock

REPORT_WRITERS: Dict[str, Callable[[Path], ReportWriter]] = {
    "markdown": MarkdownReportWriter,
    "json": JsonReportWriter,
    "html": HtmlReportWriter,
}
DEFAULT_REPORT_FORMATS = ("markdown", "json")


def build_run_quality_suite(
    data_dir: Path,
    reports_dir: Path,
    report_formats: Sequence[str] = DEFAULT_REPORT_FORMATS,
    history_path: Optional[Path] = None,
    slack_webhook_url: Optional[str] = None,
    sns_topic_arn: Optional[str] = None,
    clock: Clock = utc_now,
) -> RunQualitySuite:
    """Lee Parquet local; las alertas a Slack o SNS se activan solo si se configuran."""
    return RunQualitySuite(
        suite_loader=YamlSuiteLoader(),
        table_reader=ParquetTableReader(data_dir),
        report_writers=[REPORT_WRITERS[report_format](reports_dir) for report_format in report_formats],
        notifiers=_build_notifiers(slack_webhook_url, sns_topic_arn),
        history=JsonlHistoryStore(history_path) if history_path else None,
        clock=clock,
    )


def build_get_check_trend(history_path: Path) -> GetCheckTrend:
    return GetCheckTrend(JsonlHistoryStore(history_path))


def _build_notifiers(slack_webhook_url: Optional[str], sns_topic_arn: Optional[str]) -> List[Notifier]:
    notifiers: List[Notifier] = []
    if slack_webhook_url:
        notifiers.append(SlackWebhookNotifier(slack_webhook_url))
    if sns_topic_arn:
        notifiers.append(SnsNotifier(sns_topic_arn))
    return notifiers
