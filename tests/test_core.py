import argparse
import json
import os
import pickle
import subprocess

import pytest

from pdf2epub import cli, secrets
from pdf2epub.config import Config, Prices
from pdf2epub.models import Block, PageText, Usage


@pytest.fixture(autouse=True)
def no_kept_key(monkeypatch):
    monkeypatch.setattr(secrets, "_env_key", None)
    monkeypatch.delenv(secrets.ENV_VAR, raising=False)


def test_page_round_trip():
    page = PageText(3, "ember", [Block("heading", "Birinci Bölüm", 1), Block("paragraph", "Işık söndü.")], printed_page="17")
    assert PageText.from_dict(json.loads(json.dumps(page.to_dict()))) == page
    assert page.text == "Birinci Bölüm\n\nIşık söndü."


def test_unknown_block_type_rejected():
    with pytest.raises(ValueError):
        Block("nonsense", "x")


def test_local_mode_never_uses_ember():
    assert not Config("tr", mode="local").uses_ember


def test_cost_per_million():
    assert Prices().cost(Usage(1_000_000, 1_000_000, 1_000_000)) == pytest.approx(0.422)


def test_secret_is_never_shown(monkeypatch):
    monkeypatch.setenv(secrets.ENV_VAR, "fake-value-123")
    key = secrets.load_ember_key()
    assert key.reveal() == "fake-value-123"
    assert secrets.ENV_VAR not in os.environ  # not inherited by child processes
    assert "fake-value" not in f"{key} {key!r} {[key]}"
    assert key.redact("error: fake-value-123") == "error: ***"
    with pytest.raises(TypeError):
        pickle.dumps(key)


def test_environment_key_is_taken_at_once_and_kept(monkeypatch):
    def no_keyring(*args, **kwargs):
        raise AssertionError("the keyring must not be asked")

    monkeypatch.setattr(secrets.subprocess, "run", no_keyring)
    monkeypatch.setenv(secrets.ENV_VAR, " fake-value-123\n")
    secrets.take_env_key()
    assert secrets.ENV_VAR not in os.environ
    assert secrets.has_ember_key()
    assert secrets.load_ember_key().reveal() == "fake-value-123"
    assert secrets.load_ember_key().reveal() == "fake-value-123"  # a second job
    assert secrets.has_ember_key()


def test_has_key_moves_it_out_of_the_environment(monkeypatch):
    monkeypatch.setenv(secrets.ENV_VAR, "fake-value-123")
    assert secrets.has_ember_key()
    assert secrets.ENV_VAR not in os.environ


@pytest.mark.parametrize("bad", ["fake value", "fake-\tvalue", "sahte-değer", "x" * 501, "fake\x01value"])
def test_bad_environment_key_is_refused_without_showing_it(monkeypatch, bad):
    monkeypatch.setenv(secrets.ENV_VAR, bad)
    with pytest.raises(secrets.MissingKey) as caught:
        secrets.take_env_key()
    assert bad not in str(caught.value) and caught.value.__cause__ is None
    assert secrets.ENV_VAR not in os.environ
    assert secrets._env_key is None


def test_deleting_the_key_forgets_the_kept_one(monkeypatch):
    monkeypatch.setattr(
        secrets.subprocess, "run", lambda args, **kw: subprocess.CompletedProcess(args, 0 if args[1] == "clear" else 1, "", "")
    )
    monkeypatch.setenv(secrets.ENV_VAR, "fake-value-123")
    secrets.take_env_key()
    secrets.delete_ember_key()
    assert not secrets.has_ember_key()


def test_cli_takes_the_environment_key_first(monkeypatch, capsys):
    monkeypatch.setenv(secrets.ENV_VAR, "fake-value-123")
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    assert secrets.ENV_VAR not in os.environ
    monkeypatch.setenv(secrets.ENV_VAR, "bad value")
    assert cli.main([]) == 1
    assert "bad value" not in capsys.readouterr().err


def test_huge_page_range_is_refused():
    assert cli.parse_pages("99999-100000") == [99999, 100000]
    with pytest.raises(argparse.ArgumentTypeError, match="geçersiz sayfa aralığı"):
        cli.parse_pages("100000-100001")


def test_a_key_saved_later_replaces_the_environment_key(monkeypatch):
    monkeypatch.setenv(secrets.ENV_VAR, "FAKE-old")
    monkeypatch.setattr(
        secrets.subprocess, "run", lambda args, **kw: subprocess.CompletedProcess(args, 0, "FAKE-new" if "lookup" in args else "", "")
    )
    assert secrets.load_ember_key().reveal() == "FAKE-old"
    secrets.store_ember_key("FAKE-new")
    assert secrets.load_ember_key().reveal() == "FAKE-new"
