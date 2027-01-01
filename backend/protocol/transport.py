"""Native capability provider and authenticated, scoped UI RPC."""

from __future__ import annotations

import contextlib
import hmac
import json
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path
from threading import Event, Lock, Thread

from hanafubuki_sdk import ExtensionApp, HostClient

from hanafubuki_llama.errors import INVALID_PARAMS, REQUEST_FAILED, RpcError
from hanafubuki_llama.models.directory import model_path

from .backend import Backend
from .context import component
from .host import TYPE, Host, same_path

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
    "operation",
    "operation_cancel",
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
        self.download_jobs: dict[str, tuple[str, Event]] = {}
        self.operations: dict[str, Event] = {}
        self.cancelled_operations: dict[str, None] = {}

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
        if hook == "operation_cancel":
            task_id = self.operation_id(data)
            with self.lock:
                if event := self.operations.get(task_id):
                    event.set()
                else:
                    # Cancellation can reach the concurrent HTTP handler first.
                    self.cancelled_operations[task_id] = None
                    if len(self.cancelled_operations) > 256:
                        self.cancelled_operations.pop(next(iter(self.cancelled_operations)))
            return {}
        if hook == "operation":
            if instance is None:
                raise RpcError(INVALID_PARAMS, "Missing instance location")
            return self.delete_operation(instance, data, values)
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
                    if method == "models":
                        job = self.download_jobs.get(instance_id)
                        value["downloadTaskId"] = job[0] if job else None
            return value
        if method == "overview":
            return b.panel_query(h, "status", "install", context)
        if method == "download-model":
            return self.start_model(instance, method, payload)
        if method == "cancel-download-model":
            self.check_identity(instance, payload.get("identity"), payload.get("revision"))
            with self.lock:
                job = self.download_jobs.get(instance_id)
                if not job or job[0] != payload.get("taskId"):
                    raise RpcError(REQUEST_FAILED, "Model download is no longer active")
                job[1].set()
            return {}
        raise RpcError(INVALID_PARAMS, "Unknown request")

    @staticmethod
    def operation_id(data):
        task_id = data.get("taskId")
        if (
            data.get("operation") != "delete-model"
            or not isinstance(task_id, str)
            or not task_id
            or len(task_id) > 1024
        ):
            raise RpcError(INVALID_PARAMS, "Unknown model operation")
        return task_id

    @staticmethod
    def check_identity(instance, identity, revision):
        if (
            instance["identity"] != identity
            or type(revision) is not int
            or instance["revision"] != revision
        ):
            raise RpcError(REQUEST_FAILED, "Instance changed")

    def check_ready(self, instance, identity, revision):
        self.check_identity(instance, identity, revision)
        if instance["running"] or instance["lifecycle"] != "ready" or not instance["available"]:
            raise RpcError(REQUEST_FAILED, "Instance changed or is not stopped and ready")

    def delete_operation(self, location, data, values):
        task_id = self.operation_id(data)
        key = location["id"]
        if values.get("expectedTypeId") != TYPE:
            raise RpcError(INVALID_PARAMS, "Missing instance type guard")
        instance = self.adapter.instance(key)
        self.check_ready(
            instance, values.get("expectedInstanceIdentity"), values.get("expectedConfigRevision")
        )
        if not same_path(location["root"], instance["root"]) or any(
            not same_path(component(location, name), component(instance, name))
            for name in ("core", "models")
        ):
            raise RpcError(REQUEST_FAILED, "Instance location changed")
        event = Event()
        with self.lock:
            if key in self.busy or task_id in self.operations:
                raise RpcError(REQUEST_FAILED, "Model operation in progress")
            if task_id in self.cancelled_operations:
                self.cancelled_operations.pop(task_id)
                raise RpcError(REQUEST_FAILED, "Model deletion cancelled")
            self.busy.add(key)
            self.operations[task_id] = event
        try:
            # Host holds its exclusive maintenance lock. Revalidate operation and
            # component-relative filename immediately before the atomic unlink.
            self.backend.manage(self.adapter, TYPE, "delete-model", instance, values=values)
            fresh = self.adapter.instance(key)
            self.check_ready(fresh, instance["identity"], instance["revision"])
            if any(
                not same_path(component(fresh, name), component(instance, name))
                for name in ("core", "models")
            ):
                raise RpcError(REQUEST_FAILED, "Instance location changed")
            path = model_path(component(fresh, "models"), values["path"])
            if event.is_set():
                raise RpcError(REQUEST_FAILED, "Model deletion cancelled")
            path.unlink()
            return {"message": "Model deleted", "result": {"path": values["path"]}}
        finally:
            with self.lock:
                self.operations.pop(task_id, None)
                self.busy.discard(key)

    def start_model(self, instance, method, payload):
        key = instance["id"]
        self.check_ready(instance, payload.get("identity"), payload.get("revision"))
        cancelled = Event()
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
            with self.lock:
                self.download_jobs[key] = (task_id, cancelled)
        except Exception:
            with self.lock:
                self.busy.discard(key)
            raise

        def run():
            status = "failed"
            try:
                fresh = self.adapter.instance(key)
                self.check_ready(fresh, instance["identity"], instance["revision"])
                if any(
                    not same_path(component(fresh, name), component(instance, name))
                    for name in ("core", "models")
                ):
                    raise RuntimeError("Instance location changed")
                if cancelled.is_set():
                    status = "cancelled"
                    return
                models.mkdir(parents=True, exist_ok=True)
                with tempfile.TemporaryDirectory(
                    prefix=".hanafubuki-model-", dir=models
                ) as staging:
                    child = subprocess.Popen(
                        [
                            argv[0],
                            str(Path(__file__).with_name("model_child.py")),
                            *argv[1:],
                            "--model-staging",
                            staging,
                        ],
                        cwd=core,
                        env=env,
                        stdin=subprocess.PIPE,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    try:
                        while child.poll() is None:
                            if cancelled.wait(0.1):
                                child.kill()
                                child.wait()
                                status = "cancelled"
                                break
                        else:
                            status = "completed" if child.returncode == 0 else "failed"
                    finally:
                        if child.stdin:
                            child.stdin.close()
            except Exception:
                pass
            finally:
                with self.lock:
                    self.download_jobs.pop(key, None)
                    self.busy.discard(key)
                with contextlib.suppress(Exception):
                    self.host.tasks_finish(
                        task_id,
                        status=status,
                        message=f"Model download {status}",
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
