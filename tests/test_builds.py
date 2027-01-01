"""The download set is a function of a device snapshot and the actual files."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from hanafubuki_llama.builds.choice import choose
from hanafubuki_llama.builds.device import Device, detect
from hanafubuki_llama.releases.catalog import ordered

CUDA = Device("cuda", cuda=13.5, capability=8.6)


@pytest.fixture
def release():
    return json.loads((Path(__file__).parent / "fixtures" / "b13299.json").read_text())


@pytest.mark.parametrize(
    ("system", "arch", "device", "variant", "reason"),
    [
        ("linux", "x64", CUDA, "cuda-13", "cuda"),
        ("linux", "x64", Device("cuda", cuda=12.8), "cuda-12", "cuda"),
        ("linux", "x64", Device("cuda", cuda=13.1), "cuda-12", "cuda"),
        ("linux", "x64", Device("cuda", cuda=13.5, capability=6.1), "cuda-12", "cuda"),
        ("linux", "x64", Device("cuda", cuda=12.1), "cpu", "noAcceleratedBuild"),
        ("windows", "x64", Device("cuda", cuda=12.4), "cuda-12", "cuda"),
        ("windows", "arm64", CUDA, "cuda-13", "cuda"),
        ("linux", "x64", Device("rocm", rocm=True), "rocm", "rocm"),
        ("windows", "x64", Device("rocm"), "cpu", "noHip"),
        ("linux", "x64", Device("xpu"), "sycl", "xpu"),
        ("macos", "arm64", Device("mps"), "metal", "mps"),
        ("linux", "x64", Device("cuda"), "cpu", "driverUnknown"),
        ("linux", "x64", Device("cpu", failed=True), "cpu", "probeFailed"),
        ("linux", "x64", Device("cpu"), "cpu", "cpu"),
    ],
)
def test_platforms(release, system, arch, device, variant, reason):
    result = choose([release], system, arch, "", "", device)
    assert (result.tag, result.variant, result.reason) == ("b13299", variant, reason)
    assert bool(result.cudart) == variant.startswith("cuda")
    assert result.document()["asset"]["digest"].startswith("sha256:")


@pytest.mark.parametrize("platform,category", [("linux", "cuda"), ("darwin", "mps")])
def test_detector_uses_host_category_with_one_snapshot(monkeypatch, platform, category):
    from sd_webui_all_in_one.pytorch_manager import gpu_detector as gpu

    # The real AIO classifier prioritizes Metal on macOS, regardless of the
    # supplied PCI card snapshot. Make this synthetic fixture deterministic
    # without replacing the classifier or modifying Python's global sys.platform.
    monkeypatch.setattr(gpu, "sys", SimpleNamespace(platform=platform))
    calls = []
    probes = []

    def devices():
        calls.append("snapshot")
        return [
            {"Name": "Intel(R) Arc", "AdapterCompatibility": "Intel"},
            {"Name": "NVIDIA GeForce RTX 3090", "AdapterCompatibility": "NVIDIA"},
        ]

    monkeypatch.setattr(gpu, "get_gpu_list", devices)

    def cuda_version():
        probes.append("cuda-version")
        return 13.5

    def cuda_capability():
        probes.append("cuda-capability")
        return 8.6

    monkeypatch.setattr(gpu, "get_cuda_version", cuda_version)
    monkeypatch.setattr(gpu, "get_cuda_comp_cap", cuda_capability)
    device = detect()
    assert calls == ["snapshot"]
    assert device.category == category
    assert device.names == ("Intel(R) Arc", "NVIDIA GeForce RTX 3090")
    if category == "cuda":
        assert probes == ["cuda-version", "cuda-capability"]
        assert (device.cuda, device.capability) == (13.5, 8.6)
    else:
        assert probes == []
        assert (device.cuda, device.capability) == (0.0, 0.0)

    def failed():
        raise OSError("driver offline")

    monkeypatch.setattr(gpu, "get_gpu_list", failed)
    assert detect().failed


def test_intel_mac_requires_real_file(release):
    with pytest.raises(LookupError, match="macos-x64"):
        choose([release], "macos", "x64", "", "", Device("mps"))
    release["assets"].append(
        {
            "name": "llama-b13299-bin-macos-x64.tar.gz",
            "browser_download_url": "https://example.com/macos",
        }
    )
    assert choose([release], "macos", "x64", "", "", Device("mps")).variant == "cpu"


def test_upload_pending_respects_both_pins(release):
    uploading = json.loads(json.dumps(release).replace("b13299", "b13300"))
    for file in uploading["assets"]:
        if file["name"].startswith("cudart-"):
            file["state"] = "starter"
    docs = [release, uploading]
    assert choose(docs, "linux", "x64", "", "", CUDA).tag == "b13299"
    assert choose(docs, "linux", "x64", "cuda-12", "", Device("cpu")).tag == "b13299"
    assert choose(docs, "linux", "x64", "", "b13300", CUDA).variant == "cpu"
    assert choose(docs, "linux", "x64", "cpu", "b13299", CUDA).tag == "b13299"
    with pytest.raises(LookupError, match="no cuda-13"):
        choose(docs, "linux", "x64", "cuda-13", "b13300", CUDA)
    result = choose(docs, "linux", "x64", "cuda-13", "b13299", CUDA)
    assert (result.cudart or {})["name"] == "cudart-llama-b13299-bin-ubuntu-cuda-13.5-x64.tar.gz"
    assert (choose(docs, "windows", "x64", "cuda-12", "b13299", CUDA).cudart or {})[
        "name"
    ] == "cudart-llama-bin-win-cuda-12.4-x64.zip"


@pytest.mark.parametrize(
    "wrong",
    [
        "b13299-bin-win-cuda-12.5-x64.zip",
        "b13298-bin-win-cuda-12.4-x64.zip",
        "bin-win-cuda-12.4-arm64.zip",
    ],
)
def test_runtime_must_be_an_exact_match(release, wrong):
    for a in release["assets"]:
        if a["name"] == "cudart-llama-bin-win-cuda-12.4-x64.zip":
            a["name"] = "cudart-llama-" + wrong
    with pytest.raises(LookupError):
        choose([release], "windows", "x64", "cuda-12", "", CUDA)


def test_numeric_release_order():
    rows = ordered(
        [{"tag_name": tag} for tag in ("b9999", "v1.1.1", "b10000")]
        + [{"tag_name": "b10001", "draft": True}]
    )
    assert [row["tag_name"] for row in rows] == ["b10000", "b9999"]
