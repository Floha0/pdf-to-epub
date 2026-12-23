"""The Ember API key: read from the system keyring only when it is needed.

Store it once, in your own terminal (it prompts, so nothing reaches history):

    secret-tool store --label="pdf2epub ember" service pdf2epub account ember
"""

from __future__ import annotations

import os
import subprocess

ENV_VAR = "PDF2EPUB_EMBER_KEY"
STORE_COMMAND = 'secret-tool store --label="pdf2epub ember" service pdf2epub account ember'


class MissingKey(RuntimeError):
    pass


class Secret:
    """Holds a key without showing it in repr, str, logs or tracebacks."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def reveal(self) -> str:
        return self._value

    def redact(self, text: str) -> str:
        return text.replace(self._value, "***") if self._value else text

    def __repr__(self) -> str:
        return "Secret(***)"

    __str__ = __repr__

    def __reduce__(self):
        raise TypeError("a Secret cannot be serialized")


_env_key: Secret | None = None


def _check_key(value: str) -> None:
    if not value:
        raise ValueError("API anahtarı boş olamaz.")
    if len(value) > 500:
        raise ValueError("API anahtarı çok uzun.")
    if any(c.isspace() for c in value) or not value.isascii() or not value.isprintable():
        raise ValueError("API anahtarı geçersiz karakterler içeriyor.")


def take_env_key() -> None:
    """Move a key given in the environment into this module."""
    global _env_key
    # Removed from the environment so that poppler and hunspell do not inherit it.
    value = os.environ.pop(ENV_VAR, "").strip()
    if not value:
        return
    try:
        _check_key(value)
    except ValueError as e:
        raise MissingKey(f"{ENV_VAR}: {e}") from None
    _env_key = Secret(value)


def load_ember_key() -> Secret:
    take_env_key()
    if _env_key is not None:
        return _env_key
    try:
        done = subprocess.run(
            ["secret-tool", "lookup", "service", "pdf2epub", "account", "ember"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        value = done.stdout.strip() if done.returncode == 0 else ""
    except (FileNotFoundError, subprocess.TimeoutExpired):
        value = ""
    if not value:
        raise MissingKey(f"No Ember API key found. Store it with:\n  {STORE_COMMAND}")
    return Secret(value)


def store_ember_key(value: str) -> None:
    global _env_key
    if not isinstance(value, str):
        raise ValueError("API anahtarı geçersiz.")
    value = value.strip()
    _check_key(value)
    try:
        done = subprocess.run(
            ["secret-tool", "store", "--label=pdf2epub ember", "service", "pdf2epub", "account", "ember"],
            input=value,
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        raise RuntimeError("API anahtarı sistem anahtarlığına kaydedilemedi.") from None
    if done.returncode != 0:
        raise RuntimeError("API anahtarı sistem anahtarlığına kaydedilemedi.")
    _env_key = None  # the key just saved counts from now on


def has_ember_key() -> bool:
    try:
        take_env_key()
    except MissingKey:
        return False
    if _env_key is not None:
        return True
    try:
        done = subprocess.run(
            ["secret-tool", "lookup", "service", "pdf2epub", "account", "ember"],
            capture_output=True,
            text=True,
            timeout=60,
        )
    except Exception:
        return False
    return done.returncode == 0 and bool((done.stdout or "").strip())


def delete_ember_key() -> None:
    global _env_key
    _env_key = None
    os.environ.pop(ENV_VAR, None)
    try:
        done = subprocess.run(
            ["secret-tool", "clear", "service", "pdf2epub", "account", "ember"],
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        raise RuntimeError("API anahtarı sistem anahtarlığından silinemedi.") from None
    if done.returncode != 0:
        raise RuntimeError("API anahtarı sistem anahtarlığından silinemedi.")
