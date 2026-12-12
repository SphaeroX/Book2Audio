"""Tests for the command line interface (fake client, no network)."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from book2audio import cli, config
from book2audio.audio import read_wav_info, require_expected_format
from book2audio.llm import FakeLLMClient

runner = CliRunner()


@pytest.fixture
def fake(clean_env: Path, monkeypatch: pytest.MonkeyPatch) -> FakeLLMClient:
    client = FakeLLMClient(audio_seconds=1.5)
    monkeypatch.setattr(cli, "build_llm_client", lambda settings: client)
    return client


def test_speak_with_fake_client_creates_wav(fake: FakeLLMClient, tmp_path: Path):
    target = tmp_path / "out" / "hello.wav"

    result = runner.invoke(
        cli.app, ["speak", "Willkommen bei Book2Audio.", "--voice", "Puck", "--out", str(target)]
    )

    assert result.exit_code == 0, result.output
    info = read_wav_info(target.read_bytes())
    require_expected_format(info)
    assert info.duration_s == pytest.approx(1.5)
    assert fake.calls[0].prompt == "Willkommen bei Book2Audio."
    assert fake.calls[0].kwargs["voice"] == "Puck"
    assert "1,5 s" in result.output or "1.5 s" in result.output


def test_speak_uses_default_voice_and_optional_style(fake: FakeLLMClient, tmp_path: Path):
    target = tmp_path / "a.wav"

    result = runner.invoke(cli.app, ["speak", "Hallo.", "--style", "ruhig", "--out", str(target)])

    assert result.exit_code == 0, result.output
    assert fake.calls[0].kwargs["voice"] == config.DEFAULT_VOICE
    assert fake.calls[0].kwargs["style"] == "ruhig"


def test_speak_refuses_text_over_one_request(fake: FakeLLMClient, tmp_path: Path):
    target = tmp_path / "a.wav"
    text = "x" * (config.SPEAK_MAX_CHARS + 1)

    result = runner.invoke(cli.app, ["speak", text, "--out", str(target)])

    assert result.exit_code != 0
    assert "2500" in result.output or "2.500" in result.output
    assert fake.calls == []
    assert not target.exists()


def test_speak_refuses_empty_text(fake: FakeLLMClient, tmp_path: Path):
    result = runner.invoke(cli.app, ["speak", "   ", "--out", str(tmp_path / "a.wav")])

    assert result.exit_code != 0
    assert fake.calls == []


def test_speak_reports_gemini_errors_in_german_without_traceback(clean_env, monkeypatch, tmp_path):
    from book2audio.llm import GeminiUnavailableError

    failing = FakeLLMClient(error=GeminiUnavailableError("Gemini ist nicht erreichbar."))
    monkeypatch.setattr(cli, "build_llm_client", lambda settings: failing)

    result = runner.invoke(cli.app, ["speak", "Hallo.", "--out", str(tmp_path / "a.wav")])

    assert result.exit_code == 1
    assert "Gemini ist nicht erreichbar." in result.output
    assert "Traceback" not in result.output


def test_speak_without_api_key_reports_missing_key(clean_env, tmp_path):
    result = runner.invoke(cli.app, ["speak", "Hallo.", "--out", str(tmp_path / "a.wav")])

    assert result.exit_code == 1
    assert "GOOGLE_API_KEY" in result.output


def test_speak_in_fake_mode_via_environment(clean_env, monkeypatch, tmp_path):
    monkeypatch.setenv("BOOK2AUDIO_FAKE_LLM", "1")
    target = tmp_path / "fake.wav"

    result = runner.invoke(cli.app, ["speak", "Hallo Welt.", "--out", str(target)])

    assert result.exit_code == 0, result.output
    require_expected_format(read_wav_info(target.read_bytes()))


def test_serve_binds_to_localhost_only(clean_env, monkeypatch):
    seen: dict = {}

    def fake_run(app, **kwargs):
        seen["app"] = app
        seen.update(kwargs)

    monkeypatch.setattr(cli.uvicorn, "run", fake_run)

    result = runner.invoke(cli.app, ["serve", "--port", "8765"])

    assert result.exit_code == 0, result.output
    assert seen["host"] == "127.0.0.1"
    assert seen["port"] == 8765
    assert "http://127.0.0.1:8765" in result.output


def test_serve_has_no_host_option():
    result = runner.invoke(cli.app, ["serve", "--host", "0.0.0.0"])

    assert result.exit_code != 0


def test_help_texts_survive_a_windows_console_codepage():
    # Rich writes help to a legacy Windows console in cp1252; a character outside it
    # (e.g. "≤") crashed `convert --help` with UnicodeEncodeError.
    import typer

    root = typer.main.get_command(cli.app)
    assert root.commands  # a group with sub-commands
    texts = [root.help or ""]
    for command in root.commands.values():
        texts.append(command.help or "")
        texts += [getattr(param, "help", None) or "" for param in command.params]

    unencodable = [text for text in texts if not _encodes_in_cp1252(text)]
    assert unencodable == []


def _encodes_in_cp1252(text: str) -> bool:
    try:
        text.encode("cp1252")
    except UnicodeEncodeError:
        return False
    return True
