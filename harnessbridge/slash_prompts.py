from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

from harnessbridge.errors import LaunchError

if TYPE_CHECKING:
    from harnessbridge.config import ConfigLayer, MergedConfig

_ALLOWED_FRONTMATTER_KEYS: Final = {
    "description",
    "argument-hint",
    "harness",
    "agent",
    "model",
    "variant",
}
_SLICE_RE = re.compile(r"\$\{@:(?P<start>[1-9][0-9]*)(?::(?P<length>[0-9]+))?\}")
_SLASH_PROMPT_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
_SLASH_PROMPT_LINE_PATTERN = re.compile(
    r"^(?P<indent>[ \t]*)"
    r"(?P<prefix>//?)"
    r"(?P<name>[A-Za-z0-9][A-Za-z0-9_-]*)"
    r"(?P<args>(?:[ \t].*)?)"
    r"(?P<newline>\r?\n?)$"
)
_RUNTIME_FIELDS: Final = (
    ("harness", "harness"),
    ("model", "model"),
    ("agent_name", "agent"),
    ("variant", "variant"),
)


@dataclass(slots=True, frozen=True)
class SlashPromptDefinition:
    name: str
    description: str
    body: str
    argument_hint: str | None = None
    harness: str | None = None
    agent: str | None = None
    model: str | None = None
    variant: str | None = None
    source_path: Path | None = None
    source_kind: str = "prompt"


@dataclass(slots=True, frozen=True)
class SlashPromptInvocation:
    name: str
    raw_line: str
    args: tuple[str, ...]
    source_path: Path | None = None


@dataclass(slots=True, frozen=True)
class SlashPromptRuntimeOverride:
    field_name: str
    value: str
    slash_prompt_name: str
    source_path: Path | None = None


@dataclass(slots=True, frozen=True)
class SlashPromptExpansionResult:
    text: str
    invocations: tuple[SlashPromptInvocation, ...]
    applied_runtime_overrides: dict[str, SlashPromptRuntimeOverride]


def discover_slash_prompt_files(
    layers: tuple[ConfigLayer, ...] | list[ConfigLayer],
) -> dict[str, Path]:
    discovered: dict[str, Path] = {}
    for layer in layers:
        prompt_dir = layer.root / "prompts"
        if not prompt_dir.exists():
            continue
        if not prompt_dir.is_dir():
            raise LaunchError(f"Prompt root is not a directory: {prompt_dir}")
        for path in sorted(prompt_dir.glob("*.md")):
            name = validate_slash_prompt_name(path.stem, source_path=path)
            discovered[name] = path.resolve()
    return discovered


def discover_slash_prompts(merged_config: MergedConfig) -> dict[str, Path]:
    return discover_slash_prompt_files(merged_config.layers)


def list_slash_prompt_definitions(
    merged_config: MergedConfig,
) -> tuple[SlashPromptDefinition, ...]:
    return tuple(
        load_slash_prompt_definition(path)
        for _, path in sorted(discover_slash_prompts(merged_config).items())
    )


def resolve_slash_prompt(
    name: str,
    *,
    merged_config: MergedConfig | None = None,
    slash_prompt_files: dict[str, Path] | None = None,
) -> SlashPromptDefinition | None:
    if slash_prompt_files is None:
        if merged_config is None:
            raise TypeError(
                "resolve_slash_prompt requires merged_config or slash_prompt_files"
            )
        slash_prompt_files = discover_slash_prompts(merged_config)
    path = slash_prompt_files.get(name)
    if path is None:
        return None
    return load_slash_prompt_definition(path)


def load_slash_prompt_definition(path: Path) -> SlashPromptDefinition:
    resolved_path = path.resolve()
    name = validate_slash_prompt_name(resolved_path.stem, source_path=resolved_path)
    try:
        text = resolved_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise LaunchError(f"Failed to read prompt file {resolved_path}: {exc}") from exc
    return _parse_slash_prompt_definition(
        name,
        text,
        source_path=resolved_path,
        source_kind=_source_kind_for_path(resolved_path),
    )


def expand_slash_prompts(
    text: str,
    *,
    slash_prompt_files: dict[str, Path],
    prompt_args: tuple[str, ...] = (),
    max_depth: int = 10,
) -> SlashPromptExpansionResult:
    registry = _SlashPromptRegistry(slash_prompt_files)
    return _expand_text(
        text,
        registry=registry,
        stack=(),
        prompt_args=prompt_args,
        max_depth=max_depth,
    )


def validate_slash_prompt_name(name: str, *, source_path: Path | None = None) -> str:
    if _SLASH_PROMPT_NAME_PATTERN.fullmatch(name):
        return name
    if source_path is not None:
        raise LaunchError(
            f"Invalid prompt filename {source_path.name!r} at {source_path}."
        )
    raise LaunchError(f"Invalid prompt name {name!r}.")


def slash_prompt_invocation_payloads(
    invocations: tuple[SlashPromptInvocation, ...] | list[SlashPromptInvocation],
) -> list[dict[str, object]]:
    return [
        {
            "name": invocation.name,
            "raw_line": invocation.raw_line,
            "args": list(invocation.args),
            "source_path": (
                str(invocation.source_path)
                if invocation.source_path is not None
                else None
            ),
        }
        for invocation in invocations
    ]


def slash_prompt_runtime_override_payload(
    override: SlashPromptRuntimeOverride,
) -> dict[str, object]:
    return {
        "field_name": override.field_name,
        "value": override.value,
        "slash_prompt_name": override.slash_prompt_name,
        "source_path": (
            str(override.source_path) if override.source_path is not None else None
        ),
    }


def slash_prompt_runtime_override_payloads(
    overrides: dict[str, SlashPromptRuntimeOverride],
) -> dict[str, dict[str, object]]:
    return {
        field_name: slash_prompt_runtime_override_payload(override)
        for field_name, override in sorted(overrides.items())
    }


def slash_prompt_definition_payload(
    definition: SlashPromptDefinition,
) -> dict[str, object]:
    return {
        "name": definition.name,
        "description": definition.description,
        "body": definition.body,
        "argument_hint": definition.argument_hint,
        "harness": definition.harness,
        "agent": definition.agent,
        "model": definition.model,
        "variant": definition.variant,
        "source_path": (
            str(definition.source_path) if definition.source_path is not None else None
        ),
        "source_kind": definition.source_kind,
    }


def _parse_slash_prompt_definition(
    name: str,
    text: str,
    *,
    source_path: Path | None,
    source_kind: str,
) -> SlashPromptDefinition:
    source_text = _display_path(source_path)
    values, body = _parse_frontmatter(name, text, source_text=source_text)
    description = values.get("description") or _infer_description(body)
    if description is None:
        raise LaunchError(f"Prompt '/{name}' from {source_text} is missing a body.")
    return SlashPromptDefinition(
        name=name,
        description=description,
        body=body,
        argument_hint=values.get("argument-hint"),
        harness=values.get("harness"),
        agent=values.get("agent"),
        model=values.get("model"),
        variant=values.get("variant"),
        source_path=source_path,
        source_kind=source_kind,
    )


def _strip_quotes(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def _expand_text(
    text: str,
    *,
    registry: _SlashPromptRegistry,
    stack: tuple[str, ...],
    prompt_args: tuple[str, ...],
    max_depth: int,
) -> SlashPromptExpansionResult:
    output: list[str] = []
    invocations: list[SlashPromptInvocation] = []
    applied_runtime_overrides: dict[str, SlashPromptRuntimeOverride] = {}
    for line in text.splitlines(keepends=True):
        match = _SLASH_PROMPT_LINE_PATTERN.fullmatch(line)
        if match is None:
            output.append(line)
            continue
        indent = match.group("indent")
        prefix = match.group("prefix")
        name = match.group("name")
        args_text = match.group("args")
        newline = match.group("newline")
        if prefix == "//":
            output.append(f"{indent}/{name}{args_text}{newline}")
            continue
        if len(stack) >= max_depth:
            cycle = " -> ".join([*stack, name])
            raise LaunchError(f"Slash prompt expansion depth exceeded: {cycle}")
        if name in stack:
            cycle = " -> ".join([*stack, name])
            raise LaunchError(f"Slash prompt expansion cycle detected: {cycle}")
        definition = registry.resolve(name)
        args = _parse_slash_prompt_args(name, args_text.strip())
        if not args and not stack and prompt_args:
            args = list(prompt_args)
        invocation = SlashPromptInvocation(
            name=name,
            raw_line=line.rstrip("\r\n"),
            args=tuple(args),
            source_path=definition.source_path,
        )
        invocations.append(invocation)
        _merge_runtime_overrides(
            applied_runtime_overrides,
            definition=definition,
        )
        substituted_body = _substitute_placeholders(definition.body, args)
        nested = _expand_text(
            substituted_body,
            registry=registry,
            stack=(*stack, name),
            prompt_args=(),
            max_depth=max_depth,
        )
        invocations.extend(nested.invocations)
        for field_name, override in nested.applied_runtime_overrides.items():
            _merge_runtime_override(
                applied_runtime_overrides,
                field_name,
                override,
            )
        output.append(_apply_indent(nested.text, indent))
    return SlashPromptExpansionResult(
        text="".join(output),
        invocations=tuple(invocations),
        applied_runtime_overrides=applied_runtime_overrides,
    )


def _parse_slash_prompt_args(name: str, text: str) -> list[str]:
    if not text:
        return []
    try:
        return shlex.split(text)
    except ValueError as exc:
        raise LaunchError(
            f"Failed to parse arguments for prompt '/{name}': {exc}"
        ) from exc


def _substitute_placeholders(body: str, args: list[str]) -> str:
    output: list[str] = []
    index = 0
    all_args = " ".join(args)
    while index < len(body):
        current = body[index]
        if current != "$":
            output.append(current)
            index += 1
            continue
        if body.startswith("$ARGUMENTS", index):
            output.append(all_args)
            index += len("$ARGUMENTS")
            continue
        if body.startswith("${@:", index):
            match = _SLICE_RE.match(body, index)
            if match is None:
                placeholder = _invalid_slice_placeholder(body, index)
                raise LaunchError(
                    f"Invalid argument slice placeholder {placeholder!r}."
                )
            output.append(
                _slice_args(
                    args,
                    start_text=match.group("start"),
                    length_text=match.group("length"),
                )
            )
            index = match.end()
            continue
        if index + 1 >= len(body):
            output.append("$")
            break
        token = body[index + 1]
        if token == "$":
            output.append("$")
            index += 2
            continue
        if token in {"@", "*"}:
            output.append(all_args)
            index += 2
            continue
        if token == "#":
            output.append(str(len(args)))
            index += 2
            continue
        if token.isdigit() and token != "0":
            token_end = index + 2
            while token_end < len(body) and body[token_end].isdigit():
                token_end += 1
            position = int(body[index + 1 : token_end]) - 1
            output.append(args[position] if position < len(args) else "")
            index = token_end
            continue
        output.append("$")
        index += 1
    return "".join(output)


def _parse_frontmatter(
    name: str,
    text: str,
    *,
    source_text: str,
) -> tuple[dict[str, str], str]:
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return {}, text
    frontmatter_end = None
    values: dict[str, str] = {}
    for index in range(1, len(lines)):
        stripped = lines[index].strip()
        if stripped == "---":
            frontmatter_end = index
            break
        if not stripped:
            raise LaunchError(
                f"Malformed frontmatter in prompt '/{name}' from {source_text}."
            )
        key, separator, raw_value = lines[index].partition(":")
        if separator != ":" or not key.strip():
            raise LaunchError(
                f"Malformed frontmatter in prompt '/{name}' from {source_text}."
            )
        normalized_key = key.strip()
        if normalized_key not in _ALLOWED_FRONTMATTER_KEYS:
            raise LaunchError(
                f"Unknown frontmatter key {normalized_key!r} "
                f"in prompt '/{name}' from {source_text}."
            )
        value = raw_value.strip()
        if not value:
            raise LaunchError(
                f"Malformed frontmatter in prompt '/{name}' from {source_text}."
            )
        values[normalized_key] = _strip_quotes(value)
    if frontmatter_end is None:
        raise LaunchError(
            f"Malformed frontmatter in prompt '/{name}' from {source_text}."
        )
    return values, "".join(lines[frontmatter_end + 1 :])


def _infer_description(body: str) -> str | None:
    for line in body.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            return stripped.lstrip("#").strip() or stripped
        return stripped
    return None


def _slice_args(args: list[str], *, start_text: str, length_text: str | None) -> str:
    start = int(start_text) - 1
    if start >= len(args):
        return ""
    if length_text is None:
        selected = args[start:]
    else:
        length = int(length_text)
        selected = args[start : start + length]
    return " ".join(selected)


def _invalid_slice_placeholder(body: str, index: int) -> str:
    end = body.find("}", index)
    if end == -1:
        return body[index:]
    return body[index : end + 1]


def _source_kind_for_path(path: Path) -> str:
    return "prompt"


def _apply_indent(text: str, indent: str) -> str:
    if not indent or not text:
        return text
    return "".join(f"{indent}{line}" for line in text.splitlines(keepends=True))


def _merge_runtime_overrides(
    applied_runtime_overrides: dict[str, SlashPromptRuntimeOverride],
    *,
    definition: SlashPromptDefinition,
) -> None:
    for field_name, attribute in _RUNTIME_FIELDS:
        value = getattr(definition, attribute)
        if value is None:
            continue
        _merge_runtime_override(
            applied_runtime_overrides,
            field_name,
            SlashPromptRuntimeOverride(
                field_name=field_name,
                value=value,
                slash_prompt_name=definition.name,
                source_path=definition.source_path,
            ),
        )


def _merge_runtime_override(
    applied_runtime_overrides: dict[str, SlashPromptRuntimeOverride],
    field_name: str,
    override: SlashPromptRuntimeOverride,
) -> None:
    existing = applied_runtime_overrides.get(field_name)
    if existing is None:
        applied_runtime_overrides[field_name] = override
        return
    if existing.value == override.value:
        return
    raise LaunchError(
        f"Prompt '/{override.slash_prompt_name}' "
        f"from {_display_path(override.source_path)} "
        f"sets {field_name.replace('_name', '')} to {override.value!r}, "
        f"but prompt '/{existing.slash_prompt_name}' "
        f"from {_display_path(existing.source_path)} "
        f"already set it to {existing.value!r}."
    )


def _display_path(path: Path | None) -> str:
    if path is None:
        return "<unknown>"
    return str(path)


class _SlashPromptRegistry:
    def __init__(self, slash_prompt_files: dict[str, Path]) -> None:
        self._slash_prompt_files = dict(slash_prompt_files)
        self._definitions: dict[str, SlashPromptDefinition] = {}

    def resolve(self, name: str) -> SlashPromptDefinition:
        validate_slash_prompt_name(name)
        if name not in self._definitions:
            path = self._slash_prompt_files.get(name)
            if path is None:
                raise LaunchError(f"Unknown slash prompt '/{name}'.")
            self._definitions[name] = load_slash_prompt_definition(path)
        return self._definitions[name]
