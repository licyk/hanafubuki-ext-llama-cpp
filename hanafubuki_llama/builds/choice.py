"""Keep the requested policy separate from the concrete download."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from hanafubuki_llama.releases.assets import parse_asset
from hanafubuki_llama.releases.catalog import Selection, candidates, ordered, select

from .device import Device


def priorities(device: Device, system: str, arch: str) -> tuple[str, ...]:
    if device.category == "cuda":
        if device.cuda >= 13 and (not device.capability or device.capability >= 7.5):
            return ("cuda-13", "cuda-12")
        if device.cuda >= 12:
            return ("cuda-12",)
    if device.category == "mps" and (system, arch) == ("macos", "arm64"):
        return ("metal",)
    if device.category == "xpu":
        return ("sycl",)
    if device.category == "rocm" and device.rocm:
        return ("rocm",)
    return ()


def cuda_supported(device: Device, build: Selection) -> bool:
    if not build.variant.startswith("cuda-"):
        return True
    asset = parse_asset(build.asset["name"])
    if not asset:
        return False
    try:
        return float(asset.build.removeprefix("cuda-")) <= device.cuda
    except ValueError:
        return False


def choose(
    releases: list[dict[str, Any]],
    system: str,
    arch: str,
    variant: str,
    version: str,
    device: Device,
) -> Selection:
    if variant:
        return select(releases, system, arch, variant, version)
    preferences = priorities(device, system, arch)
    fallback = None
    for release in ordered(releases):
        if version not in ("", "latest", release["tag_name"]):
            continue
        builds = candidates(release, system, arch)
        for target in preferences:
            for option in builds:
                if option.variant == target and cuda_supported(device, option):
                    return replace(option, reason=device.category)
        if fallback is None:
            fallback = next((b for b in builds if b.variant == "cpu"), None)
        if fallback and not preferences:
            break
    if not fallback:
        target = version or "the available releases"
        raise LookupError(f"No complete compatible build in {target} for {system}-{arch}")
    if device.failed:
        reason = "probeFailed"
    elif device.category == "cuda" and not device.cuda:
        reason = "driverUnknown"
    elif device.category == "rocm" and not device.rocm:
        reason = "noHip"
    elif device.category in ("cuda", "rocm", "xpu"):
        reason = "noAcceleratedBuild"
    else:
        reason = "cpu"
    return replace(fallback, reason=reason)
