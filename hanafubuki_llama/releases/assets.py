"""Desktop file names and the platform + build combinations they describe."""

from __future__ import annotations

import platform
import re
from dataclasses import dataclass
from typing import Any

# The variants a user picks, in the order the form lists them.
VARIANTS = ("cpu", "cuda-12", "cuda-13", "vulkan", "rocm", "sycl", "openvino", "metal")

# What the releases build for each platform (checked against a recorded
# release by the tests, so a change upstream shows up there).
SUPPORTED: dict[tuple[str, str], tuple[str, ...]] = {
    ("linux", "x64"): ("cpu", "cuda-12", "cuda-13", "vulkan", "rocm", "sycl", "openvino"),
    ("linux", "arm64"): ("cpu", "cuda-13", "vulkan"),
    ("windows", "x64"): ("cpu", "cuda-12", "cuda-13", "vulkan", "rocm", "sycl", "openvino"),
    ("windows", "arm64"): ("cpu", "cuda-13", "vulkan"),
    ("macos", "arm64"): ("cpu", "metal"),
    ("macos", "x64"): ("cpu",),
}

_ASSET = re.compile(
    r"^(?P<cudart>cudart-)?llama-(?:(?P<tag>b\d+)-)?bin-(?P<os>ubuntu|win|macos)"
    r"(?:-(?P<build>.+?))?-(?P<arch>x64|arm64)\.(?:tar\.gz|zip)$"
)
_OS = {"ubuntu": "linux", "win": "windows", "macos": "macos"}


@dataclass(frozen=True)
class AssetName:
    """What an asset's name says about it."""

    cudart: bool
    tag: str | None
    os: str
    arch: str
    # The part between the OS and the architecture (``cuda-12.4``), or "".
    build: str

    @property
    def variants(self) -> tuple[str, ...]:
        """The variants this build serves.

        Returns:
            Them; none for a build this extension does not offer.
        """
        return _variants(self.os, self.arch, self.build)


def host_platform() -> tuple[str, str]:
    """This machine's operating system and architecture, as the assets name them.

    Returns:
        ``(os, arch)``, e.g. ``("linux", "x64")``; an unknown one keeps its own name.
    """
    system = {"Linux": "linux", "Windows": "windows", "Darwin": "macos"}.get(
        platform.system(), platform.system().lower()
    )
    machine = platform.machine().lower()
    arch = {"x86_64": "x64", "amd64": "x64", "aarch64": "arm64", "arm64": "arm64"}.get(
        machine, machine
    )
    return system, arch


def supported_variants(os_name: str, arch: str) -> tuple[str, ...]:
    """The variants a platform has builds of.

    Args:
        os_name: ``linux``, ``windows`` or ``macos``.
        arch: ``x64`` or ``arm64``.

    Returns:
        Its variants; none for a platform llama.cpp does not build for.
    """
    return SUPPORTED.get((os_name, arch), ())


def parse_asset(name: str) -> AssetName | None:
    """Reads an asset's name.

    Args:
        name: The asset's file name.

    Returns:
        What it says, or ``None`` for an asset that is no build of a desktop platform.
    """
    if "/" in name or "\\" in name:
        return None
    match = _ASSET.fullmatch(name)
    if match is None:
        return None
    return AssetName(
        cudart=bool(match["cudart"]),
        tag=match["tag"],
        os=_OS[match["os"]],
        arch=match["arch"],
        build=match["build"] or "",
    )


def digest(asset: dict[str, Any]) -> str | None:
    """An asset's SHA-256 as GitHub reports it (``sha256:<hex>``).

    Args:
        asset: The API's asset.

    Returns:
        The hex digest, or ``None`` when GitHub gives none.
    """
    value = asset.get("digest")
    if isinstance(value, str) and re.fullmatch("sha256:[a-fA-F0-9]{64}", value):
        return value.removeprefix("sha256:").lower()
    return None


def _variants(os_name: str, arch: str, build: str) -> tuple[str, ...]:
    if build in ("", "cpu"):
        # Only the Apple silicon build has Metal.
        return ("cpu", "metal") if (os_name, arch) == ("macos", "arm64") else ("cpu",)
    if build in ("vulkan", "sycl", "sycl-fp32"):
        return ("sycl",) if build.startswith("sycl") else (build,)
    for prefix, variant in (
        ("cuda-12.", "cuda-12"),
        ("cuda-13.", "cuda-13"),
        ("rocm-", "rocm"),
        ("openvino-", "openvino"),
    ):
        if build.startswith(prefix):
            return (variant,)
    return ()
