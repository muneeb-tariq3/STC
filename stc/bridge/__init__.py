"""The QML boundary.

Bridge objects are `QObject`s exposed to QML as context properties. They are
the *only* place in STC that imports Qt outside the UI itself, and the only
place QML can reach.

What a bridge may do:

* expose service data as properties, signals and `Slot`s;
* convert domain objects to plain dicts/lists QML understands;
* move slow work onto a worker thread and marshal the answer back;
* subscribe to the event bus and re-emit as Qt signals.

What a bridge may never do:

* contain business rules — those belong in a service;
* run SQL — that belongs in a repository;
* block the UI thread.

Thread rule: every event-bus callback may arrive on a worker thread, so bridges
hand results back through `QMetaObject.invokeMethod(..., QueuedConnection)` (see
`base.BridgeObject.post`) before touching any Qt property. Emitting a signal
from a worker thread directly is the one mistake that produces the crashes
nobody can reproduce.
"""

from stc.bridge.app_bridge import AppBridge
from stc.bridge.base import BridgeObject
from stc.bridge.chat_bridge import ChatBridge
from stc.bridge.command_bridge import CommandBridge
from stc.bridge.data_bridge import DataBridge
from stc.bridge.navigation_bridge import NavigationBridge
from stc.bridge.notification_bridge import NotificationBridge
from stc.bridge.research_bridge import ResearchBridge
from stc.bridge.theme_bridge import ThemeBridge

__all__ = [
    "AppBridge",
    "BridgeObject",
    "ChatBridge",
    "CommandBridge",
    "DataBridge",
    "NavigationBridge",
    "NotificationBridge",
    "ResearchBridge",
    "ThemeBridge",
]
