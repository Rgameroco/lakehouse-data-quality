from typing import Any, Dict, List

import pytest

from data_quality.adapters.notifications.alert_message import build_alert_subject, build_alert_text
from data_quality.adapters.notifications.slack_notifier import SlackWebhookNotifier
from data_quality.adapters.notifications.sns_notifier import SnsNotifier
from data_quality.domain import Severity


class FakeResponse:
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeSession:
    def __init__(self, status_code: int = 200) -> None:
        self.status_code = status_code
        self.posts: List[Dict[str, Any]] = []

    def post(self, url: str, json: Dict[str, Any], timeout: float) -> FakeResponse:
        self.posts.append({"url": url, "json": json, "timeout": timeout})
        return FakeResponse(self.status_code)


class FakeSnsClient:
    def __init__(self) -> None:
        self.published: List[Dict[str, Any]] = []

    def publish(self, **kwargs: Any) -> Dict[str, str]:
        self.published.append(kwargs)
        return {"MessageId": "1"}


@pytest.fixture
def blocking_report(make_result, make_report):
    return make_report([
        make_result(passed=False, failing_rows=1, failing_sample=("(o3, A9)",)),
        make_result(check_name="tenders_fresh", passed=False, severity=Severity.WARN, row_level=False,
                    details="Dato más reciente: 2026-11-20T05:00:00+00:00 (antigüedad 9 d)."),
    ])


def test_alert_text_lists_failed_checks_with_sample(blocking_report):
    text = build_alert_text(blocking_report)

    assert "BLOCK" in text
    assert "- [ERROR] contracts_award_exists (contracts): 1 de 5. Muestra: (o3, A9)" in text
    assert "- [ADVERTENCIA] tenders_fresh (contracts): -. Dato más reciente" in text


def test_alert_text_truncates_long_lists(make_result, make_report):
    report = make_report([make_result(check_name=f"c{i}", passed=False, failing_rows=1) for i in range(4)])

    text = build_alert_text(report, max_listed_checks=2)

    assert "... y 2 checks más con fallas." in text


def test_alert_subject_fits_sns_limit(make_report):
    subject = build_alert_subject(make_report())

    assert subject == "[PASS] Calidad de datos: silver_procurement"
    assert len(subject) <= 100


def test_slack_notifier_posts_the_alert_text(blocking_report):
    session = FakeSession()

    SlackWebhookNotifier("https://hooks.slack.test/T000/B000", session=session).notify(blocking_report)

    post = session.posts[0]
    assert post["url"] == "https://hooks.slack.test/T000/B000"
    assert post["json"]["text"] == build_alert_text(blocking_report)
    assert post["timeout"] == 10


def test_slack_notifier_raises_on_http_errors(blocking_report):
    with pytest.raises(RuntimeError, match="HTTP 500"):
        SlackWebhookNotifier("https://hooks.slack.test/x", session=FakeSession(500)).notify(blocking_report)


def test_sns_notifier_publishes_subject_message_and_attributes(blocking_report):
    client = FakeSnsClient()

    SnsNotifier("arn:aws:sns:us-east-1:123456789012:data-quality", sns_client=client).notify(blocking_report)

    message = client.published[0]
    assert message["TopicArn"] == "arn:aws:sns:us-east-1:123456789012:data-quality"
    assert message["Subject"] == "[BLOCK] Calidad de datos: silver_procurement"
    assert message["MessageAttributes"]["decision"]["StringValue"] == "block"


def test_notifiers_require_their_destination():
    with pytest.raises(ValueError):
        SlackWebhookNotifier("")
    with pytest.raises(ValueError):
        SnsNotifier("", sns_client=FakeSnsClient())
