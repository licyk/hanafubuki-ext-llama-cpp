"""GitHub release metadata and paired binary assets."""

from .assets import (
    SUPPORTED,
    VARIANTS,
    AssetName,
    digest,
    host_platform,
    parse_asset,
    supported_variants,
)
from .catalog import RELEASES_URL, REPOSITORY, Selection, select

__all__ = [
    "RELEASES_URL",
    "REPOSITORY",
    "SUPPORTED",
    "VARIANTS",
    "AssetName",
    "Selection",
    "digest",
    "host_platform",
    "parse_asset",
    "select",
    "supported_variants",
]
