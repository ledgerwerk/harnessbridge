from __future__ import annotations

from types import SimpleNamespace

from harnessbridge.config.models import MergedConfig, ResolvedProvider, RuntimeConfig
from harnessbridge.config.resolver import resolve_runtime_context
from harnessbridge.models import SessionCleanup
from harnessbridge.runtime.supervisor_sessions import (
    cleanup_native_session_for_harnessbridge_mode,
    persist_provider_session_metadata,
)
from harnessbridge.sessions.manager import SessionInfo, SessionManager


class FakeConfigHooks:
    def __init__(self) -> None:
        self.options: dict[str, object] | None = None
        self.context: dict[str, object] | None = None

    def validate_options(
        self,
        explicit: dict[str, object],
        *,
        selected_harness: str | None,
    ) -> None:
        assert selected_harness == "fake"
        self.options = dict(explicit)

    def resolve(
        self,
        *,
        section: dict[str, object],
        explicit: dict[str, object],
        runtime_config: RuntimeConfig,
        context: dict[str, object],
    ) -> tuple[ResolvedProvider, RuntimeConfig]:
        assert section == {}
        assert explicit == self.options
        self.context = context
        return (
            ResolvedProvider(name="fake", config={"profile": explicit["profile"]}),
            runtime_config,
        )


def test_config_resolution_uses_fake_provider_hooks(monkeypatch) -> None:
    hooks = FakeConfigHooks()
    monkeypatch.setattr(
        "harnessbridge.config.resolver._load_merged_config",
        lambda *args, **kwargs: MergedConfig(
            data={}, layers=(), primary_root=None, source_map={}
        ),
    )
    monkeypatch.setattr(
        "harnessbridge.config.resolver.get_plugin",
        lambda name: SimpleNamespace(config=hooks),
    )

    resolved = resolve_runtime_context(
        harness="fake",
        provider_options={"profile": "review"},
    )

    assert hooks.options == {"profile": "review"}
    assert hooks.context is not None
    assert resolved.provider.config == {"profile": "review"}


def test_session_manager_uses_fake_provider_backend(monkeypatch) -> None:
    session = SimpleNamespace(
        session_id="session-1",
        title="Review",
        path="/workspace",
        created=1,
        updated=2,
    )
    deleted: list[str] = []

    class Backend:
        def list_sessions(self) -> list[object]:
            return [session]

        def delete_session(self, session_id: str) -> None:
            deleted.append(session_id)

    backend = Backend()
    monkeypatch.setattr(
        "harnessbridge.sessions.manager.get_plugin",
        lambda name: SimpleNamespace(sessions_factory=lambda: backend),
    )

    manager = SessionManager("fake")

    assert manager.list_sessions() == [
        SessionInfo(
            session_id="session-1",
            title="Review",
            harness="fake",
            path="/workspace",
            created=1,
            updated=2,
        )
    ]
    manager.delete("session-1")
    assert deleted == ["session-1"]


def test_supervisor_uses_fake_provider_lifecycle_hooks(monkeypatch) -> None:
    cleanup = SessionCleanup(
        requested=True,
        mode="harnessbridge",
        performed=True,
        deleted=True,
    )

    class LifecycleHooks:
        def persist_session_metadata(
            self,
            *,
            resolved_session_id: str | None,
            resolved_session_title: str | None,
            marker: str,
        ) -> tuple[str, str]:
            return f"{resolved_session_id}:{marker}", str(resolved_session_title)

        def cleanup_after_run(
            self, *, prepared: object, result: object
        ) -> SessionCleanup:
            assert prepared == "prepared"
            assert result.session_id == "session-1"
            return cleanup

    monkeypatch.setattr(
        "harnessbridge.runtime.supervisor_sessions.get_plugin",
        lambda name: SimpleNamespace(lifecycle=LifecycleHooks()),
    )

    assert persist_provider_session_metadata(
        selected_harness="fake",
        resolved_session_id="session-1",
        resolved_session_title="Review",
        marker="provider",
    ) == ("session-1:provider", "Review")
    assert (
        cleanup_native_session_for_harnessbridge_mode(
            selected_harness="fake",
            session_mode="harnessbridge",
            prepared="prepared",
            resolved_session_id="session-1",
        )
        is cleanup
    )
