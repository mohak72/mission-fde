"""Story 2.4 AC4: an alert carrying each PII type goes through `ingest_alert`
and the real pipeline, and no raw value reaches the stored payload, the
retrieval query, the LLM prompt, or any log line.

Real Postgres + real Chroma; Gateway mocked; cluster evidence mocked (this
test is not about the cluster).
[Source: architecture/test-strategy-and-standards.md#integration-tests]
"""

import structlog
from fixtures.pii_alerts import ALL_RAW_PII_VALUES, PII_ALERT_PAYLOAD
from sqlalchemy.orm import Session

import incident_copilot.retrieval.interface as retrieval_interface
from incident_copilot.graph.pipeline import run_pipeline
from incident_copilot.ingestion import ingest_alert
from incident_copilot.ingestion.schemas import AlertPayload
from incident_copilot.persistence.models import Alert
from incident_copilot.retrieval.seed_runbooks import seed_runbooks

MOCK_LLM_RESPONSE = (
    "Cause: Container exceeded its memory limit\n"
    "Action: Raise resources.limits.memory\n"
    "Citation: Resolution"
)


def _assert_no_raw_pii(text: str, where: str) -> None:
    for raw in ALL_RAW_PII_VALUES:
        assert raw not in text, f"raw PII value leaked into {where}"


def test_raw_pii_never_reaches_storage_retrieval_prompt_or_logs(
    mocker, db_session: Session
) -> None:
    seed_runbooks(db_session)
    mocker.patch("incident_copilot.graph.nodes.investigate.get_evidence", return_value=None)
    query_spy = mocker.spy(retrieval_interface, "query_nearest")
    mock_complete = mocker.patch(
        "incident_copilot.graph.nodes.propose.complete",
        return_value=mocker.Mock(content=MOCK_LLM_RESPONSE),
    )

    with structlog.testing.capture_logs() as log_events:
        alert, created = ingest_alert(AlertPayload.model_validate(PII_ALERT_PAYLOAD), db_session)
        run = run_pipeline(alert, db_session)

    # Guard against a vacuous pass: retrieval ran and matched, so a prompt
    # was actually built and sent. (Story 2.3 hit this with a label-only alert.)
    assert created is True
    assert run.status == "completed"
    # Retrieval is queried twice per run today (retrieve node, then again
    # inside propose_diagnosis) -- pre-existing, so check every call.
    assert query_spy.call_count >= 1
    mock_complete.assert_called_once()

    # 1. Stored payload, read back from the database.
    db_session.expire_all()
    stored = db_session.get(Alert, alert.id).payload
    _assert_no_raw_pii(repr(stored), "the stored payload")
    # ...and the fields were replaced, not dropped.
    assert stored["labels"]["owner"] == "[REDACTED:email]"
    for kind in ("phone", "bearer_token", "access_key"):
        assert f"[REDACTED:{kind}]" in repr(stored["annotations"])

    # 2. Retrieval query text, on every call.
    for call in query_spy.call_args_list:
        _assert_no_raw_pii(call.args[0], "the retrieval query")

    # 3. LLM prompt.
    prompt = mock_complete.call_args.args[0]
    _assert_no_raw_pii(prompt, "the LLM prompt")
    assert "[REDACTED:email]" in prompt

    # 4. Every log event emitted during ingestion and the run.
    assert log_events, "expected the pipeline to emit log events"
    _assert_no_raw_pii(repr(log_events), "a log line")
