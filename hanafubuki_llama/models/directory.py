"""GGUF inventory for directory routing and management."""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath


@dataclass(frozen=True)
class Model:
    """A model file in the models folder."""

    name: str
    size: int
    modified: float


def list_models(models: Path) -> list[Model]:
    """The GGUF files in the models folder and its subfolders.

    Args:
        models: The instance's ``models`` directory.

    Returns:
        The models by name; none when the folder does not exist.
    """
    found = []
    for path in sorted(models.rglob("*")) if models.is_dir() else []:
        if path.suffix.lower() != ".gguf":
            continue
        try:
            stat = model_path(models, path.relative_to(models).as_posix()).stat()
        except (OSError, ValueError):
            continue
        found.append(Model(path.relative_to(models).as_posix(), stat.st_size, stat.st_mtime))
    return found


def model_path(models: Path, name: str) -> Path:
    """Only address a regular GGUF through an unlinked, component-relative path."""
    parts = name.split("/")
    if (
        PureWindowsPath(name).anchor
        or "\\" in name
        or ":" in name
        or any(part in ("", ".", "..") for part in parts)
        or Path(name).suffix.lower() != ".gguf"
    ):
        raise ValueError("Expected a relative GGUF path")
    root = models.resolve(strict=True)
    path = root
    for part in parts:
        path = path / part
        if path.is_symlink() or (
            os.name == "nt" and path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ValueError("Cannot delete linked models")
    if not path.resolve(strict=True).is_relative_to(root) or not path.is_file():
        raise ValueError("Expected a regular model inside the models directory")
    return path
