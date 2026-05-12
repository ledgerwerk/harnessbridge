Adapter and plugin development
==============================

Third-party harness adapters can be distributed as Python packages and loaded
through Python entry points.

Entry point group
-----------------

Use the ``harnessbridge.adapters`` entry point group. Each entry should resolve
to one of:

- a harness instance,
- a harness class (instantiated with no arguments), or
- a zero-argument factory returning a harness instance.

Minimal package example:

.. code-block:: toml

   [project.entry-points."harnessbridge.adapters"]
   my-harness = "my_package.adapters:MyHarness"

Adapter protocol
----------------

Adapters are expected to implement the :class:`harnessbridge.adapters.base.Harness`
protocol. In practice, deriving from
:class:`harnessbridge.adapters.base.BaseHarness` is usually easiest.

Required behavior includes:

- command construction via ``build_command``,
- capability reporting via ``capabilities`` and related helpers,
- event parsing/classification for structured output harnesses.

Command construction rules
--------------------------

Adapters must return an argv list and must not require shell execution. Prompt text, model names, and user options are data values in argv elements. Do not build commands such as ``"tool --prompt {prompt}"`` and do not rely on shell quoting.

Opaque orchestrator wrappers
----------------------------

An adapter may wrap another orchestrator CLI. In that case harnessbridge treats the orchestrator as an opaque child process. It captures stdout/stderr, status, and optional structured events if the child emits them. It does not manage subagents, worktrees, cost, retries, task IDs, or internal state inside that orchestrator.

Declarative custom harnesses
----------------------------

For local CLI agents that do not need a Python plugin, use the built-in custom harness:

.. code-block:: toml

   [harness.custom]
   profile = "local-agent"

   [harness.custom.profiles.local-agent]
   command = "my-agent"
   args = ["run", "--safe"]
   prompt_arg = "--prompt"
   model_arg = "--model"

Then run ``hbridge custom run local-agent "fix tests"``. The custom harness still constructs an argv list and never invokes a shell.

Capability flags
----------------

Capabilities are surfaced through :class:`harnessbridge.HarnessCapabilities`,
including structured output, session support, completion strategy, and usage
reporting.

Structured output expectations
------------------------------

If structured output is supported, adapters should emit newline-delimited JSON
events that parse into dictionaries and can be normalized into runtime events.

Testing template
----------------

For plugin packages, include tests that:

1. assert entry point discovery resolves your adapter,
2. verify command construction for representative options,
3. verify terminal event classification and run status mapping.

