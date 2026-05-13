from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from textwrap import dedent

from harnessbridge import HarnessClient, HarnessError, PreviewResult, RunResult


@dataclass(slots=True)
class DebateRole:
    label: str
    stance: str
    client: HarnessClient
    config_profile: str | None = None
    provider: str | None = None
    thinking: str | None = None

    @property
    def model(self) -> str | None:
        return self.client.model


@dataclass(slots=True)
class DebateTurn:
    round_index: int
    role: DebateRole
    prompt: str
    result: RunResult | None = None
    error: str | None = None

    @property
    def status_text(self) -> str:
        if self.error:
            return "launch_error"
        if self.result is not None:
            return result_status_text(self.result)
        return "launch_error"

    @property
    def duration_text(self) -> str:
        if self.result is None:
            return "n/a"
        return f"{self.result.duration_seconds:.1f}s"

    @property
    def usage_text(self) -> str:
        if self.result is None or self.result.usage is None:
            return "n/a"
        usage = self.result.usage
        if usage.total_tokens is not None:
            return str(usage.total_tokens)
        parts: list[str] = []
        if usage.input_tokens is not None:
            parts.append(f"in={usage.input_tokens}")
        if usage.output_tokens is not None:
            parts.append(f"out={usage.output_tokens}")
        return ", ".join(parts) if parts else "n/a"

    @property
    def body_text(self) -> str:
        if self.error:
            return f"_Launch failed:_ {self.error.strip()}"
        if self.result is not None:
            semantic_error = result_error_text(self.result)
            if semantic_error is not None:
                return f"_Turn failed:_ {semantic_error}"
            assistant_text = result_assistant_text(self.result)
            if assistant_text is not None:
                return assistant_text
            return (
                "_No assistant answer captured. "
                f"Runtime summary: {self.result.summary_line}_"
            )
        return "_No output captured._"

    @property
    def failed(self) -> bool:
        if self.error:
            return True
        if self.result is None:
            return True
        if result_error_text(self.result) is not None:
            return True
        if not self.result.ok:
            return True
        return result_assistant_text(self.result) is None


@dataclass(slots=True)
class PreviewTurn:
    label: str
    role: DebateRole
    prompt: str
    preview: PreviewResult | None = None
    error: str | None = None

    @property
    def status_text(self) -> str:
        return "preview" if self.preview is not None else "launch_error"

    @property
    def command_text(self) -> str:
        if self.preview is not None:
            return self.preview.command_display
        return self.error or "Preview failed."


MAX_TRANSCRIPT_TURN_CHARS = 6_000


def clean_text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text or None


def markdown_escape_table_cell(value: object) -> str:
    text = clean_text(value) or "-"
    return text.replace("|", "\\|").replace("\n", " ")


def truncate_text(text: str, max_chars: int = MAX_TRANSCRIPT_TURN_CHARS) -> str:
    if len(text) <= max_chars:
        return text
    omitted = len(text) - max_chars
    return (
        f"{text[:max_chars].rstrip()}\n\n"
        f"_[truncated {omitted} chars for debate context]_"
    )


def content_text(content: object) -> str | None:
    if isinstance(content, str):
        return clean_text(content)
    if not isinstance(content, list):
        return None
    parts: list[str] = []
    for item in content:
        if isinstance(item, str):
            text = clean_text(item)
        elif isinstance(item, dict):
            text = clean_text(item.get("text"))
        else:
            text = None
        if text is not None:
            parts.append(text)
    return "\n".join(parts) if parts else None


def message_text(message: object, *, role: str | None = None) -> str | None:
    if not isinstance(message, dict):
        return None
    if role is not None and message.get("role") != role:
        return None
    return content_text(message.get("content"))


def event_payloads_from_stdout(stdout: str | None) -> list[dict[str, object]]:
    if not stdout:
        return []
    payloads: list[dict[str, object]] = []
    for line in stdout.splitlines():
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            payloads.append(value)
    return payloads


def result_event_payloads(result: RunResult) -> list[dict[str, object]]:
    payloads: list[dict[str, object]] = []
    if result.events:
        for event in result.events:
            if isinstance(event.event, dict):
                payloads.append(dict(event.event))
    if isinstance(result.terminal_event, dict):
        payloads.append(dict(result.terminal_event))
    payloads.extend(event_payloads_from_stdout(result.stdout))
    return payloads


def message_error_text(message: object) -> str | None:
    if not isinstance(message, dict):
        return None
    stop_reason = clean_text(message.get("stopReason"))
    error_message = clean_text(message.get("errorMessage")) or clean_text(
        message.get("error")
    )
    if stop_reason != "error" and error_message is None:
        return None
    provider = clean_text(message.get("provider"))
    model = clean_text(message.get("model"))
    source = "/".join(part for part in (provider, model) if part)
    detail = error_message or "assistant stopped with stopReason=error"
    if source:
        return f"Pi provider error from {source}: {detail}"
    return f"Pi provider error: {detail}"


def payload_error_text(payload: dict[str, object]) -> str | None:
    direct_error = clean_text(payload.get("errorMessage")) or clean_text(
        payload.get("error")
    )
    if direct_error is not None:
        return f"Pi event error: {direct_error}"
    error = message_error_text(payload.get("message"))
    if error is not None:
        return error
    messages = payload.get("messages")
    if isinstance(messages, list):
        for message in reversed(messages):
            error = message_error_text(message)
            if error is not None:
                return error
    return None


def result_error_text(result: RunResult) -> str | None:
    for payload in result_event_payloads(result):
        error = payload_error_text(payload)
        if error is not None:
            return error
    if not result.ok:
        return result.summary_line
    return None


def stdout_looks_like_json_event_stream(stdout: str | None) -> bool:
    if not stdout:
        return False
    nonempty = [line for line in stdout.splitlines() if line.strip()]
    if not nonempty:
        return False
    parsed = 0
    for line in nonempty[:5]:
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and isinstance(value.get("type"), str):
            parsed += 1
    return parsed > 0


def payload_assistant_text(payload: dict[str, object]) -> str | None:
    text = message_text(payload.get("message"), role="assistant")
    if text is not None:
        return text
    messages = payload.get("messages")
    if isinstance(messages, list):
        for message in reversed(messages):
            text = message_text(message, role="assistant")
            if text is not None:
                return text
    return None


def result_assistant_text(result: RunResult) -> str | None:
    final_message = clean_text(result.final_message)
    if final_message is not None:
        return final_message
    for payload in reversed(result_event_payloads(result)):
        text = payload_assistant_text(payload)
        if text is not None:
            return text
    frames = result.assistant_frames or []
    for frame in reversed(frames):
        if frame.is_final:
            text = clean_text(frame.text)
            if text is not None:
                return text
    for frame in reversed(frames):
        text = clean_text(frame.text)
        if text is not None:
            return text
    if result.stdout and not stdout_looks_like_json_event_stream(result.stdout):
        return clean_text(result.stdout)
    return None


def result_status_text(result: RunResult) -> str:
    if result_error_text(result) is not None:
        return "failed"
    if not result.ok:
        return result.status.value
    if result_assistant_text(result) is None:
        return "no_answer"
    return result.status.value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run an experimental two-role Pi debate on top of harnessbridge and "
            "write a markdown transcript."
        )
    )
    parser.add_argument(
        "--topic", required=True, help="Question or proposal to debate."
    )
    parser.add_argument(
        "--model-positive",
        help="Model for the positive role, for example openai/gpt-5.1.",
    )
    parser.add_argument(
        "--model-negative",
        help="Model for the negative role, for example anthropic/claude-3-7-sonnet.",
    )
    parser.add_argument(
        "--profile-positive",
        help="Optional harnessbridge config profile for the positive role.",
    )
    parser.add_argument(
        "--profile-negative",
        help="Optional harnessbridge config profile for the negative role.",
    )
    parser.add_argument(
        "--provider-positive",
        help="Optional Pi provider override for the positive role.",
    )
    parser.add_argument(
        "--provider-negative",
        help="Optional Pi provider override for the negative role.",
    )
    parser.add_argument(
        "--thinking-positive",
        help="Optional Pi thinking level for the positive role.",
    )
    parser.add_argument(
        "--thinking-negative",
        help="Optional Pi thinking level for the negative role.",
    )
    parser.add_argument(
        "--rounds",
        type=int,
        default=2,
        help="Number of alternating rounds to run. Default: 2.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=300.0,
        help="Per-turn timeout in seconds. Default: 300.",
    )
    parser.add_argument(
        "--session-mode",
        choices=("transient", "persistent"),
        default="transient",
        help="Harness session mode. Default: transient.",
    )
    parser.add_argument(
        "--allow-tools",
        action="store_true",
        help="Allow Pi tool use instead of the safe no-tools default.",
    )
    extension_group = parser.add_mutually_exclusive_group()
    extension_group.add_argument(
        "--disable-extensions",
        dest="disable_extensions",
        action="store_true",
        default=None,
        help=(
            "Disable Pi extension discovery for this example run. By default the "
            "example inherits the selected profile/config value."
        ),
    )
    extension_group.add_argument(
        "--allow-extensions",
        dest="disable_extensions",
        action="store_false",
        help=(
            "Force Pi extension discovery on, overriding a profile/config value "
            "that disables extensions. Useful when provider auth is supplied by "
            "a Pi extension."
        ),
    )
    parser.add_argument(
        "--collect-usage",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Collect token usage when the harness provides it. Default: enabled.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "Preview the positive turn, negative turn, and synthesis command "
            "without launching Pi."
        ),
    )
    parser.add_argument(
        "--continue-on-error",
        action="store_true",
        help=(
            "Continue later debate turns after a failed turn. By default the "
            "example stops before contaminated prompts are sent."
        ),
    )
    parser.add_argument(
        "--out",
        type=Path,
        required=True,
        help="Markdown output path.",
    )
    return parser


def build_role_prompt(role: DebateRole, topic: str, transcript: str) -> str:
    role_instruction = (
        "Argue for the idea. Focus on concrete benefits, useful product framing, "
        "and the smallest safe implementation boundary."
        if role.stance == "positive"
        else "Argue against the idea. Focus on concrete risks, out-of-scope concerns, "
        "and likely failure modes."
    )
    return dedent(
        f"""\
        You are {role.label}. Your stance is {role.stance}.
        {role_instruction}
        Be concise and specific.
        Do not write the final conclusion yet.

        Original topic:
        {topic}

        Conversation so far:
        {transcript}
        """
    ).strip()


def build_synthesis_prompt(topic: str, transcript: str) -> str:
    return dedent(
        f"""\
        You are the synthesis writer.
        Use the transcript below to write a markdown conclusion for a coding agent.
        Use only the cleaned role arguments and explicit failure notes in the
        transcript.
        Do not quote raw runtime event JSON.
        Separate:
        - decision
        - reasons for
        - reasons against
        - recommended implementation boundary
        - concrete next steps

        Original topic:
        {topic}

        Transcript:
        {transcript}
        """
    ).strip()


def build_transcript_context(turns: list[DebateTurn]) -> str:
    if not turns:
        return "_No prior turns yet._"
    sections: list[str] = []
    for turn in turns:
        sections.append(
            "\n".join(
                [
                    (
                        f"### Round {turn.round_index} — "
                        f"{turn.role.label} {turn.role.stance}"
                    ),
                    f"Status: {turn.status_text}",
                    truncate_text(turn.body_text),
                ]
            )
        )
    return "\n\n".join(sections)


def preview_placeholder_transcript() -> str:
    return dedent(
        """\
        ### Round 1 — PI1 positive
        Status: preview
        This is a dry-run placeholder. The real negative turn prompt would include
        the positive role's prior output here.
        """
    ).strip()


def build_overrides(args: argparse.Namespace, role: DebateRole) -> dict[str, object]:
    overrides: dict[str, object] = {
        "timeout": args.timeout,
        "collect_events": True,
        "collect_usage": args.collect_usage,
        "pi_provider": role.provider,
        "pi_thinking": role.thinking,
        "pi_no_tools": not args.allow_tools,
        "pi_no_session": args.session_mode == "transient",
    }
    if args.disable_extensions is not None:
        overrides["disable_extensions"] = args.disable_extensions
    return overrides


def make_role(
    *,
    label: str,
    stance: str,
    model: str | None,
    config_profile: str | None,
    provider: str | None,
    thinking: str | None,
    session_mode: str,
) -> DebateRole:
    client = HarnessClient(
        harness="pi",
        cwd=".",
        model=model,
        config_profile=config_profile,
        session_mode=session_mode,
    )
    return DebateRole(
        label=label,
        stance=stance,
        client=client,
        config_profile=config_profile,
        provider=provider,
        thinking=thinking,
    )


def run_turn(
    *,
    round_index: int,
    role: DebateRole,
    topic: str,
    turns: list[DebateTurn],
    args: argparse.Namespace,
) -> DebateTurn:
    prompt = build_role_prompt(role, topic, build_transcript_context(turns))
    try:
        result = role.client.run(prompt, **build_overrides(args, role))
        return DebateTurn(
            round_index=round_index, role=role, prompt=prompt, result=result
        )
    except HarnessError as exc:
        return DebateTurn(
            round_index=round_index, role=role, prompt=prompt, error=str(exc)
        )


def preview_steps(
    *,
    topic: str,
    positive: DebateRole,
    negative: DebateRole,
    args: argparse.Namespace,
) -> list[PreviewTurn]:
    positive_prompt = build_role_prompt(positive, topic, "_No prior turns yet._")
    negative_prompt = build_role_prompt(
        negative, topic, preview_placeholder_transcript()
    )
    synthesis_prompt = build_synthesis_prompt(topic, preview_placeholder_transcript())
    preview_specs = [
        ("Opening turn", positive, positive_prompt),
        ("Reply turn", negative, negative_prompt),
        ("Final synthesis", positive, synthesis_prompt),
    ]

    previews: list[PreviewTurn] = []
    for label, role, prompt in preview_specs:
        try:
            preview = role.client.preview(prompt, **build_overrides(args, role))
            previews.append(
                PreviewTurn(label=label, role=role, prompt=prompt, preview=preview)
            )
        except HarnessError as exc:
            previews.append(
                PreviewTurn(label=label, role=role, prompt=prompt, error=str(exc))
            )
    return previews


def format_settings_table(
    *,
    positive: DebateRole,
    negative: DebateRole,
    args: argparse.Namespace,
) -> list[str]:
    tools_mode = "enabled" if args.allow_tools else "disabled"
    extensions_mode = (
        "profile/config"
        if args.disable_extensions is None
        else "disabled"
        if args.disable_extensions
        else "enabled"
    )
    no_session = "true" if args.session_mode == "transient" else "false"
    return [
        (
            "| Role | Harness | Profile | Model override | Stance | "
            "Provider override | Thinking override | Tools | Extensions | "
            "Session mode | pi_no_session |"
        ),
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        (
            f"| {positive.label} | pi | "
            f"{markdown_escape_table_cell(positive.config_profile)} | "
            f"{markdown_escape_table_cell(positive.model)} | "
            f"{positive.stance} | "
            f"{markdown_escape_table_cell(positive.provider)} | "
            f"{markdown_escape_table_cell(positive.thinking)} | {tools_mode} | "
            f"{extensions_mode} | {args.session_mode} | {no_session} |"
        ),
        (
            f"| {negative.label} | pi | "
            f"{markdown_escape_table_cell(negative.config_profile)} | "
            f"{markdown_escape_table_cell(negative.model)} | "
            f"{negative.stance} | "
            f"{markdown_escape_table_cell(negative.provider)} | "
            f"{markdown_escape_table_cell(negative.thinking)} | {tools_mode} | "
            f"{extensions_mode} | {args.session_mode} | {no_session} |"
        ),
    ]


def result_model_text(result: RunResult | None, role: DebateRole) -> str:
    if result is not None and result.resolved_model:
        return result.resolved_model
    return clean_text(role.model) or "n/a"


def render_preview_markdown(
    *,
    topic: str,
    positive: DebateRole,
    negative: DebateRole,
    previews: list[PreviewTurn],
    args: argparse.Namespace,
) -> str:
    lines = [
        f"# Multi-model debate dry-run: {topic}",
        "",
        (
            "> **Experimental example.** This workflow is built on top of "
            "harnessbridge and is not part of the stable runtime API contract."
        ),
        "",
        (
            "> Safe defaults: tools are disabled unless `--allow-tools`; "
            "extension discovery inherits the selected profile/config unless "
            "`--disable-extensions` or `--allow-extensions` is passed; "
            "`pi_no_session=true` when `--session-mode transient`."
        ),
        "",
        "## Settings",
        "",
        *format_settings_table(positive=positive, negative=negative, args=args),
        "",
        "## Preview steps",
        "",
    ]
    for item in previews:
        lines.extend(
            [
                f"### {item.label} — {item.role.label} {item.role.stance}",
                "",
                f"Status: `{item.status_text}`",
                "",
                "```text",
                item.command_text,
                "```",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def render_run_markdown(
    *,
    topic: str,
    positive: DebateRole,
    negative: DebateRole,
    turns: list[DebateTurn],
    synthesis: RunResult | None,
    synthesis_error: str | None,
    args: argparse.Namespace,
) -> str:
    lines = [
        f"# Multi-model debate: {topic}",
        "",
        (
            "> **Experimental example.** This workflow is built on top of "
            "harnessbridge and is not part of the stable runtime API contract."
        ),
        "",
        (
            "> Safe defaults: tools are disabled unless `--allow-tools`; "
            "extension discovery inherits the selected profile/config unless "
            "`--disable-extensions` or `--allow-extensions` is passed; "
            "`pi_no_session=true` when `--session-mode transient`."
        ),
        "",
        "## Settings",
        "",
        *format_settings_table(positive=positive, negative=negative, args=args),
        "",
        "## Transcript",
        "",
    ]
    for turn in turns:
        lines.extend(
            [
                f"### Round {turn.round_index} — {turn.role.label} {turn.role.stance}",
                "",
                f"Status: `{turn.status_text}`",
                "",
                turn.body_text,
                "",
            ]
        )
    lines.extend(["## Final conclusion", ""])
    if synthesis is not None:
        semantic_error = result_error_text(synthesis)
        assistant_text = result_assistant_text(synthesis)
        if semantic_error is not None:
            lines.extend([f"_Synthesis failed:_ {semantic_error}", ""])
        elif assistant_text is not None:
            lines.extend([assistant_text, ""])
        else:
            lines.extend(["_No synthesis output captured._", ""])
    elif synthesis_error:
        lines.extend([f"_Synthesis skipped or failed:_ {synthesis_error}", ""])
    else:
        lines.extend(["_No synthesis output captured._", ""])
    lines.extend(
        [
            "## Run metadata",
            "",
            "| Item | Status | Resolved model | Duration | Usage |",
            "| --- | --- | --- | ---: | --- |",
        ]
    )
    for turn in turns:
        lines.append(
            f"| Round {turn.round_index} {turn.role.label} | {turn.status_text} | "
            f"{markdown_escape_table_cell(result_model_text(turn.result, turn.role))} | "
            f"{turn.duration_text} | {turn.usage_text} |"
        )
    synthesis_status = (
        result_status_text(synthesis) if synthesis is not None else "launch_error"
    )
    synthesis_duration = (
        f"{synthesis.duration_seconds:.1f}s" if synthesis is not None else "n/a"
    )
    synthesis_usage = "n/a"
    if synthesis is not None:
        usage = DebateTurn(
            round_index=0,
            role=positive,
            prompt="",
            result=synthesis,
        ).usage_text
        synthesis_usage = usage
    lines.append(
        f"| Final synthesis | {synthesis_status} | "
        f"{markdown_escape_table_cell(result_model_text(synthesis, positive))} | "
        f"{synthesis_duration} | "
        f"{synthesis_usage} |"
    )
    return "\n".join(lines).rstrip() + "\n"


def write_output(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("--rounds must be at least 1.")
    if args.timeout <= 0:
        parser.error("--timeout must be greater than 0.")
    if args.model_positive is None and args.profile_positive is None:
        parser.error("Provide either --model-positive or --profile-positive.")
    if args.model_negative is None and args.profile_negative is None:
        parser.error("Provide either --model-negative or --profile-negative.")

    positive = make_role(
        label="PI1",
        stance="positive",
        model=args.model_positive,
        config_profile=args.profile_positive,
        provider=args.provider_positive,
        thinking=args.thinking_positive,
        session_mode=args.session_mode,
    )
    negative = make_role(
        label="PI2",
        stance="negative",
        model=args.model_negative,
        config_profile=args.profile_negative,
        provider=args.provider_negative,
        thinking=args.thinking_negative,
        session_mode=args.session_mode,
    )

    if args.dry_run:
        previews = preview_steps(
            topic=args.topic,
            positive=positive,
            negative=negative,
            args=args,
        )
        write_output(
            args.out,
            render_preview_markdown(
                topic=args.topic,
                positive=positive,
                negative=negative,
                previews=previews,
                args=args,
            ),
        )
        print(f"wrote dry-run markdown to {args.out}")
        return 0

    turns: list[DebateTurn] = []
    roles = [positive, negative]
    stop_after_failure = False
    for round_index in range(1, args.rounds + 1):
        for role in roles:
            turn = run_turn(
                round_index=round_index,
                role=role,
                topic=args.topic,
                turns=turns,
                args=args,
            )
            turns.append(turn)
            if turn.failed and not args.continue_on_error:
                stop_after_failure = True
                break
        if stop_after_failure:
            break

    synthesis: RunResult | None = None
    synthesis_error: str | None = None
    if stop_after_failure:
        failed_turn = turns[-1]
        synthesis_error = (
            "Skipped final synthesis because "
            f"round {failed_turn.round_index} {failed_turn.role.label} "
            "failed. Re-run after fixing the provider/configuration, or pass "
            "--continue-on-error to force a best-effort transcript."
        )
    else:
        synthesis_prompt = build_synthesis_prompt(
            args.topic, build_transcript_context(turns)
        )
        try:
            synthesis = positive.client.run(
                synthesis_prompt, **build_overrides(args, positive)
            )
        except HarnessError as exc:
            synthesis_error = str(exc)

    write_output(
        args.out,
        render_run_markdown(
            topic=args.topic,
            positive=positive,
            negative=negative,
            turns=turns,
            synthesis=synthesis,
            synthesis_error=synthesis_error,
            args=args,
        ),
    )
    print(f"wrote markdown to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
