"""Start the extension as an API 2 Kardia guest."""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hanafubuki_extension import run_guest  # noqa: E402
from protocol.backend import Backend  # noqa: E402

if __name__ == "__main__":
    run_guest(Backend())
