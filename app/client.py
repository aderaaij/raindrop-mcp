"""Thin async client for the Raindrop.io REST API v1."""

import asyncio
import logging

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

BASE_URL = "https://api.raindrop.io/rest/v1"
PAGE_SIZE = 50  # API maximum
TRASH_COLLECTION = -99
UNSORTED_COLLECTION = -1


class RaindropError(Exception):
    """Raised for HTTP or API-level (result: false) failures."""


_client: httpx.AsyncClient | None = None


def client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            base_url=BASE_URL,
            headers={
                "Authorization": f"Bearer {settings.access_token.get_secret_value()}"
            },
            timeout=30.0,
        )
    return _client


async def request(method: str, path: str, *, params: dict | None = None,
                  json: dict | None = None) -> dict:
    for attempt in (1, 2):
        resp = await client().request(method, path, params=params, json=json)
        if resp.status_code == 429 and attempt == 1:
            # Raindrop allows 120 req/min; honour Retry-After once.
            delay = min(float(resp.headers.get("Retry-After", "2")), 30.0)
            logger.warning("rate-limited on %s %s, retrying in %.0fs", method, path, delay)
            await asyncio.sleep(delay)
            continue
        break
    if resp.status_code >= 400:
        raise RaindropError(f"{method} {path} -> HTTP {resp.status_code}: {resp.text[:300]}")
    data = resp.json()
    if isinstance(data, dict) and data.get("result") is False:
        raise RaindropError(f"{method} {path} -> {data.get('errorMessage', data)}")
    return data


async def get_all_raindrops(collection_id: int = 0, search: str | None = None,
                            sort: str | None = None) -> list[dict]:
    """Paginate through every raindrop matching the query."""
    items: list[dict] = []
    page = 0
    while True:
        params: dict = {"perpage": PAGE_SIZE, "page": page}
        if search:
            params["search"] = search
        if sort:
            params["sort"] = sort
        data = await request("GET", f"/raindrops/{collection_id}", params=params)
        batch = data.get("items", [])
        items.extend(batch)
        if len(batch) < PAGE_SIZE:
            return items
        page += 1


async def fetch_collections() -> list[dict]:
    """Root + child collections combined, as the raw API items."""
    root = await request("GET", "/collections")
    children = await request("GET", "/collections/childrens")
    return (root.get("items") or []) + (children.get("items") or [])


def slim_collection(c: dict) -> dict:
    parent = c.get("parent") or {}
    return {
        "_id": c.get("_id"),
        "title": c.get("title"),
        "count": c.get("count"),
        "parentId": parent.get("$id"),
        "created": c.get("created"),
        "lastUpdate": c.get("lastUpdate"),
    }


def slim_raindrop(r: dict, *, with_highlights: bool = False) -> dict:
    out = {
        "_id": r.get("_id"),
        "title": r.get("title"),
        "link": r.get("link"),
        "excerpt": r.get("excerpt") or None,
        "note": r.get("note") or None,
        "tags": r.get("tags") or [],
        "important": r.get("important", False),
        "type": r.get("type"),
        "domain": r.get("domain"),
        "collectionId": (r.get("collection") or {}).get("$id"),
        "created": r.get("created"),
        "lastUpdate": r.get("lastUpdate"),
        "broken": r.get("broken", False),
    }
    if with_highlights:
        out["highlights"] = r.get("highlights") or []
    else:
        out["highlightCount"] = len(r.get("highlights") or [])
    return out
