"""Fetch the requested GGUF, including sibling shards, into the models component."""

from __future__ import annotations

import argparse
import json
import posixpath
import re
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from sd_webui_all_in_one.mirror_manager import HUGGINGFACE_MIRROR_LIST

from hanafubuki_llama.installation.transfer import InstallError, download, say, sha256_file

HUGGINGFACE = "https://huggingface.co"
_SPLIT = re.compile(r"^(?P<prefix>.+)-(?P<index>\d{5})-of-(?P<count>\d{5})\.gguf$")


def download_model(args: argparse.Namespace, models: Path, *, adding: bool = False) -> None:
    """Downloads a Hugging Face model file (each part of a split one) into ``models``.

    A file already there with the size the repository lists is kept.

    Args:
        args: The parsed arguments.
        adding: Require verified content and preserve conflicting user files.
        models: The instance's ``models`` directory.

    Raises:
        InstallError: The repository or the file cannot be read or downloaded.
    """
    endpoints = _hf_endpoints(args)
    files = _hf_files(args.hf_repo, posixpath.dirname(args.hf_file), endpoints)
    for path in _model_parts(args.hf_file):
        entry = files.get(path)
        if entry is None:
            raise InstallError(f"{args.hf_repo} has no file {path}")
        target = models / posixpath.basename(path)
        lfs = entry.get("lfs")
        if not isinstance(lfs, dict):
            lfs = {}
        size = lfs.get("size", entry.get("size"))
        oid = lfs.get("oid")
        if adding:
            if not isinstance(oid, str) or not re.fullmatch("[a-f0-9]{64}", oid):
                raise InstallError(f"Missing SHA-256 for {path}")
            if target.is_symlink() or target.exists():
                if not target.is_symlink() and target.is_file() and sha256_file(target) == oid:
                    say(f"{target.name} is downloaded already")
                    continue
                raise InstallError(f"Refusing to overwrite {target.name}")
        elif target.is_file() and target.stat().st_size == size:
            say(f"{target.name} is downloaded already")
            continue
        quoted = urllib.parse.quote(path)
        candidates = [f"{endpoint}/{args.hf_repo}/resolve/main/{quoted}" for endpoint in endpoints]
        if adding:
            # A supervised download supplies a private staging directory so its
            # parent can remove unfinished transfers even when the child is killed.
            parent = getattr(args, "model_staging", None)
            if parent:
                root = Path(parent)
                if root.is_symlink() or root.resolve(strict=True).parent != models.resolve(
                    strict=True
                ):
                    raise InstallError("Invalid model staging directory")
                downloaded = download(candidates, root, target.name, oid)
                downloaded.rename(target)
            else:
                with tempfile.TemporaryDirectory(dir=models) as staging:
                    downloaded = download(candidates, Path(staging), target.name, oid)
                    downloaded.rename(target)
        else:
            download(candidates, models, target.name, lfs.get("oid"))


def _hf_endpoints(args: argparse.Namespace) -> list[str]:
    if args.hf_endpoint:
        return [args.hf_endpoint.rstrip("/")]
    mirrors = [mirror.rstrip("/") for mirror in HUGGINGFACE_MIRROR_LIST]
    if args.hf_mirror == "off":
        return [HUGGINGFACE]
    return [*mirrors, HUGGINGFACE] if args.hf_mirror == "always" else [HUGGINGFACE, *mirrors]


def _hf_files(repo: str, directory: str, endpoints: list[str]) -> dict[str, dict[str, Any]]:
    suffix = f"/{urllib.parse.quote(directory)}" if directory else ""
    errors = []
    for endpoint in endpoints:
        url = f"{endpoint}/api/models/{repo}/tree/main{suffix}"
        try:
            entries = _fetch_json(url)
        except (OSError, ValueError) as error:
            errors.append(f"{url}: {error}")
            continue
        return {
            str(entry["path"]): entry
            for entry in entries
            if isinstance(entry, dict) and entry.get("type") == "file" and "path" in entry
        }
    raise InstallError(f"cannot list {repo}'s files:\n  " + "\n  ".join(errors))


def _model_parts(path: str) -> list[str]:
    match = _SPLIT.match(path)
    if match is None:
        return [path]
    count = int(match["count"])
    return [f"{match['prefix']}-{index:05d}-of-{count:05d}.gguf" for index in range(1, count + 1)]


def _fetch_json(url: str) -> Any:
    headers = {"User-Agent": "hanafubuki-ext-llama-cpp", "Accept": "application/json"}
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)
