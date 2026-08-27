"""Application-level state for QML: identity, health, settings, voice, AI."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import Property, Signal, Slot

from stc import __app_name__, __version__
from stc.bridge.base import BridgeObject, guarded
from stc.core.errors import StcError
from stc.core.events import Event, EventBus, EventMessage
from stc.core.logging_setup import get_logger
from stc.core.paths import AppPaths
from stc.core.workers import WorkerPool
from stc.intelligence.model_registry import ModelRole
from stc.runtime.policy import ResourcePolicy
from stc.services.backup_service import BackupService
from stc.services.intelligence_service import IntelligenceService
from stc.services.settings_service import SettingsService
from stc.services.system_service import SystemService
from stc.services.voice_service import VoiceService

_log = get_logger("bridge.app")


class AppBridge(BridgeObject):
    readyChanged = Signal(bool)
    settingsChanged = Signal()
    aiStatusChanged = Signal("QVariant")
    voiceStatusChanged = Signal("QVariant")
    voicePartial = Signal(str)
    voiceUnavailable = Signal(str)
    """Voice was asked for and could not start — carries the reason to show."""

    modelUnavailable = Signal(str)
    """The model was asked for and could not load — carries the reason to show.

    The counterpart of `voiceUnavailable`, and added for the same reason: a
    refused load raised on a worker thread, was logged with a traceback, and
    reached the user as a button that did nothing. Someone whose machine is
    short of memory pressed "Load now" ten times in ninety seconds and was told
    nothing at all.
    """

    resourceModeChanged = Signal(str)

    applicationsChanged = Signal("QVariant")
    """The indexed Start Menu applications, each flagged with whether it is
    running. Emitted in reply to `loadApplications` or an index refresh."""

    runningApplicationsChanged = Signal("QVariant")
    """Processes owning a visible window — the closeable set."""

    applicationsFailed = Signal(str)
    """A listing could not be produced. Carries the sentence to show."""

    backupsChanged = Signal()
    maintenanceFinished = Signal(str, bool, str)
    """(operation, succeeded, message) for backup/restore/export/import.

    Every one of these touches the whole database and can take a second or
    more, so they run on a worker and report back here rather than blocking
    the UI thread and pretending to be instant.
    """

    def __init__(
        self,
        settings: SettingsService,
        intelligence: IntelligenceService,
        voice: VoiceService,
        system: SystemService,
        policy: ResourcePolicy,
        backups: BackupService,
        paths: AppPaths,
        workers: WorkerPool,
        events: EventBus,
    ) -> None:
        super().__init__()
        self._settings = settings
        self._intelligence = intelligence
        self._voice = voice
        self._system = system
        self._policy = policy
        self._backups = backups
        self._paths = paths
        self._workers = workers
        self._ready = False

        for event in (Event.MODEL_LOADING, Event.MODEL_READY,
                      Event.MODEL_UNLOADED, Event.MODEL_FAILED):
            events.subscribe(event, self._on_model_event)
        for event in (Event.VOICE_LISTENING, Event.VOICE_STOPPED, Event.VOICE_PIPELINE):
            events.subscribe(event, self._on_voice_event)
        events.subscribe(Event.VOICE_PARTIAL, self._on_voice_partial)
        events.subscribe(Event.RESOURCE_MODE_CHANGED, self._on_resource_mode)

    # --- identity ------------------------------------------------------------

    @Property(str, constant=True)
    def appName(self) -> str:
        return __app_name__

    @Property(str, constant=True)
    def version(self) -> str:
        return __version__

    @Property(str, notify=settingsChanged)
    def userName(self) -> str:
        return str(self._settings.get("app.user_display_name"))

    def _get_ready(self) -> bool:
        return self._ready

    ready = Property(bool, _get_ready, notify=readyChanged)

    def set_ready(self, ready: bool) -> None:
        if ready != self._ready:
            self._ready = ready
            self.readyChanged.emit(ready)

    # --- settings ------------------------------------------------------------

    @Slot(result="QVariant")
    @guarded(default={})
    def settings(self) -> dict[str, Any]:
        return self._settings.user_visible()

    @Slot(str, result="QVariant")
    @guarded
    def setting(self, key: str) -> Any:
        return self._settings.get(key)

    @Slot(str, "QVariant", result="QVariant")
    @guarded
    def setSetting(self, key: str, value: Any) -> Any:
        """Write a setting from the Settings page.

        Returns the stored (validated) value so the control can snap back if
        the value was rejected.
        """
        stored = self._settings.set(key, self.from_qml(value))
        self.settingsChanged.emit()
        return stored

    # --- diagnostics ---------------------------------------------------------

    @Slot(result="QVariant")
    @guarded(default={})
    def aiStatus(self) -> dict[str, Any]:
        return self._intelligence.status()

    @Slot(result="QVariant")
    @guarded(default={})
    def voiceStatus(self) -> dict[str, Any]:
        return self._voice.status()

    @Slot(result="QVariant")
    @guarded(default={})
    def systemCapabilities(self) -> dict[str, Any]:
        return self._system.capabilities()

    @Slot(result="QVariant")
    @guarded(default={})
    def resourceStatus(self) -> dict[str, Any]:
        return self._policy.snapshot()

    # --- actions -------------------------------------------------------------

    @Slot()
    @guarded
    def loadModel(self) -> None:
        """Load the SLM deliberately. Always on the heavy worker.

        A refusal here is ordinary, not exceptional — most often the resource
        policy declining because the machine is short of memory, which is a
        fact the user can act on ("close something and try again"). It is
        reported through `modelUnavailable` rather than left to the worker's
        exception log, where nobody looking at the button will ever find it.
        """

        def load() -> None:
            # The message is bound to a local before the `post`. Python clears
            # an `except ... as exc` name when the block ends, so a lambda that
            # closed over `exc` would raise NameError on the UI thread — where
            # it would take out the event loop rather than the load.
            try:
                self._intelligence.preload()
                return
            except StcError as error:
                _log.info("Model could not load: %s", error.detail or error.user_message)
                message = error.user_message
            except Exception as error:  # pragma: no cover - defensive
                _log.exception("Model load raised")
                message = f"The model couldn't load: {error}"
            self.post(lambda: self.modelUnavailable.emit(message))

        self._workers.submit_heavy(load)

    @Slot()
    @guarded
    def releaseModel(self) -> None:
        self._workers.submit_heavy(self._intelligence.release)

    @Slot(result=bool)
    @guarded
    def toggleVoice(self) -> bool:
        """Start or stop listening. Returns the new listening state.

        A failure here is ordinary, not exceptional — the speech model may not
        be installed, or the microphone may be busy. It is reported to the user
        through `voiceUnavailable` rather than raised: `@guarded` would
        otherwise swallow it into a button that does nothing and says nothing.
        """
        try:
            return self._voice.toggle()
        except StcError as exc:
            _log.info("Voice could not start: %s", exc.detail or exc.user_message)
            self.voiceUnavailable.emit(exc.user_message)
            return False

    @Slot()
    @guarded
    def stopVoice(self) -> None:
        self._voice.stop()

    @Slot(str, result=bool)
    @guarded(default=False)
    def copyToClipboard(self, text: str) -> bool:
        """Put a command on the clipboard.

        In the bridge because this is the layer allowed to touch Qt, and
        because the alternative QML idiom — an off-screen `TextEdit` that is
        selected and copied — builds a text document and a selection model to
        move forty characters.

        Qt owns the buffer; nothing is retained here.
        """
        if not text:
            return False
        from PySide6.QtGui import QGuiApplication

        clipboard = QGuiApplication.clipboard()
        if clipboard is None:  # pragma: no cover - no display
            return False
        clipboard.setText(text)
        return True

    @Slot()
    @guarded
    def refreshApplicationIndex(self) -> None:
        """Rescan the Start Menu, then republish both lists.

        Slow — a recursive walk of two Start Menu trees — so it never runs on
        the UI thread, and the page learns it finished from
        `applicationsChanged` rather than by guessing at a duration.
        """
        self._load_applications("", rebuild=True)

    @Slot(str, result="QVariant")
    @Slot(result="QVariant")
    @guarded(default=[])
    def applications(self, fragment: str = "") -> list[dict[str, Any]]:
        """Indexed Windows applications, synchronously.

        Kept for callers that need an answer inline and can accept the first
        call paying for the scan. The Applications page uses
        `loadApplications` instead.
        """
        return self._system.list_applications(fragment)

    @Slot()
    @Slot(str)
    @guarded
    def loadApplications(self, fragment: str = "") -> None:
        """Publish the indexed applications through `applicationsChanged`.

        Asynchronous because the first call after a stale cache rebuilds the
        index, and because the running-state flag on each row costs an
        ``EnumWindows`` pass. Neither belongs on the thread drawing the window.
        """
        self._load_applications(fragment, rebuild=False)

    @Slot()
    @guarded
    def loadRunningApplications(self) -> None:
        """Publish windowed processes through `runningApplicationsChanged`."""

        def work() -> list[dict[str, Any]]:
            return self._system.list_running_applications()

        self._publish(
            work, self.runningApplicationsChanged, "list running applications"
        )

    def _load_applications(self, fragment: str, *, rebuild: bool) -> None:
        def work() -> list[dict[str, Any]]:
            if rebuild:
                self._system.refresh_application_index()
            return self._system.list_applications(fragment)

        self._publish(work, self.applicationsChanged, "list applications")

    def _publish(
        self, work: Any, signal: Any, description: str
    ) -> None:
        """Run a read on a worker and emit its result on the UI thread.

        A failure is reported through `applicationsFailed` rather than
        swallowed: a list that silently stays empty is indistinguishable from a
        machine with no applications on it, and the user cannot act on that.
        """

        def execute() -> tuple[bool, Any]:
            try:
                return True, work()
            except StcError as exc:
                _log.warning("%s failed: %s", description, exc.detail or exc.user_message)
                return False, exc.user_message
            except Exception as exc:  # pragma: no cover - defensive
                _log.exception("%s failed", description)
                return False, f"I couldn't {description}: {exc}"

        future = self._workers.submit_io(execute)
        future.add_done_callback(
            lambda f: self.post(lambda: self._publish_done(signal, f.result()))
        )

    def _publish_done(self, signal: Any, outcome: tuple[bool, Any]) -> None:
        ok, value = outcome
        if ok:
            signal.emit(value)
        else:
            self.applicationsFailed.emit(str(value))

    # --- data maintenance ----------------------------------------------------

    @Property(str, constant=True)
    def dataDirectory(self) -> str:
        """Where everything lives on disk. Shown on the Settings page, because
        "local-only" is a claim the user should be able to verify."""
        return str(self._paths.data_root)

    @Property(str, constant=True)
    def modelsDirectory(self) -> str:
        """Where the AI and speech model files belong.

        Not the same place in both builds — from source it is `models/` beside
        the code, and in a packaged install it is under the user's profile.
        Telling someone who ran an installer to "run pip install" is useless
        advice, so the Settings page shows this path instead.
        """
        return str(self._paths.models_dir)

    @Property(bool, constant=True)
    def isPackaged(self) -> bool:
        from stc.core.paths import is_frozen

        return is_frozen()

    @Slot(result="QVariant")
    @guarded(default=[])
    def backups(self) -> list[dict[str, Any]]:
        return self._backups.list_backups()

    @Slot()
    @guarded
    def createBackup(self) -> None:
        self._run_maintenance(
            "backup",
            lambda: f"Backup saved as {self._backups.create_backup('manual').name}",
        )

    @Slot(str)
    @guarded
    def restoreBackup(self, path: str) -> None:
        def restore() -> str:
            self._backups.restore_backup(Path(self._local_path(path)))
            return "Restored. Restart Titan Controls to see the restored data."

        self._run_maintenance("restore", restore)

    @Slot()
    @guarded
    def exportData(self) -> None:
        self._run_maintenance(
            "export", lambda: f"Exported to {self._backups.export_json()}"
        )

    @Slot(str)
    @guarded
    def importData(self, path: str) -> None:
        def do_import() -> str:
            added = self._backups.import_json(Path(self._local_path(path)))
            total = sum(added.values())
            return f"Imported {total} row{'s' if total != 1 else ''}."

        self._run_maintenance("import", do_import)

    def _run_maintenance(self, operation: str, work: Any) -> None:
        """Run a whole-database operation off the UI thread and report back.

        Failures are reported as a message rather than raised: these are user
        actions with an obvious place to show an outcome, and a traceback
        crossing back into QML would take the window with it.
        """

        def execute() -> tuple[bool, str]:
            try:
                return True, str(work())
            except StcError as exc:
                _log.warning("%s failed: %s", operation, exc.detail or exc.user_message)
                return False, exc.user_message
            except Exception as exc:  # pragma: no cover - defensive
                _log.exception("%s failed", operation)
                return False, f"That didn't work: {exc}"

        future = self._workers.submit_io(execute)
        future.add_done_callback(
            lambda f: self.post(lambda: self._maintenance_done(operation, f.result()))
        )

    def _maintenance_done(self, operation: str, outcome: tuple[bool, str]) -> None:
        ok, message = outcome
        self.maintenanceFinished.emit(operation, ok, message)
        if ok:
            self.backupsChanged.emit()

    @staticmethod
    def _local_path(path: str) -> str:
        """Accept both a plain path and the `file:///…` URL a QML FileDialog gives."""
        text = str(path)
        if text.startswith("file:///"):
            from urllib.parse import unquote

            return unquote(text[8:])
        return text

    # --- event handlers ------------------------------------------------------

    def _on_model_event(self, message: EventMessage) -> None:
        """Republish the *assistant* model's state.

        Both models publish on the same bus, so the role has to be checked.
        Without it, loading the chat model would refresh the Assistant page's
        idea of its own model — showing "ready" for something that is not
        loaded, on a page whose next request would then sit at a spinner for a
        minute with no explanation.

        A message with no role is treated as this bridge's, because it can
        only have come from a caller that predates two models.
        """
        role = str(message.payload.get("role", ModelRole.ASSISTANT.value))
        if role != ModelRole.ASSISTANT.value:
            return
        self.post(lambda: self.aiStatusChanged.emit(self._intelligence.status()))

    def _on_voice_event(self, _: EventMessage) -> None:
        self.post(lambda: self.voiceStatusChanged.emit(self._voice.status()))

    def _on_voice_partial(self, message: EventMessage) -> None:
        text = str(message.payload.get("text", ""))
        self.post(lambda: self.voicePartial.emit(text))

    def _on_resource_mode(self, message: EventMessage) -> None:
        mode = str(message.payload.get("mode", ""))
        self.post(lambda: self.resourceModeChanged.emit(mode))
