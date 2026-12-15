"""A failed replacement must also keep the previous installation record."""

from pathlib import Path

import pytest

from hanafubuki_llama.installation.build import _swap
from hanafubuki_llama.installation.record import STAGING, read_record, write_record
from hanafubuki_llama.installation.transfer import InstallError


@pytest.mark.parametrize("failure", ["old", "new", "record"])
def test_failed_swap_restores_every_file(tmp_path, monkeypatch, failure):
    core = tmp_path / "core"
    build = core / STAGING / "build"
    build.mkdir(parents=True)
    for name in ["server", "library", "index"]:
        (core / name).write_text("old")
        (build / name).write_text("new")
    write_record(core, {"tag": "b1"})
    previous = build.parent / "previous"
    rename = Path.rename
    count = 0

    def move(item, to):
        nonlocal count
        if (failure == "old" and item.parent == core) or (
            failure == "new" and item.parent == build
        ):
            count += 1
            if count == 2:
                raise OSError("locked file")
        return rename(item, to)

    monkeypatch.setattr(Path, "rename", move)
    if failure == "record":

        def reject_write(*_args):
            raise OSError("disk full")

        monkeypatch.setattr("os.replace", reject_write)
    with pytest.raises(InstallError):
        _swap(core, build, previous, {"tag": "b2"})
    assert read_record(core) == {"tag": "b1"}
    assert all((core / name).read_text() == "old" for name in ("server", "library", "index"))
