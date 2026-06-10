from __future__ import annotations

from harnessbridge.shell.parser import parse_shell_line


def test_parse_prefixed_set_command() -> None:
    parsed = parse_shell_line("pi set write-root .")

    assert parsed.harness == "pi"
    assert parsed.verb == "set"
    assert parsed.args == ("write-root", ".")


def test_parse_prefixed_run_command() -> None:
    parsed = parse_shell_line("codex run 'add feature c'")

    assert parsed.harness == "codex"
    assert parsed.verb == "run"
    assert parsed.args == ("add feature c",)


def test_parse_slash_prompt_shorthand() -> None:
    parsed = parse_shell_line("/coverage 1")

    assert parsed.harness is None
    assert parsed.verb == "slash-prompt"
    assert parsed.args == ("/coverage", "1")
