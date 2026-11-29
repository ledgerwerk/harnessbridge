Examples
========

This page demonstrates harnessbridge as a typed runtime layer over supported
coding-agent CLIs. Every example targets one of the five supported harnesses —
Pi, Every Code, Codex, OpenCode, or Copilot — or shows a cross-harness pattern.

.. contents:: On this page
   :local:
   :depth: 2


Three-minute demo
-----------------

The fastest way to evaluate harnessbridge is three commands: a setup check, a
dry-run, and a live run with artifacts.

.. code-block:: bash

   # 1. Confirm harnessbridge can see local tools and config.
   hbridge doctor
   hbridge harnesses

   # 2. Inspect the exact command/env without launching Pi.
   hbridge pi run \
     --dry-run \
     --provider openai \
     --thinking high \
     --tool shell \
     --disable-extensions \
     --output json \
     "Inspect this repository and propose the smallest test-first improvement."

   # 3. Run with live progress, automatic usage parsing, and artifacts.
   mkdir -p .hbridge/demo
   hbridge pi run \
     --provider openai \
     --thinking high \
     --tool shell \
     --present-live \
     --collect-events \
     --artifact-dir .hbridge/demo \
     --result-file .hbridge/demo/result.json \
     --save-final-message .hbridge/demo/final.md \
     --markdown-report .hbridge/demo/report.md \
     --transcript-dir .hbridge/demo/transcripts \
     "Run the test suite. If one test fails, fix only the first failure."

.. warning::

   Dry-run output can include resolved environment values and provider settings.
   Redact secrets before sharing logs.


Reusable slash prompts
----------------------

Prompt files now live under ``prompts/`` by preference, while legacy
``prompts/`` files still resolve for compatibility.

.. code-block:: bash

   mkdir -p ~/.harnessbridge/prompts
   cp examples/prompts/coverage.md ~/.harnessbridge/prompts/coverage.md

   hbridge prompts list
   hbridge prompts show coverage
   hbridge prompts test coverage 1
   hbridge pi run --dry-run "/coverage" --arg 1


Provider-specific CLI examples
-------------------------------

Each provider exposes its own flags.  The examples below show the distinctive
controls for each harness.

**Pi** — provider, reasoning level, tool selection, structured output by default:

.. code-block:: bash

   hbridge pi run \
     --provider openai \
     --thinking high \
     --tool shell \
      "Review tests and propose the smallest safe fix."

**Codex** — sandbox, profile, extra workspace roots, config overrides:

.. code-block:: bash

   hbridge codex run \
     --profile review \
     --sandbox workspace-write \
     --codex-profile default \
     --add-dir ../shared \
      --config-override sandbox_policy.network_access=enabled \
      "Fix failing tests without editing unrelated files."

**Every Code** — same Codex-family flags with the ``code`` executable:

.. code-block:: bash

   hbridge code run \
     --profile review \
     --sandbox workspace-write \
     --code-profile default \
     --add-dir ../shared \
     --config-override sandbox_policy.network_access=enabled \
     "Fix failing tests without editing unrelated files."

**OpenCode** — session title and plugin/extension controls:

.. code-block:: bash

   hbridge opencode run \
     --auto-title \
     --title-prefix hb-demo \
     --disable-extensions \
     --disable-default-plugins \
     "Refactor parser.py and update focused tests."

**Copilot** — permissions and URL/tool allow/deny controls:

.. code-block:: bash

   hbridge copilot run \
      --permission-preset allow-all-tools \
      --allow-tool shell \
      --deny-tool browser \
      --allow-url github.com \
      "Update README examples and run formatting."

Continue supervised one-shot work with a thread file
----------------------------------------------------

Use ``--thread`` when you want repeated one-shot runs to reuse Markdown context
without starting a native interactive/session mode:

.. code-block:: bash

   hbridge pi run \
     --thread .hbridge/threads/fix-tests.md \
     "Inspect the failing tests."

   hbridge pi run \
     --thread .hbridge/threads/fix-tests.md \
     "Now patch the smallest issue."

``--thread`` is harnessbridge-managed prompt context. It is separate from
provider-native state such as Pi ``--session-dir``, ``--continue``, or
``--resume``.

.. warning::

   Thread files can contain prompts, model outputs, command summaries, and
   sensitive repository details. Do not commit them unless they are
   intentionally shareable.


Configuration-first workflow
-----------------------------

Place a config root in your project (or use ``~/.harnessbridge/``) with
``config.toml`` plus ``profiles/*.toml``. ``config.toml`` selects the default
harness and default profile per harness. Run-affecting values live in the
profile files.

.. code-block:: toml

   # config.toml
   default_harness = "pi"

    [default_profile]
    pi = "readonly"
    opencode = "readonly"
    copilot = "readonly"
    code = "review"
    codex = "review"

   # profiles/readonly.toml
   [harness.pi]
   model = "openai/gpt-5.1"
   provider = "openai"
   thinking = "high"
    tools = ["shell"]
    session_mode = "harnessbridge"
    disable_extensions = true
    timeout = 300
    collect_events = true
    capture_strategy = "tail"
   max_combined_output_bytes = 65536

    # profiles/review.toml
    [harness.code]
    model = "gpt-5.1-codex"
    sandbox = "workspace-write"
    profile = "default"
    add_dirs = ["../shared"]
    config_overrides = { "sandbox_policy.network_access" = "enabled" }
    disable_extensions = true
    timeout = 600

    # profiles/review.toml
    [harness.codex]
    model = "gpt-5.1-codex"
    sandbox = "workspace-write"
   profile = "default"
   add_dirs = ["../shared"]
   config_overrides = { "sandbox_policy.network_access" = "enabled" }
   disable_extensions = true
   timeout = 600

   # profiles/readonly.toml
   [harness.opencode]
   model = "github-copilot/gpt-5-mini"
   agent_name = "build"
   variant = "max"
   auto_title = true
   title_prefix = "hb"
   disable_extensions = true
   disable_default_plugins = true

   # profiles/readonly.toml
   [harness.copilot]
   model = "gpt-5.1"
   permission_preset = "allow-all-tools"
   add_dirs = ["../shared"]
   allow_urls = ["github.com"]
   deny_tools = ["browser"]
   session_mode = "native"

Introspection commands:

.. code-block:: bash

   hbridge config show
   hbridge config trace
   hbridge config why model
   hbridge config profiles
   hbridge config doctor


Python API examples
-------------------

Basic run
~~~~~~~~~

One client, typed result, status handling, usage, best assistant text.
See ``examples/python/basic_run.py``.

.. code-block:: python

   from harnessbridge import HarnessClient, HarnessError, RunStatus

   client = HarnessClient(
       harness="pi",
       cwd=".",
       model="openai/gpt-5.1",
       session_mode="harnessbridge",
   )

   try:
        result = client.run(
            "Run pytest. If one test fails, fix only the first failure.",
            timeout=600,
            disable_extensions=True,
            collect_events=True,
            provider_options={
                "provider": "openai",
                "thinking": "high",
                "tools": ("shell",),
            },
       )
       result.raise_for_status()
   except HarnessError as exc:
       print(f"harnessbridge failed: {exc}")
       raise SystemExit(1)

   print(result.summary_line)
   if result.usage and result.usage.total_tokens is not None:
       print(f"tokens: {result.usage.total_tokens}")
   if result.best_text:
       print(result.best_text)

Preview (dry-run from Python)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Inspect the resolved command and value sources without launching the child process.
See ``examples/python/preview_command.py``.

.. code-block:: python

   import json
   from harnessbridge import HarnessClient

   client = HarnessClient(harness="codex", cwd=".")
   preview = client.preview(
       "Fix failing tests without editing unrelated files.",
       model="gpt-5.1-codex",
       disable_extensions=True,
       provider_options={
           "sandbox": "workspace-write",
           "add_dirs": ("../shared",),
           "config_overrides": {"sandbox_policy.network_access": "enabled"},
       },
   )

   print(preview.summary_line)
   print(preview.command_display)
   print(json.dumps(preview.value_sources, indent=2, sort_keys=True))

Streaming events
~~~~~~~~~~~~~~~~

Drive a custom dashboard, web socket, or CI log streamer.
See ``examples/python/stream_events.py``.

.. code-block:: python

   from harnessbridge import Runner, RunStatus

   runner = Runner(
       harness="opencode",
       cwd=".",
       model="github-copilot/gpt-5-mini",
       agent_name="build",
        session_mode="harnessbridge",
       disable_extensions=True,
       collect_events=True,
   )

   for item in runner.stream("Run lint and fix the first failure.", timeout=600):
       if item.kind == "stdout" and item.text:
           print(item.text, end="")
       elif item.kind == "event" and item.event:
           event_type = item.event.get("type") or item.event.get("event")
           print(f"[event] {event_type}")
       elif item.kind == "result" and item.result:
           print(item.result.summary_line)

Result serialization
~~~~~~~~~~~~~~~~~~~~

Store normalized ``RunResult`` payloads without importing internals.

.. code-block:: python

   import json
   from pathlib import Path
   from harnessbridge import HarnessClient, result_from_dict

   client = HarnessClient(harness="pi", cwd=".", session_mode="harnessbridge")
   result = client.run("Summarize the public API surface.", timeout=300)

   path = Path(".hbridge/result.json")
   path.parent.mkdir(parents=True, exist_ok=True)
   path.write_text(result.to_json(indent=2, sort_keys=True), encoding="utf-8")

   restored = result_from_dict(json.loads(path.read_text(encoding="utf-8")))
   print(restored.status.value)
   print(restored.best_text)

Compare harnesses with one result contract
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The same Python API returns the same ``RunResult`` shape across all harnesses.

.. code-block:: python

   from harnessbridge import HarnessClient, RunResult

   PROMPT = "Inspect the repo and list the three highest-impact docs improvements."

   clients = [
       HarnessClient(harness="pi", cwd=".", session_mode="harnessbridge"),
       HarnessClient(harness="codex", cwd=".", session_mode="harnessbridge"),
       HarnessClient(harness="opencode", cwd=".", session_mode="harnessbridge"),
       HarnessClient(harness="copilot", cwd=".", session_mode="harnessbridge"),
   ]

   results: list[RunResult] = []
   for client in clients:
       result = client.run(PROMPT, timeout=300, collect_events=True)
       results.append(result)

   for result in results:
       print(result.harness, result.status.value, result.duration_seconds)
       print((result.best_text or "").splitlines()[:3])

Benchmark matrix
~~~~~~~~~~~~~~~~

Run multiple scenarios against multiple harnesses.
See ``examples/python/benchmark_matrix.py``.

.. code-block:: python

   from pathlib import Path
   from harnessbridge import BenchmarkMatrix, HarnessClient, Scenario, SetupProfile

   matrix = BenchmarkMatrix(
       scenarios=[
           Scenario(
               id="docs-review",
               prompt="Review README.md and suggest three concrete improvements.",
               cwd=Path("."),
           ),
       ],
       harnesses=[
           HarnessClient(harness="pi", cwd=".", session_mode="harnessbridge"),
           HarnessClient(harness="codex", cwd=".", session_mode="harnessbridge"),
       ],
       setups=[SetupProfile(id="extensions-off", disable_extensions=True)],
   )

   report = matrix.run(timeout_per_case=600)
   report.write_json(".hbridge/benchmark-report.json")


Experimental multi-model debate
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

``examples/python/two_pi_debate.py`` demonstrates a thin orchestration workflow
built on top of ``HarnessClient``. It is intentionally **not** part of the
stable runtime API contract.

.. code-block:: bash

   python examples/python/two_pi_debate.py \
     --topic "Should harnessbridge add a multi-model debate workflow?" \
     --model-positive openai/gpt-5.1 \
     --model-negative anthropic/claude-3-7-sonnet \
     --rounds 2 \
     --timeout 300 \
     --out .hbridge/debate.md

Operational notes:

- safe defaults keep extensions disabled and Pi tools off unless ``--allow-tools``
- ``session_mode="harnessbridge"`` keeps Pi in harnessbridge-owned mode by default
- ``--dry-run`` uses ``HarnessClient.preview()`` instead of launching Pi
- usage and cost grow with each extra turn

CodingWindow — bounded multi-step work
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

See ``examples/python/coding_window.py``.

.. code-block:: python

   from datetime import timedelta
   from harnessbridge import CodingWindow, HarnessClient

   client = HarnessClient(harness="opencode", cwd=".", session_mode="native")

   with CodingWindow(client, duration=timedelta(minutes=20), title="docs-refresh") as window:
       first = window.run("Review README.md and identify missing examples.")
       if first.ok:
           window.run("Apply the smallest README example improvement and run docs checks.")

   summary = window.result
   if summary is not None:
       print(f"runs: {len(summary.runs)}, duration: {summary.duration_seconds:.1f}s")

Session management
~~~~~~~~~~~~~~~~~~

.. code-block:: python

   from harnessbridge import HarnessClient, UnsupportedCapabilityError

   client = HarnessClient(harness="opencode", cwd=".", session_mode="native")

   try:
       for session in client.sessions.list_sessions():
           print(session.session_id, session.title, session.updated)

       # Delete a known session when the user explicitly asks for cleanup.
       # client.sessions.delete("SESSION_ID")
   except UnsupportedCapabilityError:
       print(f"{client.harness} does not expose session listing/deletion")


Operational examples
--------------------

Output capture limits for noisy agents
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. code-block:: bash

   hbridge opencode run \
     --capture-strategy tail \
     --max-stdout-bytes 20000 \
     --max-stderr-bytes 20000 \
     --max-combined-output-bytes 40000 \
     --result-file .hbridge/noisy-run.json \
     "Run the full test suite and summarize failures."

Python equivalent:

.. code-block:: python

   from harnessbridge import Runner

   runner = Runner(
       harness="opencode",
       cwd=".",
       capture_strategy="tail",
       max_stdout_bytes=20_000,
       max_stderr_bytes=20_000,
       max_combined_output_bytes=40_000,
   )
   result = runner.run("Run the full test suite and summarize failures.")
   print(result.stdout_truncated, result.stderr_truncated)

CI-friendly final-message output
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. code-block:: bash

   hbridge codex run \
     --sandbox workspace-write \
     --output final-message \
     --save-final-message .hbridge/final.md \
     "Generate a concise migration checklist."

JSONL stream output for automation
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. code-block:: bash

   hbridge pi run \
     --provider openai \
     --thinking high \
     --collect-events \
     --output jsonl \
     "Run tests and report progress." \
     | jq -c 'select(.kind == "event" or .kind == "result")'

.. note::

   ``--dry-run`` rejects ``--output jsonl``; use ``--output json`` for dry-run payloads.

Dry-run as a debugging tool
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. code-block:: bash

   hbridge opencode run \
     --dry-run \
     --model github-copilot/gpt-5-mini \
     --agent build \
     --variant max \
     --cwd . \
     --env CI=true \
     --disable-extensions \
     --output json \
     "Run tests and explain the first failure." \
     | jq '{summary, prepared, command, config, harness, environment: .environment.sources}'

The output shape:

.. code-block:: text

   summary      selected harness/model/agent/variant/session_mode
   prepared     run cwd, done file, prompt template, final message path, roots
   config       discovered config files and value sources
   harness      provider settings and provider metadata
   environment  harness config env, provider env, runtime env, overlay, effective env
   prompt       hash, preview, character counts, template/done-file metadata
   command      argv and display string

.. warning::

   Dry-run and artifact outputs can include environment values and provider settings.
   Redact sensitive values before sharing.
