"""GGUF inventory for directory routing and management."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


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
    for path in sorted(models.rglob("*.gguf")) if models.is_dir() else []:
        try:
            stat = path.stat()
        except OSError:
            continue
        if path.is_file():
            found.append(Model(path.relative_to(models).as_posix(), stat.st_size, stat.st_mtime))
    return found
