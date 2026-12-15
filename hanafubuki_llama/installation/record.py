"""What an instance holds: the record the install script writes in ``core``, and its models."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

RECORD = ".hanafubuki-llama.json"
STAGING = ".staging"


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
