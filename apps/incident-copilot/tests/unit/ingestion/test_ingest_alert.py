"""Story 2.4 AC2: scrubbing happens inside `ingest_alert`, before persistence.
Repository mocked -- no database in the unit tier.
"""

import json

from fixtures.pii_alerts import ALL_RAW_PII_VALUES, PII_ALERT_PAYLOAD

from incident_copilot.ingestion import ingest_alert
from incident_copilot.ingestion.schemas import AlertPayload


def test_repository_receives_scrubbed_payload(mocker) -> None:
    repo_cls = mocker.patch("incident_copilot.ingestion.AlertRepository")
    repo_cls.return_value.insert_if_new.return_value = (object(), True)

    ingest_alert(AlertPayload.model_validate(PII_ALERT_PAYLOAD), session=mocker.Mock())

    stored = repo_cls.return_value.insert_if_new.call_args.kwargs["payload"]
    serialized = json.dumps(stored)
    for raw in ALL_RAW_PII_VALUES:
        assert raw not in serialized
    assert "[REDACTED:email]" in serialized


def test_alert_id_and_team_pass_through_unchanged(mocker) -> None:
    repo_cls = mocker.patch("incident_copilot.ingestion.AlertRepository")
    repo_cls.return_value.insert_if_new.return_value = (object(), True)

    ingest_alert(AlertPayload.model_validate(PII_ALERT_PAYLOAD), session=mocker.Mock())

    kwargs = repo_cls.return_value.insert_if_new.call_args.kwargs
    assert kwargs["external_alert_id"] == "pii-alert-1"
    assert kwargs["team"] == "payments"


def test_return_value_is_passed_through(mocker) -> None:
    repo_cls = mocker.patch("incident_copilot.ingestion.AlertRepository")
    sentinel = (object(), False)
    repo_cls.return_value.insert_if_new.return_value = sentinel

    result = ingest_alert(AlertPayload.model_validate(PII_ALERT_PAYLOAD), session=mocker.Mock())

    assert result is sentinel
