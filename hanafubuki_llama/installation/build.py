"""Prepare a complete server before replacing a running installation's files."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import time
from pathlib import Path

from sd_webui_all_in_one.archive_manager import extract_archive

from hanafubuki_llama.releases import Selection, digest, host_platform

from .record import RECORD, STAGING, read_record, server_path, write_record
from .transfer import InstallError, download_asset, say


def install_build(args: argparse.Namespace, core: Path, selection: Selection) -> None:
    """Puts the requested build in ``core`` unless it is there already.

    Args:
        args: The parsed arguments.
        core: The instance's ``core`` directory.

    Raises:
        InstallError: The release, a download or the archive failed.
    """
    os_name, arch = host_platform()
    server = server_path(core, os_name)
    record = read_record(core) or {}
    if (
        not args.force
        and record.get("tag") == selection.tag
        and record.get("variant") == selection.variant
        and server.is_file()
    ):
        say(f"llama.cpp {selection.tag} ({selection.variant}) is installed already")
        return
    say(f"Installing llama.cpp {selection.tag} ({selection.variant}, {os_name}-{arch})")
    staging = core / STAGING
    _clear_staging(staging)
    downloads = staging / "downloads"
    archive = download_asset(selection.asset, downloads, args.github_mirror)
    runtime = (
        download_asset(selection.cudart, downloads, args.github_mirror)
        if selection.cudart
        else None
    )
    build = _unpack(archive, staging / "build")
    build = _server_dir(build, server.name)
    if runtime is not None:
        for entry in _single_top(_unpack(runtime, staging / "runtime")).iterdir():
            _remove(build / entry.name)
            entry.rename(build / entry.name)
    _verify(build / server.name, selection.tag)
    receipt = {
        "serverHelp": _server_help(build / server.name),
        "tag": selection.tag,
        "variant": selection.variant,
        "reason": selection.reason,
        "os": os_name,
        "arch": arch,
        "asset": selection.asset["name"],
        "url": selection.asset["browser_download_url"],
        "sha256": digest(selection.asset),
        "runtime": selection.cudart["name"] if selection.cudart else None,
        "runtimeSha256": digest(selection.cudart) if selection.cudart else None,
        "installedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    _swap(core, build, staging / "previous", receipt)
    shutil.rmtree(staging, ignore_errors=True)
    say(f"Installed llama.cpp {selection.tag} into {core}")


def _server_help(program: Path) -> str:
    try:
        result = subprocess.run(
            [str(program), "--help"],
            cwd=program.parent,
            capture_output=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return (
        (result.stdout + result.stderr).decode("utf-8", errors="replace")
        if not result.returncode
        else ""
    )


def _verify(program: Path, tag: str) -> None:
    try:
        if os.name != "nt" and not os.access(program, os.X_OK):
            program.chmod(program.stat().st_mode | 0o100)
        result = subprocess.run(
            [str(program.resolve()), "--version"],
            cwd=program.parent,
            capture_output=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise InstallError(f"Cannot run {program.name}: {error}") from error
    version = (result.stdout + result.stderr).decode("utf-8", errors="replace")
    if result.returncode or tag[1:] not in version:
        raise InstallError(f"Cannot verify {program.name} {tag}: {version.strip()[-500:]}")


def _clear_staging(staging: Path) -> None:
    # Downloads stay, so a retry resumes them; anything else is a run's leftover.
    staging.mkdir(exist_ok=True)
    for entry in staging.iterdir():
        if entry.name != "downloads":
            _remove(entry)


def _unpack(archive: Path, into: Path) -> Path:
    say(f"Extracting {archive.name}")
    try:
        extract_archive(archive, into, progress=False)
    except (OSError, ValueError, RuntimeError) as error:
        raise InstallError(f"cannot extract {archive.name}: {error}") from error
    return into


def _server_dir(root: Path, program: str) -> Path:
    found = sorted(
        (path for path in root.rglob(program) if path.is_file()), key=lambda p: len(p.parts)
    )
    if not found:
        raise InstallError(f"the archive holds no {program}")
    return found[0].parent


def _single_top(root: Path) -> Path:
    entries = list(root.iterdir())
    if len(entries) == 1 and entries[0].is_dir() and not entries[0].is_symlink():
        return entries[0]
    return root


def _swap(core: Path, build: Path, previous: Path, receipt: dict) -> None:
    """Moves the previous build aside and the new one in, restoring the old on failure."""
    previous.mkdir()
    kept = {STAGING, RECORD}
    moved_out = []
    moved_in = []
    try:
        for entry in list(core.iterdir()):
            if entry.name not in kept:
                entry.rename(previous / entry.name)
                moved_out.append(entry.name)
        for entry in list(build.iterdir()):
            if entry.name in kept:
                raise OSError(f"unexpected archive entry {entry.name}")
            entry.rename(core / entry.name)
            moved_in.append(entry.name)
        write_record(core, receipt)
    except OSError as error:
        for name in moved_in:
            _remove(core / name)
        for name in moved_out:
            (previous / name).rename(core / name)
        raise InstallError(f"cannot move the new build into {core}: {error}") from error


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists() or path.is_symlink():
        path.unlink()
