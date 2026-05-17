from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import asdict
from typing import Any, Literal

from harnessbridge.models import PreviewResult
from harnessbridge.rendering.human_sections import render_presentation_human
from harnessbridge.rendering.presentation_models import (
    PresentationDocument,
    PresentationRow,
    PresentationSection,
)
from harnessbridge.slash_prompts import slash_prompt_invocation_payloads

VerbosityMode = Literal["compact", "normal", "verbose"]


def render_preview_json(preview: PreviewResult) -> dict[str, Any]:
    return {
        "kind": "preview",
        "summary": {
            "harness": preview.harness_name,
            "model": preview.resolved_model,
            "agent_name": preview.resolved_agent_name,
            "variant": preview.resolved_variant,
        },
        "config": {
            "discovered_config_files": preview.discovered_config_files,
            "primary_config_root": preview.primary_config_root,
            "value_sources": preview.value_sources,
        },
        "prepared": {
            "run_cwd": preview.run_cwd,
            "read_roots": preview.read_roots,
            "write_roots": preview.write_roots,
            "resolved_done_file": preview.resolved_done_file,
            "resolved_prompt_template_file": preview.resolved_prompt_template_file,
            "session_title": preview.session_title,
            "structured_output": preview.structured_output,
            "final_message_path": preview.final_message_path,
            "prompt_after_template": preview.prompt_after_template,
            "prompt_after_slash_prompt_expansion": (
                preview.prompt_after_slash_prompt_expansion
            ),
            "slash_prompt_invocations": slash_prompt_invocation_payloads(
                preview.slash_prompt_invocations
            ),
        },
        "harness": {
            "name": preview.harness_name,
            "capabilities": asdict(preview.harness_capabilities),
            "config_env": preview.harness_config_env,
            "provider_env": preview.provider_env,
            "provider_settings": preview.provider_settings,
            "provider_metadata": preview.provider_metadata,
        },
        "command": {
            "argv": preview.command,
            "display": preview.command_display,
        },
        "prompt": {
            "original_text": preview.original_prompt,
            "arguments": list(preview.prompt_arguments),
            "final_text": preview.final_prompt,
            "preview": preview.prompt_preview,
            "hash": preview.prompt_hash,
            "original_chars": preview.original_chars,
            "final_chars": preview.final_chars,
            "estimated_tokens": preview.prompt_tokens_estimated,
            "templated": preview.templated,
            "done_file_suffix_injected": preview.done_file_suffix_injected,
        },
        "env_keys_applied": preview.env_keys_applied,
    }


def render_preview_human(
    preview: PreviewResult,
    *,
    verbosity: VerbosityMode,
) -> str:
    return render_presentation_human(_preview_document(preview, verbosity=verbosity))


def _preview_document(
    preview: PreviewResult,
    *,
    verbosity: VerbosityMode,
) -> PresentationDocument:
    sections: list[PresentationSection] = [
        PresentationSection(
            "Resolved",
            rows=tuple(
                row
                for row in (
                    _row("Harness", preview.harness_name),
                    _row("Model", _display_value(preview.resolved_model)),
                    _row("Agent", _display_value(preview.resolved_agent_name)),
                    _row("Variant", _display_value(preview.resolved_variant)),
                    _row("CWD", _display_value(preview.run_cwd)),
                    (
                        _row("Read roots", ", ".join(preview.read_roots))
                        if preview.read_roots
                        else None
                    ),
                    (
                        _row("Write roots", ", ".join(preview.write_roots))
                        if preview.write_roots
                        else None
                    ),
                )
                if row is not None
            ),
        ),
        PresentationSection(
            "Runtime knobs",
            rows=tuple(
                row
                for row in (
                    _row(
                        "Template",
                        _display_value(
                            preview.resolved_prompt_template_file, none_label="none"
                        ),
                    ),
                    _row(
                        "Done file",
                        _display_value(preview.resolved_done_file, none_label="none"),
                    ),
                    _row(
                        "Session title",
                        _display_value(preview.session_title, none_label="none"),
                    ),
                    _row("Structured", "yes" if preview.structured_output else "no"),
                    (
                        _row(
                            "Final message path",
                            _display_value(
                                preview.final_message_path,
                                none_label="none",
                            ),
                        )
                        if verbosity == "verbose"
                        else None
                    ),
                )
                if row is not None
            ),
        ),
    ]

    if verbosity != "compact":
        sections.extend(
            [
                PresentationSection(
                    "Config",
                    rows=(
                        _row(
                            "Primary config root",
                            _display_value(
                                preview.primary_config_root,
                                none_label="none",
                            ),
                        ),
                        _row(
                            "Config files",
                            ", ".join(preview.discovered_config_files)
                            if preview.discovered_config_files
                            else "none",
                        ),
                    ),
                ),
                PresentationSection(
                    "Value sources",
                    lines=tuple(
                        f"- {key}: {_format_value_source(value)}"
                        for key, value in sorted(preview.value_sources.items())
                    )
                    or ("- none",),
                ),
                PresentationSection(
                    "Provider",
                    rows=tuple(
                        list(_mapping_rows("Harness env", preview.harness_config_env))
                        + list(_mapping_rows("Provider env", preview.provider_env))
                        + list(
                            _mapping_rows(
                                "Provider settings",
                                preview.provider_settings or {},
                            )
                        )
                        + list(
                            _mapping_rows(
                                "Provider metadata",
                                preview.provider_metadata or {},
                            )
                        )
                    ),
                ),
                PresentationSection(
                    "Capabilities",
                    rows=tuple(
                        _row(key, _display_object(value))
                        for key, value in asdict(preview.harness_capabilities).items()
                    ),
                ),
            ]
        )
        if preview.slash_prompt_invocations:
            sections.append(
                PresentationSection(
                    "Slash prompts",
                    lines=tuple(
                        f"- {_format_command_invocation(invocation)}"
                        for invocation in preview.slash_prompt_invocations
                    ),
                )
            )

    sections.append(
        PresentationSection(
            "Command",
            rows=(_row("Display", preview.command_display),),
            body=preview.command_display,
            code_language="bash",
        )
    )

    prompt_stats = [
        _row("Original chars", str(preview.original_chars)),
        _row("Final chars", str(preview.final_chars)),
        _row(
            "Estimated tokens",
            _display_object(preview.prompt_tokens_estimated),
        ),
        _row("Prompt hash", preview.prompt_hash),
        _row("Templated", "yes" if preview.templated else "no"),
        _row(
            "Done-file suffix",
            "yes" if preview.done_file_suffix_injected else "no",
        ),
    ]
    if preview.slash_prompt_invocations:
        prompt_stats.append(
            _row("Slash commands", str(len(preview.slash_prompt_invocations)))
        )
    if verbosity == "verbose" and preview.env_keys_applied is not None:
        prompt_stats.append(_row("Env keys", ", ".join(preview.env_keys_applied)))
    sections.append(PresentationSection("Prompt stats", rows=tuple(prompt_stats)))

    if verbosity == "verbose":
        if (
            preview.prompt_after_template is not None
            and preview.prompt_after_template != preview.final_prompt
        ):
            sections.append(
                PresentationSection(
                    "Prompt after template",
                    body=preview.prompt_after_template,
                )
            )
        if (
            preview.prompt_after_slash_prompt_expansion is not None
            and preview.prompt_after_slash_prompt_expansion != preview.final_prompt
        ):
            sections.append(
                PresentationSection(
                    "Prompt after slash prompt expansion",
                    body=preview.prompt_after_slash_prompt_expansion,
                )
            )

    prompt_title = "Prompt" if verbosity == "verbose" else "Prompt preview"
    prompt_body = (
        preview.final_prompt
        if verbosity == "verbose"
        else (preview.prompt_preview or preview.final_prompt)
    )
    sections.append(PresentationSection(prompt_title, body=prompt_body))
    return PresentationDocument(preview.summary_line, sections=tuple(sections))


def _row(label: str, value: str) -> PresentationRow:
    return PresentationRow(label=label, value=value)


def _mapping_rows(
    prefix: str,
    mapping: Mapping[str, object],
) -> tuple[PresentationRow, ...]:
    if not mapping:
        return ()
    return tuple(
        _row(f"{prefix} / {key}", _display_object(value))
        for key, value in mapping.items()
    )


def _display_object(value: object) -> str:
    if value is None:
        return "none"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list | dict):
        return json.dumps(value, sort_keys=True)
    return str(value)


def _display_value(value: str | None, *, none_label: str = "default") -> str:
    if value is None:
        return none_label
    return value


def _format_value_source(value: dict[str, str | None]) -> str:
    origin = value.get("origin")
    if origin in {"cli", "default"}:
        return origin
    if origin == "slash_prompt":
        path = value.get("path") or "<unknown prompt>"
        section = value.get("section")
        if section:
            return f"{path} [{section}]"
        return path
    path = value.get("path") or "<unknown config>"
    section = value.get("section")
    if section in {None, "top-level"}:
        return path
    return f"{path} [{section}]"


def _format_command_invocation(invocation: Any) -> str:
    args = " ".join(invocation.args)
    rendered = f"/{invocation.name}"
    if args:
        rendered = f"{rendered} {args}"
    if invocation.source_path is not None:
        rendered = f"{rendered} -> {invocation.source_path}"
    return rendered
