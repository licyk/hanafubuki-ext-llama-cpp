"""Run an extension entry point under the Kardia host transport in a test."""

import json
import subprocess
from collections.abc import Callable
from typing import Any

from pykardia.hmr import GuestCommand, GuestProcess, ProcessGuest, Spawner
from pykardia.hmr.guest import CallControl, Export, GuestHost


class StartedChild(Spawner):
    def __init__(self, child: subprocess.Popen[bytes]) -> None:
        self.child = child

    def spawn(self, command: GuestCommand) -> GuestProcess:
        return GuestProcess.from_child(self.child)


class ExtensionGuest(GuestHost):
    def __init__(self, child: subprocess.Popen[bytes], answer: Callable) -> None:
        super().__init__(None, None)
        self.answer = answer
        self.child = child
        self.instance = ProcessGuest(GuestCommand(""), StartedChild(child), timeout=15).instantiate(
            self
        )
        try:
            meta = json.loads(self.instance.call(Export.META, b"", CallControl()))
            assert meta["plugin"]["provide"] == ["extension"]
            self.instance.call(
                Export.APPLY, b'{"config":{},"imports":{"hanafubuki.host":{}}}', CallControl()
            )
        except BaseException:
            self.instance.close()
            raise

    def provide(self, key: str, value: Any) -> None:
        assert key == "extension"

    async def invoke_async(self, key: str, method: str, args: Any) -> Any:
        assert key == "hanafubuki.host"
        return self.answer(method, args)

    def call(self, method: str, params: Any = None) -> dict[str, Any]:
        payload = {"key": "extension", "method": method, "args": params or {}}
        return json.loads(
            self.instance.call(Export.CALL, json.dumps(payload).encode(), CallControl())
        )

    def close(self) -> None:
        try:
            self.instance.call(Export.DISPOSE, b"", CallControl())
            self.child.wait(timeout=5)
        finally:
            self.instance.close()
