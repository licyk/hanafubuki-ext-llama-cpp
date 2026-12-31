"""Run the existing installer while a supervised pipe is held by the backend."""

from __future__ import annotations

import os
import runpy
import sys
from threading import Thread


def parent_ended() -> None:
    # The backend holds stdin open while it is alive; EOF means shutdown/crash.
    os.read(sys.stdin.fileno(), 1)
    os._exit(1)


if __name__ == "__main__":
    Thread(target=parent_ended, daemon=True).start()
    target = sys.argv[1]
    sys.argv = sys.argv[1:]
    try:
        runpy.run_path(target, run_name="__main__")
    except SystemExit as exc:
        status = exc.code if isinstance(exc.code, int) else 0 if exc.code is None else 1
    except Exception:
        status = 1
    else:
        status = 0
    # Avoid buffered-stdin daemon thread finalization on Windows.
    os._exit(status)
