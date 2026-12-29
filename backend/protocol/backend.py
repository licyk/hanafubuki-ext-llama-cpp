"""Hanafubuki API 2 adapter."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from hanafubuki_extension import INVALID_PARAMS, Handler, Host, RpcError

from hanafubuki_llama.builds.device import Device, detect
from hanafubuki_llama.releases import host_platform
from hanafubuki_llama.releases.source import Source
from hanafubuki_llama.server.spec import server_argv, validate

from . import plans, views
from .context import TYPE, Context


class Backend(Handler):
    def __init__(self) -> None:
        self.source: Source | None = None
        self.device: Device | None = None

    def initialize(self, host: Host, params: dict[str, Any]) -> dict[str, Any]:
        self.source = Source(Path(params.get("dataDir") or os.environ["HANAFUBUKI_EXTENSION_DATA"]))
        return super().initialize(host, params)

    def context(self, host: Host, *, refresh: bool = False, manual: bool = False) -> Context:
        if not self.source:
            raise RpcError(INVALID_PARAMS, "Initialize first")
        if manual:
            device = Device("manual")
        else:
            if not self.device or refresh:
                self.device = detect()
            device = self.device
        return Context.read(host, self.source, device)

    def validate_spec(
        self,
        host: Host,
        type_id: str,
        values: dict[str, Any],
        instance: dict[str, Any] | None = None,
    ) -> dict[str, str]:
        return validate(values, *host_platform())

    def install_options(
        self,
        host: Host,
        type_id: str,
        source: str,
        values: dict[str, str],
        instance: dict[str, Any] | None,
        refresh: bool,
    ) -> list[dict[str, Any]]:
        return views.options(
            self.context(host, manual=bool(values.get("variant")) or source == "builds"),
            source,
            values,
            refresh,
        )

    def install_plan(
        self,
        host: Host,
        type_id: str,
        kind: str,
        values: dict[str, Any],
        instance: dict[str, Any],
        *,
        recreate_components: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        ctx = self.context(host, manual=bool(values.get("variant")))
        return plans.install(ctx, values, instance, kind)

    def launch_plan(
        self,
        host: Host,
        type_id: str,
        role: str,
        port: int,
        values: dict[str, Any],
        instance: dict[str, Any],
        *,
        launch_values: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if role != "ui":
            raise RpcError(INVALID_PARAMS, f"Unknown role {role}")
        try:
            argv = server_argv({**values, **(launch_values or {})}, host_platform()[0])
        except ValueError as error:
            raise RpcError(INVALID_PARAMS, str(error)) from error
        return {"argv": argv, "env": {}}

    def check_update(
        self, host: Host, type_id: str, values: dict[str, Any], instance: dict[str, Any]
    ) -> dict[str, Any]:
        return plans.check(self.context(host, manual=bool(values.get("variant"))), values, instance)

    def manage(
        self,
        host: Host,
        type_id: str,
        operation: str,
        instance: dict[str, Any],
        *,
        values: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if type_id != TYPE or operation not in ("download-model", "delete-model"):
            raise RpcError(INVALID_PARAMS, "Unknown model operation")
        ctx = self.context(host, manual=True)
        return plans.model(ctx, ctx.instance(instance["id"]), operation, values or {})

    def panel_query(
        self, host: Host, panel: str, block: str, context: dict[str, Any]
    ) -> dict[str, Any]:
        if (panel, block) != ("status", "install"):
            raise RpcError(INVALID_PARAMS, "Unknown panel")
        ctx = self.context(host)
        return views.overview(ctx, ctx.instance(context["instanceId"]))

    def frame_call(
        self, host: Host, frame: str, method: str, params: Any, context: dict[str, Any]
    ) -> Any:
        if frame == "models" and method == "models":
            ctx = self.context(host, manual=True)
            return views.models(ctx, ctx.instance(context["instanceId"]))
        if frame not in ("releases", "builds"):
            raise RpcError(INVALID_PARAMS, "Unknown frame")
        args = params if isinstance(params, dict) else {}
        refresh = args.get("refresh") is True
        ctx = self.context(host, refresh=method == "status" and refresh)
        instance = ctx.instance(context["instanceId"])
        if method == "status":
            return views.status(ctx, instance)
        if method == "releases":
            return views.releases(ctx, instance, args)
        if method == "builds":
            return views.builds(ctx, instance, refresh)
        raise RpcError(INVALID_PARAMS, "Unknown method")
