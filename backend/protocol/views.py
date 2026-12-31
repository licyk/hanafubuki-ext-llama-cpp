"""Wizard options and management pages render the same complete build catalogue."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from hanafubuki_llama.errors import INVALID_PARAMS, RpcError
from hanafubuki_llama.installation.record import server_path
from hanafubuki_llama.models.directory import list_models
from hanafubuki_llama.releases import supported_variants
from hanafubuki_llama.releases.catalog import TAG
from hanafubuki_llama.server.spec import model_file_name

from .context import Context, clean_record, component, pin
from .plans import newer
from .selection import applicable, available


def options(
    ctx: Context, source: str, values: dict[str, str], refresh: bool
) -> list[dict[str, Any]]:
    labels = ctx.labels["status"]
    tag = pin(values)
    page = ctx.source.get(ctx.host, tag=tag, refresh=refresh)
    result = []
    if source == "releases":
        variant = values.get("variant", "")
        for release in page.rows:
            build = available(ctx, [release], variant)
            detail = build.variant if build else labels["missing"]
            value = release["tag_name"]
            result.append({"value": value, "label": f"{value} · {detail}", "disabled": not build})
    elif source == "builds":
        for name in supported_variants(ctx.system, ctx.arch):
            build = available(ctx, page.rows, name)
            label = ctx.labels["variants"][name.replace("-", "")]
            detail = build.tag if build else labels["missing"]
            result.append({"value": name, "label": f"{label} · {detail}", "disabled": not build})
    else:
        raise RpcError(INVALID_PARAMS, "Unknown catalogue")
    return result


def status(ctx: Context, instance: dict[str, Any]) -> dict[str, Any]:
    core = component(instance, "core")
    models = component(instance, "models")
    record = clean_record(ctx.host, core)
    present = server_path(core, ctx.system).is_file()
    record.pop("serverHelp", None)
    actual = record if TAG.fullmatch(str(record.get("tag", ""))) and present else None
    values = ctx.values(instance["id"])
    return {
        "installed": actual,
        "serverPresent": present,
        "running": instance.get("running", False),
        "version": pin(values),
        "variant": values.get("variant") or "",
        "models": len(list_models(models)),
        "modelSource": values.get("modelSource") or "directory",
        "modelPath": str(models),
        "platform": ctx.system + "-" + ctx.arch,
        "device": asdict(ctx.device),
    }


def overview(ctx: Context, instance: dict[str, Any]) -> dict[str, Any]:
    data = status(ctx, instance)
    record = data["installed"] or {}
    text = ctx.labels["status"]
    return {
        "rows": [
            {
                "label": text["release"],
                "value": record.get("tag")
                or text["untracked" if data["serverPresent"] else "incomplete"],
            },
            {"label": text["build"], "value": record.get("variant") or text["unknown"]},
            {
                "label": text["device"],
                "value": ", ".join(ctx.device.names) or ctx.device.category.upper(),
            },
            {
                "label": text["source"],
                "value": "GitHub · ggml-org/llama.cpp" if record.get("asset") else text["unknown"],
            },
            {"label": text["models"], "value": str(data["models"])},
            {"label": text["server"], "value": text["running" if data["running"] else "stopped"]},
        ]
    }


def releases(ctx: Context, instance: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    number = params.get("page", 1)
    if not isinstance(number, int):
        raise RpcError(INVALID_PARAMS, "Invalid page")
    tag = str(params.get("tag") or "")
    page = ctx.source.get(ctx.host, page=number, tag=tag, refresh=params.get("refresh") is True)
    values = ctx.values(instance["id"])
    variant = values.get("variant") or ""
    record = clean_record(ctx.host, component(instance, "core"))
    current = str(record.get("tag", ""))
    rows = []
    for item in page.rows:
        target = available(ctx, [item], variant)
        rows.append(
            {
                "tag": item["tag_name"],
                "date": item.get("published_at"),
                "build": target.document() if target else None,
            }
        )
    release, meta = (
        applicable(ctx, page, variant, params.get("refresh") is True)
        if number == 1 and not tag
        else (None, page)
    )
    return {
        "rows": rows,
        "more": page.more,
        "stale": meta.stale,
        "latest": release.document() if release else None,
        "hasUpdate": bool(not pin(values) and release and newer(release.tag, current)),
    }


def builds(ctx: Context, instance: dict[str, Any], refresh: bool) -> dict[str, Any]:
    tag = pin(ctx.values(instance["id"]))
    page = ctx.source.get(ctx.host, tag=tag, refresh=refresh)
    automatic, page = applicable(ctx, page, refresh=refresh)
    rows = []
    for name in supported_variants(ctx.system, ctx.arch):
        found = available(ctx, page.rows, name)
        rows.append({"variant": name, "build": found.document() if found else None})
    return {
        "recommendation": automatic.document() if automatic else None,
        "rows": rows,
        "stale": page.stale,
    }


def models(ctx: Context, instance: dict[str, Any]) -> dict[str, Any]:
    root = component(instance, "models")
    values = ctx.values(instance["id"])
    source = values.get("modelSource")
    selected = None
    if source == "huggingface":
        selected = root / model_file_name(values)
    elif source == "file" and values.get("model"):
        selected = Path(values["model"])
        if not selected.is_absolute():
            selected = component(instance, "core") / selected
    selected = selected.resolve() if selected else None
    rows = list_models(root)
    return {
        "path": str(root),
        "running": instance.get("running", False),
        "rows": [asdict(row) for row in rows],
        "selected": next(
            (row.name for row in rows if selected and (root / row.name).resolve() == selected),
            None,
        ),
    }
