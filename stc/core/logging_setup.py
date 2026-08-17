"""Structured logging configuration.

One rotating file per run target (`logs/stc.log`) plus optional console output.
Records carry timestamp, level, logger name and location; exceptions always
carry their traceback. Qt's own messages are redirected into the same stream so
QML warnings are not lost.
"""

from __future__ import annotations

import logging
import logging.handlers
import sys
from pathlib import Path

from stc.core.config import AppConfig

_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)-28s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

_configured = False


def configure_logging(config: AppConfig) -> logging.Logger:
    """Install handlers on the root logger. Idempotent."""
    global _configured

    root = logging.getLogger()
    if _configured:
        return logging.getLogger("stc")

    root.setLevel(getattr(logging, config.logging.level.upper(), logging.INFO))
    for handler in list(root.handlers):
        root.removeHandler(handler)

    formatter = logging.Formatter(_FORMAT, datefmt=_DATE_FORMAT)

    if config.logging.console:
        console = logging.StreamHandler(sys.stderr)
        console.setFormatter(formatter)
        root.addHandler(console)

    if config.logging.file and config.paths is not None:
        log_file: Path = config.paths.logs_dir / "stc.log"
        file_handler = logging.handlers.RotatingFileHandler(
            log_file,
            maxBytes=config.logging.max_bytes,
            backupCount=config.logging.backup_count,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)

    _configured = True
    logger = logging.getLogger("stc")
    logger.info("Logging initialised (level=%s)", config.logging.level)
    return logger


def install_qt_message_handler() -> None:
    """Route Qt/QML diagnostics into the Python log.

    Without this, QML binding errors are printed to a console that a windowed
    build does not have.
    """
    from PySide6.QtCore import QtMsgType, qInstallMessageHandler

    qt_logger = logging.getLogger("stc.qt")
    level_for = {
        QtMsgType.QtDebugMsg: logging.DEBUG,
        QtMsgType.QtInfoMsg: logging.INFO,
        QtMsgType.QtWarningMsg: logging.WARNING,
        QtMsgType.QtCriticalMsg: logging.ERROR,
        QtMsgType.QtFatalMsg: logging.CRITICAL,
    }

    def handler(mode, context, message: str) -> None:
        location = ""
        if context is not None and context.file:
            location = f" [{context.file}:{context.line}]"
        qt_logger.log(level_for.get(mode, logging.INFO), "%s%s", message, location)

    qInstallMessageHandler(handler)


def get_logger(name: str) -> logging.Logger:
    """Return a namespaced child logger (``stc.<name>``)."""
    return logging.getLogger(f"stc.{name}" if not name.startswith("stc") else name)
