"""Verified file transfer shared by builds and model shards."""

from __future__ import annotations

import hashlib
import importlib.util
from pathlib import Path
from typing import Any

from sd_webui_all_in_one.downloader.downloader import download_file
from sd_webui_all_in_one.mirror_manager import GITHUB_MIRROR_LIST

from hanafubuki_llama.releases import digest


class InstallError(Exception):
    """What stops the install, said to the user."""


def download_asset(asset: dict[str, Any], directory: Path, mirror: str) -> Path:
    url = str(asset["browser_download_url"])
    return download(_github_candidates(url, mirror), directory, str(asset["name"]), digest(asset))


def download(candidates: list[str], directory: Path, name: str, sha256: str | None) -> Path:
    target = directory / name
    if target.is_file():
        # A finished file (a partial one is the downloader's `.tmp`) is kept
        # only when it is the one asked for.
        if sha256 and sha256_file(target) == sha256:
            return target
        target.unlink()
    # Never let the library install `requests` into the shared managed Python.
    tool = "requests" if importlib.util.find_spec("requests") else "urllib"
    errors = []
    for url in candidates:
        say(f"Downloading {name} from {url}")
        try:
            path = download_file(
                url,
                path=directory,
                save_name=name,
                tool=tool,
                progress=False,
                hash_value=sha256,
                connect_timeout=20,
                # Few retries per address: the next mirror is the retry.
                max_tries=2,
                progress_callback=_Progress(name),
            )
        except Exception as error:
            errors.append(f"{url}: {error}")
            continue
        # The urllib downloader checks no digest: check every download here.
        if sha256 and sha256_file(path) != sha256:
            path.unlink(missing_ok=True)
            errors.append(f"{url}: the SHA-256 does not match {sha256}")
            continue
        return path
    raise InstallError(f"cannot download {name}:\n  " + "\n  ".join(errors))


def _github_candidates(url: str, mode: str) -> list[str]:
    prefix = "https://github.com"
    if mode == "off" or not url.startswith(prefix + "/"):
        return [url]
    mirrors = [mirror.rstrip("/") + url[len(prefix) :] for mirror in GITHUB_MIRROR_LIST]
    return [*mirrors, url] if mode == "always" else [url, *mirrors]


def sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1 << 20), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def say(message: str) -> None:
    print(message, flush=True)


class _Progress:
    """Prints a download's progress every tenth of the way."""

    def __init__(self, name: str) -> None:
        self._name = name
        self._shown = -1

    def __call__(self, event: Any) -> None:
        total = getattr(event, "total_size", None)
        done = getattr(event, "completed_size", None)
        if not isinstance(total, int) or not isinstance(done, int) or total <= 0:
            return
        tenth = min(done * 10 // total, 10)
        if tenth > self._shown:
            self._shown = tenth
            say(f"  {self._name}: {tenth * 10}% of {total / 1048576:.1f} MiB")
