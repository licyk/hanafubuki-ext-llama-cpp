"""Resolve once, using the same selection rule for every entry point."""

from __future__ import annotations

from typing import Any

from hanafubuki_llama.builds.choice import choose, priorities
from hanafubuki_llama.errors import REQUEST_FAILED, RpcError
from hanafubuki_llama.releases.catalog import Selection
from hanafubuki_llama.releases.source import Page

from .context import Context, pin


def available(
    ctx: Context, rows: list[dict[str, Any]], variant: str = "", tag: str = ""
) -> Selection | None:
    try:
        return choose(rows, ctx.system, ctx.arch, variant, tag, ctx.device)
    except LookupError:
        return None


def applicable(
    ctx: Context, page: Page, variant: str = "", refresh: bool = False
) -> tuple[Selection | None, Page]:
    requested = priorities(ctx.device, ctx.system, ctx.arch)
    option = available(ctx, page.rows, variant)
    # A page of recent releases can be incomplete while binaries are still uploading.
    if page.more and (option is None or (not variant and requested and option.variant == "cpu")):
        older = ctx.source.get(ctx.host, page=2, refresh=refresh)
        page = Page(page.rows + older.rows, older.more, page.stale or older.stale)
        option = available(ctx, page.rows, variant)
    return option, page


def target(ctx: Context, values: dict[str, Any], refresh: bool = False) -> tuple[Selection, Page]:
    tag = pin(values)
    variant = str(values.get("variant") or "")
    page = ctx.source.get(ctx.host, tag=tag, refresh=refresh)
    option, page = applicable(ctx, page, variant, refresh)
    if not option:
        raise RpcError(
            REQUEST_FAILED,
            f"{ctx.labels['status']['missing']} · {ctx.system}-{ctx.arch} · "
            f"{tag or 'b…'} {variant}",
        )
    return option, page
