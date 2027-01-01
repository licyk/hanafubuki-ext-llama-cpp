"""backend/main.py over its protocol, spawned and answered as the host does."""

from __future__ import annotations

import json
import shutil
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from typing import Any

import pytest
from hanafubuki_sdk import HostClient
from support import ROOT

from backend.protocol import plans
from backend.protocol.transport import ProviderApp
from hanafubuki_llama.errors import RpcError
from hanafubuki_llama.installation.record import write_record
from hanafubuki_llama.releases import RELEASES_URL, host_platform

TYPE = "io.github.licyk.llama-cpp:server"
FIXTURE = Path(__file__).parent / "fixtures" / "releases.json"


class Host:
    """Test-only driver translating historical assertions to the real HTTP wire."""

    def __init__(self, data_dir: Path, answers: dict[str, Any]) -> None:
        self.answers = answers
        self.calls = []
        owner = self

        class Bridge(BaseHTTPRequestHandler):
            def do_POST(self):
                assert self.headers["Authorization"] == "Bearer fixture-token"
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                method, params = data["method"], data["payload"]
                try:
                    response = owner.answer(method, params)
                    raw = json.dumps({"result": response}).encode()
                    self.send_response(200)
                except (KeyError, ValueError):
                    raw = b'{"error":"missing instance or method"}'
                    self.send_response(400)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *_):
                pass

        self.bridge = ThreadingHTTPServer(("127.0.0.1", 0), Bridge)
        self.bridge_thread = Thread(target=self.bridge.serve_forever, daemon=True)
        self.bridge_thread.start()
        client = HostClient(
            TYPE.split(":")[0],
            0,
            str(data_dir),
            f"http://127.0.0.1:{self.bridge.server_port}",
            "fixture-token",
        )
        self.app = ProviderApp(client)
        self.app.adapter.fetch_catalog = lambda url, destination: owner.fetch(url, destination)
        self.server = self.app.create_server(0)
        self.worker = Thread(target=self.server.serve_forever, daemon=True)
        self.worker.start()
        self.app.register()

    def answer(self, method, params):
        self.calls.append((method, params))
        if method == "instances.register_type":
            self.descriptor = params["descriptor"]
            return {"typeId": TYPE}
        if method == "extensions.settings.get":
            return self.answers.get("settings.get", {}).get("values", {})
        if method == "host.info":
            return {
                "preferences": {
                    "locale": self.answers.get("host.info", {}).get("locale", "en"),
                    "network": {"proxyMode": "disabled"},
                }
            }
        if method == "instances.get":
            row = next(
                (
                    r
                    for r in self.answers["instances.ofType"]["instances"]
                    if r["id"] == params["instanceId"]
                ),
                None,
            )
            if not row:
                raise KeyError("instance")
            return {
                "instance": {
                    "id": row["id"],
                    "name": row["name"],
                    "configRevision": 1,
                    "componentPaths": row["components"],
                },
                "install": {
                    "type": row["type"],
                    "instanceIdentity": "id1",
                    "lifecycle": {"state": "ready"},
                    "spec": self.answers.get("instances.configuration", {}).get("values", {}),
                },
                "availability": {"state": "available"},
                "installDir": row["path"],
            }
        if method == "tasks.begin":
            return {"id": params["id"]}
        if method == "tasks.finish":
            return {"id": params["id"]}
        raise KeyError(method)

    def fetch(self, url, destination):
        params = {"url": url, "destination": str(destination)}
        self.calls.append(("download.fetch", params))
        callback = self.answers.get("download.fetch")
        if not callback:
            raise RpcError(-32003, "GitHub catalogue unavailable")
        return callback(params)

    def request(self, path, body, token="fixture-token", headers=None):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.server.server_port}" + path,
            data=json.dumps(body).encode(),
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + token,
                **(headers or {}),
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.status, json.load(resp)
        except urllib.error.HTTPError as error:
            return error.code, json.load(error)

    def call(self, method: str, params: Any = None) -> dict[str, Any]:
        params = dict(params or {})
        if method == "initialize":
            return {"result": {"protocolVersion": 2}}
        if method.startswith("provider.manage."):
            # Plan assertions exercise the preserved domain planner, not a removed host endpoint.
            try:
                instance = self.app.adapter.instance(params["instance"]["id"])
                listed = self.answers["instances.ofType"]["instances"][0]
                instance["running"] = listed.get("running", False)
                ctx = self.app.backend.context(self.app.adapter, manual=True)
                return {
                    "result": plans.model(ctx, instance, method.rsplit(".", 1)[1], params["values"])
                }
            except RpcError as exc:
                return {"error": {"code": exc.code, "message": str(exc)}}
        if method.startswith("provider."):
            hooks = {
                "validateSpec": "validate_spec",
                "installOptions": "install_options",
                "installPlan": "install_plan",
                "launchPlan": "launch_plan",
                "launchArguments": "argument_profile",
                "checkUpdate": "check_update",
            }
            hook = hooks[method.split(".")[1]]
            params["typeId"] = params.pop("type")
            if (loc := params.get("instance")) is not None:
                row = self.answers["instances.ofType"]["instances"][0]
                loc.setdefault("root", row["path"])
                if hook != "check_update" or loc.get("components"):
                    loc["components"] = {**row["components"], **loc.get("components", {})}
            if hook == "argument_profile":
                params["config"] = {
                    "launchArgs": params.get("arguments"),
                    "launchArgumentOrigin": "user" if "arguments" in params else "pendingDefault",
                }
            code, result = self.request("/" + self.app.capability + "/provider/" + hook, params)
            if code == 200:
                key = {
                    "validate_spec": "issues",
                    "install_options": "options",
                    "install_plan": "steps",
                }.get(hook)
                return {"result": {key: result} if key else result}
        else:
            rpc = (
                params.get("method")
                if method == "ui.frame.call"
                else "overview"
                if method == "ui.panel.query"
                else "unknown"
            )
            code, result = self.request(
                "/rpc",
                {
                    "method": rpc,
                    "payload": {**(params.get("context") or {}), **(params.get("params") or {})},
                },
            )
            if code == 200:
                return result
        return {
            "error": {
                "code": result.get("code", -32601 if method == "unknown" else -32003),
                "message": result.get("error"),
            }
        }

    def close(self) -> int:
        self.server.shutdown()
        self.server.server_close()
        self.bridge.shutdown()
        self.bridge.server_close()
        self.worker.join(2)
        self.bridge_thread.join(2)
        return 0


@pytest.fixture
def instance(tmp_path):
    root = tmp_path / "instance"
    (root / "core").mkdir(parents=True)
    (root / "models" / "sub").mkdir(parents=True)
    (root / "models" / "a.gguf").write_bytes(b"x" * 3000)
    (root / "models" / "sub" / "b.gguf").write_bytes(b"y")
    (root / "models" / "README.txt").write_text("not a model")
    return root


@pytest.fixture
def host(tmp_path, instance):
    data = tmp_path / "data"
    data.mkdir()

    def fetch(params):
        url = params["url"]
        target = data / params["destination"]
        target.parent.mkdir(parents=True, exist_ok=True)
        if "/tags/" in url:
            rows = json.loads(FIXTURE.read_text())
            target.write_text(
                json.dumps(next(row for row in rows if row["tag_name"] == url.split("/")[-1]))
            )
        else:
            assert url.startswith(RELEASES_URL)
            shutil.copyfile(FIXTURE, target)
        return {"path": str(target), "sha256": ""}

    host = Host(
        data,
        {
            "settings.get": {"values": {"githubMirror": "always"}},
            "host.info": {"platform": host_platform()[0], "locale": "en"},
            "instances.configuration": {"values": {}},
            "instances.ofType": {
                "instances": [
                    {
                        "id": "i1",
                        "name": "llama",
                        "type": TYPE,
                        "path": str(instance),
                        "running": False,
                        "components": {
                            "core": {"path": str(instance / "core"), "external": False},
                            "models": {"path": str(instance / "models"), "external": False},
                        },
                    }
                ]
            },
            "download.fetch": fetch,
        },
    )
    initialized = host.call(
        "initialize",
        {
            "protocolVersion": 2,
            "extension": {"id": "io.github.licyk.llama-cpp", "version": "0.1.0"},
            "dataDir": str(data),
            "locale": "en",
        },
    )
    assert initialized["result"]["protocolVersion"] == 2
    yield host
    assert host.close() == 0


def test_unknown_call_is_reported(host):
    assert host.call("unknown")["error"]["code"] == -32602


def test_validate_spec(host):
    good = host.call("provider.validateSpec", {"type": TYPE, "values": {"variant": "cpu"}})
    assert good["result"] == {"issues": {}}
    bad = host.call(
        "provider.validateSpec", {"type": TYPE, "values": {"variant": "cpu", "version": "x"}}
    )
    assert list(bad["result"]["issues"]) == ["version"]


def test_install_plan_runs_the_script_on_the_managed_python(host):
    system, arch = host_platform()
    if system == "macos":
        variant = "metal" if arch == "arm64" else "cpu"
        asset = f"macos-{arch}.tar.gz"
    else:
        variant = "vulkan"
        asset = f"win-vulkan-{arch}.zip" if system == "windows" else f"ubuntu-vulkan-{arch}.tar.gz"
    values = {
        "version": "b12287",
        "variant": variant,
        "modelSource": "huggingface",
        "hfRepo": "ggml-org/gemma-3-1b-it-GGUF",
        "hfFile": "gemma-3-1b-it-Q4_K_M.gguf",
    }
    response = host.call(
        "provider.installPlan",
        {"type": TYPE, "kind": "reinstall", "values": values, "instance": {"id": "i1"}},
    )
    write, run = response["result"]["steps"]
    assert write["kind"] == "write-file"
    assert write["path"] == "{component.core}/.staging/target.txt"
    assert run["kind"] == "run" and run["cwd"] == "{component.core}"
    command = run["command"]
    assert command[:7] == [
        "{host.python}",
        "{extension.root}/scripts/install.py",
        "--core",
        "{component.core}",
        "--models",
        "{component.models}",
        "--selection",
    ]
    plan = json.loads(command[7].replace("{{", "{").replace("}}", "}"))
    assert plan["tag"] == "b12287" and plan["variant"] == variant
    assert plan["asset"]["name"] == f"llama-b12287-bin-{asset}"
    assert command[8:] == [
        "--github-mirror",
        "always",
        "--hf-mirror",
        "auto",
        "--hf-repo",
        values["hfRepo"],
        "--hf-file",
        values["hfFile"],
        "--force",
    ]


def test_launch_plan(host):
    response = host.call(
        "provider.launchPlan",
        {
            "type": TYPE,
            "role": "ui",
            "port": 4321,
            "values": {"modelSource": "directory", "contextSize": 8192, "extraArgs": "--jinja"},
            "instance": {"id": "i1"},
        },
    )
    program = "llama-server.exe" if host_platform()[0] == "windows" else "llama-server"
    assert response["result"] == {
        "argv": [
            "{component.core}/" + program,
            "--host",
            "127.0.0.1",
            "--port",
            "{port}",
            "--models-dir",
            "{component.models}",
            "--ctx-size",
            "8192",
            "--jinja",
        ],
        "env": {},
    }
    unknown = host.call(
        "provider.launchPlan", {"type": TYPE, "role": "api", "values": {}, "instance": {}}
    )
    assert unknown["error"]["code"] == -32602


def test_old_launch_values_are_ignored_after_the_argument_editor(host):
    request = {
        "type": TYPE,
        "role": "ui",
        "port": 4321,
        "instance": {"id": "i1"},
        "values": {"contextSize": 8192, "gpuLayers": 7, "extraArgs": "--verbose"},
        "launchValues": {"contextSize": 0, "extraArgs": "--jinja"},
    }
    argv = host.call("provider.launchPlan", request)["result"]["argv"]
    assert argv[-5:] == ["--ctx-size", "8192", "--gpu-layers", "7", "--verbose"]
    request["launchValues"] = {"extraArgs": "--port=8088"}
    assert host.call("provider.launchPlan", request)["result"]["argv"][-1] == "--verbose"


def test_dynamic_launch_arguments(host, instance):
    request = {
        "type": TYPE,
        "role": "ui",
        "values": {"contextSize": 4096},
        "launchValues": {"gpuLayers": 7},
        "instance": {"id": "i1", "components": {"core": {"path": str(instance / "core")}}},
    }
    initial = host.call("provider.launchArguments", request)["result"]
    assert initial["defaults"] == ["--ctx-size", "4096"]
    assert initial["port"] is None
    write_record(
        instance / "core",
        {
            "serverHelp": """----- common params -----
-t,    --threads N                      Threads
--host HOST                             Address
--port PORT                             Port
--custom-build                          Build only
--jinja, --no-jinja                     Template
--flash-attn [on|off|auto]              Mode
--control-vector-layer-range START END  Range
"""
        },
    )
    tokens = ["--host", "0.0.0.0", "--port=9090", "-t", "6", "--custom-build", "--alias", "{port}"]
    request["arguments"] = tokens
    profile = host.call("provider.launchArguments", request)["result"]
    assert profile["port"] == 9090 and not profile["issues"]
    assert profile["catalog"]["catalog_revision"] != initial["catalog"]["catalog_revision"]
    args = {item["name"]: item for item in profile["catalog"]["arguments"]}
    assert "custom-build" in args and "ctx-size" not in args
    assert args["threads"]["flags"] == ["--threads", "-t"]
    assert args["jinja"]["exclusive_group"] == args["no-jinja"]["exclusive_group"] == "jinja"
    assert args["flash-attn"]["choices"] == ["on", "off", "auto"]
    assert args["control-vector-layer-range"]["min_values"] == 2
    argv = host.call("provider.launchPlan", dict(request, port=9090))["result"]["argv"]
    assert argv[1:5] == ["--host", "0.0.0.0", "--port", "{port}"]
    assert argv.count("--port") == 1 and argv[-1] == "{{port}}" and "--ctx-size" not in argv
    cleared = host.call("provider.launchPlan", dict(request, port=4321, arguments=[]))["result"][
        "argv"
    ]
    assert "--ctx-size" not in cleared and "--gpu-layers" not in cleared
    for tokens, key in [
        (["--port", "0"], "port"),
        (["--host=localhost", "--host=0.0.0.0"], "host"),
        (["-t", "abc"], "threads"),
    ]:
        result = host.call("provider.launchArguments", dict(request, arguments=tokens))["result"]
        assert key in result["issues"]


def frame(host, method, params=None):
    frame = "builds" if method == "builds" else "releases"
    return host.call(
        "ui.frame.call",
        {"frame": frame, "method": method, "context": {"instanceId": "i1"}, "params": params},
    )["result"]


def test_catalogues_and_real_files_share_the_resolved_choices(host, instance):
    def options(source, values):
        return host.call(
            "provider.installOptions", {"type": TYPE, "source": source, "values": values}
        )["result"]["options"]

    releases = options("releases", {"variant": "cpu"})
    assert [v["value"] for v in releases] == ["b12289", "b12287", "b12284"]
    builds = options("builds", {"version": "b12287"})
    assert any(v["value"] == "cpu" and not v["disabled"] for v in builds)
    assert sum(k == "download.fetch" for k, _ in host.calls) == 1
    host.answers["instances.configuration"] = {"values": {"variant": "cpu"}}
    current = frame(host, "status")
    assert current["installed"] is None and current["models"] == 2
    write_record(instance / "core", {"tag": "b12284", "variant": "cpu", "asset": "test.tar.gz"})
    server = "llama-server.exe" if host_platform()[0] == "windows" else "llama-server"
    (instance / "core" / server).touch()
    assert frame(host, "status")["installed"]["tag"] == "b12284"
    catalog = frame(host, "releases")
    assert catalog["latest"]["tag"] == "b12289" and catalog["hasUpdate"]
    assert catalog["rows"][0]["build"]["variant"] == "cpu"
    assert frame(host, "builds")["recommendation"]
    params = {"panel": "status", "block": "install", "context": {"instanceId": "i1"}}
    overview = host.call("ui.panel.query", params)["result"]["rows"]
    assert {"label": "Installed version", "value": "b12284"} in overview
    host.answers["instances.configuration"] = {"values": {"version": "b12284", "variant": "cpu"}}
    assert not frame(host, "releases")["hasUpdate"]
    assert frame(host, "builds")["recommendation"]["tag"] == "b12284"
    assert frame(host, "releases", {"tag": "b12287"})["rows"][0]["tag"] == "b12287"
    (instance / "core" / ".hanafubuki-llama.json").write_text("{")
    assert frame(host, "status")["installed"] is None
    assert (instance / "core" / server).is_file()
    assert frame(host, "status")["serverPresent"]
    overview = host.call("ui.panel.query", params)["result"]["rows"]
    assert {"label": "Installed version", "value": "Version not recorded"} in overview


def test_an_instance_of_another_extension_is_refused(host):
    response = host.call(
        "ui.panel.query", {"panel": "status", "block": "install", "context": {"instanceId": "x"}}
    )
    assert response["error"]["code"] == -32602


def test_an_old_record_is_cleaned_and_refreshed(host, instance):
    core = instance / "core"
    write_record(
        core,
        {
            "tag": "b12284",
            "variant": "cpu",
            "legacy": {"nested": True},
            "oldRuntime": "cuda-12",
        },
    )
    params = {
        "type": TYPE,
        "role": "ui",
        "values": {},
        "instance": {"id": "i1", "components": {"core": {"path": str(core)}}},
    }
    profile = host.call("provider.launchArguments", params)["result"]
    assert profile["catalog"]
    record = json.loads((core / ".hanafubuki-llama.json").read_text())
    assert record == {"tag": "b12284", "variant": "cpu"}
    assert not any(method == "config.normalize" for method, _ in host.calls)


def test_an_unsplittable_extra_argument_is_an_issue_not_a_crash(host, instance):
    params = {
        "type": TYPE,
        "role": "ui",
        "values": {"extraArgs": "--alias 'open"},
        "instance": {"id": "i1", "components": {"core": {"path": str(instance / "core")}}},
    }
    result = host.call("provider.launchArguments", params)["result"]
    assert "extraArgs" in result["issues"]


def test_the_releases_cache_is_written_in_the_data_directory(host, tmp_path, instance):
    write_record(instance / "core", {"tag": "b12289", "variant": "cpu"})
    frame(host, "releases")
    cached = json.loads((tmp_path / "data" / "cache" / "releases.json").read_text())
    assert cached[0]["tag_name"] == "b12289"


def test_the_update_check_reads_core_where_the_host_says_it_is(host, tmp_path):
    # A `core` the user moved out of the root: the check follows the component map.
    core = tmp_path / "elsewhere" / "core"
    core.mkdir(parents=True)
    write_record(core, {"tag": "b12289", "variant": "cpu"})
    components = {
        "core": {"path": str(core), "external": False},
        "models": {"path": str(tmp_path / "models"), "external": False},
    }
    answer = host.call(
        "provider.checkUpdate",
        {"type": TYPE, "values": {}, "instance": {"id": "i1", "components": components}},
    )
    if host_platform() == ("linux", "x64"):
        assert answer["result"] == {"current": "b12289", "latest": "b12289", "hasUpdate": False}
    missing = host.call(
        "provider.checkUpdate", {"type": TYPE, "values": {}, "instance": {"id": "i1"}}
    )
    assert missing["error"]["code"] == -32602


def test_an_instance_pinned_to_its_build_has_no_update(host, instance):
    write_record(instance / "core", {"tag": "b12284", "variant": "cpu"})
    components = {
        "core": {"path": str(instance / "core"), "external": False},
        "models": {"path": str(instance / "models"), "external": False},
    }

    def check(values):
        return host.call(
            "provider.checkUpdate",
            {"type": TYPE, "values": values, "instance": {"id": "i1", "components": components}},
        )

    if host_platform() == ("linux", "x64"):
        pinned = check({"version": "b12284", "variant": "cpu"})["result"]
        assert not pinned["hasUpdate"] and pinned["notes"] == "Release pinned"
        other = check({"version": "b12287", "variant": "cpu"})["result"]
        assert not other["hasUpdate"] and other["latest"] == "b12287"


def test_the_update_check_of_an_instance_with_nothing_installed_fails(host, instance):
    components = {
        "core": {"path": str(instance / "core"), "external": False},
        "models": {"path": str(instance / "models"), "external": False},
    }
    answer = host.call(
        "provider.checkUpdate",
        {"type": TYPE, "values": {}, "instance": {"id": "i1", "components": components}},
    )
    assert "missing" in answer["error"]["message"]


def test_the_panel_reads_the_components_the_host_lists(tmp_path, instance):
    # `models` a folder of the user's elsewhere: the panel lists that one.
    mine = tmp_path / "my-models"
    mine.mkdir()
    (mine / "c.gguf").write_bytes(b"z")
    listed = {
        "id": "i1",
        "name": "llama",
        "type": TYPE,
        "path": str(instance),
        "running": False,
        "components": {
            "core": {"path": str(instance / "core"), "external": False},
            "models": {"path": str(mine), "external": True},
        },
    }
    data = tmp_path / "data2"
    data.mkdir()
    host = Host(
        data,
        {
            "host.info": {"locale": "en"},
            "instances.configuration": {"values": {}},
            "instances.ofType": {"instances": [listed]},
        },
    )
    host.call(
        "initialize",
        {
            "protocolVersion": 2,
            "extension": {"id": "io.github.licyk.llama-cpp"},
            "dataDir": str(data),
        },
    )
    assert frame(host, "status")["modelPath"] == str(mine)
    assert frame(host, "status")["models"] == 1
    assert host.close() == 0


def test_history_uses_its_page_and_stale_cache_survives_a_failed_refresh(host, tmp_path):
    import os

    frame(host, "releases", {"page": 2})
    assert any(k == "download.fetch" and a["url"].endswith("&page=2") for k, a in host.calls)
    frame(host, "releases")
    cache = tmp_path / "data" / "cache" / "releases.json"
    os.utime(cache, (0, 0))
    del host.answers["download.fetch"]
    assert frame(host, "releases")["stale"]
    error = host.call(
        "ui.frame.call",
        {
            "context": {"instanceId": "i1"},
            "frame": "releases",
            "method": "releases",
            "params": {"refresh": True},
        },
    )
    assert "GitHub" in error["error"]["message"]
    assert cache.is_file()


def test_an_exact_pin_cannot_turn_into_an_unrequested_update(host, instance):
    values = {"version": "b12287", "variant": "cpu"}
    write_record(instance / "core", {"tag": "b12287", "variant": "cpu"})
    params = {
        "type": TYPE,
        "kind": "update",
        "instance": {"id": "i1", "components": {"core": {"path": str(instance / "core")}}},
        "values": values,
    }
    assert host.call("provider.installPlan", params)["error"]["code"] == -32003
    params["values"]["version"] = "latest"
    run = host.call("provider.installPlan", params)["result"]["steps"][-1]
    assert "b12289" in str(run["command"]) and "--force" not in run["command"]


def operation(host, op, **values):
    return host.call(
        "provider.manage." + op, {"type": TYPE, "instance": {"id": "i1"}, "values": values}
    )


@pytest.mark.parametrize("source", ["file", "huggingface", "directory"])
def test_model_management(host, instance, source):
    host.answers["instances.configuration"] = {
        "values": {
            "modelSource": source,
            "model": str(instance / "models/a.gguf"),
            "hfFile": "folder/a.gguf",
        }
    }
    data = host.call(
        "ui.frame.call", {"frame": "models", "method": "models", "context": {"instanceId": "i1"}}
    )["result"]
    assert data["selected"] == ("a.gguf" if source != "directory" else None)
    assert [(row["name"], row["size"]) for row in data["rows"]] == [
        ("a.gguf", 3000),
        ("sub/b.gguf", 1),
    ]
    assert data["rows"][0]["modified"] > 0
    params = {"hfRepo": "owner/name", "hfFile": "dir/{test}.gguf"}
    step = operation(host, "download-model", **params)["result"]["steps"][0]
    assert step["command"][0] == "{host.python}"
    assert "--hf-file=dir/{{test}}.gguf" in step["command"]
    assert "--only-model" in step["command"]
    assert "error" in operation(host, "download-model", hfRepo="owner/name", hfFile="../evil.gguf")
    assert "error" in operation(host, "download-model", hfRepo="owner/name", hfFile="C:evil.gguf")
    delete = operation(host, "delete-model", path="sub/b.gguf")["result"]["steps"][0]
    assert delete["command"][-1] == "--delete-model=sub/b.gguf"
    assert (instance / "models/sub/b.gguf").exists()
    host.answers["instances.ofType"]["instances"][0]["running"] = True
    assert "error" in operation(host, "delete-model", path="a.gguf")
    assert "error" in operation(host, "download-model", **params)


def test_refuse_unsafe_model_paths(host, instance):
    import os

    outside = instance / "other.gguf"
    outside.write_bytes(b"keep")
    (instance / "models/directory.gguf").mkdir()
    for path in [
        "../other.gguf",
        "sub/../a.gguf",
        r"..\other.gguf",
        str(outside),
        "README.txt",
        "directory.gguf",
    ]:
        assert "error" in operation(host, "delete-model", path=path)
    linked = instance / "models" / "linked"
    external = instance / "external"
    external.mkdir()
    original = external / "keep.gguf"
    original.write_bytes(b"keep")
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(external), str(linked))
    else:
        linked.symlink_to(external, target_is_directory=True)
    assert "error" in operation(host, "delete-model", path="linked/keep.gguf")
    assert original.read_bytes() == b"keep"
    assert outside.read_bytes() == b"keep"


def test_native_provider_and_rpc_are_separately_authenticated(host, instance):
    native = "/" + host.app.capability + "/provider/validate_spec"
    payload = {"typeId": TYPE, "values": {"variant": "cpu"}}
    assert host.request(native, payload, token="wrong")[0] == 200  # capability, native only
    assert host.request(native, payload, headers={"Origin": "https://untrusted.invalid"})[0] == 403
    assert host.request(native, payload, headers={"Sec-Fetch-Site": "same-origin"})[0] == 403
    assert host.request("/provider/validate_spec", payload)[0] == 404
    request = {"method": "models", "payload": {"instanceId": "i1"}}
    assert host.request("/rpc", request, token="wrong")[0] == 401
    assert host.request("/rpc", request)[1]["result"]["rows"]
    request["payload"]["instanceId"] = "not-owned"
    assert host.request("/rpc", request)[0] == 400


def native_operation(host, instance, **values):
    row = host.answers["instances.ofType"]["instances"][0]
    return {
        "typeId": TYPE,
        "operation": "delete-model",
        "taskId": "ext-op:i1:delete-model:123",
        "instance": {"id": "i1", "root": str(instance), "components": row["components"]},
        "values": {
            "path": "sub/b.gguf",
            "expectedInstanceIdentity": "id1",
            "expectedConfigRevision": 1,
            "expectedTypeId": TYPE,
            **values,
        },
    }


def test_native_model_removal_requires_host_operation_and_guards(host, instance):
    endpoint = "/" + host.app.capability + "/provider/operation"
    request = native_operation(host, instance, expectedConfigRevision=0)
    assert host.request(endpoint, request)[0] == 400
    assert (
        host.request(endpoint, native_operation(host, instance, expectedTypeId="unknown"))[0] == 400
    )
    assert (
        host.request(endpoint, native_operation(host, instance, expectedInstanceIdentity="other"))[
            0
        ]
        == 400
    )
    assert host.request(endpoint, native_operation(host, instance, path="../other.gguf"))[0] == 400
    assert (
        host.request(
            "/rpc",
            {
                "method": "delete-model",
                "payload": {
                    "instanceId": "i1",
                    "identity": "id1",
                    "revision": 1,
                    "path": "sub/b.gguf",
                },
            },
        )[0]
        == 400
    )
    assert (instance / "models/sub/b.gguf").exists()
    request = native_operation(host, instance)
    assert host.request(endpoint, request, headers={"Origin": "http://127.0.0.1"})[0] == 403
    with host.app.lock:
        host.app.busy.add("i1")
    assert host.request(endpoint, request)[0] == 400
    with host.app.lock:
        host.app.busy.clear()
    request["instance"]["root"] = str(instance.parent)
    assert host.request(endpoint, request)[0] == 400
    assert (instance / "models/sub/b.gguf").exists()
    response = host.request(endpoint, native_operation(host, instance))
    assert response == (200, {"message": "Model deleted", "result": {"path": "sub/b.gguf"}})
    assert not (instance / "models/sub/b.gguf").exists()
    assert (instance / "models/a.gguf").exists()
    assert not host.app.busy and not host.app.operations
    assert not any(m == "tasks.begin" for m, _ in host.calls), "host owns operation task"


def test_provider_cancel_precedes_delete_without_mutation(host, instance):
    request = native_operation(host, instance)
    prefix = "/" + host.app.capability + "/provider/"
    cancel = {k: request[k] for k in ("typeId", "operation", "taskId")}
    assert host.request(prefix + "operation_cancel", cancel)[0] == 200
    assert host.request(prefix + "operation", request)[0] == 400
    assert (instance / "models/sub/b.gguf").exists()
    assert not host.app.busy and not host.app.operations


def test_cancel_long_download_kills_child_and_cleans_private_staging(host, instance, monkeypatch):
    import time
    from threading import Event

    started = Event()
    ended = Event()
    staging = []

    class Child:
        stdin = None
        returncode = None

        def __init__(self, argv, **kwargs):
            directory = Path(argv[argv.index("--model-staging") + 1])
            staging.append(directory)
            (directory / "model.tmp").write_bytes(b"partial")
            started.set()

        def poll(self):
            return self.returncode

        def kill(self):
            self.returncode = 1

        def wait(self):
            ended.set()
            return self.returncode

    monkeypatch.setattr("backend.protocol.transport.subprocess.Popen", Child)
    payload = {
        "instanceId": "i1",
        "identity": "id1",
        "revision": 1,
        "hfRepo": "owner/name",
        "hfFile": "one.gguf",
    }
    code, response = host.request("/rpc", {"method": "download-model", "payload": payload})
    assert code == 200
    assert started.wait(5)
    task_id = response["result"]["taskId"]
    assert (
        host.request("/rpc", {"method": "models", "payload": payload})[1]["result"][
            "downloadTaskId"
        ]
        == task_id
    )
    assert (
        host.request(
            "/rpc", {"method": "cancel-download-model", "payload": {**payload, "taskId": "bad"}}
        )[0]
        == 400
    )
    assert (
        host.request(
            "/rpc",
            {
                "method": "cancel-download-model",
                "payload": {**payload, "taskId": task_id, "revision": 0},
            },
        )[0]
        == 400
    )
    assert not ended.is_set()
    assert (
        host.request(
            "/rpc", {"method": "cancel-download-model", "payload": {**payload, "taskId": task_id}}
        )[0]
        == 200
    )
    assert ended.wait(5)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and not any(m == "tasks.finish" for m, _ in host.calls):
        time.sleep(0.05)
    assert any(m == "tasks.finish" and p["status"] == "cancelled" for m, p in host.calls)
    assert not staging[0].exists()
    assert not host.app.busy and not host.app.download_jobs
    assert (instance / "models/a.gguf").exists()
    assert (instance / "models/sub/b.gguf").exists()


@pytest.mark.parametrize(
    ("preference", "environment", "system", "expected"),
    [
        ("auto", "C.UTF-8", "Chinese (Simplified)_China", "zh"),
        ("auto", "C.UTF-8", "English_United States", "en"),
        ("auto", "POSIX", "zh_CN", "zh"),
        ("auto", "zh_CN.UTF-8", "English_United States", "zh"),
        ("auto", "en_US.UTF-8", "Chinese (Simplified)_China", "en"),
        ("auto", "de_DE.UTF-8", "Chinese (Simplified)_China", "en"),
        ("zh-CN", "en_US.UTF-8", "English_United States", "zh"),
        ("en-US", "zh_CN.UTF-8", "Chinese (Simplified)_China", "en"),
        ("Chinese (Simplified)_China", "C.UTF-8", "English_United States", "zh"),
    ],
)
def test_native_backend_locale(host, monkeypatch, preference, environment, system, expected):
    import locale

    monkeypatch.delenv("LC_ALL", raising=False)
    monkeypatch.delenv("LC_MESSAGES", raising=False)
    monkeypatch.setenv("LANG", environment)
    monkeypatch.setattr(locale, "getlocale", lambda: (system, "936"))
    host.answers["host.info"]["locale"] = preference
    params = {"panel": "status", "block": "install", "context": {"instanceId": "i1"}}
    result = host.call("ui.panel.query", params)["result"]["rows"]
    labels = json.loads((ROOT / "locales" / f"{expected}.json").read_text("utf-8"))["status"]
    assert labels["release"] in {row["label"] for row in result}
    assert labels["models"] in {row["label"] for row in result}
