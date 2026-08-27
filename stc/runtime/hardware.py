"""Hardware capability detection.

Two questions are asked here and nowhere else:

* what does this machine actually have — cores, memory, a display adapter with
  its own memory?
* can the model runtime *use* the adapter, or is it a device STC can see and
  not address?

The second question is the one that matters and the one most easily got wrong.
An Intel HD 520 is a GPU by every reasonable definition and is worth nothing to
a quantised llama.cpp build: the shipped runtime is compiled CPU-only, so a
policy that reads "a GPU is present" as "work can be offloaded" would approve a
second resident model on the baseline machine and then run both on the same two
cores. So `GpuInfo.suitable` is the conjunction of *present with enough of its
own memory* and *the installed runtime reports offload support* — and on a
default STC install the second half is false, which is the correct answer.

Detection is stdlib only. The adapter enumeration reads the display-class key
in the registry, which is where Windows records every installed adapter and its
dedicated memory; there is no shell command, no WMI dependency and no network.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from functools import lru_cache

from stc.core.logging_setup import get_logger

_log = get_logger("runtime.hardware")

DISPLAY_CLASS_GUID = "{4d36e968-e325-11ce-bfc1-08002be10318}"
"""The Windows device-class key under which every display adapter appears."""

_ADAPTER_KEY = rf"SYSTEM\CurrentControlSet\Control\Class\{DISPLAY_CLASS_GUID}"

MIN_USEFUL_VRAM_MB = 4096
"""Dedicated video memory below which offloading is not worth the complexity.

A quantised 1.5B model is ~1.1 GB of weights and its KV cache and compute
buffers land on the same device; anything under 4 GB means partial offload,
which is slower than staying on the CPU once the transfer cost is counted."""


@dataclass(frozen=True, slots=True)
class GpuInfo:
    """What was found, and whether the model runtime can address it."""

    present: bool
    name: str
    vram_mb: int
    offload_supported: bool
    """Whether the *installed* llama.cpp build was compiled with GPU support.
    False on a stock STC install, which ships the CPU wheel."""

    detail: str = ""

    @property
    def suitable(self) -> bool:
        """True only when a model could genuinely be placed on this device."""
        return (
            self.present
            and self.vram_mb >= MIN_USEFUL_VRAM_MB
            and self.offload_supported
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "present": self.present,
            "vramMb": self.vram_mb,
            "offloadSupported": self.offload_supported,
            "suitable": self.suitable,
            # The adapter name is hardware, not a model name — it is safe to
            # show, and it is what makes a refusal explicable.
            "name": self.name,
            "detail": self.detail,
        }


def _read_adapters() -> list[tuple[str, int]]:
    """(description, dedicated VRAM in MB) for every installed display adapter."""
    if sys.platform != "win32":
        return []

    import winreg

    adapters: list[tuple[str, int]] = []
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _ADAPTER_KEY)
    except OSError:
        return []

    with root:
        index = 0
        while True:
            try:
                sub_name = winreg.EnumKey(root, index)
            except OSError:
                break
            index += 1
            # Only the numbered instance keys hold adapters; siblings like
            # "Properties" and "Configuration" are not devices.
            if not sub_name.isdigit():
                continue
            try:
                with winreg.OpenKey(root, sub_name) as device:
                    description = _string_value(winreg, device, "DriverDesc")
                    vram = _vram_mb(winreg, device)
            except OSError:
                continue
            if description:
                adapters.append((description, vram))
    return adapters


def _string_value(winreg, key, name: str) -> str:
    try:
        value, _ = winreg.QueryValueEx(key, name)
    except OSError:
        return ""
    return str(value)


def _vram_mb(winreg, key) -> int:
    """Dedicated video memory, from whichever of the two values exists.

    Modern drivers write a REG_QWORD in bytes; older ones write four
    little-endian bytes. Neither is guaranteed present, and an adapter that
    reports nothing is treated as reporting zero rather than as unlimited.
    """
    try:
        value, _ = winreg.QueryValueEx(key, "HardwareInformation.qwMemorySize")
        return int(value) // (1024 * 1024)
    except (OSError, TypeError, ValueError):
        pass
    try:
        raw, _ = winreg.QueryValueEx(key, "HardwareInformation.MemorySize")
    except OSError:
        return 0
    if isinstance(raw, int):
        return raw // (1024 * 1024)
    if isinstance(raw, bytes) and raw:
        return int.from_bytes(raw, "little") // (1024 * 1024)
    return 0


def _offload_supported() -> bool:
    """Whether the installed llama.cpp build can place layers on a GPU.

    Asked of the library rather than assumed from the hardware, because this
    is the half of the question STC actually controls. The import is deferred
    and every failure means "no": a machine without the AI extra installed has
    no offload, and saying so costs nothing.
    """
    try:
        import llama_cpp
    except Exception:
        return False
    probe = getattr(llama_cpp, "llama_supports_gpu_offload", None)
    if probe is None:
        return False
    try:
        return bool(probe())
    except Exception:  # pragma: no cover - defensive
        _log.debug("llama_supports_gpu_offload raised", exc_info=True)
        return False


@lru_cache(maxsize=1)
def detect_gpu() -> GpuInfo:
    """Describe the best display adapter on this machine.

    Cached: the answer cannot change while the process runs, and the registry
    walk is not free. `detect_gpu.cache_clear()` exists for tests.
    """
    adapters = _read_adapters()
    offload = _offload_supported()

    if not adapters:
        return GpuInfo(
            present=False, name="", vram_mb=0, offload_supported=offload,
            detail="no display adapter reported" if sys.platform == "win32"
                   else f"adapter detection is Windows-only ({sys.platform})",
        )

    name, vram = max(adapters, key=lambda entry: entry[1])
    info = GpuInfo(
        present=True, name=name, vram_mb=vram, offload_supported=offload,
        detail="" if offload else "the installed model runtime is CPU-only",
    )
    _log.info(
        "GPU: %s, %d MB dedicated, offload %s -> %s",
        name, vram, "available" if offload else "unavailable",
        "suitable" if info.suitable else "not suitable for a second model",
    )
    return info
