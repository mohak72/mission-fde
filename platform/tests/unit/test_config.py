"""Unit tests for platform_core.config.Settings default values.

These tests are isolated from the real process environment and from any
``.env`` file so that they assert the code's built-in defaults, not whatever
happens to be configured on the machine running the suite.
"""

import pytest

from platform_core.config import Settings

# Environment variable names that pydantic-settings maps onto the Settings
# fields. Matching is case-insensitive by default, so clear both spellings.
_ENV_VARS = ("AWS_REGION", "aws_region", "BEDROCK_MODEL_ID", "bedrock_model_id")


@pytest.fixture
def isolated_settings(monkeypatch: pytest.MonkeyPatch, tmp_path) -> Settings:
    """Build Settings with no env-var or .env influence.

    - ``monkeypatch.delenv`` removes any real values from the process env.
    - ``monkeypatch.chdir(tmp_path)`` moves to an empty directory so the
      relative ``.env`` path configured on the model cannot resolve.
    - ``_env_file=None`` explicitly disables dotenv loading regardless of cwd.
    """
    for name in _ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    return Settings(_env_file=None)


def test_default_aws_region(isolated_settings: Settings) -> None:
    assert isolated_settings.aws_region == "us-east-1"


def test_default_bedrock_model_id(isolated_settings: Settings) -> None:
    assert isolated_settings.bedrock_model_id == "amazon.nova-micro-v1:0"


def test_defaults_are_not_overridden_by_env_when_isolated(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    """Sanity check that the isolation actually works: set env vars, then
    confirm the fixture-style construction ignores them once removed."""
    monkeypatch.setenv("AWS_REGION", "eu-west-1")
    monkeypatch.setenv("BEDROCK_MODEL_ID", "some.other-model:1")
    monkeypatch.chdir(tmp_path)

    overridden = Settings(_env_file=None)
    assert overridden.aws_region == "eu-west-1"
    assert overridden.bedrock_model_id == "some.other-model:1"

    for name in _ENV_VARS:
        monkeypatch.delenv(name, raising=False)

    restored = Settings(_env_file=None)
    assert restored.aws_region == "us-east-1"
    assert restored.bedrock_model_id == "amazon.nova-micro-v1:0"
