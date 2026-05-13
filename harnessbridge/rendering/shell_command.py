from __future__ import annotations

import re

_SHELL_LANGUAGES = frozenset({"bash", "sh", "shell"})
_FENCED_BLOCK_RE = re.compile(
    r"^[ \t]*```(?P<info>[^\n`]*)\n(?P<body>.*?)^[ \t]*```[ \t]*$",
    re.DOTALL | re.MULTILINE,
)


def extract_shell_command(text: str | None) -> str:
    if text is None or not text.strip():
        raise ValueError("No output available to extract a shell command.")

    stripped = text.strip()
    fenced_blocks = list(_FENCED_BLOCK_RE.finditer(stripped))
    if fenced_blocks:
        if len(fenced_blocks) != 1:
            raise ValueError("Expected exactly one shell command block.")
        if (
            stripped[: fenced_blocks[0].start()].strip()
            or stripped[fenced_blocks[0].end() :].strip()
        ):
            raise ValueError(
                "Shell command output must contain only one command block."
            )
        info = fenced_blocks[0].group("info").strip().lower()
        language = info.split(None, 1)[0] if info else ""
        if language not in _SHELL_LANGUAGES:
            raise ValueError("Expected a bash, sh, or shell code block.")
        command = fenced_blocks[0].group("body").strip()
        if not command:
            raise ValueError("Shell command block is empty.")
        return command

    if "```" in stripped:
        raise ValueError("Malformed shell command code block.")
    if "\n" in stripped:
        raise ValueError("Expected exactly one shell command line.")
    return stripped
