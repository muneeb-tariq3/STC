"""Harness for the per-page tests.

Every page test drives the **real shell** — `ui/Main.qml`, its real `Loader`,
the real bridges, the real services and a real SQLite database — against the
offscreen platform. A re-implementation of the routing table would prove
nothing about the thing that matters, which is whether the page a user clicks
actually builds and shows what it was given.

Two rules the fixtures here exist to keep:

* **No model is ever loaded.** Both model managers are wired to a runtime that
  would load instantly if anything asked, so "the page opened and nothing was
  loaded" is a claim about behaviour rather than about a missing file.
* **Each test gets its own database.** `app_context` (in the parent conftest)
  builds one under a throwaway data root, so a test that creates three tasks
  cannot change what the next one counts.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from stc.runtime.monitor import ResourceSnapshot  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / "ui"


class StubMonitor:
    """A monitor whose numbers the test controls.

    Only the *source* of the measurement is faked; classification, thresholds
    and every hook downstream are the real code. Fixed numbers also keep the
    page tests from depending on how much memory the machine running them
    happens to have free.
    """

    def __init__(self, process_mb: float = 300.0, available_mb: int = 6000) -> None:
        self.process_mb = process_mb
        self.available_mb = available_mb

    def sample(self, force: bool = False) -> ResourceSnapshot:
        return ResourceSnapshot(
            total_ram_mb=12288,
            available_ram_mb=self.available_mb,
            used_percent=50.0,
            cpu_percent=10.0,
            process_ram_mb=self.process_mb,
            physical_cores=2,
            logical_cores=4,
            taken_at="2026-08-20T10:00:00",
        )

    def recommended_threads(self, reserve: int = 1) -> int:
        return 2


class StubRuntime:
    """A model backend that loads instantly, so "it never loaded" means something."""

    def __init__(self) -> None:
        self.loaded = False
        self.loads = 0
        self.unloads = 0

    @property
    def is_loaded(self) -> bool:
        return self.loaded

    def load(self, model_path, descriptor, *, context_tokens: int, threads: int) -> None:
        self.loads += 1
        self.loaded = True

    def generate(self, request):
        from stc.intelligence.runtime import GenerationResult

        return GenerationResult(text='{"intent": "UNKNOWN"}', tokens_generated=5)

    def unload(self) -> None:
        self.unloads += 1
        self.loaded = False

    def count_tokens(self, text: str) -> int:
        return max(1, len(text) // 4)

    def describe(self) -> dict[str, object]:
        return {"backend": "stub"}


class Shell:
    """A running STC window, minus `stc.app`'s startup chores."""

    def __init__(self, context, tmp_path):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlApplicationEngine

        from stc.bridge.app_bridge import AppBridge
        from stc.bridge.chat_bridge import ChatBridge
        from stc.bridge.command_bridge import CommandBridge
        from stc.bridge.data_bridge import DataBridge
        from stc.bridge.navigation_bridge import NavigationBridge
        from stc.bridge.notification_bridge import NotificationBridge
        from stc.bridge.research_bridge import ResearchBridge
        from stc.bridge.theme_bridge import ThemeBridge
        from stc.core.workers import WorkerPool
        from stc.intelligence.model_manager import ChatModelManager, ModelManager
        from stc.nlp.pipeline import NlpPipeline, VocabularySource
        from stc.research.browser import StaticFetcher
        from stc.runtime.arbiter import ModelArbiter
        from stc.runtime.jobs import BackgroundJobRegistry
        from stc.runtime.lifecycle_log import LifecycleLog
        from stc.runtime.policy import ResourcePolicy
        from stc.runtime.resource_manager import ResourceManager
        from stc.services.backup_service import BackupService
        from stc.services.chat_service import ChatService
        from stc.services.intelligence_service import IntelligenceService
        from stc.services.research_service import ResearchService
        from stc.services.retrieval_service import RetrievalService
        from stc.services.voice_service import VoiceService

        self.qt = QGuiApplication.instance() or QGuiApplication([])
        self.fetcher = StaticFetcher({})
        self.context = context
        config = context.config

        self.workers = WorkerPool(io_workers=1)
        self.monitor = StubMonitor()
        self.policy = ResourcePolicy(self.monitor, config.resources, config.intelligence)
        self.lifecycle = LifecycleLog(tmp_path)
        self.jobs = BackgroundJobRegistry(self.lifecycle)
        self.resources = ResourceManager(
            self.monitor, self.policy, config.resources, self.lifecycle, self.jobs
        )
        self.arbiter = ModelArbiter(config.resources, self.monitor, self.lifecycle)

        models_dir = tmp_path / "models"
        models_dir.mkdir(exist_ok=True)
        config.intelligence.enabled = True
        config.chat.enabled = True

        self.runtime = StubRuntime()
        self.model = ModelManager(
            config.intelligence, models_dir, self.policy, context.events,
            runtime=self.runtime, resources=self.resources, arbiter=self.arbiter,
        )
        self.chat_runtime = StubRuntime()
        self.chat_model = ChatModelManager(
            config.chat, models_dir, self.policy, context.events,
            runtime=self.chat_runtime, resources=self.resources, arbiter=self.arbiter,
        )
        for manager in (self.model, self.chat_model):
            weights = manager.weights_path()
            weights.parent.mkdir(parents=True, exist_ok=True)
            weights.write_bytes(b"not really a model")

        self.chat_service = ChatService(
            self.chat_model, config.chat,
            pipeline=NlpPipeline(vocabulary=VocabularySource()),
            retrieval=RetrievalService(
                context.tasks, context.projects, context.schedule, context.search
            ),
            executor=context.router.handle_intent,
        )

        self.commands = CommandBridge(
            context.router, self.workers, self.jobs, self.lifecycle
        )
        self.chat = ChatBridge(self.chat_service, self.workers, self.jobs, self.lifecycle)
        self.nav = NavigationBridge("dashboard", self.resources, self.arbiter)
        self.data = DataBridge(
            context.tasks, context.projects, context.schedule, context.notes,
            context.resources, context.operations, context.activity, context.search,
            context.events,
        )
        # Search runs against a fetcher the test supplies: the page tests
        # must never open a browser or touch the network, and a factory
        # that returns saved pages exercises the whole pipeline anyway.
        self.research_service = ResearchService(
            config.research, tmp_path, lifecycle=self.lifecycle, monitor=self.monitor,
            browser_factory=lambda options: self.fetcher,
        )
        self.research = ResearchBridge(
            self.research_service, self.workers, self.jobs, self.lifecycle
        )
        self.notifications = NotificationBridge(context.notifications, context.events)
        self.theme = ThemeBridge(context.settings)
        self.app_bridge = AppBridge(
            context.settings,
            IntelligenceService(self.model, config.intelligence),
            VoiceService(config.voice, models_dir, context.events),
            context.system, self.policy,
            BackupService(context.database, config.paths, context.activity),
            config.paths, self.workers, context.events,
        )

        # The one cross-subsystem wire `stc.app` adds by hand: a search that
        # finishes while the user is elsewhere raises a notification. Built
        # here too, so the page tests exercise the composition rather than a
        # simplified copy of it.
        from stc.services.notification_service import Severity

        def announce_search(payload):
            if self.nav.currentPage == "search":
                return
            results = int(payload.get("resultCount", 0) or 0)
            mode = "Deep Search" if payload.get("mode") == "deep" else "Web Search"
            context.notifications.notify(
                f"{mode} finished", f"{results} result(s).", Severity.SUCCESS,
                action="NAVIGATE", payload={"target": "search"},
            )

        self.research.resultsReady.connect(announce_search)

        self.engine = QQmlApplicationEngine()
        self.engine.addImportPath(str(UI))
        root = self.engine.rootContext()
        root.setContextProperty("App", self.app_bridge)
        root.setContextProperty("Nav", self.nav)
        root.setContextProperty("ThemeCtl", self.theme)
        root.setContextProperty("Commands", self.commands)
        root.setContextProperty("Chat", self.chat)
        root.setContextProperty("Data", self.data)
        root.setContextProperty("Research", self.research)
        root.setContextProperty("Notifications", self.notifications)
        root.setContextProperty(
            "AssetsPath",
            QUrl.fromLocalFile(str(config.paths.assets_root) + "/").toString(),
        )

        self.engine.load(QUrl.fromLocalFile(str(UI / "Main.qml")))
        assert self.engine.rootObjects(), "the shell did not load"
        self.window = self.engine.rootObjects()[0]
        self.loader = self.window.findChild(object, "pageLoader")
        assert self.loader is not None, "the page Loader is not in the shell"
        self.wait_for_page("dashboard")

    # --- driving -------------------------------------------------------------

    def pump(self, seconds: float = 0.05) -> None:
        """Run the event loop for a while.

        `sendPostedEvents(DeferredDelete)` is not optional and is the subtlest
        thing here: `processEvents` runs at a *nested* loop level, and Qt
        refuses to deliver a deferred deletion posted at an outer level from an
        inner one. Without it every destroyed page looks alive to the test
        while being perfectly dead in the real application.
        """
        from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop

        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            QCoreApplication.processEvents(QEventLoop.AllEvents, 10)
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            time.sleep(0.005)

    def wait_for_page(self, page_id: str, timeout: float = 5.0):
        """Navigation and loading are asynchronous; wait for the item."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.pump(0.02)
            if self.loader.property("residentPage") == page_id:
                return self.page
        raise AssertionError(
            f"{page_id} never became resident "
            f"(resident={self.loader.property('residentPage')!r})"
        )

    def navigate(self, page_id: str):
        self.nav.navigate(page_id)
        return self.wait_for_page(page_id)

    def open(self, page_id: str):
        """Navigate and return the page item, pumping until it settles."""
        item = self.navigate(page_id)
        self.pump(0.15)
        return item

    @property
    def page(self):
        return self.loader.property("item")

    def find(self, object_name: str):
        """A named item inside the resident page, or None."""
        item = self.page
        return item.findChild(object, object_name) if item is not None else None

    def prop(self, name: str):
        """A property of the resident page, unwrapped from QJSValue."""
        value = self.page.property(name)
        return value.toVariant() if hasattr(value, "toVariant") else value

    def call(self, method: str) -> None:
        """Invoke a zero-argument QML function on the resident page."""
        self.page.metaObject().invokeMethod(self.page, method)
        self.pump(0.1)

    def records(self, event: str) -> list[dict]:
        return [e for e in reversed(self.lifecycle.recent(240)) if e["event"] == event]

    def serve(self, pages: dict) -> None:
        """Give the search subsystem a set of saved pages to read."""
        from stc.research.browser import StaticFetcher

        self.fetcher = StaticFetcher(pages)
        self.research_service._browser = None

    def close(self) -> None:
        for root_object in self.engine.rootObjects():
            root_object.deleteLater()
        self.engine.clearComponentCache()
        self.pump(0.05)
        self.workers.shutdown()


@pytest.fixture()
def shell(app_context, tmp_path):
    """The running application. One per test, with its own database."""
    running = Shell(app_context, tmp_path)
    yield running
    running.close()


@pytest.fixture()
def data(app_context):
    """Direct access to the services, for arranging a page's contents."""
    return app_context


def alive(qt_object) -> bool:
    """Does the C++ object behind this wrapper still exist?"""
    from shiboken6 import Shiboken

    return qt_object is not None and Shiboken.isValid(qt_object)
