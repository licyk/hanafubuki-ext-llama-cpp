"""One host-proxied GitHub catalogue for installation, updates and management."""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from hanafubuki_llama.errors import INVALID_PARAMS, REQUEST_FAILED, RpcError

from .catalog import API, PAGE_SIZE, RELEASES_URL, TAG, ordered


class Host(Protocol):
    def fetch_catalog(self, url: str, destination: Path) -> None: ...


@dataclass(frozen=True)
class Page:
    rows: list[dict[str, Any]]
    more: bool
    stale: bool = False


def _read(path: Path, tag: str) -> Page:
    data = json.loads(path.read_text(encoding="utf-8"))
    if tag and isinstance(data, dict) and data.get("tag_name") == tag:
        data = [data]
    if not isinstance(data, list):
        raise ValueError("GitHub did not return releases")
    return Page(ordered(data), len(data) == PAGE_SIZE)


class Source:
    def __init__(self, root: Path):
        self.cache = root / "cache"
        self.lock = threading.Lock()

    def get(self, host: Host, *, page: int = 1, tag: str = "", refresh: bool = False) -> Page:
        if tag and not TAG.fullmatch(tag):
            raise RpcError(INVALID_PARAMS, "Expected a release such as b13299")
        if page < 1:
            raise RpcError(INVALID_PARAMS, "Expected a positive page number")
        name = tag or ("releases" if page == 1 else f"page-{page}")
        url = f"{API}/tags/{tag}" if tag else RELEASES_URL + (f"&page={page}" if page != 1 else "")
        with self.lock:
            # A selected tag in the current index already has exactly the files the user saw.
            if tag and not refresh:
                recent = self.cached("releases")
                if recent and not recent.stale:
                    for row in recent.rows:
                        if row["tag_name"] == tag:
                            return Page([row], False)
            previous = self.cached(name, tag)
            if not refresh and previous and not previous.stale:
                return previous
            self.cache.mkdir(parents=True, exist_ok=True)
            partial = self.cache / f"{name}.part"
            try:
                host.fetch_catalog(url, partial)
                result = _read(partial, tag)
                partial.replace(self.cache / f"{name}.json")
                return result
            except (RpcError, OSError, ValueError) as error:
                if previous and not refresh:
                    return previous
                raise RpcError(REQUEST_FAILED, f"GitHub {tag or page}: {error}") from error
            finally:
                partial.unlink(missing_ok=True)

    def cached(self, name: str, tag: str = "") -> Page | None:
        path = self.cache / f"{name}.json"
        try:
            data = _read(path, tag)
            return Page(data.rows, data.more, time.time() - path.stat().st_mtime > 600)
        except (OSError, ValueError):
            return None
