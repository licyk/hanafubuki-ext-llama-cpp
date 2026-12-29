"""Per-request host data. Keep the live device snapshot in the backend."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from hanafubuki_extension import INVALID_PARAMS, Host, RpcError

from hanafubuki_llama.builds.device import Device
from hanafubuki_llama.installation.record import (
    RECORD_SHAPE,
    normalize_record,
    read_record,
    write_record,
)
from hanafubuki_llama.releases import host_platform
from hanafubuki_llama.releases.source import Source

TYPE = "io.github.licyk.llama-cpp:server"


@lru_cache(maxsize=2)
def strings(zh: bool) -> dict[str, Any]:
    file = "zh.json" if zh else "en.json"
    return json.loads((Path(__file__).resolve().parents[2] / "locales" / file).read_text("utf-8"))


@dataclass(frozen=True)
class Context:
    host: Host
    source: Source
    device: Device
    system: str
    arch: str
    labels: dict[str, Any]

    @classmethod
    def read(cls, host: Host, source: Source, device: Device) -> Context:
        locale = host.call("host.info").get("locale", "en")
        return cls(host, source, device, *host_platform(), strings(locale.startswith("zh")))

    def instance(self, key: str) -> dict[str, Any]:
        for instance in self.host.call("instances.ofType", {"type": TYPE}).get("instances", []):
            if instance.get("type") == TYPE and instance.get("id") == key:
                return instance
        raise RpcError(INVALID_PARAMS, f"No llama.cpp instance {key}")

    def values(self, instance_id: str) -> dict[str, Any]:
        return dict(self.host.instance_configuration(instance_id).get("values", {}))


def component(instance: dict[str, Any], key: str) -> Path:
    entry = instance.get("components", {}).get(key)
    if not entry or not entry.get("path"):
        raise RpcError(INVALID_PARAMS, f"Missing {key} component")
    return Path(entry["path"])


def clean_record(host: Host, core: Path) -> dict[str, Any]:
    """The installed build, with fields this version does not know removed.

    The host cleans it (``config.normalize``) and, when cleaning changed the
    record, it is written back so the instance holds the current format.

    Args:
        host: The host API.
        core: The instance's ``core`` directory.

    Returns:
        The record, or an empty mapping when there is none.
    """
    record = read_record(core)
    if record is None:
        return {}
    cleaned, changed = normalize_record(
        record,
        lambda value: host.config_normalize({"value": value, "shape": RECORD_SHAPE}),
    )
    if changed:
        write_record(core, cleaned)
    return cleaned


def pin(values: dict[str, Any]) -> str:
    value = str(values.get("version") or "")
    return "" if value == "latest" else value
