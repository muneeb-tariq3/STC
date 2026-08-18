"""Application composition and lifecycle.

This is the only module that knows how STC is assembled. Every other module
receives its collaborators; none of them reach for a global.

Startup sequence — order matters and each step depends on the ones above it:

    1. paths            writable directories exist
    2. config           settings.json + environment overlay
    3. logging          before anything that could fail interestingly
    4. Qt application   needed before any QObject is constructed
    5. database         open, then migrate
    6. services         registered as lazy factories, not built yet
    7. command pipeline resolver, validator, dispatcher, router; coverage check
    8. bridges          constructed and exposed to QML
    9. QML engine       import paths, then load the shell
   10. ready            first paint; deferred warm-up starts

Shutdown reverses it, and is idempotent because it can be reached from the
window closing, from a signal, or from an exception during startup.
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta
from typing import Any

from PySide6.QtCore import QCoreApplication, QTimer, QUrl
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow

from stc import __app_id__, __app_name__, __version__
from stc.bridge.app_bridge import AppBridge
from stc.bridge.command_bridge import CommandBridge
from stc.bridge.data_bridge import DataBridge
from stc.bridge.navigation_bridge import NavigationBridge
from stc.bridge.notification_bridge import NotificationBridge
from stc.bridge.theme_bridge import ThemeBridge
from stc.commands.dispatcher import CommandDispatcher
from stc.commands.handlers import build_handlers
from stc.commands.resolver import DeterministicResolver
from stc.commands.router import CommandRouter
from stc.commands.validator import IntentValidator
from stc.core.config import AppConfig, load_config
from stc.core.container import ServiceContainer
from stc.core.errors import StartupError, StcError
from stc.core.events import Event, EventBus, EventMessage
from stc.core.logging_setup import configure_logging, get_logger, install_qt_message_handler
from stc.core.workers import WorkerPool
from stc.db.connection import Database
from stc.db.migrator import Migrator
from stc.intelligence.model_manager import ModelManager
from stc.intelligence.responses import ResponseComposer
from stc.models.base import TIMESTAMP_FORMAT
from stc.repositories import (
    ActivityRepository,
    CommandHistoryRepository,
    EventRepository,
    NoteRepository,
    OperationRepository,
    ProjectRepository,
    ResourceRepository,
    SettingsRepository,
    TaskRepository,
)
from stc.runtime.monitor import ResourceMonitor
from stc.runtime.policy import ResourcePolicy
from stc.services.activity_service import ActivityService
from stc.services.backup_service import BackupService
from stc.services.intelligence_service import IntelligenceService
from stc.services.note_service import NoteService
from stc.services.notification_service import NotificationService
from stc.services.operation_service import OperationService
from stc.services.project_service import ProjectService
from stc.services.reminder_service import ReminderService
from stc.services.resource_service import ResourceService
from stc.services.schedule_service import ScheduleService
from stc.services.search_service import SearchService
from stc.services.settings_service import SettingsService
from stc.services.system_service import SystemService
from stc.services.task_service import TaskService
from stc.services.voice_service import PipelineStage, VoiceService

_log = get_logger("app")

HOUSEKEEPING_INTERVAL_MS = 30_000
"""Slow on purpose. Idle-unload and reminder checks do not need to be prompt,
and a frequent timer would defeat the point of a lightweight footprint."""

LOW_END_RAM_MB = 8192
"""At or below this, reduced motion is enabled by default."""


class Application:
    """Owns the process's objects and their lifetime."""

    def __init__(self, argv: list[str] | None = None) -> None:
        self._argv = argv if argv is not None else sys.argv
        self._config: AppConfig | None = None
        self._qt: QGuiApplication | None = None
        self._engine: QQmlApplicationEngine | None = None
        self._container = ServiceContainer()
        self._events = EventBus()
        self._workers: WorkerPool | None = None
        self._bridges: dict[str, Any] = {}
        self._housekeeping: QTimer | None = None
        self._shutting_down = False

    # --- startup -------------------------------------------------------------

    def run(self) -> int:
        """Start the application and enter the Qt event loop."""
        try:
            self._start()
        except StcError as exc:
            _log.critical("Startup failed: %s (%s)", exc.user_message, exc.detail)
            self._report_fatal(exc.user_message)
            return 1
        except Exception:
            _log.critical("Unexpected startup failure", exc_info=True)
            self._report_fatal("Titan Controls couldn't start.")
            return 1

        assert self._qt is not None
        exit_code = self._qt.exec()
        self.shutdown()
        return exit_code

    def _start(self) -> None:
        self._config = load_config()
        configure_logging(self._config)
        _log.info("%s %s starting (%s)", __app_name__, __version__, self._config.environment)
        _log.info("Data directory: %s", self._config.paths.data_root)

        self._create_qt_application()
        install_qt_message_handler()

        self._workers = WorkerPool()
        self._open_database()
        self._register_services()
        self._build_pipeline()
        self._build_bridges()
        self._load_qml()
        self._finish_startup()

    def _create_qt_application(self) -> None:
        assert self._config is not None

        QCoreApplication.setOrganizationName("Smart Titan Controls")
        QCoreApplication.setApplicationName(__app_id__)
        QCoreApplication.setApplicationVersion(__version__)

        # Basic render loop and software fallback matter here: the baseline
        # machine has Intel HD 520 graphics, where the threaded render loop
        # occasionally misbehaves with old drivers.
        QQuickWindow.setDefaultAlphaBuffer(False)

        self._qt = QGuiApplication(self._argv)
        self._qt.setApplicationDisplayName(__app_name__)

        icon_path = self._config.paths.assets_root / "icons" / "stc.png"
        if icon_path.exists():
            self._qt.setWindowIcon(QIcon(str(icon_path)))

        self._qt.aboutToQuit.connect(self.shutdown)
        self._register_fonts()

    def _register_fonts(self) -> None:
        """Register bundled fonts before any QML is parsed.

        A QML `FontLoader` is asynchronous and is created *with* the scene, but
        the `Theme` singleton resolves the font family the moment it is first
        touched — which can be earlier. Registering here removes the race: by
        the time QML exists, the families are already in the database.

        Missing files are not an error. STC falls back to the platform UI font
        and renders icons as blanks; see assets/fonts/README.md.
        """
        assert self._config is not None
        from PySide6.QtGui import QFontDatabase

        fonts_dir = self._config.paths.assets_root / "fonts"
        if not fonts_dir.is_dir():
            return

        for font_file in sorted(fonts_dir.glob("*.ttf")) + sorted(fonts_dir.glob("*.otf")):
            font_id = QFontDatabase.addApplicationFont(str(font_file))
            if font_id == -1:
                _log.warning("Could not load font %s", font_file.name)
                continue
            families = QFontDatabase.applicationFontFamilies(font_id)
            _log.info("Registered font %s -> %s", font_file.name, ", ".join(families))

    def _open_database(self) -> None:
        assert self._config is not None
        database = Database(self._config.paths.database_file, self._config.database)
        applied = Migrator(database).migrate()
        if applied:
            _log.info("Applied %d database migration(s)", applied)
        self._container.register_instance(Database, database)

    # --- wiring --------------------------------------------------------------

    def _register_services(self) -> None:
        """Register every service as a lazy factory.

        Nothing here constructs anything. The AI manager, the voice engine and
        the Windows application index are only built when something asks for
        them, which is what keeps a cold start at a few tens of megabytes.
        """
        assert self._config is not None
        config = self._config
        container = self._container

        container.register_instance(AppConfig, config)
        container.register_instance(EventBus, self._events)
        assert self._workers is not None
        container.register_instance(WorkerPool, self._workers)

        def db(c: ServiceContainer) -> Database:
            return c.resolve(Database)

        # repositories
        container.register(SettingsRepository, lambda c: SettingsRepository(db(c)))
        container.register(ProjectRepository, lambda c: ProjectRepository(db(c)))
        container.register(TaskRepository, lambda c: TaskRepository(db(c)))
        container.register(EventRepository, lambda c: EventRepository(db(c)))
        container.register(ResourceRepository, lambda c: ResourceRepository(db(c)))
        container.register(NoteRepository, lambda c: NoteRepository(db(c)))
        container.register(ActivityRepository, lambda c: ActivityRepository(db(c)))
        container.register(OperationRepository, lambda c: OperationRepository(db(c)))
        container.register(CommandHistoryRepository, lambda c: CommandHistoryRepository(db(c)))

        # runtime
        container.register(ResourceMonitor, lambda c: ResourceMonitor())
        container.register(
            ResourcePolicy,
            lambda c: ResourcePolicy(
                c.resolve(ResourceMonitor), config.resources, config.intelligence
            ),
        )

        # services
        container.register(
            ActivityService,
            lambda c: ActivityService(c.resolve(ActivityRepository), self._events),
        )
        container.register(
            SettingsService,
            lambda c: SettingsService(
                c.resolve(SettingsRepository), self._events, c.resolve(ActivityService)
            ),
        )
        container.register(
            ProjectService,
            lambda c: ProjectService(
                c.resolve(ProjectRepository), self._events, c.resolve(ActivityService)
            ),
        )
        container.register(
            TaskService,
            lambda c: TaskService(
                c.resolve(TaskRepository), c.resolve(ProjectService),
                self._events, c.resolve(ActivityService),
            ),
        )
        container.register(
            ScheduleService,
            lambda c: ScheduleService(
                c.resolve(EventRepository), c.resolve(TaskService),
                self._events, c.resolve(ActivityService),
            ),
        )
        container.register(
            NoteService,
            lambda c: NoteService(
                c.resolve(NoteRepository), self._events, c.resolve(ActivityService)
            ),
        )
        container.register(
            ResourceService,
            lambda c: ResourceService(
                c.resolve(ResourceRepository), self._events, c.resolve(ActivityService)
            ),
        )
        container.register(
            OperationService,
            lambda c: OperationService(
                c.resolve(OperationRepository), c.resolve(ProjectService),
                self._events, c.resolve(ActivityService),
            ),
        )
        container.register(
            SearchService,
            lambda c: SearchService(
                c.resolve(ProjectRepository), c.resolve(TaskRepository),
                c.resolve(NoteRepository), c.resolve(ResourceRepository),
            ),
        )
        container.register(
            NotificationService, lambda c: NotificationService(self._events)
        )
        container.register(
            ReminderService,
            lambda c: ReminderService(
                c.resolve(ScheduleService), c.resolve(TaskService),
                c.resolve(NotificationService), c.resolve(SettingsService),
            ),
        )
        container.register(
            SystemService,
            lambda c: SystemService(
                config.windows, config.paths, c.resolve(ResourceService),
                c.resolve(SettingsService), c.resolve(ActivityService),
            ),
        )
        container.register(
            BackupService,
            lambda c: BackupService(
                c.resolve(Database), config.paths, c.resolve(ActivityService)
            ),
        )
        container.register(
            ModelManager,
            lambda c: ModelManager(
                config.intelligence, config.paths.models_dir,
                c.resolve(ResourcePolicy), self._events,
            ),
        )
        container.register(
            IntelligenceService,
            lambda c: IntelligenceService(c.resolve(ModelManager), config.intelligence),
        )
        container.register(
            VoiceService,
            lambda c: VoiceService(config.voice, config.paths.models_dir, self._events),
        )

        # Settings must exist before the theme bridge reads them.
        container.resolve(SettingsService).ensure_defaults()
        self._apply_settings_to_runtime()
        self._events.subscribe(Event.SETTING_CHANGED, self._on_setting_changed)

    # Settings that mirror a runtime config field. The SQLite registry is the
    # user's persisted choice; the config dataclasses are what the services
    # actually read, and they are rebuilt from machine defaults on every launch.
    # Without this mapping, turning voice on in Settings would persist happily
    # and change nothing until someone edited settings.json by hand.
    _RUNTIME_SETTINGS: dict[str, tuple[str, str]] = {
        "voice.enabled": ("voice", "enabled"),
        "voice.wake_word_enabled": ("voice", "wake_word_enabled"),
        "voice.tts_enabled": ("voice", "tts_enabled"),
        "ai.enabled": ("intelligence", "enabled"),
        "ai.idle_unload_seconds": ("intelligence", "idle_unload_seconds"),
        "system.allow_app_launch": ("windows", "allow_application_launch"),
        "system.allow_app_close": ("windows", "allow_application_close"),
        "system.search_engine": ("windows", "default_search_engine"),
    }

    def _apply_settings_to_runtime(self) -> None:
        """Push every persisted preference into the live configuration."""
        assert self._config is not None
        settings = self._container.resolve(SettingsService)
        for key in self._RUNTIME_SETTINGS:
            try:
                self._apply_one_setting(key, settings.get(key))
            except Exception:
                _log.exception("Could not apply setting %s", key)

    def _apply_one_setting(self, key: str, value: Any) -> None:
        assert self._config is not None
        target = self._RUNTIME_SETTINGS.get(key)
        if target is None:
            return
        section, field_name = target
        setattr(getattr(self._config, section), field_name, value)

    def _on_setting_changed(self, message: EventMessage) -> None:
        """Keep the runtime honest when a preference changes mid-session."""
        key = str(message.payload.get("key", ""))
        if key not in self._RUNTIME_SETTINGS:
            return

        value = message.payload.get("value")
        self._apply_one_setting(key, value)
        container = self._container

        # Turning a subsystem off must also stop it, not merely forbid the next
        # start: a user switching voice off expects the microphone released now.
        if key == "voice.enabled" and not value and container.is_constructed(VoiceService):
            try:
                container.resolve(VoiceService).stop()
            except Exception:
                _log.exception("Could not stop voice after it was disabled")

        if key == "ai.enabled" and not value and container.is_constructed(ModelManager):
            try:
                container.resolve(IntelligenceService).release()
            except Exception:
                _log.exception("Could not release the model after it was disabled")

    def _build_pipeline(self) -> None:
        """Assemble the command pipeline and verify it covers the vocabulary."""
        container = self._container

        dispatcher = CommandDispatcher(container)
        dispatcher.register_all(
            build_handlers(
                tasks=container.resolve(TaskService),
                projects=container.resolve(ProjectService),
                schedule=container.resolve(ScheduleService),
                notes=container.resolve(NoteService),
                resources=container.resolve(ResourceService),
                operations=container.resolve(OperationService),
                search=container.resolve(SearchService),
                settings=container.resolve(SettingsService),
                system=container.resolve(SystemService),
            )
        )
        # Fails loudly now rather than mysteriously later.
        dispatcher.verify_coverage()

        composer = ResponseComposer(
            user_name=str(container.resolve(SettingsService).get("app.user_display_name"))
        )
        router = CommandRouter(
            resolver=DeterministicResolver(),
            validator=IntentValidator(),
            dispatcher=dispatcher,
            history=container.resolve(CommandHistoryRepository),
            events=self._events,
            intelligence=container.resolve(IntelligenceService),
            responder=composer,
            # The one place the two heavy subsystems meet. The router calls
            # this immediately before it escalates a sentence to the model;
            # composing it here is what lets the router stay ignorant of audio
            # and the voice service stay ignorant of commands.
            #
            # `is_constructed` first: escalating a *typed* command must not be
            # the thing that builds a voice service on a machine where voice
            # was never switched on.
            before_escalation=self._release_audio_for_inference,
        )
        container.register_instance(CommandDispatcher, dispatcher)
        container.register_instance(ResponseComposer, composer)
        container.register_instance(CommandRouter, router)

        # Voice is wired to the bridge in _build_bridges, not here: spoken and
        # typed input must share one pending-confirmation state, and that state
        # belongs to the bridge.

    def _build_bridges(self) -> None:
        assert self._config is not None and self._workers is not None
        container = self._container
        settings = container.resolve(SettingsService)

        theme = ThemeBridge(settings)
        theme.apply_hardware_defaults(self._is_low_end())

        self._bridges = {
            "App": AppBridge(
                settings,
                container.resolve(IntelligenceService),
                container.resolve(VoiceService),
                container.resolve(SystemService),
                container.resolve(ResourcePolicy),
                container.resolve(BackupService),
                self._config.paths,
                self._workers,
                self._events,
            ),
            "Nav": NavigationBridge(str(settings.get("ui.start_page"))),
            # Named ThemeCtl, not Theme: `Theme` is the QML design-token
            # singleton, and a context property of the same name would shadow
            # it everywhere in the UI.
            "ThemeCtl": theme,
            "Commands": CommandBridge(container.resolve(CommandRouter), self._workers),
            "Data": DataBridge(
                container.resolve(TaskService),
                container.resolve(ProjectService),
                container.resolve(ScheduleService),
                container.resolve(NoteService),
                container.resolve(ResourceService),
                container.resolve(OperationService),
                container.resolve(ActivityService),
                container.resolve(SearchService),
                self._events,
            ),
            "Notifications": NotificationBridge(
                container.resolve(NotificationService), self._events
            ),
        }

        commands = self._bridges["Commands"]

        # A command that asks to navigate drives the same bridge the sidebar
        # uses, so voice and clicks cannot disagree about the current page.
        commands.navigationRequested.connect(self._bridges["Nav"].navigate)

        # Transcripts enter through the bridge, so a spoken command and a typed
        # one share the same pending-confirmation slot — "delete the task"
        # spoken, then "yes" spoken, resolves correctly.
        voice = container.resolve(VoiceService)

        def handle_spoken(text: str) -> None:
            # Called on the audio capture thread; hop to the UI thread before
            # touching any QObject state.
            voice.note_stage(PipelineStage.PROCESSING)
            commands.post(lambda: commands.submitFromVoice(text))

        voice.set_sink(handle_spoken)

        # Speaking blocks until the phrase finishes, so it is queued rather
        # than run on the UI thread.
        def speak(message: str) -> None:
            assert self._workers is not None
            voice.note_stage(PipelineStage.RESPONDING)
            future = self._workers.submit_io(voice.speak, message)
            future.add_done_callback(
                lambda _: commands.post(lambda: voice.note_stage(PipelineStage.IDLE))
            )

        commands.spokenReplyRequested.connect(speak)

        # A finished command is what restores the audio path the model was
        # given. Connected to the bridge's own completion signal rather than
        # to the event bus, because it must run after the result has been
        # delivered, not while the pipeline is still unwinding.
        commands.resultReady.connect(lambda _: self._restore_audio_after_command())

    def _load_qml(self) -> None:
        assert self._config is not None and self._qt is not None

        self._engine = QQmlApplicationEngine()
        qml_root = self._config.paths.qml_root
        self._engine.addImportPath(str(qml_root))

        context = self._engine.rootContext()
        for name, bridge in self._bridges.items():
            context.setContextProperty(name, bridge)
        assets_root = self._config.paths.assets_root
        context.setContextProperty(
            "AssetsPath", QUrl.fromLocalFile(str(assets_root) + "/").toString()
        )
        # Fonts are already registered (see _register_fonts); QML resolves them
        # through Qt.fontFamilies() in the Theme singleton.

        main_qml = qml_root / "Main.qml"
        if not main_qml.exists():
            raise StartupError(
                "The application's interface files are missing.",
                detail=f"not found: {main_qml}",
            )

        self._engine.load(QUrl.fromLocalFile(str(main_qml)))
        if not self._engine.rootObjects():
            raise StartupError(
                "The application's interface couldn't be loaded.",
                detail="QML engine produced no root object; see the log for QML errors",
            )

    def _finish_startup(self) -> None:
        """Everything that can wait until after the window is on screen."""
        self._bridges["App"].set_ready(True)
        self._events.publish(Event.APP_READY, source="app")

        self._housekeeping = QTimer()
        self._housekeeping.setInterval(HOUSEKEEPING_INTERVAL_MS)
        self._housekeeping.timeout.connect(self._housekeeping_tick)
        self._housekeeping.start()

        # Deferred so it cannot delay first paint.
        QTimer.singleShot(2000, self._deferred_warmup)
        _log.info("Startup complete")

    def _deferred_warmup(self) -> None:
        """Background chores once the UI is interactive."""
        assert self._workers is not None
        container = self._container

        def prune() -> None:
            """Apply the retention window to both append-only tables.

            `command_history` had a `prune_before` that nothing ever called, so
            it grew for the life of the installation — one row per command,
            for ever. It is diagnostic data with the same retention meaning as
            the activity log, so it gets the same window rather than a second
            setting nobody would find.
            """
            try:
                retention = int(
                    container.resolve(SettingsService).get("data.activity_retention_days")
                )
            except Exception:
                _log.exception("Could not read the retention setting")
                return

            try:
                container.resolve(ActivityService).prune(retention)
            except Exception:
                _log.exception("Activity pruning failed")

            try:
                # The shared format, not a local copy: the comparison is a
                # string comparison against stored timestamps, so a format
                # that drifted would silently prune nothing.
                cutoff = (datetime.now() - timedelta(days=retention)).strftime(
                    TIMESTAMP_FORMAT
                )
                removed = container.resolve(CommandHistoryRepository).prune_before(cutoff)
                if removed:
                    _log.info("Pruned %d command history entries", removed)
            except Exception:
                _log.exception("Command history pruning failed")

        self._workers.submit_io(prune)
        self._workers.submit_io(self._auto_backup)

        # Anything already due is announced now rather than up to 30 seconds
        # later — a reminder for 09:00 seen at 09:00:20 is still a reminder.
        self._reminder_tick()

        # The SLM is deliberately *not* preloaded. It loads on the first
        # command the deterministic resolver cannot handle, and not before.

    def _auto_backup(self) -> None:
        """One snapshot per day, if the user left automatic backups on.

        Runs on a worker after first paint. The interval is checked against the
        newest existing backup rather than a stored timestamp, so the rule
        survives a settings reset and cannot double-fire after a crash.
        """
        container = self._container
        try:
            if not container.resolve(SettingsService).get("data.autobackup_enabled"):
                return
            backups = container.resolve(BackupService)
            newest = next(iter(backups.list_backups()), None)
            if newest is not None:
                age = datetime.now() - datetime.fromisoformat(newest["createdAt"])
                if age < timedelta(days=1):
                    return
            backups.create_backup(label="auto")
        except Exception:
            _log.exception("Automatic backup failed")

    def _housekeeping_tick(self) -> None:
        """Periodic, cheap, and tolerant of failure."""
        container = self._container

        self._reminder_tick()

        # Only poke the model layer if something actually built it.
        if container.is_constructed(ModelManager):
            try:
                container.resolve(IntelligenceService).tick()
            except Exception:
                _log.exception("Model housekeeping failed")

        try:
            policy = container.resolve(ResourcePolicy)
            previous = policy.mode
            current = policy.evaluate()
            if current is not previous:
                self._events.publish(
                    Event.RESOURCE_MODE_CHANGED, source="app", mode=current.value
                )
        except Exception:
            _log.exception("Resource evaluation failed")

    def _reminder_tick(self) -> None:
        """Announce anything now due.

        Reads the database, so it goes to the IO pool rather than running on
        the UI thread with the rest of the housekeeping tick. The notification
        service is thread-safe by way of the event bus, which marshals into the
        UI thread at the bridge.
        """
        assert self._workers is not None

        def announce() -> None:
            try:
                self._container.resolve(ReminderService).tick()
            except Exception:
                _log.exception("Reminder check failed")

        self._workers.submit_io(announce)

    # --- the memory boundary -------------------------------------------------

    def _release_audio_for_inference(self) -> None:
        """Hand the machine's memory to the model, off the audio path.

        Called on a worker thread by the router. Deliberately cheap and silent
        when voice was never used: `is_constructed` avoids building the very
        service we are about to ask to release itself.
        """
        if not self._container.is_constructed(VoiceService):
            return
        self._container.resolve(VoiceService).release_for_inference()

    def _restore_audio_after_command(self) -> None:
        """Put the microphone back, if the model is what took it away.

        Runs on the UI thread when a command finishes. It is a no-op unless
        this session actually tore the audio path down, so a typed command can
        never switch on a microphone the user did not start.
        """
        if not self._container.is_constructed(VoiceService):
            return
        voice = self._container.resolve(VoiceService)
        voice.note_stage(PipelineStage.IDLE)
        assert self._workers is not None
        # Restarting reopens a device and may reload the acoustic model, so it
        # goes to a worker rather than stalling the thread drawing the window.
        self._workers.submit_io(voice.resume_after_inference)

    # --- helpers -------------------------------------------------------------

    def _is_low_end(self) -> bool:
        snapshot = self._container.resolve(ResourceMonitor).sample()
        return snapshot.valid and snapshot.total_ram_mb <= LOW_END_RAM_MB

    def _report_fatal(self, message: str) -> None:
        """Tell the user why STC couldn't start, even with no window yet."""
        print(f"{__app_name__}: {message}", file=sys.stderr)
        try:
            from PySide6.QtWidgets import QApplication, QMessageBox

            app = QApplication.instance() or QApplication(self._argv)
            QMessageBox.critical(None, __app_name__, message)
            del app
        except Exception:
            pass  # console output above is the fallback

    # --- shutdown ------------------------------------------------------------

    def shutdown(self) -> None:
        """Release everything. Safe to call more than once."""
        if self._shutting_down:
            return
        self._shutting_down = True
        _log.info("Shutting down")

        self._events.publish(Event.APP_SHUTTING_DOWN, source="app")

        if self._housekeeping is not None:
            self._housekeeping.stop()

        # Tear the UI down first. QML bindings hold references to the bridges,
        # and they re-evaluate while the window is being destroyed — if the
        # bridges were released first, every binding would log a TypeError
        # against a null context property on the way out.
        if self._engine is not None:
            for root_object in self._engine.rootObjects():
                root_object.deleteLater()
            self._engine.clearComponentCache()
            self._engine = None
        self._bridges.clear()

        # Then: stop producers, then the pools they submit to, then the
        # database everything writes through.
        for service in (VoiceService, IntelligenceService):
            if self._container.is_constructed(service):
                try:
                    self._container.resolve(service).shutdown()
                except Exception:
                    _log.exception("Error shutting down %s", service.__name__)

        if self._workers is not None:
            self._workers.shutdown(wait=True)

        if self._container.is_constructed(Database):
            database = self._container.resolve(Database)
            database.checkpoint()
            database.shutdown()

        self._events.clear()
        _log.info("Shutdown complete")
