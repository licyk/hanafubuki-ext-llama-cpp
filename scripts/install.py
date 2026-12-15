"""Install llama-server and optionally its first model."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hanafubuki_llama.installation.build import install_build  # noqa: E402
from hanafubuki_llama.installation.transfer import InstallError  # noqa: E402
from hanafubuki_llama.models.huggingface import download_model  # noqa: E402
from hanafubuki_llama.releases import REPOSITORY, host_platform, select  # noqa: E402

GITHUB_API = "https://api.github.com"


def main(argv: list[str] | None = None) -> int:
    """Runs the install.

    Args:
        argv: The arguments; the process's when ``None``.

    Returns:
        The exit code.
    """
    args = _parse(argv)
    core = Path(args.core)
    models = Path(args.models)
    core.mkdir(parents=True, exist_ok=True)
    models.mkdir(parents=True, exist_ok=True)
    try:
        install_build(args, core, _resolve(args, *host_platform()))
        if args.hf_repo:
            download_model(args, models)
    except InstallError as error:
        print(f"error: {error}", file=sys.stderr, flush=True)
        return 1
    return 0


def _resolve(args: argparse.Namespace, os_name: str, arch: str):
    api = args.github_api.rstrip("/")
    url = (
        f"{api}/repos/{REPOSITORY}/releases?per_page=20"
        if args.version == "latest"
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
        return select(releases, os_name, arch, args.variant, args.version)
    except LookupError as error:
        raise InstallError(str(error)) from error


def _fetch_json(url: str) -> Any:
    headers = {"User-Agent": "hanafubuki-ext-llama-cpp", "Accept": "application/json"}
    request = urllib.request.Request(url, headers=headers)
    if url.startswith(GITHUB_API + "/") and (token := os.environ.get("GITHUB_TOKEN")):
        request.add_unredirected_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def _parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Install llama.cpp into a Hanafubuki instance.")
    parser.add_argument("--core", required=True, help="the instance's core directory")
    parser.add_argument("--models", required=True, help="the instance's models directory")
    parser.add_argument("--version", default="latest", help="`latest` or a tag such as b12287")
    parser.add_argument("--variant", default="cpu")
    parser.add_argument("--force", action="store_true", help="reinstall an installed build")
    parser.add_argument("--github-mirror", choices=("auto", "always", "off"), default="auto")
    parser.add_argument("--github-api", default=GITHUB_API)
    parser.add_argument("--hf-repo", help="a Hugging Face repository, owner/name")
    parser.add_argument("--hf-file", help="the .gguf file's path in the repository")
    parser.add_argument("--hf-mirror", choices=("auto", "always", "off"), default="auto")
    parser.add_argument("--hf-endpoint", help="one Hugging Face endpoint instead of the mirrors")
    args = parser.parse_args(argv)
    if args.hf_repo and not args.hf_file:
        parser.error("--hf-repo needs --hf-file")
    return args


if __name__ == "__main__":
    sys.exit(main())
