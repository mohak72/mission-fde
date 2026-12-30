"""Fake PII values and an alert carrying one of each, for Story 2.4.

Every value is fabricated: `example.com` is reserved for documentation
(RFC 2606), 555-01xx is the fictional US phone range, and the AWS key is
the example key from AWS's own documentation.
"""

FAKE_EMAIL = "jane.oncall@example.com"
FAKE_PHONE = "+1 415-555-0132"
FAKE_BEARER_TOKEN = "s3cr3tT0ken.abc-123_xyz"
FAKE_JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJvbmNhbGwifQ.c2lnbmF0dXJlLXZhbHVl"
FAKE_AWS_ACCESS_KEY = "AKIAIOSFODNN7EXAMPLE"

ALL_RAW_PII_VALUES: tuple[str, ...] = (
    FAKE_EMAIL,
    FAKE_PHONE,
    FAKE_BEARER_TOKEN,
    FAKE_JWT,
    FAKE_AWS_ACCESS_KEY,
)

# Spread across labels and annotations, plus enough descriptive annotation
# text to retrieve the `pod-crashloop-oom` runbook above the confidence
# threshold -- without that, propose_diagnosis returns before building a
# prompt and the prompt assertion would check nothing (Story 2.3 lesson).
PII_ALERT_PAYLOAD: dict = {
    "alert_id": "pii-alert-1",
    "labels": {
        "alertname": "KubePodCrashLooping",
        "namespace": "payments",
        "pod": "checkout-7f9c-abc12",
        "team": "payments",
        "owner": FAKE_EMAIL,
    },
    "annotations": {
        "summary": "Pod checkout-7f9c-abc12 is crash looping",
        "description": (
            "Container checkout was OOMKilled, exit code 137, memory limit exceeded. "
            f"Last request carried Authorization: Bearer {FAKE_BEARER_TOKEN} "
            f"and session {FAKE_JWT}."
        ),
        "escalation": f"Page the on-call at {FAKE_PHONE} if this persists",
        "debug": f"Container env had AWS_ACCESS_KEY_ID={FAKE_AWS_ACCESS_KEY}",
    },
    "startsAt": "2026-12-30T10:00:00Z",
}
