"""What an instance holds: the record the install script writes in ``core``, and its models."""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from hanafubuki_extension.protocol import ConfigShape

RECORD = ".hanafubuki-llama.json"
STAGING = ".staging"
RECORD_FIELDS = (
    "tag",
    "variant",
    "asset",
    "url",
    "sha256",
    "runtime",
    "runtimeSha256",
    "installedAt",
    "reason",
    "os",
    "arch",
    "serverHelp",
)
# What the host's config.normalize keeps: every recorded field, nothing else.
RECORD_SHAPE: ConfigShape = {
    "kind": "object",
    "fields": [{"name": name, "shape": {"kind": "opaque"}} for name in RECORD_FIELDS],
}


def server_path(core: Path, system: str) -> Path:
    return core / ("llama-server.exe" if system == "windows" else "llama-server")


def read_record(core: Path) -> dict[str, Any] | None:
    """The installed build, as the install script recorded it.

    Args:
        core: The instance's ``core`` directory.

    Returns:
        The record (``tag``, ``variant``, ``asset``, ...), or ``None`` when
        there is none or it does not read.
    """
    try:
        value = json.loads((core / RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def write_record(core: Path, record: dict[str, Any]) -> None:
    """Writes the record beside its old self, then moves it into place.

    Args:
        core: The instance's ``core`` directory.
        record: What to record.
    """
    target = core / RECORD
    partial = target.with_name(target.name + ".partial")
    try:
        partial.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        os.replace(partial, target)
    finally:
        partial.unlink(missing_ok=True)


def normalize_record(
    record: dict[str, Any], normalize: Callable[[dict[str, Any]], Any]
) -> tuple[dict[str, Any], bool]:
    """The record with unknown or incompatible fields removed by the host.

    Args:
        record: The record as it reads.
        normalize: The host's ``config.normalize`` call with ``RECORD_SHAPE``.

    Returns:
        The cleaned record and whether cleaning removed anything. A host that
        cannot clean (an older one, or a failed call) leaves it as it read.
    """
    try:
        result = normalize(record)
    except Exception:
        return record, False
    value = result.get("value") if isinstance(result, dict) else None
    if not isinstance(value, dict):
        return record, False
    return value, bool(result.get("changes"))
