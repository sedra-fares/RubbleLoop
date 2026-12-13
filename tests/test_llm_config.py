
"""Tests for RubbleLoop LLM configuration."""

import pytest

from rubbleloop.llm.config import LLMConfig, load_llm_config


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    """Isolate tests from actual API credentials."""

    for variable in (
        "GEMINI_API_KEY",
        "GEMINI_MODEL",
        "LLM_PROVIDER",
    ):
        monkeypatch.delenv(variable, raising=False)


def test_valid_configuration():
    config = LLMConfig(api_key="test-key")

    assert config.api_key == "test-key"
    assert config.model == "gemini-3.1-flash-lite"
    assert config.provider == "gemini"


@pytest.mark.parametrize("api_key", ["", " ", "   "])
def test_empty_api_key(api_key):
    with pytest.raises(ValueError, match="API key"):
        LLMConfig(api_key=api_key)


@pytest.mark.parametrize("model", ["", " ", "   "])
def test_empty_model(model):
    with pytest.raises(ValueError, match="model"):
        LLMConfig(api_key="test-key", model=model)


def test_unsupported_provider():
    with pytest.raises(ValueError, match="Unsupported"):
        LLMConfig(
            api_key="test-key",
            provider="unsupported",
        )


def test_api_key_hidden_from_repr():
    config = LLMConfig(api_key="secret-test-key")

    assert "secret-test-key" not in repr(config)


def test_load_from_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "environment-key")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")

    config = load_llm_config(tmp_path)

    assert config.api_key == "environment-key"
    assert config.model == "test-model"
    assert config.provider == "gemini"


def test_load_from_dotenv(tmp_path):
    env_file = tmp_path / ".env"

    env_file.write_text(
        "GEMINI_API_KEY=file-key\n"
        "GEMINI_MODEL=test-model\n"
        "LLM_PROVIDER=gemini\n",
        encoding="utf-8",
    )

    config = load_llm_config(tmp_path)

    assert config.api_key == "file-key"
    assert config.model == "test-model"
    assert config.provider == "gemini"


def test_environment_takes_precedence(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text(
        "GEMINI_API_KEY=file-key\n",
        encoding="utf-8",
    )

    monkeypatch.setenv(
        "GEMINI_API_KEY",
        "environment-key",
    )

    config = load_llm_config(tmp_path)

    assert config.api_key == "environment-key"


def test_missing_api_key(tmp_path):
    with pytest.raises(ValueError, match="API key"):
        load_llm_config(tmp_path)


def test_default_model_and_provider(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    config = load_llm_config(tmp_path)

    assert config.model == "gemini-3.1-flash-lite"
    assert config.provider == "gemini"


def test_configuration_is_immutable():
    config = LLMConfig(api_key="test-key")

    with pytest.raises(AttributeError):
        config.model = "another-model"
