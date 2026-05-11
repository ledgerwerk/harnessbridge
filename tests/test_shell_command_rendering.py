from __future__ import annotations

import pytest

from harnessbridge.rendering.shell_command import extract_shell_command


def test_extract_shell_command_from_bash_block() -> None:
    assert extract_shell_command("```bash\necho hi\n```") == "echo hi"


def test_extract_shell_command_accepts_sh_and_shell_blocks() -> None:
    assert extract_shell_command("```sh\necho hi\n```") == "echo hi"
    assert extract_shell_command("```shell\necho hi\n```") == "echo hi"


def test_extract_shell_command_accepts_plain_single_line() -> None:
    assert extract_shell_command(" echo hi \n") == "echo hi"


def test_extract_shell_command_rejects_multiple_blocks() -> None:
    with pytest.raises(ValueError, match="exactly one"):
        extract_shell_command("```bash\necho hi\n```\n```bash\necho bye\n```")


def test_extract_shell_command_rejects_prose_around_block() -> None:
    with pytest.raises(ValueError, match="only one command block"):
        extract_shell_command("Run this:\n```bash\necho hi\n```")


def test_extract_shell_command_rejects_non_shell_block() -> None:
    with pytest.raises(ValueError, match="bash, sh, or shell"):
        extract_shell_command("```python\nprint('hi')\n```")


def test_extract_shell_command_rejects_empty_output() -> None:
    with pytest.raises(ValueError, match="No output"):
        extract_shell_command(" \n")


def test_extract_shell_command_rejects_multiline_plain_output() -> None:
    with pytest.raises(ValueError, match="one shell command line"):
        extract_shell_command("echo hi\necho bye")
