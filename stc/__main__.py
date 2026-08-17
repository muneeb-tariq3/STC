"""Console entry point: ``python -m stc``."""

from __future__ import annotations

import sys


def main() -> int:
    from stc.app import Application

    return Application(sys.argv).run()


if __name__ == "__main__":
    raise SystemExit(main())
