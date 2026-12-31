"""Pass a resolved file set through the host. Reinstallation never follows a moving tag."""

from __future__ import annotations

import json
from typing import Any

from hanafubuki_llama.errors import INVALID_PARAMS, REQUEST_FAILED, RpcError
from hanafubuki_llama.installation.record import server_path
from hanafubuki_llama.models.directory import model_path
from hanafubuki_llama.releases.catalog import TAG
from hanafubuki_llama.server.spec import escape, validate

from .context import Context, clean_record, component, pin
from .selection import target


def newer(latest: str, installed: str) -> bool:
    return bool(TAG.fullmatch(installed) and int(latest[1:]) > int(installed[1:]))


def check(ctx: Context, values: dict[str, Any], instance: dict[str, Any]) -> dict[str, Any]:
    core = component(instance, "core")
    record = clean_record(ctx.host, core)
    current = str(record.get("tag") or "")
    labels = ctx.labels["status"]
    if not TAG.fullmatch(current):
        reason = "untrackedHelp" if server_path(core, ctx.system).is_file() else "incomplete"
        raise RpcError(REQUEST_FAILED, labels[reason])
    if fixed := pin(values):
        return {"current": current, "latest": fixed, "hasUpdate": False, "notes": labels["pin"]}
    selected, page = target(ctx, values)
    result = {"current": current, "latest": selected.tag, "hasUpdate": newer(selected.tag, current)}
    if page.stale:
        result["notes"] = labels["offline"]
    return result


def mirror(value: Any) -> str:
    return value if value in ("auto", "always", "off") else "auto"


def install(
    ctx: Context, values: dict[str, Any], instance: dict[str, Any], kind: str
) -> list[dict[str, Any]]:
    choice, _ = target(ctx, values)
    if kind == "update":
        record = clean_record(ctx.host, component(instance, "core"))
        if pin(values) or not newer(choice.tag, str(record.get("tag") or "")):
            raise RpcError(REQUEST_FAILED, ctx.labels["status"]["noNewer"])
    settings = ctx.host.settings_get().get("values", {})
    command = [
        "{host.python}",
        "{extension.root}/scripts/install.py",
        "--core",
        "{component.core}",
        "--models",
        "{component.models}",
        "--selection",
        escape(json.dumps(choice.document(), separators=(",", ":"))),
        "--github-mirror",
        mirror(settings.get("githubMirror")),
        "--hf-mirror",
        mirror(settings.get("huggingfaceMirror")),
    ]
    if values.get("modelSource") == "huggingface":
        command += ["--hf-repo", escape(values["hfRepo"]), "--hf-file", escape(values["hfFile"])]
    if kind == "reinstall":
        command.append("--force")
    # Create a working directory without touching a user's external model directory.
    return [
        {
            "kind": "write-file",
            "path": "{component.core}/.staging/target.txt",
            "content": choice.tag,
        },
        {"kind": "run", "cwd": "{component.core}", "command": command},
    ]


def model(
    ctx: Context, instance: dict[str, Any], operation: str, values: dict[str, Any]
) -> dict[str, Any]:
    if instance.get("running"):
        raise RpcError(REQUEST_FAILED, ctx.labels["frame"]["stopModels"])
    command = [
        "{host.python}",
        "{extension.root}/scripts/install.py",
        "--core",
        "{component.core}",
        "--models",
        "{component.models}",
    ]
    if operation == "delete-model":
        name = values.get("path")
        if not isinstance(name, str):
            raise RpcError(INVALID_PARAMS, "Missing model path")
        try:
            model_path(component(instance, "models"), name)
        except (ValueError, OSError) as exc:
            raise RpcError(INVALID_PARAMS, str(exc)) from exc
        command.append("--delete-model=" + escape(name))
    else:
        spec = {
            "modelSource": "huggingface",
            "hfRepo": values.get("hfRepo"),
            "hfFile": values.get("hfFile"),
        }
        issues = validate(spec, ctx.system, ctx.arch)
        if issues:
            raise RpcError(INVALID_PARAMS, ", ".join(issues.values()))
        settings = ctx.host.settings_get().get("values", {})
        command += [
            "--only-model",
            "--hf-repo",
            escape(values["hfRepo"].strip()),
            "--hf-file=" + escape(values["hfFile"].strip()),
            "--hf-mirror",
            mirror(settings.get("huggingfaceMirror")),
        ]
    return {"steps": [{"kind": "run", "cwd": "{component.core}", "command": command}]}
