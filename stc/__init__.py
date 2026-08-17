"""Smart Titan Controls (STC).

A native Windows desktop assistant built on PySide6 + Qt Quick/QML with a pure
Python application core. Everything runs locally: SQLite persistence, offline
speech recognition, and a local Qwen3-4B small language model.

Layering (dependencies point downward only):

    QML UI
      -> stc.bridge          (PySide6 QObject controllers exposed to QML)
      -> stc.services        (business logic, orchestration)
      -> stc.repositories    (typed data access)
      -> stc.db              (SQLite connection + migrations)

    stc.commands       sits beside services; it routes user intent into services.
    stc.intelligence   local SLM; produces intents only, never executes.
    stc.voice          audio in/out; produces text only.
    stc.winint         Windows integration; invoked only by services.
    stc.core           cross-cutting primitives depended on by every layer.
"""

__version__ = "0.1.0"
__app_name__ = "Smart Titan Controls"
__app_id__ = "SmartTitanControls"

__all__ = ["__version__", "__app_name__", "__app_id__"]
