"""Direct command-line installs. Host plans already include their resolved assets."""

from __future__ import annotations

import argparse
import json
import os
import urllib.parse
import urllib.request
from typing import Any

from hanafubuki_llama.builds.choice import choose
from hanafubuki_llama.builds.device import Device, detect
from hanafubuki_llama.installation.transfer import InstallError

from .catalog import REPOSITORY, Selection

GITHUB_API = "https://api.github.com"


def resolve(args: argparse.Namespace, os_name: str, arch: str) -> Selection:
    api = args.github_api.rstrip("/")
    url = (
        f"{api}/repos/{REPOSITORY}/releases?per_page=20"
        if args.version in ("", "latest")
        else f"{api}/repos/{REPOSITORY}/releases/tags/{urllib.parse.quote(args.version)}"
    )
    try:
        found = _fetch_json(url)
    except (OSError, ValueError) as error:
        raise InstallError(
            f"cannot read llama.cpp's releases ({url}): {error}. "
            "Check the network or proxy; set GITHUB_TOKEN in the instance's environment "
            "if GitHub's rate limit is reached."
        ) from error
    releases = found if isinstance(found, list) else [found]
    try:
        device = detect() if not args.variant else Device("cpu")
        return choose(releases, os_name, arch, args.variant, args.version, device)
    except LookupError as error:
        raise InstallError(str(error)) from error


def _fetch_json(url: str) -> Any:
    headers = {"User-Agent": "hanafubuki-ext-llama-cpp", "Accept": "application/json"}
    request = urllib.request.Request(url, headers=headers)
    if url.startswith(GITHUB_API + "/") and (token := os.environ.get("GITHUB_TOKEN")):
        request.add_unredirected_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)
