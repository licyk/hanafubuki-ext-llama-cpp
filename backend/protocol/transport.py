"""Released 0.5.0 native capability provider and authenticated UI RPC."""

from __future__ import annotations

import contextlib
import hmac
import json
import os
import secrets
import subprocess
import sys
from pathlib import Path
from threading import Lock, Thread

from hanafubuki_sdk import ExtensionApp, HostClient

from hanafubuki_llama.errors import INVALID_PARAMS, REQUEST_FAILED, RpcError

from .backend import Backend
from .context import component
from .host import TYPE, Host

MAX_BODY = 128 * 1024
ROOT = Path(__file__).resolve().parents[2]
HOOKS = {
    "validate_spec",
    "install_options",
    "install_plan",
    "launch_check",
    "launch_options",
    "argument_profile",
    "launch_plan",
    "check_update",
}


class ProviderApp(ExtensionApp):
    def __init__(self, client: HostClient, backend: Backend | None = None):
        super().__init__(client)
        if not client.host_token:
            raise RuntimeError("Host authentication unavailable")
        self.adapter = Host(client)
        self.backend = backend or Backend(Path(client.data_dir))
        self.capability = secrets.token_urlsafe(32)
        self.port = 0
        self.lock = Lock()
        self.busy: set[str] = set()

    def register(self):
        descriptor = json.loads((ROOT / "backend" / "descriptor.json").read_text("utf-8"))
        self.host.register_instance_type(
            {
                "id": "server",
                "descriptor": descriptor,
                "preview": "images/preview.png",
                "providerUrl": f"http://127.0.0.1:{self.port}/{self.capability}",
            }
        )

    def provider(self, hook, data):
        if not isinstance(data, dict) or data.get("typeId") != TYPE:
            raise RpcError(INVALID_PARAMS, "Unknown instance type")
        instance = data.get("instance")
        values = data.get("values", {})
        if not isinstance(values, dict):
            raise RpcError(INVALID_PARAMS, "Invalid provider values")
        if instance is not None:
            if (
                not isinstance(instance, dict)
                or not isinstance(instance.get("id"), str)
                or not isinstance(instance.get("root"), str)
                or not Path(instance["root"]).is_absolute()
            ):
                raise RpcError(INVALID_PARAMS, "Invalid instance location")
            for key in ("core", "models"):
                if not component(instance, key).is_absolute():
                    raise RpcError(INVALID_PARAMS, "Invalid component path")
        b, h = self.backend, self.adapter
        if hook == "validate_spec":
            return b.validate_spec(h, TYPE, values, instance)
        if hook == "install_options":
            return b.install_options(
                h, TYPE, data["source"], values, instance, data.get("refresh") is True
            )
        if instance is None:
            raise RpcError(INVALID_PARAMS, "Missing instance location")
        if hook in {"install_plan", "launch_plan"}:
            with self.lock:
                if instance["id"] in self.busy:
                    raise RpcError(REQUEST_FAILED, "Model operation is still running")
        if hook == "install_plan":
            if data.get("kind") not in ("install", "update", "reinstall"):
                raise RpcError(INVALID_PARAMS, "Invalid install operation")
            issues = b.validate_spec(h, TYPE, values, instance)
            if issues:
                raise RpcError(INVALID_PARAMS, ", ".join(issues.values()))
            return b.install_plan(
                h,
                TYPE,
                data["kind"],
                values,
                instance,
                recreate_components=data.get("recreateComponents"),
            )
        if hook == "launch_check":
            return None
        if hook == "launch_options":
            return {}
        if hook == "argument_profile":
            config = data.get("config", {})
            arguments = config.get("launchArgs")
            if not arguments and config.get("launchArgumentOrigin") != "user":
                arguments = None
            return b.launch_arguments(
                h,
                TYPE,
                data["role"],
                values,
                instance,
                launch_values=config.get("launchValues", {}),
                arguments=arguments,
            )
        if hook == "launch_plan":
            return b.launch_plan(
                h,
                TYPE,
                data["role"],
                data["port"],
                values,
                instance,
                launch_values=data.get("launchValues", {}),
                arguments=data.get("arguments"),
            )
        if hook == "check_update":
            return b.check_update(h, TYPE, values, instance)
        raise RpcError(INVALID_PARAMS, "Unknown provider hook")

    def rpc(self, data):
        if not isinstance(data, dict) or not isinstance(data.get("payload"), dict):
            raise RpcError(INVALID_PARAMS, "Invalid request")
        payload = data["payload"]
        method = data.get("method")
        instance_id = payload.get("instanceId")
        if not isinstance(instance_id, str) or not instance_id:
            raise RpcError(INVALID_PARAMS, "Missing instance ID")
        instance = self.adapter.instance(instance_id)
        b, h = self.backend, self.adapter
        context = {"instanceId": instance_id}
        if method in {"status", "releases", "builds", "models"}:
            frame = (
                "models" if method == "models" else "builds" if method == "builds" else "releases"
            )
            value = b.frame_call(h, frame, method, payload, context)
            if method in {"status", "models"} and isinstance(value, dict):
                with self.lock:
                    value["running"] = bool(value.get("running") or instance_id in self.busy)
            return value
        if method == "overview":
            return b.panel_query(h, "status", "install", context)
        if method in {"download-model", "delete-model"}:
            return self.start_model(instance, method, payload)
        raise RpcError(INVALID_PARAMS, "Unknown request")

    def start_model(self, instance, method, payload):
        key = instance["id"]
        if (
            instance["identity"] != payload.get("identity")
            or instance["revision"] != payload.get("revision")
            or instance["running"]
            or instance["lifecycle"] != "ready"
            or not instance["available"]
        ):
            raise RpcError(REQUEST_FAILED, "Instance changed or is not stopped and ready")
        with self.lock:
            if key in self.busy:
                raise RpcError(REQUEST_FAILED, "Model operation in progress")
            self.busy.add(key)
        try:
            # Reuse the domain plan for its validated model name/repository/path,
            # then resolve only the fixed trusted script and host component paths.
            step = self.backend.manage(self.adapter, TYPE, method, instance, values=payload)[
                "steps"
            ][0]
            core = component(instance, "core")
            models = component(instance, "models")
            resolved = {
                "{host.python}": sys.executable,
                "{extension.root}/scripts/install.py": str(ROOT / "scripts" / "install.py"),
                "{component.core}": str(core),
                "{component.models}": str(models),
            }
            argv = [
                resolved.get(arg, arg.replace("{{", "{").replace("}}", "}"))
                for arg in step["command"]
            ]
            env = dict(os.environ)
            for name in list(env):
                if name.startswith("HANAFUBUKI_HOST_") or name.lower() in {
                    "http_proxy",
                    "https_proxy",
                    "all_proxy",
                    "no_proxy",
                }:
                    env.pop(name)
            for scheme, address in self.adapter.proxy().items():
                if scheme in {"http", "https", "no"}:
                    env[scheme + "_proxy"] = address
            if self.adapter.proxy_mode() == "disabled":
                env["no_proxy"] = "*"
            task = self.host.tasks_begin(
                "llama.cpp model operation", task_id="llama-model-" + secrets.token_hex(8)
            )
            task_id = task["id"]
        except Exception:
            with self.lock:
                self.busy.discard(key)
            raise

        def run():
            ok = False
            try:
                fresh = self.adapter.instance(key)
                if (
                    fresh["identity"] != instance["identity"]
                    or fresh["revision"] != instance["revision"]
                    or fresh["running"]
                    or fresh["lifecycle"] != "ready"
                ):
                    raise RuntimeError("Instance changed")
                child = subprocess.Popen(
                    [argv[0], str(Path(__file__).with_name("model_child.py")), *argv[1:]],
                    cwd=core,
                    env=env,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                try:
                    ok = child.wait() == 0
                finally:
                    if child.stdin:
                        child.stdin.close()
            except Exception:
                pass
            finally:
                with self.lock:
                    self.busy.discard(key)
                with contextlib.suppress(Exception):
                    self.host.tasks_finish(
                        task_id,
                        status="completed" if ok else "failed",
                        message="Model operation completed" if ok else "Model operation failed",
                    )

        Thread(target=run, daemon=True).start()
        return {"taskId": task_id}

    def create_server(self, port=None):
        server = super().create_server(port)
        self.port = server.server_address[1]
        app = self
        base = server.RequestHandlerClass
        prefix = "/" + app.capability + "/provider/"

        class Handler(base):
            def reply(self, status, value, cors=False):
                raw = json.dumps(value, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                if cors:
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
                    self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def valid_host(self):
                return self.headers.get("Host") == f"127.0.0.1:{app.port}"

            def do_GET(self):
                if self.valid_host() and self.path == "/health":
                    self.reply(200, {"ok": True, "extensionId": app.host.ext_id})
                else:
                    self.reply(404, {"error": "Not found"})

            def do_OPTIONS(self):
                if self.valid_host() and self.path == "/rpc":
                    self.reply(200, {"ok": True}, cors=True)
                else:
                    self.reply(404, {"error": "Not found"})

            def do_POST(self):
                is_rpc = self.path == "/rpc"
                provider = self.path.startswith(prefix) and self.path[len(prefix) :] in HOOKS
                if not self.valid_host() or not (is_rpc or provider):
                    self.reply(404, {"error": "Not found"})
                    return
                if is_rpc:
                    if not hmac.compare_digest(
                        self.headers.get("Authorization", ""), "Bearer " + app.host.host_token
                    ):
                        self.reply(401, {"error": "Unauthorized"}, cors=True)
                        return
                elif self.headers.get("Origin") or any(
                    k.lower().startswith("sec-fetch-") for k in self.headers
                ):
                    self.reply(403, {"error": "Native provider client required"})
                    return
                try:
                    if self.headers.get_content_type() != "application/json":
                        raise ValueError("JSON required")
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 < length <= MAX_BODY:
                        raise ValueError("Invalid request length")
                    self.connection.settimeout(15)
                    request = json.loads(self.rfile.read(length))
                    value = (
                        {"result": app.rpc(request)}
                        if is_rpc
                        else app.provider(self.path[len(prefix) :], request)
                    )
                except RpcError as exc:
                    self.reply(400, {"error": str(exc), "code": exc.code}, cors=is_rpc)
                    return
                except (ValueError, KeyError, TypeError):
                    self.reply(
                        400, {"error": "Invalid request", "code": INVALID_PARAMS}, cors=is_rpc
                    )
                    return
                except Exception:
                    self.reply(500, {"error": "Provider unavailable"}, cors=is_rpc)
                    return
                self.reply(200, value, cors=is_rpc)

            def log_message(self, *_):
                pass

        server.RequestHandlerClass = Handler
        return server

    def run(self, port=None):
        server = self.create_server(port)
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            self.register()
            while worker.is_alive():
                worker.join(1)
        finally:
            server.shutdown()
            server.server_close()
