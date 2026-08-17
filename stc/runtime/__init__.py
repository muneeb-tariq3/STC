"""Adaptive resource management.

STC targets machines with 8 GB of RAM and no dedicated GPU, where the
application itself is negligible (10-20 MB) and the local model is the entire
cost. This package measures the machine and decides what the model layer is
allowed to do.

Named `runtime` rather than `resources` to keep it distinct from the user's
*Resources* feature — the folders, files and apps they register.
"""

from stc.runtime.monitor import ResourceMonitor, ResourceSnapshot
from stc.runtime.policy import ResourceMode, ResourcePolicy

__all__ = ["ResourceMode", "ResourceMonitor", "ResourcePolicy", "ResourceSnapshot"]
