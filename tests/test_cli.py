from __future__ import annotations

from tests.conftest import run_cli


def test_cli_help_lists_required_commands() -> None:
    result = run_cli("--help")
    assert result.returncode == 0
    help_text = result.stdout.lower()
    for command in ("merge", "split", "rotate", "compress", "strip-meta", "stamp"):
        assert command in help_text


def test_stamp_command_exists() -> None:
    result = run_cli("stamp", "--help")
    assert result.returncode == 0
    assert "--text" in result.stdout
    assert "--font" in result.stdout
