"""CLI entry point for Lumen Lens model configuration validation.

Runs at startup to validate model configuration and guide users away from
placeholder models. Exits with code 0 if config is valid, 1 if placeholder
detected and user declines to reconfigure.
"""

import os
import sys
from typing import Dict
from .model_config import is_placeholder_config, get_valid_provider, \
    suggest_real_config, load_config

PROMPT_DEFER = "DEFER"  # special return value for "try again later"


def _read_env_file(path: str) -> Dict[str, str]:
    """Read .env file, return dict."""
    try:
        return load_config(path)
    except FileNotFoundError:
        return {}


def _write_env_file(path: str, config: Dict[str, str]) -> None:
    """Write config dict back to .env file."""
    with open(path, "w") as f:
        for key, val in sorted(config.items()):
            f.write(f"{key}={val}\n")


def _apply_env_config(config: Dict[str, str]) -> None:
    """Merge config dict entries into os.environ (overwriting existing)."""
    for key, val in config.items():
        os.environ[key] = val


def _prompt_replace_config(env_path: str, current_config: Dict[str, str]) -> bool:
    """Prompt user to replace placeholder config with real values."""
    print("\n" + "=" * 60)
    print("PLACEHOLDER MODEL CONFIGURATION DETECTED")
    print("=" * 60)
    print(suggest_real_config(current_config.get("PROVIDER", "unknown")))
    print()

    while True:
        choice = input(
            "Would you like to update your .env file with a real model "
            "configuration? (y/n/q to quit): "
        ).strip().lower()
        if choice in ("y", "yes"):
            return True
        if choice in ("n", "no"):
            return False
        if choice in ("q", "quit"):
            print("Aborting. Please fix .env manually and restart.")
            sys.exit(1)


def run_validation(env_path: str = ".env") -> int:
    """Run model config validation.

    Returns:
        0 if config is valid (no placeholder) or user accepted guidance
        1 if placeholder detected and user declined to reconfigure
        2 if no configuration found at all
    """
    # Load .env file first, merge into os.environ so is_placeholder_config can read it
    config = _read_env_file(env_path)
    if config:
        _apply_env_config(config)

    # Reload config after merging (in case env was modified)
    config = _read_env_file(env_path)

    if not config:
        print("No .env file found at", os.path.abspath(env_path))
        print("Creating minimal .env with placeholder detection prompt.")
        # Write a sentinel .env so next run detects the issue
        _write_env_file(env_path, {"PROVIDER": "none"})
        print("Please edit .env with your model provider configuration.")
        return 2

    # Check for placeholder configuration
    # is_placeholder_config now reads from os.environ (which has .env values merged)
    is_ph, provider = is_placeholder_config()

    if not is_ph and provider is not None:
        # Valid configuration detected - no placeholder
        print("Model configuration valid: provider detected, no placeholders.")
        return 0

    # Placeholder detected or undetectable config
    if provider is None:
        print("No recognized model provider found in .env configuration.")
        print("Supported providers: LM Studio, Ollama, OpenAI, Anthropic, Gemini")
        # Ask if they want to configure
        while True:
            choice = input(
                "Would you like guidance on configuring a model provider? (y/n): "
            ).strip().lower()
            if choice in ("y", "yes"):
                print(suggest_real_config("unknown"))
                return 0
            if choice in ("n", "no"):
                return 0
            print("Please enter y or n.")

    # Placeholder detected
    replaced = _prompt_replace_config(env_path, config)

    if replaced:
        # Write updated config - mark that user acknowledged
        config["PROVIDER"] = provider or "unknown"
        _write_env_file(env_path, config)
        print("\n .env updated. Please restart with real model configuration.")
        return 0
    else:
        print("Using placeholder configuration. Engagement will be blocked "
              "until configuration is updated.")
        return 1


def main():
    """CLI entry point."""
    env_path = os.environ.get("LUMEN_LENS_ENV", ".env")
    exit_code = run_validation(env_path)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
