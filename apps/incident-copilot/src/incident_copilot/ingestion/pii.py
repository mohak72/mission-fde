"""Rule-based PII scrubber (FR10), applied once at ingestion so every
downstream consumer -- persistence, retrieval, the LLM prompt, logs -- only
ever sees the scrubbed payload. [Source: architecture/components.md#ingestion-module,
architecture/security.md#data-protection]

Deliberately narrow: email, phone, bearer token / JWT, AWS access key ID.
IP addresses are NOT scrubbed (approved scope, Sprint Change Proposal
2026-11-17). Narrow patterns matter more than broad ones here: alert text is
full of pod hashes, exit codes, timestamps and image digests that a greedy
pattern would redact, breaking cluster-evidence lookup and retrieval.
Best-effort by nature -- a value matching none of these shapes is stored
as-is.

This module never logs, so it can never log what it matched.
"""

import re
from collections.abc import Callable

from incident_copilot.ingestion.schemas import AlertPayload


def _placeholder(kind: str) -> str:
    return f"[REDACTED:{kind}]"


_Replacement = str | Callable[[re.Match[str]], str]

# Applied in this fixed order. Credentials come first so the digits inside a
# token are never partially redacted as a phone number before the token
# pattern sees them.
_RULES: tuple[tuple[re.Pattern[str], _Replacement], ...] = (
    # "Bearer <token>": keep the scheme word, replace the whole token.
    (
        re.compile(r"(?<![A-Za-z0-9])(?P<scheme>(?i:bearer))\s+[A-Za-z0-9\-._~+/]+=*"),
        lambda m: f"{m.group('scheme')} {_placeholder('bearer_token')}",
    ),
    # Standalone JWT: three base64url segments; the header always starts "eyJ".
    (
        re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"),
        _placeholder("bearer_token"),
    ),
    # AWS access key IDs: long-term (AKIA) and temporary (ASIA).
    (re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"), _placeholder("access_key")),
    (
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        _placeholder("email"),
    ),
    # Phone: requires a "+<country code>" prefix, or a (415) 555-0132 /
    # 415-555-0132 separator structure. A bare run of digits (exit code,
    # epoch timestamp, replica count) never matches, and neither does a
    # digit group glued to other word characters (dates, versions, hashes).
    (
        re.compile(
            r"(?<![\w.:+-])"
            r"(?:"
            r"\+\d{1,3}[ .-]?(?:\(\d{1,4}\)[ .-]?)?\d{2,5}(?:[ .-]\d{2,5}){1,3}"
            r"|\(\d{3}\)[ .-]?\d{3}[ .-]\d{4}"
            r"|\d{3}[ .-]\d{3}[ .-]\d{4}"
            r")"
            r"(?![\w:]|[.-]\w)"
        ),
        _placeholder("phone"),
    ),
)


def scrub_text(value: str) -> str:
    """Replaces every match of each rule with its typed placeholder.

    Deterministic and idempotent: no randomness, and no placeholder contains
    anything a rule matches, so scrubbing twice equals scrubbing once.
    """
    for pattern, replacement in _RULES:
        value = pattern.sub(replacement, value)
    return value


def scrub_payload(payload: AlertPayload) -> AlertPayload:
    """Returns a scrubbed copy; the input is not mutated.

    Only label and annotation *values* are scrubbed. Keys, `alert_id` (the
    dedup key) and `startsAt` are returned unchanged (AC1, AC3).
    """
    return payload.model_copy(
        update={
            "labels": {k: scrub_text(v) for k, v in payload.labels.items()},
            "annotations": {k: scrub_text(v) for k, v in payload.annotations.items()},
        }
    )
