"""Local Host Bridge and narrowly scoped HTTP catalogue adapter."""

from __future__ import annotations

import locale
import os
import re
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import psutil
from hanafubuki_sdk import HostClient

from hanafubuki_llama.errors import INVALID_PARAMS, REQUEST_FAILED, RpcError
from hanafubuki_llama.installation.record import RECORD_FIELDS

TYPE = "io.github.licyk.llama-cpp:server"


def same_path(left: str | Path, right: str | Path) -> bool:
    return os.path.normcase(str(Path(left).resolve())) == os.path.normcase(
        str(Path(right).resolve())
    )


def server_running(core: Path) -> bool:
    # The v2 bridge lacks the native launch status; do not infer stopped from a missing field.
    for proc in psutil.process_iter(["name"]):
        try:
            name = proc.info["name"] or ""
            if name.lower() not in {"llama-server", "llama-server.exe"}:
                continue
            try:
                exe = proc.exe()
                if not exe or same_path(Path(exe).parent, core):
                    return True
            except (psutil.AccessDenied, OSError):
                return True  # fail closed for an inaccessible matching process
        except (psutil.NoSuchProcess, psutil.ZombieProcess):
            continue
    return False


def projection(snapshot: dict[str, Any]) -> dict[str, Any]:
    instance, install = snapshot["instance"], snapshot["install"]
    if install.get("type") != TYPE or not isinstance(instance.get("id"), str):
        raise RpcError(INVALID_PARAMS, "Not a llama.cpp instance")
    paths = instance.get("componentPaths") or {}
    if not all(
        isinstance(paths.get(key), dict) and paths[key].get("path") for key in ("core", "models")
    ):
        raise RpcError(INVALID_PARAMS, "Missing llama.cpp component paths")
    return {
        "id": instance["id"],
        "name": instance["name"],
        "type": TYPE,
        "root": snapshot["installDir"],
        "components": paths,
        "values": install.get("spec", {}),
        "identity": install["instanceIdentity"],
        "revision": instance["configRevision"],
        "lifecycle": install["lifecycle"]["state"],
        "available": snapshot["availability"]["state"] == "available",
        "running": server_running(Path(paths["core"]["path"])),
    }


class RejectRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise RpcError(REQUEST_FAILED, "Unexpected catalogue redirect")


def language_token(value: str | None) -> str | None:
    """Normalize BCP 47, POSIX and Windows language names."""
    token = re.split(r"[-_.@\s(]", (value or "").strip().casefold(), maxsplit=1)[0]
    if token in {"zh", "chinese"}:
        return "zh"
    if token in {"en", "english"}:
        return "en"
    return None


def effective_language(preference: str | None) -> str:
    explicit = language_token(preference)
    if explicit:
        return explicit
    if (preference or "auto").strip().casefold() not in {"auto", ""}:
        return "en"
    environment = next(
        (os.environ[key] for key in ("LC_ALL", "LC_MESSAGES", "LANG") if os.environ.get(key)), ""
    )
    language = language_token(environment)
    if language:
        return language
    # The host's bundled Python may inherit C.UTF-8 on Windows even when
    # its actual OS locale is Chinese (Simplified)_China.
    neutral = re.split(r"[.@]", environment.strip().casefold(), maxsplit=1)[0]
    if neutral not in {"", "c", "posix"}:
        return "en"
    try:
        return language_token(locale.getlocale()[0]) or "en"
    except (ValueError, TypeError, OSError):
        return "en"


class Host:
    def __init__(self, client: HostClient):
        self.client = client

    def info(self):
        return self.client.host_info()

    def locale(self):
        language = self.info().get("preferences", {}).get("locale", "auto")
        return effective_language(language)

    def settings_get(self):
        return {"values": self.client.get_settings()}

    def instance(self, instance_id: str) -> dict[str, Any]:
        try:
            result = projection(self.client.instances_get(instance_id))
            if result["id"] != instance_id:
                raise RpcError(INVALID_PARAMS, "Instance identity mismatch")
            return result
        except (RuntimeError, KeyError, TypeError) as exc:
            raise RpcError(INVALID_PARAMS, "Instance unavailable") from exc

    def instance_configuration(self, instance_id: str):
        return {"values": self.instance(instance_id)["values"]}

    def config_normalize(self, params):
        # The v2 host has no config.normalize. Apply the same opaque-field whitelist locally.
        original = params["value"]
        cleaned = {k: v for k, v in original.items() if k in RECORD_FIELDS}
        return {"value": cleaned, "changes": [k for k in original if k not in cleaned]}

    def proxy_mode(self):
        return self.info().get("preferences", {}).get("network", {}).get("proxyMode", "system")

    def proxy(self):
        mode = self.proxy_mode()
        if mode == "disabled":
            return {}
        if mode == "manual":
            address = self.client.call("host.settings.get").get("proxyAddress")
            if not isinstance(address, str) or not address.strip():
                raise RpcError(REQUEST_FAILED, "Host manual proxy unavailable")
            if "://" not in address:
                address = "http://" + address
            if urlsplit(address).scheme not in {"http", "https"}:
                raise RpcError(REQUEST_FAILED, "Unsupported manual proxy")
            return {"https": address, "http": address}
        return urllib.request.getproxies()

    def fetch_catalog(self, url: str, destination: Path):
        url_parts = urlsplit(url)
        if (
            url_parts.scheme != "https"
            or url_parts.netloc != "api.github.com"
            or not url_parts.path.startswith("/repos/ggml-org/llama.cpp/releases")
        ):
            raise RpcError(INVALID_PARAMS, "Invalid catalogue URL")
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler(self.proxy()), RejectRedirect()
        )
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "Hanafubuki-llama.cpp-extension",
            },
        )
        try:
            with opener.open(request, timeout=30) as response, destination.open("wb") as stream:
                limit = 32 * 1024 * 1024
                while chunk := response.read(64 * 1024):
                    limit -= len(chunk)
                    if limit < 0:
                        raise ValueError("Catalogue exceeds limit")
                    stream.write(chunk)
        except (OSError, ValueError) as exc:
            # Never include proxy URL or credentials in a public error.
            raise RpcError(REQUEST_FAILED, "Catalogue HTTP request failed") from exc
