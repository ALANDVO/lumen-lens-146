"""Model configuration validator with placeholder detection.

Addresses the core problem from issue #1649: stock .env template ships LM Studio
active with placeholder model/key, so an unconfigured install looks configured.
Configured-checks pass placeholders; model resolution passes placeholder through,
causing first-call failure.

This module provides:
- Placeholder model pattern detection per provider
- Configuration validation at startup
- Clear onboarding guidance on failure
"""

import os
import re
from typing import Optional, Tuple, Dict, List

# Provider-specific placeholder patterns
# These are models/keys that indicate the user hasn't configured a real model
PLACEHOLDER_PATTERNS: Dict[str, List[re.Pattern]] = {
    "lm_studio": [
        re.compile(r"your-lmstudio-model-here", re.IGNORECASE),
        re.compile(r"^lm_studio/\s*$", re.IGNORECASE),
    ],
    "ollama": [
        re.compile(r"your-ollama-model-here", re.IGNORECASE),
        re.compile(r"^ollama:\s*$", re.IGNORECASE),
    ],
    "openai": [
        re.compile(r"your-openai-model-here", re.IGNORECASE),
    ],
    "anthropic": [
        re.compile(r"your-anthropic-model-here", re.IGNORECASE),
    ],
    "gemini": [
        re.compile(r"your-gemini-model-here", re.IGNORECASE),
    ],
}


def _detect_provider(base_url: str, model: str) -> Optional[str]:
    """Detect which provider the config refers to.

    Checks base_url using provider-specific substrings in a deterministic order.
    LM Studio = localhost/127.0.0.1 only (no "ollama" substring should be present).
    """
    if not base_url:
        return None

    url_lower = base_url.lower()

    # 1. Check OpenAI
    if "openai.com" in url_lower or "api.openai" in url_lower:
        return "openai"

    # 2. Check Anthropic
    if "anthropic.com" in url_lower or "api.anthropic" in url_lower:
        return "anthropic"

    # 3. Check Gemini
    if "gemini" in url_lower or "ai.google" in url_lower:
        return "gemini"

    # 4. Check Ollama - URL must contain "ollama" substring
    #    Model hint is secondary: if model is a real-sounding name (not placeholder),
    #    also consider it Ollama
    if "ollama" in url_lower:
        return "ollama"

    # 5. Check LM Studio - only localhost or 127.0.0.1
    #    Must NOT have "ollama" already matched above
    if "localhost" in url_lower or "127.0.0.1" in url_lower:
        return "lm_studio"

    # Fallback: unknown URL
    return None


def _is_placeholder_model(provider: str, model: str) -> bool:
    """Check if the model is a placeholder for the given provider."""
    if provider not in PLACEHOLDER_PATTERNS:
        return False
    for pattern in PLACEHOLDER_PATTERNS[provider]:
        if pattern.search(model):
            return True
    return False


def _load_env() -> Dict[str, str]:
    """Load relevant environment variables for model config."""
    env = {}
    for key in ["LM_STUDIO_BASE_URL", "LM_STUDIO_MODEL", "LM_STUDIO_API_KEY",
                "OLLAMA_BASE_URL", "OLLAMA_MODEL",
                "OPENAI_API_KEY", "OPENAI_MODEL",
                "ANTHROPIC_API_KEY", "ANTHROPIC_MODEL",
                "GEMINI_API_KEY", "GEMINI_MODEL"]:
        val = os.environ.get(key)
        if val is not None:
            env[key] = val
    return env


def is_placeholder_config() -> Tuple[bool, Optional[str]]:
    """Check if the current environment config uses placeholder models.

    Returns:
        (is_placeholder, detected_provider)
        - is_placeholder: True if placeholder config detected
        - detected_provider: name of the provider if placeholder, None otherwise
    """
    env = _load_env()

    # Need at least a base URL to determine provider
    base_url = env.get("LM_STUDIO_BASE_URL") or env.get("OLLAMA_BASE_URL") or env.get("OPENAI_API_KEY", "")

    if not base_url:
        # No config at all - not a placeholder issue, just no config
        return False, None

    model = env.get("LM_STUDIO_MODEL") or env.get("OLLAMA_MODEL") or env.get("OPENAI_MODEL", "")

    provider = _detect_provider(base_url, model)

    if provider is None:
        # Can't detect provider - assume not placeholder for safety
        return False, None

    if _is_placeholder_model(provider, model):
        return True, provider

    return False, provider


def get_valid_provider() -> Optional[str]:
    """Return the best non-placeholder provider detected, or None.

    Used for onboarding: if user has placeholder config, this tells them
    which provider needs reconfiguration.
    """
    is_ph, provider = is_placeholder_config()
    if is_ph:
        return None  # User needs to configure a real model
    # No placeholder detected; return first detected provider or None
    env = _load_env()
    for key in ["LM_STUDIO_BASE_URL", "OLLAMA_BASE_URL", "OPENAI_API_KEY"]:
        if key in env:
            return provider
    return None


def suggest_real_config(provider: str) -> str:
    """Generate onboarding guidance for the given provider."""
    if provider == "lm_studio":
        return (
            "LM Studio placeholder detected.\n"
            "To configure a real model:\n"
            "1. Start LM Studio and go to Models → Find More Models\n"
            "2. Select a model to download, or import a local model\n"
            "3. The base URL should be http://localhost:1234 (default LM Studio)\n"
            "4. Update your .env with the real model name from your library\n"
            "Example:\n"
            "  LM_STUDIO_BASE_URL=http://localhost:1234\n"
            "  LM_STUDIO_MODEL=<your-downloaded-model-name>"
        )
    if provider == "ollama":
        return (
            "Ollama placeholder detected.\n"
            "To configure a real model:\n"
            "1. Run: ollama list\n"
            "2. Select a model from the list, or pull one: ollama pull <model-name>\n"
            "3. Update your .env:\n"
            "  OLLAMA_BASE_URL=http://localhost:11434\n"
            "  OLLAMA_MODEL=<model-name-from-list>"
        )
    if provider == "openai":
        return (
            "OpenAI placeholder detected.\n"
            "To configure a real model:\n"
            "1. Ensure you have a valid OpenAI API key exported as OPENAI_API_KEY\n"
            "2. Set OPENAI_MODEL to a valid model name (e.g., gpt-4o-mini)\n"
            "3. Update your .env:\n"
            "  OPENAI_API_KEY=sk-your-key-here\n"
            "  OPENAI_MODEL=gpt-4o-mini"
        )
    return "Please configure a valid model provider in your .env file."


def load_config(path: str = ".env") -> Dict[str, str]:
    """Load key=value pairs from a .env file.

    Returns a dict of loaded values. Raises FileNotFoundError if path
    does not exist (caller should handle).
    """
    config = {}
    with open(path, "r") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                key, val = line.split("=", 1)
                config[key.strip()] = val.strip()
    return config
