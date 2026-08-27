"""Adaptive resource management.

STC targets machines with 8 GB of RAM and no dedicated GPU, where the
application itself is negligible (10-20 MB) and the local model is the entire
cost. This package measures the machine and decides what the model layer is
allowed to do.

Named `runtime` rather than `resources` to keep it distinct from the user's
*Resources* feature — the folders, files and apps they register.
"""

from stc.runtime.arbiter import (
    ASSISTANT,
    CHATBOT,
    ArbiterDecision,
    DualModelCapability,
    ModelArbiter,
)
from stc.runtime.hardware import GpuInfo, detect_gpu
from stc.runtime.jobs import BackgroundJobRegistry, Job, JobState
from stc.runtime.lifecycle_log import LifecycleLog
from stc.runtime.monitor import ResourceMonitor, ResourceSnapshot
from stc.runtime.policy import ResourceMode, ResourcePolicy
from stc.runtime.resource_manager import MemoryLevel, ResourceManager

__all__ = [
    "ASSISTANT",
    "CHATBOT",
    "ArbiterDecision",
    "BackgroundJobRegistry",
    "DualModelCapability",
    "GpuInfo",

    "Job",
    "JobState",
    "LifecycleLog",
    "MemoryLevel",
    "ModelArbiter",
    "ResourceManager",
    "ResourceMode",
    "ResourceMonitor",
    "ResourcePolicy",
    "ResourceSnapshot",
    "detect_gpu",
]
