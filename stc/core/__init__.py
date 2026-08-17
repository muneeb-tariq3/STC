"""Cross-cutting primitives.

`stc.core` is the only package every other layer may import. It must never
import from services, repositories, bridge, or any integration package —
doing so would create a dependency cycle.
"""
