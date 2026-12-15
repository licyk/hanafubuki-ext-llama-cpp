"""Opt-in network install, server startup and inference with actual published binaries."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest
from support import PYTHON, ROOT, SD_WEBUI_ALL_IN_ONE, environment

from hanafubuki_llama.installation.record import read_record
from hanafubuki_llama.releases import host_platform
from hanafubuki_llama.server.spec import server_argv


def install(root: Path, *args: str) -> dict:
    env = {**os.environ, **environment(SD_WEBUI_ALL_IN_ONE)}
    command = [
        PYTHON,
        str(ROOT / "scripts" / "install.py"),
        "--core",
        str(root / "core"),
        "--models",
        str(root / "models"),
        "--github-mirror",
        "auto",
        *args,
    ]
    subprocess.run(command, env=env, check=True, timeout=1200)
    record = read_record(root / "core")
    assert record and record["tag"].startswith("b")
    print(record, flush=True)
    return record


def infer(root: Path, params: dict, tag: str) -> str:
    core, models = root / "core", root / "models"
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    argv = [
        arg.replace("{component.core}", str(core))
        .replace("{component.models}", str(models))
        .replace("{port}", str(port))
        for arg in server_argv(params, host_platform()[0])
    ]
    version = subprocess.run([argv[0], "--version"], capture_output=True, text=True, timeout=60)
    assert tag.removeprefix("b") in version.stdout + version.stderr
    url = f"http://127.0.0.1:{port}"
    log = root / "server.log"
    with log.open("wb") as output:
        server = subprocess.Popen(argv, stdout=output, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 90
            while True:
                try:
                    with urllib.request.urlopen(url + "/health", timeout=2) as response:
                        assert response.status == 200
                        break
                except OSError:
                    assert server.poll() is None and time.monotonic() < deadline, log.read_text()[
                        -1000:
                    ]
                    time.sleep(0.5)
            req = urllib.request.Request(
                url + "/completion",
                data=json.dumps(
                    {
                        "prompt": "Once upon a time,",
                        "n_predict": 8,
                        "temperature": 0,
                        "stream": False,
                    }
                ).encode(),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=60) as response:
                result = json.load(response)
            print("Predicted tokens", result["tokens_predicted"], flush=True)
            assert result["tokens_predicted"] > 0
        finally:
            server.terminate()
            server.wait(timeout=20)
    return log.read_text(errors="replace")


@pytest.mark.skipif(
    os.environ.get("LLAMA_CPP_REAL_TEST") != "1", reason="set LLAMA_CPP_REAL_TEST=1"
)
def test_explicit_cpu_with_hugging_face_model(tmp_path):
    repo = "ggml-org/models"
    path = "tinyllamas/stories260K.gguf"
    record = install(tmp_path, "--variant", "cpu", "--hf-repo", repo, "--hf-file", path)
    assert record["variant"] == "cpu"
    assert (tmp_path / "models" / "stories260K.gguf").stat().st_size == 1185376
    infer(
        tmp_path,
        {"modelSource": "huggingface", "hfRepo": repo, "hfFile": path, "contextSize": 256},
        record["tag"],
    )


@pytest.mark.skipif(
    not os.environ.get("LLAMA_CPP_CUDA_MODEL"),
    reason="set LLAMA_CPP_CUDA_MODEL to a local GGUF for a real NVIDIA install",
)
def test_automatic_cuda_and_local_model(tmp_path):
    model = Path(os.environ["LLAMA_CPP_CUDA_MODEL"]).resolve(strict=True)
    record = install(tmp_path)
    assert record["variant"].startswith("cuda-") and record["runtimeSha256"]
    log = infer(
        tmp_path,
        {
            "modelSource": "file",
            "model": str(model),
            "contextSize": 1024,
            "gpuLayers": 99,
            "extraArgs": "--parallel 1 --verbosity 5",
        },
        record["tag"],
    )
    lines = [line for line in log.splitlines() if "offloaded" in line or "CUDA" in line]
    print("\n".join(lines[:16]))
    assert "CUDA" in log and any(
        "offloaded " in line and "offloaded 0" not in line for line in lines
    )
