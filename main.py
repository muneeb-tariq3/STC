"""Smart Titan Controls — application entry point.

Run with::

    python main.py

The heavy imports live in :mod:`stc.app`, not here, so a packaging tool or a
launcher script can import this module cheaply.
"""

from __future__ import annotations

import sys


def main() -> int:
    from stc.app import Application

    return Application(sys.argv).run()


if __name__ == "__main__":
    raise SystemExit(main())
