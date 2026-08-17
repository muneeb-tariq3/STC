"""STC exception hierarchy.

Every error raised deliberately by STC derives from :class:`StcError` so the
application shell can distinguish expected failures (show a message) from
programming defects (log a traceback).

`user_message` is the only text that may ever be shown in the UI. Internal
detail belongs in `detail`, which goes to the log and nowhere else.
"""

from __future__ import annotations


class StcError(Exception):
    """Base class for all deliberate STC failures."""

    code = "STC_ERROR"
    default_message = "Something went wrong."

    def __init__(self, user_message: str | None = None, *, detail: str | None = None):
        self.user_message = user_message or self.default_message
        self.detail = detail
        super().__init__(self.user_message if detail is None else f"{self.user_message} ({detail})")


# --- configuration / startup -------------------------------------------------

class ConfigError(StcError):
    code = "CONFIG_ERROR"
    default_message = "Configuration could not be loaded."


class StartupError(StcError):
    code = "STARTUP_ERROR"
    default_message = "Titan Controls failed to start."


# --- persistence -------------------------------------------------------------

class DatabaseError(StcError):
    code = "DATABASE_ERROR"
    default_message = "A database operation failed."


class MigrationError(DatabaseError):
    code = "MIGRATION_ERROR"
    default_message = "The database could not be upgraded."


class NotFoundError(StcError):
    code = "NOT_FOUND"
    default_message = "That item no longer exists."


# --- domain / validation -----------------------------------------------------

class ValidationError(StcError):
    code = "VALIDATION_ERROR"
    default_message = "That input isn't valid."

    def __init__(
        self,
        user_message: str | None = None,
        *,
        field: str | None = None,
        detail: str | None = None,
    ):
        self.field = field
        super().__init__(user_message, detail=detail)


# --- command pipeline --------------------------------------------------------

class CommandError(StcError):
    code = "COMMAND_ERROR"
    default_message = "That command could not be completed."


class UnknownCommandError(CommandError):
    code = "UNKNOWN_COMMAND"
    default_message = "I didn't understand that."


class UnsafeCommandError(CommandError):
    """Raised when a request resolves to an action outside the closed vocabulary,
    or to a target the safety policy forbids. Never downgrade this to a warning."""

    code = "UNSAFE_COMMAND"
    default_message = "I can't do that."


class MissingEntityError(CommandError):
    """A recognised intent lacked a required entity; the UI should ask for it."""

    code = "MISSING_ENTITY"
    default_message = "I need a bit more detail."

    def __init__(self, missing: list[str], user_message: str | None = None):
        self.missing = missing
        super().__init__(user_message, detail=f"missing={','.join(missing)}")


# --- integrations ------------------------------------------------------------

class IntelligenceError(StcError):
    code = "AI_ERROR"
    default_message = "The local assistant isn't available right now."


class ModelUnavailableError(IntelligenceError):
    code = "MODEL_UNAVAILABLE"
    default_message = "The local model isn't installed yet."


class VoiceError(StcError):
    code = "VOICE_ERROR"
    default_message = "Voice input isn't available right now."


class WindowsIntegrationError(StcError):
    code = "WINDOWS_ERROR"
    default_message = "That system action couldn't be completed."


class ResourceExhaustedError(StcError):
    code = "RESOURCE_EXHAUSTED"
    default_message = "Not enough memory to do that right now."
