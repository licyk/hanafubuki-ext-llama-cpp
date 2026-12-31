"""Start the v2 loopback provider via the released SDK."""

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hanafubuki_sdk import HostClient  # noqa: E402
from protocol.transport import ProviderApp  # noqa: E402

if __name__ == "__main__":
    ProviderApp(HostClient.from_env()).run()
