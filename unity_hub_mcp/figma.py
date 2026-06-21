"""Figma-REST-API: UI-Designs als PNG/SVG exportieren (für Game-UI).

Token: Parameter `token` ODER Umgebungsvariable FIGMA_TOKEN (Figma → Settings → Security →
Personal access tokens, Scope file_content:read). WICHTIG: node-id in URLs nutzt '-', die API
braucht ':' (wird hier konvertiert). ⚠️ Free/Starter-Tier ist stark limitiert (~6 Calls/Monat) —
daher immer alle Nodes in EINEM Aufruf batchen.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Optional

_API = "https://api.figma.com"


def parse_url(url: str) -> dict:
    """Extrahiert file_key + node_id (API-Format mit ':') aus einer Figma-URL."""
    m = re.search(r"figma\.com/(?:design|file)/([A-Za-z0-9]+)", url)
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    node = q.get("node-id", [None])[0]
    return {"file_key": m.group(1) if m else None,
            "node_id": node.replace("-", ":") if node else None}


def _get(url: str, token: str):
    req = urllib.request.Request(url, headers={"X-Figma-Token": token})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        if e.code == 429:
            wait = int(e.headers.get("Retry-After", "30"))
            time.sleep(min(wait, 60))
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        raise


def export_images(file_key: str, node_ids: list, out_dir: str,
                  token: Optional[str] = None, fmt: str = "png", scale: int = 2) -> dict:
    """Rendert die angegebenen Nodes (ein Batch-Call) und lädt sie nach out_dir."""
    token = token or os.environ.get("FIGMA_TOKEN")
    if not token:
        return {"ok": False, "error": "Kein Figma-Token (Parameter token oder FIGMA_TOKEN setzen)."}
    if not node_ids:
        return {"ok": False, "error": "node_ids leer."}
    ids = ",".join(str(n).replace("-", ":") for n in node_ids)
    url = f"{_API}/v1/images/{file_key}?" + urllib.parse.urlencode(
        {"ids": ids, "format": fmt, "scale": str(scale)})
    try:
        data = _get(url, token)
    except Exception as e:
        return {"ok": False, "error": f"Figma-API-Fehler: {e}"}
    if data.get("err"):
        return {"ok": False, "error": str(data["err"])}
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    saved, skipped = [], []
    for nid, link in (data.get("images") or {}).items():
        if not link:
            skipped.append(nid)
            continue
        path = Path(out_dir) / f"{nid.replace(':', '_')}.{fmt}"
        try:
            urllib.request.urlretrieve(link, path)   # S3-URL, ohne Auth-Header
            saved.append(str(path))
        except Exception:
            skipped.append(nid)
    return {"ok": bool(saved), "saved": saved, "count": len(saved), "skipped": skipped,
            "hint": "node_ids aus der Figma-URL (?node-id=…) übernehmen; '-' wird zu ':' konvertiert."}


def get_file_outline(file_key: str, token: Optional[str] = None, depth: int = 2) -> dict:
    """Holt die obere Dokumentstruktur (Frame-/Node-IDs finden), sparsam (depth)."""
    token = token or os.environ.get("FIGMA_TOKEN")
    if not token:
        return {"ok": False, "error": "Kein Figma-Token."}
    url = f"{_API}/v1/files/{file_key}?" + urllib.parse.urlencode({"depth": depth})
    try:
        data = _get(url, token)
    except Exception as e:
        return {"ok": False, "error": f"Figma-API-Fehler: {e}"}
    nodes = []

    def walk(n, d=0):
        if d > depth:
            return
        nodes.append({"id": n.get("id"), "name": n.get("name"), "type": n.get("type")})
        for c in n.get("children", [])[:50]:
            walk(c, d + 1)
    doc = data.get("document")
    if doc:
        walk(doc)
    return {"ok": True, "name": data.get("name"), "nodes": nodes[:200]}
