"""Match complete b-numbered builds, including GitHub prereleases still uploading."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .assets import AssetName, digest, parse_asset

REPOSITORY = "ggml-org/llama.cpp"
API = f"https://api.github.com/repos/{REPOSITORY}/releases"
PAGE_SIZE = 20
RELEASES_URL = f"{API}?per_page={PAGE_SIZE}"
TAG = re.compile(r"b[0-9]+")
Asset = dict[str, Any]


@dataclass(frozen=True)
class Selection:
    tag: str
    asset: Asset
    cudart: Asset | None
    variant: str
    reason: str = "manual"

    def document(self) -> dict[str, Any]:
        def file(raw: Asset) -> Asset:
            return {
                "name": raw["name"],
                "browser_download_url": raw["browser_download_url"],
                "digest": raw.get("digest"),
                "size": raw.get("size"),
            }

        return {
            "tag": self.tag,
            "variant": self.variant,
            "asset": file(self.asset),
            "cudart": file(self.cudart) if self.cudart else None,
            "reason": self.reason,
        }


def ordered(releases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    valid = {}
    for release in releases:
        if not isinstance(release, dict) or release.get("draft"):
            continue
        tag = release.get("tag_name")
        if isinstance(tag, str) and TAG.fullmatch(tag):
            valid[tag] = release
    return [valid[tag] for tag in sorted(valid, key=lambda v: int(v[1:]), reverse=True)]


def candidates(release: dict[str, Any], os_name: str, arch: str) -> list[Selection]:
    tag = release["tag_name"]
    builds: list[tuple[AssetName, Asset]] = []
    runtimes = {}
    assets = release.get("assets")
    if not isinstance(assets, list):
        return []
    for asset in assets:
        if (
            not isinstance(asset, dict)
            or asset.get("state", "uploaded") != "uploaded"
            or asset.get("size") == 0
        ):
            continue
        if not asset.get("browser_download_url") or (asset.get("digest") and not digest(asset)):
            continue
        parsed = parse_asset(str(asset.get("name", "")))
        if not parsed or (parsed.os, parsed.arch) != (os_name, arch):
            continue
        if parsed.cudart and parsed.tag in (None, tag):
            runtimes[parsed.build] = asset
        elif not parsed.cudart and parsed.tag == tag:
            builds.append((parsed, asset))
    result = []
    for build, asset in builds:
        runtime = runtimes.get(build.build)
        for variant in build.variants:
            if variant.startswith("cuda-") and not runtime:
                continue
            result.append(Selection(tag, asset, runtime, variant))
    return result


def select(
    releases: list[dict[str, Any]], os_name: str, arch: str, variant: str, version: str
) -> Selection:
    requested = version if version != "latest" else ""
    available = ordered(releases)
    if requested:
        available = [r for r in available if r["tag_name"] == requested]
        if not available:
            raise LookupError(f"llama.cpp has no release {requested}")
    for release in available:
        for build in candidates(release, os_name, arch):
            if build.variant == variant:
                return build
    where = requested or "The latest releases"
    raise LookupError(f"{where} of llama.cpp hold no {variant} build for {os_name}-{arch}")
