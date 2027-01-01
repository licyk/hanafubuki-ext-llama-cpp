"""Install llama-server and optionally its first model."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hanafubuki_llama.installation.build import install_build  # noqa: E402
from hanafubuki_llama.installation.transfer import InstallError  # noqa: E402
from hanafubuki_llama.models.directory import model_path  # noqa: E402
from hanafubuki_llama.models.huggingface import download_model  # noqa: E402
from hanafubuki_llama.releases import Selection, host_platform  # noqa: E402
from hanafubuki_llama.releases.standalone import GITHUB_API, resolve  # noqa: E402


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
    try:
        if args.delete_model is not None:
            model_path(models, args.delete_model).unlink()
            return 0
        models.mkdir(parents=True, exist_ok=True)
        if args.only_model:
            download_model(args, models, adding=True)
            return 0
        core.mkdir(parents=True, exist_ok=True)
        selection = (
            Selection(**json.loads(args.selection))
            if args.selection
            else resolve(args, *host_platform())
        )
        install_build(args, core, selection)
        if args.hf_repo:
            download_model(args, models)
    except (InstallError, OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr, flush=True)
        return 1
    return 0


def _parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Install llama.cpp into a Hanafubuki instance.")
    parser.add_argument("--core", required=True, help="the instance's core directory")
    parser.add_argument("--models", required=True, help="the instance's models directory")
    parser.add_argument("--selection", help="resolved host plan")
    parser.add_argument(
        "--version", default="", help="empty for automatic release or a tag such as b12287"
    )
    parser.add_argument("--variant", default="", help="empty for hardware detection")
    parser.add_argument("--force", action="store_true", help="reinstall an installed build")
    parser.add_argument("--github-mirror", choices=("auto", "always", "off"), default="auto")
    parser.add_argument("--github-api", default=GITHUB_API)
    parser.add_argument("--hf-repo", help="a Hugging Face repository, owner/name")
    parser.add_argument("--hf-file", help="the .gguf file's path in the repository")
    parser.add_argument("--hf-mirror", choices=("auto", "always", "off"), default="auto")
    parser.add_argument("--hf-endpoint", help="one Hugging Face endpoint instead of the mirrors")
    parser.add_argument("--model-staging", help=argparse.SUPPRESS)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--only-model", action="store_true")
    mode.add_argument("--delete-model")
    args = parser.parse_args(argv)
    if args.model_staging and not args.only_model:
        parser.error("--model-staging needs --only-model")
    if args.only_model and not args.hf_repo:
        parser.error("--only-model needs --hf-repo")
    if args.hf_repo and not args.hf_file:
        parser.error("--hf-repo needs --hf-file")
    return args


if __name__ == "__main__":
    sys.exit(main())
