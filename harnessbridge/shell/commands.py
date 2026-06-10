from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from harnessbridge.adapters import supported_harnesses
from harnessbridge.errors import LaunchError
from harnessbridge.shell.parser import ParsedShellCommand
from harnessbridge.shell.state import ShellState

_BOOL_TRUE = {"1", "true", "yes", "on"}
_BOOL_FALSE = {"0", "false", "no", "off"}


@dataclass(slots=True, frozen=True)
class ShellSettingSpec:
    name: str
    field_name: str | None = None
    kind: str = "text"
    provider: str | None = None
    shell_field: str | None = None
    values: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()

    def matches(self, name: str) -> bool:
        return name == self.name or name in self.aliases


COMMON_SETTINGS = (
    ShellSettingSpec("profile", field_name="config_profile"),
    ShellSettingSpec("model", field_name="model"),
    ShellSettingSpec("agent", field_name="agent_name"),
    ShellSettingSpec("variant", field_name="variant"),
    ShellSettingSpec(
        "session-mode",
        field_name="session_mode",
        kind="enum",
        values=("harnessbridge", "native"),
    ),
    ShellSettingSpec(
        "disable-extensions", field_name="disable_extensions", kind="bool"
    ),
    ShellSettingSpec("title", field_name="title"),
    ShellSettingSpec("cwd", field_name="cwd", kind="path"),
    ShellSettingSpec("timeout", field_name="timeout", kind="float"),
    ShellSettingSpec(
        "prompt-template-file",
        field_name="prompt_template_file",
        kind="path",
        aliases=("prompt-template",),
    ),
    ShellSettingSpec("thread", field_name="thread_file", kind="path"),
    ShellSettingSpec("thread-max-chars", field_name="thread_max_chars", kind="int"),
    ShellSettingSpec("thread-auto", kind="bool", shell_field="thread_auto"),
    ShellSettingSpec("read-root", field_name="read_roots", kind="path_list"),
    ShellSettingSpec("write-root", field_name="write_roots", kind="path_list"),
    ShellSettingSpec("env", field_name="env_items", kind="env_list"),
    ShellSettingSpec("env-file", field_name="env_file", kind="path"),
    ShellSettingSpec(
        "capture-strategy",
        field_name="capture_strategy",
        kind="enum",
        values=("full", "tail", "off"),
    ),
    ShellSettingSpec("debug", kind="bool", shell_field="debug"),
    ShellSettingSpec(
        "output",
        field_name="output_mode",
        kind="enum",
        values=(
            "human",
            "json",
            "markdown",
            "raw",
            "final-message",
            "shell-command",
            "quiet",
        ),
    ),
    ShellSettingSpec(
        "view",
        field_name="view_mode",
        kind="enum",
        values=("compact", "standard", "audit"),
    ),
    ShellSettingSpec(
        "verbosity",
        field_name="verbosity",
        kind="enum",
        values=("compact", "normal", "verbose"),
    ),
)

PROVIDER_SETTINGS = (
    ShellSettingSpec("provider", field_name="pi_provider", provider="pi"),
    ShellSettingSpec("thinking", field_name="pi_thinking", provider="pi"),
    ShellSettingSpec("tool", field_name="pi_tools", kind="text_list", provider="pi"),
    ShellSettingSpec("no-tools", field_name="pi_no_tools", kind="bool", provider="pi"),
    ShellSettingSpec("session-dir", field_name="pi_session_dir", provider="pi"),
    ShellSettingSpec("continue", field_name="pi_continue", kind="bool", provider="pi"),
    ShellSettingSpec("resume", field_name="pi_resume", provider="pi"),
    ShellSettingSpec("offline", field_name="pi_offline", kind="bool", provider="pi"),
    ShellSettingSpec("sandbox", field_name="codex_sandbox", provider="codex"),
    ShellSettingSpec("codex-profile", field_name="codex_profile", provider="codex"),
    ShellSettingSpec(
        "add-dir",
        field_name="codex_add_dirs",
        kind="path_list",
        provider="codex",
    ),
    ShellSettingSpec(
        "config-override",
        field_name="codex_config_overrides",
        kind="kv_map",
        provider="codex",
    ),
    ShellSettingSpec(
        "dangerously-bypass",
        field_name="codex_dangerously_bypass_approvals_and_sandbox",
        kind="bool",
        provider="codex",
    ),
    ShellSettingSpec(
        "permission-preset",
        field_name="copilot_permission_preset",
        kind="enum",
        provider="copilot",
        values=("default", "allow-all-tools", "allow-all"),
    ),
    ShellSettingSpec(
        "add-dir",
        field_name="copilot_add_dirs",
        kind="path_list",
        provider="copilot",
    ),
    ShellSettingSpec(
        "allow-all-paths",
        field_name="copilot_allow_all_paths",
        kind="bool",
        provider="copilot",
    ),
    ShellSettingSpec(
        "allow-tool",
        field_name="copilot_allow_tools",
        kind="text_list",
        provider="copilot",
    ),
    ShellSettingSpec(
        "deny-tool",
        field_name="copilot_deny_tools",
        kind="text_list",
        provider="copilot",
    ),
    ShellSettingSpec(
        "allow-url",
        field_name="copilot_allow_urls",
        kind="text_list",
        provider="copilot",
    ),
    ShellSettingSpec(
        "deny-url",
        field_name="copilot_deny_urls",
        kind="text_list",
        provider="copilot",
    ),
    ShellSettingSpec(
        "allow-all-urls",
        field_name="copilot_allow_all_urls",
        kind="bool",
        provider="copilot",
    ),
    ShellSettingSpec(
        "continue", field_name="copilot_continue", kind="bool", provider="copilot"
    ),
    ShellSettingSpec("resume", field_name="copilot_resume", provider="copilot"),
    ShellSettingSpec(
        "auto-title",
        field_name="opencode_auto_title",
        kind="bool",
        provider="opencode",
    ),
    ShellSettingSpec(
        "title-prefix", field_name="opencode_title_prefix", provider="opencode"
    ),
    ShellSettingSpec(
        "disable-prune",
        field_name="opencode_disable_prune",
        kind="bool",
        provider="opencode",
    ),
    ShellSettingSpec(
        "disable-autocompact",
        field_name="opencode_disable_autocompact",
        kind="bool",
        provider="opencode",
    ),
    ShellSettingSpec(
        "disable-claude-code-skills",
        field_name="opencode_disable_claude_code_skills",
        kind="bool",
        provider="opencode",
    ),
    ShellSettingSpec(
        "disable-default-plugins",
        field_name="opencode_disable_default_plugins",
        kind="bool",
        provider="opencode",
    ),
    ShellSettingSpec(
        "permission-json",
        field_name="opencode_permission_json",
        provider="opencode",
    ),
    ShellSettingSpec("custom-profile", field_name="custom_profile", provider="custom"),
)

SHELL_VERBS = (
    "show",
    "use",
    "set",
    "unset",
    "add",
    "remove",
    "clear",
    "run",
    "prompt",
    "preview",
    "dry-run",
    "native",
    "interactive",
    "prompts",
    "exit",
    "quit",
)


def supported_commands() -> tuple[str, ...]:
    return SHELL_VERBS


def setting_names(*, harness: str | None) -> tuple[str, ...]:
    specs = list(COMMON_SETTINGS)
    if harness is not None:
        specs.extend(spec for spec in PROVIDER_SETTINGS if spec.provider == harness)
    names = {spec.name for spec in specs}
    return tuple(sorted(names))


def resolve_setting(
    name: str,
    *,
    harness: str | None,
) -> ShellSettingSpec:
    canonical = name.strip()
    provider_match = next(
        (
            spec
            for spec in PROVIDER_SETTINGS
            if spec.provider == harness and spec.matches(canonical)
        ),
        None,
    )
    if provider_match is not None:
        return provider_match
    common_match = next(
        (spec for spec in COMMON_SETTINGS if spec.matches(canonical)), None
    )
    if common_match is not None:
        return common_match
    wrong_provider = next(
        (spec for spec in PROVIDER_SETTINGS if spec.matches(canonical)),
        None,
    )
    if wrong_provider is not None and wrong_provider.provider is not None:
        raise LaunchError(
            f"{canonical} is a {wrong_provider.provider} setting; "
            f"use {wrong_provider.provider} set {canonical} ..."
        )
    raise LaunchError(f"Unknown setting {canonical!r}.")


def apply_state_mutation(state: ShellState, parsed: ParsedShellCommand) -> None:
    if parsed.verb == "use":
        if len(parsed.args) != 1 or parsed.args[0] not in supported_harnesses():
            raise LaunchError("use expects exactly one supported harness name.")
        state.set_active_harness(parsed.args[0])
        return
    target_harness = parsed.harness or state.active_harness
    if parsed.verb == "clear" and not parsed.args:
        state.options = replace(
            state.options,
            harness=state.active_harness,
            thread_file=None,
        )
        state.thread_auto = True
        state.clear_last_result()
        return
    if not parsed.args:
        raise LaunchError(f"{parsed.verb} expects a setting name.")
    spec = resolve_setting(parsed.args[0], harness=target_harness)
    raw_value = " ".join(parsed.args[1:]).strip()
    if parsed.verb in {"set", "add", "remove"} and not raw_value:
        raise LaunchError(f"{parsed.verb} {spec.name} expects a value.")
    if parsed.verb == "set":
        _apply_set(state, spec, raw_value)
    elif parsed.verb == "add":
        _apply_add(state, spec, raw_value)
    elif parsed.verb == "remove":
        _apply_remove(state, spec, raw_value)
    elif parsed.verb in {"unset", "clear"}:
        _apply_clear(state, spec)
    else:
        raise LaunchError(f"Unsupported mutation verb {parsed.verb!r}.")
    state.set_active_harness(target_harness)


def prompt_request_from_command(
    parsed: ParsedShellCommand,
    *,
    default_harness: str,
) -> tuple[str, str, tuple[str, ...]]:
    harness = parsed.harness or default_harness
    if parsed.verb == "slash-prompt":
        return harness, parsed.args[0], parsed.args[1:]
    if not parsed.args:
        raise LaunchError(f"{parsed.verb} expects a prompt.")
    if parsed.args[0].startswith("/"):
        return harness, parsed.args[0], parsed.args[1:]
    return harness, " ".join(parsed.args), ()


def _apply_set(state: ShellState, spec: ShellSettingSpec, raw_value: str) -> None:
    value = _parse_value(spec, raw_value)
    if spec.kind in {"path_list", "text_list", "env_list"}:
        value = (value,)
    _assign_value(state, spec, value)


def _apply_add(state: ShellState, spec: ShellSettingSpec, raw_value: str) -> None:
    value = _parse_value(spec, raw_value)
    if spec.kind not in {"path_list", "text_list", "env_list"}:
        raise LaunchError(f"add is not supported for {spec.name}.")
    current = tuple(getattr(state.options, spec.field_name or "", ()) or ())
    updated = current if value in current else current + (value,)
    _assign_value(state, spec, updated)


def _apply_remove(state: ShellState, spec: ShellSettingSpec, raw_value: str) -> None:
    value = _parse_value(spec, raw_value)
    if spec.kind not in {"path_list", "text_list", "env_list"}:
        raise LaunchError(f"remove is not supported for {spec.name}.")
    current = tuple(getattr(state.options, spec.field_name or "", ()) or ())
    updated = tuple(item for item in current if item != value)
    _assign_value(state, spec, updated)


def _apply_clear(state: ShellState, spec: ShellSettingSpec) -> None:
    if spec.shell_field == "thread_auto":
        state.thread_auto = True
        return
    if spec.shell_field == "debug":
        state.options.output_mode = "final-message"
        return
    if spec.kind in {"path_list", "text_list", "env_list"}:
        _assign_value(state, spec, ())
        return
    _assign_value(state, spec, None)
    if spec.field_name == "thread_file":
        state.thread_auto = False


def _assign_value(state: ShellState, spec: ShellSettingSpec, value: object) -> None:
    if spec.shell_field == "thread_auto":
        state.thread_auto = bool(value)
        return
    if spec.shell_field == "debug":
        state.options.output_mode = "human" if bool(value) else "final-message"
        return
    if spec.field_name is None:
        raise LaunchError(f"Setting {spec.name} cannot be assigned.")
    state.update_option(spec.field_name, value)
    if spec.field_name == "thread_file" and value is not None:
        state.thread_auto = False


def _parse_value(spec: ShellSettingSpec, raw_value: str) -> object:
    if spec.kind == "text":
        return raw_value
    if spec.kind == "path":
        return Path(raw_value).expanduser()
    if spec.kind == "float":
        try:
            return float(raw_value)
        except ValueError as exc:
            raise LaunchError(f"{spec.name} expects a number.") from exc
    if spec.kind == "int":
        try:
            return int(raw_value)
        except ValueError as exc:
            raise LaunchError(f"{spec.name} expects an integer.") from exc
    if spec.kind == "bool":
        lowered = raw_value.lower()
        if lowered in _BOOL_TRUE:
            return True
        if lowered in _BOOL_FALSE:
            return False
        raise LaunchError(f"{spec.name} expects one of: true, false, yes, no, on, off.")
    if spec.kind == "enum":
        if raw_value not in spec.values:
            allowed = ", ".join(spec.values)
            raise LaunchError(f"{spec.name} must be one of: {allowed}")
        return raw_value
    if spec.kind == "path_list":
        return str(Path(raw_value).expanduser())
    if spec.kind == "text_list":
        return raw_value
    if spec.kind == "env_list":
        _validate_key_value(raw_value, setting_name=spec.name)
        return raw_value
    if spec.kind == "kv_map":
        key, value = _validate_key_value(raw_value, setting_name=spec.name)
        return {key: value}
    raise LaunchError(f"Unsupported setting kind {spec.kind!r}.")


def _validate_key_value(raw_value: str, *, setting_name: str) -> tuple[str, str]:
    if "=" not in raw_value:
        raise LaunchError(f"{setting_name} expects KEY=VALUE")
    key, value = raw_value.split("=", 1)
    if not key:
        raise LaunchError(f"{setting_name} expects KEY=VALUE")
    return key, value


__all__ = [
    "COMMON_SETTINGS",
    "PROVIDER_SETTINGS",
    "SHELL_VERBS",
    "ShellSettingSpec",
    "apply_state_mutation",
    "prompt_request_from_command",
    "resolve_setting",
    "setting_names",
    "supported_commands",
]
