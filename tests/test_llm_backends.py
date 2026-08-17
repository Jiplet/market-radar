"""Tests for radar.synthesise.call_llm's provider dispatch, focused on the
claude-cli backend. anthropic/openai are covered by test_prompt_build.py's
prompt/parsing tests; their actual HTTP calls are not exercised here (no
network in tests), only claude-cli's subprocess path, which is mocked so no
real Claude Code installation is required to run the suite.
"""

import subprocess
from unittest.mock import MagicMock, patch

import pytest

from radar import synthesise


def make_config(provider="claude-cli", model="sonnet"):
    return {"llm": {"provider": provider, "model": model, "max_tokens": 4000}}


def test_call_llm_claude_cli_success():
    fake_result = MagicMock(returncode=0, stdout="the brief text", stderr="")
    with patch("radar.synthesise.shutil.which", return_value="/usr/local/bin/claude"), \
         patch("radar.synthesise.subprocess.run", return_value=fake_result) as mock_run:
        out = synthesise.call_llm("a prompt", make_config())
    assert out == "the brief text"
    args, kwargs = mock_run.call_args
    cmd = args[0]
    assert cmd[:2] == ["claude", "-p"]
    assert "a prompt" in cmd
    assert "--model" in cmd and "sonnet" in cmd
    assert "--output-format" in cmd and "text" in cmd
    assert kwargs["timeout"] == 300


def test_call_llm_claude_cli_missing_executable_raises_runtime_error():
    with patch("radar.synthesise.shutil.which", return_value=None):
        with pytest.raises(RuntimeError, match="claude"):
            synthesise.call_llm("a prompt", make_config())


def test_call_llm_claude_cli_nonzero_exit_raises_runtime_error():
    fake_result = MagicMock(returncode=1, stdout="", stderr="auth error")
    with patch("radar.synthesise.shutil.which", return_value="/usr/local/bin/claude"), \
         patch("radar.synthesise.subprocess.run", return_value=fake_result):
        with pytest.raises(RuntimeError, match="auth error"):
            synthesise.call_llm("a prompt", make_config())


def test_call_llm_claude_cli_timeout_raises_runtime_error():
    with patch("radar.synthesise.shutil.which", return_value="/usr/local/bin/claude"), \
         patch("radar.synthesise.subprocess.run", side_effect=subprocess.TimeoutExpired(cmd="claude", timeout=300)):
        with pytest.raises(RuntimeError, match="timed out"):
            synthesise.call_llm("a prompt", make_config())


def test_call_llm_unknown_provider_raises_value_error():
    with pytest.raises(ValueError, match="unknown llm.provider"):
        synthesise.call_llm("a prompt", make_config(provider="carrier-pigeon"))


def test_call_llm_anthropic_missing_key_raises_runtime_error(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        synthesise.call_llm("a prompt", make_config(provider="anthropic", model="claude-haiku-4-5-20251001"))


def test_call_llm_openai_missing_key_raises_runtime_error(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        synthesise.call_llm("a prompt", make_config(provider="openai", model="gpt-4"))
