"""Titan's page: the persona switch and the code-capability gate.

Drives the real shell -- `ui/Main.qml`, the real Loader, the real bridges --
so the persona-switch assertions are about what a user would click. The
code-gate assertions read the bridge's own result envelope rather than
walking rendered `Repeater` delegates: PySide6 does not expose Repeater-
instantiated items through `QObject.children()` in this environment -- even
the transcript's plain, pre-existing message bubble is unreachable this way,
regardless of what produced it -- so `findChild` cannot verify a rendered
chat message at all. `_messageSegments`'s own parsing is exercised directly
through `invokeMethod` instead, and the two together -- correct parsing, plus
a correct envelope from the bridge -- are what the transcript delegate binds
to `code:`, `language:` and `instruction:` with no logic of its own in between.
"""

from __future__ import annotations

import time

from PySide6.QtCore import Q_ARG, Q_RETURN_ARG, Qt

from stc.intelligence.runtime import GenerationResult


def _segments(page, text: str):
    result = page.metaObject().invokeMethod(
        page, "_messageSegments", Qt.DirectConnection,
        Q_RETURN_ARG("QVariant"), Q_ARG("QVariant", text),
    )
    return result.toVariant() if hasattr(result, "toVariant") else result


def _reply_with(shell, text: str, *, message: str, timeout: float = 5.0):
    """Queue a canned model reply, send a message that reaches the model, and
    wait for the bridge to report it complete.

    `message` opens with a question phrase (`_is_question` in `ChatService`),
    which routes straight to conversation rather than to the deterministic
    NLP pipeline -- the only path that reaches the stub runtime at all.
    """
    shell.chat_runtime.generate = lambda request: GenerationResult(
        text=text, tokens_generated=8
    )
    page = shell.page
    before = page.property("request")
    page.setProperty("draft", message)
    shell.call("send")

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        shell.pump(0.05)
        if page.property("request") != before and page.property("busy") is False:
            return shell.chat.jobState()["result"]
    raise AssertionError(
        f"Titan never answered (request={page.property('request')!r}, "
        f"busy={page.property('busy')!r})"
    )


# --- the persona switch ------------------------------------------------------


def test_titan_opens_on_titan_fast(shell):
    page = shell.open("chatbot")  # noqa: F841 -- kept alive; a discarded Loader item is freed
    switch = shell.find("personaSwitch")
    assert switch is not None, "the persona switch is not on the page"
    assert switch.property("value") == "fast"

    options = switch.property("options")
    options = options.toVariant() if hasattr(options, "toVariant") else options
    assert [o["value"] for o in options] == ["fast", "ultra"]
    assert [o["label"] for o in options] == ["Titan Fast", "Titan Ultra"]


def test_switching_to_ultra_updates_the_switch(shell):
    page = shell.open("chatbot")  # noqa: F841 -- kept alive; a discarded Loader item is freed
    assert shell.chat.setPersona("ultra") is True
    shell.pump(0.1)

    assert shell.chat.status()["persona"] == "ultra"
    switch = shell.find("personaSwitch")
    assert switch.property("value") == "ultra"


def test_the_switch_is_disabled_while_titan_is_answering(shell):
    page = shell.open("chatbot")
    page.setProperty("busy", True)
    shell.pump(0.05)
    assert shell.find("personaSwitch").property("enabled") is False
    page.setProperty("busy", False)


# --- segment parsing (the transcript delegate's data source) ----------------


def test_plain_prose_is_one_text_segment(shell):
    page = shell.open("chatbot")
    segments = _segments(page, "Break it into three smaller tasks.")
    assert segments == [{"type": "text", "content": "Break it into three smaller tasks."}]


def test_a_fenced_block_splits_into_text_and_code_segments(shell):
    page = shell.open("chatbot")
    segments = _segments(
        page, "Here you go:\n```python\ndef add(a, b):\n    return a + b\n```\nThat's it."
    )
    kinds = [s["type"] for s in segments]
    assert kinds == ["text", "code", "text"]
    assert segments[1]["language"] == "python"
    assert "def add(a, b):" in segments[1]["content"]
    assert "```" not in segments[1]["content"]


# --- the code-capability gate, through the real bridge -----------------------


def test_titan_fast_declines_code_without_showing_a_fence(shell):
    page = shell.open("chatbot")  # noqa: F841 -- kept alive; a discarded Loader item is freed
    assert shell.find("personaSwitch").property("value") == "fast"

    result = _reply_with(
        shell, "```python\nprint('hello')\n```",
        message="write me a script that prints hello",
    )

    assert result["source"] == "capability_denied"
    assert "```" not in result["text"]


def test_titan_ultra_may_answer_with_code(shell):
    page = shell.open("chatbot")  # noqa: F841 -- kept alive; a discarded Loader item is freed
    shell.chat.setPersona("ultra")
    shell.pump(0.1)
    # The fixture only pre-installs Titan Fast's weights; Ultra's descriptor
    # needs its own placeholder file before `is_installed()` will admit it.
    weights = shell.chat_model.weights_path()
    weights.parent.mkdir(parents=True, exist_ok=True)
    weights.write_bytes(b"not really a model")

    result = _reply_with(
        shell,
        "Here you go:\n```python\ndef add(a, b):\n    return a + b\n```\nThat's it.",
        message="write a function that adds two numbers",
    )

    assert result["source"] == "model"
    assert "def add(a, b):" in result["text"]
