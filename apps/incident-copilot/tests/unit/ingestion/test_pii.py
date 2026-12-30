"""Story 2.4 AC1, AC3, AC5: the scrubber as pure functions.

One test per pattern (Test Strategy: named cases are separate functions),
then the false-positive guards, which matter more than the positives: a
redacted pod name breaks cluster-evidence lookup and retrieval.
"""

from datetime import UTC, datetime

from fixtures.pii_alerts import (
    FAKE_AWS_ACCESS_KEY,
    FAKE_BEARER_TOKEN,
    FAKE_EMAIL,
    FAKE_JWT,
    FAKE_PHONE,
    PII_ALERT_PAYLOAD,
)
from fixtures.retrieval_test_cases import RETRIEVAL_TEST_CASES

from incident_copilot.ingestion.pii import scrub_payload, scrub_text
from incident_copilot.ingestion.schemas import AlertPayload

# --- AC1: each pattern -------------------------------------------------------


def test_email_is_redacted_mid_sentence() -> None:
    result = scrub_text(f"Contact {FAKE_EMAIL} for access")

    assert result == "Contact [REDACTED:email] for access"


def test_international_phone_is_redacted() -> None:
    result = scrub_text(f"Call {FAKE_PHONE} now")

    assert result == "Call [REDACTED:phone] now"


def test_us_phone_formats_are_redacted() -> None:
    assert scrub_text("call (415) 555-0132") == "call [REDACTED:phone]"
    assert scrub_text("call 415-555-0132") == "call [REDACTED:phone]"
    assert scrub_text("call 415.555.0132.") == "call [REDACTED:phone]."
    assert scrub_text("call +91 98765 43210") == "call [REDACTED:phone]"


def test_bearer_token_is_redacted_and_scheme_kept() -> None:
    result = scrub_text(f"Authorization: Bearer {FAKE_BEARER_TOKEN} was sent")

    assert result == "Authorization: Bearer [REDACTED:bearer_token] was sent"


def test_bearer_scheme_is_case_insensitive() -> None:
    assert scrub_text("bearer abcDEF123") == "bearer [REDACTED:bearer_token]"


def test_standalone_jwt_is_redacted() -> None:
    result = scrub_text(f"session {FAKE_JWT}.")

    assert result == "session [REDACTED:bearer_token]."


def test_aws_access_key_is_redacted() -> None:
    result = scrub_text(f"AWS_ACCESS_KEY_ID={FAKE_AWS_ACCESS_KEY}")

    assert result == "AWS_ACCESS_KEY_ID=[REDACTED:access_key]"


def test_temporary_aws_access_key_is_redacted() -> None:
    assert scrub_text("key ASIAABCDEFGHIJKLMNOP used") == "key [REDACTED:access_key] used"


def test_two_kinds_in_one_string_are_both_redacted() -> None:
    result = scrub_text(f"{FAKE_EMAIL} / {FAKE_PHONE}")

    assert result == "[REDACTED:email] / [REDACTED:phone]"


# --- AC1 / AC3: payload-level behaviour -------------------------------------


def _payload() -> AlertPayload:
    return AlertPayload.model_validate(PII_ALERT_PAYLOAD)


def test_keys_are_never_altered_even_when_a_key_looks_like_pii() -> None:
    payload = AlertPayload(
        alert_id="a-1",
        labels={FAKE_EMAIL: "value"},
        annotations={},
        startsAt=datetime(2026, 12, 30, tzinfo=UTC),
    )

    result = scrub_payload(payload)

    assert list(result.labels) == [FAKE_EMAIL]


def test_alert_id_and_starts_at_are_unchanged() -> None:
    payload = AlertPayload(
        alert_id=f"alert-for-{FAKE_EMAIL}",
        labels={},
        annotations={},
        startsAt=datetime(2026, 12, 30, 10, tzinfo=UTC),
    )

    result = scrub_payload(payload)

    assert result.alert_id == payload.alert_id
    assert result.startsAt == payload.startsAt


def test_identifying_labels_are_intact() -> None:
    result = scrub_payload(_payload())

    for key in ("alertname", "namespace", "pod", "team"):
        assert result.labels[key] == PII_ALERT_PAYLOAD["labels"][key]


def test_label_and_annotation_values_are_scrubbed() -> None:
    result = scrub_payload(_payload())

    assert result.labels["owner"] == "[REDACTED:email]"
    assert "[REDACTED:phone]" in result.annotations["escalation"]
    assert "[REDACTED:access_key]" in result.annotations["debug"]
    assert result.annotations["description"].count("[REDACTED:bearer_token]") == 2


def test_scrubbing_is_deterministic() -> None:
    assert scrub_payload(_payload()) == scrub_payload(_payload())


def test_scrubbing_is_idempotent() -> None:
    once = scrub_payload(_payload())

    assert scrub_payload(once) == once


def test_input_payload_is_not_mutated() -> None:
    payload = _payload()
    before = payload.model_dump()

    scrub_payload(payload)

    assert payload.model_dump() == before


# --- AC5: no false positives ------------------------------------------------


def _assert_unchanged(text: str) -> None:
    assert scrub_text(text) == text


def test_pod_name_with_hash_suffix_is_not_redacted() -> None:
    _assert_unchanged("checkout-7f9c-abc12")
    _assert_unchanged("api-gateway-5d8f7c9b6d-x2k9p")


def test_namespace_and_deployment_names_are_not_redacted() -> None:
    _assert_unchanged("payments")
    _assert_unchanged("kube-system")
    _assert_unchanged("billing-svc-v2")


def test_image_tag_and_digest_are_not_redacted() -> None:
    _assert_unchanged("myregistry/worker:v2.3.1")
    _assert_unchanged(
        "ghcr.io/acme/api@sha256:9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
    )


def test_exit_code_and_restart_count_are_not_redacted() -> None:
    _assert_unchanged("Container checkout was OOMKilled, exit code 137")
    _assert_unchanged("restarted 12 times in the last 600 seconds")


def test_memory_size_is_not_redacted() -> None:
    _assert_unchanged("memory limit 512Mi exceeded, requested 2048Mi")


def test_timestamps_are_not_redacted() -> None:
    _assert_unchanged("2026-12-30T10:25:50Z")
    _assert_unchanged("2026-12-30T10:25:50+05:30")
    _assert_unchanged("epoch 1735550750 and millis 1735550750123")


def test_ip_addresses_are_not_redacted() -> None:
    # Approved scope: IPs are diagnostic evidence, not scrubbed.
    _assert_unchanged("Node ip-10-0-3-212 at 10.0.3.212 is NotReady")


def test_versions_and_ports_are_not_redacted() -> None:
    _assert_unchanged("upgrade from 1.29.3 to 1.30.0 on port 8443")
    _assert_unchanged("HTTP probe to /healthz returned 503")


def test_runbook_style_prose_is_not_redacted() -> None:
    _assert_unchanged(
        "Check the pod's resource limits, then raise resources.limits.memory "
        "and roll the deployment. Escalate to the platform team if it recurs."
    )


def test_existing_fixture_alerts_are_not_redacted() -> None:
    for case in RETRIEVAL_TEST_CASES:
        for value in [*case["labels"].values(), *case["annotations"].values()]:
            _assert_unchanged(value)
