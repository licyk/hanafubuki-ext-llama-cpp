"""Native editor definitions from the installed llama-server's help."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from .spec import HOSTS, endpoint

_COMMON = """--host HOST  Listening address
--port PORT  Listening port (automatic if omitted)
-c, --ctx-size N  Context size
-ngl, --gpu-layers N  Layers offloaded to GPU
-t, --threads N  Generation threads
-tb, --threads-batch N  Batch threads
-b, --batch-size N  Batch size
-ub, --ubatch-size N  Micro batch size
-np, --parallel N  Parallel slots
-fa, --flash-attn [on|off|auto]  Flash attention
--mlock  Lock model in memory
--jinja, --no-jinja  Jinja templates
--temp N  Temperature
--top-k N  Top K
--top-p N  Top P
-s, --seed N  Random seed"""
_SKIP = {
    "--help",
    "--version",
    "--cache-list",
    "--list-devices",
    "--completion-bash",
    "--model",
    "--models-dir",
    "--hf-repo",
    "--hf-file",
}
_NAMES = re.compile(r"^(-{1,2}[\w-]+(?:,\s*-{1,2}[\w-]+)*)(.*)$", re.ASCII)
_GROUPS = {
    "common params": "常用参数",
    "sampling params": "采样参数",
    "speculative params": "推测解码",
    "example-specific params": "服务参数",
}


def definitions(text: str, zh: bool) -> list[dict[str, Any]]:
    category = "常用参数" if zh else "Common"
    result = []
    seen: set[str] = set()
    for line in text.splitlines():
        if line.startswith("-----"):
            title = line.strip("- ")
            category = _GROUPS.get(title, title) if zh else title
            continue
        match = _NAMES.match(line)
        if not match:
            continue
        names, tail = match.groups()
        flags = re.split(r",\s*", names)
        if _SKIP.intersection(flags):
            continue
        meta = ""
        help_text = tail.strip()
        if tail.startswith(" ") and not tail.startswith("  "):
            parts = re.split(r"\s{2,}", help_text, maxsplit=1)
            meta = parts[0]
            help_text = parts[1] if len(parts) > 1 else ""
        positive = [flag for flag in flags if not flag.startswith("--no-")]
        negative = [flag for flag in flags if flag.startswith("--no-")]
        for group in (positive, negative):
            aliases = sorted(
                (f for f in group if f not in seen), key=lambda f: not f.startswith("--")
            )
            if not aliases:
                continue
            name = aliases[0].lstrip("-")
            seen.update(aliases)
            choices = list(HOSTS) if name == "host" else []
            if re.fullmatch(r"\[[\w-]+(?:\|[\w-]+)+\]", meta):
                choices = meta[1:-1].split("|")
            count = 2 if meta == "START END" else int(bool(meta))
            result.append(
                dict(
                    name=name,
                    flags=aliases,
                    category=category,
                    help=help_text or name,
                    value_kind="multi_value" if count == 2 else "value" if meta else "boolean",
                    min_values=count,
                    max_values=count,
                    metavar=meta or None,
                    choices=choices,
                    exclusive_group=positive[0].lstrip("-") if positive and negative else None,
                    required=False,
                    repeatable=False,
                    exclusive_group_required=False,
                )
            )
    return result


def catalog(type_id: str, text: object, zh: bool) -> dict[str, Any]:
    args = definitions(text, zh) if isinstance(text, str) else []
    if not args:
        args = definitions(_COMMON, zh)
    revision = hashlib.sha256(json.dumps(args, sort_keys=True).encode()).hexdigest()
    return dict(
        schema_version=2,
        webui_type=type_id,
        catalog_revision=revision,
        arguments=args,
        diagnostics=[],
    )


def validate_arguments(tokens: list[str]) -> tuple[int | None, dict[str, str]]:
    issues = {}
    port = None
    try:
        _, port, _ = endpoint(tokens)
    except ValueError as error:
        issues[str(error).split()[0].lstrip("-")] = str(error)
    aliases = {
        "-c": "ctx-size",
        "-t": "threads",
        "-tb": "threads-batch",
        "-b": "batch-size",
        "-ub": "ubatch-size",
        "-np": "parallel",
    }
    for index, token in enumerate(tokens):
        flag, sep, value = token.partition("=")
        name = aliases.get(flag, flag.removeprefix("--"))
        if name not in aliases.values() or not flag.startswith("-"):
            continue
        if not sep:
            value = tokens[index + 1] if index + 1 < len(tokens) else ""
        if not re.fullmatch(r"-?\d+", value):
            issues[name] = f"--{name} expects an integer"
    return port, issues
