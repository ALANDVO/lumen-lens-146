"""Test suite for model configuration validation.

Tests the placeholder detection logic, provider detection, and CLI behavior.
"""

import os
import sys
import tempfile
import pytest
from unittest.mock import patch

from lumen_lens.model_config import (
    is_placeholder_config, get_valid_provider,
    suggest_real_config, _detect_provider, _is_placeholder_model,
    PLACEHOLDER_PATTERNS
)
from lumen_lens.cli import run_validation


# ---- _detect_provider tests ----

def test_detect_lm_studio():
    """LM Studio base URL should be detected."""
    provider = _detect_provider("http://localhost:1234", "some-model")
    assert provider == "lm_studio"


def test_detect_ollama():
    """Ollama base URL should be detected (via URL substring)."""
    # Ollama URL with "ollama" substring
    provider = _detect_provider("http://localhost:11434/ollama", "llama2")
    assert provider == "ollama"


def test_detect_ollama_url_substring():
    """Ollama detected by URL containing 'ollama' substring."""
    provider = _detect_provider("http://localhost:11434/ollama", "any-model")
    assert provider == "ollama"


def test_detect_openai():
    """OpenAI URL should be detected."""
    provider = _detect_provider("https://api.openai.com/v1", "gpt-4o-mini")
    assert provider == "openai"


def test_detect_unknown():
    """Unknown URL should return None."""
    provider = _detect_provider("http://unknown:8080", "model")
    assert provider is None


# ---- _is_placeholder_model tests ----

def test_is_placeholder_lm_studio():
    """LM Studio placeholder model should be detected."""
    assert _is_placeholder_model("lm_studio", "your-lmstudio-model-here") is True


def test_is_placeholder_not_placeholder():
    """Real model name should NOT be detected as placeholder."""
    assert _is_placeholder_model("lm_studio", "my-custom-model-123") is False
    assert _is_placeholder_model("lm_studio", "code-assistant") is False


# ---- is_placeholder_config tests ----

def test_is_placeholder_no_config():
    """No env vars = not a placeholder issue."""
    old_env = dict(os.environ)
    try:
        for key in ["LM_STUDIO_BASE_URL", "OLLAMA_BASE_URL", "OPENAI_API_KEY"]:
            os.environ.pop(key, None)
        result, prov = is_placeholder_config()
        assert result is False
        assert prov is None
    finally:
        os.environ.clear()
        os.environ.update(old_env)


def test_is_placeholder_real_config():
    """Real config should not be flagged as placeholder."""
    os.environ["LM_STUDIO_BASE_URL"] = "http://localhost:1234"
    os.environ["LM_STUDIO_MODEL"] = "my-real-model-name"
    try:
        result, prov = is_placeholder_config()
        assert result is False
        assert prov == "lm_studio"
    finally:
        os.environ.clear()


def test_is_placeholder_placeholder_config():
    """Placeholder LM Studio config should be detected."""
    os.environ["LM_STUDIO_BASE_URL"] = "http://localhost:1234"
    os.environ["LM_STUDIO_MODEL"] = "your-lmstudio-model-here"
    try:
        result, prov = is_placeholder_config()
        assert result is True
        assert prov == "lm_studio"
    finally:
        os.environ.clear()


# ---- get_valid_provider tests ----

def test_get_valid_provider_placeholder():
    """When placeholder detected, get_valid_provider returns None."""
    os.environ["LM_STUDIO_BASE_URL"] = "http://localhost:1234"
    os.environ["LM_STUDIO_MODEL"] = "your-lmstudio-model-here"
    try:
        provider = get_valid_provider()
        assert provider is None
    finally:
        os.environ.clear()


def test_get_valid_provider_real():
    """When real config, get_valid_provider returns provider."""
    os.environ["LM_STUDIO_BASE_URL"] = "http://localhost:1234"
    os.environ["LM_STUDIO_MODEL"] = "my-real-model"
    try:
        provider = get_valid_provider()
        assert provider == "lm_studio"
    finally:
        os.environ.clear()


# ---- suggest_real_config tests ----

def test_suggest_lm_studio():
    """LM Studio guidance text."""
    text = suggest_real_config("lm_studio")
    assert "LM Studio" in text
    assert "http://localhost:1234" in text


def test_suggest_ollama():
    """Ollama guidance text."""
    text = suggest_real_config("ollama")
    assert "Ollama" in text
    assert "ollama list" in text


def test_suggest_openai():
    """OpenAI guidance text."""
    text = suggest_real_config("openai")
    assert "OpenAI" in text
    assert "OPENAI_API_KEY" in text


# ---- PLACEHOLDER_PATTERNS tests ----

def test_placeholder_patterns_exist():
    """Placeholder patterns dict has expected keys."""
    assert "lm_studio" in PLACEHOLDER_PATTERNS
    assert "ollama" in PLACEHOLDER_PATTERNS
    assert len(PLACEHOLDER_PATTERNS["lm_studio"]) > 0


# ---- CLI run_validation tests ----

def test_cli_no_env_file(tmp_path):
    """CLI with no .env file returns exit code 2."""
    result = run_validation(str(tmp_path / ".env"))
    assert result == 2


def test_cli_valid_config(monkeypatch, tmp_path, capsys):
    """CLI with valid (non-placeholder) config returns exit code 0."""
    env_path = tmp_path / ".env"
    with open(str(env_path), "w") as f:
        f.write("LM_STUDIO_BASE_URL=http://localhost:1234\n")
        f.write("LM_STUDIO_MODEL=my-real-model\n")
    original_cwd = os.getcwd()
    try:
        os.chdir(str(tmp_path))
        with patch("builtins.input", return_value="n"):
            result = run_validation(str(env_path))
        assert result == 0
    finally:
        os.chdir(original_cwd)


def test_cli_placeholder_config_yes(monkeypatch, tmp_path, capsys):
    """CLI with placeholder config: user says yes to guidance."""
    env_path = tmp_path / ".env"
    with open(str(env_path), "w") as f:
        f.write("LM_STUDIO_BASE_URL=http://localhost:1234\n")
        f.write("LM_STUDIO_MODEL=your-lmstudio-model-here\n")
    original_cwd = os.getcwd()
    try:
        os.chdir(str(tmp_path))
        with patch("builtins.input", return_value="y"):
            result = run_validation(str(env_path))
        assert result == 0  # user accepted guidance
    finally:
        os.chdir(original_cwd)


def test_cli_placeholder_config_no(monkeypatch, tmp_path, capsys):
    """CLI with placeholder config: user says no, exit code 1."""
    env_path = tmp_path / ".env"
    with open(str(env_path), "w") as f:
        f.write("LM_STUDIO_BASE_URL=http://localhost:1234\n")
        f.write("LM_STUDIO_MODEL=your-lmstudio-model-here\n")
    original_cwd = os.getcwd()
    try:
        os.chdir(str(tmp_path))
        with patch("builtins.input", return_value="n"):
            result = run_validation(str(env_path))
        assert result == 1  # user declined to reconfigure
    finally:
        os.chdir(original_cwd)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
