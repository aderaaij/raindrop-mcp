"""Collection tools: list, tree view, manage, cleanup."""

import logging
from typing import Annotated, Literal

from fastmcp import FastMCP
from pydantic import Field

from app.client import fetch_collections, request, slim_collection

logger = logging.getLogger(__name__)

collections_router = FastMCP(name="Collection Tools")

SkipCache = Annotated[
    bool | None,
    Field(description="Force a fresh fetch from the API, bypassing the local cache"),
]


@collections_router.tool
async def collection_list(skipCache: SkipCache = None) -> dict:
    """Lists all Raindrop.io collections as a flat list."""
    try:
        items = await fetch_collections()
        return {"collections": [slim_collection(c) for c in items]}
    except Exception as e:
        logger.exception("collection_list failed")
        return {"error": str(e)}


@collections_router.tool
async def get_collection_tree(skipCache: SkipCache = None) -> dict:
    """Returns a hierarchical view of all collections with full breadcrumb paths."""
    try:
        items = [slim_collection(c) for c in await fetch_collections()]
        by_id = {c["_id"]: c for c in items}

        def breadcrumb(c: dict) -> str:
            path, cur, hops = [c["title"]], c, 0
            while cur.get("parentId") in by_id and hops < 20:
                cur = by_id[cur["parentId"]]
                path.append(cur["title"])
                hops += 1
            return " / ".join(reversed(path))

        for c in items:
            c["path"] = breadcrumb(c)
            c["children"] = []
        roots = []
        for c in items:
            parent = by_id.get(c.get("parentId"))
            if parent:
                parent["children"].append(c)
            else:
                roots.append(c)
        return {"tree": roots}
    except Exception as e:
        logger.exception("get_collection_tree failed")
        return {"error": str(e)}


@collections_router.tool
async def collection_manage(
    operation: Literal["create", "update", "delete"],
    id: Annotated[int | None, Field(description="Collection ID (update/delete)")] = None,
    title: Annotated[str | None, Field(description="Collection title (create/update)")] = None,
    parentId: Annotated[int | None, Field(description="Parent collection ID for nesting")] = None,
) -> dict:
    """Creates, updates, or deletes a collection. Use the operation parameter to specify the action."""
    try:
        if operation == "create":
            if not title:
                return {"error": "create requires 'title'"}
            body: dict = {"title": title}
            if parentId is not None:
                body["parent"] = {"$id": parentId}
            data = await request("POST", "/collection", json=body)
            return {"created": slim_collection(data["item"])}
        if id is None:
            return {"error": f"{operation} requires 'id'"}
        if operation == "update":
            body = {}
            if title is not None:
                body["title"] = title
            if parentId is not None:
                body["parent"] = {"$id": parentId}
            if not body:
                return {"error": "update requires 'title' and/or 'parentId'"}
            data = await request("PUT", f"/collection/{id}", json=body)
            return {"updated": slim_collection(data["item"])}
        await request("DELETE", f"/collection/{id}")
        return {"deleted": id, "note": "bookmarks inside were moved to Trash"}
    except Exception as e:
        logger.exception("collection_manage failed")
        return {"error": str(e)}


@collections_router.tool
async def cleanup_collections(
    confirm: Annotated[
        bool | None, Field(description="Set to true to actually perform the cleanup.")
    ] = None,
) -> dict:
    """Remove all collections that do not contain any bookmarks. Requires 'confirm: true' to execute."""
    try:
        empty = [slim_collection(c) for c in await fetch_collections() if not c.get("count")]
        if not confirm:
            return {
                "wouldRemove": len(empty),
                "collections": [{"_id": c["_id"], "title": c["title"]} for c in empty],
                "note": "dry run — pass confirm: true to delete",
            }
        if empty:
            await request("DELETE", "/collections", json={"ids": [c["_id"] for c in empty]})
        return {"removed": len(empty),
                "collections": [{"_id": c["_id"], "title": c["title"]} for c in empty]}
    except Exception as e:
        logger.exception("cleanup_collections failed")
        return {"error": str(e)}
