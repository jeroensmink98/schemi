from __future__ import annotations

import asyncio
import hashlib
import json
import time
from pathlib import Path
from typing import Optional, Tuple, Dict

import aiohttp


DEFAULT_HEADERS = {
    "User-Agent": "schemi-bot/0.1 (+https://devopsfrontier.com; contact: info@devopsfrontier.com)",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
}

# Simple cache configuration/state
_memory_ttl_seconds: float = 0.0
_disk_ttl_seconds: float = 0.0
_disk_dir: Optional[Path] = None
_mem_cache: Dict[str, Dict[str, object]] = {}


def _key(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


def configure_cache(*, memory_ttl: float = 0.0, disk_dir: Optional[str] = None, disk_ttl: float = 0.0) -> None:
    global _memory_ttl_seconds, _disk_ttl_seconds, _disk_dir
    _memory_ttl_seconds = max(0.0, memory_ttl)
    _disk_ttl_seconds = max(0.0, disk_ttl)
    _disk_dir = Path(disk_dir) if disk_dir else None
    if _disk_dir:
        _disk_dir.mkdir(parents=True, exist_ok=True)


def _mem_get(url: str) -> Optional[Tuple[int, Optional[str], Dict[str, str]]]:
    if _memory_ttl_seconds <= 0:
        return None
    entry = _mem_cache.get(url)
    if not entry:
        return None
    ts = entry.get("ts", 0.0)  # type: ignore[assignment]
    if not isinstance(ts, (int, float)):
        return None
    if time.time() - float(ts) > _memory_ttl_seconds:
        _mem_cache.pop(url, None)
        return None
    return (
        int(entry.get("status", 0)),  # type: ignore[arg-type]
        entry.get("text") if isinstance(entry.get("text"), str) else None,  # type: ignore[return-value]
        entry.get("headers") if isinstance(entry.get("headers"), dict) else {},  # type: ignore[return-value]
    )


def _mem_set(url: str, status: int, text: Optional[str], headers: Dict[str, str]) -> None:
    if _memory_ttl_seconds <= 0:
        return
    _mem_cache[url] = {"ts": time.time(), "status": status, "text": text or None, "headers": dict(headers)}


def _disk_path(url: str) -> Optional[Path]:
    if not _disk_dir:
        return None
    return _disk_dir / f"{_key(url)}.json"


def _disk_get(url: str) -> Optional[Tuple[int, Optional[str], Dict[str, str]]]:
    if _disk_ttl_seconds <= 0:
        return None
    p = _disk_path(url)
    if not p or not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        ts = float(data.get("ts", 0.0))
        if time.time() - ts > _disk_ttl_seconds:
            return None
        status = int(data.get("status", 0))
        text = data.get("text")
        headers = data.get("headers") or {}
        if not isinstance(headers, dict):
            headers = {}
        return status, (text if isinstance(text, str) else None), headers  # type: ignore[return-value]
    except Exception:
        return None


def _disk_set(url: str, status: int, text: Optional[str], headers: Dict[str, str]) -> None:
    if _disk_ttl_seconds <= 0:
        return
    p = _disk_path(url)
    if not p:
        return
    try:
        p.write_text(
            json.dumps({"ts": time.time(), "status": status, "text": text or None, "headers": dict(headers)}),
            encoding="utf-8",
        )
    except Exception:
        pass


async def fetch_html(
    url: str,
    *,
    timeout: float = 15.0,
    headers: Optional[Dict[str, str]] = None,
) -> Tuple[int, Optional[str], Dict[str, str]]:
    """
    Fetch HTML/XML content asynchronously with optional memory/disk caching.

    Returns (status_code, text|None, response_headers)
    """
    # Try memory cache
    cached = _mem_get(url)
    if cached is not None:
        return cached
    # Try disk cache
    cached = _disk_get(url)
    if cached is not None:
        _mem_set(url, cached[0], cached[1], cached[2])
        return cached

    merged_headers = {**DEFAULT_HEADERS, **(headers or {})}
    timeout_cfg = aiohttp.ClientTimeout(total=timeout)

    async with aiohttp.ClientSession(timeout=timeout_cfg, headers=merged_headers) as session:
        try:
            async with session.get(url, allow_redirects=True) as resp:
                status = resp.status
                text = await resp.text(errors="ignore") if status == 200 else None
                resp_headers = {str(k): str(v) for k, v in resp.headers.items()}
                # Cache only successful responses with a body
                if status == 200 and text is not None:
                    _mem_set(url, status, text, resp_headers)
                    _disk_set(url, status, text, resp_headers)
                return status, text, resp_headers
        except asyncio.CancelledError:
            raise
        except Exception:
            return 0, None, {}


